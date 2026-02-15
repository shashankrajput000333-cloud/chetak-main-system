"""Redis-backed BookPublisher -- Adapter layer.

Publishes order book state to Redis hash for Pod 6 consumption.
Key pattern: oms:book:{symbol}
"""
from __future__ import annotations

import logging

import orjson
from redis.asyncio import Redis

from ..book_publisher import BookPublisher
from ..models import ManagedOrder

logger = logging.getLogger(__name__)

__all__ = ["RedisBookPublisher"]


class RedisBookPublisher(BookPublisher):
    """Concrete Redis implementation of BookPublisher."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def publish_order(self, order: ManagedOrder) -> None:
        key = f"oms:book:{order.request.symbol}"
        data = orjson.dumps(
            {
                "order_id": order.order_id,
                "status": order.status.value,
                "side": order.request.side.value,
                "quantity": order.request.quantity,
                "price": order.request.price,
                "filled_qty": order.filled_qty,
            }
        )
        await self._redis.hset(key, order.order_id, data)

    async def remove_order(self, symbol: str, order_id: str) -> None:
        key = f"oms:book:{symbol}"
        await self._redis.hdel(key, order_id)
