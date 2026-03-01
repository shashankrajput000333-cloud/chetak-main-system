"""OrderFillService -- fill recording, state transitions, kill switch fence.

Extracted from ``LocalOMSGateway.record_fill()`` as a focused SRP service.
Gateway will delegate to this service in Task 6.

QCLAW: Q-Logic layer (no infrastructure imports).
"""
from __future__ import annotations

import asyncio
import logging
import time as _time
from collections import OrderedDict
from decimal import Decimal
from typing import Any

from ..models import ManagedOrder, OrderStatus

try:
    from ..guards.kill_switch import KillSwitchState
except ImportError:  # pragma: no cover
    KillSwitchState = None  # type: ignore[assignment,misc]

try:
    from ..monitoring.business_metrics import record_waterfall_phase
except ImportError:  # pragma: no cover
    def record_waterfall_phase(waterfall: dict[str, int]) -> None:  # type: ignore[misc]
        """No-op fallback when monitoring module is unavailable."""

logger = logging.getLogger(__name__)

__all__ = ["OrderFillService"]


class OrderFillService:
    """Records fills, transitions order state, enforces kill switch fence.

    Dependencies are injected via ``configure()`` -- keeps ``__init__``
    lightweight and testable.
    """

    def __init__(self) -> None:
        # Shared order cache (same dict reference as OrderSubmissionService)
        self._orders: OrderedDict[str, ManagedOrder] = OrderedDict()

        # Components (wired via configure())
        self._fill_tracker: Any = None
        self._lifecycle: Any = None
        self._margin_simulator: Any = None
        self._kill_switch: Any = None

        # Kill switch fence flag -- set True during cancel sweep
        self._kill_switch_cancelling: bool = False

        # Serialization lock: prevents concurrent fill races on filled_qty
        self._fill_lock = asyncio.Lock()

    def configure(
        self,
        orders: OrderedDict[str, ManagedOrder] | None = None,
        fill_tracker: Any = None,
        lifecycle: Any = None,
        margin_simulator: Any = None,
        kill_switch: Any = None,
    ) -> None:
        """Wire dependencies. Call once during app startup."""
        if orders is not None:
            self._orders = orders
        if fill_tracker is not None:
            self._fill_tracker = fill_tracker
        if lifecycle is not None:
            self._lifecycle = lifecycle
        if margin_simulator is not None:
            self._margin_simulator = margin_simulator
        if kill_switch is not None:
            self._kill_switch = kill_switch
        logger.info("OrderFillService configured")

    async def record_fill(
        self,
        order_id: str,
        fill_qty: int,
        fill_price: float | Decimal,
        broker_fill_id: str = "",
        fees: float | Decimal = 0.0,
    ) -> None:
        """Record a fill event and update order state.

        Protected by ``_fill_lock`` to prevent concurrent fills from racing
        on ``filled_qty`` updates (C-05 fix).

        Kill switch fence (H-05): Rejects fills while kill switch cancel
        is in progress or kill switch state is TRIGGERED.
        """
        async with self._fill_lock:
            # H-05: Reject fills while kill switch cancel is in progress
            if self._kill_switch_cancelling:
                logger.warning(
                    "Fill rejected: kill switch cancelling — order=%s qty=%d",
                    order_id, fill_qty,
                )
                return

            if (
                KillSwitchState is not None
                and self._kill_switch is not None
                and self._kill_switch.state == KillSwitchState.TRIGGERED
            ):
                logger.warning(
                    "Fill rejected: kill switch triggered — order=%s qty=%d",
                    order_id, fill_qty,
                )
                return

            # Ensure Decimal at system boundary (accepts both float and Decimal)
            d_fill_price = (
                fill_price
                if isinstance(fill_price, Decimal)
                else Decimal(str(fill_price))
            )
            d_fees = (
                fees if isinstance(fees, Decimal) else Decimal(str(fees))
            )

            # Delegate to FillTracker for dedup and quality scoring
            if self._fill_tracker is not None:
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
            if managed is None:
                return

            managed.latency_waterfall["fill_received"] = int(
                _time.time() * 1000,
            )
            record_waterfall_phase(managed.latency_waterfall)

            prev_status = managed.status
            prev_qty = managed.filled_qty
            managed.filled_qty += fill_qty

            # Weighted average fill price
            total_cost = (
                managed.avg_fill_price * Decimal(str(prev_qty))
                + d_fill_price * Decimal(str(fill_qty))
            )
            managed.avg_fill_price = (
                total_cost / Decimal(str(managed.filled_qty))
                if managed.filled_qty
                else Decimal("0")
            )

            # Update shadow portfolio in margin simulator
            if self._margin_simulator is not None:
                qty_multiplier = (
                    1
                    if managed.request.side.value.lower() == "buy"
                    else -1
                )
                self._margin_simulator.update_position(
                    managed.request.symbol,
                    managed.filled_qty * qty_multiplier,
                    float(managed.avg_fill_price),
                )

            # State transitions
            if managed.filled_qty >= managed.request.quantity:
                from_state = (
                    OrderStatus.PARTIAL
                    if prev_status == OrderStatus.PARTIAL
                    else OrderStatus.SUBMITTED
                )
                managed.status = OrderStatus.FILLED
                if self._lifecycle is not None:
                    await self._lifecycle.transition(
                        order_id,
                        from_state,
                        OrderStatus.FILLED,
                        symbol=managed.request.symbol,
                    )
            elif managed.status != OrderStatus.PARTIAL:
                managed.status = OrderStatus.PARTIAL
                if self._lifecycle is not None:
                    await self._lifecycle.transition(
                        order_id,
                        prev_status,
                        OrderStatus.PARTIAL,
                        symbol=managed.request.symbol,
                    )
