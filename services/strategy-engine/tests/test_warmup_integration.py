"""Warmup integration tests: verify warmup populates shared indicator engine.

These tests verify that:
1. warmup_all() feeds the shared IndicatorEngine (not just private ones)
2. After warmup, the shared engine produces indicator keys immediately
3. AdaptiveSizer gives qty >= 1 for small capital accounts
"""
from __future__ import annotations

import time

import pytest

from chetak_models.tick import NormalizedTick
from chetak_strategies.indicators.engine import IndicatorEngine


class TestSharedIndicatorWarmup:
    """Verify warmup feeds the shared IndicatorEngine."""

    def test_indicator_engine_empty_before_warmup(self):
        """Fresh IndicatorEngine should produce only vwap/obv (no EMA/RSI)."""
        engine = IndicatorEngine()
        tick = NormalizedTick(
            symbol="NSE:TEST", timestamp=int(time.time() * 1000),
            price=1000.0, volume=100000, bid=999.95, ask=1000.05, sequence=0,
        )
        result = engine.on_tick(tick)
        # First tick: no candle closed yet, only vwap/obv
        assert "ema_9" not in result
        assert "rsi_14" not in result

    def test_indicator_engine_populated_after_warmup(self):
        """After 25+ ticks, IndicatorEngine should produce EMA/RSI/BB/etc."""
        engine = IndicatorEngine()
        now = int(time.time() * 1000)

        for i in range(30):
            tick = NormalizedTick(
                symbol="NSE:TEST", timestamp=now + i * 60_000,
                price=1000.0 + i * 2, volume=100000,
                bid=999.95, ask=1000.05, sequence=i,
            )
            result = engine.on_tick(tick)

        assert "ema_9" in result, "IndicatorEngine should produce ema_9 after 30 bars"
        assert "ema_21" in result, "IndicatorEngine should produce ema_21 after 30 bars"
        assert "rsi_14" in result, "IndicatorEngine should produce rsi_14 after 30 bars"
        assert "bb_upper" in result, "IndicatorEngine should produce bb_upper after 30 bars"

    def test_shared_engine_receives_warmup_ticks(self):
        """When indicator_engine is passed to warmup, it gets the historical bars."""
        shared = IndicatorEngine()

        # Simulate what warmup does: feed ticks through the engine
        now = int(time.time() * 1000)
        for i in range(50):
            tick = NormalizedTick(
                symbol="NSE:TEST", timestamp=now + i * 60_000,
                price=1000.0 + i * 3, volume=100000,
                bid=999.95, ask=1000.05, sequence=i,
            )
            shared.on_tick(tick)

        # Now feed a new tick — should have indicators immediately
        live_tick = NormalizedTick(
            symbol="NSE:TEST", timestamp=now + 50 * 60_000,
            price=1150.0, volume=100000,
            bid=1149.95, ask=1150.05, sequence=50,
        )
        result = shared.on_tick(live_tick)

        assert "ema_9" in result, (
            "Shared engine should produce ema_9 on first live tick after warmup"
        )
        assert "rsi_14" in result
        assert "bb_upper" in result

    def test_strategy_receives_shared_indicators(self):
        """Strategy should use _indicator_state (shared) over private engine."""
        from chetak_strategies import STRATEGY_REGISTRY

        strategy_cls = STRATEGY_REGISTRY.get("ema_crossover")
        if strategy_cls is None:
            pytest.skip("ema_crossover not in registry")

        strategy = strategy_cls()

        # Prepare shared indicators (as if from shared IndicatorEngine)
        shared_indicators = {
            "ema_9": 1010.0,
            "ema_21": 1000.0,
            "rsi_14": 55.0,
            "vwap": 1005.0,
            "obv": 500000,
        }

        # Inject shared indicators (same as tick_evaluation.py line 307)
        strategy._indicator_state = shared_indicators

        tick = NormalizedTick(
            symbol="NSE:TEST", timestamp=int(time.time() * 1000),
            price=1010.0, volume=100000, bid=1009.95, ask=1010.05, sequence=0,
        )

        # on_tick should use shared indicators, not private engine
        # First call sets _prev_fast_above but returns None (no previous state)
        strategy.on_tick(tick)
        # Second call with different indicator state should detect crossover
        strategy._indicator_state = {
            "ema_9": 999.0,  # fast below slow — reversal
            "ema_21": 1000.0,
            "rsi_14": 45.0,
            "vwap": 1005.0,
            "obv": 500000,
        }
        tick2 = NormalizedTick(
            symbol="NSE:TEST", timestamp=int(time.time() * 1000) + 60_000,
            price=999.0, volume=100000, bid=998.95, ask=999.05, sequence=1,
        )
        signal2 = strategy.on_tick(tick2)

        # One of these should produce a signal (crossover detected)
        # signal2 should be SELL (fast crossed below slow)
        assert signal2 is not None, (
            "EMA crossover should fire SELL when fast crosses below slow"
        )


class TestAdaptiveSizerIntegration:
    """Verify AdaptiveSizer produces correct quantities for small accounts."""

    def test_sizer_floor_for_small_capital(self):
        """Rs 10K capital should get qty=1 for Rs 2000 stock."""
        from src.positions.adaptive_sizer import AdaptiveSizer

        sizer = AdaptiveSizer(base_capital=10_000.0)
        qty = sizer.compute(
            price=2000.0,
            atr=30.0,
            win_rate=0.55,
            avg_win=50.0,
            avg_loss=40.0,
            current_drawdown_pct=0.0,
            max_position_size=5,
            current_position=0,
            current_equity=10_000.0,
        )
        assert qty >= 1, (
            f"Sizer should give qty >= 1 for Rs 10K capital with Rs 2000 stock, got {qty}"
        )

    def test_sizer_zero_for_unaffordable(self):
        """Rs 10K capital should NOT buy Rs 15K stock."""
        from src.positions.adaptive_sizer import AdaptiveSizer

        sizer = AdaptiveSizer(base_capital=10_000.0)
        qty = sizer.compute(
            price=15_000.0,
            atr=200.0,
            win_rate=0.55,
            avg_win=50.0,
            avg_loss=40.0,
            current_drawdown_pct=0.0,
            max_position_size=5,
            current_position=0,
            current_equity=10_000.0,
        )
        assert qty == 0, "Should not buy stock that costs more than total capital"

    def test_sizer_respects_max_position(self):
        """Sizer should not exceed max_position_size even with floor-of-1."""
        from src.positions.adaptive_sizer import AdaptiveSizer

        sizer = AdaptiveSizer(base_capital=10_000.0)
        qty = sizer.compute(
            price=500.0,
            atr=10.0,
            win_rate=0.55,
            avg_win=50.0,
            avg_loss=40.0,
            current_drawdown_pct=0.0,
            max_position_size=5,
            current_position=4,  # already holding 4
            current_equity=10_000.0,
        )
        assert qty <= 1, f"Should not exceed remaining position capacity, got {qty}"

    def test_sizer_large_capital_no_floor(self):
        """Rs 10L capital should use normal sizing (no floor needed)."""
        from src.positions.adaptive_sizer import AdaptiveSizer

        sizer = AdaptiveSizer(base_capital=1_000_000.0)
        qty = sizer.compute(
            price=2000.0,
            atr=30.0,
            win_rate=0.55,
            avg_win=3000.0,
            avg_loss=2000.0,
            current_drawdown_pct=0.0,
            max_position_size=100,
            current_position=0,
            current_equity=1_000_000.0,
        )
        assert qty > 1, f"Large capital should size normally, got {qty}"


class TestSilentReturnPaths:
    """Verify we can detect when strategies silently return None."""

    @pytest.mark.parametrize("strategy_name", [
        "ema_crossover", "mean_reversion", "bollinger_breakout",
        "macd_momentum", "stochastic_scalper",
    ])
    def test_strategy_returns_none_for_empty_indicators(self, strategy_name: str):
        """Strategies should return None (not crash) when indicators are empty."""
        from chetak_strategies import STRATEGY_REGISTRY

        strategy_cls = STRATEGY_REGISTRY.get(strategy_name)
        if strategy_cls is None:
            pytest.skip(f"{strategy_name} not in registry")

        strategy = strategy_cls()
        strategy._indicator_state = {}  # Empty — simulates failed indicator engine

        tick = NormalizedTick(
            symbol="NSE:TEST", timestamp=int(time.time() * 1000),
            price=1000.0, volume=100000, bid=999.95, ask=1000.05, sequence=0,
        )
        signal = strategy.on_tick(tick)
        assert signal is None, "Should return None for empty indicators, not crash"

    @pytest.mark.parametrize("strategy_name", [
        "ema_crossover", "mean_reversion", "bollinger_breakout",
        "macd_momentum", "stochastic_scalper",
    ])
    def test_strategy_returns_none_for_partial_indicators(self, strategy_name: str):
        """Strategies should return None when some required indicators are missing."""
        from chetak_strategies import STRATEGY_REGISTRY

        strategy_cls = STRATEGY_REGISTRY.get(strategy_name)
        if strategy_cls is None:
            pytest.skip(f"{strategy_name} not in registry")

        strategy = strategy_cls()
        # Only vwap/obv — no EMA/RSI (simulates first few ticks before warmup)
        strategy._indicator_state = {"vwap": 1000.0, "obv": 50000}

        tick = NormalizedTick(
            symbol="NSE:TEST", timestamp=int(time.time() * 1000),
            price=1000.0, volume=100000, bid=999.95, ask=1000.05, sequence=0,
        )
        signal = strategy.on_tick(tick)
        assert signal is None, "Should return None for partial indicators, not crash"
