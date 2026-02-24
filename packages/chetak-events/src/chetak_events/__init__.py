"""
Chetak Events - Event Sourcing for Trading Platform

This package provides event schemas and utilities for event sourcing in the
Chetak Trading Platform, supporting QCLAW architecture.
"""

from __future__ import annotations

__version__ = "1.0.0"

# Export base classes
from .base import EVENT_TYPE_REGISTRY, BaseEvent, OrderEvent, PositionEvent, RiskEvent, SignalEvent
from .events import (
    OrderCancelledEvent,
    OrderFilledEvent,
    OrderPlacedEvent,
    OrderRejectedEvent,
    PositionClosedEvent,
    PositionUpdatedEvent,
)
from .publisher import EventPublisher
from .serializer import EventSerializer

__all__ = [
    "BaseEvent",
    "OrderEvent",
    "PositionEvent",
    "SignalEvent",
    "RiskEvent",
    "EVENT_TYPE_REGISTRY",
    "EventPublisher",
    "EventSerializer",
    "OrderPlacedEvent",
    "OrderFilledEvent",
    "OrderCancelledEvent",
    "OrderRejectedEvent",
    "PositionUpdatedEvent",
    "PositionClosedEvent",
]
