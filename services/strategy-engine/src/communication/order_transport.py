"""OrderTransport — pluggable transport for order publishing (DIP).

Protocol with two implementations:
  - PubSubTransport: existing Redis pub/sub (default, backward compat)
  - StreamTransport: Redis Streams with consumer groups (at-least-once)

Selected via ORDER_STREAM_MODE env var (default: pubsub).
"""
from __future__ import annotations

import logging
from typing import Protocol, runtime_checkable

logger = logging.getLogger(__name__)


@runtime_checkable
class OrderTransport(Protocol):
    """Abstract transport for order delivery."""

    async def send(self, payload: bytes) -> bool:
        """Send order payload. Returns True on success."""
        ...


class PubSubTransport:
    """Redis pub/sub transport (existing behavior)."""

    def __init__(self, redis, channel: str = "orders:new") -> None:
        self._redis = redis
        self._channel = channel

    async def send(self, payload: bytes) -> bool:
        try:
            await self._redis.publish(self._channel, payload)
            return True
        except Exception:
            logger.error("PubSub transport send failed", exc_info=True)
            return False


class StreamTransport:
    """Redis Streams transport (at-least-once delivery)."""

    def __init__(
        self,
        redis,
        stream_key: str = "orders:stream",
        maxlen: int = 10_000,
    ) -> None:
        self._redis = redis
        self._stream_key = stream_key
        self._maxlen = maxlen

    async def send(self, payload: bytes) -> bool:
        try:
            await self._redis.xadd(
                self._stream_key,
                {"payload": payload},
                maxlen=self._maxlen,
                approximate=True,
            )
            return True
        except Exception:
            logger.error("Stream transport send failed", exc_info=True)
            return False
