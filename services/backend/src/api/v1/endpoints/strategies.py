"""Strategy management endpoints -- CRUD for strategy configs.

Refactored to use service-layer DI (StrategyService ABC).
Business logic lives in ``services/impl/strategy_service.py``.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from ....core.auth import require_roles
from ....services.base import StrategyDetail, StrategyService
from ...deps import get_strategy_repo, get_strategy_service

logger = logging.getLogger(__name__)

router = APIRouter()


# ── Request Models ─────────────────────────────────────────────


class StrategyCreate(BaseModel):
    name: str
    strategy_type: str
    symbols: list[str]
    params: dict[str, Any] = {}
    risk_budget: float = 50_000.0
    max_position_size: int = 100


class StrategyUpdate(BaseModel):
    name: str | None = None
    params: dict[str, Any] | None = None
    risk_budget: float | None = None
    enabled: bool | None = None


# ── Response Models ────────────────────────────────────────────


class StrategyResponse(BaseModel):
    id: str = ""
    strategy_id: str
    name: str
    type: str = ""
    strategy_type: str
    symbols: list[str]
    parameters: dict[str, Any] = {}
    params: dict[str, Any]
    enabled: bool
    created_at: int = 0
    updated_at: int = 0


class StrategyVersionResponse(BaseModel):
    version: int
    parameters: dict[str, Any]
    change_reason: str = ""
    created_at: str = ""


class StrategyMetricsResponse(BaseModel):
    strategy_id: str
    total_pnl: float = 0.0
    win_rate: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    active_positions: int = 0


class RegimePerformanceEntry(BaseModel):
    regime: str
    trades: int = 0
    win_rate: float = 0.0
    total_pnl: float = 0.0


class RegimePerformanceResponse(BaseModel):
    strategy_id: str
    entries: list[RegimePerformanceEntry] = []


# ── Mappers ────────────────────────────────────────────────────


def _to_response(d: StrategyDetail) -> StrategyResponse:
    return StrategyResponse(
        id=d.strategy_id, strategy_id=d.strategy_id,
        name=d.name, type=d.strategy_type, strategy_type=d.strategy_type,
        symbols=d.symbols, parameters=d.params, params=d.params,
        enabled=d.enabled, created_at=d.created_at, updated_at=d.updated_at,
    )


# ── Endpoints (thin handlers — delegate to StrategyService) ───


@router.get("/", response_model=list[StrategyResponse])
async def list_strategies(
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """List all strategies from the database."""
    details = await svc.list_strategies()
    return [_to_response(d) for d in details]


@router.post("/", response_model=StrategyResponse, status_code=status.HTTP_201_CREATED)
async def create_strategy(
    req: StrategyCreate,
    _: dict = Depends(require_roles("admin", "trader")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """Create a new strategy and persist to DB."""
    detail = await svc.create_strategy(
        name=req.name, strategy_type=req.strategy_type,
        symbols=req.symbols, params=req.params,
        risk_budget=req.risk_budget, max_position_size=req.max_position_size,
    )
    return _to_response(detail)


@router.get("/{strategy_id}", response_model=StrategyResponse)
async def get_strategy(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """Retrieve a specific strategy by ID."""
    detail = await svc.get_strategy(strategy_id)
    return _to_response(detail)


@router.patch("/{strategy_id}", response_model=StrategyResponse)
async def update_strategy(
    strategy_id: str,
    req: StrategyUpdate,
    _: dict = Depends(require_roles("admin", "trader")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """Partially update a strategy's configuration.

    When params are updated, a new version record is created for audit trail.
    Publishes to ``config:strategy_updated`` Redis channel for live hot-reload.
    """
    update_fields = {k: v for k, v in req.model_dump(exclude_unset=True).items() if v is not None}
    detail = await svc.update_strategy(strategy_id, **update_fields)
    return _to_response(detail)


@router.get("/{strategy_id}/versions", response_model=list[StrategyVersionResponse])
async def list_strategy_versions(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo=Depends(get_strategy_repo),
):
    """List all parameter versions for a strategy."""
    # Versions use repo directly — no service abstraction needed for this read.
    from ....core.error_handling import NotFoundError

    record = await repo.get_by_id(strategy_id)
    if not record:
        raise NotFoundError("Strategy", strategy_id)
    return await repo.list_versions(strategy_id)


@router.delete("/{strategy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_strategy(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """Delete a strategy from the database."""
    await svc.delete_strategy(strategy_id)


@router.post("/{strategy_id}/enable", response_model=StrategyResponse)
async def enable_strategy(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """Enable a strategy (convenience wrapper for PATCH enabled=True)."""
    detail = await svc.enable_strategy(strategy_id)
    return _to_response(detail)


@router.post("/{strategy_id}/disable", response_model=StrategyResponse)
async def disable_strategy(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """Disable a strategy (convenience wrapper for PATCH enabled=False)."""
    detail = await svc.disable_strategy(strategy_id)
    return _to_response(detail)


@router.get("/{strategy_id}/metrics", response_model=StrategyMetricsResponse)
async def get_strategy_metrics(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """Get performance metrics for a strategy from trade_log."""
    pnl = await svc.get_strategy_metrics(strategy_id)
    return StrategyMetricsResponse(
        strategy_id=pnl.strategy_id,
        total_pnl=pnl.total_pnl,
        win_rate=pnl.win_rate,
        total_trades=pnl.trade_count,
        winning_trades=pnl.win_count,
        losing_trades=pnl.loss_count,
    )


@router.get("/{strategy_id}/regime-performance", response_model=RegimePerformanceResponse)
async def get_regime_performance(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    svc: StrategyService = Depends(get_strategy_service),
):
    """Get per-regime win rates for a strategy from Redis."""
    entries = await svc.get_regime_performance(strategy_id)
    return RegimePerformanceResponse(
        strategy_id=strategy_id,
        entries=[RegimePerformanceEntry(**e) for e in entries],
    )
