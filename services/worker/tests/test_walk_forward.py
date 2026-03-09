"""Tests for walk-forward validation engine."""

from __future__ import annotations

import datetime as dt

from src.ml.walk_forward import (
    WalkForwardConfig,
    aggregate_sharpe,
    generate_windows,
    is_viable,
)


class TestWindowGeneration:
    """generate_windows produces correct rolling windows."""

    def test_window_generation(self) -> None:
        config = WalkForwardConfig(
            train_window_days=120, test_window_days=20, step_days=20
        )
        start = dt.date(2025, 9, 1)
        end = dt.date(2026, 3, 1)

        windows = generate_windows(start, end, config)

        # At least 3 windows in ~182 days with 120+20 window and 20-day step
        assert len(windows) >= 3

        for w in windows:
            # test_start strictly after train_end (1-day gap)
            assert w["test_start"] > w["train_end"]
            # test_end within bounds
            assert w["test_end"] <= end

        # No test overlap between consecutive windows
        for i in range(len(windows) - 1):
            assert windows[i + 1]["test_start"] > windows[i]["test_end"]

    def test_no_lookahead(self) -> None:
        config = WalkForwardConfig(
            train_window_days=120, test_window_days=20, step_days=20
        )
        start = dt.date(2025, 9, 1)
        end = dt.date(2026, 3, 1)

        windows = generate_windows(start, end, config)
        assert len(windows) > 0

        for w in windows:
            assert w["test_start"] > w["train_end"]
            assert w["test_end"] > w["test_start"]


class TestViability:
    """is_viable correctly classifies walk-forward results."""

    def test_viable_detection(self) -> None:
        good_sharpes = [0.8, 0.5, 0.6, 0.4, 0.7]
        assert is_viable(good_sharpes, min_aggregate_sharpe=0.3) is True

        bad_sharpes = [-0.2, 0.1, -0.5, 0.0, -0.3]
        assert is_viable(bad_sharpes, min_aggregate_sharpe=0.3) is False


class TestAggregateMetrics:
    """aggregate_sharpe computes correct mean."""

    def test_aggregate_metrics(self) -> None:
        sharpes = [0.5, 0.6, 0.7, 0.4, 0.8]
        result = aggregate_sharpe(sharpes)
        assert abs(result - 0.6) < 1e-9
