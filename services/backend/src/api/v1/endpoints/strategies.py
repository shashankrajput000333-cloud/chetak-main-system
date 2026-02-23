"""Strategy management endpoints -- CRUD for strategy configs."""
from __future__ import annotations
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from typing import Any
from ....core.auth import require_roles
from ...deps import get_strategy_repo
from ....repositories.base import StrategyRepository
from ....repositories.base import StrategyRecord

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
    strategy_id: str
    name: str
    strategy_type: str
    symbols: list[str]
    params: dict[str, Any]
    enabled: bool


def _to_response(r: StrategyRecord) -> StrategyResponse:
    return StrategyResponse(
        strategy_id=r.strategy_id,
        name=r.name,
        strategy_type=r.strategy_type,
        symbols=r.symbols,
        params=r.params,
        enabled=r.enabled,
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
