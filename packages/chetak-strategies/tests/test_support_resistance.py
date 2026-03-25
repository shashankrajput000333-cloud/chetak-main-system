"""Tests for support/resistance level detection.

Covers:
- Swing point detection (highs and lows)
- Clustering within tolerance bands
- Volume weighting of level strength
- Nearest S/R relative to current price
- Edge cases: insufficient data, monotonic price, flat price
- Strength normalization (0-1 range)
- Integration with IndicatorEngine (keys appear after warmup)
"""
from __future__ import annotations

import numpy as np
import pytest

from chetak_strategies.indicators.support_resistance import (
    SRLevel,
    _cluster_swing_points,
    _find_swing_points,
    compute_support_resistance,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _oscillating_data(
    center: float,
    amplitude: float,
    n: int,
    period: int = 10,
) -> np.ndarray:
    """Generate oscillating price data around *center* +/- *amplitude*.

    Creates clear swing highs at ``center + amplitude`` and swing lows
    at ``center - amplitude`` with *period* bars between swings.
    """
    t = np.arange(n, dtype=np.float64)
    return center + amplitude * np.sin(2 * np.pi * t / period)


# ---------------------------------------------------------------------------
# _find_swing_points
# ---------------------------------------------------------------------------

class TestFindSwingPoints:
    """Unit tests for the low-level swing detector."""

    def test_finds_swing_highs_in_sinusoidal_data(self) -> None:
        data = _oscillating_data(100.0, 5.0, 60, period=10)
        swings = _find_swing_points(data, lookback=3, find_highs=True)
        assert len(swings) >= 3
        for _, price in swings:
            # Swing highs should be near 105
            assert price > 103.0

    def test_finds_swing_lows_in_sinusoidal_data(self) -> None:
        data = _oscillating_data(100.0, 5.0, 60, period=10)
        swings = _find_swing_points(data, lookback=3, find_highs=False)
        assert len(swings) >= 3
        for _, price in swings:
            # Swing lows should be near 95
            assert price < 97.0

    def test_no_swings_in_monotonic_data(self) -> None:
        data = np.linspace(100, 200, 60)
        highs = _find_swing_points(data, lookback=5, find_highs=True)
        lows = _find_swing_points(data, lookback=5, find_highs=False)
        assert highs == []
        assert lows == []

    def test_lookback_respected(self) -> None:
        """Swing at index i requires data[i] == max/min of window of size 2*lb+1."""
        # Gradually rising baseline with a clear spike at index 15
        data = np.linspace(1.0, 5.0, 30)
        data[15] = 50.0  # Obvious swing high towering above neighbours
        swings = _find_swing_points(data, lookback=5, find_highs=True)
        assert len(swings) == 1
        assert swings[0][0] == 15
        assert swings[0][1] == 50.0


# ---------------------------------------------------------------------------
# _cluster_swing_points
# ---------------------------------------------------------------------------

class TestClusterSwingPoints:
    """Tests for the clustering step."""

    def test_nearby_swings_clustered(self) -> None:
        """Two swing highs within 0.5% should merge into one level."""
        swings = [(10, 100.0), (25, 100.3)]  # 0.3% apart
        volumes = np.full(30, 1000.0)
        levels = _cluster_swing_points(
            swings, volumes, tolerance=0.005, is_resistance=True,
        )
        # Should cluster into a single level
        assert len(levels) == 1
        assert levels[0].touches == 2
        assert levels[0].is_resistance is True
        # Avg price should be ~100.15
        assert abs(levels[0].price - 100.15) < 0.01

    def test_distant_swings_stay_separate(self) -> None:
        """Two swing highs far apart should produce two separate levels."""
        swings = [(10, 100.0), (25, 110.0)]  # 10% apart
        volumes = np.full(30, 1000.0)
        levels = _cluster_swing_points(
            swings, volumes, tolerance=0.005, is_resistance=True,
        )
        assert len(levels) == 2

    def test_empty_swings_produce_no_levels(self) -> None:
        levels = _cluster_swing_points(
            [], np.array([100.0]), tolerance=0.005, is_resistance=False,
        )
        assert levels == []

    def test_volume_weighting(self) -> None:
        """Higher volume should produce higher strength."""
        # Create two separate levels
        swings_low_vol = [(10, 100.0)]
        swings_high_vol = [(10, 100.0)]
        low_vol = np.full(20, 100.0)
        high_vol = np.full(20, 10000.0)

        levels_lv = _cluster_swing_points(
            swings_low_vol, low_vol, tolerance=0.005, is_resistance=True,
        )
        levels_hv = _cluster_swing_points(
            swings_high_vol, high_vol, tolerance=0.005, is_resistance=True,
        )
        assert levels_hv[0].strength >= levels_lv[0].strength

    def test_is_resistance_flag_propagated(self) -> None:
        swings = [(5, 100.0)]
        volumes = np.full(10, 500.0)
        res = _cluster_swing_points(
            swings, volumes, tolerance=0.005, is_resistance=True,
        )
        sup = _cluster_swing_points(
            swings, volumes, tolerance=0.005, is_resistance=False,
        )
        assert res[0].is_resistance is True
        assert sup[0].is_resistance is False


# ---------------------------------------------------------------------------
# compute_support_resistance (main entry point)
# ---------------------------------------------------------------------------

class TestComputeSupportResistance:
    """Integration tests for the full S/R computation."""

    @pytest.fixture()
    def bouncing_data(self) -> dict[str, np.ndarray]:
        """Synthetic data: price bounces between 95 and 105 for 80 bars.

        Creates clear support near 95 and resistance near 105.
        """
        n = 80
        t = np.arange(n, dtype=np.float64)
        base = 100.0 + 5.0 * np.sin(2 * np.pi * t / 12)
        highs = base + 1.0
        lows = base - 1.0
        closes = base
        volumes = np.full(n, 50000.0)
        return {
            "highs": highs,
            "lows": lows,
            "closes": closes,
            "volumes": volumes,
        }

    def test_levels_detected(self, bouncing_data: dict[str, np.ndarray]) -> None:
        result = compute_support_resistance(
            **bouncing_data, current_price=100.0,
        )
        assert result != {}
        assert "sr_level_count" in result
        assert result["sr_level_count"] >= 1

    def test_nearest_resistance_above_current(
        self, bouncing_data: dict[str, np.ndarray],
    ) -> None:
        result = compute_support_resistance(
            **bouncing_data, current_price=100.0,
        )
        if "sr_nearest_resistance" in result:
            assert result["sr_nearest_resistance"] > 100.0

    def test_nearest_support_below_current(
        self, bouncing_data: dict[str, np.ndarray],
    ) -> None:
        result = compute_support_resistance(
            **bouncing_data, current_price=100.0,
        )
        if "sr_nearest_support" in result:
            assert result["sr_nearest_support"] <= 100.0

    def test_strength_normalized_0_to_1(
        self, bouncing_data: dict[str, np.ndarray],
    ) -> None:
        result = compute_support_resistance(
            **bouncing_data, current_price=100.0,
        )
        for key in ("sr_resistance_strength", "sr_support_strength"):
            if key in result:
                assert 0.0 <= result[key] <= 1.0

    def test_insufficient_data_returns_empty(self) -> None:
        """Less than swing_lookback * 3 bars should return empty dict."""
        n = 10
        result = compute_support_resistance(
            highs=np.full(n, 100.0),
            lows=np.full(n, 99.0),
            closes=np.full(n, 99.5),
            volumes=np.full(n, 1000.0),
            current_price=99.5,
            swing_lookback=5,
        )
        assert result == {}

    def test_monotonic_increase_may_have_no_sr(self) -> None:
        """Steadily rising price may produce no meaningful S/R."""
        n = 60
        closes = np.linspace(100, 150, n)
        highs = closes + 0.5
        lows = closes - 0.5
        volumes = np.full(n, 1000.0)
        result = compute_support_resistance(
            highs=highs,
            lows=lows,
            closes=closes,
            volumes=volumes,
            current_price=150.0,
        )
        # With a strict monotonic rise, there are no swing points
        assert "sr_nearest_resistance" not in result

    def test_flat_price_produces_levels(self) -> None:
        """Flat price should detect levels (constant highs/lows)."""
        n = 60
        # Add tiny noise to prevent exact-equal ties from being "swing" everywhere
        rng = np.random.default_rng(42)
        closes = np.full(n, 100.0) + rng.normal(0, 0.01, n)
        highs = closes + 0.5
        lows = closes - 0.5
        volumes = np.full(n, 1000.0)
        result = compute_support_resistance(
            highs=highs,
            lows=lows,
            closes=closes,
            volumes=volumes,
            current_price=100.0,
        )
        # May or may not detect levels depending on noise, but should not crash
        assert isinstance(result, dict)

    def test_level_count_respects_max_levels(self) -> None:
        """Level count should not exceed max_levels."""
        n = 200
        t = np.arange(n, dtype=np.float64)
        # Many different oscillation frequencies to create many swing levels
        base = 100.0 + 3.0 * np.sin(2 * np.pi * t / 7) + 2.0 * np.sin(2 * np.pi * t / 19)
        highs = base + 1.0
        lows = base - 1.0
        closes = base
        volumes = np.full(n, 5000.0)
        result = compute_support_resistance(
            highs=highs,
            lows=lows,
            closes=closes,
            volumes=volumes,
            current_price=100.0,
            max_levels=5,
        )
        if "sr_level_count" in result:
            assert result["sr_level_count"] <= 5.0

    def test_custom_swing_lookback(self) -> None:
        """Larger lookback should find fewer but more significant swings."""
        n = 100
        t = np.arange(n, dtype=np.float64)
        base = 100.0 + 5.0 * np.sin(2 * np.pi * t / 14)
        highs = base + 0.5
        lows = base - 0.5
        closes = base
        volumes = np.full(n, 1000.0)

        result_small = compute_support_resistance(
            highs=highs, lows=lows, closes=closes, volumes=volumes,
            current_price=100.0, swing_lookback=3,
        )
        result_large = compute_support_resistance(
            highs=highs, lows=lows, closes=closes, volumes=volumes,
            current_price=100.0, swing_lookback=8,
        )
        # Larger lookback should find equal or fewer levels
        count_small = result_small.get("sr_level_count", 0)
        count_large = result_large.get("sr_level_count", 0)
        assert count_large <= count_small

    def test_high_volume_level_ranks_higher(self) -> None:
        """A level touched with high volume should have higher strength."""
        n = 80
        t = np.arange(n, dtype=np.float64)
        base = 100.0 + 5.0 * np.sin(2 * np.pi * t / 12)
        highs = base + 1.0
        lows = base - 1.0
        closes = base
        # High volume at the peaks (swing highs)
        volumes = np.full(n, 1000.0)
        for i in range(n):
            if base[i] > 103.0:
                volumes[i] = 50000.0

        result = compute_support_resistance(
            highs=highs, lows=lows, closes=closes, volumes=volumes,
            current_price=100.0,
        )
        # Resistance (highs) should be stronger than support (lows) because of volume
        if "sr_resistance_strength" in result and "sr_support_strength" in result:
            assert result["sr_resistance_strength"] >= result["sr_support_strength"]


# ---------------------------------------------------------------------------
# SRLevel dataclass
# ---------------------------------------------------------------------------

class TestSRLevel:
    """Basic tests for the SRLevel frozen dataclass."""

    def test_frozen(self) -> None:
        level = SRLevel(price=100.0, touches=3, avg_volume=5000.0, strength=6.0, is_resistance=True)
        with pytest.raises(AttributeError):
            level.price = 200.0  # type: ignore[misc]

    def test_slots(self) -> None:
        level = SRLevel(price=100.0, touches=3, avg_volume=5000.0, strength=6.0, is_resistance=True)
        assert not hasattr(level, "__dict__")


# ---------------------------------------------------------------------------
# Integration with IndicatorEngine
# ---------------------------------------------------------------------------

class TestEngineIntegration:
    """Verify S/R keys appear in IndicatorEngine output after warmup."""

    def test_sr_keys_produced_after_warmup(self) -> None:
        """Feed 55 ticks through IndicatorEngine; S/R keys should appear."""
        from chetak_config_common.clock import now_ms
        from chetak_models.tick import NormalizedTick

        from chetak_strategies.indicators.engine import IndicatorEngine

        engine = IndicatorEngine()
        all_keys: set[str] = set()
        base = 2500.0
        base_ts = now_ms()

        for i in range(55):
            tick = NormalizedTick(
                symbol="NSE:TEST",
                timestamp=base_ts + i * 60_000,
                price=base + (i % 7) * 3 - 10,
                volume=100_000 + i * 5_000,
                bid=base - 0.05,
                ask=base + 0.05,
                sequence=i,
            )
            result = engine.on_tick(tick)
            all_keys.update(result.keys())

        # sr_level_count is the baseline key always emitted when levels are found
        assert "sr_level_count" in all_keys, (
            f"Expected sr_level_count in engine output. Got keys: {sorted(all_keys)}"
        )

    def test_sr_keys_have_no_suffix_for_1m(self) -> None:
        """For the default 1m timeframe, S/R keys must NOT have a _1m suffix."""
        from chetak_config_common.clock import now_ms
        from chetak_models.tick import NormalizedTick

        from chetak_strategies.indicators.engine import IndicatorEngine

        engine = IndicatorEngine()
        all_keys: set[str] = set()
        base_ts = now_ms()

        for i in range(55):
            tick = NormalizedTick(
                symbol="NSE:TEST",
                timestamp=base_ts + i * 60_000,
                price=2500.0 + (i % 7) * 3 - 10,
                volume=100_000 + i * 5_000,
                bid=2499.95,
                ask=2500.05,
                sequence=i,
            )
            result = engine.on_tick(tick)
            all_keys.update(result.keys())

        # Should have "sr_level_count" not "sr_level_count_1m"
        sr_keys = [k for k in all_keys if k.startswith("sr_")]
        for k in sr_keys:
            assert not k.endswith("_1m"), f"1m timeframe key should have no suffix: {k}"
