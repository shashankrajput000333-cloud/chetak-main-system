"""Tests for LifecycleEventBus — in-process cross-manager coordination."""
from __future__ import annotations

import pytest

from chetak_config_common.autonomous.event_bus import LifecycleEvent, LifecycleEventBus


class TestLifecycleEvent:
    def test_creation(self) -> None:
        event = LifecycleEvent(
            source_manager="risk",
            event_type="risk_limits_tightened",
            from_state="normal",
            to_state="cautious",
            timestamp_ms=1000,
        )
        assert event.source_manager == "risk"
        assert event.event_type == "risk_limits_tightened"
        assert event.metadata == {}

    def test_with_metadata(self) -> None:
        event = LifecycleEvent(
            source_manager="risk",
            event_type="test",
            from_state="a",
            to_state="b",
            timestamp_ms=0,
            metadata={"regime": "crisis"},
        )
        assert event.metadata["regime"] == "crisis"

    def test_is_frozen(self) -> None:
        event = LifecycleEvent(
            source_manager="m", event_type="e",
            from_state="a", to_state="b", timestamp_ms=0,
        )
        with pytest.raises(AttributeError):
            event.source_manager = "x"  # type: ignore[misc]


class TestEventBusSubscription:
    def test_subscribe_and_emit(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("test_event", received.append)
        event = LifecycleEvent(
            source_manager="m", event_type="test_event",
            from_state="a", to_state="b", timestamp_ms=0,
        )
        bus.emit(event)
        assert len(received) == 1
        assert received[0] is event

    def test_no_cross_contamination(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("type_a", received.append)
        event = LifecycleEvent(
            source_manager="m", event_type="type_b",
            from_state="a", to_state="b", timestamp_ms=0,
        )
        bus.emit(event)
        assert len(received) == 0

    def test_wildcard_subscription(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("*", received.append)
        for etype in ["a", "b", "c"]:
            bus.emit(LifecycleEvent(
                source_manager="m", event_type=etype,
                from_state="x", to_state="y", timestamp_ms=0,
            ))
        assert len(received) == 3

    def test_multiple_handlers_same_event(self) -> None:
        bus = LifecycleEventBus()
        r1: list[LifecycleEvent] = []
        r2: list[LifecycleEvent] = []
        bus.subscribe("ev", r1.append)
        bus.subscribe("ev", r2.append)
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="ev",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
        assert len(r1) == 1
        assert len(r2) == 1

    def test_unsubscribe(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("ev", received.append)
        bus.unsubscribe("ev", received.append)
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="ev",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
        assert len(received) == 0

    def test_unsubscribe_nonexistent_handler(self) -> None:
        bus = LifecycleEventBus()
        # Should not raise
        bus.unsubscribe("ev", lambda e: None)

    def test_unsubscribe_nonexistent_event_type(self) -> None:
        bus = LifecycleEventBus()
        # Should not raise
        bus.unsubscribe("nonexistent", lambda e: None)


class TestEventBusErrorIsolation:
    def test_handler_exception_does_not_propagate(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []

        def bad_handler(event: LifecycleEvent) -> None:
            raise RuntimeError("boom")

        bus.subscribe("ev", bad_handler)
        bus.subscribe("ev", received.append)  # Should still fire
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="ev",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
        assert len(received) == 1

    def test_wildcard_handler_exception_isolated(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []

        def bad_handler(event: LifecycleEvent) -> None:
            raise ValueError("wildcard boom")

        bus.subscribe("*", bad_handler)
        bus.subscribe("ev", received.append)
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="ev",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
        assert len(received) == 1

    def test_emit_with_no_subscribers(self) -> None:
        bus = LifecycleEventBus()
        # Should not raise
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="nobody_listens",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
