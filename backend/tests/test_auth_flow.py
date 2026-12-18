"""Verify denied and interrupted journeys and fail-closed returns."""

import asyncio
import logging
from http.cookies import SimpleCookie
from unittest.mock import Mock

import pytest
from httpx import Response

from api.auth.store import AuthStore, AuthStoreUnavailable, InMemoryAuthStore
from api.auth.telemetry import configure_auth_logging
from tests.support.oidc_stub import (
    ATTEMPT_COOKIE,
    CALLBACK,
    RETURN_MARKER,
    SESSION_COOKIE,
    Outcome,
    browser,
    expect,
    expect_retry,
)

RETRY_MARKER = '<meta name="login-retry" content="1">'


@pytest.mark.parametrize(("outcome", "exchanges", "event", "level"), [
    ("denied", 1, "grant_denied", logging.INFO),
    ("incomplete", 0, "incomplete_sign_in", logging.INFO),
    ("invalid-token", 1, "provider_failure", logging.WARNING),
])
def test_unsuccessful_journey_creates_no_session(
    outcome: Outcome, exchanges: int, event: str, level: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """FEAT-001 TASK-005 AC-008: Deny access and offer a fresh retry."""
    async def exercise() -> None:
        store = Mock(spec=AuthStore, wraps=InMemoryAuthStore())
        async with browser(store, outcome) as journey:
            state = await journey.start()
            response = await journey.complete(state)
            expect_retry(response)
            store.create_session.assert_not_awaited()
            expect(journey.provider.exchanges == exchanges, "Wrong exchange")
            expect(ATTEMPT_COOKIE not in journey.client.cookies,
                   "Attempt cookie not cleared")
            expect(RETURN_MARKER not in response.text, "Leaked return detail")

            headers = {"X-Login-Shell-Mode": "vite"}
            initial = await journey.client.get("/login", headers=headers)
            expect(initial.status_code == 200, "Initial login unavailable")
            expect(RETRY_MARKER not in initial.text, "Unexpected retry flag")
            retry = await journey.client.get(
                response.headers["location"], headers=headers,
            )
            expect(retry.status_code == 200, "Retry login unavailable")
            expect(RETRY_MARKER in retry.text, "Missing retry flag")
            expect(await journey.start() != state, "Reused transaction state")

    with caplog.at_level(logging.INFO, logger="uvicorn.error.auth"):
        asyncio.run(exercise())
    for channel, severity in (("platform", level), ("audit", logging.INFO)):
        entry = (f"uvicorn.error.auth.{channel}", severity,
                 f"{channel} employee_sign_in outcome={event}")
        expect(entry in caplog.record_tuples, "Missing sanitized outcome")
    expect(RETURN_MARKER not in caplog.text, "Logged return detail")
    expect("provider-code" not in caplog.text, "Logged authorization code")


def test_invalid_and_consumed_returns_do_not_exchange_again() -> None:
    """Reject malformed and already consumed browser-bound transactions."""
    async def exercise() -> None:
        async with browser(InMemoryAuthStore(), "incomplete") as journey:
            state = await journey.start()
            binding = journey.client.cookies[ATTEMPT_COOKIE]
            expect_retry(await journey.complete("malformed"))
            expect_retry(await journey.complete(state))
            journey.client.cookies.set(ATTEMPT_COOKIE, binding)
            replay = await journey.client.get(
                CALLBACK, params={"state": state, "code": "provider-code"},
            )
            expect_retry(replay)
            expect(journey.provider.exchanges == 0, "Exchanged invalid return")

    asyncio.run(exercise())


@pytest.mark.parametrize("operation", ["consume_attempt", "create_session"])
def test_store_failure_cannot_issue_session(operation: str) -> None:
    """Keep an otherwise eligible sign-in closed during a store outage."""
    async def exercise() -> None:
        store = Mock(spec=AuthStore, wraps=InMemoryAuthStore())
        failing_operation = getattr(store, operation)
        failing_operation.side_effect = AuthStoreUnavailable("Test outage")
        async with browser(store, "granted") as journey:
            expect_retry(await journey.complete(await journey.start()))
            failing_operation.assert_awaited_once()
            if operation == "consume_attempt":
                expect(journey.provider.exchanges == 0, "Exchanged on outage")
                store.create_session.assert_not_awaited()
            protected = await journey.client.get("/")
            expect(protected.status_code == 303, "Served protected content")
            expect(protected.headers["location"] == "/login", "Wrong route")

    asyncio.run(exercise())


def test_access_log_omits_callback_query_and_client_address(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Keep the route and status, but omit callback and client markers."""
    configure_auth_logging()
    logger = logging.getLogger("uvicorn.access")
    with caplog.at_level(logging.INFO, logger=logger.name):
        logger.info(
            '%s - "%s %s HTTP/%s" %d', "synthetic-client", "GET",
            f"{CALLBACK}?code={RETURN_MARKER}", "1.1", 303,
        )
    expect('"GET /auth/callback HTTP/1.1" 303' in caplog.text,
           "Missing path-only access record")
    expect(RETURN_MARKER not in caplog.text, "Logged callback query")
    expect("synthetic-client" not in caplog.text, "Logged client address")


def _expect_host_cookie(response: Response, name: str, lifetime: int) -> None:
    cookies = SimpleCookie()
    for header in response.headers.get_list("set-cookie"):
        cookies.load(header)
    cookie = cookies[name]
    expect(bool(cookie["secure"]), "Missing Secure")
    expect(bool(cookie["httponly"]), "Missing HttpOnly")
    expect(cookie["samesite"].lower() == "lax", "Unexpected SameSite")
    expect(cookie["path"] == "/" and not cookie["domain"], "Wrong scope")
    expect(0 < int(cookie["max-age"]) <= lifetime, "Wrong lifetime")


def test_https_cookie_scope_and_lifetime() -> None:
    """Keep both cookies host-only, secure and bounded on HTTPS."""
    async def exercise() -> None:
        async with browser(InMemoryAuthStore(), "granted") as journey:
            start = await journey.client.get("/api/auth/login")
            _expect_host_cookie(start, ATTEMPT_COOKIE, 120)
            callback = await journey.complete(await journey.start())
            _expect_host_cookie(callback, SESSION_COOKIE, 600)

    asyncio.run(exercise())
