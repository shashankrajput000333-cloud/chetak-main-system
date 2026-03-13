"""Analytics endpoints -- performance attribution and reporting."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from ....analytics.performance_attribution import PerformanceAttributionEngine
from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....repositories.base import TradeLogRepository
from ...deps import get_trade_log_repo

router = APIRouter()
analytics_limiter = rate_limiter.dependency("analytics_query", max_requests=20, window_seconds=60)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class StrategyAttribution(BaseModel):
    strategy_id: str = ""
    pnl: float = 0.0
    trade_count: int = 0
    win_rate: float = 0.0


class SymbolAttribution(BaseModel):
    symbol: str = ""
    pnl: float = 0.0
    trade_count: int = 0


class AttributionResponse(BaseModel):
    total_pnl: float = 0.0
    total_trades: int = 0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    by_strategy: list[StrategyAttribution] = []
    by_symbol: list[SymbolAttribution] = []


class MonthlyEntry(BaseModel):
    year: int
    month: int
    pnl: float = 0.0
    return_pct: float = 0.0
    trade_count: int = 0


class MonthlyResponse(BaseModel):
    entries: list[MonthlyEntry] = []
    best_month_pnl: float = 0.0
    worst_month_pnl: float = 0.0


class ByStrategyEntry(BaseModel):
    strategy_id: str
    total_pnl: float = 0.0
    trade_count: int = 0
    win_rate: float = 0.0
    sharpe: float = 0.0
    max_drawdown_pct: float = 0.0


class ByStrategyResponse(BaseModel):
    strategies: list[ByStrategyEntry] = []


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/attribution", response_model=AttributionResponse)
async def get_attribution(
    start_date: str | None = None,
    end_date: str | None = None,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    trade_repo: TradeLogRepository = Depends(get_trade_log_repo),
):
    """Get P&L attribution report grouped by strategy and symbol."""
    trades = await trade_repo.list_trades(limit=10_000)
    engine = PerformanceAttributionEngine()
    # Engine expects TradeRecord objects; list_trades returns dicts from mock.
    # In production the adapter will convert; for now we pass whatever we have.
    if trades:
        engine.add_trades(trades)
    report = engine.generate_report()
    return AttributionResponse(
        total_pnl=report.total_pnl,
        total_trades=report.total_trades,
        win_rate=report.overall_win_rate,
        sharpe_ratio=report.overall_sharpe,
        by_strategy=[
            StrategyAttribution(
                strategy_id=s.dimension.removeprefix("strategy:"),
                pnl=s.total_pnl, trade_count=s.trade_count, win_rate=s.win_rate,
            )
            for s in report.by_strategy
        ],
        by_symbol=[
            SymbolAttribution(
                symbol=s.dimension.removeprefix("symbol:"),
                pnl=s.total_pnl, trade_count=s.trade_count,
            )
            for s in report.by_symbol
        ],
    )


@router.get("/monthly", response_model=MonthlyResponse)
async def get_monthly(
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(analytics_limiter),
    trade_repo: TradeLogRepository = Depends(get_trade_log_repo),
):
    """Get monthly P&L summary."""
    rows = await trade_repo.aggregate_monthly_pnl()
    entries = [
        MonthlyEntry(
            year=r.get("year", 0), month=r.get("month", 0),
            pnl=r.get("pnl", 0.0), return_pct=r.get("return_pct", 0.0),
            trade_count=r.get("trade_count", 0),
        )
        for r in rows
    ]
    pnl_values = [e.pnl for e in entries] or [0.0]
    return MonthlyResponse(
        entries=entries,
        best_month_pnl=max(pnl_values),
        worst_month_pnl=min(pnl_values),
    )


@router.get("/by-strategy", response_model=ByStrategyResponse)
async def get_by_strategy(
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(analytics_limiter),
    trade_repo: TradeLogRepository = Depends(get_trade_log_repo),
):
    """Get performance breakdown by strategy."""
    rows = await trade_repo.aggregate_by_strategy()
    strategies = [
        ByStrategyEntry(
            strategy_id=r.get("strategy_id", ""),
            total_pnl=r.get("total_pnl", 0.0),
            trade_count=r.get("trade_count", 0),
            win_rate=r.get("win_rate", 0.0),
            sharpe=r.get("sharpe", 0.0),
            max_drawdown_pct=r.get("max_drawdown_pct", 0.0),
        )
        for r in rows
    ]
    return ByStrategyResponse(strategies=strategies)


@router.get("/attribution/brinson")
async def get_brinson_attribution(
    period: int = Query(default=20, ge=1, le=252),
    _user: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
):
    """Brinson-Fachler factor attribution vs Nifty 50 benchmark."""
    from ....analytics.performance_attribution import brinson_decompose

    # For now, return empty result as data sources need to be wired separately
    result = brinson_decompose({}, {}, {}, {})
    return {
        "period_days": period,
        "portfolio_return": result.portfolio_return,
        "benchmark_return": result.benchmark_return,
        "active_return": result.active_return,
        "allocation_effect": result.allocation_effect,
        "selection_effect": result.selection_effect,
        "interaction_effect": result.interaction_effect,
        "sectors": [
            {
                "sector": s.sector,
                "portfolio_weight": s.portfolio_weight,
                "benchmark_weight": s.benchmark_weight,
                "allocation": s.allocation_effect,
                "selection": s.selection_effect,
                "interaction": s.interaction_effect,
            }
            for s in result.sectors
        ],
    }
