"""Tests for the Supertrend indicator."""
from __future__ import annotations

import pytest

from chetak_strategies.indicators.supertrend import Supertrend


class TestSupertrendInit:
    """Test Supertrend initialization."""

    def test_default_params(self) -> None:
        st = Supertrend()
        assert st.period == 10
        assert st.multiplier == 3.0
        assert st._initialized is False
        assert st._trend == 1

    def test_custom_params(self) -> None:
        st = Supertrend(period=7, multiplier=2.5)
        assert st.period == 7
        assert st.multiplier == 2.5


class TestSupertrendFirstUpdate:
    """Test first candle initialization."""

    def test_first_update_bullish(self) -> None:
        """When close > hl2, first update should set bullish trend."""
        st = Supertrend(period=10, multiplier=2.0)
        # hl2 = (110 + 90) / 2 = 100, close=105 > 100 => bullish
        result = st.update(high=110.0, low=90.0, close=105.0, atr=5.0)

        assert st._initialized is True
        assert result["trend"] == 1.0  # bullish
        assert result["upper_band"] == 110.0  # 100 + 2*5
        assert result["lower_band"] == 90.0   # 100 - 2*5

    def test_first_update_bearish(self) -> None:
        """When close < hl2, first update should set bearish trend."""
        st = Supertrend(period=10, multiplier=2.0)
        # hl2 = (110 + 90) / 2 = 100, close=95 < 100 => bearish
        result = st.update(high=110.0, low=90.0, close=95.0, atr=5.0)

        assert st._initialized is True
        assert result["trend"] == -1.0  # bearish


class TestSupertrendUptrend:
    """Test bullish trend detection and continuation."""

    def test_uptrend_continuation(self) -> None:
        """Price staying above lower band keeps bullish trend."""
        st = Supertrend(period=10, multiplier=2.0)
        # Init bullish: hl2=100, close=105
        st.update(high=110.0, low=90.0, close=105.0, atr=5.0)

        # Price rises further, trend stays bullish
        result = st.update(high=115.0, low=95.0, close=112.0, atr=5.0)
        assert result["trend"] == 1.0

    def test_uptrend_multiple_candles(self) -> None:
        """Sustained uptrend across multiple candles."""
        st = Supertrend(period=10, multiplier=2.0)
        st.update(high=110.0, low=90.0, close=105.0, atr=5.0)

        prices = [108, 112, 115, 118, 120]
        for p in prices:
            result = st.update(high=p + 5, low=p - 5, close=float(p), atr=5.0)
            assert result["trend"] == 1.0, f"Expected bullish at close={p}"


class TestSupertrendDowntrend:
    """Test bearish trend detection and continuation."""

    def test_downtrend_continuation(self) -> None:
        """Price staying below upper band keeps bearish trend."""
        st = Supertrend(period=10, multiplier=2.0)
        # Init bearish: hl2=100, close=95
        st.update(high=110.0, low=90.0, close=95.0, atr=5.0)

        # Price drops further, trend stays bearish
        result = st.update(high=100.0, low=80.0, close=85.0, atr=5.0)
        assert result["trend"] == -1.0

    def test_downtrend_multiple_candles(self) -> None:
        """Sustained downtrend across multiple candles."""
        st = Supertrend(period=10, multiplier=2.0)
        st.update(high=110.0, low=90.0, close=95.0, atr=5.0)

        prices = [92, 88, 85, 82, 80]
        for p in prices:
            result = st.update(high=p + 5, low=p - 5, close=float(p), atr=5.0)
            assert result["trend"] == -1.0, f"Expected bearish at close={p}"


class TestSupertrendFlip:
    """Test trend flip transitions."""

    def test_flip_bull_to_bear(self) -> None:
        """Trend flips from bullish to bearish when price drops below lower band."""
        st = Supertrend(period=10, multiplier=2.0)
        # Start bullish
        st.update(high=110.0, low=90.0, close=105.0, atr=5.0)

        # Continue bullish with rising lower band
        st.update(high=115.0, low=95.0, close=110.0, atr=5.0)

        # Crash below lower band => flip to bearish
        result = st.update(high=95.0, low=75.0, close=78.0, atr=10.0)
        assert result["trend"] == -1.0

    def test_flip_bear_to_bull(self) -> None:
        """Trend flips from bearish to bullish when price rises above upper band."""
        st = Supertrend(period=10, multiplier=2.0)
        # Start bearish
        st.update(high=110.0, low=90.0, close=95.0, atr=5.0)

        # Continue bearish
        st.update(high=100.0, low=80.0, close=85.0, atr=5.0)

        # Surge above upper band => flip to bullish
        result = st.update(high=120.0, low=100.0, close=118.0, atr=5.0)
        assert result["trend"] == 1.0


class TestSupertrendBandRatcheting:
    """Test that bands ratchet correctly (lower only up, upper only down)."""

    def test_lower_band_ratchets_up(self) -> None:
        """Lower band should only increase in uptrend (never decrease)."""
        st = Supertrend(period=10, multiplier=2.0)
        # Init bullish
        r1 = st.update(high=110.0, low=90.0, close=105.0, atr=5.0)
        first_lower = r1["lower_band"]

        # Next candle with higher prices => lower band should increase
        r2 = st.update(high=120.0, low=100.0, close=115.0, atr=5.0)
        assert r2["lower_band"] >= first_lower

    def test_upper_band_ratchets_down(self) -> None:
        """Upper band should only decrease in downtrend (never increase)."""
        st = Supertrend(period=10, multiplier=2.0)
        # Init bearish
        r1 = st.update(high=110.0, low=90.0, close=95.0, atr=5.0)
        first_upper = r1["upper_band"]

        # Next candle with lower prices => upper band should decrease
        r2 = st.update(high=100.0, low=80.0, close=85.0, atr=5.0)
        assert r2["upper_band"] <= first_upper


class TestSupertrendReset:
    """Test reset functionality."""

    def test_reset_clears_state(self) -> None:
        st = Supertrend(period=10, multiplier=2.0)
        st.update(high=110.0, low=90.0, close=105.0, atr=5.0)
        assert st._initialized is True

        st.reset()
        assert st._initialized is False
        assert st._prev_upper == 0.0
        assert st._prev_lower == 0.0
        assert st._prev_close == 0.0
        assert st._prev_supertrend == 0.0
        assert st._trend == 1

    def test_reset_allows_reinit(self) -> None:
        """After reset, the next update acts as first update again."""
        st = Supertrend(period=10, multiplier=2.0)
        st.update(high=110.0, low=90.0, close=105.0, atr=5.0)
        st.update(high=115.0, low=95.0, close=110.0, atr=5.0)

        st.reset()
        result = st.update(high=50.0, low=30.0, close=35.0, atr=5.0)
        # hl2 = 40, close=35 < 40 => bearish
        assert result["trend"] == -1.0


class TestSupertrendReturnValues:
    """Test return dict structure."""

    def test_return_keys(self) -> None:
        st = Supertrend()
        result = st.update(high=110.0, low=90.0, close=105.0, atr=5.0)
        assert "supertrend" in result
        assert "upper_band" in result
        assert "lower_band" in result
        assert "trend" in result

    def test_return_types(self) -> None:
        st = Supertrend()
        result = st.update(high=110.0, low=90.0, close=105.0, atr=5.0)
        assert isinstance(result["supertrend"], float)
        assert isinstance(result["upper_band"], float)
        assert isinstance(result["lower_band"], float)
        assert isinstance(result["trend"], float)
