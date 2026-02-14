"""Strategy management endpoints -- CRUD for strategy configs."""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Any
from ....core.auth import require_roles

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


@router.get("/", response_model=list[StrategyResponse])
async def list_strategies(_: dict = Depends(require_roles("admin", "trader", "viewer"))):
    # TODO: Query from DB
    return []


@router.post("/", response_model=StrategyResponse, status_code=201)
async def create_strategy(req: StrategyCreate, _: dict = Depends(require_roles("admin", "trader"))):
    import uuid
    return StrategyResponse(
        strategy_id=str(uuid.uuid4()),
        name=req.name,
        strategy_type=req.strategy_type,
        symbols=req.symbols,
        params=req.params,
        enabled=True,
    )


@router.get("/{strategy_id}", response_model=StrategyResponse)
async def get_strategy(strategy_id: str, _: dict = Depends(require_roles("admin", "trader", "viewer"))):
    raise HTTPException(status_code=404, detail="Strategy not found")


@router.patch("/{strategy_id}", response_model=StrategyResponse)
async def update_strategy(
    strategy_id: str,
    req: StrategyUpdate,
    _: dict = Depends(require_roles("admin", "trader")),
):
    raise HTTPException(status_code=404, detail="Strategy not found")


@router.delete("/{strategy_id}", status_code=204)
async def delete_strategy(strategy_id: str, _: dict = Depends(require_roles("admin", "trader"))):
    pass
