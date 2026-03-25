"""Redis-backed OrderSubscriber -- Adapter layer.

Listens on Redis pubsub channel for order requests from Pod 6.
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from decimal import Decimal

import orjson
from redis.asyncio import Redis

from chetak_models.enums import OrderSide, OrderType, ProductType
from chetak_models.order import OrderRequest

from ..redis_subscriber import OrderSubscriber

logger = logging.getLogger(__name__)

__all__ = ["RedisOrderSubscriber"]


class RedisOrderSubscriber(OrderSubscriber):
    """Concrete Redis implementation of OrderSubscriber."""

    def __init__(self, redis: Redis, channel: str = "orders:new") -> None:
        self._redis = redis
        self._channel = channel
        self._pubsub = None
        self._running = False

    async def start(self, callback: Callable[[OrderRequest], Awaitable[None]]) -> None:
        self._pubsub = self._redis.pubsub()
        await self._pubsub.subscribe(self._channel)
        self._running = True
        logger.info("Subscribed to %s", self._channel)

        async for message in self._pubsub.listen():
            if not self._running:
                break
            if message["type"] != "message":
                continue
            try:
                data = orjson.loads(message["data"])
                missing = [f for f in ("strategy_id", "symbol", "side", "quantity", "price") if f not in data]
                if missing:
                    logger.error("Order dropped — missing required fields %s: %s", missing, data)
                    continue
                _raw_sl = data.get("stop_loss")
                _raw_tgt = data.get("target")
                order = OrderRequest(
                    strategy_id=data["strategy_id"],
                    symbol=data["symbol"],
                    side=OrderSide(data["side"]),
                    quantity=data["quantity"],
                    price=Decimal(str(data["price"])),
                    order_type=OrderType(data.get("order_type", "MARKET")),
                    tag=data.get("tag", ""),
                    algo_id=data.get("algo_id", "LEGACY_MANUAL"),
                    idempotency_key=data.get("idempotency_key", ""),
                    broker_id=data.get("broker_id", ""),
                    stop_loss=Decimal(str(_raw_sl)) if _raw_sl is not None else None,
                    target=Decimal(str(_raw_tgt)) if _raw_tgt is not None else None,
                    trailing_stop_pct=data.get("trailing_stop_pct"),
                    product_type=ProductType(data.get("product_type", "MIS")),
                    metadata=data.get("metadata"),
                )
                await callback(order)
            except Exception:
                logger.exception("Failed to process order message")

    async def stop(self) -> None:
        self._running = False
        if self._pubsub:
            await self._pubsub.unsubscribe(self._channel)
            await self._pubsub.aclose()
