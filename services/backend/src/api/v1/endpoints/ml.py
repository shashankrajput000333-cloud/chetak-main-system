"""ML Dashboard endpoints — read ML pipeline state from Redis (published by brain).

Refactored to use MLService (service-layer DI).
All Redis access flows through the service's RedisReader protocol.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....services.base import MLService
from ...deps import get_ml_service

router = APIRouter()
ml_limiter = rate_limiter.dependency("ml", max_requests=60, window_seconds=60)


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


class CalibrationBin(BaseModel):
    predicted: float
    actual: float
    count: int


class CalibrationResponse(BaseModel):
    bins: list[CalibrationBin] = []
    brier_score: float = 0.0
    model_name: str = ""


class RegimeSymbolState(BaseModel):
    symbol: str = ""
    regime: str = "unknown"
    confidence: float = 0.0
    hurst: float | None = None
    updated_at: float = 0.0


class RegimeStateResponse(BaseModel):
    symbols: list[RegimeSymbolState] = []


# ── Endpoints (thin handlers — delegate to MLService) ────────────


@router.get("/status", response_model=MlPipelineStatus)
async def ml_pipeline_status(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
    svc: MLService = Depends(get_ml_service),
):
    """Get ML pipeline status (anomaly detector, drift monitor, model server)."""
    state = await svc.get_pipeline_status()
    return MlPipelineStatus(
        anomaly_detector=AnomalyDetectorStatus(
            active=bool(state.anomaly_symbols),
        ),
        model_server=ModelServerStatus(
            champion=ModelInfo(**state.models[0]) if state.models else None,
        ),
    )


@router.get("/drift/{strategy_id}", response_model=DriftStatus)
async def ml_drift_status(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
    svc: MLService = Depends(get_ml_service),
):
    """Get feature drift status. Drift is global (not per-strategy)."""
    data = await svc.get_drift_status(strategy_id)
    features = [DriftFeature(**f) for f in data.get("features", [])]
    return DriftStatus(
        strategy_id=strategy_id,
        features=features,
        overall_penalty=data.get("overall_penalty", 1.0),
    )


@router.get("/inference/{strategy_id}", response_model=InferenceHistory)
async def ml_inference_history(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
    svc: MLService = Depends(get_ml_service),
    last_n: int = Query(50, ge=1, le=200),
):
    """Get recent ML inference records for a strategy."""
    records = await svc.get_inference_history(strategy_id, last_n=last_n)
    return InferenceHistory(
        strategy_id=strategy_id,
        records=[InferenceRecord(**r) for r in records],
    )


@router.get("/anomaly-state", response_model=AnomalyStateResponse)
async def ml_anomaly_state(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
    svc: MLService = Depends(get_ml_service),
):
    """Get per-symbol anomaly detector state from Redis DB 2."""
    data = await svc.get_anomaly_state()
    symbols = [SymbolAnomalyState(**s) for s in data.get("symbols", [])]
    return AnomalyStateResponse(symbols=symbols, total_symbols=len(symbols))


@router.get("/calibration", response_model=CalibrationResponse)
async def ml_calibration(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(ml_limiter),
    svc: MLService = Depends(get_ml_service),
):
    """Get model calibration curve data from Redis DB 4 (ML store)."""
    data = await svc.get_calibration()
    bins = [CalibrationBin(**b) for b in data.get("bins", [])]
    return CalibrationResponse(
        bins=bins,
        brier_score=data.get("brier_score", 0.0),
        model_name=data.get("model_name", ""),
    )


@router.get("/regime-state", response_model=RegimeStateResponse)
async def get_regime_state(
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(ml_limiter),
    svc: MLService = Depends(get_ml_service),
):
    """Get per-symbol regime state from Redis DB 2."""
    data = await svc.get_regime_state()
    symbols = [RegimeSymbolState(**s) for s in data.get("symbols", [])]
    return RegimeStateResponse(symbols=symbols)
