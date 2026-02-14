"""LiveTickConsumer -- consume Redis tick streams for paper trading."""
from __future__ import annotations
import logging
import orjson

logger = logging.getLogger(__name__)

class LiveTickConsumer:
    """Consume live ticks from Redis Streams for paper trading evaluation."""
    
    def __init__(self, redis_url: str = "redis://redis:6379/1"):
        self._redis_url = redis_url
        self._redis = None
        self._running = False
        self._callbacks: list = []
    
    async def start(self) -> None:
        from redis.asyncio import Redis
        self._redis = Redis.from_url(self._redis_url, decode_responses=True)
        self._running = True
        logger.info("LiveTickConsumer started")
    
    async def stop(self) -> None:
        self._running = False
        if self._redis:
            await self._redis.close()
    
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
