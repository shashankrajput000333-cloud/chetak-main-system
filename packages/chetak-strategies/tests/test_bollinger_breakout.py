"""Tests for Bollinger Breakout Strategy.

Buys breakouts ABOVE upper band with volume, sells breakdowns BELOW lower band.
Opposite of mean_reversion.py which fades extremes.
"""
from __future__ import annotations

from unittest.mock import MagicMock

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.bollinger_breakout import BollingerBreakoutStrategy


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_bb",
        name="Test BB",
        strategy_type="bollinger_breakout",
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


class TestBollingerBreakoutNoSignal:
    def test_no_signal_without_indicators(self) -> None:
        """on_tick returns None when indicators not warmed up."""
        s = BollingerBreakoutStrategy()
        s.on_start(_config())
        s._indicator_engine = MagicMock()
        s._indicator_engine.on_tick.return_value = {}
        assert s.on_tick(_tick()) is None

    def test_no_signal_inside_bands(self) -> None:
        """Price between bands produces no signal."""
        s = BollingerBreakoutStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
            "volume_ratio": 1.5,
            "atr_14": 5.0,
        }
        assert s.on_tick(_tick(price=100.0)) is None

    def test_no_signal_low_volume(self) -> None:
        """Breakout without volume confirmation produces no signal."""
        s = BollingerBreakoutStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
            "volume_ratio": 0.8,  # below 1.2 threshold
            "atr_14": 5.0,
        }
        # Price above upper band but volume too low
        assert s.on_tick(_tick(price=115.0)) is None


class TestBollingerBreakoutSignals:
    def test_buy_on_upper_breakout(self) -> None:
        """Price > bb_upper + volume > threshold = BUY."""
        s = BollingerBreakoutStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
            "volume_ratio": 1.5,
            "atr_14": 5.0,
        }
        signal = s.on_tick(_tick(price=115.0, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 115.0
        assert 0.5 <= signal.confidence <= 1.0

    def test_sell_on_lower_breakdown(self) -> None:
        """Price < bb_lower + volume > threshold = SELL."""
        s = BollingerBreakoutStrategy()
        s.on_start(_config())
        s._indicator_state = {
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
            "volume_ratio": 1.5,
            "atr_14": 5.0,
        }
        signal = s.on_tick(_tick(price=85.0, timestamp=1_000_000))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 85.0
        assert 0.5 <= signal.confidence <= 1.0


class TestBollingerBreakoutCooldown:
    def test_cooldown_prevents_rapid_signals(self) -> None:
        """Second signal within 5 min cooldown is suppressed."""
        s = BollingerBreakoutStrategy()
        s.on_start(_config({"min_signal_interval_ms": 300_000}))
        s._indicator_state = {
            "bb_upper": 110.0,
            "bb_lower": 90.0,
            "bb_middle": 100.0,
            "volume_ratio": 1.5,
            "atr_14": 5.0,
        }
        # First signal
        assert s.on_tick(_tick(price=115.0, timestamp=1_000_000)) is not None
        # Within cooldown
        assert s.on_tick(_tick(price=116.0, timestamp=1_100_000)) is None
        # After cooldown
        assert s.on_tick(_tick(price=117.0, timestamp=1_400_000)) is not None


class TestBollingerBreakoutRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy
        cls = get_strategy("bollinger_breakout")
        assert cls is BollingerBreakoutStrategy
