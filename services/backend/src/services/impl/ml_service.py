"""Concrete MLService -- ML pipeline monitoring via RedisReader protocol.

Reads anomaly-detector state, drift monitor, model server, inference
history, calibration, and regime state from Redis.  ZERO direct infra
imports (redis, asyncpg, aiokafka).  All Redis access goes through the
injected ``RedisReader`` protocol.
"""
from __future__ import annotations

import logging
from typing import Any

from ..base import MlPipelineState, MLService, RedisReader

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Redis key constants (match brain's MlStatePublisher / regime_publisher)
# ---------------------------------------------------------------------------

_PIPELINE_KEY = "ml:pipeline:status"
_DRIFT_KEY_PREFIX = "ml:drift:"
_INFERENCE_KEY_PREFIX = "ml:inferences:"
_ANOMALY_STATE_KEY = "ml:anomaly:state"
_CALIBRATION_KEY = "ml:calibration"
_REGIME_STATE_PREFIX = "regime:state:"

# Redis DB assignments
_DB_ENGINE = 2  # Sessions / Engine
_DB_ML = 4      # ML store

# Anomaly detector warmup threshold
_WARMUP_OBS = 200


# ---------------------------------------------------------------------------
# Pure helpers (no infra imports)
# ---------------------------------------------------------------------------


def _safe_float(value: Any, default: float = 0.0) -> float:
    """Coerce *value* to ``float``, returning *default* on failure."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    """Coerce *value* to ``int``, returning *default* on failure."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _parse_anomaly_symbols(raw_symbols: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse per-symbol anomaly state with rounding and status derivation."""
    result: list[dict[str, Any]] = []
    for s in raw_symbols:
        obs = _safe_int(s.get("observations", 0))
        result.append({
            "symbol": s.get("symbol", ""),
            "threshold_multiplier": round(_safe_float(s.get("threshold_multiplier", 1.5)), 2),
            "effective_threshold": round(_safe_float(s.get("effective_threshold", 4.5)), 2),
            "observations": obs,
            "fpr": round(_safe_float(s.get("fpr", 0.0)), 4),
            "status": "active" if obs >= _WARMUP_OBS else "warmup",
        })
    return result


def _parse_calibration_bins(raw_bins: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse calibration bins with rounding."""
    return [
        {
            "predicted": round(_safe_float(b.get("predicted", 0.0)), 3),
            "actual": round(_safe_float(b.get("actual", 0.0)), 3),
            "count": _safe_int(b.get("count", 0)),
        }
        for b in raw_bins
    ]


def _parse_drift_features(raw_features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse drift feature entries."""
    return [
        {
            "feature": f.get("feature", ""),
            "psi": _safe_float(f.get("psi", 0.0)),
            "severity": f.get("severity", "ok"),
        }
        for f in raw_features
    ]


def _parse_regime_symbol(symbol_name: str, data: dict[str, Any]) -> dict[str, Any]:
    """Build a regime symbol state dict from raw Redis data."""
    hurst_raw = data.get("hurst")
    return {
        "symbol": symbol_name,
        "regime": data.get("regime", "unknown"),
        "confidence": _safe_float(data.get("confidence", 0.0)),
        "hurst": float(hurst_raw) if hurst_raw is not None else None,
        "updated_at": _safe_float(data.get("updated_at", 0.0)),
    }


# ---------------------------------------------------------------------------
# Service Implementation
# ---------------------------------------------------------------------------


class MLServiceImpl(MLService):
    """Pure Q-Logic ML monitoring service.

    All Redis I/O is delegated to the ``RedisReader`` protocol -- no direct
    ``redis``, ``aioredis``, or ``asyncpg`` imports.
    """

    def __init__(self, redis_reader: RedisReader) -> None:
        self._redis = redis_reader

    # -- Pipeline status ----------------------------------------------------

    async def get_pipeline_status(self) -> MlPipelineState:
        """Read the aggregated ML pipeline snapshot from Redis DB 2."""
        data = await self._read_json(_DB_ENGINE, _PIPELINE_KEY)
        if data is None:
            return MlPipelineState(status="unknown")

        # Extract sub-component states into the DTO
        anomaly = data.get("anomaly_detector", {})
        drift = data.get("drift_monitor", {})
        model = data.get("model_server", {})
        sizer = data.get("adaptive_sizer", {})

        # Derive overall status: active if at least one component is active
        components_active = (
            anomaly.get("active", False)
            or drift.get("active", False)
            or sizer.get("active", True)
        )
        status = "active" if components_active else "inactive"

        models: list[dict[str, Any]] = []
        for role in ("champion", "challenger"):
            m = model.get(role)
            if m:
                models.append({
                    "role": role,
                    "name": m.get("name", ""),
                    "version": m.get("version", ""),
                    "accuracy": _safe_float(m.get("accuracy", 0.0)),
                    "predictions": _safe_int(m.get("predictions", 0)),
                })

        return MlPipelineState(
            status=status,
            models=models,
            anomaly_symbols={
                "active": anomaly.get("active", False),
                "warmup_current": _safe_int(anomaly.get("warmup_current", 0)),
                "warmup_required": _safe_int(anomaly.get("warmup_required", _WARMUP_OBS)),
                "threshold": _safe_float(anomaly.get("threshold", 4.5)),
            },
            drift={
                "active": drift.get("active", False),
                "reference_set": drift.get("reference_set", False),
                "reference_samples": _safe_int(drift.get("reference_samples", 0)),
                "sizer_penalty": _safe_float(sizer.get("current_penalty", 1.0)),
            },
        )

    # -- Drift --------------------------------------------------------------

    async def get_drift_status(self, strategy_id: str) -> dict[str, Any]:
        """Read feature drift status, falling back from strategy to global key."""
        data = await self._read_json(_DB_ENGINE, f"{_DRIFT_KEY_PREFIX}{strategy_id}")
        if data is None:
            data = await self._read_json(_DB_ENGINE, f"{_DRIFT_KEY_PREFIX}__global__")
        if data is None:
            return {
                "strategy_id": strategy_id,
                "features": [],
                "overall_penalty": 1.0,
            }

        return {
            "strategy_id": strategy_id,
            "features": _parse_drift_features(data.get("features", [])),
            "overall_penalty": _safe_float(data.get("overall_penalty", 1.0)),
        }

    # -- Inference history --------------------------------------------------

    async def get_inference_history(
        self, strategy_id: str, last_n: int = 50,
    ) -> list[dict[str, Any]]:
        """Read the last *last_n* inference records from Redis list."""
        import orjson

        key = f"{_INFERENCE_KEY_PREFIX}{strategy_id}"
        try:
            raw_items = await self._redis.lrange(_DB_ENGINE, key, 0, last_n - 1)
        except Exception:
            logger.warning("get_inference_history Redis read failed for %s", strategy_id, exc_info=True)
            return []

        records: list[dict[str, Any]] = []
        for raw in raw_items:
            try:
                r = orjson.loads(raw) if isinstance(raw, (bytes, str)) else raw
                records.append({
                    "timestamp": r.get("timestamp", ""),
                    "symbol": r.get("symbol", ""),
                    "model_score": _safe_float(r.get("model_score", 0.0)),
                    "anomaly_penalty": _safe_float(r.get("anomaly_penalty", 1.0)),
                    "drift_penalty": _safe_float(r.get("drift_penalty", 1.0)),
                    "regime_penalty": _safe_float(r.get("regime_penalty", 1.0)),
                    "correlation_penalty": _safe_float(r.get("correlation_penalty", 1.0)),
                    "final_confidence": _safe_float(r.get("final_confidence", 1.0)),
                    "quantity": _safe_int(r.get("quantity", 0)),
                    "signal": r.get("signal", "HOLD"),
                })
            except Exception:
                logger.debug("Skipping malformed inference record", exc_info=True)
        return records

    # -- Anomaly state ------------------------------------------------------

    async def get_anomaly_state(self) -> dict[str, Any]:
        """Read per-symbol anomaly detector state from Redis DB 2."""
        data = await self._read_json(_DB_ENGINE, _ANOMALY_STATE_KEY)
        if data is None:
            return {"symbols": [], "total_symbols": 0}

        symbols = _parse_anomaly_symbols(data.get("symbols", []))
        return {"symbols": symbols, "total_symbols": len(symbols)}

    # -- Calibration --------------------------------------------------------

    async def get_calibration(self) -> dict[str, Any]:
        """Read model calibration curve from Redis DB 4 (ML store)."""
        data = await self._read_json(_DB_ML, _CALIBRATION_KEY)
        if data is None:
            return {"bins": [], "brier_score": 0.0, "model_name": ""}

        return {
            "bins": _parse_calibration_bins(data.get("bins", [])),
            "brier_score": round(_safe_float(data.get("brier_score", 0.0)), 4),
            "model_name": data.get("model_name", ""),
        }

    # -- Regime state -------------------------------------------------------

    async def get_regime_state(self) -> dict[str, Any]:
        """Read per-symbol regime state by scanning ``regime:state:*`` keys."""
        import orjson

        try:
            keys = await self._redis.scan_keys(_DB_ENGINE, f"{_REGIME_STATE_PREFIX}*")
        except Exception:
            logger.warning("get_regime_state scan_keys failed", exc_info=True)
            return {"symbols": []}

        symbols: list[dict[str, Any]] = []
        for key in keys:
            try:
                raw = await self._redis.get(_DB_ENGINE, key)
                if not raw:
                    continue
                data = orjson.loads(raw)
                # Strip prefix to recover symbol name
                sym_name = key.replace(_REGIME_STATE_PREFIX, "")
                symbols.append(_parse_regime_symbol(sym_name, data))
            except Exception:
                logger.debug("Skipping malformed regime key %s", key, exc_info=True)

        return {"symbols": symbols}

    # -- Private helpers ----------------------------------------------------

    async def _read_json(self, db: int, key: str) -> dict[str, Any] | None:
        """Read a single JSON-encoded value from Redis, returning None on miss/error."""
        import orjson

        try:
            raw = await self._redis.get(db, key)
            if raw:
                return orjson.loads(raw)
        except Exception:
            logger.warning("Redis JSON read failed for db=%d key=%s", db, key, exc_info=True)
        return None
