"""RedisManager -- multi-DB async Redis client with lazy connections.

DB allocation (per docker-compose):
  0 = Celery broker
  1 = Feed / Ticks
  2 = Sessions / Engine
  3 = Cache / Sim
  4 = ML models
  5 = OMS (orders:new, orders:ack, orders:fill)
"""
from __future__ import annotations

import logging

from redis.asyncio import Redis

logger = logging.getLogger(__name__)


class RedisManager:
    """Lazy, pooled Redis connections keyed by DB number.

    Usage::

        mgr = RedisManager("redis://pulse:6379")
        r = await mgr.get(5)          # OMS DB
        await r.set("key", "value")
        await mgr.close_all()

    Or as an async context manager::

        async with RedisManager() as mgr:
            r = await mgr.get(1)
    """

    def __init__(self, base_url: str = "redis://pulse:6379") -> None:
        # Strip trailing /N db suffix so we can append our own per-DB
        self._base_url = base_url.rsplit("/", 1)[0] if base_url.count("/") > 2 else base_url
        self._connections: dict[tuple[int, bool], Redis] = {}

    async def get(self, db: int = 0, decode_responses: bool = True) -> Redis:
        """Return a connection for *db*, creating one lazily on first access.

        Args:
            db: Redis database number (0-15).
            decode_responses: ``True`` for string values (default),
                ``False`` for binary (ML model blobs, tick bytes).
        """
        key = (db, decode_responses)
        if key not in self._connections:
            url = f"{self._base_url}/{db}"
            client: Redis = Redis.from_url(
                url,
                decode_responses=decode_responses,
                socket_keepalive=True,
            )
            await client.ping()
            self._connections[key] = client
            logger.info("Redis DB %d connected (decode=%s)", db, decode_responses)
        return self._connections[key]

    async def close_all(self) -> None:
        """Close every open connection."""
        for (db, _), client in self._connections.items():
            await client.close()
            logger.info("Redis DB %d closed", db)
        self._connections.clear()

    # ── Convenience properties ────────────────────────────────────────

    @property
    def oms(self) -> Redis | None:
        return self._connections.get((5, True))

    @property
    def cache(self) -> Redis | None:
        return self._connections.get((3, True))

    @property
    def feed(self) -> Redis | None:
        return self._connections.get((1, True))

    @property
    def ml(self) -> Redis | None:
        return self._connections.get((4, False))

    # ── Context manager ───────────────────────────────────────────────

    async def __aenter__(self) -> RedisManager:
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close_all()
