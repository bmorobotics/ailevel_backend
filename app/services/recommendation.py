import base64
import json
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

FEED_SQL = text("""
    SELECT
        a.id::text,
        av.title_simplified  AS title,
        a.topic,
        a.image_url,
        a.published_at,
        a.source_name,
        COALESCE(CEIL(av.word_count::numeric / 200), 3)::int AS reading_time_min,
        ARRAY(
            SELECT av2.cefr_level FROM article_versions av2
            WHERE av2.article_id = a.id
        ) AS available_levels,
        CASE WHEN h.id IS NOT NULL THEN TRUE ELSE FALSE END AS is_read,
        COALESCE(h.is_favorite, FALSE) AS is_favorite,
        (s.global_score * 0.6 + COALESCE(ui.weight, 0.1) * 0.4) AS feed_score
    FROM articles a
    JOIN article_versions av  ON av.article_id = a.id AND av.cefr_level = :user_level
    JOIN article_scores s     ON s.article_id = a.id
    LEFT JOIN user_interests ui
        ON ui.user_id = :user_id::uuid AND ui.topic = a.topic
    LEFT JOIN user_reading_history h
        ON h.user_id = :user_id::uuid AND h.article_id = a.id
    WHERE a.status = 'ready'
      AND a.deleted_at IS NULL
      AND a.published_at > now() - interval '72 hours'
      AND (:topic IS NULL OR a.topic = :topic)
      AND (h.id IS NULL OR h.last_read_at < now() - interval '24 hours')
      AND (:cursor_score IS NULL OR s.global_score < :cursor_score::numeric)
    ORDER BY feed_score DESC
    LIMIT :page_size
""")


def encode_cursor(score: float, article_id: str) -> str:
    payload = json.dumps({"score": score, "id": article_id})
    return base64.b64encode(payload.encode()).decode()


def decode_cursor(cursor: str) -> tuple[float, str] | tuple[None, None]:
    try:
        payload = json.loads(base64.b64decode(cursor).decode())
        return float(payload["score"]), payload["id"]
    except Exception:
        return None, None


async def get_personalized_feed(
    db: AsyncSession,
    user_id: str,
    level: str = "B1",
    topic: str | None = None,
    cursor: str | None = None,
    limit: int = 20,
) -> dict:
    cursor_score = None
    if cursor:
        cursor_score, _ = decode_cursor(cursor)

    result = await db.execute(
        FEED_SQL,
        {
            "user_id": user_id,
            "user_level": level,
            "topic": topic,
            "cursor_score": cursor_score,
            "page_size": limit + 1,
        },
    )
    rows = result.mappings().all()

    has_more = len(rows) > limit
    items = rows[:limit]

    next_cursor = None
    if has_more and items:
        last = items[-1]
        next_cursor = encode_cursor(float(last["feed_score"]), last["id"])

    return {
        "items": [dict(row) for row in items],
        "next_cursor": next_cursor,
    }


async def refresh_global_scores(db: AsyncSession) -> None:
    """Recalculate global_score for all articles. Run hourly via ARQ."""
    await db.execute(text("""
        INSERT INTO article_scores (article_id, global_score, recalculated_at)
        SELECT
            id,
            LEAST(1.0,
                0.4 * COALESCE(twitter_trend_score, 0) +
                0.3 * COALESCE(news_popularity_score, 0) +
                0.3 * COALESCE(teacher_priority_score, 0)
            ),
            now()
        FROM articles
        ON CONFLICT (article_id) DO UPDATE
            SET global_score = EXCLUDED.global_score,
                recalculated_at = now()
    """))
    await db.commit()
    logger.info("Global scores refreshed")
