"""OrderReconciliationService -- cancel, kill switch, broker reconciliation.

Extracted from ``LocalOMSGateway`` as a focused SRP service.
Gateway will delegate to this service in Task 6.

QCLAW: Q-Logic layer (no infrastructure imports).
"""
from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from decimal import Decimal
from typing import Any

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderAck, OrderRequest

from ..models import ManagedOrder, OrderAckFactory, OrderStatus

try:
    from ..monitoring.reconciliation import ReconciliationReport
except ImportError:  # pragma: no cover
    ReconciliationReport = None  # type: ignore[assignment,misc]

logger = logging.getLogger(__name__)

__all__ = ["OrderReconciliationService"]

# Open order states eligible for kill switch cancel sweep
_OPEN_STATUSES = frozenset({
    OrderStatus.NEW, OrderStatus.SUBMITTED, OrderStatus.PARTIAL,
})


class OrderReconciliationService:
    """Handles order cancellation, kill switch, and broker reconciliation.

    Dependencies are injected via ``configure()`` -- keeps ``__init__``
    lightweight and testable.
    """

    def __init__(self) -> None:
        # Order state (shared dict reference, same as submission/fill services)
        self._orders: OrderedDict[str, ManagedOrder] = OrderedDict()
        self._broker_map: dict[str, str] = {}  # order_id -> broker_name

        # Components (wired via configure())
        self._router: Any = None
        self._lifecycle: Any = None
        self._kill_switch: Any = None
        self._reconciliation: Any = None

        # Kill switch fence flag
        self._kill_switch_cancelling: bool = False
        # Reference to fill service — set by gateway to share the fence flag
        self._fill_service: Any = None

        # Serialization locks
        self._kill_switch_lock = asyncio.Lock()
        self._cancel_lock = asyncio.Lock()

    def configure(
        self,
        orders: OrderedDict[str, ManagedOrder] | None = None,
        broker_map: dict[str, str] | None = None,
        router: Any = None,
        lifecycle: Any = None,
        kill_switch: Any = None,
        reconciliation: Any = None,
    ) -> None:
        """Wire dependencies. Call once during app startup."""
        if orders is not None:
            self._orders = orders
        if broker_map is not None:
            self._broker_map = broker_map
        if router is not None:
            self._router = router
        if lifecycle is not None:
            self._lifecycle = lifecycle
        if kill_switch is not None:
            self._kill_switch = kill_switch
        if reconciliation is not None:
            self._reconciliation = reconciliation
        logger.info("OrderReconciliationService configured")

    # ---- Queries --------------------------------------------------------

    def get_open_orders(self, symbol: str | None = None) -> list[ManagedOrder]:
        """Return all orders in an open state (NEW, SUBMITTED, PARTIAL)."""
        if symbol:
            return [
                m for m in self._orders.values()
                if m.status in _OPEN_STATUSES and m.request.symbol == symbol
            ]
        return [
            m for m in self._orders.values()
            if m.status in _OPEN_STATUSES
        ]

    # ---- Cancellation ---------------------------------------------------

    async def cancel_order(
        self, order_id: str, reason: str = "user_cancel",
    ) -> OrderAck:
        """Cancel a single order by ID.

        If the order is broker-routed, delegates cancel to the broker first.
        Returns a cancelled or rejected ``OrderAck``.
        """
        managed = self._orders.get(order_id)
        if not managed:
            # Construct minimal request for the factory (order not in cache)
            not_found_request = OrderRequest(
                strategy_id="",
                symbol="",
                side=OrderSide.BUY,
                quantity=0,
                price=Decimal("0"),
                order_type=OrderType.MARKET,
            )
            return OrderAckFactory.rejected(
                not_found_request, "order not found", order_id=order_id,
            )

        # Cancel on broker if mapped
        broker_name = self._broker_map.get(order_id, "")
        if broker_name and self._router and managed.broker_order_id:
            cancelled = await self._router.cancel_broker_order(
                broker_name, managed.broker_order_id,
            )
            if not cancelled:
                return OrderAckFactory.rejected(
                    managed.request, "broker cancel failed", order_id=order_id,
                )

        prev_status = managed.status
        managed.status = OrderStatus.CANCELLED
        if self._lifecycle:
            await self._lifecycle.transition(
                order_id,
                prev_status,
                OrderStatus.CANCELLED,
                reason=reason,
                symbol=managed.request.symbol,
            )

        return OrderAckFactory.cancelled(order_id, managed.request, reason)

    # ---- Kill switch operations -----------------------------------------

    async def activate_kill_switch(
        self, triggered_by: str, reason: str,
    ) -> int:
        """Activate the kill switch and cancel all open orders.

        Triggers the switch first (blocks new orders), then cancels existing.
        Each cancel is individually try/except'd so one failure doesn't skip
        the rest. A second sweep catches orders that received fills during
        the first pass.

        Returns:
            Number of orders cancelled.
        """
        async with self._kill_switch_lock:
            # Trigger first -- blocks new submissions immediately
            self._kill_switch.trigger(
                triggered_by, reason, cancelled_orders=0,
            )
            # H-05: Set fill fence -- rejects fills during cancel window
            self._kill_switch_cancelling = True
            if self._fill_service is not None:
                self._fill_service._kill_switch_cancelling = True

            cancelled = 0
            # First pass: cancel all open orders
            for order in self.get_open_orders():
                try:
                    ack = await self.cancel_order(
                        order.order_id,
                        reason=f"kill_switch: {reason}",
                    )
                    if ack.status == "cancelled":
                        cancelled += 1
                except Exception:
                    logger.exception(
                        "Kill switch cancel failed for order %s",
                        order.order_id,
                    )

            # Second pass: catch orders that received fills during first pass
            remaining = self.get_open_orders()
            for order in remaining:
                try:
                    ack = await self.cancel_order(
                        order.order_id,
                        reason=f"kill_switch_sweep: {reason}",
                    )
                    if ack.status == "cancelled":
                        cancelled += 1
                except Exception:
                    logger.exception(
                        "Kill switch sweep cancel failed for order %s",
                        order.order_id,
                    )

            if remaining:
                logger.warning(
                    "Kill switch sweep found %d additional open orders",
                    len(remaining),
                )

            # H-05: Clear fill fence after cancel complete
            self._kill_switch_cancelling = False
            if self._fill_service is not None:
                self._fill_service._kill_switch_cancelling = False
            logger.info(
                "Kill switch activated: %d orders cancelled", cancelled,
            )
            return cancelled

    async def deactivate_kill_switch(
        self, reset_by: str, reason: str = "manual reset",
    ) -> None:
        """Deactivate the kill switch and resume normal trading."""
        async with self._kill_switch_lock:
            self._kill_switch.reset(reset_by, reason)

    # ---- Reconciliation -------------------------------------------------

    async def run_reconciliation(self) -> Any:
        """Run a reconciliation cycle using connected brokers.

        Fetches positions and orders from all connected brokers via the
        order router's public API, then compares with internal OMS state.
        """
        broker_positions: dict[str, list[dict[str, Any]]] = {}
        broker_orders: dict[str, list[dict[str, Any]]] = {}

        if self._router:
            for broker_name in self._router.connected_brokers:
                try:
                    positions = await self._router.get_broker_positions(
                        broker_name,
                    )
                    broker_positions[broker_name] = [
                        {
                            "symbol": p.symbol,
                            "quantity": p.quantity,
                            "avg_price": p.avg_price,
                            "pnl": p.pnl,
                        }
                        for p in positions
                    ]
                except Exception:
                    logger.exception(
                        "Failed to fetch positions from %s", broker_name,
                    )

                try:
                    orders_for_broker = [
                        (oid, self._orders[oid])
                        for oid, bn in self._broker_map.items()
                        if bn == broker_name and oid in self._orders
                    ]
                    broker_order_list: list[dict[str, Any]] = []
                    for oid, managed_order in orders_for_broker:
                        if managed_order.broker_order_id:
                            status = (
                                await self._router.get_broker_order_status(
                                    broker_name,
                                    managed_order.broker_order_id,
                                )
                            )
                            broker_order_list.append({
                                "broker_order_id": (
                                    managed_order.broker_order_id
                                ),
                                "status": status,
                                "symbol": managed_order.request.symbol,
                            })
                    broker_orders[broker_name] = broker_order_list
                except Exception:
                    logger.exception(
                        "Failed to fetch orders from %s", broker_name,
                    )

        # Build OMS positions (aggregated from fills -- audit fix #14)
        oms_positions: dict[str, dict[str, Any]] = {}
        for managed in self._orders.values():
            if managed.status == OrderStatus.FILLED:
                sym = managed.request.symbol
                entry = oms_positions.setdefault(
                    sym,
                    {
                        "symbol": sym,
                        "quantity": 0,
                        "avg_price": 0.0,
                        "fill_count": 0,
                    },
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
        for bname in report.brokers_checked:
            logger.debug("Reconciliation checked broker: %s", bname)
        return report
