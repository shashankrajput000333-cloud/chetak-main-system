"""Tests for CorrelationMonitor."""
from __future__ import annotations

import pytest

from src.analytics.correlation_monitor import CorrelationMonitor, CorrelationPair


class TestCorrelationMonitor:
    def test_register_unregister(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.register("s2")
        assert len(mon._signals) == 2
        mon.unregister("s1")
        assert len(mon._signals) == 1

    def test_record_signal(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.record_signal("s1", 1.0)
        mon.record_signal("s1", -1.0)
        assert len(mon._signals["s1"]) == 2

    def test_record_signal_unregistered(self) -> None:
        mon = CorrelationMonitor()
        # Should not raise
        mon.record_signal("unknown", 1.0)

    def test_compute_correlations_too_few_samples(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.register("s2")
        for _ in range(3):
            mon.record_signal("s1", 1.0)
            mon.record_signal("s2", 1.0)
        pairs = mon.compute_correlations()
        assert len(pairs) == 1
        # Less than 5 samples -> correlation = 0
        assert pairs[0].correlation == 0.0

    def test_perfect_positive_correlation(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.register("s2")
        # Both buy/sell at same time
        for i in range(20):
            val = 1.0 if i % 2 == 0 else -1.0
            mon.record_signal("s1", val)
            mon.record_signal("s2", val)
        pairs = mon.compute_correlations()
        assert len(pairs) == 1
        assert pairs[0].correlation == pytest.approx(1.0)

    def test_perfect_negative_correlation(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.register("s2")
        for i in range(20):
            mon.record_signal("s1", 1.0 if i % 2 == 0 else -1.0)
            mon.record_signal("s2", -1.0 if i % 2 == 0 else 1.0)
        pairs = mon.compute_correlations()
        assert pairs[0].correlation == pytest.approx(-1.0)

    def test_zero_correlation(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.register("s2")
        # s1 = [1, 1, 1, ...], s2 = alternating -> no linear relationship with constant s1
        for i in range(20):
            mon.record_signal("s1", 1.0)
            mon.record_signal("s2", 1.0 if i % 2 == 0 else -1.0)
        pairs = mon.compute_correlations()
        # Constant s1 -> std=0 -> correlation=0
        assert pairs[0].correlation == pytest.approx(0.0)

    def test_check_alerts_high_correlation(self) -> None:
        mon = CorrelationMonitor(alert_threshold=0.8)
        mon.register("s1")
        mon.register("s2")
        for i in range(20):
            val = 1.0 if i % 2 == 0 else -1.0
            mon.record_signal("s1", val)
            mon.record_signal("s2", val)
        alerts = mon.check_alerts()
        assert len(alerts) == 1
        assert abs(alerts[0].correlation) >= 0.8

    def test_check_alerts_no_alert(self) -> None:
        mon = CorrelationMonitor(alert_threshold=0.8)
        mon.register("s1")
        mon.register("s2")
        for i in range(20):
            mon.record_signal("s1", 1.0)  # constant
            mon.record_signal("s2", 1.0 if i % 2 == 0 else -1.0)
        alerts = mon.check_alerts()
        assert len(alerts) == 0

    def test_diversification_score_perfectly_correlated(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.register("s2")
        for i in range(20):
            val = 1.0 if i % 2 == 0 else -1.0
            mon.record_signal("s1", val)
            mon.record_signal("s2", val)
        # Perfectly correlated -> div score = 0
        score = mon.diversification_score()
        assert score == pytest.approx(0.0)

    def test_diversification_score_no_strategies(self) -> None:
        mon = CorrelationMonitor()
        assert mon.diversification_score() == 1.0

    def test_three_strategy_pairs(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.register("s2")
        mon.register("s3")
        for i in range(10):
            mon.record_signal("s1", 1.0)
            mon.record_signal("s2", 1.0)
            mon.record_signal("s3", 1.0)
        pairs = mon.compute_correlations()
        # 3 strategies -> 3 pairs: (s1,s2), (s1,s3), (s2,s3)
        assert len(pairs) == 3

    def test_pearson_static_method(self) -> None:
        # Direct test of the Pearson implementation
        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [2.0, 4.0, 6.0, 8.0, 10.0]
        corr = CorrelationMonitor._pearson(x, y)
        assert corr == pytest.approx(1.0)

    def test_pearson_too_few_samples(self) -> None:
        assert CorrelationMonitor._pearson([1, 2], [3, 4]) == 0.0

    def test_record_tick_fills_zeros(self) -> None:
        mon = CorrelationMonitor()
        mon.register("s1")
        mon.record_signal("s1", 1.0)
        mon._tick_counter = 0
        mon.record_tick()
        # tick_counter is 1, len(signals) is 1 -> no padding needed
        assert len(mon._signals["s1"]) == 1
