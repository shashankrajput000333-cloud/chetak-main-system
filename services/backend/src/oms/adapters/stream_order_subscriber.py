"""StreamOrderSubscriber — Redis Streams consumer for order requests.

Implements OrderSubscriber ABC (LSP). Reads from ``orders:stream``
using consumer groups with XREADGROUP + XACK for at-least-once delivery.

On startup:
  1. XGROUP CREATE (idempotent, mkstream=True)
  2. XREADGROUP with ID=0 (recover pending/unacked messages)
  3. XREADGROUP with ID=>(new messages, blocking)
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from decimal import Decimal

import orjson

from chetak_models.enums import OrderSide, OrderType, ProductType
from chetak_models.order import OrderRequest

from ..redis_subscriber import OrderSubscriber

logger = logging.getLogger(__name__)

__all__ = ["StreamOrderSubscriber"]


class StreamOrderSubscriber(OrderSubscriber):
    """Redis Streams implementation of OrderSubscriber."""

    def __init__(
        self,
        redis,
        stream_key: str = "orders:stream",
        group: str = "oms",
        consumer: str = "oms-1",
    ) -> None:
        self._redis = redis
        self._stream_key = stream_key
        self._group = group
        self._consumer = consumer
        self._running = False

    async def start(self, callback: Callable[[OrderRequest], Awaitable[None]]) -> None:
        self._running = True

        # 1. Create consumer group (idempotent)
        try:
            await self._redis.xgroup_create(
                self._stream_key, self._group, id="0", mkstream=True,
            )
            logger.info("Created consumer group %s on %s", self._group, self._stream_key)
        except Exception as e:
            if "BUSYGROUP" in str(e):
                logger.debug("Consumer group %s already exists", self._group)
            else:
                raise

        # 2. Recover pending (unacked) messages from previous crash
        pending = await self._redis.xreadgroup(
            self._group, self._consumer,
            streams={self._stream_key: "0"},
            count=100,
        )
        for _stream, messages in (pending or []):
            for msg_id, data in messages:
                await self._process_and_ack(msg_id, data, callback)

        # 3. Read new messages (blocking)
        while self._running:
            results = await self._redis.xreadgroup(
                self._group, self._consumer,
                streams={self._stream_key: ">"},
                count=10,
                block=1000,
            )
            for _stream, messages in (results or []):
                for msg_id, data in messages:
                    await self._process_and_ack(msg_id, data, callback)

    async def _process_and_ack(self, msg_id, data: dict, callback) -> None:
        """Parse order, invoke callback, then ACK on success."""
        try:
            raw = data.get(b"payload") or data.get("payload")
            if raw is None:
                logger.error("Stream message %s missing payload field", msg_id)
                return

            parsed = orjson.loads(raw) if isinstance(raw, bytes) else orjson.loads(raw.encode())

            missing = [f for f in ("strategy_id", "symbol", "side", "quantity", "price") if f not in parsed]
            if missing:
                logger.error("Order dropped — missing fields %s: %s", missing, parsed)
                # Still ACK to prevent infinite retry of malformed messages
                await self._redis.xack(self._stream_key, self._group, msg_id)
                return

            _raw_sl = parsed.get("stop_loss")
            _raw_tgt = parsed.get("target")
            order = OrderRequest(
                strategy_id=parsed["strategy_id"],
                symbol=parsed["symbol"],
                side=OrderSide(parsed["side"]),
                quantity=parsed["quantity"],
                price=Decimal(str(parsed["price"])),
                order_type=OrderType(parsed.get("order_type", "MARKET")),
                tag=parsed.get("tag", ""),
                algo_id=parsed.get("algo_id", "LEGACY_MANUAL"),
                idempotency_key=parsed.get("idempotency_key", ""),
                broker_id=parsed.get("broker_id", ""),
                stop_loss=Decimal(str(_raw_sl)) if _raw_sl is not None else None,
                target=Decimal(str(_raw_tgt)) if _raw_tgt is not None else None,
                trailing_stop_pct=parsed.get("trailing_stop_pct"),
                product_type=ProductType(parsed.get("product_type", "MIS")),
            )

            await callback(order)
            await self._redis.xack(self._stream_key, self._group, msg_id)
        except Exception:
            logger.exception("Failed to process stream message %s — will retry on next read", msg_id)

    async def stop(self) -> None:
        self._running = False
