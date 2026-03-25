"""Dashboard summary endpoint — aggregate data for frontend dashboard.

Refactored to use SystemService (service-layer DI).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....services.base import SystemService
from ...deps import get_system_service

logger = logging.getLogger(__name__)

router = APIRouter()
dashboard_limiter = rate_limiter.dependency("dashboard", max_requests=30, window_seconds=60)


class DashboardSummary(BaseModel):
    total_strategies: int = 0
    active_strategies: int = 0
    total_orders_today: int = 0
    open_orders: int = 0
    filled_orders: int = 0
    total_positions: int = 0
    total_realized_pnl: float = 0.0
    kill_switch_active: bool = False
    kill_switch_reason: str = ""
    timestamp_ms: int = 0
    # KPI fields consumed by frontend KPICards widget
    today_pnl: float = 0.0
    total_equity: float = 0.0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    # Trading mode + meta (Sprint 4 overhaul)
    trading_mode: str = "paper"
    market_phase: str = "closed"
    data_freshness: str = "live"
    next_refresh_ms: int = 5000


@router.get("/summary", response_model=DashboardSummary)
async def dashboard_summary(
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(dashboard_limiter),
    svc: SystemService = Depends(get_system_service),
):
    """Aggregate dashboard data in a single call."""
    data = await svc.get_dashboard_summary()
    strategies = data.get("strategies", {})
    orders = data.get("orders", {})
    ks = data.get("kill_switch", {})

    kpi = data.get("kpi", {})

    # Sprint 4: Add market phase + trading mode metadata
    from src.api.v1.schemas.common import _REFRESH_MS, get_market_phase, get_trading_mode

    phase = get_market_phase()

    return DashboardSummary(
        total_strategies=strategies.get("total", 0),
        active_strategies=strategies.get("enabled", 0),
        total_orders_today=orders.get("total", 0),
        open_orders=orders.get("open", 0),
        filled_orders=orders.get("filled", 0),
        total_positions=data.get("positions", {}).get("total", 0),
        kill_switch_active=ks.get("triggered", False),
        timestamp_ms=data.get("timestamp", 0),
        today_pnl=kpi.get("today_pnl", 0.0),
        total_equity=kpi.get("total_equity", 0.0),
        win_rate=kpi.get("win_rate", 0.0),
        sharpe_ratio=kpi.get("sharpe_ratio", 0.0),
        trading_mode=get_trading_mode(),
        market_phase=phase,
        data_freshness="closing" if phase in ("post_market", "closed") else "live",
        next_refresh_ms=_REFRESH_MS.get(phase, 5000),
    )
