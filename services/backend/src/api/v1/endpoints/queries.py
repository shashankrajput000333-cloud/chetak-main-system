"""API endpoints for CQRS queries (Read Models).

NOTE: This module requires ``chetak-projections`` to be installed
(``pip install -e packages/chetak-projections``).  It is NOT registered
in the router until that dependency is available.
"""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from ...deps import get_redis, get_db_engine
from ....core.auth import get_current_user

# chetak_projections is an optional local package -- guarded import
try:
    from chetak_projections import PositionView, OrderBookView, PnLView  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    PositionView = OrderBookView = PnLView = None  # type: ignore[assignment,misc]

router = APIRouter()


@router.get("/positions", response_model=dict[str, Any])
async def get_positions(
    current_user: Annotated[dict, Depends(get_current_user)],
    redis_client: Annotated[Redis, Depends(get_redis)],
) -> dict[str, Any]:
    """
    Get current positions for the user.
    
    Reads from Redis PositionView projection.
    """
    view = PositionView(redis_client)
    user_id = current_user["id"]
    
    positions = await view.get_all_positions(user_id)
    
    # Convert Decimals to float/string for JSON response
    return {k: str(v) for k, v in positions.items()}


@router.get("/positions/{symbol}", response_model=dict[str, Any] | None)
async def get_position_details(
    symbol: str,
    current_user: Annotated[dict, Depends(get_current_user)],
    redis_client: Annotated[Redis, Depends(get_redis)],
) -> dict[str, Any] | None:
    """
    Get detailed position for a specific symbol.
    """
    view = PositionView(redis_client)
    user_id = current_user["id"]
    
    details = await view.get_position(user_id, symbol)
    if not details:
        raise HTTPException(status_code=404, detail="Position not found")
        
    return details


@router.get("/orders/open", response_model=list[dict[str, Any]])
async def get_open_orders(
    current_user: Annotated[dict, Depends(get_current_user)],
    redis_client: Annotated[Redis, Depends(get_redis)],
) -> list[dict[str, Any]]:
    """
    Get all open orders for the user.
    
    Reads from Redis OrderBookView projection.
    """
    view = OrderBookView(redis_client)
    user_id = current_user["id"]
    
    return await view.get_open_orders(user_id)


@router.get("/pnl/daily", response_model=dict[str, float])
async def get_daily_pnl(
    current_user: Annotated[dict, Depends(get_current_user)],
    db_engine: Annotated[AsyncEngine, Depends(get_db_engine)],
    date: str = Query(..., description="Date in YYYY-MM-DD format"),
) -> dict[str, float]:
    """
    Get realized P&L for a specific date.
    
    Reads from TimescaleDB PnLView projection.
    """
    view = PnLView(db_engine)
    user_id = current_user["id"]
    
    pnl = await view.get_daily_pnl(user_id, date)
    return {"date": date, "pnl": pnl}
