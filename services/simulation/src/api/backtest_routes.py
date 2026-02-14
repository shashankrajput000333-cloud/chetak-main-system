"""Backtesting API routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/backtest", tags=["backtest"])


class BacktestRequest(BaseModel):
    strategy_type: str
    symbols: list[str]
    start_date: str
    end_date: str
    params: dict[str, Any] = {}
    initial_capital: float = 100_000.0


class BacktestResponse(BaseModel):
    backtest_id: str
    status: str
    message: str = ""


@router.post("/run", response_model=BacktestResponse)
async def run_backtest(req: BacktestRequest):
    return BacktestResponse(
        backtest_id="pending", status="queued", message="Backtest queued for execution"
    )


@router.get("/results/{backtest_id}")
async def get_results(backtest_id: str):
    return {"backtest_id": backtest_id, "status": "not_found"}


@router.get("/list")
async def list_backtests():
    return []
