"""Tests for ML AccuracyTracker — extracted from ModelServer (SRP)."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest


class TestAccuracyTracker:
    def test_record_correct_prediction(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("xgboost_signal_nifty",))
        tracker.record_outcome("xgboost_signal_nifty", predicted=0.8, actual=0.5)

        assert tracker.champion_predictions["xgboost_signal_nifty"] == 1
        assert tracker.champion_correct["xgboost_signal_nifty"] == 1
        assert tracker.champion_accuracy["xgboost_signal_nifty"] == 1.0

    def test_record_incorrect_prediction(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("xgboost_signal_nifty",))
        tracker.record_outcome("xgboost_signal_nifty", predicted=0.8, actual=-0.5)

        assert tracker.champion_predictions["xgboost_signal_nifty"] == 1
        assert tracker.champion_correct["xgboost_signal_nifty"] == 0
        assert tracker.champion_accuracy["xgboost_signal_nifty"] == 0.0

    def test_accuracy_cumulative(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("m1",))
        tracker.record_outcome("m1", predicted=0.8, actual=0.5)   # correct
        tracker.record_outcome("m1", predicted=-0.3, actual=-0.2) # correct
        tracker.record_outcome("m1", predicted=0.5, actual=-0.1)  # wrong

        assert tracker.champion_predictions["m1"] == 3
        assert tracker.champion_correct["m1"] == 2
        assert tracker.champion_accuracy["m1"] == pytest.approx(2 / 3)

    @pytest.mark.asyncio
    async def test_save_and_restore(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("m1",))
        tracker.record_outcome("m1", predicted=0.8, actual=0.5)
        tracker.record_outcome("m1", predicted=-0.3, actual=-0.2)

        # Save and restore via in-memory dict simulating Redis
        stored = {}
        async def mock_set(key, value, ex=None):
            stored[key] = value
        async def mock_get(key):
            return stored.get(key)

        mock_redis = AsyncMock()
        mock_redis.set = mock_set
        mock_redis.get = mock_get

        await tracker.save(mock_redis)

        tracker2 = AccuracyTracker(("m1",))
        await tracker2.restore(mock_redis)

        assert tracker2.champion_predictions["m1"] == 2
        assert tracker2.champion_correct["m1"] == 2
        assert tracker2.champion_accuracy["m1"] == 1.0

    def test_get_status(self) -> None:
        from src.ml.accuracy_tracker import AccuracyTracker

        tracker = AccuracyTracker(("m1",))
        tracker.record_outcome("m1", predicted=0.8, actual=0.5)

        status = tracker.get_status()
        assert "m1" in status
        assert status["m1"]["champion_predictions"] == 1
        assert status["m1"]["champion_accuracy"] == 1.0
