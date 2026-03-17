"""Dashboard summary endpoint -- aggregate data for frontend dashboard."""
from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....repositories.base import FillRepository, OrderRepository, StrategyRepository
from ...deps import get_fill_repo, get_order_repo, get_strategy_repo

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


@router.get("/summary", response_model=DashboardSummary)
async def dashboard_summary(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(dashboard_limiter),
    strategy_repo: StrategyRepository = Depends(get_strategy_repo),
    order_repo: OrderRepository = Depends(get_order_repo),
    fill_repo: FillRepository = Depends(get_fill_repo),
):
    """Aggregate dashboard data in a single call."""
    now_ms = int(time.time() * 1000)

    # Strategies
    try:
        all_strategies = await strategy_repo.list_strategies()
        active_strategies = [s for s in all_strategies if s.enabled]
    except Exception:
        logger.warning("dashboard_summary strategy list failed", exc_info=True)
        all_strategies = []
        active_strategies = []

    # Orders
    try:
        all_orders = await order_repo.list_orders(limit=1000)
        open_count = sum(1 for o in all_orders if o.status in ("submitted", "open", "partial"))
        filled_count = sum(1 for o in all_orders if o.status == "filled")
    except Exception:
        logger.warning("dashboard_summary order list failed", exc_info=True)
        all_orders = []
        open_count = 0
        filled_count = 0

    # Positions from fills
    try:
        fills = await fill_repo.list_recent(limit=10000)
        pos_qty: dict[str, int] = {}
        for f in fills:
            key = f"{f.symbol}:{f.side}"
            pos_qty[key] = pos_qty.get(key, 0) + f.quantity
        position_count = sum(1 for q in pos_qty.values() if q > 0)
    except Exception:
        logger.warning("dashboard_summary fill list failed", exc_info=True)
        position_count = 0

    # Kill switch
    oms_gateway = getattr(request.app.state, "oms_gateway", None)
    ks_active = False
    ks_reason = ""
    if oms_gateway is not None:
        ks = oms_gateway.kill_switch
        ks_active = ks.is_active
        ks_reason = ks.reason if ks.is_active else ""

    return DashboardSummary(
        total_strategies=len(all_strategies),
        active_strategies=len(active_strategies),
        total_orders_today=len(all_orders),
        open_orders=open_count,
        filled_orders=filled_count,
        total_positions=position_count,
        kill_switch_active=ks_active,
        kill_switch_reason=ks_reason,
        timestamp_ms=now_ms,
    )
