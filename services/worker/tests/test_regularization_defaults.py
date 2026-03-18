"""Tests for financial regularization defaults on ML trainers.

Verifies that LightGBM and XGBoost have anti-overfitting defaults:
min_leaf >= 20, feature subsampling, L1/L2 regularization, bagging.
Also tests that early stopping works via eval_set kwarg.

QCLAW: Q-Logic layer test (ML model configuration).
"""
from __future__ import annotations

import numpy as np
import pytest


def test_lightgbm_has_regularization_defaults() -> None:
    lgb = pytest.importorskip("lightgbm")  # noqa: F841
    from src.ml.model_registry import LightGBMTrainer

    params = LightGBMTrainer().default_params()
    assert params.get("min_data_in_leaf", 0) >= 20, "min_data_in_leaf too low"
    assert params.get("feature_fraction", 1.0) <= 0.8, "feature_fraction not set"
    assert params.get("lambda_l1", 0) > 0, "L1 regularization not set"
    assert params.get("lambda_l2", 0) > 0, "L2 regularization not set"
    assert params.get("bagging_fraction", 1.0) < 1.0, "bagging not enabled"


def test_xgboost_has_regularization_defaults() -> None:
    xgb = pytest.importorskip("xgboost")  # noqa: F841
    from src.ml.model_registry import XGBoostTrainer

    params = XGBoostTrainer().default_params()
    assert params.get("min_child_weight", 0) >= 20, "min_child_weight too low"
    assert params.get("colsample_bytree", 1.0) <= 0.8, "feature subsampling not set"
    assert params.get("reg_alpha", 0) > 0, "L1 not set"
    assert params.get("reg_lambda", 0) > 0, "L2 not set"
    assert params.get("subsample", 1.0) < 1.0, "row subsampling not set"


def test_protocol_accepts_eval_set() -> None:
    """ModelTrainerProtocol.train() should accept optional eval_set kwarg."""
    import inspect

    from src.ml.model_registry import ModelTrainerProtocol

    sig = inspect.signature(ModelTrainerProtocol.train)
    param_names = list(sig.parameters.keys())
    assert "eval_set" in param_names, (
        f"eval_set not in Protocol.train() signature: {param_names}"
    )


def test_early_stopping_reduces_iterations() -> None:
    """With noise data, early stopping should halt before max iterations."""
    lgb = pytest.importorskip("lightgbm")  # noqa: F841
    from src.ml.model_registry import LightGBMTrainer

    rng = np.random.default_rng(42)
    X = rng.standard_normal((1000, 20))
    y = rng.integers(0, 3, 1000)
    X_train, X_val = X[:800], X[800:]
    y_train, y_val = y[:800], y[800:]

    trainer = LightGBMTrainer()
    model = trainer.train(X_train, y_train, eval_set=[(X_val, y_val)])
    # With pure noise + early stopping callback, should stop well before 500
    assert model.n_estimators_ < 400, "Model didn't early-stop on noise data"
    # Verify best_iteration_ is set (proves early stopping was active)
    assert hasattr(model, "best_iteration_"), "early_stopping callback not active"


def test_xgboost_accepts_eval_set() -> None:
    """XGBoost trainer should accept eval_set without error."""
    xgb = pytest.importorskip("xgboost")  # noqa: F841
    from src.ml.model_registry import XGBoostTrainer

    rng = np.random.default_rng(42)
    X = rng.standard_normal((200, 10))
    y = rng.integers(0, 3, 200)
    X_train, X_val = X[:160], X[160:]
    y_train, y_val = y[:160], y[160:]

    trainer = XGBoostTrainer()
    model = trainer.train(X_train, y_train, eval_set=[(X_val, y_val)])
    assert model is not None


def test_linear_ignores_eval_set() -> None:
    """Linear trainer should work fine with eval_set (just ignores it)."""
    from src.ml.model_registry import LinearTrainer

    rng = np.random.default_rng(42)
    X = rng.standard_normal((200, 10))
    y = rng.integers(0, 3, 200)

    trainer = LinearTrainer()
    model = trainer.train(X, y, eval_set=[(X[:50], y[:50])])
    assert model is not None
