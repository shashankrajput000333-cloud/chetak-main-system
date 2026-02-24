"""LiveTickConsumer -- consume Redis pub/sub ticks for paper trading."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Coroutine
from typing import Any

from chetak_infra_common import RedisManager

logger = logging.getLogger(__name__)


class LiveTickConsumer:
    """Consume live ticks from Redis pub/sub for paper trading.

    Uses the same ``ticks:{symbol}`` channels that the feed processor
    publishes to and the strategy engine subscribes to.
    """

    def __init__(
        self,
        redis_url: str = "redis://pulse:6379",
        redis_manager: RedisManager | None = None,
        redis_db: int = 1,
    ) -> None:
        self._redis_url = redis_url
        self._redis_manager = redis_manager or RedisManager(base_url=redis_url)
        self._redis_db = redis_db
        self._redis: Any = None
        self._running = False
        self._callbacks: list[Callable[[dict[str, Any]], Coroutine]] = []
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        """Connect to Redis."""
        self._redis = await self._redis_manager.get(self._redis_db)
        self._running = True
        logger.info("LiveTickConsumer started (db=%d)", self._redis_db)

    async def stop(self) -> None:
        """Stop consuming and cancel tasks."""
        self._running = False
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    def on_tick(self, callback: Callable[[dict[str, Any]], Coroutine]) -> None:
        """Register a callback for incoming ticks."""
        self._callbacks.append(callback)

    async def subscribe(self, symbols: list[str]) -> None:
        """Subscribe to pub/sub channels for given symbols."""
        for symbol in symbols:
            task = asyncio.create_task(
                self._consume_channel(f"ticks:{symbol}"),
                name=f"tick-consumer-{symbol}",
            )
            self._tasks.append(task)

    async def _consume_channel(self, channel: str) -> None:
        """Listen to a single Redis pub/sub channel."""
        if not self._redis:
            return
        try:
            pubsub = self._redis.pubsub()
            await pubsub.subscribe(channel)
            async for message in pubsub.listen():
                if not self._running:
                    break
                if message["type"] != "message":
                    continue
                try:
                    data = json.loads(message["data"])
                    for cb in self._callbacks:
                        await cb(data)
                except Exception:
                    logger.exception("Error processing tick from %s", channel)
        except asyncio.CancelledError:
            pass
        except Exception:
            if self._running:
                logger.exception("Redis subscription error for %s", channel)
