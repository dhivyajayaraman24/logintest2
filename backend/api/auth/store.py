"""Define the auth persistence port and its explicit local fake."""

from asyncio import Lock
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from hmac import compare_digest
from secrets import token_urlsafe
from typing import Protocol

from api.auth.config import AuthSettings
from api.auth.models import ApplicationSession, SignInAttempt


class AuthStoreUnavailable(RuntimeError):
    """Report storage failure; callers must not authorize or retry a grant."""


class AuthStoreWriteRejected(Exception):
    """Report an expected write rejection, not an outage or invalid data."""


class AuthStore(Protocol):
    """Persist confidential auth data with expiry and no token retention.

    Managed adapters must enforce expiry even without a request, apply the
    approved retention and encryption policy, and report outages via
    AuthStoreUnavailable with a sanitized message.
    """

    async def start_attempt(self, attempt: SignInAttempt) -> None:
        """Insert an unexpired attempt without overwriting existing state.

        Raise AuthStoreWriteRejected for duplicate live state or an
        attempt at or past its expiry.
        """
        ...

    async def consume_attempt(
        self, state: str, browser_binding: str
    ) -> SignInAttempt | None:
        """Atomically validate state, binding, and expiry, then delete.

        A wrong binding cannot consume a live attempt. An expired attempt
        must never be returned, and at most one valid consumer can win.
        """
        ...

    async def create_session(
        self,
        *,
        issuer: str,
        subject: str,
        entitled: bool,
        expires_at: datetime,
    ) -> ApplicationSession:
        """Persist validated identity under a freshly generated opaque ID.

        Raise AuthStoreWriteRejected if the session is at or past its
        expiry.
        """
        ...

    async def resolve_session(
        self, session_id: str
    ) -> ApplicationSession | None:
        """Return an unexpired session, not an authorization decision."""
        ...

    async def delete_session(self, session_id: str) -> None:
        """Remove a session if present."""
        ...

    async def expire(self) -> None:
        """Purge expired records unless the backing store handles TTL."""
        ...


class InMemoryAuthStore:
    """Provide one event loop with an opt-in local/test store, not hosted."""

    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock if clock is not None else self._utc_now
        self._lock = Lock()
        self._attempts: dict[str, SignInAttempt] = {}
        self._sessions: dict[str, ApplicationSession] = {}

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(UTC)

    def _purge_expired(self, now: datetime) -> None:
        for records in (self._attempts, self._sessions):
            expired = [
                key for key, record in records.items()
                if record.expires_at <= now
            ]
            for key in expired:
                del records[key]

    async def start_attempt(self, attempt: SignInAttempt) -> None:
        """Store a live attempt under its unique state."""
        async with self._lock:
            now = self._clock()
            self._purge_expired(now)
            if attempt.expires_at <= now or attempt.state in self._attempts:
                raise AuthStoreWriteRejected("Cannot start sign-in attempt.")
            self._attempts[attempt.state] = attempt

    async def consume_attempt(
        self, state: str, browser_binding: str
    ) -> SignInAttempt | None:
        """Return and remove only a live attempt with a matching binding."""
        async with self._lock:
            self._purge_expired(self._clock())
            attempt = self._attempts.get(state)
            if attempt is None or not compare_digest(
                attempt.browser_binding.encode(), browser_binding.encode()
            ):
                return None
            return self._attempts.pop(state)

    async def create_session(
        self,
        *,
        issuer: str,
        subject: str,
        entitled: bool,
        expires_at: datetime,
    ) -> ApplicationSession:
        """Store a live session under a random URL-safe identifier."""
        async with self._lock:
            now = self._clock()
            self._purge_expired(now)
            session_id = token_urlsafe(32)
            while session_id in self._sessions:
                session_id = token_urlsafe(32)
            session = ApplicationSession(
                session_id=session_id,
                issuer=issuer,
                subject=subject,
                entitled=entitled,
                expires_at=expires_at,
            )
            if session.expires_at <= now:
                raise AuthStoreWriteRejected(
                    "Cannot create an expired session."
                )
            self._sessions[session_id] = session
            return session

    async def resolve_session(
        self, session_id: str
    ) -> ApplicationSession | None:
        """Return the session only while its expiry is in the future."""
        async with self._lock:
            self._purge_expired(self._clock())
            return self._sessions.get(session_id)

    async def delete_session(self, session_id: str) -> None:
        """Remove the indicated session, if it exists."""
        async with self._lock:
            self._purge_expired(self._clock())
            self._sessions.pop(session_id, None)

    async def expire(self) -> None:
        """Remove both kinds of records at or past their expiry."""
        async with self._lock:
            self._purge_expired(self._clock())


ManagedStoreFactory = Callable[[AuthSettings], Awaitable[AuthStore]]


async def bind_auth_store(
    settings: AuthSettings,
    managed_factory: ManagedStoreFactory | None = None,
) -> AuthStore:
    """Bind once per app; never fall back if a managed binding fails.

    Supply the platform-approved adapter in application wiring after
    ARC-OQ-003 and apply approved data and encryption policies before hosted
    use. The adapter resolves the configured binding and managed credentials.
    """
    if settings.store_binding == "memory":
        if settings.environment in {"local", "test"}:
            return InMemoryAuthStore()
    elif managed_factory is not None:
        try:
            store = await managed_factory(settings)
        except (AuthStoreUnavailable, OSError):
            raise AuthStoreUnavailable("Auth store unavailable.") from None
        if not isinstance(store, InMemoryAuthStore):
            return store
    raise AuthStoreUnavailable("Auth store unavailable.")
