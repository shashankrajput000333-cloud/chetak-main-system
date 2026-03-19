"""LocalOMSGateway -- thin facade delegating to SRP services.

Orchestrates 3 focused services:
- OrderSubmissionService: guard pipeline + order creation + broker routing
- OrderFillService: fill recording + state transitions + kill switch fence
- OrderReconciliationService: cancel + kill switch + reconciliation

Public API unchanged from pre-refactor gateway. Adapter-layer concerns
(Redis listeners, background tasks) remain here per QCLAW layering.
"""
from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from decimal import Decimal
from typing import Any

from chetak_models.order import OrderAck, OrderRequest

from .funds_cache import FundsCache
from .gateway_abc import OMSGateway
from .guards.adapters import (
    AlgoIdAdapter,
    BrokerRateLimitAdapter,
    DailyLossAdapter,
    IdempotencyAdapter,
    KillSwitchAdapter,
    MarginAdapter,
    QuantityAdapter,
    RiskLayer3Adapter,
    RiskPipelineAdapter,
    WashTradeAdapter,
)
from .guards.algo_registry_validator import AlgoRegistryValidator
from .guards.broker_rate_limiter import BrokerRateLimiter
from .guards.daily_loss_guard import DailyLossGuard
from .guards.kill_switch import KillSwitch
from .guards.protocol import GuardPipeline
from .guards.risk_layer3 import RiskLayer3
from .guards.risk_pipeline_guard import RiskContextBuilder, RiskPipelineGuard
from .lifecycle.fill_tracker import FillTracker
from .lifecycle.order_lifecycle import OrderLifecycle
from .lifecycle.order_router import OrderRouter
from .models import ManagedOrder, OrderStatus
from .monitoring.reconciliation import ReconciliationEngine, ReconciliationReport
from .services import (
    OrderFillService,
    OrderReconciliationService,
    OrderSubmissionService,
)

logger = logging.getLogger(__name__)

__all__ = ["LocalOMSGateway", "OMSGateway"]


class LocalOMSGateway(OMSGateway):
    """In-process OMS gateway -- thin facade over 3 SRP services.

    Dependencies are injected via ``configure()`` -- keeps __init__
    lightweight and testable.  All shared mutable state (orders, maps)
    is owned here and shared by reference to services.
    """

    def __init__(self) -> None:
        # ── Shared state (single instances, shared by reference) ──────
        self._orders: OrderedDict[str, ManagedOrder] = OrderedDict()
        self._symbol_orders: dict[str, list[str]] = {}
        self._broker_map: dict[str, str] = {}
        self._idempotency_map: OrderedDict[str, tuple[str, float]] = OrderedDict()

        # ── Core guard components ─────────────────────────────────────
        self._kill_switch = KillSwitch()
        self._risk_layer3: RiskLayer3 = RiskLayer3()
        self._funds_cache: FundsCache = FundsCache()
        self._reconciliation_engine = ReconciliationEngine()
        self._broker_rate_limiter: BrokerRateLimiter = BrokerRateLimiter()
        self._risk_pipeline: RiskPipelineGuard = RiskPipelineGuard()
        self._risk_context_builder = RiskContextBuilder(
            funds_cache=self._funds_cache,
        )
        self._daily_loss_guard = DailyLossGuard(
            on_breach=self._handle_daily_loss_breach,
        )

        # ── Optional deps (wired via configure / set_*) ──────────────
        self._algo_validator: AlgoRegistryValidator | None = None
        self._event_publisher: Any = None
        self._redis_manager: Any = None
        self._outbox_publisher: Any = None
        self._fill_tracker: FillTracker | None = None
        self._router: OrderRouter | None = None
        self._lifecycle: OrderLifecycle | None = None

        # Phase 12: Margin Simulator (lazy import -- scipy may be absent)
        self._margin_simulator: Any = None
        try:
            from .risk.margin_simulator import MarginSimulator

            self._margin_simulator = MarginSimulator(
                funds_cache=self._funds_cache,
            )
        except ImportError:
            logger.warning(
                "MarginSimulator unavailable -- scipy/numpy not installed",
            )

        # ── Keep adapter refs for live-update by tests ────────────────
        self._rl3_adapter = RiskLayer3Adapter(self._risk_layer3)
        self._brl_adapter = BrokerRateLimitAdapter(self._broker_rate_limiter)

        # ── Build guard pipeline with adapter wrappers ────────────────
        self._algo_id_adapter = AlgoIdAdapter(None)
        guards = [
            KillSwitchAdapter(self._kill_switch),
            self._algo_id_adapter,
            IdempotencyAdapter(),
            self._rl3_adapter,
            RiskPipelineAdapter(self._risk_pipeline),
            QuantityAdapter(),
            WashTradeAdapter(),
            self._brl_adapter,
            DailyLossAdapter(self._daily_loss_guard),
            MarginAdapter(self._margin_simulator),
        ]
        self._guard_pipeline = GuardPipeline(guards)

        # ── Create SRP services ───────────────────────────────────────
        self._submission_service = OrderSubmissionService()
        self._fill_service = OrderFillService()
        self._reconciliation_service = OrderReconciliationService()

        # Share state by reference -- all 3 services read/write same dicts
        self._submission_service._orders = self._orders
        self._submission_service._symbol_orders = self._symbol_orders
        self._submission_service._broker_map = self._broker_map
        self._submission_service._idempotency_map = self._idempotency_map
        self._submission_service._guard_pipeline = self._guard_pipeline
        self._submission_service._risk_layer3 = self._risk_layer3

        self._fill_service._orders = self._orders
        self._fill_service._kill_switch = self._kill_switch

        self._reconciliation_service._orders = self._orders
        self._reconciliation_service._broker_map = self._broker_map
        self._reconciliation_service._kill_switch = self._kill_switch

        # ── Background task handles ───────────────────────────────────
        self._update_listener_task: asyncio.Task[None] | None = None
        self._cancel_listener_task: asyncio.Task[None] | None = None

        # Mark init complete -- enables __setattr__ propagation
        self._initialized = True

    # ── Attribute propagation ─────────────────────────────────────────
    # Tests set gateway internals directly (e.g. gateway._algo_validator =
    # mock).  Propagate critical assignments to services/adapters so the
    # guard pipeline and services see the updated value.

    _PROPAGATED_ATTRS = frozenset({
        "_algo_validator",
        "_outbox_publisher",
        "_event_publisher",
        "_broker_rate_limiter",
        "_fill_tracker",
    })

    def __setattr__(self, name: str, value: object) -> None:
        super().__setattr__(name, value)
        if name in self._PROPAGATED_ATTRS and getattr(
            self, "_initialized", False,
        ):
            self._propagate_attr(name, value)

    def _propagate_attr(self, name: str, value: object) -> None:
        """Push an attribute change to the relevant service/adapter."""
        if name == "_algo_validator":
            self._algo_id_adapter._validator = value
        elif name == "_outbox_publisher":
            self._submission_service._outbox_publisher = value
        elif name == "_event_publisher":
            self._submission_service._event_publisher = value
        elif name == "_broker_rate_limiter":
            self._brl_adapter._limiter = value
        elif name == "_fill_tracker":
            self._fill_service._fill_tracker = value

    # ── Properties ────────────────────────────────────────────────────

    @property
    def reconciliation(self) -> ReconciliationEngine:
        """Access the reconciliation engine."""
        return self._reconciliation_engine

    @property
    def kill_switch(self) -> KillSwitch:
        """Access the kill switch for status checks and activation."""
        return self._kill_switch

    @property
    def total_orders(self) -> int:
        return len(self._orders)

    @property
    def order_router(self):
        """Expose OrderRouter for advanced order routing."""
        return self._router

    # ── Configuration ─────────────────────────────────────────────────

    def configure(
        self,
        router: OrderRouter,
        lifecycle: OrderLifecycle,
        fill_tracker: FillTracker,
        algo_validator: AlgoRegistryValidator | None = None,
        event_publisher: Any = None,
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

        # Update adapter refs that may have changed
        self._algo_id_adapter._validator = algo_validator

        # Wire submission service
        self._submission_service.configure(
            guard_pipeline=self._guard_pipeline,
            router=router,
            lifecycle=lifecycle,
            risk_layer3=self._risk_layer3,
            event_publisher=event_publisher,
            outbox_publisher=self._outbox_publisher,
            redis_manager=self._redis_manager,
            margin_simulator=self._margin_simulator,
        )

        # Wire fill service
        self._fill_service.configure(
            orders=self._orders,
            fill_tracker=fill_tracker,
            lifecycle=lifecycle,
            margin_simulator=self._margin_simulator,
            kill_switch=self._kill_switch,
        )

        # Wire reconciliation service
        self._reconciliation_service.configure(
            orders=self._orders,
            router=router,
            lifecycle=lifecycle,
            kill_switch=self._kill_switch,
            reconciliation=self._reconciliation_engine,
            broker_map=self._broker_map,
        )
        # Share fill fence flag between reconciliation and fill services (H-05)
        self._reconciliation_service._fill_service = self._fill_service

        logger.info(
            "LocalOMSGateway configured (facade mode) with router"
            " + lifecycle + fill_tracker"
            + (" + algo_validator" if algo_validator else "")
            + (" + event_publisher" if event_publisher else "")
            + (" + risk_layer3" if risk_layer3 else "")
            + (" + risk_pipeline" if risk_pipeline else ""),
        )

    def set_redis_manager(self, redis_manager: Any) -> None:
        """Inject RedisManager for daily loss guard."""
        self._redis_manager = redis_manager
        self._submission_service._redis_manager = redis_manager

    def set_outbox_publisher(self, outbox_publisher: Any) -> None:
        """Inject OutboxPublisher for durable event delivery."""
        self._outbox_publisher = outbox_publisher
        self._submission_service._outbox_publisher = outbox_publisher

    # ── Delegated ABC methods ─────────────────────────────────────────

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        return await self._submission_service.submit_order(request)

    async def cancel_order(
        self, order_id: str, reason: str = "user_cancel",
    ) -> OrderAck:
        return await self._reconciliation_service.cancel_order(order_id, reason)

    async def record_fill(
        self,
        order_id: str,
        fill_qty: int,
        fill_price: float | Decimal,
        broker_fill_id: str = "",
        fees: float | Decimal = 0.0,
    ) -> None:
        await self._fill_service.record_fill(
            order_id, fill_qty, fill_price, broker_fill_id, fees,
        )

    def get_order(self, order_id: str) -> ManagedOrder | None:
        return self._orders.get(order_id)

    def get_open_orders(self, symbol: str | None = None) -> list[ManagedOrder]:
        open_statuses = (
            OrderStatus.NEW, OrderStatus.SUBMITTED, OrderStatus.PARTIAL,
        )
        if symbol:
            ids = self._symbol_orders.get(symbol, [])
            return [
                self._orders[oid]
                for oid in ids
                if oid in self._orders
                and self._orders[oid].status in open_statuses
            ]
        return [
            o for o in self._orders.values() if o.status in open_statuses
        ]

    # ── Kill switch ───────────────────────────────────────────────────

    async def activate_kill_switch(
        self, triggered_by: str, reason: str,
    ) -> int:
        return await self._reconciliation_service.activate_kill_switch(
            triggered_by, reason,
        )

    async def deactivate_kill_switch(
        self, reset_by: str, reason: str = "manual reset",
    ) -> None:
        await self._reconciliation_service.deactivate_kill_switch(
            reset_by, reason,
        )

    async def _handle_daily_loss_breach(
        self, pnl: float, limit: float,
    ) -> None:
        """Activate kill switch and cancel all orders on daily loss breach."""
        logger.critical(
            "DAILY LOSS BREACH: pnl=%.0f limit=%.0f"
            " -- activating kill switch",
            pnl,
            limit,
        )
        await self.activate_kill_switch(
            triggered_by="oms:daily_loss_guard",
            reason=f"Daily loss {pnl:.0f} exceeds limit {-limit:.0f}",
        )

    # ── Reconciliation ────────────────────────────────────────────────

    async def run_reconciliation(self) -> ReconciliationReport:
        return await self._reconciliation_service.run_reconciliation()

    # ── Daily reset ───────────────────────────────────────────────────

    def reset_daily(self) -> None:
        """Reset all daily counters and caches at pre-market."""
        if self._risk_layer3:
            self._risk_layer3.reset_daily()
        if self._fill_tracker:
            self._fill_tracker.reset_daily()
        self._idempotency_map.clear()
        logger.info("OMS gateway daily reset complete")

    # ── Background listeners (adapter-layer -- stays in gateway) ──────
    # Redis pub/sub I/O belongs in the gateway (Q-Adapter), not in the
    # Q-Logic services.  Wired by main.py lifespan.

    async def start_update_listener(self, redis_manager: Any) -> None:
        """Start background tasks for real-time order update ingestion."""
        self._update_listener_task = asyncio.create_task(
            self._listen_for_order_updates(redis_manager),
        )
        self._cancel_listener_task = asyncio.create_task(
            self._listen_for_cancel_requests(redis_manager),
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

    async def _listen_for_order_updates(self, redis_manager: Any) -> None:
        """Tier 1 & 2 ingestion: broker WebSocket/webhook order updates."""
        import orjson

        oms_redis = await redis_manager.get(5)
        pubsub = oms_redis.pubsub()
        await pubsub.subscribe("orders:updates")
        logger.info(
            "OMS Gateway listening for Tier 1 & 2 order updates"
            " on 'orders:updates'",
        )

        try:
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    payload = orjson.loads(message["data"])
                    broker = payload.get("broker")
                    source = payload.get("event_type")
                    raw = payload.get("raw_data", {})

                    broker_order_id, status_str, filled_qty, average_price = (
                        self._parse_broker_update(broker, raw)
                    )
                    if not broker_order_id:
                        continue

                    local_order = self._find_order_by_broker_id(
                        broker_order_id,
                    )
                    if not local_order:
                        continue

                    await self._apply_broker_update(
                        local_order, status_str, filled_qty,
                        average_price, broker_order_id, source,
                    )
                except Exception:
                    logger.exception(
                        "Error processing order update payload",
                    )
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.unsubscribe("orders:updates")
            await pubsub.aclose()

    def _parse_broker_update(
        self, broker: str | None, raw: dict[str, Any],
    ) -> tuple[str, str, int, Decimal]:
        """Extract normalized fields from broker-specific payload."""
        broker_order_id = ""
        status_str = ""
        filled_qty = 0
        average_price = Decimal("0")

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

        return broker_order_id, status_str, filled_qty, average_price

    def _find_order_by_broker_id(
        self, broker_order_id: str,
    ) -> ManagedOrder | None:
        """Look up a local ManagedOrder by its broker_order_id."""
        for order in self._orders.values():
            if order.broker_order_id == broker_order_id:
                return order
        return None

    async def _apply_broker_update(
        self,
        local_order: ManagedOrder,
        status_str: str,
        filled_qty: int,
        average_price: Decimal,
        broker_order_id: str,
        source: str | None,
    ) -> None:
        """Apply a parsed broker status/fill update to a local order."""
        if status_str in ("complete", "filled"):
            if local_order.status == OrderStatus.FILLED:
                return  # Idempotent -- already processed

            logger.info(
                "OMS Gateway Processing Fill from %s for %s",
                source,
                local_order.order_id,
            )
            if not self._fill_tracker:
                logger.warning(
                    "Fill tracker not configured, skipping fill for %s",
                    local_order.order_id,
                )
                return
            delta_qty = filled_qty - local_order.filled_qty
            if delta_qty <= 0:
                return  # Stale or duplicate

            await self._fill_tracker.record_fill(
                order_id=local_order.order_id,
                broker_fill_id=broker_order_id,
                fill_qty=delta_qty,
                fill_price=average_price,
                managed_order=local_order,
            )
            prev_status = local_order.status
            local_order.filled_qty = filled_qty
            local_order.avg_fill_price = average_price
            is_fully_filled = (
                local_order.filled_qty >= local_order.request.quantity
            )
            to_state = (
                OrderStatus.FILLED
                if is_fully_filled
                else OrderStatus.PARTIAL
            )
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
            to_state = (
                OrderStatus.CANCELLED
                if "cancel" in status_str
                else OrderStatus.REJECTED
            )
            if local_order.status != to_state:
                prev_status = local_order.status
                local_order.status = to_state
                if self._lifecycle:
                    await self._lifecycle.transition(
                        local_order.order_id,
                        from_state=prev_status,
                        to_state=to_state,
                        reason=f"broker_{source}",
                        symbol=local_order.request.symbol,
                    )

    # ── Cancel request listener (Engine EOD squareoff) ────────────────

    async def _listen_for_cancel_requests(
        self, redis_manager: Any,
    ) -> None:
        """Listen for cancel_all requests from strategy engine on orders:cancel.

        Engine's EOD handler publishes: {action, strategy_id, reason, timestamp}
        """
        import orjson

        oms_redis = await redis_manager.get(5)
        pubsub = oms_redis.pubsub()
        await pubsub.subscribe("orders:cancel")
        logger.info(
            "OMS Gateway listening for cancel requests on 'orders:cancel'",
        )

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
                            "Cancel request processed: strategy=%s"
                            " reason=%s cancelled=%d failed=%d",
                            strategy_id,
                            reason,
                            cancelled,
                            failed,
                        )
                        cancel_ack = orjson.dumps({
                            "action": "cancel_ack",
                            "strategy_id": strategy_id,
                            "cancelled": cancelled,
                            "failed": failed,
                            "reason": reason,
                        })
                        try:
                            await oms_redis.publish(
                                "orders:cancel_ack", cancel_ack,
                            )
                        except Exception:
                            logger.exception(
                                "Failed to publish cancel ack",
                            )
                except Exception:
                    logger.exception("Error processing cancel request")
        except asyncio.CancelledError:
            pass
        finally:
            await pubsub.unsubscribe("orders:cancel")
            await pubsub.aclose()
