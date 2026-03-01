"""Tests for multi-model trainer registry."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.model_registry import ModelTrainerRegistry, get_trainer, list_trainers


class TestModelRegistry:
    """Registry lookup and listing tests (no ML deps required)."""

    def test_xgboost_registered(self) -> None:
        assert "xgboost" in list_trainers()

    def test_lightgbm_registered(self) -> None:
        assert "lightgbm" in list_trainers()

    def test_catboost_registered(self) -> None:
        pytest.importorskip("catboost")
        assert "catboost" in list_trainers()

    def test_linear_registered(self) -> None:
        assert "linear" in list_trainers()

    def test_get_unknown_raises(self) -> None:
        with pytest.raises(KeyError):
            get_trainer("nonexistent")

    def test_registry_list_returns_strings(self) -> None:
        names = list_trainers()
        assert all(isinstance(n, str) for n in names)
        assert len(names) >= 3  # at least xgboost, lightgbm, linear

    def test_standalone_registry_instance(self) -> None:
        reg = ModelTrainerRegistry()
        assert reg.list() == []


class TestXGBoostTrainer:
    """XGBoost trainer tests -- train tests require xgboost installed."""

    def test_default_params(self) -> None:
        trainer = get_trainer("xgboost")
        params = trainer.default_params()
        assert "n_estimators" in params
        assert "max_depth" in params

    def test_name(self) -> None:
        assert get_trainer("xgboost").name == "xgboost"

    def test_train_and_predict(self) -> None:
        pytest.importorskip("xgboost")
        trainer = get_trainer("xgboost")
        rng = np.random.default_rng(42)
        X = rng.random((200, 5))
        y = rng.integers(0, 3, 200)
        model = trainer.train(X, y)
        preds = model.predict(X[:10])
        assert preds.shape == (10,)

    def test_train_with_custom_params(self) -> None:
        pytest.importorskip("xgboost")
        trainer = get_trainer("xgboost")
        rng = np.random.default_rng(42)
        X = rng.random((200, 5))
        y = rng.integers(0, 3, 200)
        model = trainer.train(X, y, params={"n_estimators": 50, "max_depth": 2})
        preds = model.predict(X[:5])
        assert preds.shape == (5,)


class TestLightGBMTrainer:
    """LightGBM trainer tests -- train tests require lightgbm installed."""

    def test_default_params(self) -> None:
        trainer = get_trainer("lightgbm")
        params = trainer.default_params()
        assert "n_estimators" in params
        assert "verbose" in params

    def test_name(self) -> None:
        assert get_trainer("lightgbm").name == "lightgbm"

    def test_train_and_predict(self) -> None:
        pytest.importorskip("lightgbm")
        trainer = get_trainer("lightgbm")
        rng = np.random.default_rng(42)
        X = rng.random((200, 5))
        y = rng.integers(0, 3, 200)
        model = trainer.train(X, y)
        preds = model.predict(X[:10])
        assert len(preds) == 10


class TestCatBoostTrainer:
    """CatBoost trainer tests -- all tests require catboost installed."""

    @pytest.fixture(autouse=True)
    def _require_catboost(self) -> None:
        pytest.importorskip("catboost")

    def test_default_params(self) -> None:
        trainer = get_trainer("catboost")
        params = trainer.default_params()
        assert "iterations" in params
        assert "depth" in params

    def test_name(self) -> None:
        assert get_trainer("catboost").name == "catboost"

    def test_train_and_predict(self) -> None:
        trainer = get_trainer("catboost")
        rng = np.random.default_rng(42)
        X = rng.random((200, 5))
        y = rng.integers(0, 3, 200)
        model = trainer.train(X, y)
        preds = model.predict(X[:10])
        assert len(preds) == 10


class TestLinearTrainer:
    """Linear (LogisticRegression) trainer tests -- require scikit-learn."""

    def test_default_params(self) -> None:
        trainer = get_trainer("linear")
        params = trainer.default_params()
        assert "max_iter" in params

    def test_name_property(self) -> None:
        trainer = get_trainer("linear")
        assert trainer.name == "linear"

    def test_train_and_predict(self) -> None:
        pytest.importorskip("sklearn")
        trainer = get_trainer("linear")
        rng = np.random.default_rng(42)
        X = rng.random((200, 5))
        y = rng.integers(0, 3, 200)
        model = trainer.train(X, y)
        preds = model.predict(X[:10])
        assert preds.shape == (10,)
