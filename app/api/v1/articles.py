from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import require_auth
from app.database import get_db
from app.models.article import Article
from app.models.article_version import ArticleVersion
from app.models.reading import Quiz, UserReadingHistory
from app.models.user import User
from app.schemas.article import ArticleDetail, QuizSubmitRequest, ReadProgressRequest

router = APIRouter(prefix="/articles", tags=["articles"])


@router.get("/{article_id}", response_model=ArticleDetail)
async def get_article(
    article_id: str,
    request: Request,
    level: str = Query("B1"),
    db: AsyncSession = Depends(get_db),
):
    user: User = await require_auth(request, db)

    result = await db.execute(
        select(Article).where(Article.id == article_id, Article.deleted_at.is_(None))
    )
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    version_result = await db.execute(
        select(ArticleVersion).where(
            ArticleVersion.article_id == article_id,
            ArticleVersion.cefr_level == level,
        )
    )
    version = version_result.scalar_one_or_none()

    if not version:
        # Trigger lazy generation via ARQ
        try:
            from app.database import get_redis
            from arq import ArqRedis
            redis = await get_redis()
            await redis.enqueue_job("simplify_article_task", article_id, level)
        except Exception:
            pass
        raise HTTPException(status_code=202, detail="Content being generated, retry shortly")

    # Available levels
    avail_result = await db.execute(
        select(ArticleVersion.cefr_level).where(ArticleVersion.article_id == article_id)
    )
    available = [r[0] for r in avail_result.all()]

    # Favorite check
    fav_result = await db.execute(
        select(UserReadingHistory).where(
            UserReadingHistory.user_id == user.id,
            UserReadingHistory.article_id == article_id,
            UserReadingHistory.is_favorite.is_(True),
        )
    )
    is_favorite = fav_result.scalar_one_or_none() is not None

    wc = version.word_count or 0
    reading_time = max(1, wc // 200)

    return ArticleDetail(
        id=str(article.id),
        content={"level": level, "title": version.title_simplified, "body": version.body_simplified, "word_count": wc},
        topic=article.topic,
        image_url=article.image_url,
        source_url=article.source_url,
        source_name=article.source_name,
        published_at=article.published_at,
        available_levels=available,
        reading_time_min=reading_time,
        is_favorite=is_favorite,
    )


@router.post("/{article_id}/read")
async def mark_read(
    article_id: str,
    body: ReadProgressRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user: User = await require_auth(request, db)

    entry = UserReadingHistory(
        user_id=user.id,
        article_id=article_id,
        cefr_level_read=body.level,
        read_duration_sec=body.duration_sec,
        read_percentage=body.read_percentage,
        completed=body.read_percentage >= 90,
    )
    db.add(entry)
    await db.commit()
    return {"status": "ok"}


@router.post("/{article_id}/favorite")
async def add_favorite(article_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    result = await db.execute(
        select(UserReadingHistory).where(
            UserReadingHistory.user_id == user.id,
            UserReadingHistory.article_id == article_id,
        )
    )
    entry = result.scalars().first()
    if entry:
        entry.is_favorite = True
    else:
        db.add(UserReadingHistory(user_id=user.id, article_id=article_id, cefr_level_read="B1", is_favorite=True))
    await db.commit()
    return {"is_favorite": True}


@router.delete("/{article_id}/favorite")
async def remove_favorite(article_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    await db.execute(
        update(UserReadingHistory)
        .where(UserReadingHistory.user_id == user.id, UserReadingHistory.article_id == article_id)
        .values(is_favorite=False)
    )
    await db.commit()
    return {"is_favorite": False}


@router.get("/{article_id}/quiz")
async def get_quiz(
    article_id: str,
    request: Request,
    level: str = Query("B1"),
    db: AsyncSession = Depends(get_db),
):
    await require_auth(request, db)

    result = await db.execute(
        select(Quiz).where(Quiz.article_id == article_id, Quiz.cefr_level == level)
    )
    quiz = result.scalar_one_or_none()
    if not quiz:
        raise HTTPException(status_code=202, detail="Quiz being generated, retry shortly")
    return {"article_id": article_id, "level": level, "questions": quiz.questions}


@router.post("/{article_id}/quiz/submit")
async def submit_quiz(
    article_id: str,
    body: QuizSubmitRequest,
    request: Request,
    level: str = Query("B1"),
    db: AsyncSession = Depends(get_db),
):
    user: User = await require_auth(request, db)

    result = await db.execute(
        select(Quiz).where(Quiz.article_id == article_id, Quiz.cefr_level == level)
    )
    quiz = result.scalar_one_or_none()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")

    questions = quiz.questions
    correct = sum(
        1 for i, q in enumerate(questions)
        if i < len(body.answers) and body.answers[i] == q.get("correct_answer")
    )
    score = round(correct / len(questions) * 100, 1) if questions else 0

    # Update reading history with quiz score
    result2 = await db.execute(
        select(UserReadingHistory).where(
            UserReadingHistory.user_id == user.id,
            UserReadingHistory.article_id == article_id,
        )
    )
    entry = result2.scalars().first()
    if entry:
        entry.quiz_score = score
        await db.commit()

    return {"score": score, "correct": correct, "total": len(questions)}
