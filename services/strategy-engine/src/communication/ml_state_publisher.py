"""MlStatePublisher -- publish ML pipeline state to Redis for Backend API.

Periodically writes pipeline status and drift state to Redis DB 2 so the
Backend API (forge) can serve ML Dashboard endpoints without querying
the engine directly.  Also provides ``record_inference()`` for per-signal
inference records.

Follows the same lifecycle pattern as ``PositionReporter``.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING

import orjson
from redis.asyncio import Redis

from chetak_config_common.clock import now_ms
from chetak_infra_common import RedisManager

if TYPE_CHECKING:
    from ..ml.drift_monitor import DriftMonitor
    from ..ml.model_server import ModelServer
    from ..risk.anomaly_detector import AnomalyDetector

logger = logging.getLogger(__name__)

_PIPELINE_KEY = "ml:pipeline:status"
_DRIFT_KEY_PREFIX = "ml:drift:"
_INFERENCE_KEY_PREFIX = "ml:inferences:"
_MAX_INFERENCES = 100
_STATUS_TTL = 120  # seconds
_DRIFT_TTL = 120
_INFERENCE_TTL = 3600


class MlStatePublisher:
    """Publishes ML pipeline state to Redis DB 2 for the Backend API."""

    def __init__(
        self,
        *,
        redis_manager: RedisManager,
        redis_db: int = 2,
        anomaly_detector: AnomalyDetector,
        drift_monitor: DriftMonitor,
        model_server: ModelServer,
        interval_sec: float = 5.0,
    ) -> None:
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._anomaly = anomaly_detector
        self._drift = drift_monitor
        self._model_server = model_server
        self._interval = interval_sec
        self._redis: Redis | None = None
        self._task: asyncio.Task | None = None
        self._shutdown = asyncio.Event()

    async def start(self) -> None:
        self._redis = await self._redis_manager.get(self._redis_db, decode_responses=False)
        self._task = asyncio.create_task(self._publish_loop(), name="ml-state-publisher")

    async def stop(self) -> None:
        self._shutdown.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    # ── Periodic status publish ──────────────────────────────────────

    async def _publish_loop(self) -> None:
        while not self._shutdown.is_set():
            try:
                await self._publish_pipeline_status()
                await self._publish_drift_status()
            except Exception:
                logger.exception("Error publishing ML state")
            await asyncio.sleep(self._interval)

    async def _publish_pipeline_status(self) -> None:
        ad = self._anomaly
        dm = self._drift
        ms = self._model_server

        # Model server status
        champion = None
        challenger = None
        model_status = ms.get_model_status() if hasattr(ms, "get_model_status") else {}
        for mtype, info in model_status.items():
            if info.get("has_champion"):
                champion = {
                    "name": mtype,
                    "version": info.get("champion_version", "unknown"),
                    "accuracy": info.get("champion_accuracy", 0.0),
                    "predictions": info.get("champion_predictions", 0),
                }
            if info.get("has_challenger"):
                challenger = {
                    "name": mtype,
                    "version": info.get("challenger_version", "unknown"),
                    "accuracy": info.get("challenger_accuracy", 0.0),
                    "predictions": info.get("challenger_predictions", 0),
                }

        # Per-symbol adaptive multipliers for monitoring
        symbol_stats = {}
        for sym in list(ad._symbols):
            st = ad._symbols[sym]
            symbol_stats[sym] = {
                "multiplier": round(st.threshold_multiplier, 3),
                "effective_threshold": round(
                    ad._threshold * st.threshold_multiplier, 2,
                ) if ad._threshold else None,
                "obs": st.obs_count,
            }

        payload = orjson.dumps({
            "anomaly_detector": {
                "active": ad.is_warmed_up,
                "warmup_current": ad.total_observations,
                "warmup_required": ad._min_samples,
                "base_threshold": ad._threshold,
                "tracked_symbols": ad.tracked_symbols,
                "symbol_stats": symbol_stats,
            },
            "drift_monitor": {
                "active": dm.is_active,
                "reference_set": dm.is_active,
                "reference_samples": dm._reference.shape[0] if dm._reference is not None else 0,
            },
            "model_server": {
                "champion": champion,
                "challenger": challenger,
            },
            "adaptive_sizer": {
                "active": True,
                "current_penalty": dm.penalty,
            },
            "timestamp_ms": now_ms(),
        })

        if self._redis:
            await self._redis.set(_PIPELINE_KEY, payload, ex=_STATUS_TTL)

    async def _publish_drift_status(self) -> None:
        dm = self._drift
        if not dm.is_active:
            return

        psi_scores = dm.last_psi_scores
        if not psi_scores:
            return

        features = []
        for name, psi in psi_scores.items():
            if psi > 0.25:
                severity = "high"
            elif psi > 0.10:
                severity = "warn"
            else:
                severity = "ok"
            features.append({"feature": name, "psi": psi, "severity": severity})

        payload = orjson.dumps({
            "features": features,
            "overall_penalty": dm.penalty,
        })

        if self._redis:
            # Global drift (not per-strategy — DriftMonitor is global)
            await self._redis.set(f"{_DRIFT_KEY_PREFIX}__global__", payload, ex=_DRIFT_TTL)

    # ── Per-signal inference record ──────────────────────────────────

    async def record_inference(
        self,
        *,
        strategy_id: str,
        symbol: str,
        signal_type: str,
        model_score: float,
        anomaly_penalty: float,
        drift_penalty: float,
        regime_penalty: float,
        correlation_penalty: float,
        final_confidence: float,
        quantity: int,
    ) -> None:
        """Push an inference record to a capped Redis list."""
        record = orjson.dumps({
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "symbol": symbol,
            "model_score": model_score,
            "anomaly_penalty": anomaly_penalty,
            "drift_penalty": drift_penalty,
            "regime_penalty": regime_penalty,
            "correlation_penalty": correlation_penalty,
            "final_confidence": final_confidence,
            "quantity": quantity,
            "signal": signal_type,
        })
        key = f"{_INFERENCE_KEY_PREFIX}{strategy_id}"
        if self._redis:
            pipe = self._redis.pipeline()
            pipe.lpush(key, record)
            pipe.ltrim(key, 0, _MAX_INFERENCES - 1)
            pipe.expire(key, _INFERENCE_TTL)
            await pipe.execute()
