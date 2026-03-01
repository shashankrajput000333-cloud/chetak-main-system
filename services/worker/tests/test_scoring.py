"""Tests for proper scoring rules -- Brier score, log loss, calibration."""

from __future__ import annotations

import numpy as np
import pytest

from src.ml.scoring import (
    brier_score,
    calibration_error,
    compute_all_scores,
    log_loss_score,
)


class TestBrierScore:
    def test_perfect_predictions(self) -> None:
        y_true = np.array([0, 1, 2, 0, 1])
        y_proba = np.array([
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
        ])
        score = brier_score(y_true, y_proba)
        assert score == pytest.approx(0.0, abs=1e-6)

    def test_worst_predictions(self) -> None:
        y_true = np.array([0, 1])
        y_proba = np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])
        score = brier_score(y_true, y_proba)
        assert score > 0.5


class TestLogLoss:
    def test_perfect_is_zero(self) -> None:
        y_true = np.array([0, 1])
        y_proba = np.array([[0.99, 0.005, 0.005], [0.005, 0.99, 0.005]])
        score = log_loss_score(y_true, y_proba)
        assert score < 0.1

    def test_random_is_high(self) -> None:
        y_true = np.array([0, 1, 2])
        y_proba = np.full((3, 3), 1 / 3)
        score = log_loss_score(y_true, y_proba)
        assert score == pytest.approx(np.log(3), abs=0.01)


class TestCalibrationError:
    def test_well_calibrated(self) -> None:
        """Perfectly calibrated: confidence matches accuracy in each bin."""
        # With confidence = 1.0 on the true class, predictions are
        # 100% accurate and 100% confident -> ECE = 0.
        n = 100
        y_true = np.array([i % 3 for i in range(n)])
        y_proba = np.zeros((n, 3))
        y_proba[np.arange(n), y_true] = 1.0
        ece = calibration_error(y_true, y_proba, n_bins=10)
        assert ece < 0.05

    def test_miscalibrated_is_high(self) -> None:
        """Overconfident predictions have high ECE."""
        np.random.seed(42)
        n = 200
        y_true = np.random.randint(0, 3, n)
        # Claim 0.99 confidence on a random class (not necessarily correct)
        y_proba = np.full((n, 3), 0.005)
        random_pred = np.random.randint(0, 3, n)
        y_proba[np.arange(n), random_pred] = 0.99
        ece = calibration_error(y_true, y_proba, n_bins=10)
        # Random accuracy ~33% but confidence ~99% => large ECE
        assert ece > 0.3


class TestComputeAllScores:
    def test_returns_dict_with_all_metrics(self) -> None:
        y_true = np.array([0, 1, 2, 0])
        y_proba = np.array([
            [0.8, 0.1, 0.1],
            [0.1, 0.8, 0.1],
            [0.1, 0.1, 0.8],
            [0.7, 0.2, 0.1],
        ])
        scores = compute_all_scores(y_true, y_proba)
        assert "brier_score" in scores
        assert "log_loss" in scores
        assert "calibration_error" in scores
        assert "accuracy" in scores
