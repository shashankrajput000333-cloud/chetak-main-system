"""Redis subscriber for OMS -- listens on orders:new channel.

Receives OrderRequest from Strategy Engine (Pod 6) and submits
them to the OMSGateway for processing.
"""
from __future__ import annotations

import logging

import orjson
from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest
from redis.asyncio import Redis

logger = logging.getLogger(__name__)

__all__ = ["OrderSubscriber"]


class OrderSubscriber:
    def __init__(self, redis: Redis, channel: str = "orders:new") -> None:
        self._redis = redis
        self._channel = channel
        self._pubsub = None
        self._running = False

    async def start(self, callback) -> None:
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
                order = OrderRequest(
                    strategy_id=data["strategy_id"],
                    symbol=data["symbol"],
                    side=OrderSide(data["side"]),
                    quantity=data["quantity"],
                    price=data["price"],
                    order_type=OrderType(data.get("order_type", "MARKET")),
                    tag=data.get("tag", ""),
                )
                await callback(order)
            except Exception:
                logger.exception("Failed to process order message")

    async def stop(self) -> None:
        self._running = False
        if self._pubsub:
            await self._pubsub.unsubscribe(self._channel)
            await self._pubsub.close()
