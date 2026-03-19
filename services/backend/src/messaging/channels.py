"""Channel-to-event mapping for domain-aware routing.

Maps Redis pub/sub channels and Kafka topics to their expected
event types.  Used by consumers to deserialize incoming messages
into the correct typed event.

Usage::

    from src.messaging.channels import CHANNEL_EVENT_MAP, resolve_event

    raw_data = orjson.loads(message)
    event = resolve_event("orders:ack", raw_data)
    # event is now OrderAckEvent (typed)
"""
from __future__ import annotations

from typing import Any

from .events import (
    DomainEvent,
    KillSwitchEvent,
    OrderAckEvent,
    OrderCancelAckEvent,
    OrderFillEvent,
    OrderStateEvent,
    StrategyHaltedEvent,
    StrategyUpdatedEvent,
    TokenRefreshedEvent,
)

# Redis pub/sub channel → event type mapping
CHANNEL_EVENT_MAP: dict[str, type[DomainEvent]] = {
    # OMS channels (Redis DB 5)
    "orders:ack": OrderAckEvent,
    "orders:fill": OrderFillEvent,
    "orders:cancel_ack": OrderCancelAckEvent,
    "orders:state": OrderStateEvent,
    # Config channels (Redis DB 2)
    "config:strategy_updated": StrategyUpdatedEvent,
    "killswitch:state": KillSwitchEvent,
    "killswitch:strategy": StrategyHaltedEvent,
    # Identity channels (Redis DB 2)
    "identity:token_refreshed": TokenRefreshedEvent,
}

# Kafka topic → event type mapping
TOPIC_EVENT_MAP: dict[str, type[DomainEvent]] = {
    "trading.events.orders": OrderStateEvent,
    "trading.events.fills": OrderFillEvent,
    "order-events": OrderStateEvent,
    "strategy.signals": StrategyUpdatedEvent,
}


def resolve_event(channel_or_topic: str, data: dict[str, Any]) -> DomainEvent:
    """Resolve a raw message to a typed event based on channel name."""
    cls = CHANNEL_EVENT_MAP.get(channel_or_topic)
    if cls is None:
        cls = TOPIC_EVENT_MAP.get(channel_or_topic, DomainEvent)
    return cls.from_dict(data)
