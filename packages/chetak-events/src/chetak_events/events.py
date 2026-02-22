"""Concrete event implementations for order and position lifecycle."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from chetak_events.base import OrderEvent, PositionEvent


@dataclass
class OrderPlacedEvent(OrderEvent):
    """Event emitted when an order is placed."""
    
    algo_id: str  # SEBI compliance requirement
    side: str  # BUY or SELL
    quantity: float
    price: float
    order_type: str  # MARKET, LIMIT, STOP_LOSS, etc.
    strategy_id: str | None = None
    broker: str | None = None
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        base_dict = super().to_dict()
        base_dict.update({
            "algo_id": self.algo_id,
            "side": self.side,
            "quantity": self.quantity,
            "price": self.price,
            "order_type": self.order_type,
            "strategy_id": self.strategy_id,
            "broker": self.broker,
        })
        return base_dict
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OrderPlacedEvent:
        """Create from dictionary."""
        return cls(**data)


@dataclass
class OrderFilledEvent(OrderEvent):
    """Event emitted when an order is filled (fully or partially)."""
    
    side: str  # BUY or SELL
    fill_quantity: float
    fill_price: float
    fill_id: str
    is_partial: bool = False
    remaining_quantity: float = 0.0
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        base_dict = super().to_dict()
        base_dict.update({
            "side": self.side,
            "fill_quantity": self.fill_quantity,
            "fill_price": self.fill_price,
            "fill_id": self.fill_id,
            "is_partial": self.is_partial,
            "remaining_quantity": self.remaining_quantity,
        })
        return base_dict
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OrderFilledEvent:
        """Create from dictionary."""
        return cls(**data)


@dataclass
class OrderCancelledEvent(OrderEvent):
    """Event emitted when an order is cancelled."""
    
    reason: str
    cancelled_by: str  # USER, SYSTEM, RISK_MANAGER, etc.
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        base_dict = super().to_dict()
        base_dict.update({
            "reason": self.reason,
            "cancelled_by": self.cancelled_by,
        })
        return base_dict
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OrderCancelledEvent:
        """Create from dictionary."""
        return cls(**data)


@dataclass
class OrderRejectedEvent(OrderEvent):
    """Event emitted when an order is rejected."""
    
    rejection_reason: str
    rejected_by: str  # BROKER, RISK_MANAGER, COMPLIANCE, etc.
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        base_dict = super().to_dict()
        base_dict.update({
            "rejection_reason": self.rejection_reason,
            "rejected_by": self.rejected_by,
        })
        return base_dict
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OrderRejectedEvent:
        """Create from dictionary."""
        return cls(**data)


@dataclass
class PositionUpdatedEvent(PositionEvent):
    """Event emitted when a position is updated (quantity/price change)."""

    side: str  # BUY or SELL
    quantity: float
    avg_price: float
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        base_dict = super().to_dict()
        base_dict.update({
            "side": self.side,
            "quantity": self.quantity,
            "avg_price": self.avg_price,
            "unrealized_pnl": self.unrealized_pnl,
            "realized_pnl": self.realized_pnl,
        })
        return base_dict

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PositionUpdatedEvent:
        """Create from dictionary."""
        return cls(**data)


@dataclass
class PositionClosedEvent(PositionEvent):
    """Event emitted when a position is fully closed."""

    realized_pnl: float
    exit_price: float
    entry_price: float = 0.0
    holding_period_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        base_dict = super().to_dict()
        base_dict.update({
            "realized_pnl": self.realized_pnl,
            "exit_price": self.exit_price,
            "entry_price": self.entry_price,
            "holding_period_ms": self.holding_period_ms,
        })
        return base_dict

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PositionClosedEvent:
        """Create from dictionary."""
        return cls(**data)
