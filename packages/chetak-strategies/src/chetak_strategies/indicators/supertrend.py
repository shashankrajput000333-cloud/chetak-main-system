"""Supertrend indicator -- ATR-based trend following bands."""
from __future__ import annotations


class Supertrend:
    """Compute Supertrend bands from OHLC + ATR data.

    Supertrend = price > upper_band ? lower_band : upper_band
    Upper Band = (High + Low)/2 + multiplier * ATR
    Lower Band = (High + Low)/2 - multiplier * ATR
    """

    def __init__(self, period: int = 10, multiplier: float = 3.0) -> None:
        self.period = period
        self.multiplier = multiplier
        self._prev_upper: float = 0.0
        self._prev_lower: float = 0.0
        self._prev_close: float = 0.0
        self._prev_supertrend: float = 0.0
        self._trend: int = 1  # 1 = bullish, -1 = bearish
        self._initialized: bool = False

    def update(
        self, high: float, low: float, close: float, atr: float
    ) -> dict[str, float]:
        """Update with new candle data. Returns supertrend values.

        Returns dict with: supertrend, upper_band, lower_band, trend (1=bull, -1=bear)
        """
        hl2 = (high + low) / 2.0
        upper = hl2 + self.multiplier * atr
        lower = hl2 - self.multiplier * atr

        if not self._initialized:
            self._prev_upper = upper
            self._prev_lower = lower
            self._prev_close = close
            self._prev_supertrend = lower if close > hl2 else upper
            self._trend = 1 if close > hl2 else -1
            self._initialized = True
            return {
                "supertrend": self._prev_supertrend,
                "upper_band": upper,
                "lower_band": lower,
                "trend": float(self._trend),
            }

        # Lower band: only ratchet up (never down in uptrend)
        if lower > self._prev_lower or self._prev_close < self._prev_lower:
            final_lower = lower
        else:
            final_lower = self._prev_lower

        # Upper band: only ratchet down (never up in downtrend)
        if upper < self._prev_upper or self._prev_close > self._prev_upper:
            final_upper = upper
        else:
            final_upper = self._prev_upper

        # Determine trend
        if self._trend == 1:
            if close < final_lower:
                self._trend = -1
                supertrend = final_upper
            else:
                supertrend = final_lower
        else:
            if close > final_upper:
                self._trend = 1
                supertrend = final_lower
            else:
                supertrend = final_upper

        self._prev_upper = final_upper
        self._prev_lower = final_lower
        self._prev_close = close
        self._prev_supertrend = supertrend

        return {
            "supertrend": supertrend,
            "upper_band": final_upper,
            "lower_band": final_lower,
            "trend": float(self._trend),
        }

    def reset(self) -> None:
        """Reset state."""
        self._prev_upper = 0.0
        self._prev_lower = 0.0
        self._prev_close = 0.0
        self._prev_supertrend = 0.0
        self._trend = 1
        self._initialized = False
