"""Serve page documents only after FastAPI makes the routing decision."""

from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path

from fastapi import APIRouter, Request, status
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from api.auth.session import ActiveSession

_PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
}
_RETRY_MARKER = '<meta name="login-retry" content="1">'


def _redirect(path: str) -> RedirectResponse:
    return RedirectResponse(
        path, status_code=status.HTTP_303_SEE_OTHER, headers=_PAGE_HEADERS,
    )


def _unavailable_document() -> PlainTextResponse:
    return PlainTextResponse(
        "Page unavailable.",
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        headers=_PAGE_HEADERS,
    )


async def _document(path: Path | None, *, head_fragment: str = "") -> Response:
    if path is None:
        return _unavailable_document()
    try:
        html = await run_in_threadpool(path.read_text, encoding="utf-8")
    except (OSError, UnicodeError):
        return _unavailable_document()
    if head_fragment:
        html = html.replace("</head>", f"{head_fragment}</head>", 1)
    return HTMLResponse(html, headers=_PAGE_HEADERS)


def _protected_page(
    login_path: str, document: Path | None,
) -> Callable[..., Awaitable[Response]]:
    async def serve(session: ActiveSession) -> Response:
        if session is None:
            return _redirect(login_path)
        return await _document(document)

    return serve


def pages_router(
    *,
    login_path: str,
    home_path: str,
    login_document: Path,
    protected_pages: Mapping[str, Path | None],
) -> APIRouter:
    """Register only explicit page routes, without an SPA fallback."""
    router = APIRouter(include_in_schema=False)

    @router.api_route(login_path, methods=["GET", "HEAD"])
    async def login(request: Request, session: ActiveSession) -> Response:
        if session is not None:
            return _redirect(home_path)
        retry = request.query_params.getlist("retry") == ["1"]
        head_fragment = _RETRY_MARKER if retry else ""
        if request.headers.get("X-Login-Shell-Mode") == "vite":
            return HTMLResponse(
                head_fragment,
                headers={**_PAGE_HEADERS, "X-Login-Shell-Fragment": "1"},
            )
        return await _document(login_document, head_fragment=head_fragment)

    for path, document in protected_pages.items():
        router.add_api_route(
            path, _protected_page(login_path, document),
            methods=["GET", "HEAD"],
        )
    return router
