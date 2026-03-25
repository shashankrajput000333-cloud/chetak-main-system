"""Tests for per-regime win-rate tracking in PerformanceTracker."""
from __future__ import annotations

import pytest
from chetak_strategies.regime import MarketRegime

from src.analytics.performance_tracker import PerformanceTracker


@pytest.fixture
def tracker():
    return PerformanceTracker()


def test_record_regime_outcome(tracker):
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=False)
    wr = tracker.get_regime_win_rate("strat_1", MarketRegime.LOW_VOL_RANGE)
    assert wr is not None
    assert abs(wr - 2 / 3) < 0.01


def test_regime_win_rate_none_when_no_data(tracker):
    wr = tracker.get_regime_win_rate("strat_1", MarketRegime.TRENDING_UP)
    assert wr is None


def test_regime_win_rate_separate_per_strategy(tracker):
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    tracker.record_regime_outcome("strat_2", MarketRegime.LOW_VOL_RANGE, win=False)
    assert tracker.get_regime_win_rate("strat_1", MarketRegime.LOW_VOL_RANGE) == 1.0
    assert tracker.get_regime_win_rate("strat_2", MarketRegime.LOW_VOL_RANGE) == 0.0


def test_regime_win_rate_rolling_50(tracker):
    for _ in range(50):
        tracker.record_regime_outcome("strat_1", MarketRegime.TRENDING_UP, win=False)
    for _ in range(50):
        tracker.record_regime_outcome("strat_1", MarketRegime.TRENDING_UP, win=True)
    wr = tracker.get_regime_win_rate("strat_1", MarketRegime.TRENDING_UP)
    assert wr == 1.0


def test_regime_win_rate_separate_per_regime(tracker):
    tracker.record_regime_outcome("strat_1", MarketRegime.LOW_VOL_RANGE, win=True)
    tracker.record_regime_outcome("strat_1", MarketRegime.TRENDING_UP, win=False)
    assert tracker.get_regime_win_rate("strat_1", MarketRegime.LOW_VOL_RANGE) == 1.0
    assert tracker.get_regime_win_rate("strat_1", MarketRegime.TRENDING_UP) == 0.0
