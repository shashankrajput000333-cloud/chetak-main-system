"""Tests for adjust_for_regime() implementations across all strategies."""
from __future__ import annotations

import pytest

import chetak_strategies.builtin  # noqa: F401 — triggers @register_strategy
from chetak_strategies.regime import MarketRegime
from chetak_strategies.registry import STRATEGY_REGISTRY

ALL_STRATEGY_NAMES = [
    "ema_crossover",
    "macd_momentum",
    "supertrend_follow",
    "stochastic_scalper",
    "vwap_reversion",
    "vwap_momentum",
    "bollinger_breakout",
    "rsi_adx_trend",
    "mean_reversion",
    "momentum_intraday",
    "ml_signal",
]

# Strategies that have crisis-disable behavior (via _disabled or _crisis_disabled)
CRISIS_DISABLE_NAMES = [
    "macd_momentum",
    "supertrend_follow",
    "stochastic_scalper",
    "vwap_reversion",
    "vwap_momentum",
    "bollinger_breakout",
    "rsi_adx_trend",
    "mean_reversion",
    "ml_signal",
]


@pytest.mark.parametrize("name", CRISIS_DISABLE_NAMES)
def test_crisis_disables_strategy(name: str) -> None:
    """Strategies with crisis-disable should be disabled in CRISIS."""
    cls = STRATEGY_REGISTRY[name]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.CRISIS, hurst=0.5)
    disabled = getattr(strategy, "_crisis_disabled", None) or getattr(
        strategy, "_disabled", None
    )
    assert disabled is True, f"{name} not disabled in CRISIS"


@pytest.mark.parametrize("name", CRISIS_DISABLE_NAMES)
def test_trending_up_not_disabled(name: str) -> None:
    """Strategies should NOT be disabled in TRENDING_UP."""
    cls = STRATEGY_REGISTRY[name]
    strategy = cls()
    strategy.config = None
    # First set crisis to set _disabled, then un-set it
    strategy.adjust_for_regime(MarketRegime.CRISIS, hurst=0.5)
    strategy.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.5)
    disabled = getattr(strategy, "_crisis_disabled", None) or getattr(
        strategy, "_disabled", None
    )
    assert not disabled, f"{name} unexpectedly disabled in TRENDING_UP"


@pytest.mark.parametrize("name", ALL_STRATEGY_NAMES)
def test_all_strategies_have_adjust_for_regime(name: str) -> None:
    """All 11 strategies should override adjust_for_regime."""
    cls = STRATEGY_REGISTRY[name]
    strategy = cls()
    strategy.config = None
    # Should not raise -- all strategies implement adjust_for_regime
    strategy.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.5)


def test_macd_widens_periods_in_low_vol() -> None:
    """MACD should widen periods in LOW_VOL_RANGE."""
    cls = STRATEGY_REGISTRY["macd_momentum"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._fast_period > 12
    assert strategy._slow_period > 26


def test_macd_tightens_periods_in_trending() -> None:
    """MACD should tighten periods in TRENDING_UP."""
    cls = STRATEGY_REGISTRY["macd_momentum"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.6)
    assert strategy._fast_period < 12
    assert strategy._slow_period < 26


def test_stochastic_tightens_bands_in_low_vol() -> None:
    """Stochastic should tighten bands (lower oversold, higher overbought) in LOW_VOL."""
    cls = STRATEGY_REGISTRY["stochastic_scalper"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._oversold < 20
    assert strategy._overbought > 80


def test_stochastic_widens_bands_in_trending() -> None:
    """Stochastic should widen bands in TRENDING_UP."""
    cls = STRATEGY_REGISTRY["stochastic_scalper"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.6)
    assert strategy._oversold > 20
    assert strategy._overbought < 80


def test_rsi_adx_lowers_threshold_in_low_vol() -> None:
    """RSI-ADX should lower ADX threshold in LOW_VOL_RANGE."""
    cls = STRATEGY_REGISTRY["rsi_adx_trend"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._adx_threshold < 25


def test_vwap_reversion_tightens_in_low_vol() -> None:
    """VWAP reversion should reduce multiplier in LOW_VOL_RANGE."""
    cls = STRATEGY_REGISTRY["vwap_reversion"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._vwap_std_multiplier < 2.0


def test_vwap_reversion_widens_in_trending() -> None:
    """VWAP reversion should increase multiplier in TRENDING_UP."""
    cls = STRATEGY_REGISTRY["vwap_reversion"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.6)
    assert strategy._vwap_std_multiplier > 2.0


def test_bollinger_breakout_higher_vol_in_low_vol() -> None:
    """Bollinger breakout should require more volume in LOW_VOL_RANGE."""
    cls = STRATEGY_REGISTRY["bollinger_breakout"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._volume_mult > 1.2


def test_ml_signal_raises_threshold_in_low_vol() -> None:
    """ML signal should raise confidence threshold in LOW_VOL_RANGE."""
    cls = STRATEGY_REGISTRY["ml_signal"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._confidence_threshold > 0.6


def test_vwap_momentum_raises_threshold_in_low_vol() -> None:
    """VWAP momentum should raise momentum threshold in LOW_VOL_RANGE."""
    cls = STRATEGY_REGISTRY["vwap_momentum"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._momentum_threshold > 0.0


def test_supertrend_adjusts_in_low_vol() -> None:
    """Supertrend should increase candle_ticks and multiplier in LOW_VOL_RANGE."""
    cls = STRATEGY_REGISTRY["supertrend_follow"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.LOW_VOL_RANGE, hurst=0.4)
    assert strategy._candle_ticks > 10
    assert strategy._multiplier > 3.0


def test_supertrend_tighter_in_trending() -> None:
    """Supertrend should lower multiplier in TRENDING_UP."""
    cls = STRATEGY_REGISTRY["supertrend_follow"]
    strategy = cls()
    strategy.config = None
    strategy.adjust_for_regime(MarketRegime.TRENDING_UP, hurst=0.6)
    assert strategy._multiplier < 3.0
