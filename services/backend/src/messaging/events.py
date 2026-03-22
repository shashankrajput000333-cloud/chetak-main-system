"""Typed event schemas for inter-service messaging.

All events are frozen dataclasses with ``to_dict()`` for serialization
and ``from_dict()`` for deserialization.  Events flow through:

  - Redis pub/sub channels (orders:ack, orders:fill, config:strategy_updated)
  - Kafka topics (trading.events.orders, trading.events.fills)
  - Outbox table (fills_outbox)

Usage::

    from src.messaging.events import StrategyUpdatedEvent, OrderAckEvent
from chetak_config_common.clock import now_ms

    event = StrategyUpdatedEvent(strategy_id="abc", params={"fast": 9})
    payload = event.to_dict()  # JSON-serializable dict
    # ... publish to Redis/Kafka ...

    # On consumer side:
    event = StrategyUpdatedEvent.from_dict(payload)
"""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from chetak_config_common.clock import now_ms


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """Base event — all events carry an ID, timestamp, and source."""

    event_id: str = ""
    timestamp_ms: int = 0
    source: str = "forge"

    def __post_init__(self) -> None:
        if not self.event_id:
            object.__setattr__(self, "event_id", str(uuid.uuid4()))
        if not self.timestamp_ms:
            object.__setattr__(self, "timestamp_ms", now_ms())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]):
        # Filter to only fields this class accepts
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


# ---------------------------------------------------------------------------
# Strategy Events
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StrategyUpdatedEvent(DomainEvent):
    """Published when strategy params are updated (hot-reload signal)."""

    strategy_id: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    updated_by: str = ""


@dataclass(frozen=True, slots=True)
class StrategyHaltedEvent(DomainEvent):
    """Published when a strategy is halted via kill switch."""

    strategy_id: str = ""
    action: str = "halt"  # "halt" or "resume"
    reason: str = ""


# ---------------------------------------------------------------------------
# Order Events
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OrderAckEvent(DomainEvent):
    """Published on orders:ack channel — order acceptance/rejection."""

    order_id: str = ""
    status: str = ""  # "accepted" or "rejected"
    strategy_id: str = ""
    symbol: str = ""
    side: str = ""
    quantity: int = 0
    reason: str = ""


@dataclass(frozen=True, slots=True)
class OrderFillEvent(DomainEvent):
    """Published on orders:fill channel — fill notification."""

    order_id: str = ""
    fill_id: str = ""
    symbol: str = ""
    side: str = ""
    quantity: int = 0
    price: str = ""  # String to preserve Decimal precision
    strategy_id: str = ""
    broker_fill_id: str = ""


@dataclass(frozen=True, slots=True)
class OrderCancelAckEvent(DomainEvent):
    """Published on orders:cancel_ack — cancel results."""

    strategy_id: str = ""
    cancelled_count: int = 0
    failed_count: int = 0
    reason: str = ""


@dataclass(frozen=True, slots=True)
class OrderStateEvent(DomainEvent):
    """Published on orders:state — order state transitions."""

    order_id: str = ""
    previous_status: str = ""
    new_status: str = ""
    symbol: str = ""
    strategy_id: str = ""


# ---------------------------------------------------------------------------
# Kill Switch Events
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class KillSwitchEvent(DomainEvent):
    """Published on killswitch:state — global or per-strategy halt."""

    triggered: bool = False
    triggered_by: str = ""
    reason: str = ""
    strategy_id: str = ""  # Empty = global


# ---------------------------------------------------------------------------
# Config Events
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ConfigOverrideEvent(DomainEvent):
    """Published on config:strategy_updated — autopilot override."""

    strategy_type: str = ""
    symbol: str = ""
    active: bool = True
    reason: str = ""


# ---------------------------------------------------------------------------
# Token Events
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TokenRefreshedEvent(DomainEvent):
    """Published on identity:token_refreshed — broker token refresh."""

    broker: str = ""
    refreshed_at: str = ""


# ---------------------------------------------------------------------------
# Event Type Registry
# ---------------------------------------------------------------------------

EVENT_TYPES: dict[str, type[DomainEvent]] = {
    "strategy_updated": StrategyUpdatedEvent,
    "strategy_halted": StrategyHaltedEvent,
    "order_ack": OrderAckEvent,
    "order_fill": OrderFillEvent,
    "order_cancel_ack": OrderCancelAckEvent,
    "order_state": OrderStateEvent,
    "kill_switch": KillSwitchEvent,
    "config_override": ConfigOverrideEvent,
    "token_refreshed": TokenRefreshedEvent,
}


def deserialize_event(data: dict[str, Any]) -> DomainEvent:
    """Deserialize a dict to the appropriate typed event.

    Looks for an ``event_type`` key to determine which class to use.
    Falls back to base ``DomainEvent`` if unknown.
    """
    event_type = data.get("event_type", "")
    cls = EVENT_TYPES.get(event_type, DomainEvent)
    return cls.from_dict(data)
