"""Chart pattern detection -- swing analysis and geometric pattern matching.

Supports: ascending triangle detection with statistical validation.
Q-Logic layer -- zero infra imports.

Ascending triangle anatomy:
  - Flat resistance: multiple swing highs cluster at same level
  - Rising support: swing lows form an ascending trendline
  - Breakout: price closes above resistance with volume confirmation
  - Measured move: target = resistance + (resistance - lowest support)

Statistical validation uses chi-squared test on historical breakout outcomes
to assess whether the pattern has predictive power beyond random chance.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SwingPoint:
    """A detected swing high or low in price data."""

    index: int
    price: float
    is_high: bool


@dataclass(frozen=True, slots=True)
class AscendingTrianglePattern:
    """Detected ascending triangle with quality metrics.

    Attributes
    ----------
    resistance_level:
        Average price of resistance touches.
    support_levels:
        Tuple of rising swing low prices (ascending order by time).
    touch_count:
        Number of times price tested resistance.
    confidence:
        Pattern quality score in [0, 1].
    breakout_target:
        Measured move target price above resistance.
    trendline_slope:
        Slope of the rising support trendline (price per bar).
    """

    resistance_level: float
    support_levels: tuple[float, ...]
    touch_count: int
    confidence: float
    breakout_target: float
    trendline_slope: float


class PatternDetector:
    """Detects chart patterns from rolling OHLC data.

    Currently supports ascending triangle patterns via swing point
    detection and geometric pattern matching.

    Parameters
    ----------
    swing_lookback:
        Number of bars on each side to qualify a swing point.
    resistance_tolerance_pct:
        Max percentage deviation from highest swing high to count
        as a resistance touch.
    min_resistance_touches:
        Minimum swing highs near resistance to confirm the pattern.
    min_support_points:
        Minimum rising swing lows required for ascending support.
    max_bars:
        Rolling buffer size per symbol.
    """

    def __init__(
        self,
        swing_lookback: int = 5,
        resistance_tolerance_pct: float = 0.5,
        min_resistance_touches: int = 3,
        min_support_points: int = 2,
        max_bars: int = 200,
    ) -> None:
        self._swing_lookback = swing_lookback
        self._resistance_tol = resistance_tolerance_pct / 100.0
        self._min_resistance = min_resistance_touches
        self._min_support = min_support_points
        self._max_bars = max_bars
        # Per-symbol OHLC buffers
        self._highs: dict[str, deque[float]] = {}
        self._lows: dict[str, deque[float]] = {}
        self._closes: dict[str, deque[float]] = {}

    def update(self, symbol: str, high: float, low: float, close: float) -> None:
        """Add a new bar for a symbol.

        Call once per completed candle (e.g., 1-minute bar).
        """
        if symbol not in self._highs:
            self._highs[symbol] = deque(maxlen=self._max_bars)
            self._lows[symbol] = deque(maxlen=self._max_bars)
            self._closes[symbol] = deque(maxlen=self._max_bars)
        self._highs[symbol].append(high)
        self._lows[symbol].append(low)
        self._closes[symbol].append(close)

    def detect_ascending_triangle(
        self, symbol: str
    ) -> AscendingTrianglePattern | None:
        """Detect ascending triangle pattern for a symbol.

        Ascending triangle: flat resistance (multiple touches) + rising support.
        Returns pattern dataclass if found, None otherwise.

        Detection algorithm:
          1. Find swing highs and swing lows using rolling window extrema.
          2. Cluster swing highs near the maximum -- these form resistance.
          3. Verify swing lows are monotonically ascending (rising support).
          4. Score pattern quality based on touch count, support count,
             resistance band tightness, and trendline slope consistency.
          5. Compute measured-move breakout target.
        """
        if symbol not in self._highs:
            return None

        n_bars = len(self._highs[symbol])
        # Need at least 2 * swing_lookback + min_resistance + some margin
        min_required = max(30, 2 * self._swing_lookback + 10)
        if n_bars < min_required:
            return None

        highs = list(self._highs[symbol])
        lows = list(self._lows[symbol])

        # 1. Find swing highs and lows
        swing_highs = self._find_swing_highs(highs)
        swing_lows = self._find_swing_lows(lows)

        if (
            len(swing_highs) < self._min_resistance
            or len(swing_lows) < self._min_support
        ):
            return None

        # 2. Flat resistance: swing highs cluster within tolerance of the max
        max_high = max(sh.price for sh in swing_highs)
        if max_high <= 0:
            return None

        resistance_touches = [
            sh
            for sh in swing_highs
            if abs(sh.price - max_high) / max_high <= self._resistance_tol
        ]

        if len(resistance_touches) < self._min_resistance:
            return None

        resistance_level = sum(rt.price for rt in resistance_touches) / len(
            resistance_touches
        )

        # 3. Rising support: last N swing lows must be monotonically ascending
        # Use the most recent swing lows (sorted by index, up to 5)
        recent_lows = sorted(swing_lows, key=lambda s: s.index)[-5:]
        if len(recent_lows) < self._min_support:
            return None

        # Check strictly rising
        is_rising = all(
            recent_lows[i + 1].price > recent_lows[i].price
            for i in range(len(recent_lows) - 1)
        )
        if not is_rising:
            return None

        # Support must be below resistance
        if recent_lows[-1].price >= resistance_level:
            return None

        # 4. Compute trendline slope (price per bar)
        if len(recent_lows) >= 2:
            first_low = recent_lows[0]
            last_low = recent_lows[-1]
            bar_span = last_low.index - first_low.index
            if bar_span > 0:
                trendline_slope = (last_low.price - first_low.price) / bar_span
            else:
                trendline_slope = 0.0
        else:
            trendline_slope = 0.0

        # 5. Confidence scoring (weighted average of quality factors)
        # Factor 1: More resistance touches = stronger pattern (max 5 for full score)
        touch_quality = min(len(resistance_touches) / 5.0, 1.0)

        # Factor 2: More support points = better-defined trendline (max 4 for full)
        support_quality = min(len(recent_lows) / 4.0, 1.0)

        # Factor 3: Tighter resistance band = more reliable level
        res_prices = [rt.price for rt in resistance_touches]
        res_range = max(res_prices) - min(res_prices)
        if resistance_level > 0:
            band_quality = max(
                0.0, 1.0 - (res_range / resistance_level) * 100
            )
        else:
            band_quality = 0.0

        # Factor 4: Positive trendline slope (must be rising)
        slope_quality = min(trendline_slope * 10.0, 1.0) if trendline_slope > 0 else 0.0

        confidence = (
            touch_quality * 0.30
            + support_quality * 0.25
            + band_quality * 0.25
            + slope_quality * 0.20
        )
        confidence = max(0.0, min(1.0, confidence))

        # 6. Measured move target
        lowest_support = min(sl.price for sl in recent_lows)
        pattern_height = resistance_level - lowest_support
        breakout_target = resistance_level + pattern_height

        return AscendingTrianglePattern(
            resistance_level=round(resistance_level, 4),
            support_levels=tuple(sl.price for sl in recent_lows),
            touch_count=len(resistance_touches),
            confidence=round(confidence, 4),
            breakout_target=round(breakout_target, 4),
            trendline_slope=round(trendline_slope, 6),
        )

    def _find_swing_highs(self, data: list[float]) -> list[SwingPoint]:
        """Find local maxima using rolling window comparison.

        A bar at index ``i`` is a swing high if its value is strictly
        the maximum in ``data[i - lookback : i + lookback + 1]``.
        """
        swings: list[SwingPoint] = []
        lb = self._swing_lookback
        for i in range(lb, len(data) - lb):
            window = data[i - lb : i + lb + 1]
            if data[i] == max(window) and window.count(data[i]) == 1:
                swings.append(SwingPoint(index=i, price=data[i], is_high=True))
        return swings

    def _find_swing_lows(self, data: list[float]) -> list[SwingPoint]:
        """Find local minima using rolling window comparison.

        A bar at index ``i`` is a swing low if its value is strictly
        the minimum in ``data[i - lookback : i + lookback + 1]``.
        """
        swings: list[SwingPoint] = []
        lb = self._swing_lookback
        for i in range(lb, len(data) - lb):
            window = data[i - lb : i + lb + 1]
            if data[i] == min(window) and window.count(data[i]) == 1:
                swings.append(
                    SwingPoint(index=i, price=data[i], is_high=False)
                )
        return swings

    def reset(self, symbol: str | None = None) -> None:
        """Clear buffers for a symbol, or all symbols if None."""
        if symbol is None:
            self._highs.clear()
            self._lows.clear()
            self._closes.clear()
        else:
            self._highs.pop(symbol, None)
            self._lows.pop(symbol, None)
            self._closes.pop(symbol, None)

    @staticmethod
    def chi_squared_validation(
        outcomes: list[bool], min_signals: int = 20
    ) -> float:
        """Chi-squared test for breakout direction significance.

        Tests whether the breakout success rate differs from 50%
        (what you would expect from pure randomness).

        Parameters
        ----------
        outcomes:
            List of boolean outcomes (True = successful breakout).
        min_signals:
            Minimum sample size. Returns 1.0 (not significant) if
            fewer observations.

        Returns
        -------
        float
            p-value in [0, 1]. Lower = more significant departure
            from random.
        """
        if len(outcomes) < min_signals:
            return 1.0

        n = len(outcomes)
        successes = sum(outcomes)
        expected = n / 2.0

        if expected == 0:
            return 1.0

        # Chi-squared statistic for 1 degree of freedom
        chi2 = (
            (successes - expected) ** 2 / expected
            + (n - successes - expected) ** 2 / expected
        )

        # Approximate p-value using complementary error function
        # For chi-squared with df=1, p = erfc(sqrt(chi2 / 2))
        if chi2 <= 0:
            return 1.0
        z = math.sqrt(chi2)
        p_value = math.erfc(z / math.sqrt(2))

        return p_value
