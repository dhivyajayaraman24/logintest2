"""Load employee sign-in policy independently of process health."""

import re
from typing import Annotated, Literal, Self
from urllib.parse import SplitResult, urlsplit

from pydantic import (
    Field,
    SecretStr,
    StringConstraints,
    ValidationError,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError

NonEmpty = Annotated[str, StringConstraints(min_length=1)]
FixedRoute = Annotated[str, Field(pattern=r"^/(?:[A-Za-z0-9_-]+/?)*$")]
CookieName = Annotated[
    str, Field(pattern=r"^[A-Za-z0-9!#$%&'*+.^_`|~-]+$")
]
Lifetime = Annotated[int, Field(gt=0)]
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class AuthConfigurationError(RuntimeError):
    """Report unavailable auth configuration without exposing inputs."""


class AuthSettings(BaseSettings):
    """Load server-only settings from the LOGIN_TEST_AUTH_ environment."""

    model_config = SettingsConfigDict(
        env_prefix="LOGIN_TEST_AUTH_", frozen=True, hide_input_in_errors=True
    )

    environment: Literal["hosted", "local", "test"] = "hosted"
    issuer: NonEmpty
    allowed_issuers: tuple[NonEmpty, ...]
    client_id: NonEmpty
    client_auth_method: Literal[
        "client_secret_basic", "client_secret_post", "private_key_jwt", "none"
    ]
    client_secret: SecretStr | None = Field(default=None, repr=False)
    client_private_key: SecretStr | None = Field(default=None, repr=False)
    callback_uri: NonEmpty
    callback_profile: Literal["query"]
    entitlement_claim: NonEmpty
    entitlement_value: NonEmpty
    login_path: FixedRoute = "/login"
    login_api_path: Literal["/api/auth/login"] = "/api/auth/login"
    callback_path: FixedRoute = "/auth/callback"
    home_path: FixedRoute = "/"
    attempt_lifetime_seconds: Lifetime
    session_lifetime_seconds: Lifetime
    attempt_cookie_name: CookieName
    session_cookie_name: CookieName
    cookie_same_site: Literal["lax", "none"]
    cookie_secure: bool = True
    cookie_http_only: bool = True
    store_binding: NonEmpty
    store_credential: SecretStr | None = Field(default=None, repr=False)

    def _validate_url(self, value: str) -> SplitResult:
        if not re.fullmatch(r"[A-Za-z0-9:/\[\]._%~!$&'()*+,;=@-]+", value):
            raise ValueError("Auth URL contains invalid characters.")
        parsed = urlsplit(value)
        if not re.fullmatch(
            r"(?:[A-Za-z0-9.-]+|\[[0-9a-fA-F:.]+\])(?::[0-9]+)?",
            parsed.netloc,
        ):
            raise ValueError("Auth URL must have a host and no credentials.")
        if parsed.port == 0:
            raise ValueError("Auth URL must use a valid port.")
        if parsed.scheme == "https":
            return parsed
        if (
            self.environment != "hosted"
            and parsed.scheme == "http"
            and parsed.hostname in LOOPBACK_HOSTS
        ):
            return parsed
        raise ValueError("Auth URL requires HTTPS outside local loopback.")

    @model_validator(mode="after")
    def validate_policy(self) -> Self:
        """Reject incompatible identity, cookie, route and store settings."""
        self._validate_url(self.issuer)
        for allowed_issuer in self.allowed_issuers:
            self._validate_url(allowed_issuer)
        if self.issuer not in self.allowed_issuers:
            raise ValueError("The configured issuer is not allowed.")
        if not self.client_id.strip() or not self.store_binding.strip():
            raise ValueError("Client ID and store binding must not be blank.")

        callback = self._validate_url(self.callback_uri)
        if callback.path != self.callback_path:
            raise ValueError("Callback URI must match the fixed route.")
        if callback.scheme != "https" and self.cookie_secure:
            raise ValueError("Secure cookies require an HTTPS callback.")
        routes = {
            path.rstrip("/")
            for path in (
                self.login_path,
                self.login_api_path,
                self.callback_path,
                self.home_path,
                "/api/health",
            )
        }
        if len(routes) != 5:
            raise ValueError("Auth, home and health routes must be distinct.")

        if self.client_auth_method in {
            "client_secret_basic", "client_secret_post"
        } and (
            self.client_secret is None
            or not self.client_secret.get_secret_value().strip()
        ):
            raise ValueError("Client authentication requires a secret.")
        if (
            self.client_auth_method == "private_key_jwt"
            and (
                self.client_private_key is None
                or not self.client_private_key.get_secret_value().strip()
            )
        ):
            raise ValueError("Client authentication requires a private key.")

        names = (self.attempt_cookie_name, self.session_cookie_name)
        if names[0] == names[1]:
            raise ValueError("Attempt and session cookies must be distinct.")
        if not self.cookie_http_only:
            raise ValueError("Auth cookies must be HttpOnly.")
        if not self.cookie_secure and (
            self.environment == "hosted"
            or self.cookie_same_site == "none"
            or any(
                name.lower().startswith(("__host-", "__secure-", "__http-"))
                for name in names
            )
        ):
            raise ValueError("This cookie policy requires Secure cookies.")
        if self.environment == "hosted" and self.store_binding == "memory":
            raise ValueError("Hosted sign-in requires a managed store.")
        return self


def load_auth_settings() -> AuthSettings:
    """Load settings on auth use and surface only a sanitized failure."""
    try:
        return AuthSettings()
    except (ValidationError, SettingsError):
        raise AuthConfigurationError(
            "Auth configuration unavailable."
        ) from None
