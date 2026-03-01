"""OrderSubmissionService -- guard pipeline + order creation + broker routing.

Extracted from ``LocalOMSGateway.submit_order()`` as a focused SRP service.
Gateway will delegate to this service in Task 6.

QCLAW: Q-Logic layer (no infrastructure imports).
"""
from __future__ import annotations

import asyncio
import logging
import time as _time
import uuid
from collections import OrderedDict
from typing import Any

from chetak_events import EventPublisher, OrderPlacedEvent
from chetak_models.order import OrderAck, OrderRequest

from ..guards.protocol import GuardContext, GuardPipeline
from ..models import ManagedOrder, OrderAckFactory, OrderStatus

try:
    from ..monitoring.business_metrics import record_waterfall_phase
except ImportError:  # pragma: no cover
    def record_waterfall_phase(waterfall: dict[str, int]) -> None:  # type: ignore[misc]
        """No-op fallback when monitoring module is unavailable."""

logger = logging.getLogger(__name__)

__all__ = ["OrderSubmissionService"]

# Retry config for transient broker failures
_BROKER_MAX_RETRIES = 3
_BROKER_BASE_DELAY = 0.05  # 50 ms
_BROKER_MAX_DELAY = 1.0  # 1 s cap

# Terminal order states eligible for eviction from the bounded cache
_TERMINAL_STATES = frozenset({
    OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED,
})
MAX_CACHED_ORDERS = 10_000


class OrderSubmissionService:
    """Handles guard pipeline execution, order creation, and broker routing.

    Dependencies are injected via ``configure()`` -- keeps ``__init__``
    lightweight and testable.
    """

    def __init__(self) -> None:
        # Order state
        self._orders: OrderedDict[str, ManagedOrder] = OrderedDict()
        self._symbol_orders: dict[str, list[str]] = {}  # symbol -> [order_ids]
        self._broker_map: dict[str, str] = {}  # order_id -> broker_name

        # Idempotency: map idempotency_key -> (order_id, timestamp) with TTL eviction.
        self._idempotency_map: OrderedDict[str, tuple[str, float]] = OrderedDict()

        # Guard pipeline (empty by default -- all orders pass)
        self._guard_pipeline: GuardPipeline = GuardPipeline([])

        # Components (wired via configure())
        self._router: Any = None
        self._lifecycle: Any = None
        self._risk_layer3: Any = None
        self._event_publisher: EventPublisher | None = None
        self._outbox_publisher: Any = None
        self._redis_manager: Any = None
        self._margin_simulator: Any = None

        # Serialization lock: guard chain + order creation
        self._submit_lock = asyncio.Lock()

    def configure(
        self,
        guard_pipeline: GuardPipeline | None = None,
        router: Any = None,
        lifecycle: Any = None,
        risk_layer3: Any = None,
        event_publisher: Any = None,
        outbox_publisher: Any = None,
        redis_manager: Any = None,
        margin_simulator: Any = None,
    ) -> None:
        """Wire dependencies. Call once during app startup."""
        if guard_pipeline is not None:
            self._guard_pipeline = guard_pipeline
        if router is not None:
            self._router = router
        if lifecycle is not None:
            self._lifecycle = lifecycle
        if risk_layer3 is not None:
            self._risk_layer3 = risk_layer3
        if event_publisher is not None:
            self._event_publisher = event_publisher
        if outbox_publisher is not None:
            self._outbox_publisher = outbox_publisher
        if redis_manager is not None:
            self._redis_manager = redis_manager
        if margin_simulator is not None:
            self._margin_simulator = margin_simulator
        logger.info("OrderSubmissionService configured")

    # ---- Properties -------------------------------------------------

    @property
    def total_orders(self) -> int:
        """Total number of orders (all states) in the cache."""
        return len(self._orders)

    def get_order(self, order_id: str) -> ManagedOrder | None:
        """Look up a cached order by ID."""
        return self._orders.get(order_id)

    def get_open_orders(self) -> list[ManagedOrder]:
        """Return all orders that are not in a terminal state."""
        return [
            m for m in self._orders.values()
            if m.status not in _TERMINAL_STATES
        ]

    # ---- Submission -------------------------------------------------

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        """Accept an order request, validate, route to broker, and return ack.

        The guard chain + order creation is serialized via ``_submit_lock`` to
        prevent concurrent submissions from racing on idempotency checks,
        daily count, and shared state.  The lock is released before broker
        routing so parallel broker calls remain possible.
        """
        # -- Guard chain (serialized) -----------------------------------
        async with self._submit_lock:
            ctx = GuardContext(
                redis_manager=self._redis_manager,
                orders=self._orders,
                symbol_orders=self._symbol_orders,
                idempotency_map=self._idempotency_map,
                margin_simulator=self._margin_simulator,
            )

            rejection = await self._guard_pipeline.run(request, ctx)
            if rejection is not None:
                return rejection

            # All guards passed -- create ManagedOrder
            order_id = str(uuid.uuid4())
            managed = ManagedOrder(order_id=order_id, request=request)
            managed.latency_waterfall["oms_received"] = int(_time.time() * 1000)
            self._orders[order_id] = managed
            self._symbol_orders.setdefault(request.symbol, []).append(order_id)
            self._evict_completed_orders()

            # Register idempotency key
            idem_key = getattr(request, "idempotency_key", None) or ""
            if idem_key:
                self._idempotency_map[idem_key] = (order_id, _time.time())

            managed.latency_waterfall["risk_checks_done"] = int(_time.time() * 1000)

            # Increment daily count AFTER all guards pass (not inside RiskLayer3)
            if self._risk_layer3 is not None:
                self._risk_layer3._daily_count += 1

        # -- Post-lock: logging + broker routing (parallel-safe) --------
        logger.info(
            "Order submitted: %s %s %s qty=%d algo=%s",
            order_id,
            request.symbol,
            request.side.value,
            request.quantity,
            getattr(request, "algo_id", "N/A"),
        )

        # Route to broker if router is wired
        if self._router and getattr(self._router, "connected_brokers", None):
            managed.latency_waterfall["sent_to_broker"] = int(_time.time() * 1000)
            try:
                broker_ack = await self._route_with_retry(managed)
            except Exception:
                # Clear idempotency key on unexpected broker errors
                idem_key = getattr(request, "idempotency_key", None) or ""
                if idem_key:
                    self._idempotency_map.pop(idem_key, None)
                raise
            if broker_ack.status == "accepted":
                managed.latency_waterfall["broker_ack"] = int(_time.time() * 1000)
                record_waterfall_phase(managed.latency_waterfall)
                self._broker_map[order_id] = self._select_broker_name(request)
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id,
                        OrderStatus.NEW,
                        OrderStatus.SUBMITTED,
                        symbol=request.symbol,
                    )
                self._fire_order_placed_event(order_id, request)
                return OrderAckFactory.accepted(order_id, request)
            else:
                managed.status = OrderStatus.REJECTED
                managed.rejection_reason = getattr(broker_ack, "message", "") or getattr(broker_ack, "reason", "") or ""
                # Clear idempotency key so engine retries are not blocked
                idem_key = getattr(request, "idempotency_key", None) or ""
                if idem_key:
                    self._idempotency_map.pop(idem_key, None)
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id,
                        OrderStatus.NEW,
                        OrderStatus.REJECTED,
                        reason=managed.rejection_reason,
                        symbol=request.symbol,
                    )
                return OrderAckFactory.rejected(
                    request, managed.rejection_reason, order_id=order_id,
                )

        # No broker configured -- accept locally (paper/sim mode)
        ack = OrderAckFactory.accepted(order_id, request)
        self._fire_order_placed_event(order_id, request)
        return ack

    # ---- Eviction ---------------------------------------------------

    def _evict_completed_orders(self) -> None:
        """Evict oldest completed orders when cache exceeds MAX_CACHED_ORDERS."""
        while len(self._orders) > MAX_CACHED_ORDERS:
            evicted = False
            for oid in list(self._orders.keys()):
                if self._orders[oid].status in _TERMINAL_STATES:
                    del self._orders[oid]
                    self._broker_map.pop(oid, None)
                    evicted = True
                    break
            if not evicted:
                break  # all remaining orders are open, stop evicting

    # ---- Event publishing -------------------------------------------

    def _fire_order_placed_event(self, order_id: str, request: OrderRequest) -> None:
        """Fire-and-forget OrderPlacedEvent to Kafka. Never blocks the order path."""
        if self._event_publisher is None and self._outbox_publisher is None:
            return
        event = OrderPlacedEvent(
            event_id="",
            timestamp=0,
            order_id=order_id,
            symbol=request.symbol,
            user_id=str(getattr(request, "user_id", "")),
            algo_id=getattr(request, "algo_id", ""),
            side=request.side.value,
            quantity=float(request.quantity),
            price=float(request.price),
            order_type=(
                request.order_type.value
                if hasattr(request.order_type, "value")
                else str(request.order_type)
            ),
            strategy_id=request.strategy_id,
            broker=getattr(request, "broker_id", None),
        )
        try:
            asyncio.create_task(
                self._durable_publish_order_event(order_id, event),
                name=f"event-publish-{order_id}",
            )
        except RuntimeError:
            # No running event loop (e.g., during tests)
            logger.debug("No event loop -- skipping OrderPlacedEvent for %s", order_id)

    async def _durable_publish_order_event(
        self, order_id: str, event: Any,
    ) -> None:
        """Write to outbox (durable) then direct publish (belt-and-suspenders)."""
        if self._outbox_publisher is not None:
            try:
                import orjson

                payload = orjson.dumps({
                    "event": "order_placed",
                    "order_id": order_id,
                    "symbol": event.symbol,
                    "side": event.side,
                    "quantity": event.quantity,
                    "price": event.price,
                    "algo_id": event.algo_id,
                    "strategy_id": event.strategy_id,
                }).decode()
                await self._outbox_publisher.write("event_publisher", payload)
            except Exception:
                logger.warning("Outbox write failed for order %s", order_id, exc_info=True)

        # Direct publish (immediate, best-effort)
        await self._safe_publish_event(event)

    async def _safe_publish_event(self, event: Any) -> None:
        """Publish event to Kafka, swallowing exceptions (graceful degradation)."""
        try:
            if self._event_publisher is None:
                return
            await self._event_publisher.publish(event)
        except (MemoryError, SystemError):
            raise  # Re-raise critical system errors
        except Exception:
            logger.warning(
                "Event publish failed (graceful degradation)",
                extra={"event_type": type(event).__name__},
                exc_info=True,
            )

    # ---- Broker routing with retry ----------------------------------

    async def _route_with_retry(self, managed: ManagedOrder) -> OrderAck:
        """Route order to broker with exponential backoff on transient errors.

        Retries up to ``_BROKER_MAX_RETRIES`` times.  Only *connection*
        errors are retried; business rejections propagate immediately.
        """
        assert self._router is not None
        last_exc: Exception | None = None
        for attempt in range(_BROKER_MAX_RETRIES):
            try:
                return await self._router.route_order(managed)
            except (TimeoutError, ConnectionError, OSError) as exc:
                last_exc = exc
                delay = min(_BROKER_BASE_DELAY * (2 ** attempt), _BROKER_MAX_DELAY)
                logger.warning(
                    "Broker route attempt %d/%d failed (%s), retrying in %.3fs",
                    attempt + 1, _BROKER_MAX_RETRIES, exc, delay,
                )
                await asyncio.sleep(delay)
            except Exception:
                raise  # non-transient errors propagate immediately
        # All retries exhausted
        logger.error("Broker route failed after %d retries", _BROKER_MAX_RETRIES)
        return OrderAckFactory.rejected(
            managed.request,
            f"broker unreachable after {_BROKER_MAX_RETRIES} retries: {last_exc}",
            order_id=managed.order_id,
        )

    def _select_broker_name(self, request: OrderRequest) -> str:
        """Resolve broker name from request hint or first connected."""
        if request.broker_id:
            return request.broker_id
        if self._router:
            connected = getattr(self._router, "connected_brokers", [])
            return connected[0] if connected else ""
        return ""

    # ---- Daily reset ------------------------------------------------

    def reset_daily(self) -> None:
        """Reset daily counters and caches at pre-market."""
        if self._risk_layer3:
            self._risk_layer3.reset_daily()
        self._idempotency_map.clear()
        self._evict_completed_orders()
        logger.info("OrderSubmissionService daily reset complete")
