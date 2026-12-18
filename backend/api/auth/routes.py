"""Own the browser OIDC handoff, return and session issuance."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.cookies import CookieError
from math import ceil
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse

from api.auth.config import AuthSettings
from api.auth.entitlement import has_application_grant
from api.auth.models import SignInAttempt
from api.auth.oidc import OidcProvider, ProviderFailure
from api.auth.store import (
    AuthStore,
    AuthStoreUnavailable,
    AuthStoreWriteRejected,
)
from api.auth.telemetry import Outcome, record_outcome

CALLBACK_PATH = "/auth/callback"
REDIRECT_STATUS = status.HTTP_303_SEE_OTHER
_OPAQUE_VALUE = re.compile(r"[A-Za-z0-9_-]{43}")
_INCOMPLETE_ERRORS = frozenset({
    "access_denied", "interaction_required", "login_required",
    "consent_required", "account_selection_required",
})


@dataclass(frozen=True)
class AuthRuntime:
    """Group dependencies bound to one application instance."""

    settings: AuthSettings
    store: AuthStore
    provider: OidcProvider


async def get_auth_runtime(request: Request) -> AuthRuntime | None:
    """Retrieve initialized auth services, if available."""
    return request.app.state.auth_runtime


Runtime = Annotated[AuthRuntime | None, Depends(get_auth_runtime)]


def _redirect(location: str) -> RedirectResponse:
    return RedirectResponse(location, status_code=REDIRECT_STATUS, headers={
        "Cache-Control": "no-store",
        "Pragma": "no-cache",
        "Referrer-Policy": "no-referrer",
    })


def _retry(login_path: str, outcome: Outcome) -> RedirectResponse:
    record_outcome(outcome)
    return _redirect(f"{login_path}?retry=1")


def _attempt_cookie_path(settings: AuthSettings) -> str:
    if settings.attempt_cookie_name.lower().startswith("__host-"):
        return "/"
    return settings.callback_path


def _cookie_policy(settings: AuthSettings) -> dict:
    return {
        "secure": settings.cookie_secure,
        "httponly": settings.cookie_http_only,
        "samesite": settings.cookie_same_site,
    }


def _max_age(expires_at: datetime) -> int:
    return max(0, ceil((expires_at - datetime.now(UTC)).total_seconds()))


async def start_login(request: Request, runtime: Runtime) -> RedirectResponse:
    """Persist a new browser-bound attempt and redirect to hosted login."""
    if runtime is None:
        return _retry(
            request.app.state.login_path, Outcome.APPLICATION_FAILURE,
        )
    settings = runtime.settings
    if (
        request.headers.get("sec-fetch-mode", "navigate") != "navigate"
        or request.headers.get("sec-fetch-dest", "document") != "document"
    ):
        return _retry(settings.login_path, Outcome.INCOMPLETE)
    try:
        attempt = SignInAttempt(
            browser_binding=token_urlsafe(32),
            state=token_urlsafe(32),
            nonce=token_urlsafe(32),
            pkce_verifier=token_urlsafe(64),
            expires_at=datetime.now(UTC) + timedelta(
                seconds=settings.attempt_lifetime_seconds
            ),
        )
        location = await runtime.provider.authorization_url(attempt)
        await runtime.store.start_attempt(attempt)
        response = _redirect(location)
        response.set_cookie(
            settings.attempt_cookie_name, attempt.browser_binding,
            path=_attempt_cookie_path(settings),
            max_age=_max_age(attempt.expires_at), **_cookie_policy(settings),
        )
    except (AuthStoreUnavailable, AuthStoreWriteRejected):
        return _retry(settings.login_path, Outcome.STORE_FAILURE)
    except ProviderFailure:
        return _retry(settings.login_path, Outcome.PROVIDER_FAILURE)
    except (CookieError, OSError, OverflowError, ValueError):
        return _retry(settings.login_path, Outcome.APPLICATION_FAILURE)
    return response


async def _complete_login(
    request: Request, runtime: AuthRuntime, attempt: SignInAttempt,
) -> RedirectResponse:
    settings = runtime.settings
    issuers = request.query_params.getlist("iss")
    if issuers and issuers != [settings.issuer]:
        return _retry(settings.login_path, Outcome.INCOMPLETE)
    errors = request.query_params.getlist("error")
    if errors:
        outcome = Outcome.INCOMPLETE
        if len(errors) == 1 and errors[0] not in _INCOMPLETE_ERRORS:
            outcome = Outcome.PROVIDER_FAILURE
        return _retry(settings.login_path, outcome)
    codes = request.query_params.getlist("code")
    if len(codes) != 1 or not codes[0].strip():
        return _retry(settings.login_path, Outcome.INCOMPLETE)
    claims = await runtime.provider.exchange_code(codes[0], attempt)
    if not has_application_grant(claims, settings):
        return _retry(settings.login_path, Outcome.GRANT_DENIED)
    session = await runtime.store.create_session(
        issuer=settings.issuer, subject=claims["sub"], entitled=True,
        expires_at=datetime.now(UTC) + timedelta(
            seconds=settings.session_lifetime_seconds
        ),
    )
    response = _redirect(settings.home_path)
    response.set_cookie(
        settings.session_cookie_name, session.session_id, path="/",
        max_age=_max_age(session.expires_at), **_cookie_policy(settings),
    )
    record_outcome(Outcome.SUCCESS)
    return response


async def login_callback(
    request: Request, runtime: Runtime,
) -> RedirectResponse:
    """Consume matching state before handling any provider response."""
    if runtime is None:
        return _retry(
            request.app.state.login_path, Outcome.APPLICATION_FAILURE,
        )
    settings = runtime.settings
    states = request.query_params.getlist("state")
    binding = request.cookies.get(settings.attempt_cookie_name, "")
    if (
        len(states) != 1 or not _OPAQUE_VALUE.fullmatch(states[0])
        or not _OPAQUE_VALUE.fullmatch(binding)
    ):
        return _retry(settings.login_path, Outcome.INCOMPLETE)
    attempt = None
    try:
        attempt = await runtime.store.consume_attempt(states[0], binding)
        if attempt is None:
            return _retry(settings.login_path, Outcome.INCOMPLETE)
        response = await _complete_login(request, runtime, attempt)
    except (AuthStoreUnavailable, AuthStoreWriteRejected):
        response = _retry(settings.login_path, Outcome.STORE_FAILURE)
    except ProviderFailure:
        response = _retry(settings.login_path, Outcome.PROVIDER_FAILURE)
    except (CookieError, OverflowError, ValueError):
        response = _retry(settings.login_path, Outcome.APPLICATION_FAILURE)
    if attempt is not None:
        response.delete_cookie(
            settings.attempt_cookie_name, path=_attempt_cookie_path(settings),
            **_cookie_policy(settings),
        )
    return response


def auth_router(callback_path: str) -> APIRouter:
    """Mount browser routes using the registered callback path."""
    router = APIRouter(tags=["auth"])
    for path, endpoint in (
        ("/api/auth/login", start_login), (callback_path, login_callback),
    ):
        router.add_api_route(
            path, endpoint, methods=["GET"], status_code=REDIRECT_STATUS,
            response_class=RedirectResponse,
        )
    return router
