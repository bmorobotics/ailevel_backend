"""
Auth endpoint tests.

Covers: register, login, token refresh, /me, logout.
"""

import pytest

# ---------------------------------------------------------------------------
# POST /api/v1/auth/register
# ---------------------------------------------------------------------------


async def test_register_success(client):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "new@example.com",
            "password": "StrongPass1!",
            "cefr_level": "B1",
            "interests": ["technology", "science"],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


async def test_register_saves_interests(client, db):
    """Interests are persisted in user_interests table."""
    from sqlalchemy import select
    from app.models.article import UserInterest

    await client.post(
        "/api/v1/auth/register",
        json={
            "email": "interests@example.com",
            "password": "StrongPass1!",
            "cefr_level": "A2",
            "interests": ["sports", "health", "business"],
        },
    )
    result = await db.execute(
        select(UserInterest).where(UserInterest.topic.in_(["sports", "health", "business"]))
    )
    saved = result.scalars().all()
    assert len(saved) == 3


async def test_register_duplicate_email(client, test_user):
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": test_user.email, "password": "AnotherPass1!"},
    )
    assert response.status_code == 400
    assert "already registered" in response.json()["detail"].lower()


async def test_register_invalid_email(client):
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "StrongPass1!"},
    )
    assert response.status_code == 422


async def test_register_missing_password(client):
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "test@example.com"},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# POST /api/v1/auth/login
# ---------------------------------------------------------------------------


async def test_login_success(client, test_user):
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": test_user.email, "password": "Secret123!"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


async def test_login_wrong_password(client, test_user):
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": test_user.email, "password": "WrongPassword!"},
    )
    assert response.status_code == 401
    assert "invalid" in response.json()["detail"].lower()


async def test_login_unknown_email(client):
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "whatever"},
    )
    assert response.status_code == 401


async def test_login_invalid_email_format(client):
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "badformat", "password": "whatever"},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# POST /api/v1/auth/refresh
# ---------------------------------------------------------------------------


async def test_refresh_with_valid_token(client, test_user):
    # First login to obtain a refresh token
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": test_user.email, "password": "Secret123!"},
    )
    refresh_token = login.json()["refresh_token"]

    response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )
    assert response.status_code == 200
    assert "access_token" in response.json()


async def test_refresh_with_access_token_rejected(client, access_token):
    """Passing an access token as a refresh token must be rejected."""
    response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": access_token}
    )
    assert response.status_code == 401


async def test_refresh_with_garbage_token(client):
    response = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": "not.a.jwt"}
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# GET /api/v1/auth/me
# ---------------------------------------------------------------------------


async def test_me_returns_user_profile(client, test_user, auth_headers):
    response = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == test_user.email
    assert data["cefr_level"] == test_user.cefr_level


async def test_me_unauthenticated(client):
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401


async def test_me_invalid_token(client):
    response = await client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer garbage.token.here"}
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# POST /api/v1/auth/logout
# ---------------------------------------------------------------------------


async def test_logout(client, auth_headers):
    response = await client.post("/api/v1/auth/logout", headers=auth_headers)
    assert response.status_code == 200
