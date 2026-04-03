"""
Shared test fixtures.

Requirements:
  - PostgreSQL running and accessible via TEST_DATABASE_URL
    (default: postgresql+asyncpg://test:test@localhost:5432/ailevel_test)
  - fakeredis replaces Redis — no real Redis needed

Each test function gets:
  - A fresh DB (tables created at setup, dropped at teardown)
  - A FakeRedis instance patched into app.database._redis
  - An AsyncClient wired to the FastAPI app via ASGI transport
"""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone

import pytest
from fakeredis.aioredis import FakeRedis
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.database as db_module
from app.api.v1.auth import create_token, hash_password
from app.database import Base, get_db
from app.main import app
from app.models.article import Article, ArticleScore, ArticleVersion, UserInterest
from app.models.enums import ArticleStatus
from app.models.reading import Quiz, UserReadingHistory
from app.models.user import User

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://test:test@localhost:5432/ailevel_test",
)

# 64-char hex string used as a placeholder url_hash in fixtures
_FAKE_HASH = "a" * 64


# ---------------------------------------------------------------------------
# Database fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
async def engine():
    """Create all tables before the test, drop them after."""
    _engine = create_async_engine(TEST_DB_URL, echo=False)
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield _engine
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await _engine.dispose()


@pytest.fixture
async def db(engine) -> AsyncGenerator[AsyncSession, None]:
    """Function-scoped async session.  Shared between fixtures and the app."""
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session


# ---------------------------------------------------------------------------
# Redis fixture
# ---------------------------------------------------------------------------


@pytest.fixture
async def fake_redis() -> AsyncGenerator[FakeRedis, None]:
    """Patch app.database._redis with an in-process FakeRedis instance."""
    redis = FakeRedis(decode_responses=True)
    original = db_module._redis
    db_module._redis = redis
    yield redis
    await redis.aclose()
    db_module._redis = original


# ---------------------------------------------------------------------------
# HTTP client fixture
# ---------------------------------------------------------------------------


@pytest.fixture
async def client(db: AsyncSession, fake_redis: FakeRedis) -> AsyncGenerator[AsyncClient, None]:
    """AsyncClient backed by the FastAPI app with overridden DB and Redis."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# User / auth helpers
# ---------------------------------------------------------------------------


@pytest.fixture
async def test_user(db: AsyncSession) -> User:
    user = User(
        email="user@example.com",
        password_hash=hash_password("Secret123!"),
        full_name="Test User",
        cefr_level="B1",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest.fixture
def access_token(test_user: User) -> str:
    return create_token(
        {"sub": str(test_user.id), "type": "access"},
        timedelta(minutes=30),
    )


@pytest.fixture
def auth_headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


# ---------------------------------------------------------------------------
# Article / content helpers
# ---------------------------------------------------------------------------


@pytest.fixture
async def test_article(db: AsyncSession) -> Article:
    """A READY article with an ArticleScore (required for feed SQL)."""
    article = Article(
        source_url="https://example.com/article/1",
        url_hash=_FAKE_HASH,
        title_original="Scientists Discover New Species",
        body_original="Researchers have found a new deep-sea fish species.",
        source_name="Science Daily",
        topic="science",
        status=ArticleStatus.READY,
        published_at=datetime.now(timezone.utc),
    )
    db.add(article)
    await db.flush()

    db.add(ArticleScore(article_id=article.id, global_score=0.75))
    await db.commit()
    await db.refresh(article)
    return article


@pytest.fixture
async def test_article_version(db: AsyncSession, test_article: Article) -> ArticleVersion:
    version = ArticleVersion(
        article_id=test_article.id,
        cefr_level="B1",
        title_simplified="New Deep-Sea Fish Found",
        body_simplified="Scientists found a new type of fish that lives very deep in the ocean.",
        word_count=13,
        prompt_version="v1",
    )
    db.add(version)
    await db.commit()
    await db.refresh(version)
    return version


@pytest.fixture
async def test_quiz(db: AsyncSession, test_article: Article) -> Quiz:
    questions = [
        {
            "id": "q1",
            "type": "multiple_choice",
            "question": "What did scientists discover?",
            "options": ["A new fish", "A new planet", "A new metal", "A new plant"],
            "correct_answer": 0,
            "explanation": "The article states that a new deep-sea fish was found.",
        },
        {
            "id": "q2",
            "type": "multiple_choice",
            "question": "Where does the fish live?",
            "options": ["Mountains", "Deep ocean", "Rainforest", "Desert"],
            "correct_answer": 1,
            "explanation": "The fish lives in deep-sea environments.",
        },
    ]
    quiz = Quiz(article_id=test_article.id, cefr_level="B1", questions=questions)
    db.add(quiz)
    await db.commit()
    await db.refresh(quiz)
    return quiz
