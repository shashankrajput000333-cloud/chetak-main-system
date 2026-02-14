"""ModelServer -- load and serve ML models for real-time inference.

Models are loaded from **Redis DB 4** where they are published by the
training pipeline in Pod 7.  The server supports:
  * XGBoost (via ``xgboost.Booster``)
  * LightGBM (via ``lightgbm.Booster``)
  * ONNX (via ``onnxruntime``) for LSTM / PyTorch models

Model lifecycle:
  1. Pod 7 serialises model to bytes + writes to Redis DB 4 with version tag
  2. Pod 6 loads on startup and on Redis key-space notification
  3. Inference: feature vector -> model.predict() -> raw score
"""

from __future__ import annotations

import io
import logging
import pickle
import time

import numpy as np
from redis.asyncio import Redis

from ..metrics import ML_INFERENCE_LATENCY, ML_INFERENCES, ML_MODEL_LOADED

logger = logging.getLogger(__name__)


class ModelServer:
    """Load ML models from Redis and serve predictions.

    Usage::

        server = ModelServer(redis_url="redis://redis:6379/4")
        await server.load_models()
        score = server.predict(feature_vector)
    """

    def __init__(self, redis_url: str = "redis://redis:6379/4") -> None:
        self._redis_url = redis_url
        self._redis: Redis | None = None
        self._models: dict[str, object] = {}
        self._model_versions: dict[str, str] = {}

    async def connect(self) -> None:
        self._redis = Redis.from_url(self._redis_url, decode_responses=False)
        await self._redis.ping()
        logger.info("ModelServer connected to Redis: %s", self._redis_url)

    async def close(self) -> None:
        if self._redis:
            await self._redis.close()

    async def load_models(self) -> None:
        """Load all available models from Redis DB 4."""
        if self._redis is None:
            await self.connect()

        assert self._redis is not None

        for model_name in ("xgboost_signal", "lightgbm_signal"):
            try:
                data = await self._redis.get(f"model:{model_name}:latest")
                if data is None:
                    logger.info("No model found: %s", model_name)
                    continue

                version = await self._redis.get(f"model:{model_name}:version")
                version_str = version.decode() if version else "unknown"

                model = self._deserialize(model_name, data)
                if model is not None:
                    self._models[model_name] = model
                    self._model_versions[model_name] = version_str
                    ML_MODEL_LOADED.labels(model_name=model_name).set(1)
                    logger.info(
                        "Loaded model: %s version=%s", model_name, version_str
                    )
            except Exception:
                logger.exception("Failed to load model: %s", model_name)
                ML_MODEL_LOADED.labels(model_name=model_name).set(0)

    def predict(self, features: np.ndarray) -> dict[str, float]:
        """Run inference on all loaded models.

        Returns dict of ``{model_name: score}`` where score is in [-1, 1]
        (negative = sell, positive = buy, ~0 = hold).
        """
        results: dict[str, float] = {}

        for model_name, model in self._models.items():
            start = time.monotonic()
            try:
                score = self._run_inference(model_name, model, features)
                results[model_name] = score
                ML_INFERENCES.inc()
            except Exception:
                logger.exception("Inference error: %s", model_name)
            finally:
                ML_INFERENCE_LATENCY.observe(time.monotonic() - start)

        return results

    @property
    def has_models(self) -> bool:
        return len(self._models) > 0

    # ── Internal ───────────────────────────────────────────────────────

    @staticmethod
    def _deserialize(model_name: str, data: bytes) -> object | None:
        """Deserialise model bytes from Redis."""
        try:
            if "xgboost" in model_name:
                import xgboost as xgb

                booster = xgb.Booster()
                booster.load_model(bytearray(data))
                return booster
            if "lightgbm" in model_name:
                import lightgbm as lgb

                return lgb.Booster(model_str=data.decode())
            # Fallback: pickle
            return pickle.loads(data)  # noqa: S301
        except Exception:
            logger.exception("Deserialise failed: %s", model_name)
            return None

    @staticmethod
    def _run_inference(
        model_name: str, model: object, features: np.ndarray
    ) -> float:
        """Run a single model prediction.  Returns score in [-1, 1]."""
        if "xgboost" in model_name:
            import xgboost as xgb

            dmatrix = xgb.DMatrix(features.reshape(1, -1))
            raw = model.predict(dmatrix)  # type: ignore[union-attr]
            return float(raw[0]) * 2 - 1  # [0,1] -> [-1,1]
        if "lightgbm" in model_name:
            raw = model.predict(features.reshape(1, -1))  # type: ignore[union-attr]
            return float(raw[0]) * 2 - 1
        # Default: assume sklearn-like interface
        raw = model.predict(features.reshape(1, -1))  # type: ignore[union-attr]
        return float(raw[0])
