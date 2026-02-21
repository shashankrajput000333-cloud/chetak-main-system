"""Tests for BaseStrategy ABC contract."""

import pytest

from chetak_models import NormalizedTick, StrategyConfig
from chetak_models.enums import SignalType

from chetak_strategies.base import BaseStrategy, Signal


class DummyStrategy(BaseStrategy):
    """Minimal concrete strategy for testing."""

    name = "dummy"

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        return Signal(
            strategy_id=self.config.strategy_id if self.config else "",
            symbol=tick.symbol,
            signal_type=SignalType.BUY,
            price=tick.price,
        )

    def on_stop(self) -> None:
        pass


def test_strategy_lifecycle() -> None:
    """on_start -> on_tick -> on_stop works."""
    strategy = DummyStrategy()
    config = StrategyConfig(
        strategy_id="test_1",
        name="Test",
        strategy_type="dummy",
        symbols=["NSE:RELIANCE-EQ"],
    )
    strategy.on_start(config)
    assert strategy.config is not None
    assert strategy.config.strategy_id == "test_1"

    tick = NormalizedTick(
        symbol="NSE:RELIANCE-EQ",
        timestamp=1707523200000,
        price=2456.75,
        volume=100,
    )
    signal = strategy.on_tick(tick)
    assert signal is not None
    assert signal.signal_type == SignalType.BUY
    assert signal.price == 2456.75

    strategy.on_stop()


def test_get_param() -> None:
    """get_param reads from config.params."""
    strategy = DummyStrategy()
    config = StrategyConfig(
        strategy_id="test_1",
        name="Test",
        strategy_type="dummy",
        symbols=[],
        params={"fast_period": 5},
    )
    strategy.on_start(config)
    assert strategy.get_param("fast_period") == 5
    assert strategy.get_param("missing", 99) == 99


def test_signal_confidence_clamped() -> None:
    """Signal.confidence is clamped to [0, 1]."""
    s1 = Signal("s", "SYM", SignalType.BUY, 100.0, confidence=1.5)
    assert s1.confidence == 1.0

    s2 = Signal("s", "SYM", SignalType.BUY, 100.0, confidence=-0.3)
    assert s2.confidence == 0.0

    s3 = Signal("s", "SYM", SignalType.BUY, 100.0, confidence=0.7)
    assert s3.confidence == 0.7


def test_cannot_instantiate_abc() -> None:
    """BaseStrategy itself cannot be instantiated."""
    with pytest.raises(TypeError):
        BaseStrategy()
