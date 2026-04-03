import logging
import pathlib
import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models.article import Article, ArticleVersion
from app.models.enums import ArticleStatus, CEFR_LEVELS
from app.services.llm_service import get_llm_service

logger = logging.getLogger(__name__)

PROMPTS_DIR = pathlib.Path(__file__).parent.parent.parent.parent / "ailevel_agents" / "prompts"


def load_prompt(level: str, version: str = "v1") -> str:
    path = PROMPTS_DIR / f"simplify_{level.lower()}_{version}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt not found: {path}")
    return path.read_text(encoding="utf-8")


async def simplify_article_task(ctx: dict, article_id: str, level: str, version: str = "v1") -> None:
    async with async_session() as db:
        await _simplify(db, article_id, level, version)


async def _simplify(db: AsyncSession, article_id: str, level: str, version: str) -> None:
    result = await db.execute(select(Article).where(Article.id == article_id))
    article = result.scalar_one_or_none()
    if not article or not article.body_original:
        logger.warning("Article %s not found or empty body", article_id)
        return

    try:
        prompt_text = load_prompt(level, version)
        filled = prompt_text.replace("{article_text}", article.body_original[:4000])
        p_hash = hashlib.sha256(prompt_text.encode()).hexdigest()

        llm = get_llm_service()
        result_json = await llm.complete_json(filled)

        title = result_json.get("title") or article.title_original
        body = result_json.get("body") or ""
        word_count = len(body.split())

        version_obj = ArticleVersion(
            article_id=article.id,
            cefr_level=level,
            title_simplified=title,
            body_simplified=body,
            word_count=word_count,
            llm_model_used="claude-3-5-sonnet-20241022",
            prompt_version=version,
            prompt_hash=p_hash,
        )
        db.add(version_obj)

        # Check if all 5 levels are ready → mark article ready
        existing = await db.execute(
            select(ArticleVersion).where(ArticleVersion.article_id == article.id)
        )
        ready_levels = {v.cefr_level for v in existing.scalars()}
        ready_levels.add(level)
        if set(CEFR_LEVELS).issubset(ready_levels):
            article.status = ArticleStatus.READY
        elif article.status == ArticleStatus.PENDING:
            article.status = ArticleStatus.PROCESSING

        await db.commit()
        logger.info("Simplified article %s → %s", article_id, level)

    except Exception as e:
        logger.error("Simplification failed for %s/%s: %s", article_id, level, e)
        article.status = ArticleStatus.FAILED
        await db.commit()
