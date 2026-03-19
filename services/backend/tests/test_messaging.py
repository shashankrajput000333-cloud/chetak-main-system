"""Tests for messaging layer — typed event schemas and channel routing."""
from __future__ import annotations

import pytest

from src.messaging.events import (
    ConfigOverrideEvent,
    DomainEvent,
    KillSwitchEvent,
    OrderAckEvent,
    OrderCancelAckEvent,
    OrderFillEvent,
    OrderStateEvent,
    StrategyHaltedEvent,
    StrategyUpdatedEvent,
    TokenRefreshedEvent,
    deserialize_event,
)
from src.messaging.channels import CHANNEL_EVENT_MAP, TOPIC_EVENT_MAP, resolve_event


class TestDomainEvent:
    def test_auto_populates_id_and_timestamp(self):
        e = DomainEvent()
        assert e.event_id  # UUID generated
        assert e.timestamp_ms > 0

    def test_to_dict(self):
        e = DomainEvent(source="test")
        d = e.to_dict()
        assert d["source"] == "test"
        assert "event_id" in d
        assert "timestamp_ms" in d

    def test_from_dict(self):
        d = {"event_id": "abc", "timestamp_ms": 123, "source": "test"}
        e = DomainEvent.from_dict(d)
        assert e.event_id == "abc"
        assert e.timestamp_ms == 123

    def test_from_dict_ignores_unknown_fields(self):
        d = {"event_id": "abc", "unknown_field": "ignored"}
        e = DomainEvent.from_dict(d)
        assert e.event_id == "abc"


class TestStrategyUpdatedEvent:
    def test_creation(self):
        e = StrategyUpdatedEvent(strategy_id="s1", params={"fast": 9})
        assert e.strategy_id == "s1"
        assert e.params == {"fast": 9}

    def test_roundtrip(self):
        e = StrategyUpdatedEvent(strategy_id="s1", params={"k": "v"}, updated_by="admin")
        d = e.to_dict()
        e2 = StrategyUpdatedEvent.from_dict(d)
        assert e2.strategy_id == "s1"
        assert e2.updated_by == "admin"


class TestOrderEvents:
    def test_order_ack(self):
        e = OrderAckEvent(order_id="o1", status="accepted", symbol="NSE:RELIANCE")
        assert e.status == "accepted"

    def test_order_fill(self):
        e = OrderFillEvent(order_id="o1", fill_id="f1", price="2500.50")
        assert e.price == "2500.50"  # String for Decimal precision

    def test_order_cancel_ack(self):
        e = OrderCancelAckEvent(cancelled_count=5, failed_count=1)
        assert e.cancelled_count == 5

    def test_order_state(self):
        e = OrderStateEvent(order_id="o1", previous_status="submitted", new_status="filled")
        d = e.to_dict()
        assert d["previous_status"] == "submitted"


class TestKillSwitchEvent:
    def test_global_halt(self):
        e = KillSwitchEvent(triggered=True, triggered_by="admin", reason="manual")
        assert e.strategy_id == ""  # empty = global

    def test_per_strategy(self):
        e = StrategyHaltedEvent(strategy_id="s1", action="halt")
        assert e.action == "halt"


class TestConfigOverrideEvent:
    def test_override(self):
        e = ConfigOverrideEvent(strategy_type="ema", symbol="NSE:X", active=False)
        assert e.active is False


class TestDeserializeEvent:
    def test_known_type(self):
        data = {"event_type": "strategy_updated", "strategy_id": "s1", "params": {}}
        e = deserialize_event(data)
        assert isinstance(e, StrategyUpdatedEvent)

    def test_unknown_type(self):
        data = {"event_type": "unknown_event", "foo": "bar"}
        e = deserialize_event(data)
        assert isinstance(e, DomainEvent)

    def test_missing_type(self):
        data = {"foo": "bar"}
        e = deserialize_event(data)
        assert isinstance(e, DomainEvent)


class TestChannelRouting:
    def test_channel_map_has_all_oms_channels(self):
        assert "orders:ack" in CHANNEL_EVENT_MAP
        assert "orders:fill" in CHANNEL_EVENT_MAP
        assert "orders:cancel_ack" in CHANNEL_EVENT_MAP
        assert "orders:state" in CHANNEL_EVENT_MAP

    def test_channel_map_has_config_channels(self):
        assert "config:strategy_updated" in CHANNEL_EVENT_MAP
        assert "killswitch:state" in CHANNEL_EVENT_MAP

    def test_topic_map_has_kafka_topics(self):
        assert "trading.events.orders" in TOPIC_EVENT_MAP
        assert "trading.events.fills" in TOPIC_EVENT_MAP

    def test_resolve_known_channel(self):
        data = {"order_id": "o1", "status": "accepted"}
        e = resolve_event("orders:ack", data)
        assert isinstance(e, OrderAckEvent)

    def test_resolve_unknown_channel(self):
        data = {"foo": "bar"}
        e = resolve_event("unknown:channel", data)
        assert isinstance(e, DomainEvent)

    def test_resolve_kafka_topic(self):
        data = {"order_id": "o1", "previous_status": "new", "new_status": "filled"}
        e = resolve_event("trading.events.orders", data)
        assert isinstance(e, OrderStateEvent)
