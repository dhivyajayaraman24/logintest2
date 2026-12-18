"""Resolve cookie-backed sessions for protected pages and APIs."""

from datetime import UTC, datetime
from logging import getLogger
from typing import Annotated

from fastapi import Depends, Request

from api.auth.models import ApplicationSession
from api.auth.routes import Runtime
from api.auth.store import AuthStore, AuthStoreUnavailable

_LOGGER = getLogger("uvicorn.error.auth.platform")


class _UnexpectedSessionLookupError(RuntimeError):
    """Identify an adapter failure outside the store's outage contract."""


async def _resolve_session(
    store: AuthStore, session_id: str,
) -> ApplicationSession | None:
    try:
        return await store.resolve_session(session_id)
    except AuthStoreUnavailable:
        raise
    except Exception as error:
        raise _UnexpectedSessionLookupError from error


async def get_active_session(
    request: Request, runtime: Runtime,
) -> ApplicationSession | None:
    """Return an entitled, unexpired session for the supplied opaque ID."""
    if runtime is None:
        return None
    session_id = request.cookies.get(runtime.settings.session_cookie_name)
    if not session_id:
        return None

    try:
        session = await _resolve_session(runtime.store, session_id)
    except AuthStoreUnavailable:
        _LOGGER.warning("Application session store unavailable.")
        return None
    except _UnexpectedSessionLookupError:
        _LOGGER.error("Unexpected application session store failure.")
        return None

    if (
        isinstance(session, ApplicationSession)
        and session.session_id == session_id
        and session.issuer == runtime.settings.issuer
        and session.entitled is True
        and session.expires_at > datetime.now(UTC)
    ):
        return session
    return None


ActiveSession = Annotated[
    ApplicationSession | None, Depends(get_active_session)
]
