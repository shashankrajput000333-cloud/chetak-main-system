"""Pre-open auction simulation for backtesting.

NSE pre-open session (09:00-09:08) uses a call auction mechanism where
orders accumulate and a single equilibrium price is computed. This creates
gaps from previous close and wider effective spreads than continuous trading.

This module adjusts the first candle of each trading day to reflect
gap-based slippage:
- Gap > 1%  -> 2x normal slippage (high volatility, wide spreads)
- Gap > 0.5% -> 1.5x normal slippage (moderate gap)
- Gap <= 0.5% -> 1x normal slippage (negligible gap)
"""
from __future__ import annotations


class PreOpenSimulator:
    """Simulate pre-open auction gap effects on first-of-day candles.

    Pure functions, no DB or external dependencies. Designed to be
    composed into BacktestEngine's candle replay loop.
    """

    def simulate_gap(
        self, prev_close: float, open_price: float
    ) -> tuple[float, float]:
        """Compute gap percentage and corresponding slippage multiplier.

        Args:
            prev_close: Previous trading day's closing price.
            open_price: Current day's opening price (from pre-open auction).

        Returns:
            Tuple of (gap_pct, slippage_multiplier):
            - gap_pct: ``(open - prev_close) / prev_close * 100``.
              Positive = gap-up, negative = gap-down.
            - slippage_multiplier: 2.0 for |gap| > 1%, 1.5 for |gap| > 0.5%,
              1.0 otherwise.
        """
        if prev_close == 0.0:
            return 0.0, 1.0

        gap_pct = (open_price - prev_close) / prev_close * 100.0
        abs_gap = abs(gap_pct)

        if abs_gap > 1.0:
            slippage_multiplier = 2.0
        elif abs_gap > 0.5:
            slippage_multiplier = 1.5
        else:
            slippage_multiplier = 1.0

        return gap_pct, slippage_multiplier

    def adjust_candle_for_preopen(
        self, candle: dict, prev_close: float
    ) -> dict:
        """Adjust the first candle of a trading day for pre-open auction effects.

        Widens the high-low spread by the gap-based slippage multiplier,
        keeping the midpoint of the original range unchanged. Open and close
        prices are preserved -- only the intra-bar volatility (high/low) is
        adjusted to reflect the wider spreads during auction-to-continuous
        transition.

        Args:
            candle: Dict with keys: symbol, timestamp, open, high, low,
                close, volume.
            prev_close: Previous day's closing price.

        Returns:
            New dict with adjusted high/low. Original dict is NOT mutated.
        """
        _gap_pct, slippage_multiplier = self.simulate_gap(
            prev_close, candle["open"]
        )

        adjusted = dict(candle)

        if slippage_multiplier != 1.0:
            original_high = candle["high"]
            original_low = candle["low"]
            midpoint = (original_high + original_low) / 2.0
            original_spread = original_high - original_low
            new_spread = original_spread * slippage_multiplier
            adjusted["high"] = midpoint + new_spread / 2.0
            adjusted["low"] = midpoint - new_spread / 2.0

        return adjusted
