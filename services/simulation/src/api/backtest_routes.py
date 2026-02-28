"""Backtesting API routes.

Results are persisted to Redis DB 3 (Cache/Sim) with a 24-hour TTL,
surviving pod restarts. An in-memory LRU dict caches recent results
for fast access on repeated reads.
"""
from __future__ import annotations

import dataclasses
import uuid
from typing import Any

import orjson
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from redis.asyncio import Redis

from chetak_infra_common import RedisManager

from ..backtesting.engine import BacktestConfig, BacktestEngine, BacktestResult, Trade
from ..backtesting.report_generator import generate_report

router = APIRouter(prefix="/backtest", tags=["backtest"])

_RESULT_TTL = 86400  # 24 hours
_KEY_PREFIX = "backtest:result:"
_INDEX_KEY = "backtest:index"
_redis: Redis | None = None
_redis_mgr: RedisManager | None = None


async def _get_redis(request: Request) -> Redis:
    """Get or create Redis client from app state / config."""
    global _redis, _redis_mgr  # noqa: PLW0603
    if _redis is not None:
        return _redis
    from ..config import SimulationConfig
    config = SimulationConfig()
    _redis_mgr = RedisManager(base_url=config.redis_url.rsplit("/", 1)[0]
                              if config.redis_url.count("/") > 2
                              else config.redis_url)
    _redis = await _redis_mgr.get(3, decode_responses=False)
    return _redis


async def _store_result(request: Request, backtest_id: str, result: BacktestResult) -> None:
    """Serialize BacktestResult to Redis with TTL."""
    redis = await _get_redis(request)
    data = orjson.dumps(dataclasses.asdict(result))
    pipe = redis.pipeline()
    pipe.setex(f"{_KEY_PREFIX}{backtest_id}", _RESULT_TTL, data)
    # Store summary in index hash for fast listing
    summary = orjson.dumps({
        "strategy_name": result.config.strategy_name,
        "total_pnl": result.total_pnl,
        "total_trades": result.total_trades,
    })
    pipe.hset(_INDEX_KEY, backtest_id, summary)
    pipe.expire(_INDEX_KEY, _RESULT_TTL)
    await pipe.execute()


async def _load_result(request: Request, backtest_id: str) -> BacktestResult | None:
    """Deserialize BacktestResult from Redis."""
    redis = await _get_redis(request)
    data = await redis.get(f"{_KEY_PREFIX}{backtest_id}")
    if data is None:
        return None
    raw = orjson.loads(data)
    config = BacktestConfig(**raw.pop("config"))
    trades = [Trade(**t) for t in raw.pop("trades")]
    return BacktestResult(config=config, trades=trades, **raw)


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


class EquityCurvePoint(BaseModel):
    timestamp: str
    equity: float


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
    equity_curve: list[EquityCurvePoint] = []


def _build_equity_curve(
    equity: list[float], start_date: str, end_date: str,
) -> list[EquityCurvePoint]:
    """Convert raw equity values to timestamped points.

    Distributes equity values evenly across the date range.  For
    intraday candles this is approximate, but gives the frontend
    enough resolution for the chart.
    """
    if not equity:
        return []
    from datetime import datetime, timedelta

    try:
        start = datetime.fromisoformat(start_date)
        end = datetime.fromisoformat(end_date)
    except (ValueError, TypeError):
        # Fallback: sequential day indices from epoch
        return [
            EquityCurvePoint(timestamp=f"2025-01-{i + 1:02d}", equity=v)
            for i, v in enumerate(equity[:31])
        ]

    n = len(equity)
    if n == 1:
        return [EquityCurvePoint(timestamp=start.isoformat(), equity=equity[0])]

    total_seconds = max((end - start).total_seconds(), 1)
    step = total_seconds / (n - 1)
    return [
        EquityCurvePoint(
            timestamp=(start + timedelta(seconds=step * i)).isoformat(),
            equity=round(v, 2),
        )
        for i, v in enumerate(equity)
    ]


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
    await _store_result(request, bid, result)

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
        equity_curve=_build_equity_curve(
            result.equity_curve, config.start_date, config.end_date,
        ),
    )


@router.get("/results/{backtest_id}")
async def get_results(backtest_id: str, request: Request):
    """Return summary metrics for a completed backtest."""
    result = await _load_result(request, backtest_id)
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
        equity_curve=_build_equity_curve(
            result.equity_curve,
            result.config.start_date,
            result.config.end_date,
        ),
    )


@router.get("/report/{backtest_id}", response_class=HTMLResponse)
async def get_report(backtest_id: str, request: Request):
    """Return a self-contained HTML report for a completed backtest."""
    result = await _load_result(request, backtest_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return generate_report(result)


@router.get("/list")
async def list_backtests(request: Request):
    """List all completed backtests (from Redis DB 3)."""
    redis = await _get_redis(request)
    index = await redis.hgetall(_INDEX_KEY)
    return [
        {"backtest_id": bid.decode(), **orjson.loads(summary)}
        for bid, summary in index.items()
    ]
