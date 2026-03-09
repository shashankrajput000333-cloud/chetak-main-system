"""TrainingPipeline — orchestrates end-to-end ML model training.

Load candles from DB → compute 42 features → triple barrier labels →
train models via cross-validation → score → select best → store to Redis.

Wires together dormant components: EnhancedFeatureEngineer, TripleBarrierLabeler,
BayesianHyperOptimizer, PurgedTimeSeriesCV, compute_all_scores, model_registry.

QCLAW: Q-Worker layer (async DB access, Redis storage).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TrainingConfig:
    """Configuration for a single training run."""

    symbol: str
    lookback_days: int = 180
    model_types: tuple[str, ...] = ("lightgbm", "xgboost")
    n_folds: int = 5
    purge_bars: int = 10
    embargo_bars: int = 5
    optuna_trials: int = 50
    min_samples: int = 1000


@dataclass(frozen=True, slots=True)
class TrainingResult:
    """Outcome of a training pipeline run."""

    symbol: str
    best_model_type: str
    best_params: dict[str, Any] = field(default_factory=dict)
    cv_log_loss: float = 0.0
    cv_brier_score: float = 0.0
    cv_accuracy: float = 0.0
    feature_importance: dict[str, float] = field(default_factory=dict)
    train_samples: int = 0
    test_samples: int = 0
    training_time_sec: float = 0.0
    model_version: str = ""


class TrainingPipeline:
    """End-to-end ML training pipeline.

    Orchestrates: load candles → features → labels → cross-validate →
    score → select best model → persist to Redis.
    """

    async def run(
        self,
        config: TrainingConfig,
        db_url: str,
        redis: Any | None = None,
    ) -> TrainingResult:
        """Execute the full training pipeline.

        Parameters
        ----------
        config:
            Training configuration (symbol, lookback, model types, etc.).
        db_url:
            asyncpg connection string for candle data.
        redis:
            Optional Redis client for model persistence.

        Returns
        -------
        TrainingResult with best model info and metrics.
        """
        from .enhanced_features import EnhancedFeatureEngineer
        from .labeling import TripleBarrierLabeler
        from .model_registry import get_trainer
        from .purged_cv import PurgedTimeSeriesCV
        from .scoring import compute_all_scores

        t0 = time.monotonic()
        version = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%S")

        # 1. Load candles from DB
        candles = await self._load_candles(db_url, config.symbol, config.lookback_days)
        if len(candles) < config.min_samples:
            logger.warning(
                "Insufficient candles for %s: %d < %d",
                config.symbol,
                len(candles),
                config.min_samples,
            )
            return TrainingResult(
                symbol=config.symbol,
                best_model_type="none",
                train_samples=0,
                test_samples=0,
                training_time_sec=time.monotonic() - t0,
                model_version=version,
            )

        # 2. Build OHLCV DataFrame
        df = pd.DataFrame(candles)
        for col in ("open", "high", "low", "close", "volume"):
            df[col] = pd.to_numeric(df[col], errors="coerce")

        # 3. Compute 42 features
        engineer = EnhancedFeatureEngineer()
        features_df = engineer.compute(df)

        # 4. Compute ATR for triple barrier labeling
        atr_values = self._compute_atr(
            df["high"].values.astype(np.float64),
            df["low"].values.astype(np.float64),
            df["close"].values.astype(np.float64),
            period=14,
        )

        # 5. Triple barrier labels
        labeler = TripleBarrierLabeler()
        labels_raw = labeler.label(
            closes=df["close"].tolist(),
            highs=df["high"].tolist(),
            lows=df["low"].tolist(),
            atr=atr_values.tolist(),
        )

        if not labels_raw:
            return TrainingResult(
                symbol=config.symbol,
                best_model_type="none",
                train_samples=0,
                test_samples=0,
                training_time_sec=time.monotonic() - t0,
                model_version=version,
            )

        # 6. Align features and labels by index (set intersection)
        label_map = {lbl.index: lbl.label for lbl in labels_raw}
        label_indices = set(label_map.keys())

        features_valid = features_df.dropna()
        feature_indices = set(features_valid.index.tolist())

        common_indices = sorted(label_indices & feature_indices)
        if len(common_indices) < config.min_samples:
            logger.warning(
                "Too few aligned samples for %s: %d < %d",
                config.symbol,
                len(common_indices),
                config.min_samples,
            )
            return TrainingResult(
                symbol=config.symbol,
                best_model_type="none",
                train_samples=0,
                test_samples=0,
                training_time_sec=time.monotonic() - t0,
                model_version=version,
            )

        X = features_valid.loc[common_indices].values.astype(np.float64)
        y = np.array([label_map[i] for i in common_indices], dtype=np.int64)

        # Replace any remaining inf/nan with 0
        X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)

        feature_names = engineer.feature_names

        # 7. Cross-validate each model type, pick best by log_loss
        cv = PurgedTimeSeriesCV(
            n_splits=config.n_folds,
            purge_pct=config.purge_bars / len(X),
            embargo_pct=config.embargo_bars / len(X),
        )

        best_log_loss = float("inf")
        best_model_type = "none"
        best_params: dict[str, Any] = {}
        best_brier = 0.0
        best_accuracy = 0.0
        best_importance: dict[str, float] = {}
        best_model: Any = None

        n_classes = len(np.unique(y))

        for model_type in config.model_types:
            try:
                trainer = get_trainer(model_type)
            except KeyError:
                logger.warning("Trainer %s not available, skipping", model_type)
                continue

            fold_scores: list[dict[str, float]] = []
            last_model: Any = None

            for train_idx, test_idx in cv.split(X):
                X_train, X_test = X[train_idx], X[test_idx]
                y_train, y_test = y[train_idx], y[test_idx]

                model = trainer.train(X_train, y_train)
                last_model = model

                if hasattr(model, "predict_proba"):
                    y_proba = model.predict_proba(X_test)
                else:
                    y_pred = model.predict(X_test)
                    y_proba = np.zeros((len(y_test), n_classes))
                    for i, p in enumerate(y_pred):
                        y_proba[i, int(p)] = 1.0

                # Ensure y_proba has the right number of columns
                if y_proba.shape[1] < n_classes:
                    padded = np.zeros((y_proba.shape[0], n_classes))
                    padded[:, : y_proba.shape[1]] = y_proba
                    y_proba = padded

                scores = compute_all_scores(y_test, y_proba)
                fold_scores.append(scores)

            if not fold_scores:
                continue

            avg_log_loss = float(np.mean([s["log_loss"] for s in fold_scores]))
            avg_brier = float(np.mean([s["brier_score"] for s in fold_scores]))
            avg_accuracy = float(np.mean([s["accuracy"] for s in fold_scores]))

            logger.info(
                "%s %s: log_loss=%.4f brier=%.4f accuracy=%.4f",
                config.symbol,
                model_type,
                avg_log_loss,
                avg_brier,
                avg_accuracy,
            )

            if avg_log_loss < best_log_loss:
                best_log_loss = avg_log_loss
                best_model_type = model_type
                best_params = trainer.default_params()
                best_brier = avg_brier
                best_accuracy = avg_accuracy
                best_model = last_model

                # Extract feature importance if available
                importance: dict[str, float] = {}
                if hasattr(last_model, "feature_importances_"):
                    imp = last_model.feature_importances_
                    for idx, name in enumerate(feature_names):
                        if idx < len(imp):
                            importance[name] = float(imp[idx])
                best_importance = importance

        # 8. Save model to Redis
        if redis is not None and best_model is not None:
            await self._save_model_to_redis(
                redis, config.symbol, best_model, version,
            )

        elapsed = time.monotonic() - t0
        n_test = len(X) // config.n_folds if config.n_folds > 0 else 0

        return TrainingResult(
            symbol=config.symbol,
            best_model_type=best_model_type,
            best_params=best_params,
            cv_log_loss=best_log_loss if best_log_loss != float("inf") else 0.0,
            cv_brier_score=best_brier,
            cv_accuracy=best_accuracy,
            feature_importance=best_importance,
            train_samples=len(X) - n_test,
            test_samples=n_test,
            training_time_sec=elapsed,
            model_version=version,
        )

    async def _load_candles(
        self, db_url: str, symbol: str, lookback_days: int,
    ) -> list[dict[str, Any]]:
        """Load OHLCV candles from TimescaleDB via asyncpg."""
        import asyncpg

        since = datetime.now(tz=UTC) - timedelta(days=lookback_days)

        conn = await asyncpg.connect(db_url)
        try:
            rows = await conn.fetch(
                """
                SELECT timestamp, open, high, low, close, volume
                FROM market_data.ohlcv_1m
                WHERE symbol = $1 AND timestamp >= $2
                ORDER BY timestamp ASC
                """,
                symbol,
                since,
            )
            return [dict(r) for r in rows]
        finally:
            await conn.close()

    @staticmethod
    def _compute_atr(
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        period: int = 14,
    ) -> np.ndarray:
        """Wilder's Average True Range."""
        n = len(closes)
        out = np.full(n, np.nan)
        if n < period + 1:
            return out

        tr = np.empty(n, dtype=np.float64)
        tr[0] = highs[0] - lows[0]
        for i in range(1, n):
            hl = highs[i] - lows[i]
            hc = abs(highs[i] - closes[i - 1])
            lc = abs(lows[i] - closes[i - 1])
            tr[i] = max(hl, hc, lc)

        atr_val = float(np.mean(tr[1 : period + 1]))
        out[period] = atr_val
        for i in range(period + 1, n):
            atr_val = (atr_val * (period - 1) + tr[i]) / period
            out[i] = atr_val
        return out

    @staticmethod
    async def _save_model_to_redis(
        redis: Any,
        symbol: str,
        model: Any,
        version: str,
    ) -> None:
        """Serialize model with joblib and store in Redis."""
        import io

        import joblib

        buf = io.BytesIO()
        joblib.dump(model, buf)
        key = f"ml:model:{symbol}:{version}"
        await redis.set(key, buf.getvalue())
        await redis.set(f"ml:model:{symbol}:latest", version)
        logger.info("Saved model %s to Redis key %s", version, key)
