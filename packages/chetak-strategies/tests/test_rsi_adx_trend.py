"""Tests for RSI-ADX Trend Strategy.

Uses ADX for trend strength + RSI for pullback entry timing.
ADX > 25 = trending. RSI 35-50 in uptrend = buy dip. RSI 50-65 in downtrend = sell bounce.
"""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.rsi_adx_trend import RSIADXTrendStrategy


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_rat",
        name="Test RAT",
        strategy_type="rsi_adx_trend",
        symbols=["NSE:RELIANCE-EQ"],
        params=params or {},
    )


def _tick(
    symbol: str = "NSE:RELIANCE-EQ",
    price: float = 100.0,
    volume: int = 1000,
    timestamp: int = 1_000_000,
) -> NormalizedTick:
    return NormalizedTick(symbol=symbol, timestamp=timestamp, price=price, volume=volume)


class TestRSIADXTrendNoSignal:
    def test_no_signal_without_indicators(self) -> None:
        s = RSIADXTrendStrategy()
        s.on_start(_config())
        s._indicator_state = {}
        assert s.on_tick(_tick()) is None

    def test_no_signal_weak_trend(self) -> None:
        """ADX < 25 means no trend — no signal regardless of RSI."""
        s = RSIADXTrendStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 18.0,  # below 25 threshold
            "rsi_14": 40.0,
            "ema_21": 95.0,
            "atr_14": 5.0,
        }
        assert s.on_tick(_tick(price=100.0)) is None

    def test_no_signal_rsi_too_extreme_uptrend(self) -> None:
        """RSI outside 35-50 in uptrend = not a good pullback entry."""
        s = RSIADXTrendStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 30.0,
            "rsi_14": 60.0,  # too high for pullback buy
            "ema_21": 95.0,
            "atr_14": 5.0,
        }
        assert s.on_tick(_tick(price=100.0)) is None

    def test_no_signal_rsi_too_extreme_downtrend(self) -> None:
        """RSI outside 50-65 in downtrend = not a bounce sell zone."""
        s = RSIADXTrendStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 30.0,
            "rsi_14": 30.0,  # too low for bounce sell
            "ema_21": 105.0,
            "atr_14": 5.0,
        }
        assert s.on_tick(_tick(price=100.0)) is None


class TestRSIADXTrendSignals:
    def test_buy_in_uptrend_pullback(self) -> None:
        """ADX > 25 + price > EMA + RSI in 35-50 = BUY."""
        s = RSIADXTrendStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 32.0,
            "rsi_14": 42.0,  # in buy zone
            "ema_21": 95.0,  # price above EMA
            "atr_14": 5.0,
        }
        signal = s.on_tick(_tick(price=100.0, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 100.0
        assert 0.4 <= signal.confidence <= 1.0

    def test_sell_in_downtrend_bounce(self) -> None:
        """ADX > 25 + price < EMA + RSI in 50-65 = SELL."""
        s = RSIADXTrendStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "adx_14": 32.0,
            "rsi_14": 58.0,  # in sell zone
            "ema_21": 105.0,  # price below EMA
            "atr_14": 5.0,
        }
        signal = s.on_tick(_tick(price=100.0, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 100.0
        assert 0.4 <= signal.confidence <= 1.0


class TestRSIADXTrendCooldown:
    def test_cooldown(self) -> None:
        s = RSIADXTrendStrategy()
        s.on_start(_config({"min_signal_interval_ms": 300_000}))
        s._indicator_state = {
            "adx_14": 32.0,
            "rsi_14": 42.0,
            "ema_21": 95.0,
            "atr_14": 5.0,
        }
        assert s.on_tick(_tick(price=100.0, timestamp=1_000_000)) is not None
        assert s.on_tick(_tick(price=100.0, timestamp=1_100_000)) is None
        assert s.on_tick(_tick(price=100.0, timestamp=1_400_000)) is not None


class TestRSIADXTrendRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy
        cls = get_strategy("rsi_adx_trend")
        assert cls is RSIADXTrendStrategy
