"""Backtesting API routes."""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from ..backtesting.engine import BacktestConfig, BacktestEngine
from ..backtesting.report_generator import generate_report

router = APIRouter(prefix="/backtest", tags=["backtest"])

# In-memory store of completed results (keyed by backtest_id).
# Production would use Redis/DB; adequate for single-instance simulation pod.
_results: dict[str, Any] = {}


class BacktestRequest(BaseModel):
    strategy_type: str
    symbols: list[str]
    start_date: str
    end_date: str
    params: dict[str, Any] = {}
    initial_capital: float = 100_000.0
    slippage_bps: float = 5.0
    max_position_size: int = 500
    allow_short: bool = False


class BacktestResponse(BaseModel):
    backtest_id: str
    status: str
    message: str = ""


class BacktestResultSummary(BaseModel):
    backtest_id: str
    strategy_name: str
    total_pnl: float
    total_trades: int
    win_rate: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    profit_factor: float
    elapsed_ms: float


@router.post("/run", response_model=BacktestResultSummary)
async def run_backtest(req: BacktestRequest, request: Request):
    """Run a backtest synchronously and return summary metrics."""
    dsn = getattr(request.app.state, "dsn", "")
    engine = BacktestEngine(dsn=dsn)
    config = BacktestConfig(
        strategy_name=req.strategy_type,
        strategy_params=req.params,
        symbols=req.symbols,
        start_date=req.start_date,
        end_date=req.end_date,
        initial_capital=req.initial_capital,
        slippage_bps=req.slippage_bps,
        max_position_size=req.max_position_size,
        allow_short=req.allow_short,
    )
    result = await engine.run(config)
    bid = str(uuid.uuid4())
    _results[bid] = result

    return BacktestResultSummary(
        backtest_id=bid,
        strategy_name=config.strategy_name,
        total_pnl=result.total_pnl,
        total_trades=result.total_trades,
        win_rate=result.win_rate,
        sharpe_ratio=result.sharpe_ratio,
        sortino_ratio=result.sortino_ratio,
        max_drawdown=result.max_drawdown,
        profit_factor=result.profit_factor,
        elapsed_ms=result.elapsed_ms,
    )


@router.get("/results/{backtest_id}")
async def get_results(backtest_id: str):
    """Return summary metrics for a completed backtest."""
    result = _results.get(backtest_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return BacktestResultSummary(
        backtest_id=backtest_id,
        strategy_name=result.config.strategy_name,
        total_pnl=result.total_pnl,
        total_trades=result.total_trades,
        win_rate=result.win_rate,
        sharpe_ratio=result.sharpe_ratio,
        sortino_ratio=result.sortino_ratio,
        max_drawdown=result.max_drawdown,
        profit_factor=result.profit_factor,
        elapsed_ms=result.elapsed_ms,
    )


@router.get("/report/{backtest_id}", response_class=HTMLResponse)
async def get_report(backtest_id: str):
    """Return a self-contained HTML report for a completed backtest."""
    result = _results.get(backtest_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return generate_report(result)


@router.get("/list")
async def list_backtests():
    """List all completed backtests in this session."""
    return [
        {
            "backtest_id": bid,
            "strategy_name": r.config.strategy_name,
            "total_pnl": r.total_pnl,
            "total_trades": r.total_trades,
        }
        for bid, r in _results.items()
    ]
