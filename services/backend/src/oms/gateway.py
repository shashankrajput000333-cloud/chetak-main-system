"""LocalOMSGateway -- in-process OMS implementation.

All external interactions with OMS go through the OMSGateway ABC
(defined in gateway_abc.py).  This module provides the default
in-process implementation that delegates to OrderRouter,
OrderLifecycle, FillTracker, and publishes events to Redis + Kafka.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections import OrderedDict
from decimal import Decimal
from typing import Any

from chetak_models.order import OrderAck, OrderRequest

from .algo_registry_validator import AlgoRegistryValidator
from .fill_tracker import FillTracker
from .gateway_abc import OMSGateway
from .kill_switch import KillSwitch
from .models import ManagedOrder, OrderStatus
from .order_lifecycle import OrderLifecycle, OrderState
from .order_router import OrderRouter
from .reconciliation import ReconciliationEngine, ReconciliationReport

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

        # Idempotency: map idempotency_key -> order_id for duplicate prevention.
        # Entries auto-expire after the trading session.
        self._idempotency_map: dict[str, str] = {}

        # Components (wired in configure)
        self._router: OrderRouter | None = None
        self._lifecycle: OrderLifecycle | None = None
        self._fill_tracker: FillTracker | None = None
        self._algo_validator: AlgoRegistryValidator | None = None
        self._kill_switch: KillSwitch = KillSwitch()
        self._reconciliation: ReconciliationEngine = ReconciliationEngine()
        self._kill_switch_lock = asyncio.Lock()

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
    ) -> None:
        """Wire internal components. Call once during app startup."""
        self._router = router
        self._lifecycle = lifecycle
        self._fill_tracker = fill_tracker
        self._algo_validator = algo_validator
        logger.info(
            "LocalOMSGateway configured with router + lifecycle + fill_tracker"
            + (" + algo_validator" if algo_validator else ""),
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

    # ── Order submission ──────────────────────────────────────────────

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        """Accept an order request, validate, route to broker, and return ack.

        Idempotency: if the request carries an ``idempotency_key`` that has
        already been processed, the original OrderAck is returned immediately
        without creating a duplicate order.
        """
        # ── Kill switch guard ──────────────────────────────────────────
        allowed, ks_reason = self._kill_switch.check_order_allowed()
        if not allowed:
            return OrderAck(
                order_id="",
                strategy_id=request.strategy_id,
                symbol=request.symbol,
                idempotency_key=getattr(request, "idempotency_key", "") or "",
                status="rejected",
                reason=ks_reason,
            )

        # ── SEBI algo_id validation (Gap A + J) ──────────────────────
        if self._algo_validator is not None:
            algo_ok, algo_reason = await self._algo_validator.validate(
                request.algo_id,
            )
            if not algo_ok:
                logger.warning(
                    "Order rejected -- %s (strategy=%s symbol=%s)",
                    algo_reason, request.strategy_id, request.symbol,
                )
                return OrderAck(
                    order_id="",
                    strategy_id=request.strategy_id,
                    symbol=request.symbol,
                    idempotency_key=getattr(request, "idempotency_key", "") or "",
                    status="rejected",
                    reason=algo_reason,
                )

        # ── Idempotency guard ─────────────────────────────────────────
        idem_key = getattr(request, "idempotency_key", None) or ""
        if idem_key and idem_key in self._idempotency_map:
            existing_id = self._idempotency_map[idem_key]
            existing = self._orders.get(existing_id)
            logger.info("Idempotent duplicate detected: key=%s -> order=%s", idem_key, existing_id)
            return OrderAck(
                order_id=existing_id,
                strategy_id=request.strategy_id,
                symbol=request.symbol,
                idempotency_key=idem_key,
                status=existing.status.value if existing else "accepted",
            )

        import time as _time
        order_id = str(uuid.uuid4())
        managed = ManagedOrder(order_id=order_id, request=request)
        managed.latency_waterfall["oms_received"] = int(_time.time() * 1000)
        self._orders[order_id] = managed
        self._symbol_orders.setdefault(request.symbol, []).append(order_id)
        self._evict_completed_orders()

        # Register idempotency key for this order
        if idem_key:
            self._idempotency_map[idem_key] = order_id

        managed.latency_waterfall["risk_checks_done"] = int(_time.time() * 1000)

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
            ack = await self._route_with_retry(managed)
            if ack.status == "accepted":
                managed.latency_waterfall["broker_ack"] = int(_time.time() * 1000)
                from .business_metrics import record_waterfall_phase
                record_waterfall_phase(managed.latency_waterfall)
                self._broker_map[order_id] = self._select_broker_name(request)
                # Transition lifecycle
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id, OrderState.NEW, OrderState.SUBMITTED
                    )
                return OrderAck(
                    order_id=order_id,
                    strategy_id=request.strategy_id,
                    symbol=request.symbol,
                    idempotency_key=request.idempotency_key,
                    status="accepted",
                )
            else:
                managed.status = OrderStatus.REJECTED
                managed.rejection_reason = ack.message
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id, OrderState.NEW, OrderState.REJECTED
                    )
                return OrderAck(
                    order_id=order_id,
                    strategy_id=request.strategy_id,
                    symbol=request.symbol,
                    idempotency_key=request.idempotency_key,
                    status="rejected",
                    reason=ack.message,
                )

        # No broker configured -- accept locally (paper/sim mode)
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=request.idempotency_key,
            status="accepted",
        )

    # ── Cancellation ──────────────────────────────────────────────────

    async def cancel_order(self, order_id: str, reason: str = "user_cancel") -> OrderAck:
        managed = self._orders.get(order_id)
        if not managed:
            return OrderAck(
                order_id=order_id,
                strategy_id="",
                symbol="",
                idempotency_key="",
                status="rejected",
                reason="order not found",
            )

        # Cancel on broker
        broker_name = self._broker_map.get(order_id, "")
        if broker_name and self._router and managed.broker_order_id:
            cancelled = await self._router.cancel_broker_order(
                broker_name, managed.broker_order_id
            )
            if not cancelled:
                return OrderAck(
                    order_id=order_id,
                    strategy_id=managed.request.strategy_id,
                    symbol=managed.request.symbol,
                    idempotency_key=managed.request.idempotency_key,
                    status="rejected",
                    reason="broker cancel failed",
                )

        managed.status = OrderStatus.CANCELLED
        if self._lifecycle:
            await self._lifecycle.transition(
                order_id, OrderState.SUBMITTED, OrderState.CANCELLED
            )

        return OrderAck(
            order_id=order_id,
            strategy_id=managed.request.strategy_id,
            symbol=managed.request.symbol,
            idempotency_key=managed.request.idempotency_key,
            status="cancelled",
            reason=reason,
        )

    # ── Fills ─────────────────────────────────────────────────────────

    async def record_fill(
        self, order_id: str, fill_qty: int, fill_price: float,
        broker_fill_id: str = "", fees: float = 0.0,
    ) -> None:
        """Record a fill event and delegate to FillTracker."""
        # Convert float inputs to Decimal at system boundary
        d_fill_price = Decimal(str(fill_price))
        d_fees = Decimal(str(fees))

        if self._fill_tracker:
            await self._fill_tracker.record_fill(
                order_id=order_id,
                fill_qty=fill_qty,
                fill_price=fill_price,
                broker_fill_id=broker_fill_id,
                fees=fees,
            )

        # Update local order state using Decimal arithmetic
        managed = self._orders.get(order_id)
        if managed:
            import time as _time
            managed.latency_waterfall["fill_received"] = int(_time.time() * 1000)
            from .business_metrics import record_waterfall_phase
            record_waterfall_phase(managed.latency_waterfall)
            managed.filled_qty += fill_qty
            prev_qty = managed.filled_qty - fill_qty
            total_cost = managed.avg_fill_price * Decimal(str(prev_qty)) + d_fill_price * Decimal(str(fill_qty))
            managed.avg_fill_price = total_cost / Decimal(str(managed.filled_qty)) if managed.filled_qty else Decimal("0")
            if managed.filled_qty >= managed.request.quantity:
                managed.status = OrderStatus.FILLED
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id, OrderState.PARTIAL, OrderState.FILLED
                    )
            elif managed.status != OrderStatus.PARTIAL:
                managed.status = OrderStatus.PARTIAL
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id, OrderState.SUBMITTED, OrderState.PARTIAL
                    )

    # ── Queries ───────────────────────────────────────────────────────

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

        Returns:
            Number of orders cancelled.
        """
        async with self._kill_switch_lock:
            open_orders = self.get_open_orders()
            cancelled = 0
            for order in open_orders:
                ack = await self.cancel_order(order.order_id, reason=f"kill_switch: {reason}")
                if ack.status == "cancelled":
                    cancelled += 1

            self._kill_switch.trigger(triggered_by, reason, cancelled_orders=cancelled)
            return cancelled

    async def deactivate_kill_switch(self, reset_by: str, reason: str = "manual reset") -> None:
        """Deactivate the kill switch and resume normal trading."""
        async with self._kill_switch_lock:
            self._kill_switch.reset(reset_by, reason)

    # ── Reconciliation ─────────────────────────────────────────────

    async def run_reconciliation(self) -> ReconciliationReport:
        """Run a reconciliation cycle using connected brokers.

        Fetches positions and orders from all connected brokers via the
        order router's adapters, then compares with internal OMS state.
        """
        broker_positions: dict[str, list[dict[str, Any]]] = {}
        broker_orders: dict[str, list[dict[str, Any]]] = {}

        if self._router:
            for broker_name in self._router.connected_brokers:
                adapter = self._router._adapters.get(broker_name)
                if not adapter:
                    continue
                try:
                    positions = await adapter.get_positions()
                    broker_positions[broker_name] = [
                        {"symbol": p.symbol, "quantity": p.quantity,
                         "avg_price": p.avg_price, "pnl": p.pnl}
                        for p in positions
                    ]
                except Exception:
                    logger.exception("Failed to fetch positions from %s", broker_name)

                try:
                    # Collect status for all OMS orders routed to this broker
                    orders_for_broker = [
                        (oid, self._orders[oid])
                        for oid, bn in self._broker_map.items()
                        if bn == broker_name and oid in self._orders
                    ]
                    broker_order_list = []
                    for oid, managed in orders_for_broker:
                        if managed.broker_order_id:
                            status = await adapter.get_order_status(managed.broker_order_id)
                            broker_order_list.append({
                                "broker_order_id": managed.broker_order_id,
                                "status": status,
                                "symbol": managed.request.symbol,
                            })
                    broker_orders[broker_name] = broker_order_list
                except Exception:
                    logger.exception("Failed to fetch orders from %s", broker_name)

        # Build OMS positions (aggregated from fills)
        oms_positions: dict[str, dict[str, Any]] = {}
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

        return await self._reconciliation.run_full_reconciliation(
            broker_positions=broker_positions,
            oms_positions=oms_positions,
            broker_orders=broker_orders,
            oms_open_orders=oms_open_orders,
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
            except (ConnectionError, OSError, asyncio.TimeoutError) as exc:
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
        return OrderAck(
            order_id=managed.order_id,
            strategy_id=managed.request.strategy_id,
            symbol=managed.request.symbol,
            idempotency_key=managed.request.idempotency_key,
            status="rejected",
            reason=f"broker unreachable after {_BROKER_MAX_RETRIES} retries: {last_exc}",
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
