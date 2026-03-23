"""Tests for AutonomousStateMachine persist callback.

Verifies that set_persist_callback() wires correctly and
fire() calls the callback on every successful transition.
"""
from __future__ import annotations

from enum import Enum

from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import TransitionDef


class Color(str, Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"


def _make_machine(**kwargs):
    transitions = (
        TransitionDef(trigger="go", source=Color.RED, dest=Color.GREEN),
        TransitionDef(trigger="flip", source=Color.GREEN, dest=Color.BLUE),
    )
    return AutonomousStateMachine(
        name="test_machine",
        initial_state=Color.RED,
        transitions=transitions,
        **kwargs,
    )


class TestPersistCallback:
    def test_no_callback_by_default(self) -> None:
        """Without set_persist_callback, fire works normally."""
        m = _make_machine()
        record = m.fire("go", reason="test")
        assert record is not None
        assert m.state_name == "green"

    def test_callback_called_on_transition(self) -> None:
        """set_persist_callback wires a callback that receives to_dict()."""
        m = _make_machine()
        received: list[dict] = []
        m.set_persist_callback(received.append)

        m.fire("go", reason="test")
        assert len(received) == 1
        assert received[0]["from_state"] == "red"
        assert received[0]["to_state"] == "green"
        assert received[0]["trigger"] == "go"
        assert received[0]["manager"] == "test_machine"

    def test_callback_called_multiple_times(self) -> None:
        """Each successful transition calls the callback."""
        m = _make_machine()
        received: list[dict] = []
        m.set_persist_callback(received.append)

        m.fire("go", reason="first")
        m.fire("flip", reason="second")
        assert len(received) == 2
        assert received[0]["to_state"] == "green"
        assert received[1]["to_state"] == "blue"

    def test_failed_transition_does_not_call_callback(self) -> None:
        """Invalid transition should NOT invoke persist callback."""
        m = _make_machine()
        received: list[dict] = []
        m.set_persist_callback(received.append)

        result = m.fire("nonexistent_trigger", reason="bad")
        assert result is None
        assert len(received) == 0

    def test_callback_exception_does_not_propagate(self) -> None:
        """Persist callback failure must not crash fire()."""
        m = _make_machine()

        def bad_callback(record_dict: dict) -> None:
            raise RuntimeError("DB down!")

        m.set_persist_callback(bad_callback)

        record = m.fire("go", reason="test")
        # fire() should still succeed
        assert record is not None
        assert m.state_name == "green"

    def test_callback_receives_metrics(self) -> None:
        """Metrics passed to fire() should appear in the callback dict."""
        m = _make_machine()
        received: list[dict] = []
        m.set_persist_callback(received.append)

        m.fire("go", reason="test", metrics={"sharpe": 1.5, "drawdown": -0.05})
        assert received[0]["metrics_snapshot"]["sharpe"] == 1.5
        assert received[0]["metrics_snapshot"]["drawdown"] == -0.05

    def test_callback_receives_actor(self) -> None:
        """Actor passed to fire() should appear in the callback dict."""
        m = _make_machine()
        received: list[dict] = []
        m.set_persist_callback(received.append)

        m.fire("go", reason="test", actor="api:manual_override")
        assert received[0]["actor"] == "api:manual_override"
