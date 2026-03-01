"""Tests for BayesianHyperOptimizer -- Optuna-based hyperparameter tuning."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.hyperopt import BayesianHyperOptimizer, OptimizationResult


class TestBayesianHyperOptimizer:
    """XGBoost-based optimization tests."""

    @pytest.fixture(autouse=True)
    def _require_ml_deps(self) -> None:
        pytest.importorskip("optuna")
        pytest.importorskip("xgboost")

    def test_optimize_returns_result(self) -> None:
        optimizer = BayesianHyperOptimizer(model_type="xgboost", n_trials=5)
        rng = np.random.default_rng(42)
        X = rng.random((300, 5))
        y = rng.integers(0, 3, 300)
        result = optimizer.optimize(X, y)
        assert isinstance(result, OptimizationResult)
        assert result.best_params is not None
        assert result.best_score < 0  # negative log loss

    def test_optimize_with_cv(self) -> None:
        optimizer = BayesianHyperOptimizer(
            model_type="xgboost", n_trials=3, n_cv_splits=3
        )
        rng = np.random.default_rng(42)
        X = rng.random((300, 5))
        y = rng.integers(0, 3, 300)
        result = optimizer.optimize(X, y)
        assert result.n_trials == 3

    def test_result_has_study_history(self) -> None:
        optimizer = BayesianHyperOptimizer(model_type="xgboost", n_trials=5)
        rng = np.random.default_rng(42)
        X = rng.random((200, 5))
        y = rng.integers(0, 3, 200)
        result = optimizer.optimize(X, y)
        assert len(result.trial_history) == 5


class TestBayesianHyperOptimizerLightGBM:
    """LightGBM-based optimization tests."""

    @pytest.fixture(autouse=True)
    def _require_ml_deps(self) -> None:
        pytest.importorskip("optuna")
        pytest.importorskip("lightgbm")

    def test_optimize_lightgbm(self) -> None:
        optimizer = BayesianHyperOptimizer(model_type="lightgbm", n_trials=3)
        rng = np.random.default_rng(42)
        X = rng.random((200, 5))
        y = rng.integers(0, 3, 200)
        result = optimizer.optimize(X, y)
        assert result.best_params is not None
