"""Intelligence Center API — leaderboard, allocation, ML comparison, autopilot log.

Refactored to use IntelligenceService (service-layer DI).
All Redis access flows through the service's RedisReader/RedisWriter protocols.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ....core.auth import get_current_user
from ....services.base import IntelligenceService
from ...deps import get_intelligence_service
from ..schemas.common import OverrideResponse

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Response Models ──────────────────────────────────────────────────


class LeaderboardEntry(BaseModel):
    rank: int = 0
    strategy_type: str = ""
    symbol: str = ""
    blended_sharpe: float = 0.0
    pnl_20d: float = 0.0
    win_rate: float = 0.0
    allocation: float = 0.0
    active: bool = False
    reason: str = ""


class AllocationSummary(BaseModel):
    total_budget: float
    active_capital: float
    cash: float
    by_strategy_type: dict[str, float]
    regime: str = "unknown"


class MlModelEntry(BaseModel):
    symbol: str
    champion_model: str = "none"
    accuracy_pct: float = 0.0
    prediction_count: int = 0
    pnl_attribution: float = 0.0
    challenger: str | None = None


class AutoPilotLogEntry(BaseModel):
    timestamp: str = ""
    action: str = ""
    strategy_type: str = ""
    symbol: str = ""
    allocation: float = 0.0
    blended_sharpe: float = 0.0
    reason: str = ""


class OverrideRequest(BaseModel):
    strategy_type: str
    symbol: str
    active: bool


class AutoPilotConfig(BaseModel):
    risk_budget: float = 500_000
    min_sharpe: float = 0.3
    max_single_pct: float = 0.30
    max_type_pct: float = 0.50
    enabled: bool = True


# ── Endpoints (thin handlers — delegate to IntelligenceService) ──────


@router.get("/leaderboard", response_model=list[LeaderboardEntry])
async def get_leaderboard(
    _=Depends(get_current_user),
    svc: IntelligenceService = Depends(get_intelligence_service),
):
    """Strategy x symbol rankings with allocations."""
    entries = await svc.get_leaderboard()
    return [LeaderboardEntry(**e) for e in entries]


@router.get("/allocation", response_model=AllocationSummary)
async def get_allocation(
    _=Depends(get_current_user),
    svc: IntelligenceService = Depends(get_intelligence_service),
):
    """Current capital allocation breakdown."""
    result = await svc.get_allocation()
    return AllocationSummary(
        total_budget=result.total_budget,
        active_capital=result.active_capital,
        cash=result.cash,
        by_strategy_type=result.by_strategy_type,
    )


@router.get("/ml-comparison", response_model=list[MlModelEntry])
async def get_ml_comparison(
    _=Depends(get_current_user),
    svc: IntelligenceService = Depends(get_intelligence_service),
):
    """Model accuracy + profit attribution per symbol."""
    entries = await svc.get_ml_comparison()
    return [MlModelEntry(**e) for e in entries]


@router.get("/autopilot-log", response_model=list[AutoPilotLogEntry])
async def get_autopilot_log(
    page: int = 1,
    limit: int = 50,
    _=Depends(get_current_user),
    svc: IntelligenceService = Depends(get_intelligence_service),
):
    """Decision history (paginated, last 30 days)."""
    start = (page - 1) * limit
    entries = await svc.get_autopilot_log(start=start, limit=limit)
    return [AutoPilotLogEntry(**e) for e in entries]


@router.post("/override", response_model=OverrideResponse)
async def create_override(
    body: OverrideRequest,
    _=Depends(get_current_user),
    svc: IntelligenceService = Depends(get_intelligence_service),
):
    """Manual enable/disable override (24h duration)."""
    allocation = 1.0 if body.active else 0.0
    return await svc.create_override(body.strategy_type, body.symbol, allocation)


@router.get("/config", response_model=AutoPilotConfig)
async def get_config(
    _=Depends(get_current_user),
    svc: IntelligenceService = Depends(get_intelligence_service),
):
    """Get auto-pilot configuration."""
    data = await svc.get_config()
    return AutoPilotConfig(**data)


@router.put("/config", response_model=AutoPilotConfig)
async def update_config(
    body: AutoPilotConfig,
    _=Depends(get_current_user),
    svc: IntelligenceService = Depends(get_intelligence_service),
):
    """Update auto-pilot settings."""
    data = await svc.update_config(**body.model_dump())
    return AutoPilotConfig(**data)
