"""Test ATR uses Wilder's smoothing, not SMA.

C3 regression: ATR was using np.mean() (SMA) instead of Wilder's exponential
smoothing. This test verifies the correct smoothing by comparing against
a known hand-calculated value.

Wilder's ATR:
  ATR[0] = SMA(TR[0:period])
  ATR[i] = (ATR[i-1] * (period-1) + TR[i]) / period

SMA ATR (wrong):
  ATR = mean(TR[-period:])
"""
from __future__ import annotations

import numpy as np
import pytest

from chetak_strategies.indicators.engine import IndicatorEngine


def _compute_wilder_atr(highs, lows, closes, period=14):
    """Reference implementation of Wilder's ATR."""
    tr = np.maximum(
        highs[1:] - lows[1:],
        np.maximum(
            np.abs(highs[1:] - closes[:-1]),
            np.abs(lows[1:] - closes[:-1]),
        ),
    )
    if len(tr) < period:
        return float(np.mean(tr))
    atr = float(np.mean(tr[:period]))
    for i in range(period, len(tr)):
        atr = (atr * (period - 1) + float(tr[i])) / period
    return atr


def _compute_sma_atr(highs, lows, closes, period=14):
    """Wrong SMA-based ATR (what we had before the fix)."""
    tr = np.maximum(
        highs[1:] - lows[1:],
        np.maximum(
            np.abs(highs[1:] - closes[:-1]),
            np.abs(lows[1:] - closes[:-1]),
        ),
    )
    return float(np.mean(tr[-period:]))


def test_atr_uses_wilders_not_sma():
    """ATR must use Wilder's smoothing, producing different values than SMA."""
    np.random.seed(42)
    n = 50
    base = 1000.0
    closes = base + np.cumsum(np.random.randn(n) * 10)
    highs = closes + np.abs(np.random.randn(n) * 5)
    lows = closes - np.abs(np.random.randn(n) * 5)

    wilder = _compute_wilder_atr(highs, lows, closes, 14)
    sma = _compute_sma_atr(highs, lows, closes, 14)

    # They should differ because Wilder's smoothing gives more weight to history
    assert wilder != pytest.approx(sma, abs=0.01), (
        f"Wilder's ATR ({wilder:.4f}) should differ from SMA ATR ({sma:.4f})"
    )

    # Verify our engine matches Wilder's reference
    engine_atr = IndicatorEngine._atr(highs, lows, closes, 14)
    assert engine_atr == pytest.approx(wilder, abs=0.0001), (
        f"Engine ATR ({engine_atr:.4f}) should match Wilder's reference ({wilder:.4f})"
    )


def test_atr_wilder_seed_is_sma():
    """First ATR value should be SMA of first `period` true ranges."""
    highs = np.array([110, 112, 108, 115, 111, 113, 109, 114, 110, 116,
                       112, 108, 115, 111, 113, 109], dtype=float)
    lows = np.array([100, 102, 98, 105, 101, 103, 99, 104, 100, 106,
                      102, 98, 105, 101, 103, 99], dtype=float)
    closes = np.array([105, 107, 103, 110, 106, 108, 104, 109, 105, 111,
                        107, 103, 110, 106, 108, 104], dtype=float)

    # With 16 bars and period=14, we get 15 TR values
    # Wilder seed = mean(TR[0:14])
    tr = np.maximum(
        highs[1:] - lows[1:],
        np.maximum(
            np.abs(highs[1:] - closes[:-1]),
            np.abs(lows[1:] - closes[:-1]),
        ),
    )
    expected_seed = float(np.mean(tr[:14]))

    # Engine ATR after only period+1 bars should be close to seed
    # (only 1 Wilder iteration after seed)
    engine_atr = IndicatorEngine._atr(highs, lows, closes, 14)
    wilder_after_one = (expected_seed * 13 + float(tr[14])) / 14

    assert engine_atr == pytest.approx(wilder_after_one, abs=0.0001)
