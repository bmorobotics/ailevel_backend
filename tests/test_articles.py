"""
Article endpoint tests.

GET    /api/v1/articles/{id}
POST   /api/v1/articles/{id}/read
POST   /api/v1/articles/{id}/favorite
DELETE /api/v1/articles/{id}/favorite
GET    /api/v1/articles/{id}/quiz
POST   /api/v1/articles/{id}/quiz/submit
"""

import pytest


# ---------------------------------------------------------------------------
# GET /api/v1/articles/{id}
# ---------------------------------------------------------------------------


async def test_get_article_requires_auth(client, test_article):
    response = await client.get(f"/api/v1/articles/{test_article.id}")
    assert response.status_code == 401


async def test_get_article_not_found(client, auth_headers):
    response = await client.get(
        "/api/v1/articles/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert response.status_code == 404


async def test_get_article_no_version_returns_202(client, auth_headers, test_article):
    """When the requested level hasn't been generated yet, API returns 202."""
    response = await client.get(
        f"/api/v1/articles/{test_article.id}",
        headers=auth_headers,
        params={"level": "A1"},
    )
    assert response.status_code == 202


async def test_get_article_success(client, auth_headers, test_article_version, test_article):
    response = await client.get(
        f"/api/v1/articles/{test_article.id}",
        headers=auth_headers,
        params={"level": "B1"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(test_article.id)
    assert data["content"]["level"] == "B1"
    assert data["content"]["title"] == test_article_version.title_simplified
    assert data["topic"] == test_article.topic
    assert "B1" in data["available_levels"]
    assert data["source_name"] == test_article.source_name
    assert data["is_favorite"] is False


async def test_get_article_reading_time_computed(client, auth_headers, test_article_version, test_article):
    """reading_time_min should be at least 1 minute."""
    response = await client.get(
        f"/api/v1/articles/{test_article.id}",
        headers=auth_headers,
        params={"level": "B1"},
    )
    assert response.json()["reading_time_min"] >= 1


# ---------------------------------------------------------------------------
# POST /api/v1/articles/{id}/read
# ---------------------------------------------------------------------------


async def test_mark_read_requires_auth(client, test_article):
    response = await client.post(
        f"/api/v1/articles/{test_article.id}/read",
        json={"level": "B1", "read_percentage": 50.0, "duration_sec": 90},
    )
    assert response.status_code == 401


async def test_mark_read_saves_history(client, auth_headers, test_article, db):
    from sqlalchemy import select
    from app.models.reading import UserReadingHistory

    response = await client.post(
        f"/api/v1/articles/{test_article.id}/read",
        headers=auth_headers,
        json={"level": "B1", "read_percentage": 75.0, "duration_sec": 180},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

    result = await db.execute(
        select(UserReadingHistory).where(
            UserReadingHistory.article_id == test_article.id
        )
    )
    history = result.scalar_one_or_none()
    assert history is not None
    assert float(history.read_percentage) == 75.0
    assert history.read_duration_sec == 180
    assert history.completed is False


async def test_mark_read_90_percent_sets_completed(client, auth_headers, test_article, db):
    from sqlalchemy import select
    from app.models.reading import UserReadingHistory

    await client.post(
        f"/api/v1/articles/{test_article.id}/read",
        headers=auth_headers,
        json={"level": "B1", "read_percentage": 95.0, "duration_sec": 300},
    )
    result = await db.execute(
        select(UserReadingHistory).where(UserReadingHistory.article_id == test_article.id)
    )
    assert result.scalar_one().completed is True


# ---------------------------------------------------------------------------
# POST/DELETE /api/v1/articles/{id}/favorite
# ---------------------------------------------------------------------------


async def test_add_favorite(client, auth_headers, test_article):
    response = await client.post(
        f"/api/v1/articles/{test_article.id}/favorite",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["is_favorite"] is True


async def test_remove_favorite(client, auth_headers, test_article):
    # Add first
    await client.post(
        f"/api/v1/articles/{test_article.id}/favorite", headers=auth_headers
    )
    # Then remove
    response = await client.delete(
        f"/api/v1/articles/{test_article.id}/favorite", headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["is_favorite"] is False


async def test_favorite_reflects_in_article_detail(
    client, auth_headers, test_article, test_article_version
):
    await client.post(
        f"/api/v1/articles/{test_article.id}/favorite", headers=auth_headers
    )
    response = await client.get(
        f"/api/v1/articles/{test_article.id}",
        headers=auth_headers,
        params={"level": "B1"},
    )
    assert response.json()["is_favorite"] is True


# ---------------------------------------------------------------------------
# GET /api/v1/articles/{id}/quiz
# ---------------------------------------------------------------------------


async def test_get_quiz_requires_auth(client, test_article):
    response = await client.get(f"/api/v1/articles/{test_article.id}/quiz")
    assert response.status_code == 401


async def test_get_quiz_not_generated_returns_202(client, auth_headers, test_article):
    """Quiz returns 202 while it's still being generated."""
    response = await client.get(
        f"/api/v1/articles/{test_article.id}/quiz",
        headers=auth_headers,
        params={"level": "B1"},
    )
    assert response.status_code == 202


async def test_get_quiz_success(client, auth_headers, test_quiz, test_article):
    response = await client.get(
        f"/api/v1/articles/{test_article.id}/quiz",
        headers=auth_headers,
        params={"level": "B1"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["article_id"] == str(test_article.id)
    assert len(data["questions"]) == 2
    assert data["questions"][0]["id"] == "q1"


# ---------------------------------------------------------------------------
# POST /api/v1/articles/{id}/quiz/submit
# ---------------------------------------------------------------------------


async def test_submit_quiz_correct_answers(client, auth_headers, test_quiz, test_article):
    response = await client.post(
        f"/api/v1/articles/{test_article.id}/quiz/submit",
        headers=auth_headers,
        params={"level": "B1"},
        json={"answers": [0, 1]},  # both correct
    )
    assert response.status_code == 200
    data = response.json()
    assert data["correct"] == 2
    assert data["total"] == 2
    assert data["score"] == 100.0


async def test_submit_quiz_partial_score(client, auth_headers, test_quiz, test_article):
    response = await client.post(
        f"/api/v1/articles/{test_article.id}/quiz/submit",
        headers=auth_headers,
        params={"level": "B1"},
        json={"answers": [0, 0]},  # first correct, second wrong
    )
    assert response.status_code == 200
    data = response.json()
    assert data["correct"] == 1
    assert data["total"] == 2
    assert data["score"] == 50.0


async def test_submit_quiz_not_found(client, auth_headers, test_article):
    """Submitting to a quiz that doesn't exist returns 404."""
    response = await client.post(
        f"/api/v1/articles/{test_article.id}/quiz/submit",
        headers=auth_headers,
        params={"level": "A1"},
        json={"answers": [0]},
    )
    assert response.status_code == 404
