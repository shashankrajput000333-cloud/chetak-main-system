"""Application-level cache backed by Redis DB 3.

Provides TTL-based caching for hot-path reads:
  - Strategy listings (changes rarely, queried on every orchestrator tick)
  - Broker scores (recomputed every few seconds, read by dashboard)
  - Active order counts per symbol (risk engine pre-trade check)

Usage::

    from .cache import app_cache

    # In lifespan
    await app_cache.configure(redis_manager)

    # In endpoint / service
    cached = await app_cache.get("strategies:all")
    if cached is None:
        data = await repo.list_strategies()
        await app_cache.set("strategies:all", data, ttl=30)
"""
from __future__ import annotations

import json
import logging
from typing import Any

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

_DEFAULT_TTL = 30  # seconds


class AppCache:
    """Thin async cache wrapping Redis DB 3."""

    def __init__(self) -> None:
        self._redis: Redis | None = None

    async def configure(self, redis_manager: Any) -> None:
        """Wire to RedisManager at startup."""
        try:
            self._redis = await redis_manager.get(3)
            logger.info("AppCache connected to Redis DB 3")
        except Exception:
            logger.warning("AppCache: Redis not available -- cache disabled")
            self._redis = None

    @property
    def available(self) -> bool:
        return self._redis is not None

    async def get(self, key: str) -> Any | None:
        """Return cached value or None (cache miss / unavailable)."""
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(f"cache:{key}")
            if raw is None:
                return None
            return json.loads(raw)
        except Exception:
            return None

    async def set(self, key: str, value: Any, *, ttl: int = _DEFAULT_TTL) -> None:
        """Store a value with TTL. Silently skips if Redis unavailable."""
        if self._redis is None:
            return
        try:
            await self._redis.setex(f"cache:{key}", ttl, json.dumps(value, default=str))
        except Exception:
            logger.debug("AppCache: failed to set key %s", key)

    async def delete(self, key: str) -> None:
        """Invalidate a cache entry."""
        if self._redis is None:
            return
        try:
            await self._redis.delete(f"cache:{key}")
        except Exception:
            pass

    async def invalidate_prefix(self, prefix: str) -> int:
        """Invalidate all keys matching a prefix (e.g. 'strategies:')."""
        if self._redis is None:
            return 0
        try:
            cursor = 0
            count = 0
            while True:
                cursor, keys = await self._redis.scan(cursor, match=f"cache:{prefix}*", count=100)
                if keys:
                    await self._redis.delete(*keys)
                    count += len(keys)
                if cursor == 0:
                    break
            return count
        except Exception:
            return 0


# Singleton -- configured at app startup
app_cache = AppCache()
