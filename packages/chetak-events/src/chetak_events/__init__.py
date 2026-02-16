"""
Chetak Events - Event Sourcing for Trading Platform

This package provides event schemas and utilities for event sourcing in the
Chetak Trading Platform, supporting QCLAW architecture.
"""

from __future__ import annotations

__version__ = "0.1.0"

# Export base classes
from .base import BaseEvent, OrderEvent, PositionEvent, SignalEvent, RiskEvent
from .publisher import EventPublisher
from .serializer import EventSerializer
from .events import (
    OrderPlacedEvent,
    OrderFilledEvent,
    OrderCancelledEvent,
    OrderRejectedEvent,
    PositionUpdatedEvent,
    PositionClosedEvent,
)

__all__ = [
    "BaseEvent",
    "OrderEvent",
    "PositionEvent",
    "SignalEvent",
    "RiskEvent",
    "EventPublisher",
    "EventSerializer",
    "OrderPlacedEvent",
    "OrderFilledEvent",
    "OrderCancelledEvent",
    "OrderRejectedEvent",
    "PositionUpdatedEvent",
    "PositionClosedEvent",
]

# Event classes will be imported here after protobuf compilation
# from .generated import (
#     OrderPlacedEvent,
#     OrderFilledEvent,
#     OrderCancelledEvent,
#     PositionUpdatedEvent,
#     SignalGeneratedEvent,
#     RiskCheckExecutedEvent,
# )
