"""OrderPublisher -- send orders to OMS (Pod 5) via Redis pub/sub.

Orders are serialised with ``orjson`` and published to the ``orders:new``
Redis channel.  The OMS subscribes to this channel and routes orders to
the appropriate broker.

Also subscribes to ``orders:fill`` and ``orders:ack`` to receive fill and
acknowledgement messages.
"""

from __future__ import annotations

import asyncio
import logging
import time

import orjson
from redis.asyncio import Redis

from chetak_config_common.clock import now_ms
from chetak_infra_common import RedisManager

from ..metrics import (
    ACKS_DROPPED,
    FILLS_BACKPRESSURE,
    FILLS_DROPPED,
    FILLS_RECEIVED,
    ORDER_PUBLISH_FAILURES,
    ORDER_RATE_LIMITED,
    ORDERS_PUBLISHED,
)
from ..models import OrderFill, OrderRequest, OrderSide

logger = logging.getLogger(__name__)

# Fill queue put timeout -- block briefly rather than drop immediately
_FILL_PUT_TIMEOUT: float = 2.0

# Heartbeat interval for OMS health check (tighter to reduce blind spot)
_HEARTBEAT_INTERVAL: float = 3.0
_HEARTBEAT_TIMEOUT: float = 8.0


class _RateLimiter:
    """Token-bucket rate limiter for order publishing."""

    def __init__(
        self,
        per_strategy_limit: int = 10,
        aggregate_limit: int = 50,
    ) -> None:
        self._per_strategy_limit = per_strategy_limit
        self._aggregate_limit = aggregate_limit
        self._strategy_counts: dict[str, list[float]] = {}
        self._aggregate_times: list[float] = []

    def allow(self, strategy_id: str) -> bool:
        """Check if an order is allowed under rate limits."""
        now = time.monotonic()
        window = 1.0  # 1 second window

        # Aggregate check
        self._aggregate_times = [t for t in self._aggregate_times if now - t < window]
        if len(self._aggregate_times) >= self._aggregate_limit:
            return False

        # Per-strategy check
        times = self._strategy_counts.get(strategy_id, [])
        times = [t for t in times if now - t < window]
        self._strategy_counts[strategy_id] = times
        if len(times) >= self._per_strategy_limit:
            return False

        # Record
        self._aggregate_times.append(now)
        times.append(now)
        self._strategy_counts[strategy_id] = times
        return True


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
        ack_channel: str = "orders:ack",
        paper_mode: bool = False,
        paper_slippage_bps: float = 5.0,
        paper_capital: float = 1_000.0,
        redis_manager: RedisManager | None = None,
        redis_db: int = 5,
        rate_limit_per_strategy: int = 10,
        rate_limit_aggregate: int = 50,
    ) -> None:
        self._redis_url = redis_url
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._order_channel = order_channel
        self._fill_channel = fill_channel
        self._ack_channel = ack_channel
        self._paper_mode = paper_mode
        self._paper_slippage_bps = paper_slippage_bps
        self._paper_capital = paper_capital
        self._paper_starting_capital = paper_capital
        self._paper_realized_pnl = 0.0
        self._paper_used_margin = 0.0
        self._redis: Redis | None = None
        self._pubsub = None
        self._fill_task: asyncio.Task | None = None
        self._ack_task: asyncio.Task | None = None
        self._heartbeat_task: asyncio.Task | None = None
        self._paper_order_counter: int = 0
        self.fill_queue: asyncio.Queue[OrderFill] = asyncio.Queue(maxsize=10_000)
        self.ack_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=100_000)
        self._transport = None  # OrderTransport (set via set_transport)
        self._rate_limiter = _RateLimiter(
            per_strategy_limit=rate_limit_per_strategy,
            aggregate_limit=rate_limit_aggregate,
        )
        self._oms_available: bool = True

    # ── Paper capital tracking ────────────────────────────────────────

    @property
    def paper_equity(self) -> float:
        """Current equity = starting capital + realized P&L."""
        return self._paper_starting_capital + self._paper_realized_pnl

    @property
    def paper_available(self) -> float:
        """Available margin for new trades."""
        return max(0.0, self.paper_equity - self._paper_used_margin)

    def record_paper_pnl(self, realized_pnl: float) -> None:
        """Called when a round-trip completes to update equity."""
        self._paper_realized_pnl += realized_pnl

    async def connect(self) -> None:
        """Connect to Redis and start fill + ack subscriptions."""
        await self.connect_redis()

        # Subscribe to fills and acks
        self._pubsub = self._redis.pubsub()
        await self._pubsub.subscribe(self._fill_channel, self._ack_channel)
        self._fill_task = asyncio.create_task(
            self._fill_listener(), name="fill-listener"
        )

        # Start OMS heartbeat monitor
        self._heartbeat_task = asyncio.create_task(
            self._heartbeat_monitor(), name="oms-heartbeat"
        )

    async def connect_redis(self) -> None:
        """Connect to Redis for stream persistence (no pub/sub or heartbeat).

        Used in paper mode where OMS listeners are unnecessary but Redis
        Streams are needed for ``fills:persist`` persistence.
        """
        if self._redis is not None:
            return
        if self._redis_manager:
            self._redis = await self._redis_manager.get(self._redis_db, decode_responses=False)
        else:
            self._redis = Redis.from_url(self._redis_url, decode_responses=False)
            await self._redis.ping()
        logger.info("OrderPublisher Redis connected (db=%d)", self._redis_db)

    def set_transport(self, transport) -> None:
        """Inject OrderTransport for pluggable delivery (DIP)."""
        self._transport = transport

    async def close(self) -> None:
        if self._fill_task:
            self._fill_task.cancel()
        if self._ack_task:
            self._ack_task.cancel()
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
        if self._pubsub:
            await self._pubsub.unsubscribe(self._fill_channel, self._ack_channel)
            await self._pubsub.aclose()
        if self._redis:
            await self._redis.aclose()

    async def publish_order(self, order: OrderRequest) -> bool:
        """Publish an order request to the OMS.

        In paper mode, simulates an immediate fill with slippage instead
        of publishing to Redis.

        Returns True if published successfully, False if failed.
        """
        if self._paper_mode:
            return await self._simulate_fill(order)

        if self._redis is None:
            logger.critical(
                "ORDER LOST: Redis not connected. strategy=%s symbol=%s side=%s qty=%d",
                order.strategy_id, order.symbol, order.side.value, order.quantity,
            )
            ORDER_PUBLISH_FAILURES.labels(
                strategy_id=order.strategy_id, reason="redis_disconnected",
            ).inc()
            return False

        # Rate limiting
        if not self._rate_limiter.allow(order.strategy_id):
            logger.warning(
                "Order rate-limited: strategy=%s symbol=%s",
                order.strategy_id, order.symbol,
            )
            ORDER_RATE_LIMITED.labels(strategy_id=order.strategy_id).inc()
            return False

        # OMS availability check
        if not self._oms_available:
            logger.error(
                "ORDER BLOCKED: OMS unavailable (heartbeat timeout). "
                "strategy=%s symbol=%s",
                order.strategy_id, order.symbol,
            )
            ORDER_PUBLISH_FAILURES.labels(
                strategy_id=order.strategy_id, reason="oms_unavailable",
            ).inc()
            return False

        payload = orjson.dumps(
            {
                "strategy_id": order.strategy_id,
                "symbol": order.symbol,
                "side": order.side.value,
                "quantity": order.quantity,
                "price": str(order.price),
                "order_type": order.order_type.value,
                "stop_loss": str(order.stop_loss) if order.stop_loss is not None else None,
                "target": str(order.target) if order.target is not None else None,
                "tag": order.tag,
                "algo_id": order.algo_id,
                "broker_id": order.broker_id,
                "idempotency_key": order.idempotency_key,
                "trailing_stop_pct": order.trailing_stop_pct,
                "product_type": order.product_type.value,
                "metadata": order.metadata if order.metadata else {},
            }
        )
        try:
            if self._transport is not None:
                success = await self._transport.send(payload)
                if not success:
                    raise RuntimeError("Transport send returned False")
            else:
                await self._redis.publish(self._order_channel, payload)
        except Exception:
            logger.critical(
                "ORDER LOST: publish failed. strategy=%s symbol=%s side=%s qty=%d",
                order.strategy_id, order.symbol, order.side.value, order.quantity,
            )
            ORDER_PUBLISH_FAILURES.labels(
                strategy_id=order.strategy_id, reason="redis_error",
            ).inc()
            return False

        ORDERS_PUBLISHED.labels(
            strategy_id=order.strategy_id, side=order.side.value
        ).inc()
        logger.info(
            "Order published: %s %s %s qty=%d @ %s",
            order.strategy_id,
            order.side.value,
            order.symbol,
            order.quantity,
            order.price,
        )

        # Publish decision event for UI activity feed (fire-and-forget)
        try:
            import time as _time

            decision_event = orjson.dumps({
                "type": "signal_generated",
                "strategy_id": order.strategy_id,
                "symbol": order.symbol,
                "side": order.side.value,
                "quantity": order.quantity,
                "confidence": (order.metadata or {}).get("signal_confidence", 0.0),
                "regime": (order.metadata or {}).get("regime", "unknown"),
                "combined_penalty": (order.metadata or {}).get("combined_penalty", 1.0),
                "timestamp": _time.time(),
            })
            await self._redis.publish("decisions:feed", decision_event)
        except Exception:
            logger.debug("decisions:feed publish failed", exc_info=True)

        return True

    async def _simulate_fill(self, order: OrderRequest) -> bool:
        """Simulate an immediate fill for paper trading.

        Returns True if fill succeeded, False if rejected (insufficient capital,
        invalid price). Returning False allows signal_service to suppress
        repeat signals for the same strategy×symbol.
        """
        from decimal import ROUND_HALF_UP, Decimal

        if order.price <= 0:
            logger.error(
                "Paper fill skipped: zero/negative price. symbol=%s strategy=%s",
                order.symbol, order.strategy_id,
            )
            return False

        self._paper_order_counter += 1

        # Apply slippage: BUY fills higher, SELL fills lower
        slippage_mult = Decimal(str(self._paper_slippage_bps)) / Decimal("10000")
        price_d = Decimal(str(float(order.price)))
        if order.side == OrderSide.BUY:
            fill_price = price_d * (1 + slippage_mult)
        else:
            fill_price = price_d * (1 - slippage_mult)
        fill_price = fill_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        # Paper capital check — reject fills that exceed available margin
        notional = float(order.quantity) * float(fill_price)
        if order.side == OrderSide.BUY:
            if notional > self.paper_available:
                logger.warning(
                    "[PAPER] Fill REJECTED: insufficient capital. "
                    "needed=%.2f available=%.2f equity=%.2f strategy=%s symbol=%s",
                    notional, self.paper_available, self.paper_equity,
                    order.strategy_id, order.symbol,
                )
                return False
            self._paper_used_margin += notional
        else:
            # Sell releases margin
            self._paper_used_margin = max(0.0, self._paper_used_margin - notional)

        # Sprint 6: Estimate realistic transaction costs for paper fills
        # (was Decimal("0") — made paper P&L unrealistically high)
        try:
            from chetak_analytics_common.fill_math import estimate_transaction_cost

            estimated_fees = estimate_transaction_cost(
                fill_price, order.quantity, order.side.value,
                product_type=getattr(order, "product_type", None)
                and order.product_type.value or "MIS",
            )
        except Exception:
            estimated_fees = Decimal("0")

        fill = OrderFill(
            order_id=f"paper-{self._paper_order_counter}",
            strategy_id=order.strategy_id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            fill_price=fill_price,
            timestamp=now_ms(),
            fees=estimated_fees,
        )

        try:
            await asyncio.wait_for(
                self.fill_queue.put(fill), timeout=_FILL_PUT_TIMEOUT,
            )
            FILLS_RECEIVED.labels(strategy_id=fill.strategy_id).inc()
        except (TimeoutError, asyncio.QueueFull):
            FILLS_DROPPED.inc()
            FILLS_BACKPRESSURE.inc()
            logger.error(
                "Paper fill queue full (size=%d) -- fill LOST: %s %s",
                self.fill_queue.maxsize, fill.order_id, fill.symbol,
            )

        ORDERS_PUBLISHED.labels(
            strategy_id=order.strategy_id, side=order.side.value
        ).inc()
        logger.info(
            "[PAPER] Fill simulated: %s %s %s qty=%d @ %s (slippage=%.1fbps)",
            order.strategy_id,
            order.side.value,
            order.symbol,
            order.quantity,
            fill_price,
            self._paper_slippage_bps,
        )

        # Persist paper fill to Redis Stream for worker DB writer
        await self._persist_paper_fill(order, fill, fill_price)
        return True

    async def _persist_paper_fill(
        self, order: OrderRequest, fill: OrderFill, fill_price,
    ) -> None:
        """Publish paper fill to Redis Stream for async DB persistence.

        Fire-and-forget — failure must NOT block the paper fill path.
        The worker drains ``fills:persist`` and writes to orders + fills tables.
        """
        if self._redis is None:
            return
        try:
            from decimal import Decimal as _Decimal

            from chetak_analytics_common.fill_math import slippage_bps

            slip = float(slippage_bps(_Decimal(str(fill_price)), _Decimal(str(order.price)), is_buy=(order.side == OrderSide.BUY)))
            await self._redis.xadd(
                "fills:persist",
                {
                    "order_id": fill.order_id,
                    "strategy_id": order.strategy_id,
                    "symbol": order.symbol,
                    "side": order.side.value,
                    "quantity": str(order.quantity),
                    "fill_price": str(fill_price),
                    "fees": str(fill.fees),
                    "timestamp": str(fill.timestamp),
                    "order_type": order.order_type.value,
                    "product_type": order.product_type.value,
                    "algo_id": order.algo_id or "",
                    "fill_source": "PAPER",
                    "slippage_bps": str(round(slip, 2)),
                },
                maxlen=100_000,
                approximate=True,
            )
        except Exception:
            logger.warning("Paper fill stream publish failed (non-blocking)", exc_info=True)

    async def _fill_listener(self) -> None:
        """Listen for fill and ack messages from OMS."""
        assert self._pubsub is not None
        try:
            async for message in self._pubsub.listen():
                if message["type"] != "message":
                    continue

                channel = message.get("channel", b"")
                if isinstance(channel, bytes):
                    channel = channel.decode()

                if channel == self._ack_channel:
                    await self._process_ack(message["data"])
                elif channel == self._fill_channel:
                    await self._process_fill(message["data"])
        except asyncio.CancelledError:
            pass

    async def _process_fill(self, raw_data: bytes) -> None:
        """Parse and enqueue a fill message."""
        from decimal import Decimal

        try:
            data = orjson.loads(raw_data)
            fill = OrderFill(
                order_id=data["order_id"],
                strategy_id=data["strategy_id"],
                symbol=data["symbol"],
                side=OrderSide(data["side"]),
                quantity=data["fill_qty"],
                fill_price=Decimal(str(data["fill_price"])),
                timestamp=data["timestamp"],
                fees=Decimal(str(data.get("fees", 0))),
            )
            try:
                await asyncio.wait_for(
                    self.fill_queue.put(fill), timeout=_FILL_PUT_TIMEOUT,
                )
                FILLS_RECEIVED.labels(strategy_id=fill.strategy_id).inc()
            except TimeoutError:
                FILLS_DROPPED.inc()
                FILLS_BACKPRESSURE.inc()
                logger.error(
                    "FILL DROPPED: queue full (%d) after %.1fs timeout: %s order=%s",
                    self.fill_queue.maxsize,
                    _FILL_PUT_TIMEOUT,
                    fill.symbol,
                    fill.order_id,
                )
        except Exception:
            logger.exception("Error parsing fill message")

    async def _process_ack(self, raw_data: bytes) -> None:
        """Parse and enqueue an order acknowledgment message."""
        try:
            data = orjson.loads(raw_data)
            try:
                self.ack_queue.put_nowait(data)
            except asyncio.QueueFull:
                ACKS_DROPPED.inc()
                logger.warning(
                    "Ack queue full -- ack dropped: order=%s status=%s",
                    data.get("order_id", "?"),
                    data.get("status", "?"),
                )
            # Log rejections at ERROR level
            status = data.get("status", "")
            if status in ("REJECTED", "rejected"):
                logger.error(
                    "Order REJECTED by OMS: order=%s strategy=%s reason=%s",
                    data.get("order_id", "?"),
                    data.get("strategy_id", "?"),
                    data.get("reason", "unknown"),
                )
        except Exception:
            logger.exception("Error parsing ack message")

    async def _heartbeat_monitor(self) -> None:
        """Monitor OMS availability via Redis heartbeat key."""
        while True:
            try:
                await asyncio.sleep(_HEARTBEAT_INTERVAL)
                if self._redis is None:
                    self._oms_available = False
                    continue
                try:
                    await self._redis.set(
                        "engine:heartbeat", b"1", ex=int(_HEARTBEAT_TIMEOUT),
                    )
                    # Check if OMS heartbeat exists
                    oms_hb = await self._redis.get("oms:heartbeat")
                    was_available = self._oms_available
                    self._oms_available = oms_hb is not None
                    if not self._oms_available and was_available:
                        logger.error(
                            "OMS heartbeat lost -- blocking new orders until recovered"
                        )
                    elif self._oms_available and not was_available:
                        logger.info("OMS heartbeat recovered -- resuming order flow")
                except Exception:
                    self._oms_available = False
                    logger.error("Redis heartbeat check failed")
            except asyncio.CancelledError:
                break
