"""Fibonacci retracement level computation from swing points.

Q-Logic layer -- zero infra imports.

Computes standard Fibonacci retracement levels (23.6%, 38.2%, 50%, 61.8%, 78.6%)
from the swing high and swing low within a configurable lookback window.
"""
from __future__ import annotations

import numpy as np

# Standard Fibonacci ratios used for retracement levels.
FIB_RATIOS: tuple[float, ...] = (0.236, 0.382, 0.500, 0.618, 0.786)

# Ratio -> output key suffix mapping (avoids str(0.500)->"0.5" truncation).
_RATIO_KEY: dict[float, str] = {
    0.236: "236",
    0.382: "382",
    0.500: "500",
    0.618: "618",
    0.786: "786",
}


def compute_fibonacci_levels(
    highs: np.ndarray,
    lows: np.ndarray,
    lookback: int = 50,
) -> dict[str, float]:
    """Compute Fibonacci retracement levels from swing high/low.

    Retracement levels are measured downward from the swing high:
      level = swing_high - ratio * (swing_high - swing_low)

    Args:
        highs: Array of high prices (dtype float64).
        lows: Array of low prices (dtype float64).
        lookback: Number of bars to scan for swing high/low.

    Returns:
        Dict with keys: ``fib_236``, ``fib_382``, ``fib_500``, ``fib_618``,
        ``fib_786``, ``fib_swing_high``, ``fib_swing_low``.
        Empty dict if insufficient data or zero-range (high == low).
    """
    if len(highs) < lookback or len(lows) < lookback:
        return {}

    recent_highs = highs[-lookback:]
    recent_lows = lows[-lookback:]

    swing_high = float(np.max(recent_highs))
    swing_low = float(np.min(recent_lows))

    diff = swing_high - swing_low
    if diff <= 0:
        return {}

    levels: dict[str, float] = {
        "fib_swing_high": swing_high,
        "fib_swing_low": swing_low,
    }
    for ratio in FIB_RATIOS:
        # Key: fib_236, fib_382, fib_500, fib_618, fib_786
        key = f"fib_{_RATIO_KEY[ratio]}"
        levels[key] = round(swing_high - ratio * diff, 4)

    return levels
