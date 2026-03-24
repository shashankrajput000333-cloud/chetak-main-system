"""Analytics endpoints -- performance attribution, reporting, and v3.0 dashboards."""
from __future__ import annotations

import logging
import math
from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from ....analytics.performance_attribution import PerformanceAttributionEngine
from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....repositories.base import TradeLogRepository
from ....services.base import AnalyticsService
from ...deps import get_analytics_service, get_oms_gateway, get_trade_log_repo
from ..schemas.common import BrinsonAttributionResponse

logger = logging.getLogger(__name__)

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


@router.get("/attribution/brinson", response_model=BrinsonAttributionResponse)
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


# ---------------------------------------------------------------------------
# v3.0 Dashboard Endpoints
# ---------------------------------------------------------------------------



# ── Drawdown ────────────────────────────────────────────────────


class DrawdownPoint(BaseModel):
    date: str
    drawdown_pct: float


class DrawdownResponse(BaseModel):
    max_drawdown_pct: float = 0.0
    current_drawdown_pct: float = 0.0
    points: list[DrawdownPoint] = []


@router.get("/drawdown", response_model=DrawdownResponse)
async def get_drawdown(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Compute underwater drawdown curve from daily returns stored in Redis."""
    result = await svc.get_drawdown()
    points = [
        DrawdownPoint(date=d, drawdown_pct=dd)
        for d, dd in zip(result.dates, result.underwater_curve, strict=False)
    ]
    return DrawdownResponse(
        max_drawdown_pct=result.max_drawdown_pct,
        current_drawdown_pct=result.current_drawdown_pct,
        points=points,
    )


# ── Rolling Metrics ─────────────────────────────────────────────


class RollingMetricsEntry(BaseModel):
    date: str
    sharpe_30: float = 0.0
    sharpe_60: float = 0.0
    sharpe_90: float = 0.0
    sortino_30: float = 0.0
    calmar_30: float = 0.0


class RollingMetricsResponse(BaseModel):
    entries: list[RollingMetricsEntry] = []


def _sharpe(returns: list[float], rf_daily: float = 0.07 / 252) -> float:
    """Annualized Sharpe ratio."""
    if len(returns) < 2:
        return 0.0
    mean_r = sum(returns) / len(returns) - rf_daily
    std_r = (sum((r - sum(returns) / len(returns)) ** 2 for r in returns) / (len(returns) - 1)) ** 0.5
    if std_r == 0:
        return 0.0
    return round(mean_r / std_r * math.sqrt(252), 2)


def _sortino(returns: list[float], rf_daily: float = 0.07 / 252) -> float:
    """Annualized Sortino ratio."""
    if len(returns) < 2:
        return 0.0
    mean_r = sum(returns) / len(returns) - rf_daily
    downside = [r for r in returns if r < 0]
    if not downside:
        return 0.0
    down_std = (sum(r ** 2 for r in downside) / len(downside)) ** 0.5
    if down_std == 0:
        return 0.0
    return round(mean_r / down_std * math.sqrt(252), 2)


@router.get("/rolling-metrics", response_model=RollingMetricsResponse)
async def get_rolling_metrics(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Compute rolling Sharpe/Sortino/Calmar from daily returns."""
    metrics = await svc.get_rolling_metrics(windows=[30, 60, 90])
    # Group by date for the legacy response format
    entries: list[RollingMetricsEntry] = []
    seen: set[int] = set()
    for m in metrics:
        if m.window_days == 30 and id(m) not in seen:
            entries.append(RollingMetricsEntry(
                date="",
                sharpe_30=m.sharpe,
                sortino_30=m.sortino,
                calmar_30=m.calmar,
            ))
            seen.add(id(m))
    return RollingMetricsResponse(entries=entries)


# ── Returns Histogram ───────────────────────────────────────────


class HistogramBin(BaseModel):
    bin_start: float
    bin_end: float
    count: int


class ReturnsHistogramResponse(BaseModel):
    bins: list[HistogramBin] = []
    mean: float = 0.0
    median: float = 0.0
    skew: float = 0.0
    total_trades: int = 0


@router.get("/returns-histogram", response_model=ReturnsHistogramResponse)
async def get_returns_histogram(
    num_bins: int = Query(20, ge=5, le=100),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    trade_repo: TradeLogRepository = Depends(get_trade_log_repo),
):
    """Compute returns distribution histogram from trade log."""
    trades = await trade_repo.list_trades(limit=10_000)
    if not trades:
        return ReturnsHistogramResponse()

    pnls = [float(t.get("pnl", t.get("realized_pnl", 0.0))) for t in trades]
    pnls = [p for p in pnls if p != 0.0]
    if not pnls:
        return ReturnsHistogramResponse(total_trades=len(trades))

    mn, mx = min(pnls), max(pnls)
    if mn == mx:
        return ReturnsHistogramResponse(
            bins=[HistogramBin(bin_start=mn, bin_end=mn, count=len(pnls))],
            mean=mn, median=mn, total_trades=len(trades),
        )

    step = (mx - mn) / num_bins
    bins: list[HistogramBin] = []
    for i in range(num_bins):
        lo = mn + i * step
        hi = lo + step
        cnt = sum(1 for p in pnls if lo <= p < hi) if i < num_bins - 1 else sum(1 for p in pnls if lo <= p <= hi)
        bins.append(HistogramBin(bin_start=round(lo, 2), bin_end=round(hi, 2), count=cnt))

    sorted_pnls = sorted(pnls)
    mean_val = sum(pnls) / len(pnls)
    mid = len(sorted_pnls) // 2
    median_val = sorted_pnls[mid] if len(sorted_pnls) % 2 else (sorted_pnls[mid - 1] + sorted_pnls[mid]) / 2

    return ReturnsHistogramResponse(
        bins=bins,
        mean=round(mean_val, 2),
        median=round(median_val, 2),
        total_trades=len(trades),
    )


# ── Sentiment ───────────────────────────────────────────────────


class SymbolSentiment(BaseModel):
    symbol: str
    score: float = 0.0
    articles: int = 0
    direction: str = "neutral"


class SentimentResponse(BaseModel):
    market_score: float = 0.0
    market_direction: str = "neutral"
    symbols: list[SymbolSentiment] = []
    headlines: list[dict] = []


@router.get("/sentiment", response_model=SentimentResponse)
async def get_sentiment(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Get FinBERT sentiment scores from Redis DB 3."""
    data = await svc.get_sentiment()
    return SentimentResponse(
        market_score=data.get("market_score", 0.0),
        market_direction=data.get("market_direction", "neutral"),
        symbols=[SymbolSentiment(**s) for s in data.get("symbols", [])],
    )


# ── Fill Quality ────────────────────────────────────────────────


class FillQualityEntry(BaseModel):
    symbol: str = ""
    avg_slippage_bps: float = 0.0
    fill_rate: float = 0.0
    avg_latency_ms: float = 0.0
    total_fills: int = 0


class FillQualityResponse(BaseModel):
    entries: list[FillQualityEntry] = []
    overall_slippage_bps: float = 0.0
    overall_fill_rate: float = 0.0


@router.get("/fill-quality", response_model=FillQualityResponse)
async def get_fill_quality(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    gateway=Depends(get_oms_gateway),
):
    """Get fill quality metrics from OMS FillQualityScorer."""
    if gateway is None:
        return FillQualityResponse()

    scorer = getattr(gateway, "_fill_quality_scorer", None)
    if scorer is None:
        return FillQualityResponse()

    try:
        scores = scorer.get_scores()
        entries = [
            FillQualityEntry(
                symbol=s.get("symbol", ""),
                avg_slippage_bps=round(s.get("slippage_bps", 0.0), 2),
                fill_rate=round(s.get("fill_rate", 0.0), 4),
                avg_latency_ms=round(s.get("latency_ms", 0.0), 1),
                total_fills=s.get("fills", 0),
            )
            for s in scores
        ]
    except Exception:
        logger.warning("get_fill_quality scorer read failed", exc_info=True)
        entries = []

    if not entries:
        return FillQualityResponse()

    total_fills = sum(e.total_fills for e in entries)
    overall_slip = (
        sum(e.avg_slippage_bps * e.total_fills for e in entries) / total_fills
        if total_fills > 0 else 0.0
    )
    overall_rate = sum(e.fill_rate for e in entries) / len(entries) if entries else 0.0

    return FillQualityResponse(
        entries=entries,
        overall_slippage_bps=round(overall_slip, 2),
        overall_fill_rate=round(overall_rate, 4),
    )


# ── Correlation Risk ────────────────────────────────────────────


class CorrelationRiskEntry(BaseModel):
    pair: str
    correlation: float = 0.0
    penalty: float = 1.0


class CorrelationRiskResponse(BaseModel):
    entries: list[CorrelationRiskEntry] = []
    max_penalty: float = 1.0


@router.get("/correlation-risk", response_model=CorrelationRiskResponse)
async def get_correlation_risk(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Get correlation risk penalties from Redis."""
    data = await svc.get_correlation_risk()
    return CorrelationRiskResponse(
        entries=[CorrelationRiskEntry(**e) for e in data.get("entries", [])],
        max_penalty=data.get("max_penalty", 1.0),
    )


# ── Time-of-Day P&L Heatmap ───────────────────────────────────


class TimeOfDayEntry(BaseModel):
    hour: int
    trade_count: int = 0
    avg_pnl: float = 0.0
    total_pnl: float = 0.0
    win_rate: float = 0.0


class TimeOfDayResponse(BaseModel):
    entries: list[TimeOfDayEntry] = []


@router.get("/time-of-day", response_model=TimeOfDayResponse)
async def get_time_of_day(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    trade_repo: TradeLogRepository = Depends(get_trade_log_repo),
):
    """Get P&L distribution by hour of trading day (IST)."""
    from datetime import datetime, timezone

    from chetak_config_common.clock import IST

    trades = await trade_repo.list_trades(limit=10_000)
    if not trades:
        return TimeOfDayResponse()
    hourly: dict[int, list[float]] = defaultdict(list)
    for t in trades:
        ts = t.get("timestamp") or t.get("created_at")
        pnl = float(t.get("pnl", t.get("realized_pnl", 0.0)))
        if ts and pnl != 0.0:
            if isinstance(ts, str):
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            elif isinstance(ts, int | float):
                dt = datetime.fromtimestamp(
                    ts / 1000 if ts > 1e12 else ts, tz=timezone.utc,  # noqa: UP017
                )
            else:
                dt = ts
            hour = dt.astimezone(IST).hour
            if 9 <= hour <= 15:  # NSE market hours only
                hourly[hour].append(pnl)

    entries = []
    for hour in range(9, 16):
        pnls = hourly.get(hour, [])
        if pnls:
            wins = sum(1 for p in pnls if p > 0)
            entries.append(TimeOfDayEntry(
                hour=hour,
                trade_count=len(pnls),
                avg_pnl=round(sum(pnls) / len(pnls), 2),
                total_pnl=round(sum(pnls), 2),
                win_rate=round(wins / len(pnls) * 100, 1),
            ))
        else:
            entries.append(TimeOfDayEntry(hour=hour))

    return TimeOfDayResponse(entries=entries)


# ═══════════════════════════════════════════════════════════════════
# v2 Analytics — Regime Equity Curve, Tearsheet, Q-Q Plot,
#                Strategy Funnel, Yearly Returns
# ═══════════════════════════════════════════════════════════════════


# ── Regime Equity Curve ────────────────────────────────────────


class RegimeEquityPoint(BaseModel):
    date: str
    equity: float = 0.0
    benchmark: float = 0.0
    regime: str = "UNKNOWN"


class RegimeStatEntry(BaseModel):
    days: int = 0
    avg_return: float = 0.0
    sharpe: float = 0.0


class RegimeEquityCurveResponse(BaseModel):
    data: list[RegimeEquityPoint] = []
    regime_stats: dict[str, RegimeStatEntry] = {}


@router.get("/regime-equity-curve", response_model=RegimeEquityCurveResponse)
async def get_regime_equity_curve(
    strategy_id: str = Query(..., min_length=1),
    days: int = Query(30, ge=1, le=365),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Equity curve annotated with market regime labels per date."""
    result = await svc.get_regime_equity_curve(strategy_id, days)
    data = [RegimeEquityPoint(**pt) for pt in result.get("data", [])]
    stats = {
        k: RegimeStatEntry(**v)
        for k, v in result.get("regime_stats", {}).items()
    }
    return RegimeEquityCurveResponse(data=data, regime_stats=stats)


# ── Professional Tearsheet ─────────────────────────────────────


class TearsheetSummary(BaseModel):
    total_return: float = 0.0
    cagr: float = 0.0
    sharpe: float = 0.0
    sortino: float = 0.0
    calmar: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_duration_days: int = 0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    total_trades: int = 0
    best_trade: float = 0.0
    worst_trade: float = 0.0
    avg_holding_minutes: float = 0.0


class MonthlyReturn(BaseModel):
    year: int
    month: int
    return_pct: float = 0.0


class YearlyReturn(BaseModel):
    year: int
    return_pct: float = 0.0


class TearsheetResponse(BaseModel):
    summary: TearsheetSummary = TearsheetSummary()
    monthly_returns: list[MonthlyReturn] = []
    daily_returns: list[float] = []
    drawdown_series: list[float] = []
    yearly_returns: list[YearlyReturn] = []


@router.get("/tearsheet", response_model=TearsheetResponse)
async def get_tearsheet(
    strategy_id: str = Query(..., min_length=1),
    start_date: str | None = Query(None),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Compute a professional-grade strategy performance tearsheet."""
    result = await svc.get_tearsheet(strategy_id, start_date)
    return TearsheetResponse(
        summary=TearsheetSummary(**result.get("summary", {})),
        monthly_returns=[MonthlyReturn(**m) for m in result.get("monthly_returns", [])],
        daily_returns=result.get("daily_returns", []),
        drawdown_series=result.get("drawdown_series", []),
        yearly_returns=[YearlyReturn(**y) for y in result.get("yearly_returns", [])],
    )


# ── Q-Q Plot ──────────────────────────────────────────────────


class ReferenceLine(BaseModel):
    slope: float = 1.0
    intercept: float = 0.0


class QQStats(BaseModel):
    kurtosis: float = 0.0
    skewness: float = 0.0
    jarque_bera_pvalue: float = 1.0
    n_observations: int = 0


class QQPlotResponse(BaseModel):
    theoretical_quantiles: list[float] = []
    observed_quantiles: list[float] = []
    reference_line: ReferenceLine = ReferenceLine()
    stats: QQStats = QQStats()


@router.get("/qq-plot", response_model=QQPlotResponse)
async def get_qq_plot(
    strategy_id: str = Query(..., min_length=1),
    return_type: str = Query("daily", pattern="^(daily|trade)$"),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Q-Q plot data comparing strategy returns to normal distribution."""
    result = await svc.get_qq_plot(strategy_id, return_type)
    return QQPlotResponse(
        theoretical_quantiles=result.get("theoretical_quantiles", []),
        observed_quantiles=result.get("observed_quantiles", []),
        reference_line=ReferenceLine(**result.get("reference_line", {})),
        stats=QQStats(**result.get("stats", {})),
    )


# ── Strategy Funnel ───────────────────────────────────────────


class FunnelStage(BaseModel):
    name: str
    count: int = 0


class StrategyFunnelResponse(BaseModel):
    stages: list[FunnelStage] = []


@router.get("/strategy-funnel", response_model=StrategyFunnelResponse)
async def get_strategy_funnel(
    strategy_id: str = Query(..., min_length=1),
    days: int = Query(30, ge=1, le=365),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Strategy conversion funnel from signals to profitable trades."""
    result = await svc.get_strategy_funnel(strategy_id, days)
    return StrategyFunnelResponse(
        stages=[FunnelStage(**s) for s in result.get("stages", [])],
    )


# ── Yearly Returns ────────────────────────────────────────────


class YearlyReturnEntry(BaseModel):
    year: int
    return_pct: float = 0.0
    sharpe: float = 0.0
    max_dd: float = 0.0
    trades: int = 0


class YearlyReturnsResponse(BaseModel):
    years: list[YearlyReturnEntry] = []


@router.get("/yearly-returns", response_model=YearlyReturnsResponse)
async def get_yearly_returns(
    strategy_id: str = Query(..., min_length=1),
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
):
    """Aggregate strategy performance by calendar year."""
    result = await svc.get_yearly_returns(strategy_id)
    return YearlyReturnsResponse(
        years=[YearlyReturnEntry(**y) for y in result.get("years", [])],
    )


# ═══════════════════════════════════════════════════════════════════
# Decision Audit — full trade decision context with signal metadata
# ═══════════════════════════════════════════════════════════════════


class SignalInfo(BaseModel):
    confidence: float = 0.0
    type: str = ""


class FilterResult(BaseModel):
    passed: bool = True
    detail: dict = {}


class SizingInfo(BaseModel):
    base_qty: int = 0
    ml_penalty: float = 1.0
    regime_penalty: float = 1.0
    final_qty: int = 0


class FillInfo(BaseModel):
    fill_id: str = ""
    quantity: int = 0
    price_paisa: int = 0
    side: str = ""
    timestamp: str | None = None


class DecisionAuditResponse(BaseModel):
    order_id: str
    timestamp_ms: int = 0
    action: str = ""
    symbol: str = ""
    strategy_id: str = ""
    signal: dict = {}
    indicators: dict = {}
    filters: dict = {}
    sizing: dict = {}
    expected_impact: dict = {}
    fills: list[FillInfo] = []
    raw_metadata: dict = {}


@router.get("/decision-audit/{order_id}", response_model=DecisionAuditResponse)
async def get_decision_audit(
    order_id: str,
    _: dict = Depends(require_roles("admin", "trader", "viewer")),
    __: None = Depends(analytics_limiter),
    svc: AnalyticsService = Depends(get_analytics_service),
) -> DecisionAuditResponse:
    """Full decision context for a specific trade.

    Returns signal metadata, indicator values, filter results (regime, ML,
    anomaly), position sizing, and expected impact (stop/target) from the
    order's ``metadata`` JSONB column, enriched with fill data.
    """
    from ....core.error_handling import NotFoundError

    try:
        result = await svc.get_decision_audit(order_id)
    except NotFoundError:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"Order {order_id} not found")

    fills = [FillInfo(**f) for f in result.get("fills", [])]

    return DecisionAuditResponse(
        order_id=result["order_id"],
        timestamp_ms=result.get("timestamp_ms", 0),
        action=result.get("action", ""),
        symbol=result.get("symbol", ""),
        strategy_id=result.get("strategy_id", ""),
        signal=result.get("signal", {}),
        indicators=result.get("indicators", {}),
        filters=result.get("filters", {}),
        sizing=result.get("sizing", {}),
        expected_impact=result.get("expected_impact", {}),
        fills=fills,
        raw_metadata=result.get("raw_metadata", {}),
    )
