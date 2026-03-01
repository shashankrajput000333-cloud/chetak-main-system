"""BayesianHyperOptimizer -- Optuna-based hyperparameter tuning.

Works with any registered model trainer from model_registry.
Uses PurgedTimeSeriesCV for time-series-aware evaluation.
Objective: minimize negative log loss (proper scoring rule).

QCLAW: Q-Logic layer (no infra imports).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import numpy as np

__all__ = ["BayesianHyperOptimizer", "OptimizationResult"]

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Search spaces per model type
# ---------------------------------------------------------------------------

_SEARCH_SPACES: dict[str, dict[str, dict[str, Any]]] = {
    "xgboost": {
        "n_estimators": {"type": "int", "low": 50, "high": 500},
        "max_depth": {"type": "int", "low": 2, "high": 8},
        "learning_rate": {"type": "float", "low": 0.01, "high": 0.3, "log": True},
        "subsample": {"type": "float", "low": 0.6, "high": 1.0},
        "colsample_bytree": {"type": "float", "low": 0.6, "high": 1.0},
        "reg_alpha": {"type": "float", "low": 1e-4, "high": 10.0, "log": True},
        "reg_lambda": {"type": "float", "low": 1e-4, "high": 10.0, "log": True},
    },
    "lightgbm": {
        "n_estimators": {"type": "int", "low": 50, "high": 500},
        "max_depth": {"type": "int", "low": 2, "high": 8},
        "learning_rate": {"type": "float", "low": 0.01, "high": 0.3, "log": True},
        "subsample": {"type": "float", "low": 0.6, "high": 1.0},
        "colsample_bytree": {"type": "float", "low": 0.6, "high": 1.0},
        "reg_alpha": {"type": "float", "low": 1e-4, "high": 10.0, "log": True},
        "reg_lambda": {"type": "float", "low": 1e-4, "high": 10.0, "log": True},
    },
    "catboost": {
        "iterations": {"type": "int", "low": 50, "high": 500},
        "depth": {"type": "int", "low": 2, "high": 8},
        "learning_rate": {"type": "float", "low": 0.01, "high": 0.3, "log": True},
        "l2_leaf_reg": {"type": "float", "low": 1e-4, "high": 10.0, "log": True},
    },
    "linear": {
        "C": {"type": "float", "low": 0.01, "high": 100.0, "log": True},
        "max_iter": {"type": "int", "low": 500, "high": 2000},
    },
}


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OptimizationResult:
    """Result of Bayesian hyperparameter optimization."""

    best_params: dict[str, Any]
    best_score: float  # negative log loss (lower = better)
    model_type: str
    n_trials: int
    trial_history: list[dict[str, Any]]  # per-trial params + score


# ---------------------------------------------------------------------------
# Optimizer
# ---------------------------------------------------------------------------


class BayesianHyperOptimizer:
    """Optuna-based Bayesian hyperparameter optimizer.

    Parameters
    ----------
    model_type:
        Name of a registered model trainer (e.g. "xgboost", "lightgbm").
    n_trials:
        Number of Optuna optimization trials (default 50).
    n_cv_splits:
        Number of PurgedTimeSeriesCV folds (default 5).
    purge_pct:
        Fraction of samples to purge around test fold boundaries.
    embargo_pct:
        Fraction of samples to embargo after test folds.
    """

    def __init__(
        self,
        model_type: str = "xgboost",
        n_trials: int = 50,
        n_cv_splits: int = 5,
        purge_pct: float = 0.01,
        embargo_pct: float = 0.01,
    ) -> None:
        self._model_type = model_type
        self._n_trials = n_trials
        self._n_cv_splits = n_cv_splits
        self._purge_pct = purge_pct
        self._embargo_pct = embargo_pct

    def optimize(self, X: np.ndarray, y: np.ndarray) -> OptimizationResult:
        """Run Bayesian optimization to find best hyperparameters.

        Uses PurgedTimeSeriesCV for cross-validation and negative
        log loss as the objective function.

        Parameters
        ----------
        X:
            Feature matrix of shape (n_samples, n_features).
        y:
            Integer class labels of shape (n_samples,).

        Returns
        -------
        OptimizationResult with best params, score, and trial history.
        """
        import optuna
        from sklearn.metrics import log_loss

        from .model_registry import get_trainer
        from .purged_cv import PurgedTimeSeriesCV

        optuna.logging.set_verbosity(optuna.logging.WARNING)

        trainer = get_trainer(self._model_type)
        cv = PurgedTimeSeriesCV(
            n_splits=self._n_cv_splits,
            purge_pct=self._purge_pct,
            embargo_pct=self._embargo_pct,
        )

        search_space = _SEARCH_SPACES.get(self._model_type, {})
        n_classes = len(np.unique(y))
        trial_history: list[dict[str, Any]] = []

        def objective(trial: optuna.Trial) -> float:
            # Sample hyperparameters from search space
            params: dict[str, Any] = {}
            for param_name, config in search_space.items():
                if config["type"] == "int":
                    params[param_name] = trial.suggest_int(
                        param_name, config["low"], config["high"]
                    )
                elif config["type"] == "float":
                    params[param_name] = trial.suggest_float(
                        param_name,
                        config["low"],
                        config["high"],
                        log=config.get("log", False),
                    )
                elif config["type"] == "categorical":
                    params[param_name] = trial.suggest_categorical(
                        param_name, config["choices"]
                    )

            # Cross-validate with PurgedTimeSeriesCV
            scores: list[float] = []
            for train_idx, test_idx in cv.split(X):
                X_train, X_test = X[train_idx], X[test_idx]
                y_train, y_test = y[train_idx], y[test_idx]

                model = trainer.train(X_train, y_train, params=params)

                # Get probability predictions for log loss
                if hasattr(model, "predict_proba"):
                    y_proba = model.predict_proba(X_test)
                else:
                    # Fallback: create one-hot from predictions
                    y_pred = model.predict(X_test)
                    y_proba = np.zeros((len(y_test), n_classes))
                    for i, p in enumerate(y_pred):
                        y_proba[i, int(p)] = 1.0

                fold_score = log_loss(
                    y_test, y_proba, labels=list(range(n_classes))
                )
                scores.append(fold_score)

            mean_score = float(np.mean(scores))
            trial_history.append({"params": params, "score": -mean_score})
            return mean_score  # Optuna minimizes by default

        study = optuna.create_study(direction="minimize")
        study.optimize(objective, n_trials=self._n_trials)

        return OptimizationResult(
            best_params=study.best_params,
            best_score=-study.best_value,  # Return as negative (convention)
            model_type=self._model_type,
            n_trials=self._n_trials,
            trial_history=trial_history,
        )
