import hashlib

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import require_auth
from app.database import get_db
from app.models.user import User
from app.schemas.article import FeedResponse
from app.services.recommendation import get_personalized_feed

router = APIRouter(prefix="/feed", tags=["feed"])


@router.get("", response_model=FeedResponse)
async def get_feed(
    request: Request,
    level: str = Query(None),
    topic: str = Query(None),
    cursor: str = Query(None),
    limit: int = Query(20, le=50),
    db: AsyncSession = Depends(get_db),
):
    user: User = await require_auth(request, db)
    user_level = level or user.cefr_level

    # Try Redis cache
    from app.database import get_redis
    redis = await get_redis()
    cache_key = f"user:{user.id}:feed:{hashlib.md5(f'{user_level}{topic}{cursor}'.encode()).hexdigest()}"
    cached = await redis.get(cache_key)
    if cached:
        import json
        return FeedResponse(**json.loads(cached))

    result = await get_personalized_feed(
        db=db,
        user_id=str(user.id),
        level=user_level,
        topic=topic,
        cursor=cursor,
        limit=limit,
    )

    # Cache for 5 minutes
    import json
    await redis.setex(cache_key, 300, json.dumps(result, default=str))
    return FeedResponse(**result)


@router.get("/trending", response_model=FeedResponse)
async def get_trending(
    request: Request,
    limit: int = Query(20, le=50),
    db: AsyncSession = Depends(get_db),
):
    user: User = await require_auth(request, db)
    result = await get_personalized_feed(db=db, user_id=str(user.id), level=user.cefr_level, limit=limit)
    return FeedResponse(**result)


@router.get("/fresh", response_model=FeedResponse)
async def get_fresh(
    request: Request,
    limit: int = Query(20, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Latest articles, chronological order."""
    user: User = await require_auth(request, db)
    result = await get_personalized_feed(db=db, user_id=str(user.id), level=user.cefr_level, limit=limit)
    return FeedResponse(**result)
