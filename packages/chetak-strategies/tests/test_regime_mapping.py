"""Tests for strategy ↔ regime mapping (Phase 3 Task 5)."""
from __future__ import annotations

from chetak_models import NormalizedTick, StrategyConfig

from chetak_strategies.base import BaseStrategy, Signal
from chetak_strategies.builtin.ema_crossover import EMACrossoverStrategy
from chetak_strategies.builtin.mean_reversion import MeanReversionStrategy
from chetak_strategies.builtin.momentum_intraday import MomentumIntradayStrategy
from chetak_strategies.regime import MarketRegime


class _NoopStrategy(BaseStrategy):
    """Minimal concrete strategy that does NOT override adjust_for_regime."""

    name = "noop"

    def on_start(self, config: StrategyConfig) -> None:
        self.config = config

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        return None

    def on_stop(self) -> None:
        pass


def _make_config(strategy_id: str = "test-1", **params: object) -> StrategyConfig:
    return StrategyConfig(
        strategy_id=strategy_id,
        name="test",
        strategy_type="test",
        symbols=["NSE:RELIANCE"],
        params=params,
    )


class TestAdjustForRegimeDefault:
    """BaseStrategy.adjust_for_regime is a no-op by default."""

    def test_adjust_for_regime_noop_default(self) -> None:
        strat = _NoopStrategy()
        strat.on_start(_make_config())
        # Must not raise — the default is a no-op
        strat.adjust_for_regime(MarketRegime.CRISIS, hurst=0.3)
        strat.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.7)
        strat.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)


class TestEMACrossoverRegimeMapping:
    """EMACrossover shortens periods in trends, lengthens in range."""

    def test_ema_crossover_trending_adjusts_periods(self) -> None:
        strat = EMACrossoverStrategy()
        strat.on_start(_make_config(fast_period=10, slow_period=20))
        assert strat._fast_period == 10
        assert strat._slow_period == 20

        strat.adjust_for_regime(MarketRegime.TRENDING_UP)

        # 10 * 0.7 = 7, 20 * 0.7 = 14
        assert strat._fast_period == 7
        assert strat._slow_period == 14

    def test_ema_crossover_low_vol_lengthens(self) -> None:
        strat = EMACrossoverStrategy()
        strat.on_start(_make_config(fast_period=10, slow_period=20))

        strat.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)

        # 10 * 1.3 = 13, 20 * 1.3 = 26
        assert strat._fast_period == 13
        assert strat._slow_period == 26

    def test_ema_crossover_restores_originals_on_regime_change(self) -> None:
        strat = EMACrossoverStrategy()
        strat.on_start(_make_config(fast_period=10, slow_period=20))

        strat.adjust_for_regime(MarketRegime.TRENDING_UP)
        assert strat._fast_period == 7

        strat.adjust_for_regime(MarketRegime.HIGH_VOL_RANGE)
        # Not trending or low_vol → restored to originals
        assert strat._fast_period == 10
        assert strat._slow_period == 20


class TestMeanReversionRegimeMapping:
    """MeanReversion disables during CRISIS."""

    def test_mean_reversion_crisis_disabled(self) -> None:
        strat = MeanReversionStrategy()
        strat.on_start(_make_config())
        assert strat._crisis_disabled is False

        strat.adjust_for_regime(MarketRegime.CRISIS)
        assert strat._crisis_disabled is True

    def test_regime_transition_resets(self) -> None:
        """Transitioning from CRISIS to another regime re-enables strategy."""
        strat = MeanReversionStrategy()
        strat.on_start(_make_config())

        strat.adjust_for_regime(MarketRegime.CRISIS)
        assert strat._crisis_disabled is True

        strat.adjust_for_regime(MarketRegime.LOW_VOL_RANGE)
        assert strat._crisis_disabled is False

    def test_mean_reversion_on_tick_returns_none_when_crisis(self) -> None:
        strat = MeanReversionStrategy()
        strat.on_start(_make_config())
        strat.adjust_for_regime(MarketRegime.CRISIS)

        tick = NormalizedTick(
            symbol="NSE:RELIANCE",
            price=100.0,
            volume=1000,
            timestamp=1000000,
        )
        assert strat.on_tick(tick) is None


class TestMomentumIntradayRegimeMapping:
    """MomentumIntraday boosts confidence in persistent trends."""

    def test_momentum_hurst_confidence_boost(self) -> None:
        strat = MomentumIntradayStrategy()
        strat.on_start(_make_config())
        assert strat._confidence_boost == 1.0

        strat.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.7)
        assert strat._confidence_boost == 1.2

    def test_momentum_no_boost_low_hurst(self) -> None:
        strat = MomentumIntradayStrategy()
        strat.on_start(_make_config())

        strat.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.5)
        assert strat._confidence_boost == 1.0

    def test_momentum_no_boost_wrong_regime(self) -> None:
        strat = MomentumIntradayStrategy()
        strat.on_start(_make_config())

        strat.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.8)
        assert strat._confidence_boost == 1.0
