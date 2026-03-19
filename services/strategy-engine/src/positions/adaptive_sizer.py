"""AdaptiveSizer -- drawdown-aware, volatility-scaled position sizing.

Combines three independent sizing signals into a single conservative
quantity.  Each signal produces a scaling factor in [0, 1]:

  1. **Half-Kelly** -- optimal growth with reduced variance
  2. **Volatility scaling** -- inverse ATR, targets constant risk per trade
  3. **Drawdown brake** -- linearly reduces size as drawdown deepens

The final quantity is the minimum of all three, capped at
``max_position_size``.  This is intentionally conservative -- it
protects capital during adverse conditions while allowing full sizing
when conditions are favorable.

Usage::

    sizer = AdaptiveSizer(
        base_capital=1_000_000,
        target_risk_pct=2.0,
        max_drawdown_limit=10.0,
    )
    qty = sizer.compute(
        price=1500.0,
        atr=25.0,
        win_rate=0.55,
        avg_win=3000.0,
        avg_loss=2000.0,
        current_drawdown_pct=3.5,
        max_position_size=100,
    )
"""

from __future__ import annotations

import logging

from chetak_strategies.position_sizing import half_kelly

logger = logging.getLogger(__name__)

# Minimum drawdown % before brake starts engaging
_DD_BRAKE_START = 2.0

# At this drawdown %, sizing is reduced to 10% of normal
_DD_BRAKE_FLOOR = 0.1


class AdaptiveSizer:
    """Drawdown-aware, volatility-scaled position sizing.

    Produces a conservative quantity by taking the minimum of three
    independent sizing methods.
    """

    def __init__(
        self,
        base_capital: float = 1_000_000.0,
        target_risk_pct: float = 2.0,
        max_drawdown_limit: float = 10.0,
    ) -> None:
        self._base_capital = base_capital
        self._target_risk_pct = target_risk_pct / 100.0
        self._max_dd_limit = max_drawdown_limit

    @property
    def base_capital(self) -> float:
        """Starting capital (public accessor for signal service equity calc)."""
        return self._base_capital

    def compute(
        self,
        price: float,
        atr: float = 0.0,
        win_rate: float = 0.5,
        avg_win: float = 1.0,
        avg_loss: float = 1.0,
        current_drawdown_pct: float = 0.0,
        max_position_size: int = 100,
        current_position: int = 0,
        current_equity: float | None = None,
    ) -> int:
        """Compute adaptive position quantity.

        Args:
            price: Current instrument price.
            atr: Average True Range (price units).  0 = use 2% of price.
            win_rate: Historical win rate (0-1).
            avg_win: Average winning trade P&L (positive).
            avg_loss: Average losing trade P&L (positive).
            current_drawdown_pct: Current portfolio drawdown as %.
            max_position_size: Hard cap on quantity.
            current_position: Existing position qty (signed or unsigned).
            current_equity: Live equity (capital + PnL).  None = use base_capital.

        Returns:
            Integer quantity (0 if sizing is impossible).
        """
        if price <= 0:
            return 0

        # Clamp drawdown to valid range
        current_drawdown_pct = max(0.0, min(current_drawdown_pct, 100.0))

        # 1. Half-Kelly fraction
        kelly_scale = self._kelly_scale(win_rate, avg_win, avg_loss)

        # 2. Volatility scale (inverse ATR targeting constant risk)
        vol_scale = self._volatility_scale(price, atr)

        # 3. Drawdown brake
        dd_scale = self._drawdown_brake(current_drawdown_pct)

        # Take the most conservative (minimum) scale
        combined = min(kelly_scale, vol_scale, dd_scale)

        # Convert fraction to quantity
        capital = current_equity if current_equity is not None else self._base_capital
        risk_capital = capital * combined * self._target_risk_pct
        qty = int(risk_capital / price)

        # Floor-of-1: for small accounts (< Rs 50K), ensure at least 1 share
        # if the combined scale is positive and price is affordable
        if qty == 0 and combined > 0 and capital >= price:
            qty = 1

        qty = max(0, min(qty, max_position_size))

        # Subtract existing position — don't exceed max
        remaining = max(0, max_position_size - abs(current_position))
        qty = min(qty, remaining)

        logger.debug(
            "AdaptiveSizer: price=%.1f kelly=%.3f vol=%.3f dd=%.3f -> qty=%d",
            price,
            kelly_scale,
            vol_scale,
            dd_scale,
            qty,
        )
        return qty

    # ── Components ────────────────────────────────────────────────────

    def _kelly_scale(
        self,
        win_rate: float,
        avg_win: float,
        avg_loss: float,
    ) -> float:
        """Half-Kelly fraction clamped to [0, 1].

        Cold-start floor: when no trades exist yet (win_rate=0.5,
        avg_win=avg_loss=1.0), Kelly is exactly 0.  We apply a 0.25
        floor so the system can bootstrap its first trades.
        """
        fraction = half_kelly(win_rate, avg_win, avg_loss)
        # Scale up: half_kelly returns a fraction of capital (e.g. 0.05)
        # We normalize to [0, 1] where 1.0 = "full" sizing
        # A half_kelly of 0.10 or higher = full allocation
        scaled = min(1.0, float(fraction) * 10.0)
        # Floor at 0.25 to prevent cold-start deadlock (no trades -> 0 Kelly -> 0 qty -> no trades)
        return max(0.25, scaled)

    def _volatility_scale(self, price: float, atr: float) -> float:
        """Inverse ATR scaling -- lower volatility = larger size.

        Returns 1.0 when ATR% = target_risk_pct, scales linearly.
        """
        if atr <= 0:
            atr = price * 0.02  # Default: 2% of price

        atr_pct = atr / price
        if atr_pct <= 0:
            return 1.0

        # target_risk_pct / actual_atr_pct, capped at 1.0
        return min(1.0, self._target_risk_pct / atr_pct)

    def _drawdown_brake(self, current_drawdown_pct: float) -> float:
        """Linear reduction from 1.0 to 0.1 as drawdown deepens.

        No reduction below _DD_BRAKE_START%.
        At max_drawdown_limit, sizing = 10% of normal.
        """
        if current_drawdown_pct <= _DD_BRAKE_START:
            return 1.0

        if current_drawdown_pct >= self._max_dd_limit:
            return _DD_BRAKE_FLOOR

        # Linear interpolation: _DD_BRAKE_START → max_dd → 1.0 → 0.1
        range_dd = self._max_dd_limit - _DD_BRAKE_START
        if range_dd <= 0.01:  # Epsilon guard
            return _DD_BRAKE_FLOOR

        progress = (current_drawdown_pct - _DD_BRAKE_START) / range_dd
        return 1.0 - progress * (1.0 - _DD_BRAKE_FLOOR)
