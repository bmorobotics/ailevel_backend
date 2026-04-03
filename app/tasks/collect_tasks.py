import hashlib
import logging

import httpx
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import async_session
from app.models.article import Article, ArticleScore
from app.models.enums import TOPICS

logger = logging.getLogger(__name__)


async def collect_newsapi_all(ctx: dict) -> None:
    for category in TOPICS:
        try:
            async with async_session() as db:
                await _collect_category(db, category)
        except Exception as e:
            logger.error("NewsAPI collect failed for %s: %s", category, e)


async def _collect_category(db: AsyncSession, category: str, page_size: int = 20) -> None:
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            "https://newsapi.org/v2/top-headlines",
            params={"category": category, "language": "en",
                    "pageSize": page_size, "apiKey": settings.NEWSAPI_KEY},
        )
        response.raise_for_status()

    data = response.json()
    articles = data.get("articles", [])
    new_ids = []

    for item in articles:
        url = item.get("url") or ""
        title = item.get("title") or ""
        if not url or not title or url == "https://removed.com":
            continue

        url_hash = hashlib.sha256(url.encode()).hexdigest()
        exists = await db.scalar(
            select(func.count()).where(Article.url_hash == url_hash)
        )
        if exists:
            continue

        article = Article(
            source_url=url,
            url_hash=url_hash,
            title_original=title,
            body_original=item.get("content") or item.get("description") or "",
            source_name=(item.get("source") or {}).get("name"),
            topic=category,
        )
        db.add(article)
        await db.flush()
        db.add(ArticleScore(article_id=article.id))
        new_ids.append(str(article.id))

    await db.commit()

    # Enqueue simplification for default level (B1)
    if new_ids and ctx.get("redis"):
        from arq import ArqRedis
        redis: ArqRedis = ctx["redis"]
        for article_id in new_ids:
            await redis.enqueue_job("simplify_article_task", article_id, "B1")

    logger.info("Collected %d new articles for category '%s'", len(new_ids), category)
