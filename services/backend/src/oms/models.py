"""OMS data models for Backend (Pod 5).

Extends chetak-models order types with OMS-specific lifecycle state.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

from chetak_models.order import OrderFill, OrderRequest

__all__ = ["OrderStatus", "ManagedOrder", "FillRecord", "OrderBook"]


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
    submitted_at: int = 0
    filled_qty: int = 0
    avg_fill_price: Decimal = Decimal("0")
    fills: list[OrderFill] = field(default_factory=list)
    rejection_reason: str = ""
    created_at: int = field(default_factory=lambda: int(time.time() * 1000))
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
