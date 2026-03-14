"""ML Dashboard endpoints -- read ML pipeline state from Redis (published by brain)."""
from __future__ import annotations

import orjson
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter

router = APIRouter()
ml_limiter = rate_limiter.dependency("ml", max_requests=60, window_seconds=60)

_PIPELINE_KEY = "ml:pipeline:status"
_DRIFT_KEY_PREFIX = "ml:drift:"
_INFERENCE_KEY_PREFIX = "ml:inferences:"
_ANOMALY_STATE_PREFIX = "ml:anomaly:"


# ── Response Models ──────────────────────────────────────────────


class AnomalyDetectorStatus(BaseModel):
    active: bool = False
    warmup_current: int = 0
    warmup_required: int = 200
    threshold: float = 4.5


class DriftMonitorStatus(BaseModel):
    active: bool = False
    reference_set: bool = False
    reference_samples: int = 0


class ModelInfo(BaseModel):
    name: str = ""
    version: str = ""
    accuracy: float = 0.0
    predictions: int = 0


class ModelServerStatus(BaseModel):
    champion: ModelInfo | None = None
    challenger: ModelInfo | None = None


class AdaptiveSizerStatus(BaseModel):
    active: bool = True
    current_penalty: float = 1.0


class MlPipelineStatus(BaseModel):
    anomaly_detector: AnomalyDetectorStatus = AnomalyDetectorStatus()
    drift_monitor: DriftMonitorStatus = DriftMonitorStatus()
    model_server: ModelServerStatus = ModelServerStatus()
    adaptive_sizer: AdaptiveSizerStatus = AdaptiveSizerStatus()


class DriftFeature(BaseModel):
    feature: str
    psi: float
    severity: str = "ok"


class DriftStatus(BaseModel):
    strategy_id: str
    features: list[DriftFeature] = []
    overall_penalty: float = 1.0


class InferenceRecord(BaseModel):
    timestamp: str = ""
    symbol: str = ""
    model_score: float = 0.0
    anomaly_penalty: float = 1.0
    drift_penalty: float = 1.0
    regime_penalty: float = 1.0
    correlation_penalty: float = 1.0
    final_confidence: float = 1.0
    quantity: int = 0
    signal: str = "HOLD"


class InferenceHistory(BaseModel):
    strategy_id: str
    records: list[InferenceRecord] = []


# ── Helpers ──────────────────────────────────────────────────────


async def _redis_get(request: Request, key: str) -> dict | None:
    """Read a JSON value from Redis DB 2 (engine session DB)."""
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return None
    try:
        redis = await rm.get(2, decode_responses=False)
        raw = await redis.get(key)
        if raw:
            return orjson.loads(raw)
    except Exception:
        pass
    return None


async def _redis_lrange(request: Request, key: str, start: int, stop: int) -> list[dict]:
    """Read a list of JSON values from Redis DB 2."""
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return []
    try:
        redis = await rm.get(2, decode_responses=False)
        items = await redis.lrange(key, start, stop)
        return [orjson.loads(item) for item in items]
    except Exception:
        return []


# ── Endpoints ────────────────────────────────────────────────────


@router.get("/status", response_model=MlPipelineStatus)
async def ml_pipeline_status(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
):
    """Get ML pipeline status (anomaly detector, drift monitor, model server)."""
    data = await _redis_get(request, _PIPELINE_KEY)
    if data is None:
        return MlPipelineStatus()
    return MlPipelineStatus(**data)


@router.get("/drift/{strategy_id}", response_model=DriftStatus)
async def ml_drift_status(
    request: Request,
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
):
    """Get feature drift status. Drift is global (not per-strategy)."""
    # DriftMonitor is global; try strategy-specific key first, fall back to global
    data = await _redis_get(request, f"{_DRIFT_KEY_PREFIX}{strategy_id}")
    if data is None:
        data = await _redis_get(request, f"{_DRIFT_KEY_PREFIX}__global__")
    if data is None:
        return DriftStatus(strategy_id=strategy_id)
    return DriftStatus(strategy_id=strategy_id, **data)


@router.get("/inference/{strategy_id}", response_model=InferenceHistory)
async def ml_inference_history(
    request: Request,
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
    last_n: int = Query(50, ge=1, le=200),
):
    """Get recent ML inference records for a strategy."""
    records = await _redis_lrange(
        request, f"{_INFERENCE_KEY_PREFIX}{strategy_id}", 0, last_n - 1,
    )
    return InferenceHistory(
        strategy_id=strategy_id,
        records=[InferenceRecord(**r) for r in records],
    )


# ── v3.0: Anomaly State ────────────────────────────────────────


class SymbolAnomalyState(BaseModel):
    symbol: str
    threshold_multiplier: float = 1.5
    effective_threshold: float = 4.5
    observations: int = 0
    fpr: float = 0.0
    status: str = "warmup"


class AnomalyStateResponse(BaseModel):
    symbols: list[SymbolAnomalyState] = []
    total_symbols: int = 0


@router.get("/anomaly-state", response_model=AnomalyStateResponse)
async def ml_anomaly_state(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
):
    """Get per-symbol anomaly detector state from Redis DB 2."""
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return AnomalyStateResponse()
    try:
        redis = await rm.get(2, decode_responses=False)
        # MlStatePublisher stores per-symbol state
        raw = await redis.get("ml:anomaly:state")
        if raw:
            data = orjson.loads(raw)
            symbols = [
                SymbolAnomalyState(
                    symbol=s.get("symbol", ""),
                    threshold_multiplier=round(float(s.get("threshold_multiplier", 1.5)), 2),
                    effective_threshold=round(float(s.get("effective_threshold", 4.5)), 2),
                    observations=int(s.get("observations", 0)),
                    fpr=round(float(s.get("fpr", 0.0)), 4),
                    status="active" if int(s.get("observations", 0)) >= 200 else "warmup",
                )
                for s in data.get("symbols", [])
            ]
            return AnomalyStateResponse(symbols=symbols, total_symbols=len(symbols))
    except Exception:
        pass
    return AnomalyStateResponse()


# ── v3.0: Calibration Curve ────────────────────────────────────


class CalibrationBin(BaseModel):
    predicted: float
    actual: float
    count: int


class CalibrationResponse(BaseModel):
    bins: list[CalibrationBin] = []
    brier_score: float = 0.0
    model_name: str = ""


@router.get("/calibration", response_model=CalibrationResponse)
async def ml_calibration(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
):
    """Get model calibration curve data from Redis DB 4 (ML store)."""
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return CalibrationResponse()
    try:
        redis = await rm.get(4, decode_responses=False)
        raw = await redis.get("ml:calibration")
        if raw:
            data = orjson.loads(raw)
            bins = [
                CalibrationBin(
                    predicted=round(float(b.get("predicted", 0.0)), 3),
                    actual=round(float(b.get("actual", 0.0)), 3),
                    count=int(b.get("count", 0)),
                )
                for b in data.get("bins", [])
            ]
            return CalibrationResponse(
                bins=bins,
                brier_score=round(float(data.get("brier_score", 0.0)), 4),
                model_name=data.get("model_name", ""),
            )
    except Exception:
        pass
    return CalibrationResponse()
