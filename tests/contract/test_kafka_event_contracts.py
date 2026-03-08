"""Contract tests for Kafka event schemas (chetak-events).

Verifies that event serialization (to_dict/from_dict) roundtrips correctly,
all required fields are present, and the Decimal/float boundary at the
OrderRequest→OrderPlacedEvent crossing point is documented.
"""
from __future__ import annotations

import pytest

from chetak_events.base import EVENT_TYPE_REGISTRY, BaseEvent, OrderEvent, PositionEvent
from chetak_events.events import (
    OrderCancelledEvent,
    OrderFilledEvent,
    OrderPlacedEvent,
    OrderRejectedEvent,
    PositionClosedEvent,
    PositionUpdatedEvent,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def placed_event() -> OrderPlacedEvent:
    return OrderPlacedEvent(
        event_id="evt_test001",
        timestamp=1709913600000,
        order_id="ORD-001",
        symbol="NSE:RELIANCE",
        user_id="user-1",
        algo_id="ALGO_EMA_001",
        side="BUY",
        quantity=10.0,
        price=2450.75,
        order_type="LIMIT",
        strategy_id="ema_crossover_1",
        broker="fyers",
    )


@pytest.fixture()
def filled_event() -> OrderFilledEvent:
    return OrderFilledEvent(
        event_id="evt_test002",
        timestamp=1709913600100,
        order_id="ORD-001",
        symbol="NSE:RELIANCE",
        user_id="user-1",
        side="BUY",
        fill_quantity=10.0,
        fill_price=2451.25,
        fill_id="FILL-001",
        is_partial=False,
        remaining_quantity=0.0,
    )


# ---------------------------------------------------------------------------
# Base event contracts
# ---------------------------------------------------------------------------

class TestBaseEventContracts:
    """All events must have event_id, timestamp, event_type."""

    def test_auto_generated_event_id(self) -> None:
        """event_id auto-generates if empty string provided."""
        event = OrderPlacedEvent(
            event_id="", timestamp=0,
            order_id="O1", symbol="NSE:X", user_id="u1",
            algo_id="A1", side="BUY", quantity=1, price=100, order_type="MARKET",
        )
        assert event.event_id.startswith("evt_")
        assert event.timestamp > 0

    def test_event_type_auto_set(self, placed_event: OrderPlacedEvent) -> None:
        assert placed_event.event_type == "OrderPlacedEvent"

    def test_event_type_registry_populated(self) -> None:
        """All concrete events must be registered for deserialization."""
        expected = {
            "OrderPlacedEvent", "OrderFilledEvent",
            "OrderCancelledEvent", "OrderRejectedEvent",
            "PositionUpdatedEvent", "PositionClosedEvent",
        }
        assert expected.issubset(set(EVENT_TYPE_REGISTRY.keys()))


# ---------------------------------------------------------------------------
# OrderPlacedEvent contracts
# ---------------------------------------------------------------------------

class TestOrderPlacedEventContract:

    def test_to_dict_has_required_fields(self, placed_event: OrderPlacedEvent) -> None:
        d = placed_event.to_dict()
        required = {"event_type", "event_id", "timestamp", "order_id",
                     "symbol", "user_id", "algo_id", "side", "quantity",
                     "price", "order_type"}
        assert required.issubset(set(d.keys()))

    def test_to_dict_roundtrip(self, placed_event: OrderPlacedEvent) -> None:
        d = placed_event.to_dict()
        restored = OrderPlacedEvent.from_dict(d)
        assert restored.order_id == placed_event.order_id
        assert restored.price == placed_event.price
        assert restored.algo_id == placed_event.algo_id

    def test_price_is_float_not_decimal(self, placed_event: OrderPlacedEvent) -> None:
        """Kafka events use float (not Decimal) — intentional boundary.

        OrderRequest.price is Decimal; OrderPlacedEvent.price is float.
        This is the known conversion point. The publisher must convert.
        """
        assert isinstance(placed_event.price, float)
        d = placed_event.to_dict()
        assert isinstance(d["price"], float)

    def test_algo_id_mandatory(self, placed_event: OrderPlacedEvent) -> None:
        """SEBI compliance: algo_id must always be present in events."""
        d = placed_event.to_dict()
        assert "algo_id" in d
        assert d["algo_id"] != ""

    def test_topic_routing(self, placed_event: OrderPlacedEvent) -> None:
        assert placed_event.get_topic() == "trading.events.orders"


# ---------------------------------------------------------------------------
# OrderFilledEvent contracts
# ---------------------------------------------------------------------------

class TestOrderFilledEventContract:

    def test_to_dict_has_fill_fields(self, filled_event: OrderFilledEvent) -> None:
        d = filled_event.to_dict()
        required = {"fill_quantity", "fill_price", "fill_id", "is_partial",
                     "remaining_quantity", "side"}
        assert required.issubset(set(d.keys()))

    def test_roundtrip(self, filled_event: OrderFilledEvent) -> None:
        d = filled_event.to_dict()
        restored = OrderFilledEvent.from_dict(d)
        assert restored.fill_price == filled_event.fill_price
        assert restored.fill_id == filled_event.fill_id

    def test_fill_price_is_float(self, filled_event: OrderFilledEvent) -> None:
        assert isinstance(filled_event.fill_price, float)


# ---------------------------------------------------------------------------
# Cancelled/Rejected event contracts
# ---------------------------------------------------------------------------

class TestOrderCancelledEventContract:

    def test_roundtrip(self) -> None:
        event = OrderCancelledEvent(
            event_id="evt_c1", timestamp=1000,
            order_id="O1", symbol="NSE:X", user_id="u1",
            reason="EOD cleanup", cancelled_by="SYSTEM",
        )
        d = event.to_dict()
        restored = OrderCancelledEvent.from_dict(d)
        assert restored.reason == "EOD cleanup"
        assert restored.cancelled_by == "SYSTEM"


class TestOrderRejectedEventContract:

    def test_roundtrip(self) -> None:
        event = OrderRejectedEvent(
            event_id="evt_r1", timestamp=1000,
            order_id="O1", symbol="NSE:X", user_id="u1",
            rejection_reason="Insufficient margin",
            rejected_by="RISK_MANAGER",
        )
        d = event.to_dict()
        restored = OrderRejectedEvent.from_dict(d)
        assert restored.rejection_reason == "Insufficient margin"


# ---------------------------------------------------------------------------
# Position event contracts
# ---------------------------------------------------------------------------

class TestPositionEventContracts:

    def test_position_updated_roundtrip(self) -> None:
        event = PositionUpdatedEvent(
            event_id="evt_p1", timestamp=1000,
            symbol="NSE:TCS", user_id="u1",
            side="BUY", quantity=50, avg_price=3450.0,
            unrealized_pnl=1250.0, realized_pnl=0.0,
        )
        d = event.to_dict()
        assert d["avg_price"] == 3450.0
        assert event.get_topic() == "trading.events.positions"

    def test_position_closed_roundtrip(self) -> None:
        event = PositionClosedEvent(
            event_id="evt_p2", timestamp=1000,
            symbol="NSE:TCS", user_id="u1",
            realized_pnl=5000.0, exit_price=3500.0,
            entry_price=3400.0, holding_period_ms=86400000,
        )
        d = event.to_dict()
        restored = PositionClosedEvent.from_dict(d)
        assert restored.realized_pnl == 5000.0
        assert restored.holding_period_ms == 86400000
