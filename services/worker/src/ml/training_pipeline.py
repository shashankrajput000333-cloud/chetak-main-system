"""TrainingPipeline — orchestrates end-to-end ML model training.

Load candles from DB → compute 42 features → triple barrier labels →
train models via cross-validation → score → select best → publish via ModelPublisher.

Wires together dormant components: EnhancedFeatureEngineer, TripleBarrierLabeler,
BayesianHyperOptimizer, PurgedTimeSeriesCV, compute_all_scores, model_registry.

Model publishing uses ModelPublisher (key pattern ``ml:model:{type}:{role}``)
for compatibility with ModelServer in Pod 6 (strategy engine).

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
    use_daily: bool = False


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
        candles = await self._load_candles(
            db_url, config.symbol, config.lookback_days, use_daily=config.use_daily,
        )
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

        feature_names = list(engineer.feature_names)

        # 6b. Compute multi-TF features (40 from 5m/15m/1h/daily)
        try:
            from .multi_tf_features import MultiTFFeatureComputer

            multi_tf = MultiTFFeatureComputer()
            tf_candles = await self._load_multi_tf_candles(
                db_url, config.symbol, config.lookback_days,
            )
            tf_dfs = {
                tf: pd.DataFrame(candles) for tf, candles in tf_candles.items() if candles
            }

            # Temporal alignment via merge_asof: each 1m row gets
            # the last completed higher-TF candle <= its timestamp
            timestamps_1m = df.loc[common_indices, "timestamp"].values
            multi_tf_matrix = multi_tf.compute_aligned(
                timestamps_1m=timestamps_1m,
                ohlcv_5m=tf_dfs.get("5m"),
                ohlcv_15m=tf_dfs.get("15m"),
                ohlcv_1h=tf_dfs.get("1h"),
                ohlcv_daily=tf_dfs.get("daily"),
            )  # (N, 40) — each row aligned to its own point-in-time

            X = np.hstack([X, multi_tf_matrix])  # (N, 42+40) = (N, 82)
            feature_names = feature_names + multi_tf.feature_names
            logger.info(
                "Multi-TF features added for %s: %d -> %d features",
                config.symbol, 42, len(feature_names),
            )
        except Exception:
            logger.warning(
                "Multi-TF feature computation failed for %s, using 42 base features",
                config.symbol,
                exc_info=True,
            )

        # 6c. Alt data features (10 from sentiment, FII/DII, VIX, PCR, OI)
        try:
            from .alt_data_features import AltDataFeatureComputer

            alt_computer = AltDataFeatureComputer()
            # Load alt data for this symbol (placeholder: empty dict → NaN features)
            # In production, caller passes alt_data via config or loads from Redis/DB
            alt_data = {}  # TODO: Wire actual data loading in Phase 4 feature store
            alt_features = alt_computer.compute(alt_data)  # (10,)
            # Broadcast to all rows (alt data is daily-granularity)
            alt_matrix = np.tile(alt_features, (len(X), 1))  # (N, 10)
            X = np.hstack([X, alt_matrix])
            feature_names = feature_names + alt_computer.feature_names
            logger.info(
                "Alt data features added for %s: %d total features",
                config.symbol, len(feature_names),
            )
        except Exception:
            logger.warning(
                "Alt data feature computation failed for %s",
                config.symbol,
                exc_info=True,
            )

        # Replace any remaining inf/nan with 0
        X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)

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

                model = trainer.train(
                    X_train, y_train,
                    eval_set=[(X_test, y_test)],
                )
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

        # 8. Publish model via ModelPublisher (compatible with ModelServer)
        elapsed = time.monotonic() - t0
        n_test = len(X) // config.n_folds if config.n_folds > 0 else 0

        result_metadata = {
            "symbol": config.symbol,
            "version": version,
            "best_model_type": best_model_type,
            "cv_log_loss": best_log_loss if best_log_loss != float("inf") else 0.0,
            "cv_brier_score": best_brier,
            "cv_accuracy": best_accuracy,
            "train_samples": len(X) - n_test,
            "test_samples": n_test,
        }

        if best_model is not None:
            try:
                await self._publish_model(
                    best_model, config, result_metadata, redis=redis,
                )
            except Exception:
                logger.exception("Failed to publish model for %s", config.symbol)

        # 8b. Seed drift reference distribution for DriftMonitor
        if redis is not None and best_model is not None:
            try:
                import orjson

                # Save feature statistics as drift reference
                feature_means = np.nanmean(X, axis=0).tolist()
                feature_stds = np.nanstd(X, axis=0).tolist()
                drift_ref = {
                    "means": feature_means,
                    "stds": feature_stds,
                    "n_samples": len(X),
                    "feature_names": feature_names,
                    "version": version,
                }
                await redis.set(
                    f"ml:drift_reference:{config.symbol}",
                    orjson.dumps(drift_ref),
                    ex=30 * 86400,  # 30-day TTL
                )
                logger.info("Saved drift reference for %s (%d samples)", config.symbol, len(X))
            except Exception:
                logger.debug("Failed to save drift reference for %s", config.symbol)

        # 9. Persist training artifacts to DB (non-fatal)
        try:
            await self._persist_model_record(
                db_url,
                config.symbol,
                best_model_type,
                version,
                result_metadata,
                best_params,
                best_importance,
                len(X) - n_test,
                elapsed,
            )
        except Exception:
            logger.warning("Failed to persist model record for %s", config.symbol)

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
        self,
        db_url: str,
        symbol: str,
        lookback_days: int,
        use_daily: bool = False,
    ) -> list[dict[str, Any]]:
        """Load OHLCV candles from TimescaleDB via asyncpg.

        Parameters
        ----------
        db_url:
            asyncpg connection string.
        symbol:
            Trading symbol (e.g. ``NSE:RELIANCE``).
        lookback_days:
            Number of days to look back.
        use_daily:
            If True, load from ``ohlcv_daily`` table (for long-horizon data
            such as Yahoo-sourced 10-year data). Otherwise uses ``ohlcv_1m``.
        """
        import asyncpg

        since = datetime.now(tz=UTC) - timedelta(days=lookback_days)
        table = "market_data.ohlcv_daily" if use_daily else "market_data.ohlcv_1m"

        conn = await asyncpg.connect(db_url)
        try:
            rows = await conn.fetch(
                f"""
                SELECT ts AS timestamp,
                       o AS open, h AS high, l AS low, c AS close, v AS volume
                FROM {table}
                WHERE symbol = $1 AND ts >= $2
                ORDER BY ts ASC
                """,
                symbol,
                since,
            )
            return [dict(r) for r in rows]
        finally:
            await conn.close()

    async def _load_multi_tf_candles(
        self,
        db_url: str,
        symbol: str,
        lookback_days: int,
    ) -> dict[str, list[dict[str, Any]]]:
        """Load OHLCV candles from all 5 timeframes."""
        import asyncpg

        since = datetime.now(tz=UTC) - timedelta(days=lookback_days)
        tables = {
            "1m": "market_data.ohlcv_1m",
            "5m": "market_data.ohlcv_5m",
            "15m": "market_data.ohlcv_15m",
            "1h": "market_data.ohlcv_1h",
            "daily": "market_data.ohlcv_daily",
        }
        result: dict[str, list[dict[str, Any]]] = {}
        conn = await asyncpg.connect(db_url)
        try:
            for tf, table in tables.items():
                rows = await conn.fetch(
                    f"""
                    SELECT ts AS timestamp,
                           o AS open, h AS high, l AS low, c AS close, v AS volume
                    FROM {table}
                    WHERE symbol = $1 AND ts >= $2
                    ORDER BY ts ASC
                    """,
                    symbol, since,
                )
                result[tf] = [dict(r) for r in rows]
        finally:
            await conn.close()
        return result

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

    async def _publish_model(
        self,
        model: Any,
        config: TrainingConfig,
        result_metadata: dict[str, Any],
        redis: Any | None = None,
    ) -> str:
        """Publish model via ModelPublisher (compatible key format for ModelServer).

        Key pattern: ``ml:model:{model_type}:{role}`` where role is
        ``champion`` (no existing model) or ``challenger`` (champion exists).
        """
        from .model_publisher import ModelPublisher

        publisher = ModelPublisher()
        await publisher.connect()
        try:
            # Derive model_type from the best model type + symbol
            best_type = result_metadata.get("best_model_type", config.model_types[0])
            model_type = f"{best_type}_signal_{config.symbol.lower()}"

            # Check if champion already exists — if yes, publish as challenger
            role = "champion"
            if redis is not None:
                try:
                    existing = await redis.get(f"ml:model:{model_type}:champion")
                    if existing is not None:
                        role = "challenger"
                except Exception:
                    logger.debug("Could not check existing champion, defaulting to champion role")

            key = await publisher.publish_model(
                model_type=model_type,
                model=model,
                metadata=result_metadata,
                role=role,
            )
            logger.info(
                "Published model %s as %s (key=%s)", model_type, role, key,
            )
            return key
        finally:
            await publisher.close()

    async def _persist_model_record(
        self,
        db_url: str,
        symbol: str,
        model_type: str,
        version: str,
        metrics: dict[str, Any],
        hyperparams: dict[str, Any],
        feature_importance: dict[str, float],
        train_samples: int,
        training_time_sec: float,
    ) -> None:
        """Write model metadata to ml_features.models table (non-fatal).

        Inserts a summary record with CV metrics, hyperparameters, and
        feature importance. Uses ``ON CONFLICT DO NOTHING`` for idempotency.
        """
        import asyncpg
        import orjson

        conn = await asyncpg.connect(db_url)
        try:
            await conn.execute(
                """
                INSERT INTO ml_features.models (
                    symbol, model_type, model_version,
                    cv_log_loss, cv_brier_score, cv_accuracy,
                    feature_importance, hyperparams,
                    train_samples, training_time_sec, status
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                ON CONFLICT (model_version) DO NOTHING
                """,
                symbol,
                model_type,
                version,
                metrics.get("cv_log_loss", 0.0),
                metrics.get("cv_brier_score", 0.0),
                metrics.get("cv_accuracy", 0.0),
                orjson.dumps(feature_importance).decode(),
                orjson.dumps(hyperparams).decode(),
                train_samples,
                training_time_sec,
                "active",
            )
            logger.info("Persisted model record: %s version=%s", symbol, version)
        finally:
            await conn.close()
