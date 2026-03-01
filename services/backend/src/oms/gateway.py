"""LocalOMSGateway -- in-process OMS implementation.

All external interactions with OMS go through the OMSGateway ABC
(defined in gateway_abc.py).  This module provides the default
in-process implementation that delegates to OrderRouter,
OrderLifecycle, FillTracker, and publishes events to Redis + Kafka.
"""
from __future__ import annotations

import asyncio
import logging
import time as _time
import uuid
from collections import OrderedDict
from decimal import Decimal
from typing import Any

from chetak_events import EventPublisher, OrderPlacedEvent
from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderAck, OrderRequest

from .funds_cache import FundsCache
from .gateway_abc import OMSGateway
from .guards.algo_registry_validator import AlgoRegistryValidator
from .guards.broker_rate_limiter import BrokerRateLimiter
from .guards.daily_loss_guard import DailyLossGuard
from .guards.kill_switch import KillSwitch, KillSwitchState
from .guards.risk_layer3 import RiskLayer3
from .guards.risk_pipeline_guard import RiskContextBuilder, RiskPipelineGuard
from .lifecycle.fill_tracker import FillTracker
from .lifecycle.order_lifecycle import OrderLifecycle
from .lifecycle.order_router import OrderRouter
from .models import ManagedOrder, OrderAckFactory, OrderStatus
from .monitoring.business_metrics import record_waterfall_phase
from .monitoring.reconciliation import ReconciliationEngine, ReconciliationReport

logger = logging.getLogger(__name__)

__all__ = ["LocalOMSGateway", "OMSGateway"]

# Retry config for transient broker failures
_BROKER_MAX_RETRIES = 3
_BROKER_BASE_DELAY = 0.05  # 50 ms
_BROKER_MAX_DELAY = 1.0    # 1 s cap

# Terminal order states eligible for eviction from the bounded cache
_TERMINAL_STATES = frozenset({
    OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED,
})
MAX_CACHED_ORDERS = 10_000


class LocalOMSGateway(OMSGateway):
    """In-process OMS gateway (default, OMS_MODE=local).

    Orchestrates order submission, routing, fills, and lifecycle.
    Dependencies are injected via ``configure()`` -- keeps __init__
    lightweight and testable.
    """

    def __init__(self) -> None:
        self._orders: OrderedDict[str, ManagedOrder] = OrderedDict()
        self._symbol_orders: dict[str, list[str]] = {}  # symbol -> [order_ids]
        self._broker_map: dict[str, str] = {}  # order_id -> broker_name

        # Idempotency: map idempotency_key -> (order_id, timestamp) with TTL eviction.
        # Keys older than 15 min are auto-evicted to ensure engine retries
        # are not permanently blocked (C-04 fix).
        self._idempotency_map: OrderedDict[str, tuple[str, float]] = OrderedDict()

        # Components (wired in configure)
        self._router: OrderRouter | None = None
        self._lifecycle: OrderLifecycle | None = None
        self._fill_tracker: FillTracker | None = None
        self._algo_validator: AlgoRegistryValidator | None = None
        self._event_publisher: EventPublisher | None = None
        self._risk_layer3: RiskLayer3 = RiskLayer3()
        self._funds_cache: FundsCache = FundsCache()
        self._risk_pipeline: RiskPipelineGuard = RiskPipelineGuard()
        self._risk_context_builder: RiskContextBuilder = RiskContextBuilder(funds_cache=self._funds_cache)
        self._kill_switch: KillSwitch = KillSwitch()
        self._reconciliation: ReconciliationEngine = ReconciliationEngine()
        self._broker_rate_limiter: BrokerRateLimiter = BrokerRateLimiter()
        self._daily_loss_guard: DailyLossGuard = DailyLossGuard(
            on_breach=self._handle_daily_loss_breach,
        )
        self._redis_manager = None  # Set via set_redis_manager()
        self._outbox_publisher = None  # Set via set_outbox_publisher()
        self._kill_switch_lock = asyncio.Lock()
        self._submit_lock = asyncio.Lock()
        self._fill_lock = asyncio.Lock()
        self._kill_switch_cancelling = False  # H-05: fence to reject fills during cancel
        self._update_listener_task: asyncio.Task | None = None
        self._cancel_listener_task: asyncio.Task | None = None

        # Phase 12: Margin Simulator (lazy import to avoid crash if scipy missing)
        self._margin_simulator: Any = None
        try:
            from .risk.margin_simulator import MarginSimulator
            self._margin_simulator = MarginSimulator(funds_cache=self._funds_cache)
        except ImportError:
            logger.warning("MarginSimulator unavailable — scipy/numpy not installed")

    @property
    def reconciliation(self) -> ReconciliationEngine:
        """Access the reconciliation engine."""
        return self._reconciliation

    @property
    def kill_switch(self) -> KillSwitch:
        """Access the kill switch for status checks and activation."""
        return self._kill_switch

    def configure(
        self,
        router: OrderRouter,
        lifecycle: OrderLifecycle,
        fill_tracker: FillTracker,
        algo_validator: AlgoRegistryValidator | None = None,
        event_publisher: EventPublisher | None = None,
        risk_layer3: RiskLayer3 | None = None,
        risk_pipeline: RiskPipelineGuard | None = None,
    ) -> None:
        """Wire internal components. Call once during app startup."""
        self._router = router
        self._lifecycle = lifecycle
        self._fill_tracker = fill_tracker
        self._algo_validator = algo_validator
        self._event_publisher = event_publisher
        if risk_layer3 is not None:
            self._risk_layer3 = risk_layer3
        if risk_pipeline is not None:
            self._risk_pipeline = risk_pipeline
        logger.info(
            "LocalOMSGateway configured with router + lifecycle + fill_tracker"
            + (" + algo_validator" if algo_validator else "")
            + (" + event_publisher" if event_publisher else "")
            + (" + risk_layer3" if risk_layer3 else "")
            + (" + risk_pipeline" if risk_pipeline else ""),
        )

    def set_redis_manager(self, redis_manager) -> None:
        """Inject RedisManager for daily loss guard."""
        self._redis_manager = redis_manager

    def set_outbox_publisher(self, outbox_publisher) -> None:
        """Inject OutboxPublisher for durable event delivery."""
        self._outbox_publisher = outbox_publisher

    async def _handle_daily_loss_breach(self, pnl: float, limit: float) -> None:
        """Activate kill switch and cancel all orders on daily loss breach."""
        logger.critical(
            "DAILY LOSS BREACH: pnl=%.0f limit=%.0f — activating kill switch",
            pnl, limit,
        )
        await self.activate_kill_switch(
            triggered_by="oms:daily_loss_guard",
            reason=f"Daily loss {pnl:.0f} exceeds limit {-limit:.0f}",
        )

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

    def _evict_stale_idempotency_keys(self, max_age_s: float = 900.0) -> None:
        """Evict idempotency keys older than max_age_s (default 15 min)."""
        import time as _time
        now = _time.time()
        while self._idempotency_map:
            key, (oid, ts) = next(iter(self._idempotency_map.items()))
            if now - ts > max_age_s:
                del self._idempotency_map[key]
            else:
                break  # Ordered by insertion time, rest are newer

    def reset_daily(self) -> None:
        """Reset all daily counters and caches at pre-market.

        Chains reset_daily() on: risk_layer3, fill_tracker,
        idempotency map, and completed order cache.
        """
        if self._risk_layer3:
            self._risk_layer3.reset_daily()
        if self._fill_tracker:
            self._fill_tracker.reset_daily()
        self._idempotency_map.clear()
        self._evict_completed_orders()
        logger.info("OMS gateway daily reset complete")

    # ── Guard methods ─────────────────────────────────────────────

    def _check_kill_switch(self, request: OrderRequest) -> OrderAck | None:
        """Return rejection OrderAck if kill switch is active, else None."""
        allowed, reason = self._kill_switch.check_order_allowed()
        if not allowed:
            return OrderAckFactory.rejected(request, reason)
        return None

    async def _check_algo_id(self, request: OrderRequest) -> OrderAck | None:
        """Return rejection OrderAck if algo_id fails SEBI validation, else None."""
        if self._algo_validator is None:
            return None
        algo_ok, algo_reason = await self._algo_validator.validate(request.algo_id)
        if not algo_ok:
            logger.warning(
                "Order rejected -- %s (strategy=%s symbol=%s)",
                algo_reason, request.strategy_id, request.symbol,
            )
            return OrderAckFactory.rejected(request, algo_reason)
        return None

    def _check_idempotency(self, request: OrderRequest) -> OrderAck | None:
        """Return duplicate OrderAck if idempotency key already processed, else None."""
        # Auto-evict stale keys (24h TTL)
        self._evict_stale_idempotency_keys()

        idem_key = getattr(request, "idempotency_key", None) or ""
        if not idem_key or idem_key not in self._idempotency_map:
            return None
        existing_id, _ts = self._idempotency_map[idem_key]
        existing = self._orders.get(existing_id)
        logger.info("Idempotent duplicate detected: key=%s -> order=%s", idem_key, existing_id)
        return OrderAckFactory.duplicate(
            existing_id, request, existing.status.value if existing else "accepted"
        )

    def _check_risk_layer3(self, request: OrderRequest) -> OrderAck | None:
        """Return rejection OrderAck if Layer 3 risk checks fail, else None."""
        result = self._risk_layer3.check(request)
        if not result.approved:
            logger.warning(
                "Order rejected by RiskLayer3 -- %s (strategy=%s symbol=%s)",
                result.reason, request.strategy_id, request.symbol,
            )
            return OrderAckFactory.rejected(request, f"risk_layer3: {result.reason}")
        return None

    def _check_risk_pipeline(self, request: OrderRequest) -> OrderAck | None:
        """Return rejection OrderAck if RiskPipeline checks fail, else None."""
        return self._risk_pipeline.check(request)

    def _check_broker_rate_limit(self, request: OrderRequest) -> OrderAck | None:
        """Return rejection OrderAck if broker rate limit exceeded, else None."""
        return self._broker_rate_limiter.check(request)

    def _check_wash_trade(self, request: OrderRequest) -> OrderAck | None:
        """Return rejection OrderAck if this order creates a wash trade with another strategy."""
        from chetak_models.order import OrderSide, OrderType

        from .models import OrderStatus
        if request.order_type != OrderType.LIMIT:
            return None

        # Get all recent orders for this symbol
        order_ids = self._symbol_orders.get(request.symbol, [])
        for oid in order_ids:
            managed = self._orders.get(oid)
            if not managed:
                continue

            # Only consider active orders from a DIFFERENT strategy executing on the SAME broker terminal
            if managed.status in (OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED):
                continue
            if managed.request.strategy_id == request.strategy_id:
                continue
            if managed.request.order_type != OrderType.LIMIT:
                continue

            # Check price crossings
            opp_price = managed.request.price
            if request.side == OrderSide.BUY and managed.request.side == OrderSide.SELL:
                if request.price >= opp_price:
                    logger.warning("Wash trade prevented! %s BUY @ %s crosses %s SELL @ %s",
                                   request.strategy_id, request.price, managed.request.strategy_id, opp_price)
                    return OrderAckFactory.rejected(request, f"Wash trade threshold crossed with {managed.request.strategy_id}")
            elif request.side == OrderSide.SELL and managed.request.side == OrderSide.BUY:
                if request.price <= opp_price:
                    logger.warning("Wash trade prevented! %s SELL @ %s crosses %s BUY @ %s",
                                   request.strategy_id, request.price, managed.request.strategy_id, opp_price)
                    return OrderAckFactory.rejected(request, f"Wash trade threshold crossed with {managed.request.strategy_id}")

        return None

    # ── Order submission ──────────────────────────────────────────

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        """Accept an order request, validate, route to broker, and return ack.

        The guard chain + order creation is serialized via _submit_lock to
        prevent concurrent submissions from racing on idempotency checks,
        daily count, and shared state.  The lock is released before broker
        routing so parallel broker calls remain possible.
        """
        # ── Guard chain (serialized) ──────────────────────────────────
        async with self._submit_lock:
            if ack := self._check_kill_switch(request):
                return ack
            if ack := await self._check_algo_id(request):
                return ack
            if ack := self._check_idempotency(request):
                return ack
            if ack := self._check_risk_layer3(request):
                return ack
            if ack := self._check_risk_pipeline(request):
                return ack
            if request.quantity <= 0:
                return OrderAckFactory.rejected(request, "quantity must be positive")
            if ack := self._check_wash_trade(request):
                return ack
            if ack := self._check_broker_rate_limit(request):
                return ack

            # Defense-in-depth: reject if engine-reported daily loss exceeds OMS limit
            if self._redis_manager is not None:
                if ack := await self._daily_loss_guard.check(request, self._redis_manager):
                    return ack

            # Phase 12: Pre-Trade Margin & Greek Portfolio Simulation Check
            if self._margin_simulator:
                try:
                    simulated_impact = await self._margin_simulator.simulate_trade(request)
                    if abs(simulated_impact.net_delta) > self._margin_simulator.max_portfolio_delta:
                        logger.warning(
                            "Order rejected — excessive portfolio delta: %.2f (limit %.2f)",
                            simulated_impact.net_delta, self._margin_simulator.max_portfolio_delta,
                        )
                        return OrderAckFactory.rejected(
                            request, f"Excessive Portfolio Delta: {simulated_impact.net_delta:.2f}",
                        )
                    if simulated_impact.margin_span > self._margin_simulator.max_margin:
                        logger.warning(
                            "Order rejected — insufficient margin: required %s, available %s",
                            simulated_impact.margin_span, self._margin_simulator.max_margin,
                        )
                        return OrderAckFactory.rejected(
                            request,
                            f"Insufficient margin: required {simulated_impact.margin_span:.0f}, "
                            f"available {self._margin_simulator.max_margin:.0f}",
                        )
                except Exception:
                    logger.exception("Margin simulation failed — rejecting order (fail-closed)")
                    return OrderAckFactory.rejected(request, "Margin simulation error")

            order_id = str(uuid.uuid4())
            managed = ManagedOrder(order_id=order_id, request=request)
            managed.latency_waterfall["oms_received"] = int(_time.time() * 1000)
            self._orders[order_id] = managed
            self._symbol_orders.setdefault(request.symbol, []).append(order_id)
            self._evict_completed_orders()

            # Register idempotency key for this order (with timestamp for TTL eviction)
            idem_key = getattr(request, "idempotency_key", None) or ""
            if idem_key:
                self._idempotency_map[idem_key] = (order_id, _time.time())

            managed.latency_waterfall["risk_checks_done"] = int(_time.time() * 1000)
            # Increment daily count AFTER all guards pass (not inside RiskLayer3)
            self._risk_layer3._daily_count += 1

        # ── Post-lock: logging + broker routing (parallel-safe) ───────
        logger.info(
            "Order submitted: %s %s %s qty=%d algo=%s",
            order_id,
            request.symbol,
            request.side.value,
            request.quantity,
            getattr(request, "algo_id", "N/A"),
        )

        # Route to broker if router is wired
        if self._router and self._router.connected_brokers:
            managed.latency_waterfall["sent_to_broker"] = int(_time.time() * 1000)
            try:
                broker_ack = await self._route_with_retry(managed)
            except Exception:
                # C-04: Clear idempotency key on unexpected broker errors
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
                        order_id, OrderStatus.NEW, OrderStatus.SUBMITTED,
                        symbol=request.symbol,
                    )
                self._fire_order_placed_event(order_id, request)
                return OrderAckFactory.accepted(order_id, request)
            else:
                managed.status = OrderStatus.REJECTED
                managed.rejection_reason = broker_ack.message
                # Clear idempotency key so engine retries are not permanently blocked
                idem_key = getattr(request, "idempotency_key", None) or ""
                if idem_key:
                    self._idempotency_map.pop(idem_key, None)
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id, OrderStatus.NEW, OrderStatus.REJECTED,
                        reason=broker_ack.message,
                        symbol=request.symbol,
                    )
                return OrderAckFactory.rejected(request, broker_ack.message, order_id=order_id)

        # No broker configured -- accept locally (paper/sim mode)
        ack = OrderAckFactory.accepted(order_id, request)
        self._fire_order_placed_event(order_id, request)
        return ack

    # ── Cancellation ──────────────────────────────────────────────

    async def cancel_order(self, order_id: str, reason: str = "user_cancel") -> OrderAck:
        managed = self._orders.get(order_id)
        if not managed:
            # Construct a minimal request for the factory (order not in cache)
            not_found_request = OrderRequest(
                strategy_id="", symbol="", side=OrderSide.BUY,
                quantity=0, price=Decimal("0"), order_type=OrderType.MARKET,
            )
            return OrderAckFactory.rejected(
                not_found_request, "order not found", order_id=order_id,
            )

        # Cancel on broker
        broker_name = self._broker_map.get(order_id, "")
        if broker_name and self._router and managed.broker_order_id:
            cancelled = await self._router.cancel_broker_order(
                broker_name, managed.broker_order_id
            )
            if not cancelled:
                return OrderAckFactory.rejected(
                    managed.request, "broker cancel failed", order_id=order_id
                )

        prev_status = managed.status
        managed.status = OrderStatus.CANCELLED
        if self._lifecycle:
            await self._lifecycle.transition(
                order_id, prev_status, OrderStatus.CANCELLED,
                reason=reason,
                symbol=managed.request.symbol,
            )

        return OrderAckFactory.cancelled(order_id, managed.request, reason)

    # ── Fills ─────────────────────────────────────────────────────

    async def record_fill(
        self, order_id: str, fill_qty: int, fill_price: float | Decimal,
        broker_fill_id: str = "", fees: float | Decimal = 0.0,
    ) -> None:
        """Record a fill event and delegate to FillTracker.

        Protected by ``_fill_lock`` to prevent concurrent fills from racing
        on ``filled_qty`` updates (C-05 fix).
        """
        async with self._fill_lock:
            # H-05: Reject fills while kill switch cancel is in progress
            if self._kill_switch_cancelling or self._kill_switch.state == KillSwitchState.TRIGGERED:
                logger.warning(
                    "Fill rejected: kill switch active — order=%s qty=%d",
                    order_id, fill_qty,
                )
                return

            # Ensure Decimal at system boundary (accepts both float and Decimal)
            d_fill_price = fill_price if isinstance(fill_price, Decimal) else Decimal(str(fill_price))
            d_fees = fees if isinstance(fees, Decimal) else Decimal(str(fees))

            if self._fill_tracker:
                await self._fill_tracker.record_fill(
                    order_id=order_id,
                    fill_qty=fill_qty,
                    fill_price=d_fill_price,
                    broker_fill_id=broker_fill_id,
                    fees=d_fees,
                    managed_order=self._orders.get(order_id),
                )

            # Update local order state using Decimal arithmetic
            managed = self._orders.get(order_id)
            if managed:
                managed.latency_waterfall["fill_received"] = int(_time.time() * 1000)
                record_waterfall_phase(managed.latency_waterfall)
                prev_status = managed.status
                managed.filled_qty += fill_qty
                prev_qty = managed.filled_qty - fill_qty
                total_cost = managed.avg_fill_price * Decimal(str(prev_qty)) + d_fill_price * Decimal(str(fill_qty))
                managed.avg_fill_price = total_cost / Decimal(str(managed.filled_qty)) if managed.filled_qty else Decimal("0")

                # Phase 12: Update Shadow Portfolio Margin Simulator
                if self._margin_simulator is not None:
                    qty_multiplier = 1 if managed.request.side.value.lower() == "buy" else -1
                    self._margin_simulator.update_position(
                        managed.request.symbol,
                        managed.filled_qty * qty_multiplier,
                        float(managed.avg_fill_price)
                    )

                if managed.filled_qty >= managed.request.quantity:
                    # Use actual previous state for correct audit trail
                    from_state = (
                        OrderStatus.PARTIAL if prev_status == OrderStatus.PARTIAL
                        else OrderStatus.SUBMITTED
                    )
                    managed.status = OrderStatus.FILLED
                    if self._lifecycle:
                        await self._lifecycle.transition(
                            order_id, from_state, OrderStatus.FILLED,
                            symbol=managed.request.symbol,
                        )
                elif managed.status != OrderStatus.PARTIAL:
                    managed.status = OrderStatus.PARTIAL
                    if self._lifecycle:
                        await self._lifecycle.transition(
                            order_id, prev_status, OrderStatus.PARTIAL,
                            symbol=managed.request.symbol,
                        )

    # ── Queries ───────────────────────────────────────────────────

    def get_order(self, order_id: str) -> ManagedOrder | None:
        return self._orders.get(order_id)

    def get_open_orders(self, symbol: str | None = None) -> list[ManagedOrder]:
        open_statuses = (OrderStatus.NEW, OrderStatus.SUBMITTED, OrderStatus.PARTIAL)
        if symbol:
            ids = self._symbol_orders.get(symbol, [])
            return [self._orders[oid] for oid in ids if self._orders[oid].status in open_statuses]
        return [o for o in self._orders.values() if o.status in open_statuses]

    @property
    def total_orders(self) -> int:
        return len(self._orders)

    # ── Kill switch operations ─────────────────────────────────────

    async def activate_kill_switch(self, triggered_by: str, reason: str) -> int:
        """Activate the kill switch and cancel all open orders.

        Triggers the switch first (blocks new orders), then cancels existing.
        Each cancel is individually try/except'd so one failure doesn't skip
        the rest. A second sweep catches orders that received fills during
        the first pass.

        Returns:
            Number of orders cancelled.
        """
        async with self._kill_switch_lock:
            # Trigger first — blocks new submissions immediately
            self._kill_switch.trigger(triggered_by, reason, cancelled_orders=0)
            # H-05: Set fill fence — rejects fills during cancel window
            self._kill_switch_cancelling = True

            cancelled = 0
            # First pass: cancel all open orders
            for order in self.get_open_orders():
                try:
                    ack = await self.cancel_order(order.order_id, reason=f"kill_switch: {reason}")
                    if ack.status == "cancelled":
                        cancelled += 1
                except Exception:
                    logger.exception("Kill switch cancel failed for order %s", order.order_id)

            # Second pass: catch orders that received fills during first pass
            remaining = self.get_open_orders()
            for order in remaining:
                try:
                    ack = await self.cancel_order(order.order_id, reason=f"kill_switch_sweep: {reason}")
                    if ack.status == "cancelled":
                        cancelled += 1
                except Exception:
                    logger.exception("Kill switch sweep cancel failed for order %s", order.order_id)

            if remaining:
                logger.warning(
                    "Kill switch sweep found %d additional open orders", len(remaining),
                )

            # H-05: Clear fill fence after cancel complete
            self._kill_switch_cancelling = False
            logger.info("Kill switch activated: %d orders cancelled", cancelled)
            return cancelled

    async def deactivate_kill_switch(self, reset_by: str, reason: str = "manual reset") -> None:
        """Deactivate the kill switch and resume normal trading."""
        async with self._kill_switch_lock:
            self._kill_switch.reset(reset_by, reason)

    # ── Reconciliation ─────────────────────────────────────────────

    async def run_reconciliation(self) -> ReconciliationReport:
        """Run a reconciliation cycle using connected brokers.

        Fetches positions and orders from all connected brokers via the
        order router's public API, then compares with internal OMS state.
        """
        broker_positions: dict[str, list[dict[str, Any]]] = {}
        broker_orders: dict[str, list[dict[str, Any]]] = {}

        if self._router:
            for broker_name in self._router.connected_brokers:
                try:
                    positions = await self._router.get_broker_positions(broker_name)
                    broker_positions[broker_name] = [
                        {"symbol": p.symbol, "quantity": p.quantity,
                         "avg_price": p.avg_price, "pnl": p.pnl}
                        for p in positions
                    ]
                except Exception:
                    logger.exception("Failed to fetch positions from %s", broker_name)

                try:
                    orders_for_broker = [
                        (oid, self._orders[oid])
                        for oid, bn in self._broker_map.items()
                        if bn == broker_name and oid in self._orders
                    ]
                    broker_order_list = []
                    for oid, managed in orders_for_broker:
                        if managed.broker_order_id:
                            status = await self._router.get_broker_order_status(
                                broker_name, managed.broker_order_id
                            )
                            broker_order_list.append({
                                "broker_order_id": managed.broker_order_id,
                                "status": status,
                                "symbol": managed.request.symbol,
                            })
                    broker_orders[broker_name] = broker_order_list
                except Exception:
                    logger.exception("Failed to fetch orders from %s", broker_name)

        # Build OMS positions (aggregated from fills — audit fix #14)
        oms_positions: dict[str, dict[str, Any]] = {}
        for managed in self._orders.values():
            if managed.status == OrderStatus.FILLED:
                sym = managed.request.symbol
                entry = oms_positions.setdefault(
                    sym, {"symbol": sym, "quantity": 0, "avg_price": 0.0, "fill_count": 0}
                )
                qty = managed.request.quantity
                if managed.request.side == OrderSide.SELL:
                    qty = -qty
                entry["quantity"] += qty
                entry["fill_count"] += 1
        # Build OMS open orders
        oms_open_orders = [
            {
                "order_id": o.order_id,
                "broker_order_id": o.broker_order_id,
                "status": o.status.value,
                "symbol": o.request.symbol,
            }
            for o in self.get_open_orders()
        ]

        report = await self._reconciliation.run_full_reconciliation(
            broker_positions=broker_positions,
            oms_positions=oms_positions,
            broker_orders=broker_orders,
            oms_open_orders=oms_open_orders,
        )
        for broker_name in report.brokers_checked:
            logger.debug("Reconciliation checked broker: %s", broker_name)
        return report

    # ── Tier 1 & 2 Ingestion (WebSocket / Webhook Updates) ────────────────

    async def start_update_listener(self, redis_manager) -> None:
        """Background task to listen for real-time order updates from Redis."""
        self._update_listener_task = asyncio.create_task(
            self._listen_for_order_updates(redis_manager)
        )
        self._cancel_listener_task = asyncio.create_task(
            self._listen_for_cancel_requests(redis_manager)
        )

    async def stop_update_listener(self) -> None:
        """Stop the background listeners."""
        for task in (self._update_listener_task, self._cancel_listener_task):
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    async def _listen_for_order_updates(self, redis_manager) -> None:
        import orjson

        oms_redis = await redis_manager.get(5)
        pubsub = oms_redis.pubsub()
        await pubsub.subscribe("orders:updates")
        logger.info("OMS Gateway listening for Tier 1 & 2 order updates on 'orders:updates'")

        try:
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    payload = orjson.loads(message["data"])
                    broker = payload.get("broker")
                    source = payload.get("event_type")
                    raw = payload.get("raw_data", {})

                    broker_order_id = ""
                    status_str = ""
                    filled_qty = 0
                    average_price = Decimal("0")

                    # Very cheap normalization based on broker keys
                    if broker == "zerodha":
                        broker_order_id = str(raw.get("order_id", ""))
                        status_str = raw.get("status", "").lower()
                        filled_qty = int(raw.get("filled_quantity", 0))
                        average_price = Decimal(str(raw.get("average_price", 0)))
                    elif broker == "shoonya":
                        broker_order_id = str(raw.get("norenordno", ""))
                        status_str = raw.get("status", "").lower()
                        filled_qty = int(raw.get("flqty", 0))
                        average_price = Decimal(str(raw.get("avgprc", 0)))
                    # Fyers and Upstox parsing would go here if routed via webhook
                    elif broker == "fyers":
                        broker_order_id = str(raw.get("id", ""))
                        status_str = raw.get("status", "open")
                        filled_qty = int(raw.get("filledQty", 0))
                        average_price = Decimal(str(raw.get("tradedPrice", 0)))
                    elif broker == "upstox":
                        broker_order_id = str(raw.get("order_id", ""))
                        status_str = raw.get("status", "open")
                        filled_qty = int(raw.get("filled_quantity", 0))
                        average_price = Decimal(str(raw.get("average_price", 0)))

                    if not broker_order_id:
                        continue

                    # Local idempotency and routing
                    # Find the local order_id tied to this broker_order_id
                    local_order = None
                    for oid, order in self._orders.items():
                        if order.broker_order_id == broker_order_id:
                            local_order = order
                            break

                    if not local_order:
                        continue  # We don't track this order

                    # Prevent duplicate fill processing
                    if status_str in ("complete", "filled"):
                        if local_order.status == OrderStatus.FILLED:
                            continue  # Idempotent return, already processed

                        logger.info("OMS Gateway Processing Fill from %s (%s) for %s", source, broker, local_order.order_id)
                        if not self._fill_tracker:
                            logger.warning("Fill tracker not configured, skipping fill for %s", local_order.order_id)
                            continue
                        delta_qty = filled_qty - local_order.filled_qty
                        if delta_qty <= 0:
                            continue  # Stale or duplicate message
                        await self._fill_tracker.record_fill(
                            order_id=local_order.order_id,
                            broker_fill_id=broker_order_id,
                            fill_qty=delta_qty,
                            fill_price=average_price,
                            managed_order=local_order,
                        )
                        # Update local order state (fill_tracker doesn't mutate ManagedOrder)
                        prev_status = local_order.status
                        local_order.filled_qty = filled_qty
                        local_order.avg_fill_price = average_price
                        is_fully_filled = local_order.filled_qty >= local_order.request.quantity
                        to_state = OrderStatus.FILLED if is_fully_filled else OrderStatus.PARTIAL
                        local_order.status = to_state
                        if self._lifecycle:
                            await self._lifecycle.transition(
                                local_order.order_id,
                                from_state=prev_status,
                                to_state=to_state,
                                reason=f"broker_{source}",
                                symbol=local_order.request.symbol,
                            )
                    elif status_str in ("cancelled", "rejected", "canceled"):
                        to_state = OrderStatus.CANCELLED if "cancel" in status_str else OrderStatus.REJECTED
                        if local_order.status != to_state:
                            prev_status = local_order.status
                            local_order.status = to_state
                            if self._lifecycle:
                                await self._lifecycle.transition(
                                    local_order.order_id,
                                    from_state=prev_status,
                                    to_state=to_state,
                                    reason=raw.get("status_message", f"broker_{source}"),
                                    symbol=local_order.request.symbol,
                                )

                except Exception:
                    logger.exception("Error processing order update payload")
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.unsubscribe("orders:updates")
            await pubsub.aclose()

    # ── Cancel request listener (Engine EOD squareoff) ───────────────

    async def _listen_for_cancel_requests(self, redis_manager) -> None:
        """Listen for cancel_all requests from strategy engine on orders:cancel.

        Engine's EOD handler publishes: {action, strategy_id, reason, timestamp}
        """
        import orjson

        oms_redis = await redis_manager.get(5)
        pubsub = oms_redis.pubsub()
        await pubsub.subscribe("orders:cancel")
        logger.info("OMS Gateway listening for cancel requests on 'orders:cancel'")

        try:
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    payload = orjson.loads(message["data"])
                    action = payload.get("action")
                    strategy_id = payload.get("strategy_id", "")
                    reason = payload.get("reason", "engine_cancel")

                    if action == "cancel_all" and strategy_id:
                        cancelled = 0
                        failed = 0
                        for order in self.get_open_orders():
                            if order.request.strategy_id == strategy_id:
                                ack = await self.cancel_order(
                                    order.order_id, reason=reason,
                                )
                                if ack.status == "cancelled":
                                    cancelled += 1
                                else:
                                    failed += 1
                        logger.info(
                            "Cancel request processed: strategy=%s reason=%s cancelled=%d failed=%d",
                            strategy_id, reason, cancelled, failed,
                        )
                        # Publish cancel ack so engine knows the result
                        cancel_ack = orjson.dumps({
                            "action": "cancel_ack",
                            "strategy_id": strategy_id,
                            "cancelled": cancelled,
                            "failed": failed,
                            "reason": reason,
                        })
                        try:
                            await oms_redis.publish("orders:cancel_ack", cancel_ack)
                        except Exception:
                            logger.exception("Failed to publish cancel ack")
                except Exception:
                    logger.exception("Error processing cancel request")
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.unsubscribe("orders:cancel")
            await pubsub.aclose()

    # ── Event sourcing helpers ───────────────────────────────────────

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
            order_type=request.order_type.value if hasattr(request.order_type, "value") else str(request.order_type),
            strategy_id=request.strategy_id,
            broker=getattr(request, "broker_id", None),
        )
        asyncio.create_task(
            self._durable_publish_order_event(order_id, event),
            name=f"event-publish-{order_id}",
        )

    async def _durable_publish_order_event(self, order_id: str, event: Any) -> None:
        """Write to outbox (durable) then direct publish (belt-and-suspenders)."""
        # 1. Outbox for at-least-once delivery (SRP: delegated to OutboxPublisher)
        if self._outbox_publisher is not None:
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

        # 2. Direct publish (immediate, best-effort)
        await self._safe_publish_event(event)

    async def _safe_publish_event(self, event: Any) -> None:
        """Publish event to Kafka, swallowing exceptions (graceful degradation)."""
        try:
            assert self._event_publisher is not None
            await self._event_publisher.publish(event)
        except Exception as e:
            # Re-raise critical system errors that should crash the pod
            if isinstance(e, (MemoryError, SystemError)):
                raise

            logger.warning(
                "Event publish failed (graceful degradation)",
                extra={"event_type": type(event).__name__},
                exc_info=True,
            )

    # ── Retry helper ─────────────────────────────────────────────────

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

    # ── Internal ──────────────────────────────────────────────────────

    def _select_broker_name(self, request: OrderRequest) -> str:
        """Resolve broker name from request hint or first connected."""
        if request.broker_id:
            return request.broker_id
        if self._router:
            connected = self._router.connected_brokers
            return connected[0] if connected else ""
        return ""
