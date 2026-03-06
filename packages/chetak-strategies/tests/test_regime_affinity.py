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
