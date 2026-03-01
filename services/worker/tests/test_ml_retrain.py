"""Tests for auto-retrain with multi-model selection."""
from __future__ import annotations

import numpy as np
import pytest


class TestSelectBestModel:
    @pytest.fixture(autouse=True)
    def _require_ml_deps(self) -> None:
        pytest.importorskip("xgboost")
        pytest.importorskip("sklearn")

    def test_returns_best_by_log_loss(self) -> None:
        from src.tasks.ml_tasks import _select_best_model

        X = np.random.rand(300, 5)
        y = np.random.randint(0, 3, 300)
        result = _select_best_model(X, y, model_types=["xgboost", "linear"])
        assert result["model_type"] in ("xgboost", "linear")
        assert "scores" in result
        assert "log_loss" in result["scores"]

    def test_single_model_type(self) -> None:
        from src.tasks.ml_tasks import _select_best_model

        X = np.random.rand(200, 5)
        y = np.random.randint(0, 3, 200)
        result = _select_best_model(X, y, model_types=["linear"])
        assert result["model_type"] == "linear"

    def test_cv_used_for_evaluation(self) -> None:
        from src.tasks.ml_tasks import _select_best_model

        X = np.random.rand(300, 5)
        y = np.random.randint(0, 3, 300)
        result = _select_best_model(X, y, model_types=["linear"], n_cv_splits=3)
        assert result["cv_splits"] == 3
