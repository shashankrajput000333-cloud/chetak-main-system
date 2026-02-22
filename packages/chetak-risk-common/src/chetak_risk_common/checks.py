"""Built-in risk checks shared across services.

These checks auto-register via the ``@register_risk_check`` decorator.
Import this module to register all built-in checks.
"""

from __future__ import annotations

import time
from decimal import Decimal

from chetak_models.order import OrderRequest

from .registry import RiskCheck, RiskContext, register_risk_check
from .result import RiskCheckResult

__all__ = [
    "DuplicateOrderCheck",
    "MaxOrderValueCheck",
    "DailyOrderLimitCheck",
    "PositionConcentrationCheck",
    "LotSizeCheck",
    "CircuitLimitCheck",
]


@register_risk_check
class DuplicateOrderCheck(RiskCheck):
    """Reject duplicate orders within a time window.

    Key composition is configurable:
      - ``include_strategy_id=True`` → prepend ``strategy_id:``
      - ``include_quantity=True`` → append ``:quantity``

    Default key: ``symbol:side:quantity`` (backward-compatible).

    Cost: 1 (cheapest -- pure in-memory dict lookup).
    Uses a TTL-based dict to prevent unbounded growth.
    """

    name = "duplicate_order"
    cost = 1

    def __init__(
        self,
        window_sec: float = 1.0,
        *,
        include_strategy_id: bool = False,
        include_quantity: bool = True,
    ) -> None:
        self._recent_keys: dict[str, float] = {}  # key -> timestamp
        self._window_sec = window_sec
        self._include_strategy_id = include_strategy_id
        self._include_quantity = include_quantity

    def _build_key(self, order: OrderRequest) -> str:
        parts: list[str] = []
        if self._include_strategy_id:
            parts.append(order.strategy_id)
        parts.append(order.symbol)
        parts.append(order.side.value)
        if self._include_quantity:
            parts.append(str(order.quantity))
        return ":".join(parts)

    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        now = time.monotonic()
        # Purge expired entries
        expired = [k for k, t in self._recent_keys.items() if now - t > self._window_sec]
        for k in expired:
            del self._recent_keys[k]

        key = self._build_key(order)
        if key in self._recent_keys:
            return RiskCheckResult(
                approved=False,
                check_name=self.name,
                reason=f"Duplicate order detected: {key}",
            )
        self._recent_keys[key] = now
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


@register_risk_check
class LotSizeCheck(RiskCheck):
    """Validate F&O orders are multiples of lot_size.

    Reads ``context.metadata["lot_size"]`` (int, default 1).
    Cost: 2 (pure arithmetic).
    """

    name = "lot_size"
    cost = 2

    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        lot_size = int(context.metadata.get("lot_size", 1))
        if lot_size <= 1:
            return RiskCheckResult(approved=True, check_name=self.name)
        if order.quantity % lot_size != 0:
            return RiskCheckResult(
                approved=False,
                check_name=self.name,
                reason=f"Qty {order.quantity} not multiple of lot_size {lot_size}",
            )
        return RiskCheckResult(approved=True, check_name=self.name)


@register_risk_check
class CircuitLimitCheck(RiskCheck):
    """Reject orders when last price is at circuit limit.

    Reads ``context.metadata["last_price"]`` and ``context.metadata["prev_close"]``.
    Optional ``context.metadata["circuit_limit_pct"]`` (default 20.0).
    Cost: 3 (pure arithmetic).
    """

    name = "circuit_limit"
    cost = 3

    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        last_price = float(context.metadata.get("last_price", 0.0))
        prev_close = float(context.metadata.get("prev_close", 0.0))
        circuit_limit_pct = float(context.metadata.get("circuit_limit_pct", 20.0))

        if last_price <= 0 or prev_close <= 0:
            return RiskCheckResult(approved=True, check_name=self.name)

        change_pct = abs(last_price - prev_close) / prev_close * 100
        if change_pct >= circuit_limit_pct:
            direction = "upper" if last_price > prev_close else "lower"
            return RiskCheckResult(
                approved=False,
                check_name=self.name,
                reason=f"Price at {direction} circuit ({change_pct:.1f}% >= {circuit_limit_pct}%)",
            )
        return RiskCheckResult(approved=True, check_name=self.name)
