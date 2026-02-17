"""Redis multi-DB client for Backend (Pod 5).

DB allocation:
  0 = Celery broker
  2 = Sessions
  3 = Cache
  5 = OMS (orders:new, orders:ack, orders:fill)
"""
from __future__ import annotations

import logging

from redis.asyncio import Redis

logger = logging.getLogger(__name__)


class RedisManager:
    def __init__(self, base_url: str = "redis://pulse:6379"):
        # Strip trailing /N db suffix so we can append our own per-DB
        self._base_url = base_url.rsplit("/", 1)[0] if base_url.count("/") > 2 else base_url
        self._connections: dict[int, Redis] = {}

    async def get(self, db: int = 0) -> Redis:
        if db not in self._connections:
            url = f"{self._base_url}/{db}"
            client = Redis.from_url(url, decode_responses=True, socket_keepalive=True)
            await client.ping()
            self._connections[db] = client
            logger.info("Redis DB %d connected", db)
        return self._connections[db]

    async def close_all(self) -> None:
        for db, client in self._connections.items():
            await client.close()
            logger.info("Redis DB %d closed", db)
        self._connections.clear()

    @property
    def oms(self) -> Redis | None:
        return self._connections.get(5)

    @property
    def cache(self) -> Redis | None:
        return self._connections.get(3)
