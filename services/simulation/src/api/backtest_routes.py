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
from ..backtesting.portfolio_engine import (
    PortfolioBacktestConfig,
    PortfolioBacktestEngine,
)
from ..backtesting.report_generator import generate_report
from ..backtesting.stress_test import (
    StressTestConfig,
    StressTestEngine,
    SyntheticShock,
)
from ..backtesting.vectorized_engine import VectorizedBacktestEngine
from ..parity.ml_backtest import MLBacktestConfig, run_ml_backtest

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
    from datetime import timedelta

    from chetak_config_common.clock import parse_iso_utc

    try:
        start = parse_iso_utc(start_date)
        end = parse_iso_utc(end_date)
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


@router.post("/run-vectorized", response_model=BacktestResultSummary)
async def run_vectorized_backtest(req: BacktestRequest, request: Request):
    """Run a vectorized (numpy-based) backtest -- faster but limited strategies."""
    dsn = getattr(request.app.state, "dsn", "")
    engine = VectorizedBacktestEngine(dsn=dsn)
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


# ---------------------------------------------------------------------------
# Stress testing
# ---------------------------------------------------------------------------

class SyntheticShockRequest(BaseModel):
    name: str
    shock_type: str
    description: str = ""
    params: dict[str, float] = {}


class StressTestRequest(BaseModel):
    strategy_type: str
    symbols: list[str]
    params: dict[str, Any] = {}
    initial_capital: float = 1_000_000.0
    slippage_bps: float = 5.0
    scenarios: list[str] = []
    synthetic_shocks: list[SyntheticShockRequest] = []
    base_start_date: str = ""
    base_end_date: str = ""


class ScenarioResultResponse(BaseModel):
    scenario_name: str
    scenario_type: str
    description: str
    max_drawdown: float
    max_drawdown_pct: float
    recovery_bars: int
    total_pnl: float
    total_trades: int
    worst_trade_pnl: float


class StressTestResponse(BaseModel):
    strategy_name: str
    scenarios: list[ScenarioResultResponse]
    worst_scenario: str
    aggregate_max_drawdown: float
    elapsed_ms: float


@router.post("/stress", response_model=StressTestResponse)
async def run_stress_test(req: StressTestRequest, request: Request):
    """Run stress test across historical crises and/or synthetic shocks."""
    dsn = getattr(request.app.state, "dsn", "")
    engine = StressTestEngine(dsn=dsn)

    shocks = [
        SyntheticShock(
            name=s.name,
            shock_type=s.shock_type,
            description=s.description,
            params=s.params,
        )
        for s in req.synthetic_shocks
    ]

    config = StressTestConfig(
        strategy_name=req.strategy_type,
        strategy_params=req.params,
        symbols=req.symbols,
        initial_capital=req.initial_capital,
        slippage_bps=req.slippage_bps,
        scenarios=req.scenarios,
        synthetic_shocks=shocks,
        base_start_date=req.base_start_date,
        base_end_date=req.base_end_date,
    )

    result = await engine.run(config)

    return StressTestResponse(
        strategy_name=result.strategy_name,
        scenarios=[
            ScenarioResultResponse(
                scenario_name=sc.scenario_name,
                scenario_type=sc.scenario_type,
                description=sc.description,
                max_drawdown=sc.max_drawdown,
                max_drawdown_pct=sc.max_drawdown_pct,
                recovery_bars=sc.recovery_bars,
                total_pnl=sc.total_pnl,
                total_trades=sc.total_trades,
                worst_trade_pnl=sc.worst_trade_pnl,
            )
            for sc in result.scenarios
        ],
        worst_scenario=result.worst_scenario,
        aggregate_max_drawdown=result.aggregate_max_drawdown,
        elapsed_ms=result.elapsed_ms,
    )


# ---------------------------------------------------------------------------
# Portfolio backtesting
# ---------------------------------------------------------------------------

class PortfolioStrategyEntry(BaseModel):
    name: str
    params: dict[str, Any] = {}
    symbols: list[str] = []


class PortfolioBacktestRequest(BaseModel):
    strategies: list[PortfolioStrategyEntry]
    total_capital: float = 1_000_000.0
    allocation: str = "equal_weight"
    rebalance_frequency: str = "none"
    start_date: str = ""
    end_date: str = ""
    slippage_bps: float = 5.0


class PerStrategyResult(BaseModel):
    strategy_name: str
    total_pnl: float
    total_trades: int
    sharpe_ratio: float
    max_drawdown: float
    win_rate: float


class PortfolioBacktestResponse(BaseModel):
    backtest_id: str
    per_strategy: list[PerStrategyResult]
    aggregate_pnl: float
    aggregate_sharpe: float
    aggregate_max_drawdown: float
    diversification_ratio: float
    correlation_matrix: list[list[float]]
    weights: list[float]
    aggregate_equity_curve: list[EquityCurvePoint]
    elapsed_ms: float


@router.post("/portfolio", response_model=PortfolioBacktestResponse)
async def run_portfolio_backtest(
    req: PortfolioBacktestRequest, request: Request,
) -> PortfolioBacktestResponse:
    """Run a multi-strategy portfolio backtest."""
    dsn = getattr(request.app.state, "dsn", "")
    bt_engine = BacktestEngine(dsn=dsn)
    portfolio_engine = PortfolioBacktestEngine(backtest_engine=bt_engine)

    config = PortfolioBacktestConfig(
        strategies=[s.model_dump() for s in req.strategies],
        total_capital=req.total_capital,
        allocation=req.allocation,
        rebalance_frequency=req.rebalance_frequency,
        start_date=req.start_date,
        end_date=req.end_date,
        slippage_bps=req.slippage_bps,
    )

    result = await portfolio_engine.run(config)
    bid = str(uuid.uuid4())

    per_strat = [
        PerStrategyResult(
            strategy_name=r.config.strategy_name,
            total_pnl=r.total_pnl,
            total_trades=r.total_trades,
            sharpe_ratio=r.sharpe_ratio,
            max_drawdown=r.max_drawdown,
            win_rate=r.win_rate,
        )
        for r in result.per_strategy_results
    ]

    return PortfolioBacktestResponse(
        backtest_id=bid,
        per_strategy=per_strat,
        aggregate_pnl=result.aggregate_pnl,
        aggregate_sharpe=result.aggregate_sharpe,
        aggregate_max_drawdown=result.aggregate_max_drawdown,
        diversification_ratio=result.diversification_ratio,
        correlation_matrix=result.correlation_matrix,
        weights=result.weights,
        aggregate_equity_curve=_build_equity_curve(
            result.aggregate_equity_curve, req.start_date, req.end_date,
        ),
        elapsed_ms=result.elapsed_ms,
    )


# ---------------------------------------------------------------------------
# ML Backtest
# ---------------------------------------------------------------------------


class MLBacktestRequest(BaseModel):
    strategy_name: str = "ml_signal"
    symbols: list[str] = []
    start_date: str = ""
    end_date: str = ""
    initial_capital: float = 1_000_000.0
    slippage_bps: float = 5.0
    model_type: str = "logistic"
    train_pct: float = 0.8


class MLFeatureImportance(BaseModel):
    feature_name: str
    importance: float


class MLBacktestResponse(BaseModel):
    backtest_id: str
    total_pnl: float
    total_trades: int
    win_rate: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    profit_factor: float
    model_accuracy: float
    feature_importance: list[MLFeatureImportance]
    equity_curve: list[EquityCurvePoint]
    elapsed_ms: float


@router.post("/ml", response_model=MLBacktestResponse)
async def run_ml_backtest_route(
    req: MLBacktestRequest, request: Request,
) -> MLBacktestResponse:
    """Run an ML-enhanced backtest with train/test split."""
    dsn = getattr(request.app.state, "dsn", "")
    config = MLBacktestConfig(
        strategy_name=req.strategy_name,
        symbols=req.symbols,
        start_date=req.start_date,
        end_date=req.end_date,
        initial_capital=req.initial_capital,
        slippage_bps=req.slippage_bps,
        model_type=req.model_type,
        train_pct=req.train_pct,
    )
    result = await run_ml_backtest(config, dsn=dsn)
    bid = str(uuid.uuid4())

    fi = [
        MLFeatureImportance(feature_name=k, importance=v)
        for k, v in result.feature_importance.items()
    ]

    return MLBacktestResponse(
        backtest_id=bid,
        total_pnl=result.total_pnl,
        total_trades=result.total_trades,
        win_rate=result.win_rate,
        sharpe_ratio=result.sharpe_ratio,
        sortino_ratio=result.sortino_ratio,
        max_drawdown=result.max_drawdown,
        profit_factor=result.profit_factor,
        model_accuracy=result.model_accuracy,
        feature_importance=fi,
        equity_curve=_build_equity_curve(
            result.equity_curve, req.start_date, req.end_date,
        ),
        elapsed_ms=result.elapsed_ms,
    )


# ---------------------------------------------------------------------------
# Parity: backtest-vs-live fill comparison
# ---------------------------------------------------------------------------


class ParityFillInput(BaseModel):
    strategy_id: str
    symbol: str
    side: str
    quantity: int
    fill_price: float
    backtest_price: float | None = None
    signal_timestamp: int  # epoch ms
    fill_timestamp: int  # epoch ms


class ParityComputeRequest(BaseModel):
    live_fills: list[ParityFillInput]
    backtest_fills: list[ParityFillInput]
    match_window_ms: int = 5000


class ParityReportResponse(BaseModel):
    signal_match_pct: float
    fill_price_slippage_bps: float
    pnl_divergence_pct: float
    missed_trades: int
    extra_trades: int
    total_live_fills: int
    total_backtest_fills: int


@router.post("/parity/compute", response_model=ParityReportResponse)
async def compute_parity(req: ParityComputeRequest) -> ParityReportResponse:
    """Compare live fills against backtest fills and return a parity report."""
    from ..parity.tracker import ParityFill, ParityTracker

    tracker = ParityTracker()
    live = [
        ParityFill(
            strategy_id=f.strategy_id,
            symbol=f.symbol,
            side=f.side,
            quantity=f.quantity,
            fill_price=f.fill_price,
            backtest_price=f.backtest_price,
            signal_timestamp=f.signal_timestamp,
            fill_timestamp=f.fill_timestamp,
        )
        for f in req.live_fills
    ]
    bt = [
        ParityFill(
            strategy_id=f.strategy_id,
            symbol=f.symbol,
            side=f.side,
            quantity=f.quantity,
            fill_price=f.fill_price,
            backtest_price=f.backtest_price,
            signal_timestamp=f.signal_timestamp,
            fill_timestamp=f.fill_timestamp,
        )
        for f in req.backtest_fills
    ]
    report = tracker.compute_parity(live, bt, match_window_ms=req.match_window_ms)
    return ParityReportResponse(
        signal_match_pct=report.signal_match_pct,
        fill_price_slippage_bps=report.fill_price_slippage_bps,
        pnl_divergence_pct=report.pnl_divergence_pct,
        missed_trades=report.missed_trades,
        extra_trades=report.extra_trades,
        total_live_fills=report.total_live_fills,
        total_backtest_fills=report.total_backtest_fills,
    )


@router.get("/parity/{strategy_id}")
async def get_parity_history(strategy_id: str) -> dict[str, Any]:
    """Retrieve historical parity data for a strategy (not yet implemented)."""
    raise HTTPException(status_code=404, detail="Not yet implemented")
