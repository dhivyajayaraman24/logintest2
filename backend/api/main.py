"""ASGI application entry point and process health route."""

from typing import Literal

from fastapi import FastAPI, status
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    """Configure optional API documentation."""

    model_config = SettingsConfigDict(env_prefix="LOGIN_TEST_")
    enable_api_docs: bool = False


settings = ApiSettings()
app = FastAPI(
    docs_url="/docs" if settings.enable_api_docs else None,
    redoc_url="/redoc" if settings.enable_api_docs else None,
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
)


class HealthResponse(BaseModel):
    """Report that the API process is responding."""

    status: Literal["ok"]


@app.get(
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
