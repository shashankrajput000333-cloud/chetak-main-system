"""Tests for StrategyStatValidator -- rolling chi-squared gate."""
from __future__ import annotations

import pytest

from src.analytics.stat_validator import StrategyStatValidator, ValidationResult


class TestInsufficientData:
    """When a strategy has fewer signals than min_signals, pass through."""

    def test_empty_history_returns_multiplier_1(self) -> None:
        v = StrategyStatValidator()
        assert v.get_multiplier("strat_a") == 1.0

    def test_below_min_signals_returns_multiplier_1(self) -> None:
        v = StrategyStatValidator(min_signals=30)
        # Record only 10 outcomes (all correct)
        for _ in range(10):
            v.record_outcome("strat_a", signal_direction=1, actual_return=100.0)
        assert v.get_multiplier("strat_a") == 1.0

    def test_insufficient_data_result_fields(self) -> None:
        v = StrategyStatValidator(min_signals=30)
        result = v.validate("strat_a")
        assert result.total_signals == 0
        assert result.correct_signals == 0
        assert result.accuracy == 0.0
        assert result.chi_squared == 0.0
        assert result.p_value == 1.0
        assert result.is_significant is False
        assert result.multiplier == 1.0


class TestRandomPerformance:
    """50% accuracy should NOT be statistically significant."""

    def test_50pct_accuracy_100_signals_penalized(self) -> None:
        v = StrategyStatValidator(min_signals=30)
        # 50 correct, 50 wrong
        for i in range(100):
            correct = i % 2 == 0
            direction = 1
            ret = 10.0 if correct else -10.0
            v.record_outcome("strat_a", signal_direction=direction, actual_return=ret)
        result = v.validate("strat_a")
        assert result.total_signals == 100
        assert result.accuracy == pytest.approx(0.5, abs=0.01)
        assert result.chi_squared == pytest.approx(0.0, abs=0.1)
        assert result.p_value > 0.05  # Not significant
        assert result.is_significant is False
        assert result.multiplier == 0.5  # Penalized

    def test_45pct_accuracy_penalized(self) -> None:
        v = StrategyStatValidator(min_signals=30)
        for i in range(100):
            correct = i < 45
            direction = 1
            ret = 10.0 if correct else -10.0
            v.record_outcome("strat_a", signal_direction=direction, actual_return=ret)
        result = v.validate("strat_a")
        assert result.accuracy == pytest.approx(0.45, abs=0.01)
        assert result.multiplier == 0.5


class TestStrongPerformance:
    """High accuracy should be statistically significant."""

    def test_70pct_accuracy_100_signals_passes(self) -> None:
        v = StrategyStatValidator(min_signals=30)
        for i in range(100):
            correct = i < 70
            direction = 1
            ret = 10.0 if correct else -10.0
            v.record_outcome("strat_a", signal_direction=direction, actual_return=ret)
        result = v.validate("strat_a")
        assert result.accuracy == pytest.approx(0.70, abs=0.01)
        assert result.p_value < 0.05
        assert result.is_significant is True
        assert result.multiplier == 1.0

    def test_100pct_accuracy_passes(self) -> None:
        v = StrategyStatValidator(min_signals=30)
        for _ in range(50):
            v.record_outcome("strat_a", signal_direction=1, actual_return=10.0)
        result = v.validate("strat_a")
        assert result.accuracy == 1.0
        assert result.p_value < 0.001
        assert result.is_significant is True
        assert result.multiplier == 1.0

    def test_0pct_accuracy_is_significant(self) -> None:
        """0% accuracy is also statistically different from 50%."""
        v = StrategyStatValidator(min_signals=30)
        for _ in range(50):
            v.record_outcome("strat_a", signal_direction=1, actual_return=-10.0)
        result = v.validate("strat_a")
        assert result.accuracy == 0.0
        # Still significant (deviation from random, just in wrong direction)
        assert result.is_significant is True
        assert result.multiplier == 1.0


class TestRollingWindow:
    """Old signals should drop out of the rolling window."""

    def test_old_signals_drop_out(self) -> None:
        v = StrategyStatValidator(window_size=50, min_signals=30)
        # Fill with 50 correct signals
        for _ in range(50):
            v.record_outcome("strat_a", signal_direction=1, actual_return=10.0)
        r1 = v.validate("strat_a")
        assert r1.accuracy == 1.0
        assert r1.is_significant is True

        # Now add 50 wrong signals -- all correct ones are pushed out
        for _ in range(50):
            v.record_outcome("strat_a", signal_direction=1, actual_return=-10.0)
        r2 = v.validate("strat_a")
        assert r2.accuracy == 0.0  # All wrong in window
        # 0% is statistically different from 50%
        assert r2.is_significant is True


class TestPerStrategyIndependence:
    """Each strategy should be tracked independently."""

    def test_independent_strategies(self) -> None:
        v = StrategyStatValidator(min_signals=30)
        # strat_a: 70% accuracy (significant)
        for i in range(100):
            correct = i < 70
            v.record_outcome("strat_a", signal_direction=1, actual_return=10.0 if correct else -10.0)
        # strat_b: 50% accuracy (not significant)
        for i in range(100):
            correct = i % 2 == 0
            v.record_outcome("strat_b", signal_direction=1, actual_return=10.0 if correct else -10.0)

        assert v.get_multiplier("strat_a") == 1.0  # Significant
        assert v.get_multiplier("strat_b") == 0.5  # Not significant


class TestRecordOutcome:
    """Verify correct direction detection."""

    def test_buy_positive_return_is_correct(self) -> None:
        v = StrategyStatValidator(min_signals=1)
        v.record_outcome("s", signal_direction=1, actual_return=5.0)
        result = v.validate("s")
        assert result.correct_signals == 1

    def test_buy_negative_return_is_wrong(self) -> None:
        v = StrategyStatValidator(min_signals=1)
        v.record_outcome("s", signal_direction=1, actual_return=-5.0)
        result = v.validate("s")
        assert result.correct_signals == 0

    def test_sell_negative_return_is_correct(self) -> None:
        v = StrategyStatValidator(min_signals=1)
        v.record_outcome("s", signal_direction=-1, actual_return=-5.0)
        result = v.validate("s")
        assert result.correct_signals == 1

    def test_sell_positive_return_is_wrong(self) -> None:
        v = StrategyStatValidator(min_signals=1)
        v.record_outcome("s", signal_direction=-1, actual_return=5.0)
        result = v.validate("s")
        assert result.correct_signals == 0


class TestReset:
    """Reset should clear history."""

    def test_reset_single_strategy(self) -> None:
        v = StrategyStatValidator(min_signals=1)
        v.record_outcome("a", signal_direction=1, actual_return=10.0)
        v.record_outcome("b", signal_direction=1, actual_return=10.0)
        v.reset("a")
        assert v.validate("a").total_signals == 0
        assert v.validate("b").total_signals == 1

    def test_reset_all_strategies(self) -> None:
        v = StrategyStatValidator(min_signals=1)
        v.record_outcome("a", signal_direction=1, actual_return=10.0)
        v.record_outcome("b", signal_direction=1, actual_return=10.0)
        v.reset()
        assert v.validate("a").total_signals == 0
        assert v.validate("b").total_signals == 0


class TestValidationResultFields:
    """Validate all ValidationResult fields are populated."""

    def test_full_result_populated(self) -> None:
        v = StrategyStatValidator(min_signals=30)
        for i in range(60):
            correct = i < 42  # 70% accuracy
            v.record_outcome("s", signal_direction=1, actual_return=10.0 if correct else -10.0)
        result = v.validate("s")
        assert isinstance(result, ValidationResult)
        assert result.strategy_id == "s"
        assert result.total_signals == 60
        assert result.correct_signals == 42
        assert result.accuracy == pytest.approx(0.7, abs=0.01)
        assert result.chi_squared > 0
        assert 0 <= result.p_value <= 1
        assert isinstance(result.is_significant, bool)
        assert result.multiplier in (0.5, 1.0)


class TestCustomConfig:
    """Verify custom configuration works."""

    def test_custom_window_size(self) -> None:
        v = StrategyStatValidator(window_size=10)
        assert v.window_size == 10
        # Fill with 15 signals (5 should drop)
        for _ in range(15):
            v.record_outcome("s", signal_direction=1, actual_return=10.0)
        assert v.validate("s").total_signals == 10

    def test_custom_min_signals(self) -> None:
        v = StrategyStatValidator(min_signals=5)
        assert v.min_signals == 5
        for _ in range(4):
            v.record_outcome("s", signal_direction=1, actual_return=10.0)
        assert v.get_multiplier("s") == 1.0  # Still not enough
        v.record_outcome("s", signal_direction=1, actual_return=10.0)
        # Now enough (5 signals, all correct, should be significant)
        assert v.get_multiplier("s") == 1.0  # 100% accuracy is significant

    def test_custom_alpha(self) -> None:
        v = StrategyStatValidator(min_signals=30, alpha=0.01)
        assert v.alpha == 0.01
        # 60% accuracy over 100 signals -- significant at 0.05 but maybe not at 0.01
        for i in range(100):
            correct = i < 60
            v.record_outcome("s", signal_direction=1, actual_return=10.0 if correct else -10.0)
        result = v.validate("s")
        # With 60/100, chi2 = (60-50)^2/50 + (40-50)^2/50 = 4.0
        # p-value for chi2=4.0 df=1 is about 0.0455
        # At alpha=0.01, this is NOT significant
        assert result.chi_squared == pytest.approx(4.0, abs=0.01)
        assert result.p_value > 0.01
        assert result.is_significant is False

    def test_custom_penalty(self) -> None:
        v = StrategyStatValidator(min_signals=30, penalty_multiplier=0.3)
        for i in range(100):
            correct = i % 2 == 0  # 50% accuracy
            v.record_outcome("s", signal_direction=1, actual_return=10.0 if correct else -10.0)
        assert v.get_multiplier("s") == 0.3


class TestGetAllValidations:
    """Test getting validations for all tracked strategies."""

    def test_get_all_validations(self) -> None:
        v = StrategyStatValidator(min_signals=1)
        v.record_outcome("a", signal_direction=1, actual_return=10.0)
        v.record_outcome("b", signal_direction=1, actual_return=-10.0)
        results = v.get_all_validations()
        assert len(results) == 2
        ids = {r.strategy_id for r in results}
        assert ids == {"a", "b"}


class TestPValueBoundaries:
    """Test p-value computation at different sample sizes and accuracies."""

    def test_p_value_decreases_with_sample_size(self) -> None:
        """Same accuracy (60%) but more samples -> lower p-value."""
        results = []
        for n in [50, 100, 200]:
            v = StrategyStatValidator(min_signals=30)
            correct_count = int(n * 0.6)
            for i in range(n):
                correct = i < correct_count
                v.record_outcome("s", signal_direction=1, actual_return=10.0 if correct else -10.0)
            results.append(v.validate("s"))
        # p-values should be monotonically decreasing
        assert results[0].p_value > results[1].p_value
        assert results[1].p_value > results[2].p_value

    def test_chi2_sf_zero(self) -> None:
        """chi2 = 0 should give p-value = 1."""
        assert StrategyStatValidator._chi2_sf(0.0) == 1.0

    def test_chi2_sf_negative(self) -> None:
        """Negative chi2 should give p-value = 1."""
        assert StrategyStatValidator._chi2_sf(-1.0) == 1.0

    def test_chi2_sf_large(self) -> None:
        """Very large chi2 should give p-value near 0."""
        p = StrategyStatValidator._chi2_sf(100.0)
        assert p < 1e-10

    def test_chi2_sf_known_value(self) -> None:
        """Chi2 = 3.841 at df=1 is the 0.05 critical value."""
        p = StrategyStatValidator._chi2_sf(3.841)
        assert p == pytest.approx(0.05, abs=0.005)

    def test_chi2_sf_unsupported_df(self) -> None:
        """df != 1 should raise NotImplementedError."""
        with pytest.raises(NotImplementedError):
            StrategyStatValidator._chi2_sf(5.0, df=2)


class TestFrozenDataclass:
    """ValidationResult should be immutable."""

    def test_validation_result_is_frozen(self) -> None:
        result = ValidationResult(
            strategy_id="s", total_signals=10, correct_signals=5,
            accuracy=0.5, chi_squared=0.0, p_value=1.0,
            is_significant=False, multiplier=1.0,
        )
        with pytest.raises(AttributeError):
            result.multiplier = 0.5  # type: ignore[misc]
