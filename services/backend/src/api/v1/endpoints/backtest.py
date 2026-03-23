"""Backtest endpoints -- proxy to arena (simulation service).

Forge acts as an authenticated gateway.  All actual backtest logic lives
in arena (Pod 8 -- :8003).  Endpoints map forge's ``/backtest/*`` to
arena's ``/backtest/*`` routes.

Batch backtest endpoints dispatch long-running Celery tasks to rider
and poll results via Redis DB 3.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....services.base import RedisReader
from ...deps import get_arena_client, get_redis_reader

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


class VectorizedBacktestRequest(BaseModel):
    strategy_name: str
    symbols: list[str]
    start_date: str
    end_date: str
    initial_capital: float = 1_000_000.0
    params: dict | None = None
    slippage_bps: float = 5.0


class PortfolioStrategyEntry(BaseModel):
    name: str
    symbols: list[str] = []
    params: dict | None = None


class PortfolioBacktestRequest(BaseModel):
    strategies: list[PortfolioStrategyEntry]
    total_capital: float = 5_000_000.0
    allocation: str = "equal_weight"
    rebalance_frequency: str = "weekly"
    start_date: str
    end_date: str
    slippage_bps: float = 5.0


class StressTestRequest(BaseModel):
    strategy_name: str
    symbols: list[str]
    params: dict | None = None
    initial_capital: float = 1_000_000.0
    scenarios: list[str] | None = None
    slippage_bps: float = 5.0


class MLBacktestRequest(BaseModel):
    strategy_name: str
    symbols: list[str]
    start_date: str
    end_date: str
    initial_capital: float = 1_000_000.0
    model_type: str = "logistic"
    train_pct: float = 0.8
    slippage_bps: float = 5.0


class ParityComputeRequest(BaseModel):
    strategy_id: str
    start_date: str
    end_date: str


# ---------------------------------------------------------------------------
# Helper — forward request to arena and handle errors
# ---------------------------------------------------------------------------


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
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Run a backtest (proxied to arena). May take 10-60s for large date ranges."""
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
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Retrieve a specific backtest result (proxied to arena)."""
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
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """List recent backtest results (proxied to arena)."""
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


# ---------------------------------------------------------------------------
# Phase 3+4 proxy routes — vectorized, portfolio, stress, ML, parity
# ---------------------------------------------------------------------------


@router.post("/run-vectorized")
async def run_vectorized_backtest(
    req: VectorizedBacktestRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Run a vectorized (numpy-based) backtest (proxied to arena)."""
    data = await _arena_request(client, "POST", "/backtest/run-vectorized", json={
        "strategy_type": req.strategy_name,
        "symbols": req.symbols,
        "start_date": req.start_date,
        "end_date": req.end_date,
        "initial_capital": req.initial_capital,
        "params": req.params or {},
        "slippage_bps": req.slippage_bps,
    }, timeout=120.0)
    return data


@router.post("/portfolio")
async def run_portfolio_backtest(
    req: PortfolioBacktestRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Run a multi-strategy portfolio backtest (proxied to arena)."""
    data = await _arena_request(client, "POST", "/backtest/portfolio", json={
        "strategies": [s.model_dump() for s in req.strategies],
        "total_capital": req.total_capital,
        "allocation": req.allocation,
        "rebalance_frequency": req.rebalance_frequency,
        "start_date": req.start_date,
        "end_date": req.end_date,
        "slippage_bps": req.slippage_bps,
    }, timeout=180.0)
    return data


@router.post("/stress")
async def run_stress_test(
    req: StressTestRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Run stress test across historical crises (proxied to arena)."""
    data = await _arena_request(client, "POST", "/backtest/stress", json={
        "strategy_type": req.strategy_name,
        "symbols": req.symbols,
        "params": req.params or {},
        "initial_capital": req.initial_capital,
        "slippage_bps": req.slippage_bps,
        "scenarios": req.scenarios or [],
    }, timeout=180.0)
    return data


@router.post("/ml")
async def run_ml_backtest(
    req: MLBacktestRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Run an ML-enhanced backtest (proxied to arena)."""
    data = await _arena_request(client, "POST", "/backtest/ml", json={
        "strategy_name": req.strategy_name,
        "symbols": req.symbols,
        "start_date": req.start_date,
        "end_date": req.end_date,
        "initial_capital": req.initial_capital,
        "slippage_bps": req.slippage_bps,
        "model_type": req.model_type,
        "train_pct": req.train_pct,
    }, timeout=180.0)
    return data


@router.post("/parity/compute")
async def compute_parity(
    req: ParityComputeRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(run_limiter),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Compare live vs backtest fills (proxied to arena)."""
    data = await _arena_request(client, "POST", "/backtest/parity/compute", json={
        "strategy_id": req.strategy_id,
        "start_date": req.start_date,
        "end_date": req.end_date,
    })
    return data


@router.get("/parity/{strategy_id}")
async def get_parity_history(
    strategy_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    client: httpx.AsyncClient = Depends(get_arena_client),
):
    """Get parity history for a strategy (proxied to arena)."""
    data = await _arena_request(client, "GET", f"/backtest/parity/{strategy_id}")
    return data


# ---------------------------------------------------------------------------
# Batch Backtest -- multi-symbol x multi-timeframe via Celery
# ---------------------------------------------------------------------------

batch_limiter = rate_limiter.dependency("batch_backtest", max_requests=2, window_seconds=120)


class BatchBacktestRequest(BaseModel):
    """Request to run a batch backtest across symbols and timeframes."""

    strategy_name: str
    symbols: list[str] = Field(
        ...,
        description='Symbol list or ["nifty_200"] for all 202 constituents',
    )
    timeframes: list[str] = Field(
        default=["1m"],
        description="Candle timeframes for backtest",
    )
    params: dict[str, Any] = Field(default_factory=dict)
    start_date: str
    end_date: str
    initial_capital: float = 1_000_000.0
    slippage_bps: float = 5.0


class BatchBacktestSubmitResponse(BaseModel):
    """Response after queuing a batch backtest."""

    task_id: str
    status: str
    message: str


class BatchBacktestStatistics(BaseModel):
    """Aggregate statistics from batch backtest."""

    pbo: float | None = None
    min_btl_years: float | None = None
    best_trial: str = ""
    best_sharpe: float = 0.0
    deflated_sharpe_ratio: float | None = None
    n_trials: int = 0


class BatchSymbolResult(BaseModel):
    """Per-symbol, per-timeframe result summary."""

    symbol: str = ""
    timeframe: str = ""
    total_pnl: float = 0.0
    total_trades: int = 0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    profit_factor: float = 0.0
    elapsed_ms: float = 0.0
    error: str | None = None


class BatchBacktestStatusResponse(BaseModel):
    """Full batch backtest status and results."""

    task_id: str
    status: str
    strategy_name: str = ""
    total_runs: int = 0
    completed: int = 0
    errors: int = 0
    results: dict[str, dict[str, BatchSymbolResult]] = Field(default_factory=dict)
    statistics: BatchBacktestStatistics = Field(default_factory=BatchBacktestStatistics)


def _get_celery_app() -> Any:
    """Lazy import Celery app to dispatch tasks."""
    try:
        from celery import Celery

        celery_app = Celery(
            "chetak-worker",
            broker="redis://pulse:6379/0",
            backend="redis://pulse:6379/0",
        )
        return celery_app
    except ImportError:
        return None


@router.post("/batch", response_model=BatchBacktestSubmitResponse)
async def submit_batch_backtest(
    req: BatchBacktestRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(batch_limiter),
) -> BatchBacktestSubmitResponse:
    """Queue a batch backtest across multiple symbols and timeframes.

    Returns a task_id for polling.  Use ``GET /backtest/batch/{task_id}``
    to check progress and retrieve results.

    Pass ``symbols: ["nifty_200"]`` to expand to all 202 Nifty 200 symbols.
    """
    celery_app = _get_celery_app()
    if celery_app is None:
        raise HTTPException(
            status_code=503,
            detail="Celery not available -- worker service may be down",
        )

    # Calculate expected runs for the message
    n_symbols = len(req.symbols)
    if n_symbols == 1 and req.symbols[0].lower() == "nifty_200":
        n_symbols = 202
    n_timeframes = len(req.timeframes)
    total_runs = n_symbols * n_timeframes

    result = celery_app.send_task(
        "simulation.batch-backtest",
        kwargs={
            "strategy_name": req.strategy_name,
            "symbols": req.symbols,
            "timeframes": req.timeframes,
            "params": req.params,
            "start_date": req.start_date,
            "end_date": req.end_date,
            "initial_capital": req.initial_capital,
            "slippage_bps": req.slippage_bps,
        },
        queue="simulation",
    )

    return BatchBacktestSubmitResponse(
        task_id=result.id,
        status="PENDING",
        message=(
            f"Batch backtest queued: {n_symbols} symbols x "
            f"{n_timeframes} timeframes = {total_runs} runs"
        ),
    )


@router.get("/batch/{task_id}", response_model=BatchBacktestStatusResponse)
async def get_batch_backtest_status(
    task_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    redis_reader: RedisReader | None = Depends(get_redis_reader),
) -> BatchBacktestStatusResponse:
    """Poll batch backtest status and results.

    Results are stored in Redis DB 3 under ``batch_backtest:{task_id}``.
    Returns current progress (completed/total_runs) while running,
    and full results + PBO/MinBTL statistics once complete.
    """
    if redis_reader is None:
        raise HTTPException(status_code=503, detail="Redis not available")

    raw = await redis_reader.get(3, f"batch_backtest:{task_id}")

    if raw is None:
        # Check Celery task state as fallback
        celery_app = _get_celery_app()
        if celery_app is not None:
            async_result = celery_app.AsyncResult(task_id)
            state = async_result.state if async_result else "UNKNOWN"
            return BatchBacktestStatusResponse(
                task_id=task_id,
                status=state,
            )
        raise HTTPException(status_code=404, detail="Batch backtest not found")

    import orjson

    data = orjson.loads(raw)

    # Parse per-symbol results
    parsed_results: dict[str, dict[str, BatchSymbolResult]] = {}
    raw_results = data.get("results", {})
    for symbol, timeframe_map in raw_results.items():
        parsed_results[symbol] = {}
        for tf, result_data in timeframe_map.items():
            if isinstance(result_data, dict):
                parsed_results[symbol][tf] = BatchSymbolResult(
                    symbol=result_data.get("symbol", symbol),
                    timeframe=result_data.get("timeframe", tf),
                    total_pnl=result_data.get("total_pnl", 0.0),
                    total_trades=result_data.get("total_trades", 0),
                    win_rate=result_data.get("win_rate", 0.0),
                    sharpe_ratio=result_data.get("sharpe_ratio", 0.0),
                    sortino_ratio=result_data.get("sortino_ratio", 0.0),
                    max_drawdown=result_data.get("max_drawdown", 0.0),
                    profit_factor=result_data.get("profit_factor", 0.0),
                    elapsed_ms=result_data.get("elapsed_ms", 0.0),
                    error=result_data.get("error"),
                )

    # Parse statistics
    raw_stats = data.get("statistics", {})
    statistics = BatchBacktestStatistics(
        pbo=raw_stats.get("pbo"),
        min_btl_years=raw_stats.get("min_btl_years"),
        best_trial=raw_stats.get("best_trial", ""),
        best_sharpe=raw_stats.get("best_sharpe", 0.0),
        deflated_sharpe_ratio=raw_stats.get("deflated_sharpe_ratio"),
        n_trials=raw_stats.get("n_trials", 0),
    )

    return BatchBacktestStatusResponse(
        task_id=task_id,
        status=data.get("status", "UNKNOWN"),
        strategy_name=data.get("strategy_name", ""),
        total_runs=data.get("total_runs", 0),
        completed=data.get("completed", 0),
        errors=data.get("errors", 0),
        results=parsed_results,
        statistics=statistics,
    )
