"""OMS data models for Backend (Pod 5).

Extends chetak-models order types with OMS-specific lifecycle state.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

from chetak_config_common.clock import now_ms
from chetak_models.order import OrderAck, OrderFill, OrderRequest

__all__ = ["OrderStatus", "ManagedOrder", "FillRecord", "OrderBook", "OrderAckFactory"]


class OrderStatus(str, Enum):
    NEW = "new"
    SUBMITTED = "submitted"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


@dataclass(slots=True)
class ManagedOrder:
    """Internal OMS order with lifecycle state."""

    order_id: str
    request: OrderRequest
    status: OrderStatus = OrderStatus.NEW
    broker_order_id: str = ""
    broker_symbol: str = ""
    submitted_at: int = 0
    filled_qty: int = 0
    avg_fill_price: Decimal = Decimal("0")
    fills: list[OrderFill] = field(default_factory=list)
    rejection_reason: str = ""
    created_at: int = field(default_factory=now_ms)
    # Latency waterfall: timestamps (epoch ms) at each stage
    latency_waterfall: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class FillRecord:
    """Immutable record of a single fill event."""

    order_id: str
    fill_price: Decimal
    fill_qty: int
    timestamp: int
    broker_fill_id: str = ""
    fees: Decimal = Decimal("0")


@dataclass(slots=True)
class OrderBook:
    """In-memory order book for one symbol."""

    symbol: str
    open_orders: dict[str, ManagedOrder] = field(default_factory=dict)
    total_fills: int = 0
    total_value: Decimal = Decimal("0")


class OrderAckFactory:
    """Factory for consistent OrderAck construction."""

    @staticmethod
    def accepted(order_id: str, request: OrderRequest) -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status="accepted",
        )

    @staticmethod
    def rejected(request: OrderRequest, reason: str, order_id: str = "") -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status="rejected",
            reason=reason,
        )

    @staticmethod
    def cancelled(order_id: str, request: OrderRequest, reason: str) -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status="cancelled",
            reason=reason,
        )

    @staticmethod
    def duplicate(order_id: str, request: OrderRequest, current_status: str) -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status=current_status,
        )
