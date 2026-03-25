"""Analytics domain mappers — DrawdownResult ↔ DrawdownResponse, etc."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ....services.base import DrawdownResult, RollingMetrics

# ---------------------------------------------------------------------------
# Response Models
# ---------------------------------------------------------------------------


class DrawdownPoint(BaseModel):
    date: str
    drawdown_pct: float


class DrawdownResponse(BaseModel):
    max_drawdown_pct: float = 0.0
    current_drawdown_pct: float = 0.0
    points: list[DrawdownPoint] = []


class RollingMetricsEntry(BaseModel):
    window_days: int
    sharpe: float = 0.0
    sortino: float = 0.0
    calmar: float = 0.0
    total_return: float = 0.0


class RollingMetricsResponse(BaseModel):
    entries: list[RollingMetricsEntry] = []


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


class SymbolSentiment(BaseModel):
    symbol: str
    score: float = 0.0
    articles: int = 0
    direction: str = "neutral"


class SentimentResponse(BaseModel):
    market_score: float = 0.0
    market_direction: str = "neutral"
    symbols: list[SymbolSentiment] = []


class CorrelationRiskEntry(BaseModel):
    pair: str
    correlation: float = 0.0
    penalty: float = 1.0


class CorrelationRiskResponse(BaseModel):
    entries: list[CorrelationRiskEntry] = []
    max_penalty: float = 1.0


class TimeOfDayEntry(BaseModel):
    hour: int
    trade_count: int = 0
    avg_pnl: float = 0.0
    total_pnl: float = 0.0
    win_rate: float = 0.0


class TimeOfDayResponse(BaseModel):
    entries: list[TimeOfDayEntry] = []


# ---------------------------------------------------------------------------
# Mappers
# ---------------------------------------------------------------------------


def to_drawdown_response(result: DrawdownResult) -> DrawdownResponse:
    points = [
        DrawdownPoint(date=d, drawdown_pct=dd)
        for d, dd in zip(result.dates, result.underwater_curve, strict=False)
    ]
    return DrawdownResponse(
        max_drawdown_pct=result.max_drawdown_pct,
        current_drawdown_pct=result.current_drawdown_pct,
        points=points,
    )


def to_rolling_metrics_response(metrics: list[RollingMetrics]) -> RollingMetricsResponse:
    return RollingMetricsResponse(
        entries=[
            RollingMetricsEntry(
                window_days=m.window_days,
                sharpe=m.sharpe,
                sortino=m.sortino,
                calmar=m.calmar,
                total_return=m.total_return,
            )
            for m in metrics
        ]
    )


def to_histogram_response(data: dict[str, Any]) -> ReturnsHistogramResponse:
    return ReturnsHistogramResponse(
        bins=[HistogramBin(**b) for b in data.get("bins", [])],
        mean=data.get("mean", 0.0),
        median=data.get("median", 0.0),
        total_trades=data.get("total_trades", 0),
    )


def to_sentiment_response(data: dict[str, Any]) -> SentimentResponse:
    return SentimentResponse(
        market_score=data.get("market_score", 0.0),
        market_direction=data.get("market_direction", "neutral"),
        symbols=[SymbolSentiment(**s) for s in data.get("symbols", [])],
    )


def to_correlation_risk_response(data: dict[str, Any]) -> CorrelationRiskResponse:
    return CorrelationRiskResponse(
        entries=[CorrelationRiskEntry(**e) for e in data.get("entries", [])],
        max_penalty=data.get("max_penalty", 1.0),
    )


def to_time_of_day_response(entries: list[dict[str, Any]]) -> TimeOfDayResponse:
    return TimeOfDayResponse(entries=[TimeOfDayEntry(**e) for e in entries])
