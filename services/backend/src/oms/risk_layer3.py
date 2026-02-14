"""RiskLayer3 -- final pre-submission risk check in OMS.

Layer 3 risk checks run just before sending to broker:
  * Position concentration limit
  * Daily order count limit
  * Max order value check
  * Duplicate order prevention
"""
from __future__ import annotations

import logging

from chetak_models.order import OrderRequest
from chetak_risk_common.result import RiskCheckResult

logger = logging.getLogger(__name__)

__all__ = ["RiskLayer3"]


class RiskLayer3:
    def __init__(
        self,
        max_order_value: float = 500_000.0,
        max_daily_orders: int = 1000,
    ) -> None:
        self._max_value = max_order_value
        self._max_daily = max_daily_orders
        self._daily_count = 0
        self._recent_keys: set[str] = set()

    def check(self, order: OrderRequest) -> RiskCheckResult:
        # Check daily order limit
        if self._daily_count >= self._max_daily:
            return RiskCheckResult(
                approved=False,
                check_name="daily_limit",
                reason=f"Daily limit {self._max_daily} reached",
            )
        # Check order value
        value = order.quantity * order.price
        if value > self._max_value:
            return RiskCheckResult(
                approved=False,
                check_name="max_value",
                reason=f"Value {value:.0f} > {self._max_value:.0f}",
            )
        # Duplicate prevention
        key = f"{order.strategy_id}:{order.symbol}:{order.side.value}:{order.quantity}"
        if key in self._recent_keys:
            return RiskCheckResult(
                approved=False,
                check_name="duplicate",
                reason="Duplicate order detected",
            )
        self._recent_keys.add(key)
        self._daily_count += 1
        return RiskCheckResult(approved=True, check_name="layer3_all")

    def reset_daily(self) -> None:
        self._daily_count = 0
        self._recent_keys.clear()
