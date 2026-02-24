"""RiskLayer3 -- final pre-submission risk check in OMS.

Layer 3 risk checks run just before sending to broker:
  * Position concentration limit
  * Daily order count limit
  * Max order value check
  * Duplicate order prevention (delegates to shared DuplicateOrderCheck)
  * F&O lot size validation (delegates to shared LotSizeCheck)
  * Circuit limit detection (delegates to shared CircuitLimitCheck)
"""
from __future__ import annotations

import logging
from decimal import Decimal

from chetak_models.order import OrderRequest
from chetak_risk_common import (
    CircuitLimitCheck as _SharedCircuitLimitCheck,
)
from chetak_risk_common import (
    DuplicateOrderCheck as _SharedDuplicateOrderCheck,
)
from chetak_risk_common import (
    LotSizeCheck as _SharedLotSizeCheck,
)
from chetak_risk_common import (
    RiskContext,
)
from chetak_risk_common.result import RiskCheckResult

logger = logging.getLogger(__name__)

__all__ = ["RiskLayer3", "LotSizeCheck", "CircuitLimitCheck"]

# Backward-compatible aliases for external code that may import these classes
LotSizeCheck = _SharedLotSizeCheck
CircuitLimitCheck = _SharedCircuitLimitCheck


class RiskLayer3:
    def __init__(
        self,
        max_order_value: float = 500_000.0,
        max_daily_orders: int = 1000,
    ) -> None:
        self._max_value = Decimal(str(max_order_value))
        self._max_daily = max_daily_orders
        self._daily_count = 0
        # Shared checks — OMS key includes strategy_id + quantity
        self._dup_check = _SharedDuplicateOrderCheck(
            window_sec=1.0,
            include_strategy_id=True,
            include_quantity=True,
        )
        self._lot_size_check = _SharedLotSizeCheck()
        self._circuit_limit_check = _SharedCircuitLimitCheck()

    def check(
        self,
        order: OrderRequest,
        lot_size: int = 1,
        last_price: float = 0.0,
        prev_close: float = 0.0,
        circuit_limit_pct: float = 20.0,
    ) -> RiskCheckResult:
        # Reject zero or negative quantity
        if order.quantity <= 0:
            return RiskCheckResult(
                approved=False,
                check_name="invalid_quantity",
                reason=f"Invalid quantity: {order.quantity}",
            )

        # F&O lot size validation (via shared check)
        ctx = RiskContext(metadata={"lot_size": lot_size})
        lot_result = self._lot_size_check.check(order, ctx)
        if not lot_result.approved:
            return lot_result

        # Circuit limit check (via shared check)
        if last_price > 0 and prev_close > 0:
            circuit_ctx = RiskContext(metadata={
                "last_price": last_price,
                "prev_close": prev_close,
                "circuit_limit_pct": circuit_limit_pct,
            })
            circuit_result = self._circuit_limit_check.check(order, circuit_ctx)
            if not circuit_result.approved:
                return circuit_result

        # Check daily order limit
        if self._daily_count >= self._max_daily:
            return RiskCheckResult(
                approved=False,
                check_name="daily_limit",
                reason=f"Daily limit {self._max_daily} reached",
            )
        # Check order value (Decimal arithmetic — order.price is already Decimal)
        value = Decimal(str(order.quantity)) * order.price
        if value > self._max_value:
            return RiskCheckResult(
                approved=False,
                check_name="max_value",
                reason=f"Value {value:.0f} > {self._max_value:.0f}",
            )

        # Duplicate prevention (via shared check)
        dup_result = self._dup_check.check(order, RiskContext())
        if not dup_result.approved:
            return RiskCheckResult(
                approved=False,
                check_name="duplicate",
                reason="Duplicate order detected",
            )

        # NOTE: daily_count is incremented by gateway.submit_order() AFTER all
        # guards pass, to avoid inflating the count on downstream rejections.
        return RiskCheckResult(approved=True, check_name="layer3_all")

    def reset_daily(self) -> None:
        self._daily_count = 0
        self._dup_check._recent_keys.clear()
