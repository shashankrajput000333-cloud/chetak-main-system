"""Common/shared response models used across multiple endpoint modules."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ....services.base import (
    AllocationResult,
    JournalEntry,
    OTRStatus,
    PositionSummary,
    RegimeInfo,
    SystemHealthResult,
)

# ---------------------------------------------------------------------------
# Shared Response Models
# ---------------------------------------------------------------------------


class PositionItem(BaseModel):
    symbol: str
    side: str
    quantity: int
    avg_price: float
    cost: float


class RegimeResponse(BaseModel):
    regime: str
    confidence: float
    hurst: float
    updated_at: str = ""


class OTRResponse(BaseModel):
    ratio: float
    status: str
    orders: int = 0
    trades: int = 0


class SystemHealthResponse(BaseModel):
    overall: str
    database: bool
    redis: bool
    kafka: bool
    services: dict[str, bool] = {}
    details: dict[str, Any] = {}


class AllocationSummary(BaseModel):
    total_budget: float
    active_capital: float
    cash: float
    by_strategy_type: dict[str, float]
    regime: str = "unknown"


class JournalEntryResponse(BaseModel):
    id: int
    user_id: str
    strategy_id: str = ""
    order_id: str = ""
    title: str = ""
    body: str = ""
    sentiment: str = "neutral"
    tags: list[str] = []
    created_at: str | None = None
    updated_at: str | None = None


class ErrorResponse(BaseModel):
    """Standard error envelope."""
    error: dict[str, Any]


# ---------------------------------------------------------------------------
# Mappers
# ---------------------------------------------------------------------------


def to_position_item(p: PositionSummary) -> PositionItem:
    return PositionItem(
        symbol=p.symbol,
        side=p.side,
        quantity=p.quantity,
        avg_price=p.avg_price,
        cost=p.cost,
    )


def to_regime_response(r: RegimeInfo) -> RegimeResponse:
    return RegimeResponse(
        regime=r.regime,
        confidence=r.confidence,
        hurst=r.hurst,
        updated_at=r.updated_at,
    )


def to_otr_response(o: OTRStatus) -> OTRResponse:
    return OTRResponse(
        ratio=o.ratio,
        status=o.status,
        orders=o.orders,
        trades=o.trades,
    )


def to_health_response(h: SystemHealthResult) -> SystemHealthResponse:
    return SystemHealthResponse(
        overall=h.overall,
        database=h.database,
        redis=h.redis,
        kafka=h.kafka,
        services=h.services,
        details=h.details,
    )


def to_allocation_summary(a: AllocationResult) -> AllocationSummary:
    return AllocationSummary(
        total_budget=a.total_budget,
        active_capital=a.active_capital,
        cash=a.cash,
        by_strategy_type=a.by_strategy_type,
    )


def to_journal_response(e: JournalEntry) -> JournalEntryResponse:
    return JournalEntryResponse(
        id=e.id,
        user_id=e.user_id,
        strategy_id=e.strategy_id,
        order_id=e.order_id,
        title=e.title,
        body=e.body,
        sentiment=e.sentiment,
        tags=e.tags,
        created_at=str(e.created_at) if e.created_at else None,
        updated_at=str(e.updated_at) if e.updated_at else None,
    )
