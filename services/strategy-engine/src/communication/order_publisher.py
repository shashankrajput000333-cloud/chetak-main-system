"""OrderPublisher -- send orders to OMS (Pod 5) via Redis pub/sub.

Orders are serialised with ``orjson`` and published to the ``orders:new``
Redis channel.  The OMS subscribes to this channel and routes orders to
the appropriate broker.

Also subscribes to ``orders:fill`` to receive fill acknowledgements.
"""

from __future__ import annotations

import asyncio
import logging

import orjson
from chetak_infra_common import RedisManager
from redis.asyncio import Redis

from ..metrics import FILLS_DROPPED, FILLS_RECEIVED, ORDERS_PUBLISHED
from ..models import OrderFill, OrderRequest, OrderSide

logger = logging.getLogger(__name__)


class OrderPublisher:
    """Publish orders to OMS and receive fills via Redis pub/sub.

    In paper mode, orders are not published to Redis. Instead, fills are
    simulated locally with configurable slippage.

    Usage::

        pub = OrderPublisher(redis_url="redis://pulse:6379/0")
        await pub.connect()
        await pub.publish_order(order)
        # fills arrive in the fill_queue
        fill = await pub.fill_queue.get()
    """

    def __init__(
        self,
        redis_url: str = "redis://pulse:6379/0",
        order_channel: str = "orders:new",
        fill_channel: str = "orders:fill",
        paper_mode: bool = False,
        paper_slippage_bps: float = 5.0,
        redis_manager: RedisManager | None = None,
        redis_db: int = 5,
    ) -> None:
        self._redis_url = redis_url
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._order_channel = order_channel
        self._fill_channel = fill_channel
        self._paper_mode = paper_mode
        self._paper_slippage_bps = paper_slippage_bps
        self._redis: Redis | None = None
        self._pubsub = None
        self._fill_task: asyncio.Task | None = None
        self._paper_order_counter: int = 0
        self.fill_queue: asyncio.Queue[OrderFill] = asyncio.Queue(maxsize=1_000)

    async def connect(self) -> None:
        """Connect to Redis and start fill subscription."""
        if self._redis_manager:
            self._redis = await self._redis_manager.get(self._redis_db, decode_responses=False)
        else:
            self._redis = Redis.from_url(self._redis_url, decode_responses=False)
            await self._redis.ping()
        logger.info("OrderPublisher connected to Redis (db=%d)", self._redis_db)

        # Subscribe to fills
        self._pubsub = self._redis.pubsub()
        await self._pubsub.subscribe(self._fill_channel)
        self._fill_task = asyncio.create_task(
            self._fill_listener(), name="fill-listener"
        )

    async def close(self) -> None:
        if self._fill_task:
            self._fill_task.cancel()
        if self._pubsub:
            await self._pubsub.unsubscribe(self._fill_channel)
            await self._pubsub.close()
        if self._redis:
            await self._redis.close()

    async def publish_order(self, order: OrderRequest) -> None:
        """Publish an order request to the OMS.

        In paper mode, simulates an immediate fill with slippage instead
        of publishing to Redis.
        """
        if self._paper_mode:
            await self._simulate_fill(order)
            return

        if self._redis is None:
            raise RuntimeError("OrderPublisher not connected")

        payload = orjson.dumps(
            {
                "strategy_id": order.strategy_id,
                "symbol": order.symbol,
                "side": order.side.value,
                "quantity": order.quantity,
                "price": order.price,
                "order_type": order.order_type.value,
                "stop_loss": order.stop_loss,
                "target": order.target,
                "tag": order.tag,
                "algo_id": order.algo_id,
                "broker_id": order.broker_id,
                "idempotency_key": order.idempotency_key,
                "trailing_stop_pct": order.trailing_stop_pct,
            }
        )
        await self._redis.publish(self._order_channel, payload)
        ORDERS_PUBLISHED.labels(
            strategy_id=order.strategy_id, side=order.side.value
        ).inc()
        logger.info(
            "Order published: %s %s %s qty=%d @ %.2f",
            order.strategy_id,
            order.side.value,
            order.symbol,
            order.quantity,
            order.price,
        )

    async def _simulate_fill(self, order: OrderRequest) -> None:
        """Simulate an immediate fill for paper trading."""
        import time as _time

        self._paper_order_counter += 1

        # Apply slippage: BUY fills higher, SELL fills lower
        slippage_mult = self._paper_slippage_bps / 10_000
        if order.side == OrderSide.BUY:
            fill_price = order.price * (1 + slippage_mult)
        else:
            fill_price = order.price * (1 - slippage_mult)

        fill = OrderFill(
            order_id=f"paper-{self._paper_order_counter}",
            strategy_id=order.strategy_id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            fill_price=round(fill_price, 2),
            timestamp=int(_time.time() * 1000),
            fees=0.0,
        )

        try:
            self.fill_queue.put_nowait(fill)
            FILLS_RECEIVED.labels(strategy_id=fill.strategy_id).inc()
        except asyncio.QueueFull:
            FILLS_DROPPED.inc()
            logger.warning("Paper fill queue full -- fill dropped")

        ORDERS_PUBLISHED.labels(
            strategy_id=order.strategy_id, side=order.side.value
        ).inc()
        logger.info(
            "[PAPER] Fill simulated: %s %s %s qty=%d @ %.2f (slippage=%.1fbps)",
            order.strategy_id,
            order.side.value,
            order.symbol,
            order.quantity,
            fill_price,
            self._paper_slippage_bps,
        )

    async def _fill_listener(self) -> None:
        """Listen for fill messages from OMS."""
        assert self._pubsub is not None
        try:
            async for message in self._pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    data = orjson.loads(message["data"])
                    fill = OrderFill(
                        order_id=data["order_id"],
                        strategy_id=data["strategy_id"],
                        symbol=data["symbol"],
                        side=OrderSide(data["side"]),
                        quantity=data["quantity"],
                        fill_price=data["fill_price"],
                        timestamp=data["timestamp"],
                        fees=data.get("fees", 0.0),
                    )
                    try:
                        self.fill_queue.put_nowait(fill)
                        FILLS_RECEIVED.labels(
                            strategy_id=fill.strategy_id
                        ).inc()
                    except asyncio.QueueFull:
                        FILLS_DROPPED.inc()
                        logger.warning(
                            "Fill queue full (%d) -- fill dropped: %s order=%s",
                            self.fill_queue.maxsize,
                            fill.symbol,
                            fill.order_id,
                        )
                except Exception:
                    logger.exception("Error parsing fill message")
        except asyncio.CancelledError:
            pass
