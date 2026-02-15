"""Built-in risk checks migrated from RiskLayer3 into composable registry pattern.

These checks auto-register via the ``@register_risk_check`` decorator.
"""

from __future__ import annotations

from decimal import Decimal

from chetak_models.order import OrderRequest
from chetak_risk_common.result import RiskCheckResult

from ..registry import RiskCheck, RiskContext, register_risk_check

__all__ = [
    "DuplicateOrderCheck",
    "MaxOrderValueCheck",
    "DailyOrderLimitCheck",
    "PositionConcentrationCheck",
]


@register_risk_check
class DuplicateOrderCheck(RiskCheck):
    """Reject duplicate orders (same symbol+side+qty within window).

    Cost: 1 (cheapest -- pure in-memory set lookup).
    """

    name = "duplicate_order"
    cost = 1

    def __init__(self) -> None:
        self._recent_keys: set[str] = set()

    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        key = f"{order.symbol}:{order.side.value}:{order.quantity}"
        if key in self._recent_keys:
            return RiskCheckResult(
                approved=False,
                check_name=self.name,
                reason=f"Duplicate order detected: {key}",
            )
        self._recent_keys.add(key)
        return RiskCheckResult(approved=True, check_name=self.name)


@register_risk_check
class MaxOrderValueCheck(RiskCheck):
    """Reject orders exceeding maximum notional value.

    Cost: 5 (simple arithmetic).
    """

    name = "max_order_value"
    cost = 5

    def __init__(self, max_value: float = 500_000.0) -> None:
        self._max_value = Decimal(str(max_value))

    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        d_price = Decimal(str(order.price or 0))
        d_qty = Decimal(str(order.quantity))
        value = d_qty * d_price
        if value > self._max_value:
            return RiskCheckResult(
                approved=False,
                check_name=self.name,
                reason=f"Order value {value:,.0f} exceeds max {self._max_value:,.0f}",
            )
        return RiskCheckResult(approved=True, check_name=self.name)


@register_risk_check
class DailyOrderLimitCheck(RiskCheck):
    """Reject if daily order count exceeds limit.

    Cost: 10 (reads context counter).
    """

    name = "daily_order_limit"
    cost = 10

    def __init__(self, max_daily: int = 1000) -> None:
        self._max_daily = max_daily

    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        if context.daily_order_count >= self._max_daily:
            return RiskCheckResult(
                approved=False,
                check_name=self.name,
                reason=f"Daily order limit {self._max_daily} reached",
            )
        return RiskCheckResult(approved=True, check_name=self.name)


@register_risk_check
class PositionConcentrationCheck(RiskCheck):
    """Reject if single position exceeds capital concentration limit.

    Cost: 20 (reads portfolio state).
    """

    name = "position_concentration"
    cost = 20

    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        if context.capital <= 0:
            return RiskCheckResult(approved=True, check_name=self.name)

        d_price = Decimal(str(order.price or 0))
        d_qty = Decimal(str(order.quantity))
        d_capital = Decimal(str(context.capital))
        order_value = d_qty * d_price
        pct = float((order_value / d_capital) * Decimal("100"))
        if pct > context.max_capital_per_order_pct:
            return RiskCheckResult(
                approved=False,
                check_name=self.name,
                reason=(
                    f"Order uses {pct:.1f}% of capital, "
                    f"exceeds {context.max_capital_per_order_pct}% limit"
                ),
            )
        return RiskCheckResult(approved=True, check_name=self.name)
