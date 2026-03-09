"""Tests for DailyLearner self-learning feedback loop."""

from __future__ import annotations

from datetime import date

from src.ml.daily_learner import DailyLearner, TradeOutcome


class TestDailyLearner:
    """DailyLearner unit tests."""

    def test_accuracy_computed(self) -> None:
        """10 outcomes (8 correct, 2 wrong) -> accuracy=0.8."""
        learner = DailyLearner()
        outcomes = [
            TradeOutcome(predicted=1, actual=1) for _ in range(8)
        ] + [
            TradeOutcome(predicted=1, actual=0) for _ in range(2)
        ]
        result = learner.analyze(date(2026, 3, 9), outcomes)

        assert result.accuracy == 0.8
        assert result.total_trades == 10
        assert result.winning_trades == 8
        assert result.model_degraded is False

    def test_degradation_detection(self) -> None:
        """3 consecutive days below threshold -> is_degraded=True."""
        learner = DailyLearner(degradation_threshold=0.45, consecutive_days=3)
        bad_outcomes = [
            TradeOutcome(predicted=1, actual=0) for _ in range(8)
        ] + [
            TradeOutcome(predicted=1, actual=1) for _ in range(2)
        ]  # accuracy = 0.2

        for day_offset in range(3):
            result = learner.analyze(date(2026, 3, 7 + day_offset), bad_outcomes)

        assert result.model_degraded is True
        assert learner.is_degraded is True

    def test_retrain_triggered(self) -> None:
        """After consecutive bad days >= threshold, retrain is triggered."""
        learner = DailyLearner(degradation_threshold=0.45, consecutive_days=2)
        bad_outcomes = [
            TradeOutcome(predicted=1, actual=0) for _ in range(8)
        ] + [
            TradeOutcome(predicted=1, actual=1) for _ in range(2)
        ]  # accuracy = 0.2

        for day_offset in range(3):
            result = learner.analyze(date(2026, 3, 7 + day_offset), bad_outcomes)

        assert result.retrain_triggered is True

    def test_insights_generated(self) -> None:
        """Regime+strategy underperformance produces insight strings."""
        learner = DailyLearner()
        outcomes = [
            # 2 failures in high_vol / ema_crossover
            TradeOutcome(predicted=1, actual=0, regime="high_vol", strategy="ema_crossover"),
            TradeOutcome(predicted=1, actual=0, regime="high_vol", strategy="ema_crossover"),
            # 2 correct in low_vol / rsi_mean_reversion
            TradeOutcome(predicted=1, actual=1, regime="low_vol", strategy="rsi_mean_reversion"),
            TradeOutcome(predicted=0, actual=0, regime="low_vol", strategy="rsi_mean_reversion"),
        ]
        result = learner.analyze(date(2026, 3, 9), outcomes)

        assert len(result.insights) >= 1
        assert any("ema_crossover" in i and "high_vol" in i for i in result.insights)
        # low_vol/rsi should NOT appear (accuracy=1.0)
        assert not any("rsi_mean_reversion" in i for i in result.insights)
