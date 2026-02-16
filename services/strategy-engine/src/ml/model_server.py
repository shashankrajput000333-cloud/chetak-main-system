"""ModelServer -- load and serve ML models for real-time inference.

Models are loaded from **Redis DB 4** where they are published by the
training pipeline in Pod 7 (Worker).  The server supports:
  * XGBoost (via pickled ``XGBClassifier``)
  * LightGBM (via pickled model or model string)
  * Fallback: pickle for any sklearn-like model

Model lifecycle:
  1. Pod 7 serialises model via ``pickle.dumps()`` + writes to Redis DB 4
  2. Pod 6 loads on startup and on ``ml:model:updated`` pub/sub notification
  3. Inference: feature vector -> model.predict_proba() -> score in [-1, 1]

Redis key pattern (set by ModelPublisher):
  * ``ml:model:{model_type}:champion``  -- serialised model bytes
  * ``ml:model:{model_type}:meta``      -- JSON metadata
"""

from __future__ import annotations

import logging
import pickle
import time

import numpy as np
from redis.asyncio import Redis

from ..metrics import ML_INFERENCE_LATENCY, ML_INFERENCES, ML_MODEL_LOADED

logger = logging.getLogger(__name__)

# Default model types to load.  The training pipeline publishes keys like
# ``ml:model:xgboost_signal_nifty:champion``.  Callers can override via
# the ``model_types`` constructor argument.
_DEFAULT_MODEL_TYPES = ("xgboost_signal_nifty",)


class ModelServer:
    """Load ML models from Redis and serve predictions.

    Usage::

        server = ModelServer(redis_url="redis://redis:6379/4")
        await server.load_models()
        score = server.predict(feature_vector)
    """

    def __init__(
        self,
        redis_url: str = "redis://redis:6379/4",
        model_types: tuple[str, ...] = _DEFAULT_MODEL_TYPES,
    ) -> None:
        self._redis_url = redis_url
        self._redis: Redis | None = None
        self._models: dict[str, object] = {}
        self._model_versions: dict[str, str] = {}
        self._model_types = model_types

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

        if self._redis is None:
            raise RuntimeError("ModelServer: Redis connection failed")

        for model_type in self._model_types:
            try:
                key = f"ml:model:{model_type}:champion"
                data = await self._redis.get(key)
                if data is None:
                    logger.info("No model found at key: %s", key)
                    continue

                meta_key = f"ml:model:{model_type}:meta"
                meta_raw = await self._redis.get(meta_key)
                version_str = "unknown"
                if meta_raw:
                    import orjson

                    meta = orjson.loads(meta_raw)
                    version_str = meta.get("version", "unknown")

                model = self._deserialize(data)
                if model is not None:
                    self._models[model_type] = model
                    self._model_versions[model_type] = version_str
                    ML_MODEL_LOADED.labels(model_name=model_type).set(1)
                    logger.info(
                        "Loaded model: %s version=%s", model_type, version_str
                    )
            except Exception:
                logger.exception("Failed to load model: %s", model_type)
                ML_MODEL_LOADED.labels(model_name=model_type).set(0)

    def predict(self, features: np.ndarray) -> dict[str, float]:
        """Run inference on all loaded models.

        Returns dict of ``{model_type: score}`` where score is in [-1, 1]
        (negative = sell, positive = buy, ~0 = hold).
        """
        results: dict[str, float] = {}

        for model_type, model in self._models.items():
            start = time.monotonic()
            try:
                score = self._run_inference(model, features)
                results[model_type] = score
                ML_INFERENCES.inc()
            except Exception:
                logger.exception("Inference error: %s", model_type)
            finally:
                ML_INFERENCE_LATENCY.observe(time.monotonic() - start)

        return results

    @property
    def has_models(self) -> bool:
        return len(self._models) > 0

    # ── Internal ───────────────────────────────────────────────────────

    @staticmethod
    def _deserialize(data: bytes) -> object | None:
        """Deserialise model bytes from Redis.

        All models are published via ``pickle.dumps()`` by ModelPublisher,
        so we use ``pickle.loads()`` uniformly.
        """
        try:
            return pickle.loads(data)  # noqa: S301
        except Exception:
            logger.exception("Deserialise failed")
            return None

    @staticmethod
    def _run_inference(model: object, features: np.ndarray) -> float:
        """Run a single model prediction.  Returns score in [-1, 1].

        For XGBClassifier with multi:softmax (classes 0=hold, 1=buy, 2=sell),
        uses predict_proba() to get class probabilities, then computes:
            score = P(buy) - P(sell)
        This gives a score in [-1, 1] where:
            +1.0 = 100% buy confidence
            -1.0 = 100% sell confidence
             0.0 = hold / uncertain
        """
        reshaped = features.reshape(1, -1)

        # Prefer predict_proba for confidence-weighted scores
        if hasattr(model, "predict_proba"):
            probas = model.predict_proba(reshaped)  # type: ignore[union-attr]
            # probas shape: (1, num_classes) where classes are [0=hold, 1=buy, 2=sell]
            p_buy = float(probas[0, 1]) if probas.shape[1] > 1 else 0.0
            p_sell = float(probas[0, 2]) if probas.shape[1] > 2 else 0.0
            return p_buy - p_sell  # [-1, 1]

        # Fallback: class label mapping for models without predict_proba
        raw = model.predict(reshaped)  # type: ignore[union-attr]
        label = int(raw[0])
        # Map: 0=hold->0.0, 1=buy->+1.0, 2=sell->-1.0
        _label_to_score = {0: 0.0, 1: 1.0, 2: -1.0}
        return _label_to_score.get(label, 0.0)
