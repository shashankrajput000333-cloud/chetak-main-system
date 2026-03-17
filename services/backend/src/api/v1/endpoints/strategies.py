"""Strategy management endpoints -- CRUD for strategy configs."""
from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from ....core.auth import require_roles
from ....repositories.base import StrategyRecord, StrategyRepository
from ...deps import get_strategy_repo

logger = logging.getLogger(__name__)

router = APIRouter()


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


def _to_response(r: StrategyRecord) -> StrategyResponse:
    return StrategyResponse(
        id=r.strategy_id,
        strategy_id=r.strategy_id,
        name=r.name,
        type=r.strategy_type,
        strategy_type=r.strategy_type,
        symbols=r.symbols,
        parameters=r.params,
        params=r.params,
        enabled=r.enabled,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


@router.get("/", response_model=list[StrategyResponse])
async def list_strategies(
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """List all strategies from the database."""
    records = await repo.list_strategies()
    return [_to_response(r) for r in records]


@router.post("/", response_model=StrategyResponse, status_code=status.HTTP_201_CREATED)
async def create_strategy(
    req: StrategyCreate,
    _: dict = Depends(require_roles("admin", "trader")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """Create a new strategy and persist to DB."""
    record = StrategyRecord(
        strategy_id=str(uuid.uuid4()),
        name=req.name,
        strategy_type=req.strategy_type,
        symbols=req.symbols,
        params=req.params,
        enabled=True,
        risk_budget=req.risk_budget,
        max_position_size=req.max_position_size,
    )
    await repo.insert(record)
    return _to_response(record)


@router.get("/{strategy_id}", response_model=StrategyResponse)
async def get_strategy(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """Retrieve a specific strategy by ID."""
    record = await repo.get_by_id(strategy_id)
    if not record:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return _to_response(record)


class StrategyVersionResponse(BaseModel):
    version: int
    parameters: dict[str, Any]
    change_reason: str = ""
    created_at: str = ""


@router.patch("/{strategy_id}", response_model=StrategyResponse)
async def update_strategy(
    strategy_id: str,
    req: StrategyUpdate,
    request: Request,
    user: dict = Depends(require_roles("admin", "trader")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """Partially update a strategy's configuration.

    When params are updated, a new version record is created for audit trail.
    Publishes to ``config:strategy_updated`` Redis channel for live hot-reload.
    """
    record = await repo.get_by_id(strategy_id)
    if not record:
        raise HTTPException(status_code=404, detail="Strategy not found")

    update_fields = {k: v for k, v in req.model_dump(exclude_unset=True).items() if v is not None}
    if update_fields:
        # Create version snapshot if params changed
        if "params" in update_fields:
            await repo.create_version(
                strategy_id=strategy_id,
                parameters=update_fields["params"],
                change_reason=f"Updated by {user.get('sub', 'unknown')}",
                user_id=None,
            )
        await repo.update(strategy_id, **update_fields)

        # Publish config update for live hot-reload by strategy engine (Redis DB 2)
        redis_mgr = getattr(request.app.state, "redis_manager", None)
        if redis_mgr is not None:
            try:
                import orjson
                config_redis = await redis_mgr.get(2)
                await config_redis.publish(
                    "config:strategy_updated",
                    orjson.dumps({"strategy_id": strategy_id, "params": update_fields}),
                )
            except Exception:
                logger.warning("Failed to publish config update for %s", strategy_id)

    updated = await repo.get_by_id(strategy_id)
    return _to_response(updated)  # type: ignore[arg-type]


@router.get("/{strategy_id}/versions", response_model=list[StrategyVersionResponse])
async def list_strategy_versions(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """List all parameter versions for a strategy."""
    record = await repo.get_by_id(strategy_id)
    if not record:
        raise HTTPException(status_code=404, detail="Strategy not found")
    versions = await repo.list_versions(strategy_id)
    return versions


@router.delete("/{strategy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_strategy(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """Delete a strategy from the database."""
    record = await repo.get_by_id(strategy_id)
    if not record:
        raise HTTPException(status_code=404, detail="Strategy not found")
    await repo.delete(strategy_id)


@router.post("/{strategy_id}/enable", response_model=StrategyResponse)
async def enable_strategy(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """Enable a strategy (convenience wrapper for PATCH enabled=True)."""
    record = await repo.get_by_id(strategy_id)
    if not record:
        raise HTTPException(status_code=404, detail="Strategy not found")
    await repo.update(strategy_id, enabled=True)
    updated = await repo.get_by_id(strategy_id)
    return _to_response(updated)  # type: ignore[arg-type]


@router.post("/{strategy_id}/disable", response_model=StrategyResponse)
async def disable_strategy(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """Disable a strategy (convenience wrapper for PATCH enabled=False)."""
    record = await repo.get_by_id(strategy_id)
    if not record:
        raise HTTPException(status_code=404, detail="Strategy not found")
    await repo.update(strategy_id, enabled=False)
    updated = await repo.get_by_id(strategy_id)
    return _to_response(updated)  # type: ignore[arg-type]


class StrategyMetricsResponse(BaseModel):
    strategy_id: str
    total_pnl: float = 0.0
    win_rate: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    active_positions: int = 0


@router.get("/{strategy_id}/metrics", response_model=StrategyMetricsResponse)
async def get_strategy_metrics(
    strategy_id: str,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """Get performance metrics for a strategy from trade_log."""
    record = await repo.get_by_id(strategy_id)
    if not record:
        raise HTTPException(status_code=404, detail="Strategy not found")

    # Try to aggregate from trade_log table via direct query
    from ...deps import _pool
    try:
        pool = _pool(request)
        rows = await pool.fetch(
            """
            SELECT side, fill_price, quantity, total_charges
            FROM trade_log
            WHERE strategy_id = $1
            """,
            strategy_id,
        )
    except Exception:
        logger.warning("get_strategy_metrics DB query failed for %s", strategy_id, exc_info=True)
        rows = []

    total_pnl = 0.0
    winning = 0
    losing = 0
    for row in rows:
        net = float(row.get("fill_price", 0)) * int(row.get("quantity", 0)) - float(row.get("total_charges", 0))
        side = row.get("side", "")
        pnl = net if side == "sell" else -net
        total_pnl += pnl
        if pnl > 0:
            winning += 1
        elif pnl < 0:
            losing += 1

    total_trades = len(rows)
    win_rate = (winning / total_trades * 100) if total_trades > 0 else 0.0

    return StrategyMetricsResponse(
        strategy_id=strategy_id,
        total_pnl=round(total_pnl, 2),
        win_rate=round(win_rate, 2),
        total_trades=total_trades,
        winning_trades=winning,
        losing_trades=losing,
    )


# ---------------------------------------------------------------------------
# v3.0: Regime Performance Breakdown
# ---------------------------------------------------------------------------


class RegimePerformanceEntry(BaseModel):
    regime: str
    trades: int = 0
    win_rate: float = 0.0
    total_pnl: float = 0.0


class RegimePerformanceResponse(BaseModel):
    strategy_id: str
    entries: list[RegimePerformanceEntry] = []


@router.get("/{strategy_id}/regime-performance", response_model=RegimePerformanceResponse)
async def get_regime_performance(
    strategy_id: str,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    repo: StrategyRepository = Depends(get_strategy_repo),
):
    """Get per-regime win rates for a strategy from Redis."""
    record = await repo.get_by_id(strategy_id)
    if not record:
        raise HTTPException(status_code=404, detail="Strategy not found")

    import orjson as _orjson

    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return RegimePerformanceResponse(strategy_id=strategy_id)

    try:
        redis = await rm.get(2, decode_responses=False)
        raw = await redis.get(f"perf:{strategy_id}:regime")
        if raw:
            data = _orjson.loads(raw)
            entries = [
                RegimePerformanceEntry(
                    regime=e.get("regime", "unknown"),
                    trades=int(e.get("trades", 0)),
                    win_rate=round(float(e.get("win_rate", 0.0)), 2),
                    total_pnl=round(float(e.get("total_pnl", 0.0)), 2),
                )
                for e in data.get("regimes", [])
            ]
            return RegimePerformanceResponse(strategy_id=strategy_id, entries=entries)
    except Exception:
        logger.warning("get_regime_performance Redis read failed for %s", strategy_id, exc_info=True)
    return RegimePerformanceResponse(strategy_id=strategy_id)
