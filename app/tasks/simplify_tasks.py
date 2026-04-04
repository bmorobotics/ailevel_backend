import logging
import pathlib
import hashlib

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import async_session
from app.models.article import Article
from app.models.article_version import ArticleVersion
from app.models.enums import ArticleStatus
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

        model_used = settings.ANTHROPIC_MODEL if settings.anthropic_enabled else settings.OPENAI_MODEL

        version_obj = ArticleVersion(
            article_id=article.id,
            cefr_level=level,
            title_simplified=title,
            body_simplified=body,
            word_count=word_count,
            llm_model_used=model_used,
            prompt_version=version,
            prompt_hash=p_hash,
        )
        db.add(version_obj)

        # First version ready → mark article ready (lazy generation)
        article.status = ArticleStatus.READY

        await db.commit()
        logger.info("Simplified article %s → %s", article_id, level)

    except Exception as e:
        logger.error("Simplification failed for %s/%s: %s", article_id, level, e)
        article.status = ArticleStatus.FAILED
        await db.commit()
