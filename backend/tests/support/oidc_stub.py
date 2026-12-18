"""Provide test-only OIDC transport, browser setup, and journeys."""

from base64 import b64decode, urlsafe_b64encode
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from time import time
from typing import Literal
from urllib.parse import parse_qs, urlsplit

import httpx2
from httpx import ASGITransport, AsyncClient, Response
from joserfc import jwt
from joserfc.jwk import RSAKey

from api.auth.config import AuthSettings
from api.auth.oidc import OidcPolicy, OidcProvider
from api.auth.routes import AuthRuntime, get_auth_runtime
from api.auth.store import AuthStore
from api.main import create_app

__all__ = (
    "ATTEMPT_COOKIE",
    "CALLBACK",
    "CLAIM",
    "GRANT",
    "ISSUER",
    "RETURN_MARKER",
    "SESSION_COOKIE",
    "Clock",
    "Journey",
    "Outcome",
    "ProviderStub",
    "browser",
    "expect",
    "expect_retry",
    "open_browser",
    "start_attempt",
)

ISSUER = "https://identity.example"
ORIGIN = "https://application.example"
CALLBACK = "/auth/callback"
CLIENT_ID = "employee-portal"
CLAIM = "portal_access"
GRANT = "portal:access"
BEARER_SCHEME = "Bearer"
ATTEMPT_COOKIE = "__Host-attempt"
SESSION_COOKIE = "__Host-session"
RETURN_MARKER = "synthetic-return-detail-not-for-logs"
_RETRY = "/login?retry=1"

Outcome = Literal["granted", "denied", "incomplete", "invalid-token"]


def expect(condition: bool, message: str) -> None:
    """Check an expectation without requiring pytest assertion rewriting."""
    if not condition:
        raise AssertionError(message)


class ProviderStub:
    """Respond to OIDC requests locally using ephemeral test keys."""

    def __init__(self) -> None:
        self.key = RSAKey.generate_key(2048, parameters={"kid": "test-key"})
        self.client_secret = token_urlsafe(16)
        self.authorization = {}
        self.claim_overrides = {}
        self.exchanges = 0
        self.trusted_signature = True

    def respond(self, request: httpx2.Request) -> httpx2.Response:
        """Serve discovery, signing keys, or the test token response."""
        expect(request.url.host == "identity.example", "Untrusted host used")
        path = request.url.path
        if path == "/.well-known/openid-configuration":
            return httpx2.Response(200, json={
                "issuer": ISSUER,
                "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/token",
                "jwks_uri": f"{ISSUER}/keys",
                "id_token_signing_alg_values_supported": ["RS256"],
            })
        if path == "/keys":
            expect("authorization" not in request.headers, "Key request auth")
            return httpx2.Response(200, json={"keys": [self.key.as_dict()]})
        expect(
            path == "/token" and request.method == "POST", "Unexpected I/O",
        )
        self.exchanges += 1
        auth = b64decode(request.headers["authorization"].split()[1]).decode()
        expect(
            auth == f"{CLIENT_ID}:{self.client_secret}", "Wrong client auth",
        )
        body = parse_qs(request.content.decode())
        verifier = body["code_verifier"][0]
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest())
        expect(
            body["grant_type"] == ["authorization_code"], "Wrong grant type",
        )
        expect(body["redirect_uri"] == [ORIGIN + CALLBACK], "Wrong callback")
        expect(body["code"] == ["provider-code"], "Wrong code")
        expect(
            challenge.rstrip(b"=").decode()
            == self.authorization["code_challenge"][0], "PKCE mismatch",
        )
        claims = {
            "iss": ISSUER, "aud": CLIENT_ID, "sub": "employee",
            "exp": int(time()) + 60, "iat": int(time()),
            "nonce": self.authorization["nonce"][0], CLAIM: [GRANT],
        }
        claims.update(self.claim_overrides)
        signing_key = self.key
        if not self.trusted_signature:
            signing_key = RSAKey.generate_key()
        signed = jwt.encode(
            {"alg": "RS256", "kid": "test-key"}, claims, signing_key,
        )
        return httpx2.Response(200, json={
            "id_token": signed, "token_type": BEARER_SCHEME,
            "access_token": token_urlsafe(32),
        })


@asynccontextmanager
async def open_browser(
    store: AuthStore, **app_options,
) -> AsyncIterator[tuple[AsyncClient, ProviderStub]]:
    """Bind an isolated test provider and store to a browser client."""
    stub = ProviderStub()
    settings = AuthSettings(
        environment="test", issuer=ISSUER, allowed_issuers=(ISSUER,),
        client_id=CLIENT_ID, client_auth_method="client_secret_basic",
        client_secret=stub.client_secret, callback_uri=ORIGIN + CALLBACK,
        callback_profile="query", entitlement_claim=CLAIM,
        entitlement_value=GRANT, attempt_lifetime_seconds=120,
        session_lifetime_seconds=600, attempt_cookie_name=ATTEMPT_COOKIE,
        session_cookie_name=SESSION_COOKIE, cookie_same_site="lax",
        store_binding="memory",
    )
    provider = OidcProvider(
        settings, OidcPolicy(id_token_algorithms=("RS256",)),
        httpx2.MockTransport(stub.respond),
    )
    application = create_app(**app_options)

    async def runtime() -> AuthRuntime:
        return AuthRuntime(settings, store, provider)

    application.dependency_overrides[get_auth_runtime] = runtime
    try:
        async with AsyncClient(
            transport=ASGITransport(app=application), base_url=ORIGIN,
        ) as client:
            yield client, stub
    finally:
        application.dependency_overrides.clear()


async def start_attempt(client: AsyncClient, stub: ProviderStub) -> str:
    """Verify the authorization handoff and capture its state."""
    response = await client.get(
        "/api/auth/login", params={"return_to": "https://elsewhere.example"},
        headers={"sec-fetch-mode": "navigate", "sec-fetch-dest": "document"},
    )
    location = urlsplit(response.headers["location"])
    expect(response.status_code == 303, "Unexpected start status")
    expect(response.headers["cache-control"] == "no-store", "Cached start")
    expect(location.hostname == "identity.example", "Wrong handoff host")
    expect(location.path == "/authorize", "Wrong handoff path")
    query = parse_qs(location.query)
    expect(query["redirect_uri"] == [ORIGIN + CALLBACK], "Wrong redirect URI")
    expect(query["scope"] == ["openid"], "Wrong scope")
    expect(query["response_type"] == ["code"], "Wrong response type")
    expect(query["response_mode"] == ["query"], "Wrong response mode")
    expect(query["code_challenge_method"] == ["S256"], "Wrong PKCE method")
    expect("return_to" not in query, "Forwarded a browser destination")
    expect("code_verifier" not in query, "Exposed the PKCE verifier")
    expect(ATTEMPT_COOKIE in response.cookies, "No browser binding")
    stub.authorization = query
    return query["state"][0]


def expect_retry(response: Response) -> None:
    """Verify that a failed return redirects to retry without a session."""
    expect(response.status_code == 303, "Wrong retry status")
    expect(response.headers["location"] == _RETRY, "Wrong retry")
    expect(response.headers["cache-control"] == "no-store", "Cached retry")
    expect(SESSION_COOKIE not in response.cookies, "Unexpected session")


class Clock:
    """Advance store expiry without sleeping."""

    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: int) -> None:
        """Move the store clock forward by the given number of seconds."""
        self.now += timedelta(seconds=seconds)


class Journey:
    """Drive one browser against FastAPI with no provider network traffic."""

    def __init__(
        self, client: AsyncClient, provider: ProviderStub, outcome: Outcome,
    ) -> None:
        self.client = client
        self.provider = provider
        self.outcome = outcome
        if outcome == "denied":
            provider.claim_overrides[CLAIM] = None
        elif outcome == "invalid-token":
            provider.claim_overrides["exp"] = 1

    async def start(self) -> str:
        """Capture the state from a fresh authorization redirect."""
        return await start_attempt(self.client, self.provider)

    async def complete(self, state: str, **params: str) -> Response:
        """Return a code or simulate a canceled provider interaction."""
        fields = (
            {"error": "access_denied", "error_description": RETURN_MARKER}
            if self.outcome == "incomplete" else {"code": "provider-code"}
        )
        return await self.client.get(CALLBACK, params={
            "state": state, **fields, **params,
        })


@asynccontextmanager
async def browser(
    store: AuthStore, outcome: Outcome, **app_options,
) -> AsyncIterator[Journey]:
    """Isolate browser cookies, test keys, transport and auth dependencies."""
    async with open_browser(store, **app_options) as (client, provider):
        yield Journey(client, provider, outcome)
