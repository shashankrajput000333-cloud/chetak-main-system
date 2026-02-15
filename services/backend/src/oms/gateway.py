"""LocalOMSGateway -- in-process OMS implementation.

All external interactions with OMS go through the OMSGateway ABC
(defined in gateway_abc.py).  This module provides the default
in-process implementation that delegates to OrderRouter,
OrderLifecycle, FillTracker, and publishes events to Redis + Kafka.
"""
from __future__ import annotations

import logging
import uuid
from decimal import Decimal

from chetak_models.order import OrderAck, OrderRequest

from .fill_tracker import FillTracker
from .gateway_abc import OMSGateway
from .models import ManagedOrder, OrderStatus
from .order_lifecycle import OrderLifecycle, OrderState
from .order_router import OrderRouter

logger = logging.getLogger(__name__)

__all__ = ["LocalOMSGateway", "OMSGateway"]


class LocalOMSGateway(OMSGateway):
    """In-process OMS gateway (default, OMS_MODE=local).

    Orchestrates order submission, routing, fills, and lifecycle.
    Dependencies are injected via ``configure()`` -- keeps __init__
    lightweight and testable.
    """

    def __init__(self) -> None:
        self._orders: dict[str, ManagedOrder] = {}  # order_id -> ManagedOrder
        self._symbol_orders: dict[str, list[str]] = {}  # symbol -> [order_ids]
        self._broker_map: dict[str, str] = {}  # order_id -> broker_name

        # Idempotency: map idempotency_key -> order_id for duplicate prevention.
        # Entries auto-expire after the trading session.
        self._idempotency_map: dict[str, str] = {}

        # Components (wired in configure)
        self._router: OrderRouter | None = None
        self._lifecycle: OrderLifecycle | None = None
        self._fill_tracker: FillTracker | None = None

    def configure(
        self,
        router: OrderRouter,
        lifecycle: OrderLifecycle,
        fill_tracker: FillTracker,
    ) -> None:
        """Wire internal components. Call once during app startup."""
        self._router = router
        self._lifecycle = lifecycle
        self._fill_tracker = fill_tracker
        logger.info("LocalOMSGateway configured with router + lifecycle + fill_tracker")

    # ── Order submission ──────────────────────────────────────────────

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        """Accept an order request, validate, route to broker, and return ack.

        Idempotency: if the request carries an ``idempotency_key`` that has
        already been processed, the original OrderAck is returned immediately
        without creating a duplicate order.
        """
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

        order_id = str(uuid.uuid4())
        managed = ManagedOrder(order_id=order_id, request=request)
        self._orders[order_id] = managed
        self._symbol_orders.setdefault(request.symbol, []).append(order_id)

        # Register idempotency key for this order
        if idem_key:
            self._idempotency_map[idem_key] = order_id

        logger.info(
            "Order submitted: %s %s %s qty=%d",
            order_id,
            request.symbol,
            request.side.value,
            request.quantity,
        )

        # Route to broker if router is wired
        if self._router and self._router.connected_brokers:
            ack = await self._router.route_order(managed)
            if ack.status == "accepted":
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

    # ── Internal ──────────────────────────────────────────────────────

    def _select_broker_name(self, request: OrderRequest) -> str:
        """Resolve broker name from request hint or first connected."""
        if request.broker_id:
            return request.broker_id
        if self._router:
            connected = self._router.connected_brokers
            return connected[0] if connected else ""
        return ""
