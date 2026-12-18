"""Exercise the auth persistence port with the local fake."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from api.auth.models import SignInAttempt
from api.auth.store import AuthStore, AuthStoreWriteRejected, InMemoryAuthStore

START = datetime(2026, 1, 1, tzinfo=UTC)
LIFETIME = timedelta(minutes=1)


def test_attempt_checks_binding_and_consumes_once() -> None:
    """FEAT-001 / TASK-001 / AC-001: Only one bound consume succeeds."""

    async def exercise() -> None:
        store: AuthStore = InMemoryAuthStore(lambda: START)
        attempt = SignInAttempt(
            browser_binding="test-browser",
            state="test-state",
            nonce="test-nonce",
            pkce_verifier="test-verifier",
            expires_at=START + LIFETIME,
        )
        await store.start_attempt(attempt)
        with pytest.raises(AuthStoreWriteRejected):
            await store.start_attempt(attempt)

        invalid = await store.consume_attempt(attempt.state, "other-browser")
        if invalid is not None:
            raise AssertionError("A mismatched browser consumed the attempt.")

        results = await asyncio.gather(
            store.consume_attempt(attempt.state, attempt.browser_binding),
            store.consume_attempt(attempt.state, attempt.browser_binding),
        )
        if results.count(attempt) != 1 or results.count(None) != 1:
            raise AssertionError("Exactly one bound callback must succeed.")

    asyncio.run(exercise())


def test_attempt_expires_at_deadline() -> None:
    """FEAT-001 / TASK-001 / AC-001: An expired attempt cannot be used."""

    async def exercise() -> None:
        now = START
        store: AuthStore = InMemoryAuthStore(lambda: now)
        attempt = SignInAttempt(
            browser_binding="test-browser",
            state="test-state",
            nonce="test-nonce",
            pkce_verifier="test-verifier",
            expires_at=START + LIFETIME,
        )
        await store.start_attempt(attempt)
        now = attempt.expires_at
        expired = await store.consume_attempt(
            attempt.state, attempt.browser_binding
        )
        if expired is not None:
            raise AssertionError("The attempt must expire at its deadline.")
        with pytest.raises(AuthStoreWriteRejected):
            await store.start_attempt(attempt)
        now = START
        if await store.consume_attempt(attempt.state, attempt.browser_binding):
            raise AssertionError("Consumption must remove the expired record.")

    asyncio.run(exercise())


def test_sessions_resolve_only_while_active() -> None:
    """FEAT-001 / TASK-001 / AC-001: Resolve live IDs and remove expiry."""

    async def exercise() -> None:
        now = START
        store: AuthStore = InMemoryAuthStore(lambda: now)
        identity = {"issuer": "https://id.example.test", "subject": "person"}
        session = await store.create_session(
            **identity, entitled=True, expires_at=START + LIFETIME
        )
        other = await store.create_session(
            **identity, entitled=True, expires_at=START + LIFETIME
        )
        if session.session_id == other.session_id:
            raise AssertionError("Every session must have a fresh ID.")
        if await store.resolve_session(session.session_id) != session:
            raise AssertionError("A live session should resolve by its ID.")
        await store.delete_session(other.session_id)
        if await store.resolve_session(other.session_id) is not None:
            raise AssertionError("A deleted session must not resolve.")

        now = session.expires_at
        if await store.resolve_session(session.session_id) is not None:
            raise AssertionError("The session must expire at its deadline.")
        with pytest.raises(AuthStoreWriteRejected):
            await store.create_session(
                **identity, entitled=True, expires_at=now
            )
        now = START
        if await store.resolve_session(session.session_id) is not None:
            raise AssertionError("Resolution must remove the expired record.")

    asyncio.run(exercise())
