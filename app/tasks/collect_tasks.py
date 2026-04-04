import hashlib
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import async_session, get_redis
from app.models.article import Article, ArticleScore
from app.models.enums import TOPICS

logger = logging.getLogger(__name__)


async def collect_newsapi_all(ctx: dict) -> None:
    for category in TOPICS:
        try:
            async with async_session() as db:
                await _collect_category(db, category, ctx)
        except Exception as e:
            logger.error("NewsAPI collect failed for %s: %s", category, e)


async def _collect_category(db: AsyncSession, category: str, ctx: dict = {}, page_size: int = 20) -> None:
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            "https://newsapi.org/v2/top-headlines",
            params={"category": category, "language": "en",
                    "pageSize": page_size, "apiKey": settings.NEWSAPI_KEY},
        )
        response.raise_for_status()

    data = response.json()
    items = data.get("articles", [])
    new_ids = []

    # Get redis for dedup title check
    redis = ctx.get("redis") or await get_redis()

    for item in items:
        url = item.get("url") or ""
        title = item.get("title") or ""
        if not url or not title or url == "https://removed.com":
            continue

        # Stage 1: URL hash dedup (DB)
        url_hash = hashlib.sha256(url.encode()).hexdigest()
        exists = await db.scalar(select(func.count()).where(Article.url_hash == url_hash))
        if exists:
            continue

        # Stage 2: Title similarity dedup (Redis)
        from agents.processors.dedup import is_duplicate  # type: ignore[import]
        try:
            if await is_duplicate(redis, db, url, title):
                logger.debug("Dedup skip: %s", title[:60])
                continue
        except Exception:
            pass  # dedup failure is non-fatal

        raw_date = item.get("publishedAt")
        try:
            published_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00")) if raw_date else datetime.now(timezone.utc)
        except (ValueError, AttributeError):
            published_at = datetime.now(timezone.utc)

        article = Article(
            source_url=url,
            url_hash=url_hash,
            title_original=title,
            body_original=item.get("content") or item.get("description") or "",
            source_name=(item.get("source") or {}).get("name"),
            topic=category,
            image_url=item.get("urlToImage"),
            published_at=published_at,
        )
        db.add(article)
        await db.flush()
        db.add(ArticleScore(article_id=article.id))
        new_ids.append(str(article.id))

    await db.commit()

    # Enqueue parse + simplify for each new article
    arq_redis = ctx.get("redis")
    if new_ids and arq_redis:
        for article_id in new_ids:
            await arq_redis.enqueue_job("parse_and_simplify_task", article_id)

    logger.info("Collected %d new articles for category '%s'", len(new_ids), category)


async def parse_and_simplify_task(ctx: dict, article_id: str) -> None:
    """Fetch full article content, then simplify to user's default level (B1)."""
    async with async_session() as db:
        result = await db.execute(select(Article).where(Article.id == article_id))
        article = result.scalar_one_or_none()
        if not article:
            return

        # Extract full content with trafilatura
        try:
            import sys, pathlib
            agents_path = pathlib.Path(__file__).parent.parent.parent.parent / "ailevel_agents"
            if str(agents_path) not in sys.path:
                sys.path.insert(0, str(agents_path))
            from processors.parser import extract_full_content  # type: ignore[import]

            parsed = await extract_full_content(article.source_url)
            if parsed and parsed.body.strip():
                article.body_original = parsed.body
                if parsed.title and not article.title_original:
                    article.title_original = parsed.title
                if parsed.top_image and not article.image_url:
                    article.image_url = parsed.top_image
                await db.commit()
                logger.info("Parsed full content for article %s (%d chars)", article_id, len(parsed.body))
        except Exception as e:
            logger.warning("Parser failed for %s: %s — using snippet", article_id, e)

    # Simplify to B1
    from app.tasks.simplify_tasks import simplify_article_task
    await simplify_article_task(ctx, article_id, "B1")
