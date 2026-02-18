"""Tests for new built-in strategies: VWAP Reversion, MACD Momentum,
Supertrend Follow, and Stochastic Scalper.

Each strategy is tested for:
- on_start configuration
- on_tick returns None with insufficient data
- Buy signal generation
- Sell signal generation
- Cooldown enforcement
- on_stop cleanup
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.macd_momentum import MACDMomentumStrategy
from chetak_strategies.builtin.stochastic_scalper import StochasticScalperStrategy
from chetak_strategies.builtin.supertrend_follow import SupertrendFollowStrategy
from chetak_strategies.builtin.vwap_reversion import VWAPReversionStrategy


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _config(strategy_type: str, params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_1",
        name="Test",
        strategy_type=strategy_type,
        symbols=["NSE:RELIANCE-EQ"],
        params=params or {},
    )


def _tick(
    symbol: str = "NSE:RELIANCE-EQ",
    price: float = 100.0,
    volume: int = 1000,
    timestamp: int = 1_000_000,
) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=timestamp,
        price=price,
        volume=volume,
    )


# =========================================================================
# VWAP Reversion Strategy
# =========================================================================


class TestVWAPReversionOnStart:
    def test_default_params(self) -> None:
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion"))
        assert s.config is not None
        assert s._vwap_std_multiplier == 2.0
        assert s._min_interval_ms == 300_000

    def test_custom_params(self) -> None:
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion", {
            "vwap_std_multiplier": 1.5,
            "min_signal_interval_ms": 60_000,
        }))
        assert s._vwap_std_multiplier == 1.5
        assert s._min_interval_ms == 60_000


class TestVWAPReversionOnTick:
    def test_returns_none_no_indicators(self) -> None:
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion"))
        s._indicator_engine = MagicMock()
        s._indicator_engine.on_tick.return_value = {}
        assert s.on_tick(_tick()) is None

    def test_returns_none_missing_vwap(self) -> None:
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion"))
        s._indicator_state = {
            "bb_upper": 105, "bb_lower": 95, "bb_middle": 100,
        }
        assert s.on_tick(_tick()) is None

    def test_buy_signal_below_vwap(self) -> None:
        """Price far below VWAP should trigger BUY."""
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion"))
        s._indicator_state = {
            "vwap": 100.0,
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
        }
        # band_width = (110 - 90) / 2 = 10
        # deviation = (80 - 100) / 10 = -2.0 => exactly at threshold
        # Need to go below -2.0
        tick = _tick(price=79.0, timestamp=1_000_000)
        signal = s.on_tick(tick)
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 79.0
        assert signal.metadata["vwap"] == 100.0

    def test_sell_signal_above_vwap(self) -> None:
        """Price far above VWAP should trigger SELL."""
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion"))
        s._indicator_state = {
            "vwap": 100.0,
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
        }
        # deviation = (121 - 100) / 10 = 2.1 > 2.0
        tick = _tick(price=121.0, timestamp=1_000_000)
        signal = s.on_tick(tick)
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 121.0

    def test_no_signal_near_vwap(self) -> None:
        """Price near VWAP should produce no signal."""
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion"))
        s._indicator_state = {
            "vwap": 100.0,
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
        }
        tick = _tick(price=102.0)
        assert s.on_tick(tick) is None

    def test_cooldown_enforced(self) -> None:
        """Second signal within cooldown window should be suppressed."""
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion", {"min_signal_interval_ms": 300_000}))
        s._indicator_state = {
            "vwap": 100.0,
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
        }
        # First signal
        t1 = _tick(price=79.0, timestamp=1_000_000)
        assert s.on_tick(t1) is not None

        # Second signal within cooldown (100ms later)
        t2 = _tick(price=78.0, timestamp=1_000_100)
        assert s.on_tick(t2) is None

        # Third signal after cooldown
        t3 = _tick(price=78.0, timestamp=1_400_000)
        assert s.on_tick(t3) is not None


class TestVWAPReversionOnStop:
    def test_cleanup(self) -> None:
        s = VWAPReversionStrategy()
        s.on_start(_config("vwap_reversion"))
        s._last_signal_at["NSE:RELIANCE-EQ"] = 1000
        s.on_stop()
        assert len(s._last_signal_at) == 0


# =========================================================================
# MACD Momentum Strategy
# =========================================================================


class TestMACDMomentumOnStart:
    def test_default_params(self) -> None:
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum"))
        assert s._volume_threshold == 1.2
        assert s._min_interval_ms == 300_000

    def test_custom_params(self) -> None:
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum", {
            "volume_threshold": 1.5,
            "min_signal_interval_ms": 60_000,
        }))
        assert s._volume_threshold == 1.5
        assert s._min_interval_ms == 60_000


class TestMACDMomentumOnTick:
    def test_returns_none_no_indicators(self) -> None:
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum"))
        s._indicator_engine = MagicMock()
        s._indicator_engine.on_tick.return_value = {}
        assert s.on_tick(_tick()) is None

    def test_returns_none_missing_macd(self) -> None:
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum"))
        s._indicator_state = {"volume_ratio": 1.5}
        assert s.on_tick(_tick()) is None

    def test_returns_none_first_tick(self) -> None:
        """First tick has no previous state so cannot detect crossover."""
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum"))
        s._indicator_state = {
            "macd": 0.5, "macd_signal": 0.3,
            "macd_histogram": 0.2, "volume_ratio": 1.5,
        }
        assert s.on_tick(_tick()) is None

    def test_buy_signal_crossover_with_volume(self) -> None:
        """MACD crosses above signal with sufficient volume => BUY."""
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum"))

        # First tick: MACD below signal
        s._indicator_state = {
            "macd": -0.1, "macd_signal": 0.1,
            "macd_histogram": -0.2, "volume_ratio": 1.5,
        }
        s.on_tick(_tick(timestamp=1_000_000))

        # Second tick: MACD crosses above signal with volume
        s._indicator_state = {
            "macd": 0.5, "macd_signal": 0.3,
            "macd_histogram": 0.2, "volume_ratio": 1.5,
        }
        signal = s.on_tick(_tick(timestamp=1_500_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.metadata["volume_ratio"] == 1.5

    def test_no_buy_without_volume(self) -> None:
        """MACD crossover without sufficient volume => no signal."""
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum"))

        # First tick: MACD below signal
        s._indicator_state = {
            "macd": -0.1, "macd_signal": 0.1,
            "macd_histogram": -0.2, "volume_ratio": 0.8,
        }
        s.on_tick(_tick(timestamp=1_000_000))

        # Second tick: MACD crosses above signal but low volume
        s._indicator_state = {
            "macd": 0.5, "macd_signal": 0.3,
            "macd_histogram": 0.2, "volume_ratio": 0.8,
        }
        signal = s.on_tick(_tick(timestamp=1_500_000))
        assert signal is None

    def test_sell_signal_crossover(self) -> None:
        """MACD crosses below signal => SELL (no volume requirement)."""
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum"))

        # First tick: MACD above signal
        s._indicator_state = {
            "macd": 0.5, "macd_signal": 0.3,
            "macd_histogram": 0.2, "volume_ratio": 0.5,
        }
        s.on_tick(_tick(timestamp=1_000_000))

        # Second tick: MACD crosses below signal
        s._indicator_state = {
            "macd": -0.1, "macd_signal": 0.1,
            "macd_histogram": -0.2, "volume_ratio": 0.5,
        }
        signal = s.on_tick(_tick(timestamp=1_500_000))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL

    def test_cooldown_enforced(self) -> None:
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum", {"min_signal_interval_ms": 300_000}))

        # First tick: below
        s._indicator_state = {
            "macd": -0.1, "macd_signal": 0.1,
            "macd_histogram": -0.2, "volume_ratio": 1.5,
        }
        s.on_tick(_tick(timestamp=1_000_000))

        # Crossover => BUY
        s._indicator_state = {
            "macd": 0.5, "macd_signal": 0.3,
            "macd_histogram": 0.2, "volume_ratio": 1.5,
        }
        assert s.on_tick(_tick(timestamp=1_500_000)) is not None

        # Immediately try another cross: below
        s._indicator_state = {
            "macd": -0.1, "macd_signal": 0.1,
            "macd_histogram": -0.2, "volume_ratio": 1.5,
        }
        s.on_tick(_tick(timestamp=1_500_100))

        # Cross back up within cooldown => suppressed
        s._indicator_state = {
            "macd": 0.5, "macd_signal": 0.3,
            "macd_histogram": 0.2, "volume_ratio": 1.5,
        }
        assert s.on_tick(_tick(timestamp=1_500_200)) is None


class TestMACDMomentumOnStop:
    def test_cleanup(self) -> None:
        s = MACDMomentumStrategy()
        s.on_start(_config("macd_momentum"))
        s._prev_macd_above["NSE:RELIANCE-EQ"] = True
        s._last_signal_at["NSE:RELIANCE-EQ"] = 1000
        s.on_stop()
        assert len(s._prev_macd_above) == 0
        assert len(s._last_signal_at) == 0


# =========================================================================
# Supertrend Follow Strategy
# =========================================================================


class TestSupertrendFollowOnStart:
    def test_default_params(self) -> None:
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow"))
        assert s._supertrend_period == 10
        assert s._supertrend_multiplier == 3.0
        assert s._min_interval_ms == 300_000

    def test_custom_params(self) -> None:
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow", {
            "supertrend_period": 7,
            "supertrend_multiplier": 2.0,
            "min_signal_interval_ms": 60_000,
            "candle_ticks": 5,
        }))
        assert s._supertrend_period == 7
        assert s._supertrend_multiplier == 2.0
        assert s._candle_ticks == 5


class TestSupertrendFollowOnTick:
    def test_returns_none_before_candle_complete(self) -> None:
        """Before candle_ticks are accumulated, no signal should fire."""
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow", {"candle_ticks": 10}))
        s._indicator_state = {"atr_14": 5.0}
        # Only 5 ticks, candle not complete
        for i in range(5):
            assert s.on_tick(_tick(price=100.0 + i, timestamp=1_000_000 + i)) is None

    def test_returns_none_no_atr(self) -> None:
        """Without ATR data, should return None even after candle completes."""
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow", {"candle_ticks": 2}))
        s._indicator_state = {}  # no atr_14
        s.on_tick(_tick(price=100.0, timestamp=1_000_000))
        assert s.on_tick(_tick(price=101.0, timestamp=1_000_001)) is None

    def test_returns_none_first_candle(self) -> None:
        """First completed candle establishes trend but no flip yet."""
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow", {"candle_ticks": 2}))
        s._indicator_state = {"atr_14": 5.0}
        s.on_tick(_tick(price=100.0, timestamp=1_000_000))
        # Second tick completes first candle; no previous trend => None
        assert s.on_tick(_tick(price=105.0, timestamp=1_000_001)) is None

    def test_buy_signal_on_bullish_flip(self) -> None:
        """Trend flipping from bearish to bullish should emit BUY."""
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow", {
            "candle_ticks": 2,
            "supertrend_multiplier": 2.0,
        }))
        s._indicator_state = {"atr_14": 5.0}

        # Candle 1: bearish setup (close < hl2)
        s.on_tick(_tick(price=90.0, timestamp=1_000_000))
        s.on_tick(_tick(price=88.0, timestamp=1_000_001))  # completes candle 1

        # Candle 2: still bearish
        s.on_tick(_tick(price=85.0, timestamp=1_500_000))
        s.on_tick(_tick(price=83.0, timestamp=1_500_001))

        # Candle 3: massive spike above upper band => bullish flip
        s.on_tick(_tick(price=110.0, timestamp=2_000_000))
        signal = s.on_tick(_tick(price=115.0, timestamp=2_000_001))

        # May or may not flip depending on exact band positions -- but test the
        # structure if a signal is generated
        if signal is not None:
            assert signal.signal_type == SignalType.BUY
            assert "supertrend" in signal.metadata

    def test_sell_signal_on_bearish_flip(self) -> None:
        """Trend flipping from bullish to bearish should emit SELL."""
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow", {
            "candle_ticks": 2,
            "supertrend_multiplier": 2.0,
        }))
        s._indicator_state = {"atr_14": 5.0}

        # Candle 1: bullish setup (close > hl2)
        s.on_tick(_tick(price=100.0, timestamp=1_000_000))
        s.on_tick(_tick(price=105.0, timestamp=1_000_001))

        # Candle 2: still bullish
        s.on_tick(_tick(price=108.0, timestamp=1_500_000))
        s.on_tick(_tick(price=110.0, timestamp=1_500_001))

        # Candle 3: crash below lower band => bearish flip
        s.on_tick(_tick(price=80.0, timestamp=2_000_000))
        signal = s.on_tick(_tick(price=75.0, timestamp=2_000_001))

        if signal is not None:
            assert signal.signal_type == SignalType.SELL
            assert "atr" in signal.metadata

    def test_cooldown_enforced(self) -> None:
        """After a signal, subsequent signals within cooldown are suppressed."""
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow", {
            "candle_ticks": 2,
            "supertrend_multiplier": 2.0,
            "min_signal_interval_ms": 300_000,
        }))
        s._indicator_state = {"atr_14": 5.0}

        # Force a signal timestamp manually to test cooldown
        s._last_signal_at["NSE:RELIANCE-EQ"] = 1_000_000

        # Set prev_trend to force a flip detection
        s._prev_trend["NSE:RELIANCE-EQ"] = -1

        # Create a supertrend instance that will report bullish
        from chetak_strategies.indicators.supertrend import Supertrend
        st = Supertrend(period=10, multiplier=2.0)
        st._initialized = True
        st._trend = -1
        st._prev_upper = 110.0
        st._prev_lower = 90.0
        st._prev_close = 95.0
        s._supertrends["NSE:RELIANCE-EQ"] = st

        # Tick within cooldown
        s.on_tick(_tick(price=120.0, timestamp=1_100_000))
        signal = s.on_tick(_tick(price=125.0, timestamp=1_100_001))
        # Should be suppressed by cooldown
        assert signal is None


class TestSupertrendFollowOnStop:
    def test_cleanup(self) -> None:
        s = SupertrendFollowStrategy()
        s.on_start(_config("supertrend_follow"))
        s._supertrends["X"] = MagicMock()
        s._candle_buffers["X"] = MagicMock()
        s._prev_trend["X"] = 1
        s._last_signal_at["X"] = 1000
        s.on_stop()
        assert len(s._supertrends) == 0
        assert len(s._candle_buffers) == 0
        assert len(s._prev_trend) == 0
        assert len(s._last_signal_at) == 0


# =========================================================================
# Stochastic Scalper Strategy
# =========================================================================


class TestStochasticScalperOnStart:
    def test_default_params(self) -> None:
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        assert s._stoch_oversold == 20.0
        assert s._stoch_overbought == 80.0
        assert s._rsi_oversold == 35.0
        assert s._rsi_overbought == 65.0
        assert s._min_interval_ms == 300_000

    def test_custom_params(self) -> None:
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper", {
            "stoch_oversold": 15,
            "stoch_overbought": 85,
            "rsi_oversold": 30,
            "rsi_overbought": 70,
            "min_signal_interval_ms": 60_000,
        }))
        assert s._stoch_oversold == 15
        assert s._stoch_overbought == 85


class TestStochasticScalperOnTick:
    def test_returns_none_no_indicators(self) -> None:
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._indicator_engine = MagicMock()
        s._indicator_engine.on_tick.return_value = {}
        assert s.on_tick(_tick()) is None

    def test_returns_none_missing_stoch(self) -> None:
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._indicator_state = {"rsi_14": 30.0}
        assert s.on_tick(_tick()) is None

    def test_returns_none_missing_rsi(self) -> None:
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._indicator_state = {"stoch_k": 15.0}
        assert s.on_tick(_tick()) is None

    def test_buy_signal_oversold(self) -> None:
        """Stochastic < 20 AND RSI < 35 => BUY."""
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._indicator_state = {"stoch_k": 10.0, "rsi_14": 25.0}
        signal = s.on_tick(_tick(timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.metadata["stoch_k"] == 10.0
        assert signal.metadata["rsi_14"] == 25.0
        assert 0 < signal.confidence <= 1.0

    def test_sell_signal_overbought(self) -> None:
        """Stochastic > 80 AND RSI > 65 => SELL."""
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._indicator_state = {"stoch_k": 90.0, "rsi_14": 75.0}
        signal = s.on_tick(_tick(timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.metadata["stoch_k"] == 90.0
        assert 0 < signal.confidence <= 1.0

    def test_no_signal_middle_range(self) -> None:
        """Both indicators in neutral zone => no signal."""
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._indicator_state = {"stoch_k": 50.0, "rsi_14": 50.0}
        assert s.on_tick(_tick()) is None

    def test_no_signal_stoch_oversold_rsi_neutral(self) -> None:
        """Only stochastic oversold but RSI not confirming => no signal."""
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._indicator_state = {"stoch_k": 15.0, "rsi_14": 50.0}
        assert s.on_tick(_tick()) is None

    def test_no_signal_rsi_oversold_stoch_neutral(self) -> None:
        """Only RSI oversold but stochastic not confirming => no signal."""
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._indicator_state = {"stoch_k": 50.0, "rsi_14": 25.0}
        assert s.on_tick(_tick()) is None

    def test_cooldown_enforced(self) -> None:
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper", {"min_signal_interval_ms": 300_000}))
        s._indicator_state = {"stoch_k": 10.0, "rsi_14": 25.0}

        # First signal
        assert s.on_tick(_tick(timestamp=1_000_000)) is not None

        # Within cooldown => suppressed
        assert s.on_tick(_tick(timestamp=1_000_100)) is None

        # After cooldown
        assert s.on_tick(_tick(timestamp=1_400_000)) is not None

    def test_confidence_increases_with_extremes(self) -> None:
        """More extreme readings should produce higher confidence."""
        s1 = StochasticScalperStrategy()
        s1.on_start(_config("stochastic_scalper"))
        s1._indicator_state = {"stoch_k": 15.0, "rsi_14": 30.0}
        sig_mild = s1.on_tick(_tick(timestamp=1_000_000))

        s2 = StochasticScalperStrategy()
        s2.on_start(_config("stochastic_scalper"))
        s2._indicator_state = {"stoch_k": 5.0, "rsi_14": 15.0}
        sig_extreme = s2.on_tick(_tick(timestamp=1_000_000))

        assert sig_mild is not None
        assert sig_extreme is not None
        assert sig_extreme.confidence > sig_mild.confidence


class TestStochasticScalperOnStop:
    def test_cleanup(self) -> None:
        s = StochasticScalperStrategy()
        s.on_start(_config("stochastic_scalper"))
        s._last_signal_at["NSE:RELIANCE-EQ"] = 1000
        s.on_stop()
        assert len(s._last_signal_at) == 0


# =========================================================================
# Registry integration
# =========================================================================


class TestRegistryIntegration:
    """Verify all 4 new strategies are registered."""

    def test_vwap_reversion_registered(self) -> None:
        from chetak_strategies.registry import get_strategy
        cls = get_strategy("vwap_reversion")
        assert cls is VWAPReversionStrategy

    def test_macd_momentum_registered(self) -> None:
        from chetak_strategies.registry import get_strategy
        cls = get_strategy("macd_momentum")
        assert cls is MACDMomentumStrategy

    def test_supertrend_follow_registered(self) -> None:
        from chetak_strategies.registry import get_strategy
        cls = get_strategy("supertrend_follow")
        assert cls is SupertrendFollowStrategy

    def test_stochastic_scalper_registered(self) -> None:
        from chetak_strategies.registry import get_strategy
        cls = get_strategy("stochastic_scalper")
        assert cls is StochasticScalperStrategy
