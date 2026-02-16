"""Base event classes for event sourcing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any
import uuid


@dataclass
class BaseEvent(ABC):
    """Base class for all events in the system."""
    
    event_id: str
    timestamp: int  # Milliseconds since epoch
    
    def __post_init__(self) -> None:
        """Generate event_id if not provided."""
        if not self.event_id:
            self.event_id = f"evt_{uuid.uuid4().hex}"
        if not self.timestamp:
            self.timestamp = int(datetime.utcnow().timestamp() * 1000)
    
    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """Convert event to dictionary for serialization."""
        pass
    
    @classmethod
    @abstractmethod
    def from_dict(cls, data: dict[str, Any]) -> BaseEvent:
        """Create event from dictionary."""
        pass
    
    def get_topic(self) -> str:
        """Get Kafka topic for this event type."""
        # Default implementation - can be overridden
        event_type = self.__class__.__name__.replace("Event", "").lower()
        
        if "order" in event_type:
            return "trading.events.orders"
        elif "position" in event_type:
            return "trading.events.positions"
        elif "signal" in event_type or "strategy" in event_type:
            return "trading.events.signals"
        elif "risk" in event_type or "compliance" in event_type or "killswitch" in event_type:
            return "trading.events.risk"
        else:
            return "trading.events.general"


@dataclass
class OrderEvent(BaseEvent):
    """Base class for order-related events."""
    
    order_id: str
    symbol: str
    user_id: str
    
    def get_topic(self) -> str:
        """Order events go to trading.events.orders topic."""
        return "trading.events.orders"
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "order_id": self.order_id,
            "symbol": self.symbol,
            "user_id": self.user_id,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OrderEvent:
        """Create from dictionary."""
        return cls(**data)


@dataclass
class PositionEvent(BaseEvent):
    """Base class for position-related events."""
    
    symbol: str
    user_id: str
    
    def get_topic(self) -> str:
        """Position events go to trading.events.positions topic."""
        return "trading.events.positions"
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "symbol": self.symbol,
            "user_id": self.user_id,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PositionEvent:
        """Create from dictionary."""
        return cls(**data)


@dataclass
class SignalEvent(BaseEvent):
    """Base class for signal-related events."""
    
    strategy_id: str
    algo_id: str  # SEBI compliance
    symbol: str
    user_id: str
    
    def get_topic(self) -> str:
        """Signal events go to trading.events.signals topic."""
        return "trading.events.signals"
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "strategy_id": self.strategy_id,
            "algo_id": self.algo_id,
            "symbol": self.symbol,
            "user_id": self.user_id,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SignalEvent:
        """Create from dictionary."""
        return cls(**data)


@dataclass
class RiskEvent(BaseEvent):
    """Base class for risk-related events."""
    
    check_type: str
    result: str
    
    def get_topic(self) -> str:
        """Risk events go to trading.events.risk topic."""
        return "trading.events.risk"
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "check_type": self.check_type,
            "result": self.result,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RiskEvent:
        """Create from dictionary."""
        return cls(**data)
