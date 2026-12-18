"""ASGI application entry point and process health route."""

import asyncio
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from api.auth.config import AuthConfigurationError, load_auth_settings
from api.auth.oidc import OidcProvider
from api.auth.routes import CALLBACK_PATH, AuthRuntime, auth_router
from api.auth.store import (
    AuthStoreUnavailable,
    InMemoryAuthStore,
    ManagedStoreFactory,
    bind_auth_store,
)
from api.auth.telemetry import Outcome, configure_auth_logging, record_outcome
from api.pages import pages_router

_API_DIRECTORY = Path(__file__).resolve().parent
_FRONTEND_ROOT = _API_DIRECTORY.parents[1] / "frontend"
_FRONTEND_DIST = _FRONTEND_ROOT / "dist"


class ApiSettings(BaseSettings):
    """Configure API documentation and the private application home."""

    model_config = SettingsConfigDict(env_prefix="LOGIN_TEST_")
    enable_api_docs: bool = False
    home_document: Path | None = None


async def _expire_local_records(
    store: InMemoryAuthStore, interval: int,
) -> None:
    while True:
        await asyncio.sleep(interval)
        await store.expire()


def create_app(
    managed_store_factory: ManagedStoreFactory | None = None,
    *,
    frontend_dist: Path = _FRONTEND_DIST,
    protected_pages: Mapping[str, Path] | None = None,
) -> FastAPI:
    """Build the API and bind auth independently of public health."""
    api_settings = ApiSettings()
    try:
        auth_settings = load_auth_settings()
    except AuthConfigurationError:
        auth_settings = None

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        cleanup = None
        if auth_settings is not None:
            try:
                provider = OidcProvider(auth_settings)
                store = await bind_auth_store(
                    auth_settings, managed_store_factory,
                )
                application.state.auth_runtime = AuthRuntime(
                    auth_settings, store, provider,
                )
                if isinstance(store, InMemoryAuthStore):
                    interval = min(
                        auth_settings.attempt_lifetime_seconds,
                        auth_settings.session_lifetime_seconds, 60,
                    )
                    cleanup = asyncio.create_task(
                        _expire_local_records(store, interval)
                    )
            except AuthConfigurationError:
                record_outcome(Outcome.APPLICATION_FAILURE)
            except AuthStoreUnavailable:
                record_outcome(Outcome.STORE_FAILURE)
        try:
            yield
        finally:
            application.state.auth_runtime = None
            if cleanup is not None:
                cleanup.cancel()
                with suppress(asyncio.CancelledError):
                    await cleanup

    configure_auth_logging()
    application = FastAPI(
        lifespan=lifespan,
        docs_url="/docs" if api_settings.enable_api_docs else None,
        redoc_url="/redoc" if api_settings.enable_api_docs else None,
        openapi_url="/openapi.json" if api_settings.enable_api_docs else None,
        redirect_slashes=False,
    )
    application.state.auth_runtime = None
    login_path = auth_settings.login_path if auth_settings else "/login"
    home_path = auth_settings.home_path if auth_settings else "/"
    callback_path = (
        auth_settings.callback_path if auth_settings else CALLBACK_PATH
    )
    application.state.login_path = login_path
    application.include_router(auth_router(callback_path))
    application.include_router(health_router)
    documents: dict[str, Path | None] = {
        home_path: api_settings.home_document, **(protected_pages or {}),
    }
    reserved_paths = {callback_path, "/api/auth/login", "/api/health"}
    if api_settings.enable_api_docs:
        reserved_paths.update({
            "/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json",
        })
    if reserved_paths.intersection({login_path, *documents}):
        raise ValueError("Page paths must not overlap existing API routes.")
    if login_path in documents:
        raise ValueError("Login must not be registered as a protected page.")
    public_directories = (_FRONTEND_ROOT.resolve(), frontend_dist.resolve())
    if any(
        document is not None
        and any(
            document.resolve().is_relative_to(directory)
            for directory in public_directories
        )
        for document in documents.values()
    ):
        raise ValueError("Protected documents must be outside the frontend.")
    application.include_router(pages_router(
        login_path=login_path,
        home_path=home_path,
        login_document=frontend_dist / "index.html",
        protected_pages=documents,
    ))
    assets = frontend_dist / "assets"
    if assets.is_dir():
        application.mount("/assets", StaticFiles(directory=assets))
    return application


class HealthResponse(BaseModel):
    """Report that the API process is responding."""

    status: Literal["ok"]


health_router = APIRouter()


@health_router.get(
    "/api/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check API process health",
    description="Respond without checking sessions or identity providers.",
    tags=["health"],
)
async def health() -> HealthResponse:
    """Return the process health status."""
    return HealthResponse(status="ok")


app = create_app()
