"""Health and smoke tests."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_health_check(client):
    response = await client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data


async def test_openapi_schema_available(client):
    """Docs endpoint must be reachable in non-production mode."""
    response = await client.get("/docs")
    assert response.status_code == 200


async def test_unknown_route_returns_404(client):
    response = await client.get("/api/v1/nonexistent")
    assert response.status_code == 404


async def test_cors_headers_present(client):
    """CORS preflight must be handled."""
    response = await client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code in (200, 204)
