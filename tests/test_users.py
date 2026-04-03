"""
User profile endpoint tests.

GET  /api/v1/users/me/profile
PUT  /api/v1/users/me/profile
PUT  /api/v1/users/me/level
GET  /api/v1/users/me/interests
PUT  /api/v1/users/me/interests
GET  /api/v1/users/me/progress
GET  /api/v1/users/me/favorites
GET  /api/v1/users/me/history
GET  /api/v1/users/me/streak
"""

import pytest


# ---------------------------------------------------------------------------
# GET /api/v1/users/me/profile
# ---------------------------------------------------------------------------


async def test_get_profile_requires_auth(client):
    assert (await client.get("/api/v1/users/me/profile")).status_code == 401


async def test_get_profile_returns_user_data(client, test_user, auth_headers):
    response = await client.get("/api/v1/users/me/profile", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == test_user.email
    assert data["full_name"] == test_user.full_name
    assert data["cefr_level"] == test_user.cefr_level


# ---------------------------------------------------------------------------
# PUT /api/v1/users/me/profile
# ---------------------------------------------------------------------------


async def test_update_profile_full_name(client, auth_headers):
    response = await client.put(
        "/api/v1/users/me/profile",
        headers=auth_headers,
        json={"full_name": "Updated Name"},
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "Updated Name"


async def test_update_profile_avatar_url(client, auth_headers):
    url = "https://cdn.example.com/avatar.png"
    response = await client.put(
        "/api/v1/users/me/profile",
        headers=auth_headers,
        json={"avatar_url": url},
    )
    assert response.status_code == 200
    assert response.json()["avatar_url"] == url


async def test_update_profile_partial_fields(client, auth_headers, test_user):
    """Only provided fields are updated; others remain unchanged."""
    response = await client.put(
        "/api/v1/users/me/profile",
        headers=auth_headers,
        json={"full_name": "New Name"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["full_name"] == "New Name"
    # Email must remain unchanged
    assert data["email"] == test_user.email


# ---------------------------------------------------------------------------
# PUT /api/v1/users/me/level
# ---------------------------------------------------------------------------


async def test_update_level(client, auth_headers):
    response = await client.put(
        "/api/v1/users/me/level",
        headers=auth_headers,
        json={"cefr_level": "C1"},
    )
    assert response.status_code == 200
    assert response.json()["cefr_level"] == "C1"


async def test_update_level_persisted(client, auth_headers):
    await client.put(
        "/api/v1/users/me/level", headers=auth_headers, json={"cefr_level": "A2"}
    )
    profile = await client.get("/api/v1/users/me/profile", headers=auth_headers)
    assert profile.json()["cefr_level"] == "A2"


# ---------------------------------------------------------------------------
# GET/PUT /api/v1/users/me/interests
# ---------------------------------------------------------------------------


async def test_get_interests_empty(client, auth_headers):
    response = await client.get("/api/v1/users/me/interests", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == []


async def test_update_interests(client, auth_headers):
    topics = ["technology", "science", "health"]
    response = await client.put(
        "/api/v1/users/me/interests",
        headers=auth_headers,
        json={"topics": topics},
    )
    assert response.status_code == 200
    assert sorted(response.json()["topics"]) == sorted(topics)


async def test_update_interests_replaces_previous(client, auth_headers):
    await client.put(
        "/api/v1/users/me/interests",
        headers=auth_headers,
        json={"topics": ["sports"]},
    )
    await client.put(
        "/api/v1/users/me/interests",
        headers=auth_headers,
        json={"topics": ["technology", "science"]},
    )
    resp = await client.get("/api/v1/users/me/interests", headers=auth_headers)
    topics = [i["topic"] for i in resp.json()]
    assert "sports" not in topics
    assert set(topics) == {"technology", "science"}


# ---------------------------------------------------------------------------
# GET /api/v1/users/me/progress
# ---------------------------------------------------------------------------


async def test_get_progress_initial_state(client, auth_headers):
    response = await client.get("/api/v1/users/me/progress", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["streak_days"] == 0
    assert data["total_articles_read"] == 0
    assert data["quiz_avg_score"] is None


# ---------------------------------------------------------------------------
# GET /api/v1/users/me/favorites
# ---------------------------------------------------------------------------


async def test_get_favorites_empty(client, auth_headers):
    response = await client.get("/api/v1/users/me/favorites", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == []


async def test_get_favorites_after_favoriting(client, auth_headers, test_article):
    await client.post(
        f"/api/v1/articles/{test_article.id}/favorite", headers=auth_headers
    )
    response = await client.get("/api/v1/users/me/favorites", headers=auth_headers)
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["article_id"] == str(test_article.id)


# ---------------------------------------------------------------------------
# GET /api/v1/users/me/history
# ---------------------------------------------------------------------------


async def test_get_history_empty(client, auth_headers):
    response = await client.get("/api/v1/users/me/history", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == []


async def test_get_history_after_reading(client, auth_headers, test_article):
    await client.post(
        f"/api/v1/articles/{test_article.id}/read",
        headers=auth_headers,
        json={"level": "B1", "read_percentage": 100.0, "duration_sec": 240},
    )
    response = await client.get("/api/v1/users/me/history", headers=auth_headers)
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["article_id"] == str(test_article.id)
    assert items[0]["level"] == "B1"
    assert items[0]["completed"] is True


# ---------------------------------------------------------------------------
# GET /api/v1/users/me/streak
# ---------------------------------------------------------------------------


async def test_get_streak_initial(client, auth_headers):
    response = await client.get("/api/v1/users/me/streak", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["streak_days"] == 0
    assert "last_active" in data
