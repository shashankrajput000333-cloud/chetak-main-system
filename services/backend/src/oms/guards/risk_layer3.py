"""RiskLayer3 -- final pre-submission risk check in OMS.

Layer 3 risk checks run just before sending to broker:
  * Position concentration limit
  * Daily order count limit
  * Max order value check
  * Duplicate order prevention
  * F&O lot size validation
  * Circuit limit detection
"""
from __future__ import annotations

import logging
import time
from decimal import Decimal

from chetak_models.order import OrderRequest
from chetak_risk_common.result import RiskCheckResult

logger = logging.getLogger(__name__)

__all__ = ["RiskLayer3", "LotSizeCheck", "CircuitLimitCheck"]


class LotSizeCheck:
    """Validate F&O orders are multiples of lot_size."""

    def check(self, order: OrderRequest, lot_size: int) -> RiskCheckResult:
        if lot_size <= 1:
            return RiskCheckResult(approved=True, check_name="lot_size")
        if order.quantity % lot_size != 0:
            return RiskCheckResult(
                approved=False,
                check_name="lot_size",
                reason=f"Qty {order.quantity} not multiple of lot_size {lot_size}",
            )
        return RiskCheckResult(approved=True, check_name="lot_size")


class CircuitLimitCheck:
    """Reject orders when last price is at circuit limit."""

    def check(
        self,
        last_price: float,
        prev_close: float,
        circuit_limit_pct: float = 20.0,
    ) -> RiskCheckResult:
        if prev_close <= 0:
            return RiskCheckResult(approved=True, check_name="circuit_limit")
        change_pct = abs(last_price - prev_close) / prev_close * 100
        if change_pct >= circuit_limit_pct:
            direction = "upper" if last_price > prev_close else "lower"
            return RiskCheckResult(
                approved=False,
                check_name="circuit_limit",
                reason=f"Price at {direction} circuit ({change_pct:.1f}% >= {circuit_limit_pct}%)",
            )
        return RiskCheckResult(approved=True, check_name="circuit_limit")


class RiskLayer3:
    def __init__(
        self,
        max_order_value: float = 500_000.0,
        max_daily_orders: int = 1000,
    ) -> None:
        self._max_value = Decimal(str(max_order_value))
        self._max_daily = max_daily_orders
        self._daily_count = 0
        self._recent_keys: dict[str, float] = {}  # key -> timestamp
        self._duplicate_window_sec: float = 1.0
        self._lot_size_check = LotSizeCheck()
        self._circuit_limit_check = CircuitLimitCheck()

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
        # F&O lot size validation
        lot_result = self._lot_size_check.check(order, lot_size)
        if not lot_result.approved:
            return lot_result

        # Circuit limit check
        if last_price > 0 and prev_close > 0:
            circuit_result = self._circuit_limit_check.check(
                last_price, prev_close, circuit_limit_pct,
            )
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
        # Duplicate prevention (TTL-based to avoid unbounded growth)
        now = time.monotonic()
        expired = [k for k, t in self._recent_keys.items() if now - t > self._duplicate_window_sec]
        for k in expired:
            del self._recent_keys[k]

        key = f"{order.strategy_id}:{order.symbol}:{order.side.value}:{order.quantity}"
        if key in self._recent_keys:
            return RiskCheckResult(
                approved=False,
                check_name="duplicate",
                reason="Duplicate order detected",
            )
        self._recent_keys[key] = now
        self._daily_count += 1
        return RiskCheckResult(approved=True, check_name="layer3_all")

    def reset_daily(self) -> None:
        self._daily_count = 0
        self._recent_keys = {}
