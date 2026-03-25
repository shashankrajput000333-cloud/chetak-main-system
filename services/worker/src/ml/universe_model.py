"""Universe model trainer (L1) — cross-sectional stock ranking.

Trains a single LightGBM model on stacked cross-sectional data:
  Input:  (N_symbols x N_days, 10_xs + 82_symbol features)
  Label:  Rank-based — top decile of forward returns = 1
  Output: alpha_score per symbol (predict_proba[:, 1])

Rank-based labels avoid the ~50% base rate problem of binary return > 0.
Top-decile (10% positive rate) gives the model a clear signal of "which
stocks will outperform peers", not "will this stock go up".

QCLAW: Q-Logic layer — pure math (ML framework imports are lazy).
"""
from __future__ import annotations

import logging
from collections import Counter
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


def create_rank_labels(
    forward_returns: np.ndarray,
    top_pct: float = 0.1,
) -> np.ndarray:
    """Create rank-based binary labels from forward returns.

    Parameters
    ----------
    forward_returns:
        Array of forward returns (e.g., 30-min ahead).
    top_pct:
        Fraction of top performers to label as 1 (default 10%).

    Returns
    -------
    Binary labels: 1 for top decile, 0 otherwise.
    """
    threshold = np.percentile(forward_returns, (1 - top_pct) * 100)
    return (forward_returns >= threshold).astype(np.int64)


class UniverseModelTrainer:
    """Train and use the L1 universe ranking model."""

    def __init__(self, n_estimators: int = 300, max_depth: int = 4) -> None:
        self._n_estimators = n_estimators
        self._max_depth = max_depth

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        eval_set: list[tuple[np.ndarray, np.ndarray]] | None = None,
    ) -> Any:
        """Train a LightGBM classifier on stacked cross-sectional data.

        Falls back to sklearn LogisticRegression if LightGBM unavailable.
        """
        try:
            import lightgbm as lgb

            params = {
                "n_estimators": self._n_estimators,
                "max_depth": self._max_depth,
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
            model = lgb.LGBMClassifier(**params)
            fit_kwargs: dict[str, Any] = {}
            if eval_set is not None:
                fit_kwargs["eval_set"] = eval_set
                fit_kwargs["callbacks"] = [lgb.early_stopping(stopping_rounds=50)]
            model.fit(X, y, **fit_kwargs)
            return model

        except ImportError:
            logger.info("LightGBM not available, falling back to LogisticRegression")
            from sklearn.linear_model import LogisticRegression
            from sklearn.pipeline import Pipeline
            from sklearn.preprocessing import StandardScaler

            model = Pipeline([
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000)),
            ])
            model.fit(X, y)
            return model

    def predict(self, model: Any, X: np.ndarray) -> np.ndarray:
        """Return alpha scores (probability of being in top decile).

        Returns
        -------
        Array of scores in [0, 1], one per row.
        """
        if len(X) == 0:
            return np.array([], dtype=np.float64)
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(X)
            # Column 1 = probability of being in top decile
            return proba[:, 1] if proba.shape[1] > 1 else proba[:, 0]
        # Fallback: raw prediction
        return model.predict(X).astype(np.float64)

    def rank_universe(
        self,
        model: Any,
        symbols: list[str],
        X: np.ndarray,
    ) -> list[tuple[str, float]]:
        """Rank symbols by alpha_score (descending).

        Parameters
        ----------
        model: Trained model
        symbols: List of symbol names (same order as X rows)
        X: Feature matrix (one row per symbol, latest snapshot)

        Returns
        -------
        List of (symbol, alpha_score) sorted descending by score.
        """
        scores = self.predict(model, X)
        paired = list(zip(symbols, scores.tolist(), strict=False))
        paired.sort(key=lambda x: x[1], reverse=True)
        return paired

    def select_top_n(
        self,
        model: Any,
        symbols: list[str],
        X: np.ndarray,
        sectors: dict[str, str],
        n: int = 20,
        max_per_sector: int = 5,
    ) -> list[tuple[str, float]]:
        """Select top N symbols with sector diversification constraint.

        After ranking, enforces max_per_sector. If a sector exceeds
        the limit, promotes next-best from underrepresented sectors.
        """
        ranked = self.rank_universe(model, symbols, X)

        selected: list[tuple[str, float]] = []
        sector_counts: Counter[str] = Counter()

        for symbol, score in ranked:
            if len(selected) >= n:
                break
            sector = sectors.get(symbol, "Unknown")
            if sector_counts[sector] < max_per_sector:
                selected.append((symbol, score))
                sector_counts[sector] += 1

        return selected
