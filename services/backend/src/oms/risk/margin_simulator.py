"""Portfolio Margin & Greek Simulation Engine.

Simulates margin and Greek exposure impact of a draft order.

SOLID:
- SRP: Rate lookup delegated to ``margin_rates.py``
- DIP: FundsCache injected via constructor (same as RiskContextBuilder)
- OCP: Rate overrides via dict parameter

QCLAW: Q-Logic layer (no infra imports).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal

from chetak_models.order import OrderRequest, OrderSide

from .margin_rates import MarginRate, detect_segment, get_margin_rate

logger = logging.getLogger(__name__)

__all__ = ["PortfolioGreeks", "MarginSimulator", "InstrumentPosition"]


@dataclass
class PortfolioGreeks:
    net_delta: float
    net_gamma: float
    net_theta: float
    net_vega: float
    margin_span: Decimal
    margin_exposure: Decimal


@dataclass
class InstrumentPosition:
    symbol: str
    quantity: int
    avg_price: Decimal
    delta: float = 0.0
    gamma: float = 0.0
    theta: float = 0.0
    vega: float = 0.0
    margin: Decimal = Decimal("0")


class MarginSimulator:
    """Simulates portfolio margin and Greek exposure for draft orders."""

    def __init__(
        self,
        funds_cache: object | None = None,
        spread_margin_reduction: Decimal = Decimal("0.10"),
        margin_utilization_pct: Decimal = Decimal("0.80"),
        max_portfolio_delta: float = 10_000.0,
        default_max_capital: float = 2_500_000.0,
        rate_overrides: dict[tuple[str, str], MarginRate] | None = None,
    ) -> None:
        self._positions: dict[str, InstrumentPosition] = {}
        self._funds_cache = funds_cache
        self._spread_margin_reduction = spread_margin_reduction
        self._margin_utilization_pct = margin_utilization_pct
        self._max_portfolio_delta = max_portfolio_delta
        self._default_max_capital = default_max_capital
        self._rate_overrides = rate_overrides

    @property
    def max_margin(self) -> Decimal:
        """Dynamic max margin: FundsCache.available_capital x utilization %."""
        if self._funds_cache is not None:
            capital = self._funds_cache.available_capital
        else:
            capital = self._default_max_capital
        return Decimal(str(capital)) * self._margin_utilization_pct

    @property
    def max_portfolio_delta(self) -> float:
        return self._max_portfolio_delta

    def update_position(
        self,
        symbol: str,
        quantity: int,
        avg_price: float,
        greeks: dict | None = None,
    ) -> None:
        """Update shadow portfolio with real position data."""
        g = greeks or {}
        self._positions[symbol] = InstrumentPosition(
            symbol=symbol,
            quantity=quantity,
            avg_price=Decimal(str(avg_price)),
            delta=g.get("delta", 0.0),
            gamma=g.get("gamma", 0.0),
            theta=g.get("theta", 0.0),
            vega=g.get("vega", 0.0),
            margin=Decimal(str(g.get("margin", 0.0))),
        )

    async def simulate_trade(self, draft_order: OrderRequest) -> PortfolioGreeks:
        """Inject a draft order into shadow portfolio and recalculate."""
        # Aggregate existing portfolio Greeks
        net_delta = sum(p.delta for p in self._positions.values())
        net_gamma = sum(p.gamma for p in self._positions.values())
        net_theta = sum(p.theta for p in self._positions.values())
        net_vega = sum(p.vega for p in self._positions.values())
        base_margin = sum(
            (p.margin for p in self._positions.values()),
            start=Decimal("0"),
        )

        # Determine segment and margin rate
        segment = detect_segment(draft_order.symbol)
        pt = (
            draft_order.product_type.value
            if hasattr(draft_order, "product_type")
            else "MIS"
        )
        rate = get_margin_rate(segment, pt, overrides=self._rate_overrides)

        qty_multiplier = (
            draft_order.quantity
            if draft_order.side == OrderSide.BUY
            else -draft_order.quantity
        )

        # Greek projections: equity = zero, derivatives = mock
        if segment == "EQ":
            leg_delta = 0.0
            leg_gamma = 0.0
            leg_theta = 0.0
            leg_vega = 0.0
        else:
            leg_delta = 0.5 * qty_multiplier
            leg_gamma = 0.01 * draft_order.quantity
            leg_theta = -1.0 * draft_order.quantity
            leg_vega = 0.1 * draft_order.quantity

        # Spread detection for derivatives
        is_hedged = False
        if segment != "EQ":
            underlying = (
                draft_order.symbol.rsplit("CE", 1)[0]
                .rsplit("PE", 1)[0]
                .rsplit("FUT", 1)[0]
            )
            for p in self._positions.values():
                p_underlying = (
                    p.symbol.rsplit("CE", 1)[0]
                    .rsplit("PE", 1)[0]
                    .rsplit("FUT", 1)[0]
                )
                if p_underlying == underlying and (p.quantity * qty_multiplier) < 0:
                    is_hedged = True
                    break

        # Margin calculation
        order_price = (
            draft_order.price
            if isinstance(draft_order.price, Decimal)
            else Decimal(str(draft_order.price))
        )
        order_qty = Decimal(draft_order.quantity)
        leg_margin = order_price * order_qty * rate.initial_pct
        if is_hedged:
            leg_margin *= self._spread_margin_reduction

        return PortfolioGreeks(
            net_delta=net_delta + leg_delta,
            net_gamma=net_gamma + leg_gamma,
            net_theta=net_theta + leg_theta,
            net_vega=net_vega + leg_vega,
            margin_span=base_margin + leg_margin,
            margin_exposure=order_price * order_qty,
        )
