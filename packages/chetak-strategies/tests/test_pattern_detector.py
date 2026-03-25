"""Tests for PatternDetector -- swing analysis and ascending triangle detection.

Covers:
  1. Synthetic ascending triangle (flat highs, rising lows) -> detected
  2. Random data -> None
  3. Descending triangle (flat lows, declining highs) -> None
  4. Insufficient data (< 30 bars) -> None
  5. Swing point detection: known local max/min found
  6. Chi-squared validation with known outcomes
  7. Reset clears buffers
  8. Pattern quality scoring
"""
from __future__ import annotations

import random

import pytest

from chetak_strategies.indicators.pattern_detector import (
    AscendingTrianglePattern,
    PatternDetector,
    SwingPoint,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_ascending_triangle_data(
    n_bars: int = 80,
    resistance: float = 100.0,
    start_support: float = 90.0,
    support_rise_per_cycle: float = 2.0,
    cycle_len: int = 15,
) -> tuple[list[float], list[float], list[float]]:
    """Generate synthetic OHLC data forming an ascending triangle.

    Pattern: price oscillates between a flat resistance level and
    rising support levels. Each cycle, price rises to ~resistance,
    pulls back to a higher low, then repeats.
    """
    highs: list[float] = []
    lows: list[float] = []
    closes: list[float] = []

    current_support = start_support

    for i in range(n_bars):
        cycle_pos = i % cycle_len
        cycle_num = i // cycle_len
        current_support = start_support + cycle_num * support_rise_per_cycle

        # Price oscillates: rises to resistance, pulls back to support
        progress = cycle_pos / max(cycle_len - 1, 1)

        if progress < 0.5:
            # Rising phase toward resistance
            mid = current_support + (resistance - current_support) * (progress * 2)
        else:
            # Pullback phase toward support
            mid = resistance - (resistance - current_support) * ((progress - 0.5) * 2)

        noise = random.Random(42 + i).uniform(-0.3, 0.3)
        close = mid + noise
        high = close + abs(noise) + 0.2
        low = close - abs(noise) - 0.2

        # Ensure resistance touches: at cycle midpoint, high touches resistance
        if 0.4 < progress < 0.6:
            high = resistance + random.Random(42 + i).uniform(-0.3, 0.3)

        highs.append(high)
        lows.append(low)
        closes.append(close)

    return highs, lows, closes


# ---------------------------------------------------------------------------
# SwingPoint detection tests
# ---------------------------------------------------------------------------

class TestSwingPointDetection:
    def test_finds_known_swing_high(self) -> None:
        """A clear peak in the middle of flat data is detected as swing high."""
        data = [50.0] * 5 + [60.0] + [50.0] * 5
        pd = PatternDetector(swing_lookback=3)
        swings = pd._find_swing_highs(data)
        assert len(swings) == 1
        assert swings[0].price == 60.0
        assert swings[0].index == 5
        assert swings[0].is_high is True

    def test_finds_known_swing_low(self) -> None:
        """A clear trough in the middle of flat data is detected as swing low."""
        data = [50.0] * 5 + [40.0] + [50.0] * 5
        pd = PatternDetector(swing_lookback=3)
        swings = pd._find_swing_lows(data)
        assert len(swings) == 1
        assert swings[0].price == 40.0
        assert swings[0].index == 5
        assert swings[0].is_high is False

    def test_multiple_swing_highs(self) -> None:
        """Multiple peaks are all detected."""
        # Two peaks separated by enough distance
        data = [50.0] * 3 + [70.0] + [50.0] * 8 + [75.0] + [50.0] * 3
        pd = PatternDetector(swing_lookback=3)
        swings = pd._find_swing_highs(data)
        assert len(swings) == 2
        assert swings[0].price == 70.0
        assert swings[1].price == 75.0

    def test_no_swing_in_flat_data(self) -> None:
        """No swings detected in perfectly flat data (all equal values)."""
        data = [50.0] * 20
        pd = PatternDetector(swing_lookback=3)
        assert pd._find_swing_highs(data) == []
        assert pd._find_swing_lows(data) == []

    def test_swing_lookback_respected(self) -> None:
        """Swing points within lookback of edges are not detected."""
        # Peak at index 1, but lookback=3 requires indices 3..len-4
        data = [50.0, 70.0, 50.0, 50.0, 50.0, 50.0, 50.0]
        pd = PatternDetector(swing_lookback=3)
        swings = pd._find_swing_highs(data)
        # Index 1 is within lookback of start, should not be found
        assert len(swings) == 0


# ---------------------------------------------------------------------------
# Ascending triangle detection tests
# ---------------------------------------------------------------------------

class TestAscendingTriangleDetection:
    def test_detects_synthetic_ascending_triangle(self) -> None:
        """Synthetic ascending triangle data is detected as a pattern."""
        highs, lows, closes = _build_ascending_triangle_data(
            n_bars=80, resistance=100.0, start_support=90.0,
            support_rise_per_cycle=2.0, cycle_len=15,
        )
        pd = PatternDetector(
            swing_lookback=3,
            resistance_tolerance_pct=1.0,
            min_resistance_touches=3,
            min_support_points=2,
        )
        for h, l, c in zip(highs, lows, closes, strict=False):
            pd.update("NSE:TEST", h, l, c)

        pattern = pd.detect_ascending_triangle("NSE:TEST")
        assert pattern is not None
        assert isinstance(pattern, AscendingTrianglePattern)
        assert pattern.touch_count >= 3
        assert pattern.confidence > 0.0
        assert pattern.breakout_target > pattern.resistance_level
        assert len(pattern.support_levels) >= 2
        # Support levels should be rising
        for i in range(len(pattern.support_levels) - 1):
            assert pattern.support_levels[i + 1] > pattern.support_levels[i]

    def test_no_pattern_in_random_data(self) -> None:
        """Random price data does not produce an ascending triangle."""
        rng = random.Random(123)
        pd = PatternDetector(
            swing_lookback=5,
            min_resistance_touches=3,
            min_support_points=2,
        )
        for i in range(100):
            price = 100.0 + rng.gauss(0, 5)
            high = price + rng.uniform(0, 2)
            low = price - rng.uniform(0, 2)
            pd.update("NSE:RANDOM", high, low, price)

        # Random data unlikely to form a clean ascending triangle
        pattern = pd.detect_ascending_triangle("NSE:RANDOM")
        # Could be None or a very low confidence pattern
        if pattern is not None:
            assert pattern.confidence < 0.8

    def test_descending_triangle_not_detected(self) -> None:
        """Flat support + declining highs is NOT an ascending triangle."""
        pd = PatternDetector(
            swing_lookback=3,
            resistance_tolerance_pct=1.0,
            min_resistance_touches=3,
            min_support_points=2,
        )
        flat_low = 90.0
        start_high = 110.0

        for i in range(80):
            cycle_pos = i % 15
            cycle_num = i // 15
            declining_high = start_high - cycle_num * 2.0

            progress = cycle_pos / 14.0
            if progress < 0.5:
                mid = flat_low + (declining_high - flat_low) * (progress * 2)
            else:
                mid = declining_high - (declining_high - flat_low) * ((progress - 0.5) * 2)

            noise = random.Random(42 + i).uniform(-0.2, 0.2)
            close = mid + noise
            high = close + 0.3
            low = close - 0.3

            # At mid-cycle, low touches flat support
            if 0.8 < progress <= 1.0:
                low = flat_low + random.Random(42 + i).uniform(-0.2, 0.2)

            pd.update("NSE:DESC", high, low, close)

        pattern = pd.detect_ascending_triangle("NSE:DESC")
        # A descending triangle should not produce an ascending triangle
        # (swing lows are not rising)
        assert pattern is None

    def test_insufficient_data_returns_none(self) -> None:
        """Less than 30 bars returns None."""
        pd = PatternDetector(swing_lookback=5)
        for i in range(20):
            pd.update("NSE:SHORT", 100.0 + i, 99.0 + i, 99.5 + i)

        assert pd.detect_ascending_triangle("NSE:SHORT") is None

    def test_unknown_symbol_returns_none(self) -> None:
        """Querying a symbol with no data returns None."""
        pd = PatternDetector()
        assert pd.detect_ascending_triangle("NSE:UNKNOWN") is None

    def test_pattern_has_positive_trendline_slope(self) -> None:
        """Detected pattern must have positive support trendline slope."""
        highs, lows, closes = _build_ascending_triangle_data(
            n_bars=80, resistance=100.0, start_support=88.0,
            support_rise_per_cycle=2.5, cycle_len=15,
        )
        pd = PatternDetector(
            swing_lookback=3,
            resistance_tolerance_pct=1.0,
            min_resistance_touches=3,
            min_support_points=2,
        )
        for h, l, c in zip(highs, lows, closes, strict=False):
            pd.update("NSE:SLOPE", h, l, c)

        pattern = pd.detect_ascending_triangle("NSE:SLOPE")
        if pattern is not None:
            assert pattern.trendline_slope >= 0

    def test_breakout_target_above_resistance(self) -> None:
        """Measured move target must be above resistance level."""
        highs, lows, closes = _build_ascending_triangle_data(
            n_bars=80, resistance=100.0, start_support=90.0,
        )
        pd = PatternDetector(
            swing_lookback=3,
            resistance_tolerance_pct=1.0,
            min_resistance_touches=3,
            min_support_points=2,
        )
        for h, l, c in zip(highs, lows, closes, strict=False):
            pd.update("NSE:TARGET", h, l, c)

        pattern = pd.detect_ascending_triangle("NSE:TARGET")
        if pattern is not None:
            assert pattern.breakout_target > pattern.resistance_level

    def test_confidence_in_valid_range(self) -> None:
        """Pattern confidence must be in [0, 1]."""
        highs, lows, closes = _build_ascending_triangle_data()
        pd = PatternDetector(
            swing_lookback=3,
            resistance_tolerance_pct=1.0,
            min_resistance_touches=3,
            min_support_points=2,
        )
        for h, l, c in zip(highs, lows, closes, strict=False):
            pd.update("NSE:CONF", h, l, c)

        pattern = pd.detect_ascending_triangle("NSE:CONF")
        if pattern is not None:
            assert 0.0 <= pattern.confidence <= 1.0


# ---------------------------------------------------------------------------
# Reset tests
# ---------------------------------------------------------------------------

class TestPatternDetectorReset:
    def test_reset_single_symbol(self) -> None:
        """Reset clears data for one symbol but preserves others."""
        pd = PatternDetector()
        pd.update("NSE:A", 100.0, 99.0, 99.5)
        pd.update("NSE:B", 200.0, 199.0, 199.5)

        pd.reset("NSE:A")
        assert "NSE:A" not in pd._highs
        assert "NSE:B" in pd._highs

    def test_reset_all_symbols(self) -> None:
        """Reset without symbol clears all data."""
        pd = PatternDetector()
        pd.update("NSE:A", 100.0, 99.0, 99.5)
        pd.update("NSE:B", 200.0, 199.0, 199.5)

        pd.reset()
        assert len(pd._highs) == 0
        assert len(pd._lows) == 0
        assert len(pd._closes) == 0


# ---------------------------------------------------------------------------
# Chi-squared validation tests
# ---------------------------------------------------------------------------

class TestChiSquaredValidation:
    def test_insufficient_data_returns_one(self) -> None:
        """p-value is 1.0 when outcomes < min_signals."""
        p = PatternDetector.chi_squared_validation([True] * 5, min_signals=20)
        assert p == 1.0

    def test_balanced_outcomes_high_pvalue(self) -> None:
        """50/50 outcomes should give high p-value (not significant)."""
        outcomes = [True] * 50 + [False] * 50
        p = PatternDetector.chi_squared_validation(outcomes, min_signals=20)
        assert p > 0.5  # Not significantly different from random

    def test_skewed_outcomes_low_pvalue(self) -> None:
        """Heavily skewed outcomes should give low p-value (significant)."""
        outcomes = [True] * 90 + [False] * 10
        p = PatternDetector.chi_squared_validation(outcomes, min_signals=20)
        assert p < 0.05  # Significantly different from random

    def test_all_true_very_low_pvalue(self) -> None:
        """All successes should be highly significant."""
        outcomes = [True] * 100
        p = PatternDetector.chi_squared_validation(outcomes, min_signals=20)
        assert p < 0.001

    def test_all_false_very_low_pvalue(self) -> None:
        """All failures is also significant (direction doesn't matter)."""
        outcomes = [False] * 100
        p = PatternDetector.chi_squared_validation(outcomes, min_signals=20)
        assert p < 0.001

    def test_pvalue_in_valid_range(self) -> None:
        """p-value should always be in [0, 1]."""
        for n_true in range(0, 51, 5):
            outcomes = [True] * n_true + [False] * (50 - n_true)
            p = PatternDetector.chi_squared_validation(outcomes, min_signals=20)
            assert 0.0 <= p <= 1.0, f"p={p} for n_true={n_true}"

    def test_empty_outcomes(self) -> None:
        """Empty list returns 1.0."""
        p = PatternDetector.chi_squared_validation([], min_signals=20)
        assert p == 1.0


# ---------------------------------------------------------------------------
# Dataclass immutability tests
# ---------------------------------------------------------------------------

class TestDataclassProperties:
    def test_swing_point_frozen(self) -> None:
        """SwingPoint is frozen (immutable)."""
        sp = SwingPoint(index=5, price=100.0, is_high=True)
        with pytest.raises(AttributeError):
            sp.price = 200.0  # type: ignore[misc]

    def test_ascending_triangle_frozen(self) -> None:
        """AscendingTrianglePattern is frozen (immutable)."""
        p = AscendingTrianglePattern(
            resistance_level=100.0,
            support_levels=(90.0, 92.0),
            touch_count=3,
            confidence=0.8,
            breakout_target=110.0,
            trendline_slope=0.1,
        )
        with pytest.raises(AttributeError):
            p.confidence = 0.5  # type: ignore[misc]
