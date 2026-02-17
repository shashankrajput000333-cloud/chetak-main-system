"""LiveTickConsumer -- consume Redis tick streams for paper trading."""
from __future__ import annotations

import logging

from chetak_infra_common import RedisManager

logger = logging.getLogger(__name__)


class LiveTickConsumer:
    """Consume live ticks from Redis Streams for paper trading evaluation."""

    def __init__(
        self,
        redis_url: str = "redis://pulse:6379",
        redis_manager: RedisManager | None = None,
        redis_db: int = 1,
    ):
        self._redis_url = redis_url
        self._redis_manager = redis_manager or RedisManager(base_url=redis_url)
        self._redis_db = redis_db
        self._redis = None
        self._running = False
        self._callbacks: list = []

    async def start(self) -> None:
        self._redis = await self._redis_manager.get(self._redis_db)
        self._running = True
        logger.info("LiveTickConsumer started")

    async def stop(self) -> None:
        self._running = False

    def on_tick(self, callback) -> None:
        self._callbacks.append(callback)

    async def consume(self, stream_key: str = "ticks:live") -> None:
        """Consume ticks from a Redis stream. Call callbacks for each tick."""
        last_id = "$"
        while self._running and self._redis:
            try:
                result = await self._redis.xread({stream_key: last_id}, count=100, block=1000)
                for _stream, messages in result:
                    for msg_id, data in messages:
                        last_id = msg_id
                        for cb in self._callbacks:
                            await cb(data)
            except Exception:
                if self._running:
                    logger.exception("Error consuming ticks")
