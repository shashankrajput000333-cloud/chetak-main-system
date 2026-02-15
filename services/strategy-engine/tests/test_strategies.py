"""Tests for strategy implementations."""
from __future__ import annotations

import pytest

from src.strategies.base import BaseStrategy
from src.strategies.ema_crossover import EMACrossoverStrategy
from src.models import StrategyConfig, NormalizedTick, SignalType


@pytest.fixture
def ema_strategy():
    strategy = EMACrossoverStrategy()
    config = StrategyConfig(
        strategy_id="test-ema",
        name="Test EMA",
        strategy_type="ema_crossover",
        symbols=["NSE:RELIANCE-EQ"],
        params={"fast_period": 5, "slow_period": 10, "min_signal_interval_ms": 0},
    )
    strategy.on_start(config)
    return strategy


def make_tick(symbol: str, price: float, timestamp: int = 0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        price=price,
        timestamp=timestamp,
        volume=100,
    )


class TestEMACrossoverStrategy:
    def test_init(self, ema_strategy):
        assert ema_strategy.name == "ema_crossover"
        assert ema_strategy.version == "1.0.0"

    def test_first_tick_returns_none(self, ema_strategy):
        tick = make_tick("NSE:RELIANCE-EQ", 2500.0, 1000)
        signal = ema_strategy.on_tick(tick)
        assert signal is None  # Not enough data for EMA

    def test_warmup_period_no_signal(self, ema_strategy):
        """During EMA warmup, no signals should be generated."""
        for i in range(5):
            tick = make_tick("NSE:RELIANCE-EQ", 2500.0 + i, i * 1000)
            signal = ema_strategy.on_tick(tick)
            # During warmup period, no signal expected
        # Not enough ticks for slow EMA, so still None
        assert signal is None

    def test_on_stop_clears_state(self, ema_strategy):
        tick = make_tick("NSE:RELIANCE-EQ", 2500.0, 1000)
        ema_strategy.on_tick(tick)
        ema_strategy.on_stop()
        assert len(ema_strategy._prev_fast_above) == 0
        assert len(ema_strategy._last_signal_at) == 0


class TestBaseStrategy:
    def test_abstract_cannot_instantiate(self):
        with pytest.raises(TypeError):
            BaseStrategy()
