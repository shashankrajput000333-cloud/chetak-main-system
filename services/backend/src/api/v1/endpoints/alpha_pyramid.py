"""Alpha Pyramid API -- 11 endpoints for alpha generation monitoring."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....services.base import AlphaReadService, FeatureStoreReadService, ReconciliationReadService
from ...deps import get_alpha_read_service, get_feature_store_service, get_reconciliation_service

router = APIRouter()
alpha_limiter = rate_limiter.dependency("alpha_pyramid", max_requests=30, window_seconds=60)


class UniverseRankingsResponse(BaseModel):
    rankings: list[dict[str, Any]] = []
    selected_count: int = 0

class LayerAttributionResponse(BaseModel):
    layers: list[dict[str, Any]] = []
    total_sharpe: float = 0.0

class FeatureStoreStatusResponse(BaseModel):
    total_vectors: int = 0
    symbols_covered: int = 0
    latest: str | None = None
    version: str = ""

class FeatureFreshnessResponse(BaseModel):
    symbols: list[dict[str, Any]] = []
    stale_count: int = 0

class ReconciliationResponse(BaseModel):
    entries: list[dict[str, Any]] = []
    overall_accuracy: float = 0.0
    period_days: int = 30

class BacktestComparisonResponse(BaseModel):
    backtest_sharpe: float = 0.0
    live_sharpe: float = 0.0
    gap: float = 0.0

class AlphaDecayResponse(BaseModel):
    decay_half_life_min: int = 0
    decay_curve: list[dict[str, Any]] = []

class SectorHeatmapResponse(BaseModel):
    sectors: list[dict[str, Any]] = []
    date: str = ""

class SignalPipelineResponse(BaseModel):
    active_symbols: int = 0
    signals_today: int = 0
    avg_latency_ms: float = 0.0


@router.get("/universe", response_model=UniverseRankingsResponse)
async def get_universe_rankings(
    limit: int = Query(20, ge=1, le=200),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: AlphaReadService = Depends(get_alpha_read_service),
):
    entries = await svc.get_universe_rankings(limit=limit)
    return UniverseRankingsResponse(
        rankings=entries,
        selected_count=sum(1 for e in entries if e.get("selected")),
    )


@router.get("/layers", response_model=LayerAttributionResponse)
async def get_layer_attribution(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: AlphaReadService = Depends(get_alpha_read_service),
):
    return LayerAttributionResponse(**(await svc.get_layer_attribution()))


@router.get("/features/status", response_model=FeatureStoreStatusResponse)
async def get_feature_status(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: FeatureStoreReadService = Depends(get_feature_store_service),
):
    return FeatureStoreStatusResponse(**(await svc.get_feature_status()))


@router.get("/features/importance")
async def get_feature_importance(
    model_version: str | None = None,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: FeatureStoreReadService = Depends(get_feature_store_service),
):
    return await svc.get_feature_importance(model_version)


@router.get("/features/freshness", response_model=FeatureFreshnessResponse)
async def get_feature_freshness(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: FeatureStoreReadService = Depends(get_feature_store_service),
):
    return FeatureFreshnessResponse(**(await svc.get_feature_freshness()))


@router.get("/models")
async def get_model_comparison(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: AlphaReadService = Depends(get_alpha_read_service),
):
    return await svc.get_model_comparison()


@router.get("/reconciliation", response_model=ReconciliationResponse)
async def get_reconciliation(
    days: int = Query(30, ge=1, le=365),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: ReconciliationReadService = Depends(get_reconciliation_service),
):
    return ReconciliationResponse(**(await svc.get_reconciliation(days=days)))


@router.get("/backtest-comparison", response_model=BacktestComparisonResponse)
async def get_backtest_comparison(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: ReconciliationReadService = Depends(get_reconciliation_service),
):
    return BacktestComparisonResponse(**(await svc.get_backtest_comparison()))


@router.get("/alpha-decay", response_model=AlphaDecayResponse)
async def get_alpha_decay(
    strategy_id: str | None = None,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: ReconciliationReadService = Depends(get_reconciliation_service),
):
    return AlphaDecayResponse(**(await svc.get_alpha_decay(strategy_id)))


@router.get("/sectors", response_model=SectorHeatmapResponse)
async def get_sector_heatmap(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: AlphaReadService = Depends(get_alpha_read_service),
):
    return SectorHeatmapResponse(**(await svc.get_sector_heatmap()))


@router.get("/pipeline", response_model=SignalPipelineResponse)
async def get_signal_pipeline(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(alpha_limiter),
    svc: AlphaReadService = Depends(get_alpha_read_service),
):
    return SignalPipelineResponse(**(await svc.get_signal_pipeline_status()))
