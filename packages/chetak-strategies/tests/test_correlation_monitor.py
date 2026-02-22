"""Tests for CorrelationRiskMonitor (E6: Correlation Risk Monitor)."""
from __future__ import annotations

import math
from decimal import Decimal

import pytest

from chetak_strategies.risk.correlation_monitor import (
    ConcentrationWarning,
    CorrelationRiskMonitor,
)


class TestCorrelationRiskMonitor:
    def test_no_data_returns_zero_correlation(self) -> None:
        monitor = CorrelationRiskMonitor()
        assert monitor.get_correlation("A", "B") == 0.0

    def test_self_correlation_is_one(self) -> None:
        monitor = CorrelationRiskMonitor()
        assert monitor.get_correlation("A", "A") == 1.0

    def test_perfectly_correlated(self) -> None:
        monitor = CorrelationRiskMonitor(lookback=50, min_samples=5)
        # Two symbols moving in lockstep
        for i in range(30):
            monitor.update("A", Decimal(str(100 + i)))
            monitor.update("B", Decimal(str(200 + i * 2)))  # Same direction, different scale
        corr = monitor.get_correlation("A", "B")
        assert corr > 0.9

    def test_negatively_correlated(self) -> None:
        monitor = CorrelationRiskMonitor(lookback=100, min_samples=5)
        import math
        # Create anti-correlated returns: when A goes up, B goes down
        base_a = 100.0
        base_b = 200.0
        for i in range(50):
            delta = math.sin(i * 0.5) * 2.0  # oscillating move
            monitor.update("A", Decimal(str(round(base_a + delta, 2))))
            monitor.update("B", Decimal(str(round(base_b - delta, 2))))  # opposite
        corr = monitor.get_correlation("A", "B")
        assert corr < -0.5  # Strongly negative

    def test_uncorrelated(self) -> None:
        monitor = CorrelationRiskMonitor(lookback=50, min_samples=5)
        # Alternating patterns that shouldn't correlate well
        for i in range(30):
            monitor.update("A", Decimal(str(100 + (i % 3))))
            monitor.update("B", Decimal(str(200 + ((i * 7 + 3) % 5))))
        corr = monitor.get_correlation("A", "B")
        assert abs(corr) < 0.9  # Not strongly correlated

    def test_penalty_no_positions(self) -> None:
        monitor = CorrelationRiskMonitor()
        penalty = monitor.get_penalty("A", {})
        assert penalty == 1.0  # No penalty when no positions

    def test_penalty_with_high_correlation(self) -> None:
        monitor = CorrelationRiskMonitor(
            lookback=50, max_portfolio_correlation=0.7,
            warning_threshold=0.5, min_samples=5,
        )
        # Create highly correlated pair
        for i in range(30):
            monitor.update("A", Decimal(str(100 + i)))
            monitor.update("B", Decimal(str(200 + i)))
        positions = {"strat_1": ["B"]}
        penalty = monitor.get_penalty("A", positions)
        assert penalty < 1.0  # Should apply some penalty

    def test_penalty_with_uncorrelated(self) -> None:
        monitor = CorrelationRiskMonitor(lookback=50, min_samples=5)
        for i in range(30):
            monitor.update("A", Decimal(str(100 + (i % 2))))
            monitor.update("B", Decimal(str(200 + ((i + 1) % 2))))
        positions = {"strat_1": ["B"]}
        penalty = monitor.get_penalty("A", positions)
        # Low correlation should not penalize
        assert penalty >= 0.3

    def test_concentration_warnings(self) -> None:
        monitor = CorrelationRiskMonitor(
            lookback=50, max_portfolio_correlation=0.7,
            warning_threshold=0.5, min_samples=5,
        )
        for i in range(30):
            monitor.update("A", Decimal(str(100 + i)))
            monitor.update("B", Decimal(str(200 + i)))  # Perfectly correlated
        positions = {"strat_1": ["A"], "strat_2": ["B"]}
        warnings = monitor.check_portfolio_concentration(positions)
        assert len(warnings) > 0
        assert warnings[0].correlation > 0.5

    def test_concentration_no_warnings_for_uncorrelated(self) -> None:
        monitor = CorrelationRiskMonitor(
            lookback=50, max_portfolio_correlation=0.7,
            warning_threshold=0.8, min_samples=5,
        )
        # Very low-correlation data (flat prices)
        for i in range(30):
            monitor.update("A", Decimal("100"))
            monitor.update("B", Decimal("200"))
        positions = {"strat_1": ["A"], "strat_2": ["B"]}
        warnings = monitor.check_portfolio_concentration(positions)
        assert len(warnings) == 0

    def test_reset(self) -> None:
        monitor = CorrelationRiskMonitor()
        for i in range(20):
            monitor.update("A", Decimal(str(100 + i)))
        assert len(monitor._prices) == 1
        monitor.reset()
        assert len(monitor._prices) == 0

    def test_min_samples_required(self) -> None:
        monitor = CorrelationRiskMonitor(min_samples=20)
        for i in range(10):
            monitor.update("A", Decimal(str(100 + i)))
            monitor.update("B", Decimal(str(200 + i)))
        # Not enough samples
        corr = monitor.get_correlation("A", "B")
        assert corr == 0.0

    def test_pearson_static(self) -> None:
        # Test the static Pearson method directly
        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [2.0, 4.0, 6.0, 8.0, 10.0]
        corr = CorrelationRiskMonitor._pearson(x, y)
        assert abs(corr - 1.0) < 0.001
