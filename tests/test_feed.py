"""
Feed endpoint tests.

GET /api/v1/feed
GET /api/v1/feed/trending
GET /api/v1/feed/fresh
"""

import pytest


# ---------------------------------------------------------------------------
# Authentication guard
# ---------------------------------------------------------------------------


async def test_feed_requires_auth(client):
    assert (await client.get("/api/v1/feed")).status_code == 401


async def test_trending_requires_auth(client):
    assert (await client.get("/api/v1/feed/trending")).status_code == 401


async def test_fresh_requires_auth(client):
    assert (await client.get("/api/v1/feed/fresh")).status_code == 401


# ---------------------------------------------------------------------------
# Empty feed
# ---------------------------------------------------------------------------


async def test_feed_empty_when_no_articles(client, auth_headers):
    """Feed returns an empty list when no articles are in the DB."""
    response = await client.get("/api/v1/feed", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    assert data["next_cursor"] is None


# ---------------------------------------------------------------------------
# Feed with content
# ---------------------------------------------------------------------------


async def test_feed_returns_article(client, auth_headers, test_article_version):
    """Feed returns articles that have a version matching the user level."""
    response = await client.get(
        "/api/v1/feed", headers=auth_headers, params={"level": "B1"}
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 1
    item = items[0]
    assert item["title"] == test_article_version.title_simplified
    assert item["topic"] == "science"
    assert "B1" in item["available_levels"]


async def test_feed_topic_filter(client, auth_headers, test_article_version):
    """topic= query param filters by article topic."""
    # Matching topic
    resp_match = await client.get(
        "/api/v1/feed", headers=auth_headers, params={"topic": "science"}
    )
    assert resp_match.status_code == 200
    assert len(resp_match.json()["items"]) == 1

    # Non-matching topic
    resp_miss = await client.get(
        "/api/v1/feed", headers=auth_headers, params={"topic": "sports"}
    )
    assert resp_miss.status_code == 200
    assert len(resp_miss.json()["items"]) == 0


async def test_feed_level_filter_no_match(client, auth_headers, test_article_version):
    """Feed returns nothing when no article_version exists for the requested level."""
    response = await client.get(
        "/api/v1/feed", headers=auth_headers, params={"level": "A1"}
    )
    assert response.status_code == 200
    assert response.json()["items"] == []


async def test_feed_cursor_present_when_more_results(client, auth_headers, db):
    """next_cursor is set when there are more pages."""
    from datetime import timezone
    from app.models.article import Article, ArticleScore, ArticleVersion
    from app.models.enums import ArticleStatus
    import datetime

    # Insert 3 articles each with a B1 version and score
    for i in range(3):
        art = Article(
            source_url=f"https://example.com/{i}",
            url_hash="b" * 63 + str(i),
            title_original=f"Article {i}",
            source_name="Test",
            topic="technology",
            status=ArticleStatus.READY,
            published_at=datetime.datetime.now(timezone.utc),
        )
        db.add(art)
        await db.flush()
        db.add(ArticleScore(article_id=art.id, global_score=0.5 + i * 0.1))
        db.add(ArticleVersion(
            article_id=art.id,
            cefr_level="B1",
            title_simplified=f"Article {i} (B1)",
            body_simplified="Body text.",
            word_count=2,
            prompt_version="v1",
        ))
    await db.commit()

    # Request only 2 items
    response = await client.get(
        "/api/v1/feed", headers=auth_headers, params={"level": "B1", "limit": 2}
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["items"]) == 2
    assert data["next_cursor"] is not None


async def test_feed_cached_response(client, auth_headers, fake_redis, test_article_version):
    """Second identical request is served from Redis cache."""
    params = {"level": "B1"}
    r1 = await client.get("/api/v1/feed", headers=auth_headers, params=params)
    r2 = await client.get("/api/v1/feed", headers=auth_headers, params=params)

    assert r1.status_code == 200
    assert r2.status_code == 200
    # Both responses are identical
    assert r1.json() == r2.json()
    # At least one cache key was written
    keys = await fake_redis.keys("*:feed:*")
    assert len(keys) >= 1
