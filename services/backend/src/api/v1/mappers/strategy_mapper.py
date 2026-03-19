"""Strategy domain mappers — StrategyDetail ↔ StrategyResponse."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ....services.base import PnLSummary, StrategyDetail

# ---------------------------------------------------------------------------
# Response Models (Pydantic — API contract)
# ---------------------------------------------------------------------------


class StrategyResponse(BaseModel):
    id: str = ""
    strategy_id: str
    name: str
    type: str = ""
    strategy_type: str
    symbols: list[str]
    parameters: dict[str, Any] = {}
    params: dict[str, Any]
    enabled: bool
    risk_budget: float = 50_000.0
    max_position_size: int = 100
    created_at: int = 0
    updated_at: int = 0


class StrategyMetricsResponse(BaseModel):
    strategy_id: str
    total_pnl: float = 0.0
    win_rate: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    active_positions: int = 0


class RegimePerformanceEntry(BaseModel):
    regime: str
    trades: int = 0
    win_rate: float = 0.0
    total_pnl: float = 0.0


class RegimePerformanceResponse(BaseModel):
    strategy_id: str
    entries: list[RegimePerformanceEntry] = []


# ---------------------------------------------------------------------------
# Mappers (pure functions)
# ---------------------------------------------------------------------------


def to_strategy_response(detail: StrategyDetail) -> StrategyResponse:
    return StrategyResponse(
        id=detail.strategy_id,
        strategy_id=detail.strategy_id,
        name=detail.name,
        type=detail.strategy_type,
        strategy_type=detail.strategy_type,
        symbols=detail.symbols,
        parameters=detail.params,
        params=detail.params,
        enabled=detail.enabled,
        risk_budget=detail.risk_budget,
        max_position_size=detail.max_position_size,
        created_at=detail.created_at,
        updated_at=detail.updated_at,
    )


def to_metrics_response(pnl: PnLSummary) -> StrategyMetricsResponse:
    return StrategyMetricsResponse(
        strategy_id=pnl.strategy_id,
        total_pnl=pnl.total_pnl,
        win_rate=pnl.win_rate,
        total_trades=pnl.trade_count,
        winning_trades=pnl.win_count,
        losing_trades=pnl.loss_count,
    )


def to_regime_performance_response(
    strategy_id: str,
    entries: list[dict[str, Any]],
) -> RegimePerformanceResponse:
    return RegimePerformanceResponse(
        strategy_id=strategy_id,
        entries=[RegimePerformanceEntry(**e) for e in entries],
    )
