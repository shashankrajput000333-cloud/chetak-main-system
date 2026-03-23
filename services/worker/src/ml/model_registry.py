"""Multi-model trainer registry -- unified interface for ML frameworks.

Each trainer wraps a specific ML framework (XGBoost, LightGBM, CatBoost,
sklearn Linear) with consistent train/predict interface.  Task 12 iterates
over registered trainers to find the best model per symbol.

QCLAW: Q-Logic layer (numpy + sklearn only, no infra imports).
"""
from __future__ import annotations

import logging
from typing import Any, Protocol, runtime_checkable

import numpy as np

logger = logging.getLogger(__name__)

__all__ = ["ModelTrainerProtocol", "ModelTrainerRegistry", "get_trainer", "list_trainers"]


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class ModelTrainerProtocol(Protocol):
    """Unified model trainer interface."""

    @property
    def name(self) -> str: ...

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        params: dict[str, Any] | None = None,
        *,
        eval_set: list[tuple[np.ndarray, np.ndarray]] | None = None,
    ) -> Any: ...

    def default_params(self) -> dict[str, Any]: ...


# ---------------------------------------------------------------------------
# Trainer implementations
# ---------------------------------------------------------------------------


class XGBoostTrainer:
    """XGBoost gradient-boosted tree classifier."""

    @property
    def name(self) -> str:
        return "xgboost"

    def default_params(self) -> dict[str, Any]:
        return {
            "n_estimators": 500,
            "max_depth": 4,
            "min_child_weight": 30,
            "learning_rate": 0.05,
            "colsample_bytree": 0.7,
            "subsample": 0.8,
            "reg_alpha": 0.5,
            "reg_lambda": 0.5,
            "objective": "multi:softmax",
            "eval_metric": "mlogloss",
            "verbosity": 0,
            "use_label_encoder": False,
        }

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        params: dict[str, Any] | None = None,
        *,
        eval_set: list[tuple[np.ndarray, np.ndarray]] | None = None,
    ) -> Any:
        import xgboost as xgb

        merged = {**self.default_params(), **(params or {})}
        num_class = int(np.max(y)) + 1
        merged.setdefault("num_class", num_class)
        if eval_set is not None:
            merged["early_stopping_rounds"] = 50
        model = xgb.XGBClassifier(**merged)
        model.fit(X, y, eval_set=eval_set or None, verbose=False)
        return model


class LightGBMTrainer:
    """LightGBM gradient-boosted tree classifier."""

    @property
    def name(self) -> str:
        return "lightgbm"

    def default_params(self) -> dict[str, Any]:
        return {
            "n_estimators": 500,
            "max_depth": 4,
            "num_leaves": 15,
            "min_data_in_leaf": 30,
            "learning_rate": 0.05,
            "feature_fraction": 0.7,
            "bagging_fraction": 0.8,
            "bagging_freq": 1,
            "lambda_l1": 0.5,
            "lambda_l2": 0.5,
            "verbose": -1,
        }

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        params: dict[str, Any] | None = None,
        *,
        eval_set: list[tuple[np.ndarray, np.ndarray]] | None = None,
    ) -> Any:
        import lightgbm as lgb

        merged = {**self.default_params(), **(params or {})}
        model = lgb.LGBMClassifier(**merged)
        fit_kwargs: dict[str, Any] = {}
        if eval_set is not None:
            fit_kwargs["eval_set"] = eval_set
            fit_kwargs["callbacks"] = [lgb.early_stopping(stopping_rounds=50)]
        model.fit(X, y, **fit_kwargs)
        return model


class CatBoostTrainer:
    """CatBoost gradient-boosted tree classifier.

    CatBoost may not be installed in all environments -- registration is
    guarded by a try/except at module level.
    """

    @property
    def name(self) -> str:
        return "catboost"

    def default_params(self) -> dict[str, Any]:
        return {
            "iterations": 500,
            "depth": 4,
            "learning_rate": 0.05,
            "l2_leaf_reg": 3.0,
            "min_data_in_leaf": 30,
            "verbose": 0,
        }

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        params: dict[str, Any] | None = None,
        *,
        eval_set: list[tuple[np.ndarray, np.ndarray]] | None = None,
    ) -> Any:
        from catboost import CatBoostClassifier

        merged = {**self.default_params(), **(params or {})}
        if eval_set is not None:
            merged["early_stopping_rounds"] = 50
        model = CatBoostClassifier(**merged)
        fit_kwargs: dict[str, Any] = {}
        if eval_set is not None:
            fit_kwargs["eval_set"] = eval_set
        model.fit(X, y, **fit_kwargs)
        return model


class LinearTrainer:
    """Logistic regression with StandardScaler pipeline."""

    @property
    def name(self) -> str:
        return "linear"

    def default_params(self) -> dict[str, Any]:
        return {
            "max_iter": 1000,
        }

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        params: dict[str, Any] | None = None,
        *,
        eval_set: list[tuple[np.ndarray, np.ndarray]] | None = None,
    ) -> Any:
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler

        # eval_set ignored — no early stopping for linear models
        merged = {**self.default_params(), **(params or {})}
        pipeline = Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(**merged)),
        ])
        pipeline.fit(X, y)
        return pipeline


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class ModelTrainerRegistry:
    """Registry of model trainers."""

    def __init__(self) -> None:
        self._trainers: dict[str, ModelTrainerProtocol] = {}

    def register(self, trainer: ModelTrainerProtocol) -> None:
        self._trainers[trainer.name] = trainer
        logger.debug("Registered model trainer: %s", trainer.name)

    def get(self, name: str) -> ModelTrainerProtocol:
        if name not in self._trainers:
            raise KeyError(
                f"Unknown model trainer: {name}. "
                f"Available: {list(self._trainers.keys())}"
            )
        return self._trainers[name]

    def list(self) -> list[str]:
        return list(self._trainers.keys())


# ---------------------------------------------------------------------------
# Module-level singleton -- auto-populated on import
# ---------------------------------------------------------------------------

_registry = ModelTrainerRegistry()
_registry.register(XGBoostTrainer())
_registry.register(LightGBMTrainer())
_registry.register(LinearTrainer())

# CatBoost: optional heavy dependency, may not be installed
try:
    import catboost as _cb  # noqa: F401

    _registry.register(CatBoostTrainer())
except ImportError:
    logger.info("CatBoost not available, skipping registration")


try:
    from .transformer_trainer import TransformerTrainer

    _registry.register(TransformerTrainer())
except ImportError:
    logger.debug("PyTorch not available — TransformerTrainer not registered")


def get_trainer(name: str) -> ModelTrainerProtocol:
    """Get a trainer by name from the global registry."""
    return _registry.get(name)


def list_trainers() -> list[str]:
    """List all registered trainer names."""
    return _registry.list()
