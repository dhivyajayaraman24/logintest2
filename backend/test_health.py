"""Test the public health endpoint through the ASGI app."""

import asyncio

from fastapi import status
from httpx import ASGITransport, AsyncClient

from api.main import app


def test_health_is_public() -> None:
    """FEAT-001 / TASK-001 / AC-001: Check public health status and JSON."""

    async def request_health() -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            response = await client.get("/api/health")

        if response.status_code != status.HTTP_200_OK:
            raise AssertionError(f"Unexpected status: {response.status_code}")
        payload = response.json()
        if payload != {"status": "ok"}:
            raise AssertionError(f"Unexpected health payload: {payload!r}")

    asyncio.run(request_health())
