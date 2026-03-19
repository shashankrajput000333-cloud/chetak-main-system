"""Order DTOs shared between Strategy Engine (Pod 6) and OMS (Pod 5)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from chetak_models.enums import OrderSide, OrderType, ProductType


@dataclass(slots=True, frozen=True)
class OrderRequest:
    """Sent to OMS (Pod 5) via Redis pub/sub 'orders:new'. Immutable."""

    strategy_id: str
    symbol: str
    side: OrderSide
    quantity: int
    price: Decimal
    order_type: OrderType = OrderType.MARKET
    stop_loss: Decimal | None = None
    target: Decimal | None = None
    trailing_stop_pct: float | None = None
    broker_id: str = ""  # broker routing hint (from Orchestrator via deploy config)
    idempotency_key: str = ""  # unique key for OMS deduplication (uuid4)
    tag: str = ""  # user-defined tracking tag
    algo_id: str = "LEGACY_MANUAL"  # SEBI compliance: link to algo_registry
    product_type: ProductType = ProductType.MIS  # MIS=intraday, CNC=delivery, NRML=overnight F&O
    metadata: dict[str, Any] | None = None  # Decision context: signal confidence, regime, penalties


@dataclass(slots=True, frozen=True)
class OrderAck:
    """Received from OMS (Pod 5) via Redis pub/sub 'orders:ack'. Immutable.

    Provides order lifecycle updates: accepted, rejected, partial_fill, cancelled.
    """

    order_id: str
    strategy_id: str
    symbol: str
    idempotency_key: str
    status: str  # "accepted", "rejected", "partial_fill", "cancelled"
    reason: str | None = None
    timestamp: int = 0


@dataclass(slots=True, frozen=True)
class OrderFill:
    """Received from OMS (Pod 5) via Redis pub/sub 'orders:fill'. Immutable."""

    order_id: str
    strategy_id: str
    symbol: str
    side: OrderSide
    quantity: int
    fill_price: Decimal
    timestamp: int
    fees: Decimal = Decimal("0")
