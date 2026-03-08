"""Intelligence Center API — leaderboard, allocation, ML comparison, autopilot log."""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ....core.auth import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Response Models ──────────────────────────────────────────────────


class LeaderboardEntry(BaseModel):
    rank: int = 0
    strategy_type: str
    symbol: str
    blended_sharpe: float
    pnl_20d: float = 0.0
    win_rate: float = 0.0
    allocation: float
    active: bool
    reason: str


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
    timestamp: str
    action: str
    strategy_type: str
    symbol: str
    allocation: float
    blended_sharpe: float
    reason: str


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


# ── Helper ───────────────────────────────────────────────────────────


async def _get_redis(request: Request, db: int):
    """Get Redis connection for specified DB."""
    manager = getattr(request.app.state, "redis_manager", None)
    if manager is None:
        raise HTTPException(503, "Redis not available")
    return await manager.get(db)


# ── Endpoints ────────────────────────────────────────────────────────


@router.get("/leaderboard", response_model=list[LeaderboardEntry])
async def get_leaderboard(request: Request, _=Depends(get_current_user)):
    """Strategy x symbol rankings with allocations."""
    redis = await _get_redis(request, 3)
    date_str = datetime.now(UTC).strftime("%Y-%m-%d")
    raw = await redis.get(f"autopilot:snapshot:{date_str}")
    if not raw:
        return []
    entries = json.loads(raw)
    result = []
    for i, e in enumerate(entries):
        result.append(
            LeaderboardEntry(
                rank=i + 1,
                strategy_type=e.get("strategy_type", ""),
                symbol=e.get("symbol", ""),
                blended_sharpe=e.get("blended_sharpe", 0.0),
                pnl_20d=e.get("pnl_20d", 0.0),
                win_rate=e.get("win_rate_20d", 0.0),
                allocation=e.get("allocation", 0.0),
                active=e.get("active", False),
                reason=e.get("reason", ""),
            )
        )
    return result


@router.get("/allocation", response_model=AllocationSummary)
async def get_allocation(request: Request, _=Depends(get_current_user)):
    """Current capital allocation breakdown."""
    redis = await _get_redis(request, 3)

    # Read config for total budget
    config_raw = await redis.get("autopilot:config")
    config = json.loads(config_raw) if config_raw else {}
    total_budget = config.get("risk_budget", 500_000)

    date_str = datetime.now(UTC).strftime("%Y-%m-%d")
    raw = await redis.get(f"autopilot:snapshot:{date_str}")
    if not raw:
        return AllocationSummary(
            total_budget=total_budget,
            active_capital=0,
            cash=total_budget,
            by_strategy_type={},
        )

    entries = json.loads(raw)
    by_type: dict[str, float] = {}
    active_capital = 0.0
    for e in entries:
        if e.get("active"):
            alloc = e.get("allocation", 0.0)
            st = e.get("strategy_type", "other")
            by_type[st] = by_type.get(st, 0) + alloc
            active_capital += alloc

    return AllocationSummary(
        total_budget=total_budget,
        active_capital=round(active_capital, 2),
        cash=round(total_budget - active_capital, 2),
        by_strategy_type=by_type,
    )


@router.get("/ml-comparison", response_model=list[MlModelEntry])
async def get_ml_comparison(request: Request, _=Depends(get_current_user)):
    """Model accuracy + profit attribution per symbol."""
    redis = await _get_redis(request, 4)
    keys = await redis.keys("ml:model:*:meta")
    result = []
    for key in keys:
        raw = await redis.get(key)
        if not raw:
            continue
        data = json.loads(raw)
        result.append(
            MlModelEntry(
                symbol=data.get("symbol", ""),
                champion_model=data.get("champion_model", "none"),
                accuracy_pct=data.get("accuracy_pct", 0.0),
                prediction_count=data.get("prediction_count", 0),
                pnl_attribution=data.get("pnl_attribution", 0.0),
                challenger=data.get("challenger"),
            )
        )
    return result


@router.get("/autopilot-log", response_model=list[AutoPilotLogEntry])
async def get_autopilot_log(
    request: Request,
    page: int = 1,
    limit: int = 50,
    _=Depends(get_current_user),
):
    """Decision history (paginated, last 30 days)."""
    redis = await _get_redis(request, 3)

    # Scan for all autopilot:log:* keys
    all_entries: list[dict] = []
    cursor = b"0"
    while True:
        cursor, keys = await redis.scan(cursor, match="autopilot:log:*", count=100)
        for key in keys:
            raw = await redis.get(key)
            if raw:
                try:
                    entries = json.loads(raw)
                    all_entries.extend(entries)
                except json.JSONDecodeError:
                    pass
        if cursor == b"0":
            break

    # Sort by timestamp descending
    all_entries.sort(key=lambda e: e.get("timestamp", ""), reverse=True)

    # Paginate
    start = (page - 1) * limit
    page_entries = all_entries[start : start + limit]

    return [AutoPilotLogEntry(**e) for e in page_entries]


@router.post("/override")
async def create_override(
    request: Request,
    body: OverrideRequest,
    _=Depends(get_current_user),
):
    """Manual enable/disable override (24h duration)."""
    redis = await _get_redis(request, 3)
    key = f"autopilot:override:{body.strategy_type}:{body.symbol}"
    await redis.set(
        key,
        json.dumps(
            {"active": body.active, "timestamp": datetime.now(UTC).isoformat()}
        ),
        ex=86400,
    )

    # Publish config update
    redis2 = await _get_redis(request, 2)
    await redis2.publish(
        "config:strategy_updated",
        json.dumps(
            {
                "strategy_type": body.strategy_type,
                "symbol": body.symbol,
                "active": body.active,
                "reason": "manual_override",
            }
        ),
    )

    return {"status": "ok", "expires_in": "24h"}


@router.get("/config", response_model=AutoPilotConfig)
async def get_config(request: Request, _=Depends(get_current_user)):
    """Get auto-pilot configuration."""
    redis = await _get_redis(request, 3)
    raw = await redis.get("autopilot:config")
    if not raw:
        return AutoPilotConfig()
    return AutoPilotConfig(**json.loads(raw))


@router.put("/config", response_model=AutoPilotConfig)
async def update_config(
    request: Request,
    body: AutoPilotConfig,
    _=Depends(get_current_user),
):
    """Update auto-pilot settings."""
    redis = await _get_redis(request, 3)
    await redis.set("autopilot:config", body.model_dump_json())
    return body
