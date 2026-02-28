"""Backtest endpoints -- proxy to arena (simulation service).

Forge acts as an authenticated gateway.  All actual backtest logic lives
in arena (Pod 8 -- :8003).  Endpoints map forge's ``/backtest/*`` to
arena's ``/backtest/*`` routes.
"""
from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter

logger = logging.getLogger(__name__)

router = APIRouter()
run_limiter = rate_limiter.dependency("backtest_run", max_requests=5, window_seconds=60)


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class BacktestRunRequest(BaseModel):
    strategy_name: str
    symbols: list[str]
    start_date: str
    end_date: str
    initial_capital: float = 1_000_000.0
    params: dict | None = None
    slippage_bps: float = 5.0


class BacktestMetrics(BaseModel):
    total_pnl: float = 0.0
    total_trades: int = 0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    profit_factor: float = 0.0
    elapsed_ms: float = 0.0


class EquityCurvePoint(BaseModel):
    timestamp: str
    equity: float


class BacktestResponse(BaseModel):
    backtest_id: str = ""
    strategy_name: str = ""
    status: str = ""
    metrics: BacktestMetrics = Field(default_factory=BacktestMetrics)
    equity_curve: list[EquityCurvePoint] = []
    message: str = ""


class BacktestListItem(BaseModel):
    backtest_id: str
    strategy_name: str = ""
    total_pnl: float = 0.0
    total_trades: int = 0


# ---------------------------------------------------------------------------
# Helper — reuse arena client from app state
# ---------------------------------------------------------------------------


def _get_arena_client(request: Request) -> httpx.AsyncClient:
    client: httpx.AsyncClient | None = getattr(request.app.state, "arena_client", None)
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Simulation service (arena) client not configured",
        )
    return client


async def _arena_request(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    json: dict | None = None,
    timeout: float = 120.0,
) -> dict | list:
    """Forward request to arena and handle errors."""
    try:
        resp = await client.request(method, path, json=json, timeout=timeout)
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail="Simulation service (arena) is unreachable",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Backtest timed out -- try a shorter date range",
        )

    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Backtest result not found")
    if resp.status_code == 400:
        detail = resp.json().get("detail", "Bad request to simulation service")
        raise HTTPException(status_code=400, detail=detail)
    if resp.status_code >= 500:
        logger.error("Arena returned %d: %s", resp.status_code, resp.text[:200])
        raise HTTPException(
            status_code=502,
            detail="Simulation service returned an error",
        )

    return resp.json()


# ---------------------------------------------------------------------------
# Endpoints -- proxy to arena
# ---------------------------------------------------------------------------


@router.post("/run", response_model=BacktestResponse)
async def run_backtest(
    req: BacktestRunRequest,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
):
    """Run a backtest (proxied to arena). May take 10-60s for large date ranges."""
    client = _get_arena_client(request)
    data = await _arena_request(client, "POST", "/backtest/run", json={
        "strategy_type": req.strategy_name,
        "symbols": req.symbols,
        "start_date": req.start_date,
        "end_date": req.end_date,
        "initial_capital": req.initial_capital,
        "params": req.params or {},
        "slippage_bps": req.slippage_bps,
    }, timeout=120.0)
    # Build equity curve from arena response
    raw_curve = data.get("equity_curve", [])
    curve = [
        EquityCurvePoint(
            timestamp=pt.get("timestamp", ""),
            equity=pt.get("equity", 0.0),
        )
        for pt in raw_curve
        if isinstance(pt, dict)
    ]

    return BacktestResponse(
        backtest_id=data.get("backtest_id", ""),
        strategy_name=data.get("strategy_name", req.strategy_name),
        status="completed",
        metrics=BacktestMetrics(
            total_pnl=data.get("total_pnl", 0.0),
            total_trades=data.get("total_trades", 0),
            win_rate=data.get("win_rate", 0.0),
            sharpe_ratio=data.get("sharpe_ratio", 0.0),
            sortino_ratio=data.get("sortino_ratio", 0.0),
            max_drawdown=data.get("max_drawdown", 0.0),
            profit_factor=data.get("profit_factor", 0.0),
            elapsed_ms=data.get("elapsed_ms", 0.0),
        ),
        equity_curve=curve,
    )


@router.get("/results/{backtest_id}", response_model=BacktestResponse)
async def get_backtest(
    backtest_id: str,
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
):
    """Retrieve a specific backtest result (proxied to arena)."""
    client = _get_arena_client(request)
    data = await _arena_request(client, "GET", f"/backtest/results/{backtest_id}")
    raw_curve = data.get("equity_curve", [])
    curve = [
        EquityCurvePoint(
            timestamp=pt.get("timestamp", ""),
            equity=pt.get("equity", 0.0),
        )
        for pt in raw_curve
        if isinstance(pt, dict)
    ]

    return BacktestResponse(
        backtest_id=data.get("backtest_id", backtest_id),
        strategy_name=data.get("strategy_name", ""),
        status="completed",
        metrics=BacktestMetrics(
            total_pnl=data.get("total_pnl", 0.0),
            total_trades=data.get("total_trades", 0),
            win_rate=data.get("win_rate", 0.0),
            sharpe_ratio=data.get("sharpe_ratio", 0.0),
            sortino_ratio=data.get("sortino_ratio", 0.0),
            max_drawdown=data.get("max_drawdown", 0.0),
            profit_factor=data.get("profit_factor", 0.0),
            elapsed_ms=data.get("elapsed_ms", 0.0),
        ),
        equity_curve=curve,
    )


@router.get("/list", response_model=list[BacktestListItem])
async def list_backtests(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
):
    """List recent backtest results (proxied to arena)."""
    client = _get_arena_client(request)
    data = await _arena_request(client, "GET", "/backtest/list")
    if not isinstance(data, list):
        return []
    return [
        BacktestListItem(
            backtest_id=item.get("backtest_id", ""),
            strategy_name=item.get("strategy_name", ""),
            total_pnl=item.get("total_pnl", 0.0),
            total_trades=item.get("total_trades", 0),
        )
        for item in data
    ]
