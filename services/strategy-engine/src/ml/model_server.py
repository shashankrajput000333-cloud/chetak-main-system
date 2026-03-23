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

from chetak_infra_common import RedisManager

from ..metrics import ML_INFERENCE_LATENCY, ML_INFERENCES, ML_MODEL_LOADED
from .accuracy_tracker import AccuracyTracker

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

        server = ModelServer(redis_url="redis://pulse:6379/4")
        await server.load_models()
        score = server.predict(feature_vector)
    """

    def __init__(
        self,
        redis_url: str = "redis://pulse:6379/4",
        model_types: tuple[str, ...] = _DEFAULT_MODEL_TYPES,
        redis_manager: RedisManager | None = None,
        redis_db: int = 4,
        selective_threshold: float = 0.65,
        selectivity_ratio: float = 2.0,
    ) -> None:
        self._redis_url = redis_url
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._redis: Redis | None = None
        self._models: dict[str, object] = {}
        self._model_versions: dict[str, str] = {}
        self._model_formats: dict[str, str] = {}  # serialization_format per model
        self._model_types = model_types
        self._reload_task: asyncio.Task[None] | None = None
        self._expiry_task: asyncio.Task[None] | None = None
        self._selective_threshold = selective_threshold
        self._selectivity_ratio = selectivity_ratio

        # Champion/Challenger support
        self._challengers: dict[str, object] = {}
        self._challenger_versions: dict[str, str] = {}
        # Accuracy tracking (delegated to AccuracyTracker per SRP)
        self._accuracy = AccuracyTracker(model_types)
        self._auto_promote_threshold: int = 100  # min predictions before promote
        self._accuracy_drop_days: int = 3  # days of low accuracy before retire

    async def connect(self) -> None:
        if self._redis_manager:
            self._redis = await self._redis_manager.get(self._redis_db, decode_responses=False)
        else:
            self._redis = Redis.from_url(self._redis_url, decode_responses=False)
            await self._redis.ping()
        logger.info("ModelServer connected to Redis (db=%d)", self._redis_db)

    async def close(self) -> None:
        if self._redis:
            await self._redis.aclose()

    async def discover_model_types(self) -> list[str]:
        """SCAN Redis for ``ml:model:*:champion`` keys to discover available models.

        Returns a list of model_type strings extracted from matching keys.
        Falls back to the statically configured ``_model_types`` if Redis is
        unavailable or no keys are found.
        """
        if self._redis is None:
            return list(self._model_types)

        discovered: list[str] = []
        try:
            async for key in self._redis.scan_iter(match="ml:model:*:champion"):
                # key = b"ml:model:lightgbm_signal_reliance:champion"
                key_str = key.decode() if isinstance(key, bytes) else key
                parts = key_str.split(":")
                if len(parts) >= 4:
                    discovered.append(parts[2])  # model_type
        except Exception:
            logger.warning("Redis SCAN for model discovery failed, using defaults")

        return discovered or list(self._model_types)

    async def load_models(self) -> None:
        """Load all available models from Redis DB 4.

        When ``_model_types`` is the default (hardcoded), automatically
        discovers available model types via Redis SCAN before loading.
        """
        if self._redis is None:
            await self.connect()

        if self._redis is None:
            raise RuntimeError("ModelServer: Redis connection failed")

        # Dynamic discovery: if using defaults, scan for actual models
        model_types = list(self._model_types)
        if model_types == list(_DEFAULT_MODEL_TYPES):
            discovered = await self.discover_model_types()
            if discovered:
                model_types = discovered
                logger.info("Discovered %d model types: %s", len(discovered), discovered)

        for model_type in model_types:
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

        # Also load challenger models for shadow evaluation
        await self.load_challengers()

    async def load_challengers(self) -> None:
        """Load challenger models from Redis DB 4.

        Scans for ``ml:model:*:challenger`` keys and populates the
        ``_challengers`` dict for shadow inference via
        :meth:`predict_with_challenger`.
        """
        if self._redis is None:
            return

        loaded = 0
        try:
            async for key in self._redis.scan_iter(match="ml:model:*:challenger"):
                key_str = key.decode() if isinstance(key, bytes) else key
                parts = key_str.split(":")
                if len(parts) < 4:
                    continue
                model_type = parts[2]
                try:
                    data = await self._redis.get(key)
                    if data is None:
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
                        self._challengers[model_type] = model
                        self._challenger_versions[model_type] = version_str
                        loaded += 1
                        logger.info(
                            "Loaded challenger: %s version=%s", model_type, version_str,
                        )
                except Exception:
                    logger.exception("Failed to load challenger: %s", model_type)
        except Exception:
            logger.warning("Redis SCAN for challengers failed")

        if loaded:
            logger.info("Loaded %d challenger model(s)", loaded)

    def predict(self, features: np.ndarray) -> dict[str, float]:
        """Run inference on all loaded models.

        Returns dict of ``{model_type: score}`` where score is in [-1, 1]
        (negative = sell, positive = buy, ~0 = hold).
        """
        results: dict[str, float] = {}

        for model_type, model in self._models.items():
            start = time.monotonic()
            try:
                # Selective filter: abstain on ambiguous predictions
                if self._selective_threshold > 0 and model is not None and hasattr(model, 'predict_proba'):
                    try:
                        raw_probas = model.predict_proba(features.reshape(1, -1))[0]
                        score, abstain = self._selective_filter(
                            raw_probas, self._selective_threshold, self._selectivity_ratio
                        )
                        if abstain:
                            logger.debug("Selective filter abstained for %s", model_type)
                            results[model_type] = 0.0
                            ML_INFERENCES.inc()
                            continue
                    except Exception:
                        pass  # Fall through to normal inference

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
                if self._redis_manager:
                    sub_redis = await self._redis_manager.get(self._redis_db, decode_responses=True)
                else:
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
                if sub_redis is not None and not self._redis_manager:
                    try:
                        await sub_redis.aclose()
                    except Exception:
                        pass

    async def _reload_loop(self) -> None:
        """Internal loop: subscribe, listen, reload, reconnect on failure."""
        retry_delay = 1.0
        max_retry_delay = 30.0

        while True:
            sub_redis: Redis | None = None
            try:
                if self._redis_manager:
                    sub_redis = await self._redis_manager.get(self._redis_db, decode_responses=True)
                else:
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
                if sub_redis is not None and not self._redis_manager:
                    try:
                        await sub_redis.aclose()
                    except Exception:
                        pass

    # ── Selective filter ─────────────────────────────────────────────────

    @staticmethod
    def _selective_filter(
        probas: np.ndarray,
        threshold: float,
        ratio: float,
    ) -> tuple[float, bool]:
        """Filter predictions by selectivity criteria.

        Returns (score, abstain) where abstain=True means the model
        is not confident enough to signal.
        """
        if probas is None or len(probas) == 0:
            return 0.0, True

        max_p = float(np.max(probas))
        sorted_p = np.sort(probas)
        second_p = float(sorted_p[-2]) if len(sorted_p) >= 2 else 0.0

        if max_p < threshold:
            return 0.0, True

        if second_p > 0 and max_p / second_p < ratio:
            return 0.0, True

        return max_p, False

    @staticmethod
    def _get_probas(model: object, features: np.ndarray) -> np.ndarray | None:
        """Extract raw class probabilities from a model if available."""
        if hasattr(model, "predict_proba"):
            return model.predict_proba(features.reshape(1, -1))[0]  # type: ignore[union-attr]
        return None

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

    # ── Champion/Challenger ─────────────────────────────────────────────

    def predict_with_challenger(
        self, features: np.ndarray,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Run inference on both champion and challenger models.

        Returns (champion_scores, challenger_scores).
        Only champion scores should be used for live trading.
        Challenger scores are for shadow comparison.
        """
        champion_scores = self.predict(features)
        challenger_scores: dict[str, float] = {}

        for model_type, model in self._challengers.items():
            start = time.monotonic()
            try:
                score = self._run_inference(model, features)
                challenger_scores[model_type] = score
            except Exception:
                logger.exception("Challenger inference error: %s", model_type)
            finally:
                ML_INFERENCE_LATENCY.observe(time.monotonic() - start)

        return champion_scores, challenger_scores

    def record_outcome(
        self,
        model_type: str,
        predicted_direction: float,
        actual_direction: float,
    ) -> None:
        """Record prediction outcome for accuracy tracking."""
        if model_type in self._models:
            self._accuracy.record_outcome(model_type, predicted_direction, actual_direction, role="champion")
        if model_type in self._challengers:
            self._accuracy.record_outcome(model_type, predicted_direction, actual_direction, role="challenger")

    def check_promotion(self, model_type: str) -> bool:
        """Check if challenger should be promoted to champion.

        Promotes if challenger has more predictions than threshold and
        higher accuracy than champion.

        Returns True if promotion occurred.
        """
        challenger_total = self._accuracy.challenger_predictions.get(model_type, 0)
        if challenger_total < self._auto_promote_threshold:
            return False

        challenger_acc = self._accuracy.challenger_accuracy.get(model_type, 0.0)
        champion_acc = self._accuracy.champion_accuracy.get(model_type, 0.0)

        if challenger_acc > champion_acc:
            challenger_model = self._challengers.pop(model_type, None)
            if challenger_model is None:
                return False

            old_version = self._model_versions.get(model_type, "unknown")
            new_version = self._challenger_versions.get(model_type, "unknown")

            self._models[model_type] = challenger_model
            self._model_versions[model_type] = new_version

            # Reset counters
            self._accuracy.champion_predictions[model_type] = 0
            self._accuracy.champion_correct[model_type] = 0
            self._accuracy.challenger_predictions.pop(model_type, None)
            self._accuracy.challenger_correct.pop(model_type, None)
            self._accuracy.challenger_accuracy.pop(model_type, None)

            logger.info(
                "MODEL PROMOTED: %s challenger (v%s, acc=%.1f%%) -> champion "
                "(was v%s, acc=%.1f%%)",
                model_type,
                new_version,
                challenger_acc * 100,
                old_version,
                champion_acc * 100,
            )
            return True

        return False

    async def record_shadow_prediction(
        self,
        model_type: str,
        prediction: float,
        symbol: str = "",
    ) -> None:
        """Record challenger prediction for shadow scoring.

        Stores prediction in Redis DB 4 list for later evaluation
        when actual outcome is known.
        """
        if self._redis is None or model_type not in self._challengers:
            return
        import json as _json
        from datetime import UTC, datetime

        entry = _json.dumps({
            "ts": datetime.now(UTC).isoformat(),
            "symbol": symbol,
            "prediction": prediction,
        })
        try:
            await self._redis.rpush(f"ml:challenger:{model_type}:shadow_log", entry)
            # Set start date if not already set
            exists = await self._redis.exists(f"ml:challenger:{model_type}:start_date")
            if not exists:
                await self._redis.set(
                    f"ml:challenger:{model_type}:start_date",
                    datetime.now(UTC).date().isoformat(),
                )
        except Exception:
            logger.debug("Failed to record shadow prediction for %s", model_type)

    async def evaluate_challenger_promotion(self, model_type: str) -> dict:
        """Check if challenger has enough shadow data and outperforms champion.

        Promotion criteria:
        1. Minimum 20 trading days of shadow predictions
        2. Challenger accuracy >= champion accuracy (from AccuracyTracker)
        3. Challenger has >= 100 total predictions (statistical significance)

        Returns dict with promotion decision and metrics.
        """
        if self._redis is None:
            return {"promote": False, "reason": "no_redis", "days": 0}

        try:
            start_raw = await self._redis.get(f"ml:challenger:{model_type}:start_date")
        except Exception:
            return {"promote": False, "reason": "redis_error", "days": 0}

        if not start_raw:
            return {"promote": False, "reason": "no_challenger", "days": 0}

        from datetime import date

        start_str = start_raw.decode() if isinstance(start_raw, bytes) else start_raw
        start_date = date.fromisoformat(start_str)
        days_elapsed = (date.today() - start_date).days

        if days_elapsed < 20:
            return {
                "promote": False,
                "reason": f"only_{days_elapsed}_days",
                "days": days_elapsed,
            }

        # Use AccuracyTracker for scoring (already recording outcomes)
        challenger_total = self._accuracy.challenger_predictions.get(model_type, 0)
        if challenger_total < 100:
            return {
                "promote": False,
                "reason": f"only_{challenger_total}_predictions",
                "days": days_elapsed,
            }

        challenger_acc = self._accuracy.challenger_accuracy.get(model_type, 0.0)
        champion_acc = self._accuracy.champion_accuracy.get(model_type, 0.0)

        if champion_acc > 0 and challenger_acc >= champion_acc:
            return {
                "promote": True,
                "reason": "challenger_outperforms",
                "champion_accuracy": champion_acc,
                "challenger_accuracy": challenger_acc,
                "days": days_elapsed,
                "predictions": challenger_total,
            }

        return {
            "promote": False,
            "reason": "insufficient_improvement",
            "champion_accuracy": champion_acc,
            "challenger_accuracy": challenger_acc,
            "days": days_elapsed,
            "predictions": challenger_total,
        }

    def get_model_status(self) -> dict:
        """Return status of all champion and challenger models."""
        status: dict[str, dict] = {}
        for mt in set(list(self._models.keys()) + list(self._challengers.keys())):
            acc_status = self._accuracy.get_status().get(mt, {})
            status[mt] = {
                "has_champion": mt in self._models,
                "champion_version": self._model_versions.get(mt, "none"),
                "champion_accuracy": acc_status.get("champion_accuracy", 0.0),
                "champion_predictions": acc_status.get("champion_predictions", 0),
                "has_challenger": mt in self._challengers,
                "challenger_version": self._challenger_versions.get(mt, "none"),
                "challenger_accuracy": acc_status.get("challenger_accuracy", 0.0),
                "challenger_predictions": acc_status.get("challenger_predictions", 0),
            }
        return status

    async def save_accuracy(self, redis) -> None:
        """Save accuracy counters to Redis (called at post-market)."""
        await self._accuracy.save(redis)

    async def restore_accuracy(self, redis) -> None:
        """Restore accuracy counters from Redis (called at startup/pre-market)."""
        await self._accuracy.restore(redis)
