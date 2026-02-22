"""ML model training pipeline. Runs in Pod 7 (Workers) as scheduled task.

Reads historical data from TimescaleDB (Pod 1), computes features,
trains models (XGBoost, LightGBM), and publishes to Redis DB 4
for Pod 6 (Strategy Engine) to load.

Schedule: nightly at 16:00 IST (after market close + 30min buffer).
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

import numpy as np

from ..metrics import ML_MODELS_PUBLISHED, ML_TRAINING_DURATION
from .feature_engineering import OfflineFeatureEngineer
from .model_publisher import ModelPublisher
from .validation import ModelValidator

logger = logging.getLogger(__name__)

# Forward return thresholds for label generation
_LABEL_UP_THRESHOLD = 0.002  # +0.2% => buy
_LABEL_DOWN_THRESHOLD = -0.002  # -0.2% => sell
_FORWARD_BARS = 5  # look 5 bars ahead for return


def _generate_labels(closes: np.ndarray, forward_bars: int = _FORWARD_BARS) -> np.ndarray:
    """Generate buy/sell/hold labels from forward returns (vectorized).

    Labels: 0=hold, 1=buy, 2=sell.
    Last `forward_bars` rows get label 0 (hold) since we can't see forward.
    """
    n = len(closes)
    labels = np.zeros(n, dtype=np.int32)

    if n <= forward_bars:
        return labels

    current = closes[:n - forward_bars]
    future = closes[forward_bars:]

    # Avoid division by zero for bad data
    safe_current = np.where(current > 0, current, np.nan)
    returns = (future - current) / safe_current

    # NaN returns (from zero prices) stay as hold (0)
    labels[:n - forward_bars] = np.where(
        returns > _LABEL_UP_THRESHOLD,
        1,  # buy
        np.where(returns < _LABEL_DOWN_THRESHOLD, 2, 0),  # sell / hold
    )
    # NaN → hold
    labels[:n - forward_bars] = np.where(
        np.isnan(returns), 0, labels[:n - forward_bars]
    )

    return labels


class ModelTrainer:
    """Offline ML model training pipeline."""

    def __init__(self, database_url: str = "", redis_url: str = "redis://pulse:6379/4") -> None:
        self._database_url = database_url
        self._redis_url = redis_url
        self._feature_engineer = OfflineFeatureEngineer()
        self._validator = ModelValidator()
        self._publisher = ModelPublisher(redis_url=redis_url)

    async def train(self, symbol: str, lookback_days: int = 90) -> dict[str, Any]:
        """Train a model for the given symbol.

        Steps:
        1. Read historical OHLCV from TimescaleDB
        2. Compute features (RSI, MACD, MA, volume, patterns)
        3. Train XGBoost classifier
        4. Validate with accuracy + PSI drift check
        5. If valid, serialize and publish to Redis DB 4
        6. Return model metadata dict

        Returns:
            Model metadata dict with version tag, metrics, and status.
        """
        logger.info("Training model for %s with %d days lookback", symbol, lookback_days)
        train_start = time.monotonic()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d")

        # Step 1: Fetch OHLCV candles from TimescaleDB
        candles = await self._fetch_candles(symbol, lookback_days)
        if not candles or len(candles) < 100:
            logger.warning("Insufficient data for %s: %d candles", symbol, len(candles) if candles else 0)
            return {
                "symbol": symbol,
                "status": "skipped",
                "reason": "insufficient_data",
                "candle_count": len(candles) if candles else 0,
            }

        # Step 2: Compute feature matrix (returns valid indices for alignment)
        feature_matrix, valid_indices = self._feature_engineer.compute_from_candles(candles)
        if feature_matrix is None or len(feature_matrix) < 50:
            logger.warning("Feature computation failed for %s", symbol)
            return {"symbol": symbol, "status": "skipped", "reason": "feature_computation_failed"}

        # Step 3: Generate labels from aligned close prices
        all_closes = np.array([c.get("close", 0.0) for c in candles], dtype=np.float64)
        # Use only closes at indices where features were successfully computed
        aligned_closes = all_closes[valid_indices]
        labels = _generate_labels(aligned_closes)

        # Step 4: Train/test split (80/20 temporal)
        split_idx = int(len(feature_matrix) * 0.8)
        train_x, test_x = feature_matrix[:split_idx], feature_matrix[split_idx:]
        train_y, test_y = labels[:split_idx], labels[split_idx:]

        if len(train_x) < 30 or len(test_x) < 10:
            return {"symbol": symbol, "status": "skipped", "reason": "insufficient_samples"}

        # Step 5: Train XGBoost
        try:
            import xgboost as xgb
        except ImportError:
            logger.error("xgboost not installed, cannot train model")
            return {"symbol": symbol, "status": "error", "reason": "xgboost_not_installed"}

        model = xgb.XGBClassifier(
            n_estimators=200,
            max_depth=4,
            learning_rate=0.05,
            objective="multi:softmax",
            num_class=3,
            use_label_encoder=False,
            eval_metric="mlogloss",
            verbosity=0,
            # Regularization to reduce overfitting
            reg_alpha=0.1,
            reg_lambda=1.0,
            min_child_weight=3,
            subsample=0.8,
            colsample_bytree=0.8,
        )
        model.fit(
            train_x,
            train_y,
            eval_set=[(test_x, test_y)],
            verbose=False,
        )

        # Step 6: Validate
        validation = self._validator.validate_model(model, test_x, test_y)
        drift = self._validator.check_drift(train_x, test_x)

        version_tag = f"{symbol}-xgb-v1-{timestamp}"
        metadata = {
            "symbol": symbol,
            "version": version_tag,
            "status": "trained",
            "lookback_days": lookback_days,
            "train_samples": len(train_x),
            "test_samples": len(test_x),
            "feature_count": feature_matrix.shape[1],
            "accuracy": validation.get("accuracy", 0.0),
            "valid": validation.get("valid", False),
            "drift_detected": drift.get("drift_detected", False),
            "max_psi": drift.get("max_psi", 0.0),
            "trained_at": datetime.now(timezone.utc).isoformat(),
        }

        # Step 7: Publish if validation passes
        if validation.get("valid", False):
            try:
                await self._publisher.connect()
                model_type = f"xgboost_signal_{symbol.lower()}"
                await self._publisher.publish_model(
                    model_type=model_type,
                    model=model,
                    metadata=metadata,
                )
                metadata["status"] = "published"
                metadata["redis_key"] = f"ml:model:{model_type}:champion"
                ML_MODELS_PUBLISHED.labels(symbol=symbol, model_type=model_type).inc()
                logger.info("Model %s published successfully (accuracy=%.3f)", version_tag, validation["accuracy"])
            except Exception:
                logger.exception("Failed to publish model %s", version_tag)
                metadata["status"] = "publish_failed"
            finally:
                await self._publisher.close()
        else:
            reason = validation.get("reason", "accuracy below threshold")
            metadata["status"] = "rejected"
            metadata["reject_reason"] = reason
            logger.warning("Model %s rejected: %s", version_tag, reason)

        ML_TRAINING_DURATION.labels(symbol=symbol).observe(time.monotonic() - train_start)
        return metadata

    async def _fetch_candles(self, symbol: str, lookback_days: int) -> list[dict[str, Any]]:
        """Fetch OHLCV candles from TimescaleDB ohlcv_1m table."""
        import asyncpg

        if not self._database_url:
            from ..config import WorkerConfig
            self._database_url = WorkerConfig().database_url

        pool = await asyncpg.create_pool(self._database_url, min_size=1, max_size=3)
        try:
            async with pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT
                        ts AS timestamp,
                        o AS open, h AS high, l AS low, c AS close, v AS volume
                    FROM market_data.ohlcv_1m
                    WHERE symbol = $1
                      AND ts >= NOW() - ($2 || ' days')::INTERVAL
                    ORDER BY ts ASC
                    """,
                    symbol,
                    str(lookback_days),
                )
                return [
                    {
                        "timestamp": row["timestamp"],
                        "open": float(row["open"]),
                        "high": float(row["high"]),
                        "low": float(row["low"]),
                        "close": float(row["close"]),
                        "volume": int(row["volume"]),
                    }
                    for row in rows
                ]
        finally:
            await pool.close()


# Alias for backward compatibility; use OfflineFeatureEngineer from feature_engineering
FeatureEngineer = OfflineFeatureEngineer
