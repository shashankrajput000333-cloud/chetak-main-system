"""Tests for BaseStrategy.regime_affinity class attribute."""
from __future__ import annotations

from chetak_strategies.base import BaseStrategy
from chetak_strategies.regime import MarketRegime


class _ConcreteStrategy(BaseStrategy):
    """Minimal concrete subclass for testing."""

    name = "test_concrete"

    def on_start(self, config):  # type: ignore[override]
        self.config = config

    def on_tick(self, tick):  # type: ignore[override]
        return None

    def on_stop(self) -> None:
        pass


class _CustomAffinityStrategy(BaseStrategy):
    """Subclass with custom regime affinity."""

    name = "test_custom_affinity"

    regime_affinity = {
        MarketRegime.LOW_VOL_RANGE: 1.0,
        MarketRegime.HIGH_VOL_RANGE: 0.2,
        MarketRegime.TRENDING_UP: 1.5,
        MarketRegime.TRENDING_DOWN: 0.3,
        MarketRegime.CRISIS: 0.1,
    }

    def on_start(self, config):  # type: ignore[override]
        self.config = config

    def on_tick(self, tick):  # type: ignore[override]
        return None

    def on_stop(self) -> None:
        pass


def test_base_strategy_has_regime_affinity() -> None:
    """BaseStrategy.regime_affinity has all 5 MarketRegime values in [0.0, 1.5]."""
    affinity = BaseStrategy.regime_affinity
    for regime in MarketRegime:
        assert regime in affinity, f"Missing regime: {regime}"
        val = affinity[regime]
        assert 0.0 <= val <= 1.5, f"Affinity for {regime} out of range: {val}"


def test_base_strategy_default_crisis_is_zero() -> None:
    """CRISIS regime defaults to 0.0 (halt trading)."""
    assert BaseStrategy.regime_affinity[MarketRegime.CRISIS] == 0.0


def test_subclass_can_override_affinity() -> None:
    """Subclass overrides do not mutate the base class default."""
    custom = _CustomAffinityStrategy()
    base = _ConcreteStrategy()

    # Custom values
    assert custom.regime_affinity[MarketRegime.TRENDING_UP] == 1.5
    assert custom.regime_affinity[MarketRegime.CRISIS] == 0.1

    # Base unchanged
    assert base.regime_affinity[MarketRegime.TRENDING_UP] == 0.5
    assert base.regime_affinity[MarketRegime.CRISIS] == 0.0


# --- Builtin strategy regime affinity tests ---

import pytest  # noqa: E402

import chetak_strategies.builtin  # noqa: F401, E402  # trigger registration

STRATEGY_AFFINITIES = {
    "ema_crossover": {MarketRegime.LOW_VOL_RANGE: 0.4, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "macd_momentum": {MarketRegime.LOW_VOL_RANGE: 0.15, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "supertrend_follow": {MarketRegime.LOW_VOL_RANGE: 0.2, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "bollinger_breakout": {MarketRegime.LOW_VOL_RANGE: 0.15, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "vwap_momentum": {MarketRegime.LOW_VOL_RANGE: 0.2, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "momentum_intraday": {MarketRegime.LOW_VOL_RANGE: 0.2, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "stochastic_scalper": {MarketRegime.LOW_VOL_RANGE: 1.2, MarketRegime.TRENDING_UP: 0.4, MarketRegime.CRISIS: 0.0},
    "vwap_reversion": {MarketRegime.LOW_VOL_RANGE: 1.2, MarketRegime.TRENDING_UP: 0.3, MarketRegime.CRISIS: 0.0},
    "mean_reversion": {MarketRegime.LOW_VOL_RANGE: 1.2, MarketRegime.TRENDING_UP: 0.3, MarketRegime.CRISIS: 0.0},
    "rsi_adx_trend": {MarketRegime.LOW_VOL_RANGE: 0.6, MarketRegime.TRENDING_UP: 1.0, MarketRegime.CRISIS: 0.0},
    "ml_signal": {MarketRegime.LOW_VOL_RANGE: 0.8, MarketRegime.TRENDING_UP: 0.8, MarketRegime.CRISIS: 0.0},
}


@pytest.mark.parametrize("strategy_name,expected", list(STRATEGY_AFFINITIES.items()))
def test_strategy_regime_affinity(strategy_name: str, expected: dict) -> None:
    from chetak_strategies.registry import STRATEGY_REGISTRY

    cls = STRATEGY_REGISTRY[strategy_name]
    for regime, expected_val in expected.items():
        actual = cls.regime_affinity[regime]
        assert actual == expected_val, f"{strategy_name}.regime_affinity[{regime.value}] = {actual}, expected {expected_val}"


def test_momentum_strategies_suppressed_in_low_vol() -> None:
    from chetak_strategies.registry import STRATEGY_REGISTRY

    momentum = ["macd_momentum", "supertrend_follow", "bollinger_breakout", "vwap_momentum", "momentum_intraday"]
    for name in momentum:
        cls = STRATEGY_REGISTRY[name]
        assert cls.regime_affinity[MarketRegime.LOW_VOL_RANGE] <= 0.3, f"{name} LOW_VOL affinity too high"


def test_mean_reversion_boosted_in_low_vol() -> None:
    from chetak_strategies.registry import STRATEGY_REGISTRY

    reversion = ["stochastic_scalper", "vwap_reversion", "mean_reversion"]
    for name in reversion:
        cls = STRATEGY_REGISTRY[name]
        assert cls.regime_affinity[MarketRegime.LOW_VOL_RANGE] >= 1.0, f"{name} LOW_VOL affinity too low"
