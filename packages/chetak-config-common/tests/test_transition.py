"""Tests for autonomous transition types."""
from __future__ import annotations

from enum import Enum

import pytest

from chetak_config_common.autonomous.transition import (
    TransitionDef,
    TransitionGuard,
    TransitionRecord,
)


class Color(str, Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"


class TestTransitionGuard:
    def test_guard_creation(self) -> None:
        guard = TransitionGuard(
            name="always_true",
            check=lambda: True,
            description="Always passes",
        )
        assert guard.name == "always_true"
        assert guard.check() is True

    def test_guard_is_frozen(self) -> None:
        guard = TransitionGuard(name="x", check=lambda: True)
        with pytest.raises(AttributeError):
            guard.name = "y"  # type: ignore[misc]

    def test_guard_default_description(self) -> None:
        guard = TransitionGuard(name="x", check=lambda: True)
        assert guard.description == ""


class TestTransitionDef:
    def test_single_source(self) -> None:
        td = TransitionDef(trigger="go", source=Color.RED, dest=Color.GREEN)
        assert td.trigger == "go"
        assert td.source == Color.RED
        assert td.dest == Color.GREEN
        assert td.guards == ()
        assert td.priority == 0

    def test_tuple_source(self) -> None:
        td = TransitionDef(trigger="go", source=(Color.RED, Color.BLUE), dest=Color.GREEN)
        assert Color.RED in td.source
        assert Color.BLUE in td.source

    def test_with_guards(self) -> None:
        g = TransitionGuard(name="ok", check=lambda: True)
        td = TransitionDef(trigger="go", source=Color.RED, dest=Color.GREEN, guards=(g,))
        assert len(td.guards) == 1
        assert td.guards[0].name == "ok"

    def test_with_priority(self) -> None:
        td = TransitionDef(trigger="go", source=Color.RED, dest=Color.GREEN, priority=10)
        assert td.priority == 10

    def test_is_frozen(self) -> None:
        td = TransitionDef(trigger="go", source=Color.RED, dest=Color.GREEN)
        with pytest.raises(AttributeError):
            td.trigger = "stop"  # type: ignore[misc]


class TestTransitionRecord:
    def test_creation(self) -> None:
        rec = TransitionRecord(
            from_state="red",
            to_state="green",
            trigger="go",
            timestamp_ms=1000,
            reason="test transition",
            actor="autonomous:test",
            guards_evaluated=("g1", "g2"),
            guards_passed=("g1", "g2"),
            metrics_snapshot={"sharpe": 1.5},
            manager="test_manager",
        )
        assert rec.from_state == "red"
        assert rec.to_state == "green"
        assert rec.trigger == "go"
        assert rec.timestamp_ms == 1000
        assert rec.reason == "test transition"
        assert rec.actor == "autonomous:test"
        assert rec.guards_evaluated == ("g1", "g2")
        assert rec.metrics_snapshot["sharpe"] == 1.5
        assert rec.manager == "test_manager"

    def test_is_frozen(self) -> None:
        rec = TransitionRecord(
            from_state="a", to_state="b", trigger="t",
            timestamp_ms=0, reason="", actor="",
            guards_evaluated=(), guards_passed=(),
            metrics_snapshot={}, manager="m",
        )
        with pytest.raises(AttributeError):
            rec.from_state = "c"  # type: ignore[misc]

    def test_to_dict(self) -> None:
        rec = TransitionRecord(
            from_state="a", to_state="b", trigger="t",
            timestamp_ms=1000, reason="r", actor="a",
            guards_evaluated=("g1",), guards_passed=("g1",),
            metrics_snapshot={"x": 1.0}, manager="m",
        )
        d = rec.to_dict()
        assert d["from_state"] == "a"
        assert d["to_state"] == "b"
        assert d["trigger"] == "t"
        assert d["timestamp_ms"] == 1000
        assert isinstance(d["guards_evaluated"], list)
        assert isinstance(d["metrics_snapshot"], dict)

    def test_to_dict_returns_plain_dict(self) -> None:
        rec = TransitionRecord(
            from_state="a", to_state="b", trigger="t",
            timestamp_ms=0, reason="", actor="",
            guards_evaluated=(), guards_passed=(),
            metrics_snapshot={}, manager="m",
        )
        d = rec.to_dict()
        # Verify all values are JSON-serializable types
        import json
        json.dumps(d)  # Should not raise
