"""Pre-trade risk validation -- Layer 1 (inline, zero network latency).

All checks run in Pod 6, in the same process as strategy execution.
If any check fails, the order is rejected before reaching OMS (Pod 5).
Each check must complete in <0.1 ms.
"""

from __future__ import annotations

import logging
import time

from ..metrics import RISK_CHECKS, RISK_REJECTIONS
from ..models import OrderRequest, RiskCheckResult

logger = logging.getLogger(__name__)


class PreTradeValidator:
    """Run all pre-trade risk checks on an ``OrderRequest``.

    Usage::

        validator = PreTradeValidator(max_position_size=1000, ...)
        result = validator.validate(order, current_position=50, ...)
        if not result.approved:
            # reject order
    """

    def __init__(
        self,
        max_position_size: int = 1000,
        max_order_value: float = 500_000.0,
        max_price_deviation_pct: float = 5.0,
        max_exposure: float = 2_000_000.0,
        duplicate_window_ms: int = 1_000,
    ) -> None:
        self.max_position_size = max_position_size
        self.max_order_value = max_order_value
        self.max_price_deviation_pct = max_price_deviation_pct
        self.max_exposure = max_exposure
        self.duplicate_window_ms = duplicate_window_ms

        # Duplicate tracking
        self._recent_orders: dict[str, float] = {}  # key -> timestamp_ms

    def validate(
        self,
        order: OrderRequest,
        current_position: int,
        current_exposure: float,
        last_traded_price: float,
    ) -> RiskCheckResult:
        """Run all checks.  Returns first failure or approval.

        Checks are ordered cheapest → most expensive.
        """
        checks = [
            self._check_quantity(order),
            self._check_position_size(order, current_position),
            self._check_order_value(order),
            self._check_price_deviation(order, last_traded_price),
            self._check_exposure(order, current_exposure),
            self._check_duplicate(order),
        ]

        for check in checks:
            RISK_CHECKS.labels(
                check_name=check.check_name,
                result="pass" if check.approved else "fail",
            ).inc()
            if not check.approved:
                RISK_REJECTIONS.labels(
                    strategy_id=order.strategy_id,
                    reason=check.check_name,
                ).inc()
                logger.warning(
                    "Risk REJECT: strategy=%s symbol=%s check=%s reason=%s",
                    order.strategy_id,
                    order.symbol,
                    check.check_name,
                    check.reason,
                )
                return check

        return RiskCheckResult(approved=True, check_name="all_passed")

    # ── Individual checks ──────────────────────────────────────────────

    def _check_quantity(self, order: OrderRequest) -> RiskCheckResult:
        if order.quantity <= 0:
            return RiskCheckResult(
                approved=False,
                check_name="quantity",
                reason=f"Invalid quantity: {order.quantity}",
            )
        return RiskCheckResult(approved=True, check_name="quantity")

    def _check_position_size(
        self, order: OrderRequest, current_position: int
    ) -> RiskCheckResult:
        new_pos = current_position + order.quantity
        if abs(new_pos) > self.max_position_size:
            return RiskCheckResult(
                approved=False,
                check_name="position_size",
                reason=f"Position {new_pos} exceeds max {self.max_position_size}",
            )
        return RiskCheckResult(approved=True, check_name="position_size")

    def _check_order_value(self, order: OrderRequest) -> RiskCheckResult:
        value = float(order.quantity * order.price)
        if value > self.max_order_value:
            return RiskCheckResult(
                approved=False,
                check_name="order_value",
                reason=f"Value {value:.0f} exceeds max {self.max_order_value:.0f}",
            )
        return RiskCheckResult(approved=True, check_name="order_value")

    def _check_price_deviation(
        self, order: OrderRequest, ltp: float
    ) -> RiskCheckResult:
        if ltp <= 0:
            return RiskCheckResult(approved=True, check_name="price_deviation")
        dev = abs(float(order.price) - ltp) / ltp * 100
        
        # Options (CE/PE) can have massive valid intra-tick/order wings
        is_option = order.symbol.endswith("CE") or order.symbol.endswith("PE") or "-OPT" in order.symbol
        max_dev = 200.0 if is_option else self.max_price_deviation_pct
        
        if dev > max_dev:
            return RiskCheckResult(
                approved=False,
                check_name="price_deviation",
                reason=f"Deviation {dev:.1f}% exceeds max {max_dev}%",
            )
        return RiskCheckResult(approved=True, check_name="price_deviation")

    def _check_exposure(
        self, order: OrderRequest, current_exposure: float
    ) -> RiskCheckResult:
        new_exposure = current_exposure + float(order.quantity * order.price)
        if new_exposure > self.max_exposure:
            return RiskCheckResult(
                approved=False,
                check_name="exposure",
                reason=f"Exposure {new_exposure:.0f} exceeds max {self.max_exposure:.0f}",
            )
        return RiskCheckResult(approved=True, check_name="exposure")

    def _check_duplicate(self, order: OrderRequest) -> RiskCheckResult:
        key = f"{order.strategy_id}:{order.symbol}:{order.side.value}"
        now = time.time() * 1_000
        last = self._recent_orders.get(key)
        if last is not None and (now - last) < self.duplicate_window_ms:
            return RiskCheckResult(
                approved=False,
                check_name="duplicate",
                reason=f"Duplicate order within {self.duplicate_window_ms}ms",
            )
        self._recent_orders[key] = now
        # Cleanup old entries periodically
        if len(self._recent_orders) > 1000:
            cutoff = now - self.duplicate_window_ms * 10
            self._recent_orders = {
                k: v for k, v in self._recent_orders.items() if v > cutoff
            }
        return RiskCheckResult(approved=True, check_name="duplicate")
