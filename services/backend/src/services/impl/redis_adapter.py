"""Redis protocol adapters — bridges RedisManager to service-layer protocols.

Services depend on ``RedisReader``/``RedisWriter`` protocols (pure Q-Logic).
This module provides concrete adapters that wrap ``RedisManager`` (infra).

Usage in DI factory::

    from src.services.impl.redis_adapter import RedisReaderAdapter, RedisWriterAdapter
    reader = RedisReaderAdapter(redis_manager)
    writer = RedisWriterAdapter(redis_manager)
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class RedisReaderAdapter:
    """Adapts RedisManager to the ``RedisReader`` protocol."""

    def __init__(self, redis_manager: Any) -> None:
        self._manager = redis_manager

    async def get(self, db: int, key: str) -> str | None:
        try:
            conn = await self._manager.get(db, decode_responses=False)
            raw = await conn.get(key)
            if raw is None:
                return None
            return raw.decode() if isinstance(raw, bytes) else raw
        except Exception:
            logger.debug("RedisReaderAdapter.get(db=%d, key=%s) failed", db, key)
            return None

    async def hgetall(self, db: int, key: str) -> dict[str, str]:
        try:
            conn = await self._manager.get(db, decode_responses=True)
            result = await conn.hgetall(key)
            return result or {}
        except Exception:
            logger.debug("RedisReaderAdapter.hgetall(db=%d, key=%s) failed", db, key)
            return {}

    async def scan_keys(self, db: int, pattern: str) -> list[str]:
        try:
            conn = await self._manager.get(db, decode_responses=True)
            keys: list[str] = []
            async for key in conn.scan_iter(match=pattern, count=200):
                keys.append(key if isinstance(key, str) else key.decode())
            return keys
        except Exception:
            logger.debug("RedisReaderAdapter.scan_keys(db=%d, pattern=%s) failed", db, pattern)
            return []

    async def lrange(self, db: int, key: str, start: int, stop: int) -> list[str]:
        try:
            conn = await self._manager.get(db, decode_responses=False)
            items = await conn.lrange(key, start, stop)
            return [item.decode() if isinstance(item, bytes) else item for item in items]
        except Exception:
            logger.debug("RedisReaderAdapter.lrange(db=%d, key=%s) failed", db, key)
            return []


    async def smembers(self, db: int, key: str) -> set[str]:
        try:
            conn = await self._manager.get(db, decode_responses=False)
            raw = await conn.smembers(key)
            return {item.decode() if isinstance(item, bytes) else item for item in raw} if raw else set()
        except Exception:
            logger.debug("RedisReaderAdapter.smembers(db=%d, key=%s) failed", db, key)
            return set()


class RedisWriterAdapter:
    """Adapts RedisManager to the ``RedisWriter`` protocol."""

    def __init__(self, redis_manager: Any) -> None:
        self._manager = redis_manager

    async def set(self, db: int, key: str, value: str, *, ttl: int | None = None) -> None:
        try:
            conn = await self._manager.get(db)
            if ttl is not None:
                await conn.setex(key, ttl, value)
            else:
                await conn.set(key, value)
        except Exception:
            logger.warning("RedisWriterAdapter.set(db=%d, key=%s) failed", db, key)

    async def publish(self, db: int, channel: str, message: str) -> None:
        try:
            conn = await self._manager.get(db)
            await conn.publish(channel, message)
        except Exception:
            logger.warning("RedisWriterAdapter.publish(db=%d, channel=%s) failed", db, channel)

    async def delete(self, db: int, key: str) -> None:
        try:
            conn = await self._manager.get(db)
            await conn.delete(key)
        except Exception:
            logger.warning("RedisWriterAdapter.delete(db=%d, key=%s) failed", db, key)
