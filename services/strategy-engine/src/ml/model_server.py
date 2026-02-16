"""ModelServer -- load and serve ML models for real-time inference.

Models are loaded from **Redis DB 4** where they are published by the
training pipeline in Pod 7 (Worker).  The server supports:
  * XGBoost (via native JSON format -- preferred, secure, versionable)
  * LightGBM (via pickled model or model string)
  * Fallback: pickle for any sklearn-like model

Model lifecycle:
  1. Pod 7 serialises model (XGBoost JSON or pickle) + writes to Redis DB 4
  2. Pod 6 loads on startup and on ``ml:model:updated`` pub/sub notification
  3. Pod 6 listens for ``__keyevent@4__:expired`` to handle model TTL expiry
  4. Inference: feature vector -> model.predict_proba() -> score in [-1, 1]

Redis key pattern (set by ModelPublisher):
  * ``ml:model:{model_type}:champion``  -- serialised model bytes
  * ``ml:model:{model_type}:meta``      -- JSON metadata (includes serialization_format)
"""

from __future__ import annotations

import asyncio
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

# Pub/sub channel published by ModelPublisher in Pod 7 after training completes.
_RELOAD_CHANNEL = "ml:model:updated"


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
        self._model_formats: dict[str, str] = {}  # serialization_format per model
        self._model_types = model_types
        self._reload_task: asyncio.Task[None] | None = None
        self._expiry_task: asyncio.Task[None] | None = None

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
                fmt = ""
                if meta_raw:
                    import orjson

                    meta = orjson.loads(meta_raw)
                    version_str = meta.get("version", "unknown")
                    fmt = meta.get("serialization_format", "")

                model = self._deserialize(data, fmt)
                if model is not None:
                    self._models[model_type] = model
                    self._model_versions[model_type] = version_str
                    self._model_formats[model_type] = fmt
                    ML_MODEL_LOADED.labels(model_name=model_type).set(1)
                    logger.info(
                        "Loaded model: %s version=%s fmt=%s", model_type, version_str, fmt or "auto"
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

    # ── Pub/sub hot-reload ──────────────────────────────────────────────

    async def start_reload_listener(self) -> None:
        """Subscribe to ``ml:model:updated`` and reload models on notification.

        Creates a background asyncio task that listens for pub/sub messages
        published by the worker training pipeline (Pod 7) after a new champion
        model is written to Redis DB 4.  On each message the full model set
        is reloaded via :meth:`load_models`.

        Reconnects automatically if the Redis connection drops.
        """
        if self._reload_task is not None:
            logger.warning("Reload listener already running")
            return

        self._reload_task = asyncio.create_task(
            self._reload_loop(), name="ml-model-reload-listener"
        )
        logger.info("ML model reload listener started on channel '%s'", _RELOAD_CHANNEL)

    async def stop_reload_listener(self) -> None:
        """Cancel the background reload listener task."""
        if self._reload_task is None:
            return

        self._reload_task.cancel()
        try:
            await self._reload_task
        except asyncio.CancelledError:
            pass
        self._reload_task = None
        logger.info("ML model reload listener stopped")

    # ── Keyspace expiry listener ─────────────────────────────────────

    async def start_expiry_listener(self) -> None:
        """Subscribe to ``__keyevent@4__:expired`` to handle model TTL expiry.

        When a model key expires in Redis DB 4, this listener removes the
        stale model from the in-memory cache so inference falls back gracefully.
        Requires Redis ``notify-keyspace-events Ex`` configuration.
        """
        if self._expiry_task is not None:
            logger.warning("Expiry listener already running")
            return

        self._expiry_task = asyncio.create_task(
            self._expiry_loop(), name="ml-model-expiry-listener"
        )
        logger.info("ML model expiry listener started")

    async def stop_expiry_listener(self) -> None:
        """Cancel the background expiry listener task."""
        if self._expiry_task is None:
            return

        self._expiry_task.cancel()
        try:
            await self._expiry_task
        except asyncio.CancelledError:
            pass
        self._expiry_task = None
        logger.info("ML model expiry listener stopped")

    async def _expiry_loop(self) -> None:
        """Listen for Redis keyspace expiry events on DB 4."""
        channel = "__keyevent@4__:expired"
        retry_delay = 1.0
        max_retry_delay = 30.0

        while True:
            sub_redis: Redis | None = None
            try:
                sub_redis = Redis.from_url(self._redis_url, decode_responses=True)
                await sub_redis.ping()
                pubsub = sub_redis.pubsub()
                await pubsub.subscribe(channel)
                logger.info("Subscribed to '%s' for model expiry handling", channel)
                retry_delay = 1.0

                async for message in pubsub.listen():
                    if message["type"] != "message":
                        continue
                    expired_key = message.get("data", "")
                    if not expired_key or not expired_key.startswith("ml:model:"):
                        continue

                    # Parse: ml:model:{model_type}:{role}
                    parts = expired_key.split(":")
                    if len(parts) >= 4:
                        model_type = parts[2]
                        role = parts[3]
                        if role == "champion" and model_type in self._models:
                            del self._models[model_type]
                            self._model_versions.pop(model_type, None)
                            self._model_formats.pop(model_type, None)
                            ML_MODEL_LOADED.labels(model_name=model_type).set(0)
                            logger.warning(
                                "Model expired and removed from cache: %s:%s",
                                model_type,
                                role,
                            )

            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception(
                    "Expiry listener error -- reconnecting in %.0fs", retry_delay
                )
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, max_retry_delay)
            finally:
                if sub_redis is not None:
                    try:
                        await sub_redis.close()
                    except Exception:
                        pass

    async def _reload_loop(self) -> None:
        """Internal loop: subscribe, listen, reload, reconnect on failure."""
        retry_delay = 1.0
        max_retry_delay = 30.0

        while True:
            sub_redis: Redis | None = None
            try:
                sub_redis = Redis.from_url(self._redis_url, decode_responses=True)
                await sub_redis.ping()
                pubsub = sub_redis.pubsub()
                await pubsub.subscribe(_RELOAD_CHANNEL)
                logger.info("Subscribed to '%s' for model hot-reload", _RELOAD_CHANNEL)
                retry_delay = 1.0  # reset on successful connect

                async for message in pubsub.listen():
                    if message["type"] != "message":
                        continue
                    payload = message.get("data", "")
                    logger.info(
                        "Received model update notification: %s -- reloading models",
                        payload,
                    )
                    try:
                        await self.load_models()
                        logger.info("Models reloaded successfully after pub/sub notification")
                    except Exception:
                        logger.exception("Failed to reload models after notification")

            except asyncio.CancelledError:
                logger.debug("Reload listener cancelled")
                break
            except Exception:
                logger.exception(
                    "Reload listener error -- reconnecting in %.0fs", retry_delay
                )
                await asyncio.sleep(retry_delay)
                retry_delay = min(retry_delay * 2, max_retry_delay)
            finally:
                if sub_redis is not None:
                    try:
                        await sub_redis.close()
                    except Exception:
                        pass

    # ── Internal ───────────────────────────────────────────────────────

    @staticmethod
    def _deserialize(data: bytes, serialization_format: str = "") -> object | None:
        """Deserialise model bytes from Redis.

        Supports:
          * ``xgboost_json``: XGBoost native JSON via load_model() (preferred)
          * ``pickle``: legacy pickle.loads() fallback
          * Empty/unknown: try XGBoost JSON first, then pickle
        """
        if serialization_format == "xgboost_json":
            try:
                import xgboost as xgb

                model = xgb.XGBClassifier()
                model.load_model(bytearray(data))
                return model
            except Exception:
                logger.exception("XGBoost JSON deserialize failed")
                return None

        if serialization_format == "pickle":
            try:
                return pickle.loads(data)  # noqa: S301
            except Exception:
                logger.exception("Pickle deserialize failed")
                return None

        # Unknown format: try XGBoost JSON first, then pickle
        try:
            import xgboost as xgb

            model = xgb.XGBClassifier()
            model.load_model(bytearray(data))
            return model
        except Exception:
            pass
        try:
            return pickle.loads(data)  # noqa: S301
        except Exception:
            logger.exception("Deserialize failed (tried xgboost_json + pickle)")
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
