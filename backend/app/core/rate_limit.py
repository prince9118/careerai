"""Sliding-window rate limiting (Redis in dev/prod, in-memory for tests)."""

import time
import uuid
from collections import defaultdict, deque
from typing import Protocol

from fastapi import Request

from app.core.config import settings
from app.core.errors import AppError


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int, window_s: int) -> int:
        """Record a hit. Returns 0 if allowed, otherwise seconds until retry."""
        ...


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def hit(self, key: str, limit: int, window_s: int) -> int:
        now = time.monotonic()
        q = self._hits[key]
        while q and q[0] <= now - window_s:
            q.popleft()
        if len(q) >= limit:
            return max(1, int(q[0] + window_s - now) + 1)
        q.append(now)
        return 0

    def reset(self) -> None:
        self._hits.clear()


class RedisRateLimiter:
    def __init__(self, url: str) -> None:
        from redis.asyncio import Redis

        self._redis = Redis.from_url(url)

    async def hit(self, key: str, limit: int, window_s: int) -> int:
        now = time.time()
        rkey = f"rl:{key}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.zremrangebyscore(rkey, 0, now - window_s)
            pipe.zcard(rkey)
            pipe.zrange(rkey, 0, 0, withscores=True)
            _, count, oldest = await pipe.execute()
        if count >= limit:
            oldest_ts = oldest[0][1] if oldest else now
            return max(1, int(oldest_ts + window_s - now) + 1)
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.zadd(rkey, {uuid.uuid4().hex: now})
            pipe.expire(rkey, window_s)
            await pipe.execute()
        return 0


class NoopRateLimiter:
    async def hit(self, key: str, limit: int, window_s: int) -> int:
        return 0


# (limit, window seconds). See docs/permissions.md §8.
TIERS: dict[str, list[tuple[int, int]]] = {
    "auth": [(5, 60), (20, 3600)],
    "api": [(120, 60)],
    "search": [(30, 60)],
    "ai": [(10, 60), (100, 86400)],
    "upload": [(10, 86400)],
}


async def enforce(request: Request, tier: str, key: str) -> None:
    limiter: RateLimiter = request.app.state.rate_limiter
    scale = settings.rate_limit_scale
    for limit, window in TIERS[tier]:
        retry = await limiter.hit(f"{tier}:{window}:{key}", max(1, int(limit * scale)), window)
        if retry:
            raise AppError(
                429,
                "rate_limited",
                "Too many requests. Please try again later.",
                headers={"Retry-After": str(retry)},
            )
