"""Tests for VWAP Momentum Strategy.

Follows VWAP crossovers (opposite of vwap_reversion which fades them).
Buy when price crosses above VWAP with rising EMA, sell on cross below.
"""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.builtin.vwap_momentum import VWAPMomentumStrategy


def _config(params: dict | None = None) -> StrategyConfig:
    return StrategyConfig(
        strategy_id="test_vm",
        name="Test VM",
        strategy_type="vwap_momentum",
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


class TestVWAPMomentumNoSignal:
    def test_no_signal_without_indicators(self) -> None:
        s = VWAPMomentumStrategy()
        s.on_start(_config())
        s._indicator_state = {}
        assert s.on_tick(_tick()) is None

    def test_no_signal_without_crossover(self) -> None:
        """Already above VWAP (no cross) = no signal."""
        s = VWAPMomentumStrategy()
        s.on_start(_config())

        # First tick: above VWAP (establishes state)
        s._indicator_state = {"vwap": 95.0, "ema_9": 101.0, "atr_14": 5.0}
        s.on_tick(_tick(price=100.0, timestamp=1_000_000))

        # Second tick: still above VWAP (no crossover)
        s._indicator_state = {"vwap": 95.0, "ema_9": 102.0, "atr_14": 5.0}
        assert s.on_tick(_tick(price=101.0, timestamp=1_500_000)) is None


class TestVWAPMomentumSignals:
    def test_buy_above_vwap_with_momentum(self) -> None:
        """Cross above VWAP + EMA rising = BUY."""
        s = VWAPMomentumStrategy()
        s.on_start(_config())

        # First tick: below VWAP
        s._indicator_state = {"vwap": 100.0, "ema_9": 97.0, "atr_14": 5.0}
        s.on_tick(_tick(price=98.0, timestamp=1_000_000))

        # Second tick: cross above VWAP with EMA rising
        s._indicator_state = {"vwap": 100.0, "ema_9": 102.0, "atr_14": 5.0}
        signal = s.on_tick(_tick(price=103.0, timestamp=1_500_000))
        assert signal is not None
        assert signal.signal_type == SignalType.BUY
        assert signal.price == 103.0
        assert 0.5 <= signal.confidence <= 1.0

    def test_sell_below_vwap_with_momentum(self) -> None:
        """Cross below VWAP + EMA falling = SELL."""
        s = VWAPMomentumStrategy()
        s.on_start(_config())

        # First tick: above VWAP
        s._indicator_state = {"vwap": 100.0, "ema_9": 103.0, "atr_14": 5.0}
        s.on_tick(_tick(price=102.0, timestamp=1_000_000))

        # Second tick: cross below VWAP with EMA falling
        s._indicator_state = {"vwap": 100.0, "ema_9": 97.0, "atr_14": 5.0}
        signal = s.on_tick(_tick(price=98.0, timestamp=1_500_000))
        assert signal is not None
        assert signal.signal_type == SignalType.SELL
        assert signal.price == 98.0
        assert 0.5 <= signal.confidence <= 1.0


class TestVWAPMomentumRegistry:
    def test_registered_in_registry(self) -> None:
        from chetak_strategies.registry import get_strategy
        cls = get_strategy("vwap_momentum")
        assert cls is VWAPMomentumStrategy
