"""Exercise server-only auth settings and fail-closed store selection."""

import asyncio
from collections.abc import Callable
from secrets import token_urlsafe

import pytest

from api.auth.config import (
    AuthConfigurationError,
    AuthSettings,
    load_auth_settings,
)
from api.auth.store import (
    AuthStore,
    AuthStoreUnavailable,
    InMemoryAuthStore,
    bind_auth_store,
)

BLANK_INPUT = " \t "


@pytest.fixture
def configure_auth(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Supply non-production settings through the backend environment."""

    def configure(**overrides: str | None) -> None:
        fields = {
            "ENVIRONMENT": "hosted",
            "ISSUER": "https://id.example.test/tenant",
            "ALLOWED_ISSUERS": '["https://id.example.test/tenant"]',
            "CLIENT_ID": "test-registration",
            "CLIENT_AUTH_METHOD": "client_secret_basic",
            "CLIENT_SECRET": token_urlsafe(32),
            "CALLBACK_URI": "https://app.example.test/auth/callback",
            "CALLBACK_PROFILE": "query",
            "ENTITLEMENT_CLAIM": "test-roles",
            "ENTITLEMENT_VALUE": "TestAccess",
            "LOGIN_PATH": "/login",
            "LOGIN_API_PATH": "/api/auth/login",
            "CALLBACK_PATH": "/auth/callback",
            "HOME_PATH": "/",
            "ATTEMPT_LIFETIME_SECONDS": "60",
            "SESSION_LIFETIME_SECONDS": "120",
            "ATTEMPT_COOKIE_NAME": "attempt",
            "SESSION_COOKIE_NAME": "session",
            "COOKIE_SAME_SITE": "lax",
            "COOKIE_SECURE": "true",
            "COOKIE_HTTP_ONLY": "true",
            "STORE_BINDING": "test-platform-binding",
            **overrides,
        }
        for key, value in fields.items():
            variable = f"LOGIN_TEST_AUTH_{key}"
            if value is None:
                monkeypatch.delenv(variable, raising=False)
            else:
                monkeypatch.setenv(variable, value)

    return configure


@pytest.mark.parametrize(
    "overrides",
    [
        {"STORE_BINDING": "memory"},
        {"ALLOWED_ISSUERS": '["https://other.example.test"]'},
        {"CLIENT_ID": BLANK_INPUT},
        {"STORE_BINDING": BLANK_INPUT},
        {"CLIENT_SECRET": BLANK_INPUT},
        {
            "CLIENT_AUTH_METHOD": "private_key_jwt",
            "CLIENT_PRIVATE_KEY": BLANK_INPUT,
        },
        {"COOKIE_SECURE": "false"},
        {"COOKIE_HTTP_ONLY": "false"},
        {"CALLBACK_URI": "https://app.example.test/wrong"},
        {"CALLBACK_URI": "http://app.example.test/auth/callback"},
        {"HOME_PATH": "//other.example.test"},
        {"SESSION_LIFETIME_SECONDS": "0"},
    ],
)
def test_rejects_invalid_hosted_policy(
    configure_auth: Callable[..., None], overrides: dict[str, str | None]
) -> None:
    """Reject invalid policy without exposing its values."""
    configure_auth(**overrides)
    with pytest.raises(
        AuthConfigurationError, match="^Auth configuration unavailable[.]$"
    ):
        load_auth_settings()


def test_preserves_nonblank_client_material(
    configure_auth: Callable[..., None],
) -> None:
    """Check blankness without altering configured client material."""
    material = f" {token_urlsafe(32)}\n"
    configure_auth(CLIENT_SECRET=material)
    secret = load_auth_settings().client_secret
    if secret is None or secret.get_secret_value() != material:
        raise AssertionError("Client material must be preserved unchanged.")


def test_rejects_missing_client_material(
    configure_auth: Callable[..., None], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject secret-based client authentication without a secret."""
    configure_auth()
    monkeypatch.delenv("LOGIN_TEST_AUTH_CLIENT_SECRET")
    with pytest.raises(
        AuthConfigurationError, match="^Auth configuration unavailable[.]$"
    ):
        load_auth_settings()


def test_hosted_binding_has_no_fallback(
    configure_auth: Callable[..., None],
) -> None:
    """Reject missing or unavailable managed adapters without fallback."""
    configure_auth()
    settings = load_auth_settings()

    async def unavailable(_settings: AuthSettings) -> AuthStore:
        raise OSError("internal service failure")

    with pytest.raises(
        AuthStoreUnavailable, match="^Auth store unavailable[.]$"
    ):
        asyncio.run(bind_auth_store(settings))
    with pytest.raises(
        AuthStoreUnavailable, match="^Auth store unavailable[.]$"
    ):
        asyncio.run(bind_auth_store(settings, unavailable))


def test_local_memory_binding_is_explicit(
    configure_auth: Callable[..., None],
) -> None:
    """Allow process-local storage only with explicit local/test policy."""
    configure_auth(
        ENVIRONMENT="test",
        STORE_BINDING="memory",
        CALLBACK_URI="http://127.0.0.1:8000/auth/callback",
        COOKIE_SECURE="false",
    )
    store = asyncio.run(bind_auth_store(load_auth_settings()))
    if not isinstance(store, InMemoryAuthStore):
        raise TypeError("Explicit test settings must bind the fake.")
