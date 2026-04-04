from arq import cron
from arq.connections import RedisSettings

from app.config import settings


async def collect_newsapi(ctx: dict) -> None:
    """Fetch latest headlines from NewsAPI for all categories."""
    from app.tasks.collect_tasks import collect_newsapi_all
    await collect_newsapi_all(ctx)


async def refresh_scores(ctx: dict) -> None:
    """Recalculate global scores for all articles."""
    from app.database import async_session
    from app.services.recommendation import refresh_global_scores
    async with async_session() as db:
        await refresh_global_scores(db)


async def simplify_article_task(ctx: dict, article_id: str, level: str, version: str = "v1") -> None:
    """Simplify a single article to the given CEFR level."""
    from app.tasks.simplify_tasks import simplify_article_task as _simplify
    await _simplify(ctx, article_id, level, version)


async def parse_and_simplify_task(ctx: dict, article_id: str) -> None:
    """Fetch full content via parser, then simplify to B1."""
    from app.tasks.collect_tasks import parse_and_simplify_task as _parse
    await _parse(ctx, article_id)


async def archive_old_articles(ctx: dict) -> None:
    """Archive articles older than 7 days."""
    from sqlalchemy import text
    from app.database import async_session
    async with async_session() as db:
        await db.execute(text("""
            UPDATE articles SET status = 'archived'
            WHERE published_at < now() - interval '7 days'
              AND status = 'ready'
        """))
        await db.commit()


class WorkerSettings:
    functions = [collect_newsapi, simplify_article_task, parse_and_simplify_task, refresh_scores, archive_old_articles]
    cron_jobs = [
        cron(collect_newsapi, hour={0, 12}, minute=0),
        cron(refresh_scores, hour=None, minute=0),
        cron(archive_old_articles, hour=2, minute=0),
    ]
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)
    max_jobs = 20
    job_timeout = 300
