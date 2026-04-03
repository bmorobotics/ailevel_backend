import json
import time
from typing import Any

from redis.asyncio import Redis


class CacheService:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def get_json(self, key: str) -> Any | None:
        value = await self.redis.get(key)
        if value is None:
            return None
        return json.loads(value)

    async def set_json(self, key: str, value: Any, ttl: int = 300) -> None:
        await self.redis.setex(key, ttl, json.dumps(value, default=str))

    async def delete(self, key: str) -> None:
        await self.redis.delete(key)

    async def delete_pattern(self, pattern: str) -> None:
        keys = await self.redis.keys(pattern)
        if keys:
            await self.redis.delete(*keys)

    async def rate_limit_check(
        self, user_id: str, endpoint: str, limit: int = 30, window: int = 60
    ) -> bool:
        """Sliding window rate limit. Returns True if limit exceeded."""
        key = f"ratelimit:{user_id}:{endpoint}"
        now = time.time()
        cutoff = now - window

        pipe = self.redis.pipeline()
        pipe.zremrangebyscore(key, 0, cutoff)
        pipe.zcard(key)
        pipe.zadd(key, {str(now): now})
        pipe.expire(key, window + 1)
        results = await pipe.execute()

        count = results[1]
        return int(count) >= limit
