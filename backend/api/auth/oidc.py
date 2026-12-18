"""Perform the configured OIDC code flow without exposing provider errors."""

from asyncio import timeout
from dataclasses import dataclass
from math import isfinite
from time import time
from typing import Annotated, Literal
from urllib.parse import parse_qsl, urlsplit

import httpx2 as httpx
from authlib.common.errors import AuthlibBaseError
from authlib.integrations.httpx_client import AsyncOAuth2Client
from authlib.oauth2.rfc7523 import PrivateKeyJWT
from authlib.oidc.core import CodeIDToken
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet, import_key
from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError

from api.auth.config import (
    LOOPBACK_HOSTS,
    AuthConfigurationError,
    AuthSettings,
)
from api.auth.models import SignInAttempt

SigningAlgorithm = Literal[
    "RS256", "RS384", "RS512", "PS256", "PS384", "PS512",
    "ES256", "ES384", "ES512", "EdDSA",
]


class OidcPolicy(BaseSettings):
    """Require an explicitly approved allowlist of ID token algorithms."""

    model_config = SettingsConfigDict(
        env_prefix="LOGIN_TEST_AUTH_", frozen=True, hide_input_in_errors=True,
    )
    id_token_algorithms: Annotated[
        tuple[SigningAlgorithm, ...], Field(min_length=1)
    ]
    client_assertion_algorithm: SigningAlgorithm | None = None
    client_assertion_key_id: str | None = None
    request_timeout_seconds: Annotated[float, Field(gt=0, le=30)] = 5.0


class ProviderFailure(RuntimeError):
    """Indicate that the provider request or response could not be trusted."""


@dataclass(frozen=True)
class _Endpoints:
    authorization: str
    token: str
    jwks: str
    algorithms: list[str]


_PROVIDER_ERRORS = (
    AuthlibBaseError, JoseError, httpx.HTTPError, httpx.InvalidURL,
    TimeoutError, ValueError, TypeError, KeyError, OverflowError,
)


_AUTHORIZATION_PARAMETERS = frozenset({
    "client_id", "redirect_uri", "response_type", "response_mode", "scope",
    "state", "nonce", "code_challenge", "code_challenge_method", "request",
    "request_uri",
})


def _check_token_status(response: httpx.Response) -> httpx.Response:
    return response.raise_for_status()


class OidcProvider:
    """Use trusted discovery, PKCE, authenticated exchange and JOSE checks."""

    def __init__(
        self,
        settings: AuthSettings,
        policy: OidcPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport
        try:
            self._policy = policy if policy is not None else OidcPolicy()
        except (ValidationError, SettingsError):
            raise AuthConfigurationError("OIDC policy unavailable.") from None
        if (
            settings.client_auth_method == "private_key_jwt"
            and self._policy.client_assertion_algorithm is None
        ):
            raise AuthConfigurationError("OIDC policy unavailable.")

    def _endpoint(self, value: object) -> str:
        if not isinstance(value, str) or any(
            ord(char) <= 32 or ord(char) >= 127 or char == "\\"
            for char in value
        ):
            raise ValueError("Invalid provider endpoint.")
        parsed = urlsplit(value)
        if (
            not parsed.hostname or parsed.port == 0
            or parsed.username is not None or "#" in value
        ):
            raise ValueError("Invalid provider endpoint.")
        if parsed.scheme == "https" or (
            self._settings.environment in {"local", "test"}
            and parsed.scheme == "http" and parsed.hostname in LOOPBACK_HOSTS
        ):
            return value
        raise ValueError("Invalid provider endpoint.")

    @property
    def _http_options(self) -> dict:
        return {
            "timeout": self._policy.request_timeout_seconds,
            "follow_redirects": False,
            "trust_env": False,
            "transport": self._transport,
        }

    def _oauth_client(self) -> AsyncOAuth2Client:
        settings = self._settings
        secret = settings.client_secret
        credential = secret.get_secret_value() if secret else None
        algorithm = self._policy.client_assertion_algorithm
        if settings.client_auth_method == "private_key_jwt":
            private_key = settings.client_private_key.get_secret_value()
            key_type = "EC" if algorithm.startswith("ES") else "RSA"
            if algorithm == "EdDSA":
                key_type = "OKP"
            credential = import_key(private_key, key_type=key_type)
        client = AsyncOAuth2Client(
            client_id=settings.client_id,
            client_secret=credential,
            token_endpoint_auth_method=settings.client_auth_method,
            redirect_uri=settings.callback_uri,
            scope="openid",
            code_challenge_method="S256",
            **self._http_options,
        )
        if settings.client_auth_method == "private_key_jwt":
            key_id = self._policy.client_assertion_key_id
            client.register_client_auth_method(
                PrivateKeyJWT(
                    alg=algorithm, headers={"kid": key_id} if key_id else None,
                )
            )
        client.register_compliance_hook(
            "access_token_response", _check_token_status,
        )
        return client

    @staticmethod
    async def _get_object(client: httpx.AsyncClient, url: str) -> dict:
        response = await client.get(url, auth=None)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise TypeError("Invalid provider document.")
        return payload

    async def _discover(self, client: httpx.AsyncClient) -> _Endpoints:
        issuer = self._settings.issuer
        metadata = await self._get_object(
            client, f"{issuer.rstrip('/')}/.well-known/openid-configuration",
        )
        if metadata.get("issuer") != issuer:
            raise ValueError("Invalid discovery issuer.")
        required = {
            "response_types_supported": "code",
            "response_modes_supported": "query",
            "token_endpoint_auth_methods_supported": (
                self._settings.client_auth_method
            ),
            "code_challenge_methods_supported": "S256",
        }
        for field, value in required.items():
            if field in metadata:
                advertised = metadata[field]
                if not isinstance(advertised, list) or value not in advertised:
                    raise ValueError("Incompatible provider metadata.")
        advertised = metadata.get("id_token_signing_alg_values_supported")
        if not isinstance(advertised, list):
            raise TypeError("Invalid signing algorithm metadata.")
        algorithms = [
            alg for alg in self._policy.id_token_algorithms
            if alg in advertised
        ]
        if not algorithms:
            raise ValueError("Incompatible signing algorithms.")
        authorization = self._endpoint(
            metadata.get("authorization_endpoint")
        )
        if any(
            name in _AUTHORIZATION_PARAMETERS
            for name, _ in parse_qsl(
                urlsplit(authorization).query, keep_blank_values=True,
            )
        ):
            raise ValueError("Conflicting authorization parameters.")
        return _Endpoints(
            authorization=authorization,
            token=self._endpoint(metadata.get("token_endpoint")),
            jwks=self._endpoint(metadata.get("jwks_uri")),
            algorithms=algorithms,
        )

    async def authorization_url(self, attempt: SignInAttempt) -> str:
        """Build the browser handoff and retain the verifier server-side."""
        try:
            async with timeout(self._policy.request_timeout_seconds):
                async with self._oauth_client() as client:
                    endpoints = await self._discover(client)
                    url, _ = client.create_authorization_url(
                        endpoints.authorization,
                        state=attempt.state,
                        nonce=attempt.nonce,
                        code_verifier=attempt.pkce_verifier,
                        response_type="code",
                        response_mode="query",
                    )
                    return url
        except _PROVIDER_ERRORS:
            raise ProviderFailure("OIDC handoff unavailable.") from None

    async def exchange_code(
        self, code: str, attempt: SignInAttempt
    ) -> dict[str, object]:
        """Exchange once and return only the validated ID token claims."""
        try:
            async with timeout(self._policy.request_timeout_seconds):
                async with self._oauth_client() as client:
                    endpoints = await self._discover(client)
                    token = await client.fetch_token(
                        endpoints.token,
                        grant_type="authorization_code",
                        code=code,
                        code_verifier=attempt.pkce_verifier,
                    )
                    jwks = await self._get_object(client, endpoints.jwks)
                    signed = jwt.decode(
                        token["id_token"], KeySet.import_key_set(jwks),
                        algorithms=endpoints.algorithms,
                    )
                    self._validate_claims(
                        signed, nonce=attempt.nonce,
                        access_token=token.get("access_token"),
                    )
                    return signed.claims
        except _PROVIDER_ERRORS:
            raise ProviderFailure("OIDC exchange unavailable.") from None

    def _validate_claims(
        self, signed: jwt.Token, *, nonce: str, access_token: str | None
    ) -> None:
        claims = signed.claims
        now = time()
        for name in ("exp", "iat", "nbf", "auth_time"):
            if name in {"nbf", "auth_time"} and name not in claims:
                continue
            value = claims.get(name)
            if type(value) not in (int, float) or not isfinite(value):
                raise ValueError("Invalid ID token time.")
            if (value <= now if name == "exp" else value > now):
                raise ValueError("Invalid ID token time.")
        subject = claims.get("sub")
        if not isinstance(subject, str) or not (
            subject.strip() and subject.isascii() and len(subject) <= 255
        ):
            raise ValueError("Invalid ID token subject.")
        audience = claims.get("aud")
        audiences = [audience] if isinstance(audience, str) else audience
        client_id = self._settings.client_id
        if audiences != [client_id]:
            raise ValueError("Invalid ID token audience.")
        if "azp" in claims and claims["azp"] != client_id:
            raise ValueError("Invalid ID token authorized party.")
        for name in ("acr", "at_hash"):
            if name in claims and not (
                isinstance(claims[name], str) and claims[name]
            ):
                raise ValueError("Invalid optional ID token claim.")
        if not isinstance(access_token, str) or not access_token:
            raise ValueError("Invalid token response.")
        CodeIDToken(
            claims, signed.header,
            options={
                "iss": {"essential": True, "value": self._settings.issuer},
            },
            params={
                "client_id": client_id, "nonce": nonce,
                "access_token": access_token,
            },
        ).validate(now=now, leeway=0)
