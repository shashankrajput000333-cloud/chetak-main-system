"""Tests for the Fibonacci retracement level indicator computation."""
from __future__ import annotations

import numpy as np
import pytest

from chetak_strategies.indicators.fibonacci import (
    FIB_RATIOS,
    compute_fibonacci_levels,
)


class TestComputeFibonacciLevels:
    """Core Fibonacci level computation tests."""

    def test_known_levels_100_to_110(self) -> None:
        """Known swing high=110, swing low=100 -> verify all 5 levels."""
        highs = np.array([105.0, 110.0, 108.0] * 20, dtype=np.float64)  # 60 bars
        lows = np.array([100.0, 102.0, 101.0] * 20, dtype=np.float64)

        levels = compute_fibonacci_levels(highs, lows, lookback=50)

        assert levels != {}
        # swing_high = 110, swing_low = 100, diff = 10
        assert levels["fib_swing_high"] == 110.0
        assert levels["fib_swing_low"] == 100.0
        # fib_236 = 110 - 0.236 * 10 = 107.64
        assert levels["fib_236"] == pytest.approx(107.64, abs=0.01)
        # fib_382 = 110 - 0.382 * 10 = 106.18
        assert levels["fib_382"] == pytest.approx(106.18, abs=0.01)
        # fib_500 = 110 - 0.500 * 10 = 105.0
        assert levels["fib_500"] == pytest.approx(105.0, abs=0.01)
        # fib_618 = 110 - 0.618 * 10 = 103.82
        assert levels["fib_618"] == pytest.approx(103.82, abs=0.01)
        # fib_786 = 110 - 0.786 * 10 = 102.14
        assert levels["fib_786"] == pytest.approx(102.14, abs=0.01)

    def test_insufficient_data_returns_empty(self) -> None:
        """Less than lookback bars -> empty dict."""
        highs = np.array([105.0, 110.0], dtype=np.float64)
        lows = np.array([100.0, 102.0], dtype=np.float64)

        levels = compute_fibonacci_levels(highs, lows, lookback=50)
        assert levels == {}

    def test_flat_prices_returns_empty(self) -> None:
        """High == low (zero range) -> empty dict."""
        price = 100.0
        highs = np.full(60, price, dtype=np.float64)
        lows = np.full(60, price, dtype=np.float64)

        levels = compute_fibonacci_levels(highs, lows, lookback=50)
        assert levels == {}

    def test_large_lookback_with_small_data(self) -> None:
        """Lookback > data length -> empty dict."""
        highs = np.array([110.0] * 30, dtype=np.float64)
        lows = np.array([100.0] * 30, dtype=np.float64)

        levels = compute_fibonacci_levels(highs, lows, lookback=100)
        assert levels == {}

    def test_exact_lookback_boundary(self) -> None:
        """Data length == lookback should work."""
        highs = np.array([110.0] * 50, dtype=np.float64)
        lows = np.array([100.0] * 50, dtype=np.float64)

        levels = compute_fibonacci_levels(highs, lows, lookback=50)
        assert levels != {}
        assert levels["fib_swing_high"] == 110.0
        assert levels["fib_swing_low"] == 100.0

    def test_all_five_ratios_present(self) -> None:
        """All 5 standard Fibonacci ratios produce keys."""
        highs = np.array([200.0] * 60, dtype=np.float64)
        lows = np.array([150.0] * 60, dtype=np.float64)

        levels = compute_fibonacci_levels(highs, lows, lookback=50)

        expected_keys = {"fib_236", "fib_382", "fib_500", "fib_618", "fib_786",
                         "fib_swing_high", "fib_swing_low"}
        assert set(levels.keys()) == expected_keys

    def test_levels_are_between_swing_high_and_low(self) -> None:
        """All retracement levels must lie between swing low and swing high."""
        highs = np.array([120.0, 115.0, 118.0] * 20, dtype=np.float64)
        lows = np.array([95.0, 98.0, 96.0] * 20, dtype=np.float64)

        levels = compute_fibonacci_levels(highs, lows, lookback=50)

        swing_high = levels["fib_swing_high"]
        swing_low = levels["fib_swing_low"]
        for key, val in levels.items():
            if key.startswith("fib_") and key not in ("fib_swing_high", "fib_swing_low"):
                assert swing_low <= val <= swing_high, (
                    f"{key}={val} outside [{swing_low}, {swing_high}]"
                )

    def test_levels_decrease_with_increasing_ratio(self) -> None:
        """Higher Fibonacci ratio -> lower retracement level."""
        highs = np.array([110.0] * 60, dtype=np.float64)
        lows = np.array([100.0] * 60, dtype=np.float64)

        levels = compute_fibonacci_levels(highs, lows, lookback=50)

        # 23.6% level > 38.2% > 50% > 61.8% > 78.6%
        assert levels["fib_236"] > levels["fib_382"]
        assert levels["fib_382"] > levels["fib_500"]
        assert levels["fib_500"] > levels["fib_618"]
        assert levels["fib_618"] > levels["fib_786"]

    def test_custom_lookback(self) -> None:
        """Shorter lookback uses only recent bars."""
        # First 40 bars: high=200, low=100 (wide range)
        # Last 20 bars: high=110, low=105 (narrow range)
        highs = np.concatenate([np.full(40, 200.0), np.full(20, 110.0)])
        lows = np.concatenate([np.full(40, 100.0), np.full(20, 105.0)])

        levels = compute_fibonacci_levels(highs, lows, lookback=20)

        # Only the last 20 bars matter
        assert levels["fib_swing_high"] == 110.0
        assert levels["fib_swing_low"] == 105.0

    def test_fib_ratios_tuple(self) -> None:
        """FIB_RATIOS contains the standard 5 ratios."""
        assert FIB_RATIOS == (0.236, 0.382, 0.500, 0.618, 0.786)
