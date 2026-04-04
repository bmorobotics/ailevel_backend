from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import require_auth
from app.database import get_db
from app.models.article import UserInterest
from app.models.reading import UserReadingHistory
from app.models.user import User
from app.schemas.user import InterestUpdate, NotificationUpdate, ReadingGoalUpdate, UpdateLevel, UpdateProfile, UserProfile, UserProgress

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me/profile", response_model=UserProfile)
async def get_profile(request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    return user


@router.put("/me/profile", response_model=UserProfile)
async def update_profile(body: UpdateProfile, request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    if body.full_name is not None:
        user.full_name = body.full_name
    if body.avatar_url is not None:
        user.avatar_url = body.avatar_url
    await db.commit()
    await db.refresh(user)
    return user


@router.put("/me/level")
async def update_level(body: UpdateLevel, request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    user.cefr_level = body.cefr_level
    await db.commit()
    return {"cefr_level": user.cefr_level}


@router.get("/me/interests")
async def get_interests(request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    result = await db.execute(select(UserInterest).where(UserInterest.user_id == user.id))
    return [{"topic": i.topic, "weight": float(i.weight)} for i in result.scalars()]


@router.put("/me/interests")
async def update_interests(body: InterestUpdate, request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    await db.execute(
        UserInterest.__table__.delete().where(UserInterest.user_id == user.id)
    )
    for topic in body.topics:
        db.add(UserInterest(user_id=user.id, topic=topic))
    await db.commit()
    return {"topics": body.topics}


@router.get("/me/progress", response_model=UserProgress)
async def get_progress(request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)

    total = await db.scalar(
        select(func.count()).select_from(UserReadingHistory)
        .where(UserReadingHistory.user_id == user.id, UserReadingHistory.completed.is_(True))
    )
    quiz_avg = await db.scalar(
        select(func.avg(UserReadingHistory.quiz_score))
        .where(UserReadingHistory.user_id == user.id, UserReadingHistory.quiz_score.isnot(None))
    )
    total_time = await db.scalar(
        select(func.sum(UserReadingHistory.read_duration_sec))
        .where(UserReadingHistory.user_id == user.id)
    ) or 0

    return UserProgress(
        streak_days=user.streak_days or 0,
        total_articles_read=total or 0,
        articles_this_week=0,
        quiz_avg_score=float(quiz_avg) if quiz_avg else None,
        words_learned=0,
        reading_time_total_min=(total_time or 0) // 60,
        level_breakdown={"A1": 0, "A2": 0, "B1": 0, "B2": 0, "C1": 0},
    )


@router.get("/me/favorites")
async def get_favorites(request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    result = await db.execute(
        select(UserReadingHistory)
        .where(UserReadingHistory.user_id == user.id, UserReadingHistory.is_favorite.is_(True))
        .order_by(UserReadingHistory.last_read_at.desc())
    )
    return [{"article_id": str(h.article_id)} for h in result.scalars()]


@router.get("/me/history")
async def get_history(request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    result = await db.execute(
        select(UserReadingHistory)
        .where(UserReadingHistory.user_id == user.id)
        .order_by(UserReadingHistory.last_read_at.desc())
        .limit(50)
    )
    return [{"article_id": str(h.article_id), "level": h.cefr_level_read, "completed": h.completed} for h in result.scalars()]


@router.get("/me/streak")
async def get_streak(request: Request, db: AsyncSession = Depends(get_db)):
    user: User = await require_auth(request, db)
    return {"streak_days": user.streak_days or 0, "last_active": user.last_active}


@router.put("/me/reading-goal")
async def update_reading_goal(
    body: ReadingGoalUpdate, request: Request, db: AsyncSession = Depends(get_db)
):
    user: User = await require_auth(request, db)
    user.reading_goal_daily = body.reading_goal_daily
    await db.commit()
    return {"reading_goal_daily": user.reading_goal_daily}


@router.put("/me/notification")
async def update_notification(
    body: NotificationUpdate, request: Request, db: AsyncSession = Depends(get_db)
):
    user: User = await require_auth(request, db)
    user.notification_hour = body.notification_hour
    await db.commit()
    return {"notification_hour": user.notification_hour}


@router.delete("/me")
async def delete_account(request: Request, db: AsyncSession = Depends(get_db)):
    """Hesabı soft-delete ile sil."""
    from datetime import datetime, timezone
    user: User = await require_auth(request, db)
    user.deleted_at = datetime.now(timezone.utc)
    user.is_active = False
    user.token_version += 1
    await db.commit()
    return {"message": "Account deleted"}
