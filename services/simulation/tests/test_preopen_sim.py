"""Tests for pre-open auction simulation."""
from __future__ import annotations

import pytest

from src.backtesting.preopen_sim import PreOpenSimulator


class TestPreOpenSimulatorGapUp:
    """Gap-up scenario: open > prev_close."""

    def test_gap_up_percentage(self) -> None:
        """Gap-up of 2% should return correct gap percentage."""
        sim = PreOpenSimulator()
        gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=1020.0)
        assert gap_pct == pytest.approx(2.0, abs=0.01)

    def test_gap_up_large_slippage_multiplier(self) -> None:
        """Gap > 1% should have 2.0x slippage multiplier."""
        sim = PreOpenSimulator()
        _gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=1020.0)
        assert slippage_mult == 2.0

    def test_gap_up_moderate_slippage_multiplier(self) -> None:
        """Gap between 0.5% and 1% should have 1.5x slippage multiplier."""
        sim = PreOpenSimulator()
        _gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=1007.0)
        assert slippage_mult == 1.5

    def test_gap_up_small_slippage_multiplier(self) -> None:
        """Gap < 0.5% should have 1.0x slippage multiplier."""
        sim = PreOpenSimulator()
        _gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=1003.0)
        assert slippage_mult == 1.0

    def test_adjust_candle_gap_up(self) -> None:
        """First candle of day with gap-up should have adjusted OHLCV."""
        sim = PreOpenSimulator()
        candle = {
            "symbol": "NSE:RELIANCE-EQ",
            "timestamp": 1700000000000,
            "open": 1020.0,
            "high": 1030.0,
            "low": 1010.0,
            "close": 1025.0,
            "volume": 50000,
        }
        adjusted = sim.adjust_candle_for_preopen(candle, prev_close=1000.0)

        # Gap is 2% (> 1%), so slippage_multiplier = 2.0
        # Original spread = high - low = 20
        # Adjusted spread = 20 * 2.0 = 40
        # Midpoint = (1030 + 1010) / 2 = 1020
        # New high = 1020 + 40/2 = 1040
        # New low = 1020 - 40/2 = 1000
        assert adjusted["high"] == pytest.approx(1040.0, abs=0.01)
        assert adjusted["low"] == pytest.approx(1000.0, abs=0.01)
        # Open and close unchanged
        assert adjusted["open"] == candle["open"]
        assert adjusted["close"] == candle["close"]
        # Symbol and timestamp preserved
        assert adjusted["symbol"] == candle["symbol"]
        assert adjusted["timestamp"] == candle["timestamp"]
        assert adjusted["volume"] == candle["volume"]


class TestPreOpenSimulatorGapDown:
    """Gap-down scenario: open < prev_close."""

    def test_gap_down_percentage(self) -> None:
        """Gap-down of 3% should return negative gap percentage."""
        sim = PreOpenSimulator()
        gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=970.0)
        assert gap_pct == pytest.approx(-3.0, abs=0.01)

    def test_gap_down_large_slippage_multiplier(self) -> None:
        """Absolute gap > 1% should have 2.0x slippage multiplier."""
        sim = PreOpenSimulator()
        _gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=970.0)
        assert slippage_mult == 2.0

    def test_gap_down_moderate_slippage_multiplier(self) -> None:
        """Absolute gap between 0.5% and 1% should have 1.5x multiplier."""
        sim = PreOpenSimulator()
        _gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=993.0)
        assert slippage_mult == 1.5

    def test_gap_down_small_slippage_multiplier(self) -> None:
        """Absolute gap < 0.5% should have 1.0x multiplier."""
        sim = PreOpenSimulator()
        _gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=998.0)
        assert slippage_mult == 1.0

    def test_adjust_candle_gap_down(self) -> None:
        """First candle of day with gap-down should have adjusted OHLCV."""
        sim = PreOpenSimulator()
        candle = {
            "symbol": "NSE:TCS-EQ",
            "timestamp": 1700100000000,
            "open": 970.0,
            "high": 980.0,
            "low": 965.0,
            "close": 975.0,
            "volume": 30000,
        }
        adjusted = sim.adjust_candle_for_preopen(candle, prev_close=1000.0)

        # Gap is -3% (abs > 1%), so slippage_multiplier = 2.0
        # Original spread = 980 - 965 = 15
        # Adjusted spread = 15 * 2.0 = 30
        # Midpoint = (980 + 965) / 2 = 972.5
        # New high = 972.5 + 30/2 = 987.5
        # New low = 972.5 - 30/2 = 957.5
        assert adjusted["high"] == pytest.approx(987.5, abs=0.01)
        assert adjusted["low"] == pytest.approx(957.5, abs=0.01)
        assert adjusted["open"] == candle["open"]
        assert adjusted["close"] == candle["close"]


class TestPreOpenSimulatorEdgeCases:
    """Edge cases for pre-open simulation."""

    def test_no_gap_returns_unity_multiplier(self) -> None:
        """Zero gap should return 1.0x multiplier."""
        sim = PreOpenSimulator()
        gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=1000.0)
        assert gap_pct == pytest.approx(0.0, abs=0.001)
        assert slippage_mult == 1.0

    def test_exactly_one_percent_gap(self) -> None:
        """Gap of exactly 1% should trigger 2.0x multiplier (> 1% threshold)."""
        sim = PreOpenSimulator()
        # 1% gap exactly -- boundary: > 1% means 1.0% is NOT > 1%, so 1.5x
        _gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=1010.0)
        assert slippage_mult == 1.5  # 1.0% is > 0.5% but not > 1.0%

    def test_exactly_half_percent_gap(self) -> None:
        """Gap of exactly 0.5% -- boundary: > 0.5% means 0.5% is NOT > 0.5%."""
        sim = PreOpenSimulator()
        _gap_pct, slippage_mult = sim.simulate_gap(prev_close=1000.0, open_price=1005.0)
        assert slippage_mult == 1.0  # 0.5% is not > 0.5%

    def test_prev_close_zero_returns_zero_gap(self) -> None:
        """prev_close = 0 should not cause division by zero."""
        sim = PreOpenSimulator()
        gap_pct, slippage_mult = sim.simulate_gap(prev_close=0.0, open_price=100.0)
        assert gap_pct == 0.0
        assert slippage_mult == 1.0

    def test_adjust_candle_no_gap_preserves_candle(self) -> None:
        """When there is no gap, candle should be unchanged."""
        sim = PreOpenSimulator()
        candle = {
            "symbol": "NSE:INFY-EQ",
            "timestamp": 1700200000000,
            "open": 1500.0,
            "high": 1510.0,
            "low": 1490.0,
            "close": 1505.0,
            "volume": 20000,
        }
        adjusted = sim.adjust_candle_for_preopen(candle, prev_close=1500.0)
        assert adjusted["high"] == candle["high"]
        assert adjusted["low"] == candle["low"]
        assert adjusted["open"] == candle["open"]
        assert adjusted["close"] == candle["close"]

    def test_adjust_candle_does_not_mutate_original(self) -> None:
        """adjust_candle_for_preopen must return a new dict, not mutate input."""
        sim = PreOpenSimulator()
        candle = {
            "symbol": "NSE:RELIANCE-EQ",
            "timestamp": 1700000000000,
            "open": 1020.0,
            "high": 1030.0,
            "low": 1010.0,
            "close": 1025.0,
            "volume": 50000,
        }
        original_high = candle["high"]
        original_low = candle["low"]
        _adjusted = sim.adjust_candle_for_preopen(candle, prev_close=1000.0)
        # Original candle must be unchanged
        assert candle["high"] == original_high
        assert candle["low"] == original_low
