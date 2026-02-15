"""Payoff diagram computation for options strategies.

Computes P&L at expiry for any combination of option legs
across a range of underlying prices.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class PayoffPoint:
    """Single point on the payoff diagram."""

    underlying_price: float
    pnl: float  # net P&L including premium


class PayoffCalculator:
    """Compute payoff diagrams for option strategies.

    Usage::

        calc = PayoffCalculator()
        calc.add_leg("CE", strike=21000, premium=250, qty=1, is_buy=True)
        calc.add_leg("PE", strike=20000, premium=150, qty=1, is_buy=True)
        points = calc.compute(spot=20500, range_pct=10)
    """

    def __init__(self) -> None:
        self._legs: list[dict] = []

    def add_leg(
        self,
        option_type: str,  # CE or PE
        strike: float,
        premium: float,
        qty: int = 1,
        is_buy: bool = True,
        lot_size: int = 1,
    ) -> None:
        """Add an option leg to the strategy."""
        self._legs.append({
            "type": option_type.upper(),
            "strike": strike,
            "premium": premium,
            "qty": qty,
            "is_buy": is_buy,
            "lot_size": lot_size,
        })

    def clear(self) -> None:
        self._legs.clear()

    def compute(
        self,
        spot: float,
        range_pct: float = 15.0,
        num_points: int = 200,
    ) -> list[PayoffPoint]:
        """Compute payoff diagram.

        Args:
            spot: Current underlying price (center of range).
            range_pct: Range as percentage of spot on each side.
            num_points: Number of price points to compute.

        Returns:
            List of PayoffPoint objects.
        """
        low = spot * (1 - range_pct / 100)
        high = spot * (1 + range_pct / 100)
        step = (high - low) / num_points

        points: list[PayoffPoint] = []
        price = low
        for _ in range(num_points + 1):
            total_pnl = 0.0
            for leg in self._legs:
                pnl = self._leg_pnl(leg, price)
                total_pnl += pnl
            points.append(PayoffPoint(
                underlying_price=round(price, 2),
                pnl=round(total_pnl, 2),
            ))
            price += step

        return points

    def max_profit(self, spot: float, range_pct: float = 30.0) -> float:
        """Compute maximum profit within the given range."""
        points = self.compute(spot, range_pct, 500)
        return max(p.pnl for p in points) if points else 0.0

    def max_loss(self, spot: float, range_pct: float = 30.0) -> float:
        """Compute maximum loss within the given range."""
        points = self.compute(spot, range_pct, 500)
        return min(p.pnl for p in points) if points else 0.0

    def breakeven_points(self, spot: float, range_pct: float = 30.0) -> list[float]:
        """Find breakeven points (where P&L crosses zero)."""
        points = self.compute(spot, range_pct, 1000)
        breakevens = []
        for i in range(1, len(points)):
            if (points[i - 1].pnl < 0 and points[i].pnl >= 0) or \
               (points[i - 1].pnl >= 0 and points[i].pnl < 0):
                # Linear interpolation
                p1, p2 = points[i - 1], points[i]
                if abs(p2.pnl - p1.pnl) > 0.01:
                    be = p1.underlying_price + (0 - p1.pnl) * (p2.underlying_price - p1.underlying_price) / (p2.pnl - p1.pnl)
                    breakevens.append(round(be, 2))
        return breakevens

    @staticmethod
    def _leg_pnl(leg: dict, underlying_price: float) -> float:
        """Compute P&L for a single leg at a given underlying price."""
        strike = leg["strike"]
        premium = leg["premium"]
        qty = leg["qty"]
        lot_size = leg["lot_size"]
        is_buy = leg["is_buy"]
        opt_type = leg["type"]

        # Intrinsic value at expiry
        if opt_type in ("CE", "CALL", "C"):
            intrinsic = max(0, underlying_price - strike)
        else:
            intrinsic = max(0, strike - underlying_price)

        if is_buy:
            pnl = (intrinsic - premium) * qty * lot_size
        else:
            pnl = (premium - intrinsic) * qty * lot_size

        return pnl
