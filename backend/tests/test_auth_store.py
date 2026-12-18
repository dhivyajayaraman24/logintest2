"""Exercise the managed binding seam with a local contract double."""

import asyncio
from datetime import timedelta
from secrets import token_urlsafe
from unittest.mock import AsyncMock, Mock

import pytest
from httpx import ASGITransport, AsyncClient

import test_auth_config
from api.auth.models import SignInAttempt
from api.auth.store import AuthStore, AuthStoreUnavailable, InMemoryAuthStore
from api.main import create_app
from tests.support.oidc_stub import Clock, expect

configure_auth = test_auth_config.configure_auth


def _attempt(clock: Clock) -> SignInAttempt:
    return SignInAttempt(
        browser_binding=token_urlsafe(32), state=token_urlsafe(32),
        nonce=token_urlsafe(32), pkce_verifier=token_urlsafe(64),
        expires_at=clock.now + timedelta(seconds=60),
    )


def test_managed_factory_binding_expires_and_consumes_attempts(
    configure_auth, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bind the injected store and check its transaction contract locally."""
    configure_auth()
    monkeypatch.setenv("LOGIN_TEST_AUTH_ID_TOKEN_ALGORITHMS", '["RS256"]')

    async def exercise() -> None:
        clock = Clock()
        adapter = Mock(spec=AuthStore, wraps=InMemoryAuthStore(clock))
        factory = AsyncMock(return_value=adapter)
        app = create_app(managed_store_factory=factory)
        async with app.router.lifespan_context(app):
            factory.assert_awaited_once()
            runtime = app.state.auth_runtime
            expect(runtime.store is adapter, "Did not use managed binding")
            store = runtime.store
            live = _attempt(clock)
            expiring = _attempt(clock)
            await store.start_attempt(live)
            await store.start_attempt(expiring)
            mismatch = await store.consume_attempt(live.state, "different")
            expect(mismatch is None, "Accepted the wrong binding")
            results = await asyncio.gather(*(
                store.consume_attempt(live.state, live.browser_binding)
                for _ in range(8)
            ))
            expect(results.count(live) == 1, "Expected one atomic consumer")
            expect(results.count(None) == 7, "Expected no other consumers")
            clock.advance(60)
            expired = await store.consume_attempt(
                expiring.state, expiring.browser_binding,
            )
            expect(expired is None, "Consumed at expiry deadline")

    asyncio.run(exercise())


def test_managed_lookup_failure_blocks_existing_session(
    configure_auth, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FEAT-001 TASK-005 AC-008: Route home only for resolved sessions."""
    configure_auth()
    monkeypatch.setenv("LOGIN_TEST_AUTH_ID_TOKEN_ALGORITHMS", '["RS256"]')

    async def exercise() -> None:
        clock = Clock()
        adapter = Mock(spec=AuthStore, wraps=InMemoryAuthStore(clock))
        app = create_app(managed_store_factory=AsyncMock(return_value=adapter))
        async with app.router.lifespan_context(app):
            config = app.state.auth_runtime.settings
            session = await adapter.create_session(
                issuer=config.issuer, subject="test-employee", entitled=True,
                expires_at=clock.now + timedelta(seconds=60),
            )
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="https://app.example.test",
                cookies={config.session_cookie_name: session.session_id},
            ) as client:
                login = await client.get("/login")
                expect(login.status_code == 303, "Did not redirect to home")
                expect(login.headers["location"] == "/", "Wrong home")
                adapter.resolve_session.side_effect = AuthStoreUnavailable()
                home = await client.get("/")
                expect(home.status_code == 303, "Access possible in outage")
                expect(home.headers["location"] == "/login", "Wrong redirect")

    asyncio.run(exercise())
