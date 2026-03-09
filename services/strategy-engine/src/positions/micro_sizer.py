"""Half-Kelly position sizer for micro accounts (Rs 1K seed capital).

Pure Q-Logic — no infra imports. Computes position size using Kelly criterion
with conservative half-Kelly scaling, meta-confidence damping, and hard risk caps.
"""
from __future__ import annotations

from dataclasses import dataclass

# Cost threshold: minimum expected return after brokerage + STT + slippage
MIN_RETURN_AFTER_COSTS: float = 0.0015

# Hard risk cap: max fraction of capital risked per trade
MAX_RISK_PCT: float = 0.02

# Conservative cap: max fraction of base capital allocated per position
MAX_CAPITAL_PCT: float = 0.25


@dataclass(frozen=True, slots=True)
class SizingInput:
    """All inputs needed for position sizing."""

    capital: float
    leverage: float = 5.0
    win_rate: float = 0.5
    avg_win: float = 0.0
    avg_loss: float = 0.0
    meta_confidence: float = 1.0
    current_positions: int = 0
    max_positions: int = 2
    price: float = 0.0
    lot_size: int = 1


@dataclass(frozen=True, slots=True)
class SizingResult:
    """Output of position sizing computation."""

    quantity: int
    capital_allocated: float
    kelly_fraction: float
    half_kelly: float
    risk_per_trade: float
    reasoning: str


def _zero_result(reasoning: str = "", kelly_fraction: float = 0.0) -> SizingResult:
    """Return a zero-quantity result with given reasoning."""
    return SizingResult(
        quantity=0,
        capital_allocated=0.0,
        kelly_fraction=kelly_fraction,
        half_kelly=0.0,
        risk_per_trade=0.0,
        reasoning=reasoning,
    )


class MicroPositionSizer:
    """Half-Kelly sizer tuned for micro accounts with intraday leverage."""

    def size(self, inp: SizingInput) -> SizingResult:
        """Compute position size from Kelly criterion with risk caps."""
        # Guard: invalid price or capital
        if inp.price <= 0 or inp.capital <= 0:
            return _zero_result("price or capital <= 0")

        # Guard: position limit reached
        if inp.current_positions >= inp.max_positions:
            return _zero_result("max positions reached")

        # Guard: invalid stats
        if inp.avg_loss <= 0 or inp.avg_win <= 0 or inp.win_rate < 0.01:
            return _zero_result("invalid win/loss stats")

        # Kelly criterion: f* = (p*b - q) / b
        b = inp.avg_win / inp.avg_loss
        p = inp.win_rate
        q = 1.0 - p
        kelly = (p * b - q) / b

        if kelly <= 0:
            return _zero_result("negative edge (kelly <= 0)", kelly_fraction=kelly)

        # Half-Kelly with meta-confidence damping
        half_kelly = kelly / 2.0
        fraction = half_kelly * inp.meta_confidence

        # Effective capital with leverage, split across max positions
        effective_capital = inp.capital * inp.leverage
        per_position_cap = effective_capital / inp.max_positions

        # Allocate and convert to quantity
        allocated = per_position_cap * fraction
        quantity = int(allocated / inp.price)

        # Hard risk cap: max 2% of base capital per trade
        max_risk = inp.capital * MAX_RISK_PCT
        max_qty_by_risk = int(max_risk / (inp.avg_loss * inp.price))
        quantity = min(quantity, max_qty_by_risk)

        # Conservative capital cap: max 25% of base capital per position
        max_capital = inp.capital * MAX_CAPITAL_PCT
        max_qty_by_capital = int(max_capital / inp.price)
        quantity = min(quantity, max_qty_by_capital)

        # Floor: if Kelly is positive and we can afford 1 share, buy 1
        if quantity == 0 and kelly > 0 and inp.price <= effective_capital:
            quantity = 1

        capital_allocated = quantity * inp.price
        risk_per_trade = quantity * inp.avg_loss * inp.price

        return SizingResult(
            quantity=quantity,
            capital_allocated=capital_allocated,
            kelly_fraction=kelly,
            half_kelly=half_kelly,
            risk_per_trade=risk_per_trade,
            reasoning=f"half_kelly={half_kelly:.4f}, fraction={fraction:.4f}",
        )
