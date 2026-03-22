"""Tests for AutonomousStateMachine[S] --- generic base class."""
from __future__ import annotations

from enum import Enum
from unittest.mock import MagicMock

from chetak_config_common.autonomous.event_bus import LifecycleEvent, LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import (
    TransitionDef,
    TransitionGuard,
    TransitionRecord,
)


class Light(str, Enum):
    RED = "red"
    YELLOW = "yellow"
    GREEN = "green"
    OFF = "off"


def _make_machine(
    *,
    initial: Light = Light.RED,
    transitions: tuple[TransitionDef[Light], ...] | None = None,
    event_bus: LifecycleEventBus | None = None,
    max_history: int = 1000,
) -> AutonomousStateMachine[Light]:
    """Factory for a simple traffic-light state machine."""
    if transitions is None:
        transitions = (
            TransitionDef(trigger="go", source=Light.RED, dest=Light.GREEN),
            TransitionDef(trigger="slow", source=Light.GREEN, dest=Light.YELLOW),
            TransitionDef(trigger="stop", source=Light.YELLOW, dest=Light.RED),
            TransitionDef(
                trigger="shutdown",
                source=(Light.RED, Light.YELLOW, Light.GREEN),
                dest=Light.OFF,
            ),
        )
    return AutonomousStateMachine(
        name="traffic_light",
        initial_state=initial,
        transitions=transitions,
        event_bus=event_bus,
        max_history=max_history,
    )


class TestStateMachineInit:
    def test_initial_state(self) -> None:
        sm = _make_machine(initial=Light.RED)
        assert sm.state is Light.RED

    def test_name(self) -> None:
        sm = _make_machine()
        assert sm.name == "traffic_light"

    def test_empty_history(self) -> None:
        sm = _make_machine()
        assert sm.history == []


class TestStateMachineTransitions:
    def test_valid_transition(self) -> None:
        sm = _make_machine(initial=Light.RED)
        rec = sm.fire("go")
        assert rec is not None
        assert sm.state is Light.GREEN

    def test_invalid_trigger(self) -> None:
        sm = _make_machine(initial=Light.RED)
        rec = sm.fire("nonexistent")
        assert rec is None
        assert sm.state is Light.RED

    def test_wrong_source_state(self) -> None:
        sm = _make_machine(initial=Light.RED)
        rec = sm.fire("slow")
        assert rec is None
        assert sm.state is Light.RED

    def test_transition_record_fields(self) -> None:
        sm = _make_machine(initial=Light.RED)
        rec = sm.fire("go", reason="test reason", actor="test_actor")
        assert rec is not None
        assert isinstance(rec, TransitionRecord)
        assert rec.from_state == "red"
        assert rec.to_state == "green"
        assert rec.trigger == "go"
        assert rec.reason == "test reason"
        assert rec.actor == "test_actor"
        assert rec.manager == "traffic_light"

    def test_multiple_transitions_sequence(self) -> None:
        sm = _make_machine(initial=Light.RED)
        r1 = sm.fire("go")
        assert r1 is not None
        assert sm.state is Light.GREEN
        r2 = sm.fire("slow")
        assert r2 is not None
        assert sm.state is Light.YELLOW


class TestStateMachineTupleSource:
    def test_tuple_source_first(self) -> None:
        td = TransitionDef(
            trigger="shutdown",
            source=(Light.RED, Light.YELLOW),
            dest=Light.OFF,
        )
        sm = AutonomousStateMachine(
            name="ts",
            initial_state=Light.RED,
            transitions=(td,),
        )
        rec = sm.fire("shutdown")
        assert rec is not None
        assert sm.state is Light.OFF

    def test_tuple_source_second(self) -> None:
        td = TransitionDef(
            trigger="shutdown",
            source=(Light.RED, Light.YELLOW),
            dest=Light.OFF,
        )
        sm = AutonomousStateMachine(
            name="ts",
            initial_state=Light.YELLOW,
            transitions=(td,),
        )
        rec = sm.fire("shutdown")
        assert rec is not None
        assert sm.state is Light.OFF


class TestStateMachineGuards:
    def test_all_guards_pass(self) -> None:
        g1 = TransitionGuard(name="g1", check=lambda: True)
        g2 = TransitionGuard(name="g2", check=lambda: True)
        td = TransitionDef(
            trigger="go", source=Light.RED, dest=Light.GREEN, guards=(g1, g2),
        )
        sm = AutonomousStateMachine(
            name="guarded", initial_state=Light.RED, transitions=(td,),
        )
        rec = sm.fire("go")
        assert rec is not None
        assert sm.state is Light.GREEN

    def test_first_guard_fails(self) -> None:
        g1 = TransitionGuard(name="g1", check=lambda: False)
        g2 = TransitionGuard(name="g2", check=lambda: True)
        td = TransitionDef(
            trigger="go", source=Light.RED, dest=Light.GREEN, guards=(g1, g2),
        )
        sm = AutonomousStateMachine(
            name="guarded", initial_state=Light.RED, transitions=(td,),
        )
        rec = sm.fire("go")
        assert rec is None
        assert sm.state is Light.RED

    def test_second_guard_fails(self) -> None:
        g1 = TransitionGuard(name="g1", check=lambda: True)
        g2 = TransitionGuard(name="g2", check=lambda: False)
        td = TransitionDef(
            trigger="go", source=Light.RED, dest=Light.GREEN, guards=(g1, g2),
        )
        sm = AutonomousStateMachine(
            name="guarded", initial_state=Light.RED, transitions=(td,),
        )
        rec = sm.fire("go")
        assert rec is None
        assert sm.state is Light.RED

    def test_guards_recorded_in_record(self) -> None:
        g1 = TransitionGuard(name="g1", check=lambda: True)
        g2 = TransitionGuard(name="g2", check=lambda: True)
        td = TransitionDef(
            trigger="go", source=Light.RED, dest=Light.GREEN, guards=(g1, g2),
        )
        sm = AutonomousStateMachine(
            name="guarded", initial_state=Light.RED, transitions=(td,),
        )
        rec = sm.fire("go")
        assert rec is not None
        assert rec.guards_evaluated == ("g1", "g2")
        assert rec.guards_passed == ("g1", "g2")

    def test_guard_receives_no_args(self) -> None:
        """Guard check() called with zero arguments (closure)."""
        mock_check = MagicMock(return_value=True)
        g = TransitionGuard(name="spy", check=mock_check)
        td = TransitionDef(
            trigger="go", source=Light.RED, dest=Light.GREEN, guards=(g,),
        )
        sm = AutonomousStateMachine(
            name="spy_test", initial_state=Light.RED, transitions=(td,),
        )
        sm.fire("go")
        mock_check.assert_called_once_with()


class TestStateMachineHistory:
    def test_history_appended(self) -> None:
        sm = _make_machine(initial=Light.RED)
        sm.fire("go")
        sm.fire("slow")
        assert len(sm.history) == 2
        assert sm.history[0].trigger == "go"
        assert sm.history[1].trigger == "slow"

    def test_history_max_size(self) -> None:
        """Ring buffer respects max_history: create with max_history=3, fire 5."""
        tds = (
            TransitionDef(trigger="cycle", source=Light.RED, dest=Light.GREEN),
            TransitionDef(trigger="cycle", source=Light.GREEN, dest=Light.YELLOW),
            TransitionDef(trigger="cycle", source=Light.YELLOW, dest=Light.RED),
        )
        sm = AutonomousStateMachine(
            name="ring", initial_state=Light.RED, transitions=tds, max_history=3,
        )
        for _ in range(5):
            sm.fire("cycle")
        assert len(sm.history) == 3
        assert sm.history[0].from_state == "yellow"
        assert sm.history[1].from_state == "red"
        assert sm.history[2].from_state == "green"

    def test_last_transition(self) -> None:
        sm = _make_machine(initial=Light.RED)
        assert sm.last_transition is None
        sm.fire("go")
        lt = sm.last_transition
        assert lt is not None
        assert lt.trigger == "go"
        assert lt.from_state == "red"
        assert lt.to_state == "green"


class TestStateMachineHooks:
    def test_on_enter_called(self) -> None:
        calls: list[tuple[str, Light, str]] = []

        class Hooked(AutonomousStateMachine[Light]):
            def on_enter(self, state: Light, record: TransitionRecord) -> None:
                calls.append(("enter", state, record.trigger))

        sm = Hooked(
            name="hooked",
            initial_state=Light.RED,
            transitions=(
                TransitionDef(trigger="go", source=Light.RED, dest=Light.GREEN),
            ),
        )
        sm.fire("go")
        assert len(calls) == 1
        assert calls[0] == ("enter", Light.GREEN, "go")

    def test_on_exit_called(self) -> None:
        calls: list[tuple[str, Light, str]] = []

        class Hooked(AutonomousStateMachine[Light]):
            def on_exit(self, state: Light, record: TransitionRecord) -> None:
                calls.append(("exit", state, record.trigger))

        sm = Hooked(
            name="hooked",
            initial_state=Light.RED,
            transitions=(
                TransitionDef(trigger="go", source=Light.RED, dest=Light.GREEN),
            ),
        )
        sm.fire("go")
        assert len(calls) == 1
        assert calls[0] == ("exit", Light.RED, "go")

    def test_hook_order(self) -> None:
        """on_exit fires before on_enter."""
        order: list[str] = []

        class Hooked(AutonomousStateMachine[Light]):
            def on_enter(self, state: Light, record: TransitionRecord) -> None:
                order.append("enter")

            def on_exit(self, state: Light, record: TransitionRecord) -> None:
                order.append("exit")

        sm = Hooked(
            name="hooked",
            initial_state=Light.RED,
            transitions=(
                TransitionDef(trigger="go", source=Light.RED, dest=Light.GREEN),
            ),
        )
        sm.fire("go")
        assert order == ["exit", "enter"]


class TestStateMachineEventBus:
    def test_event_emitted_on_transition(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("*", received.append)

        sm = _make_machine(initial=Light.RED, event_bus=bus)
        sm.fire("go")

        assert len(received) == 1
        evt = received[0]
        assert evt.source_manager == "traffic_light"
        assert evt.from_state == "red"
        assert evt.to_state == "green"
        assert evt.event_type == "traffic_light_go"
        assert evt.timestamp_ms > 0

    def test_no_event_without_bus(self) -> None:
        """No error when event_bus is None."""
        sm = _make_machine(initial=Light.RED, event_bus=None)
        rec = sm.fire("go")
        assert rec is not None
        assert sm.state is Light.GREEN


class TestStateMachineMayFire:
    def test_may_fire_true(self) -> None:
        g1 = TransitionGuard(name="ok", check=lambda: True)
        td = TransitionDef(
            trigger="go", source=Light.RED, dest=Light.GREEN, guards=(g1,),
        )
        sm = AutonomousStateMachine(
            name="may", initial_state=Light.RED, transitions=(td,),
        )
        can, failed = sm.may_fire("go")
        assert can is True
        assert failed == []

    def test_may_fire_false(self) -> None:
        g1 = TransitionGuard(name="blocker", check=lambda: False)
        td = TransitionDef(
            trigger="go", source=Light.RED, dest=Light.GREEN, guards=(g1,),
        )
        sm = AutonomousStateMachine(
            name="may", initial_state=Light.RED, transitions=(td,),
        )
        can, failed = sm.may_fire("go")
        assert can is False
        assert "blocker" in failed


class TestStateMachineForce:
    def test_force_skips_guards(self) -> None:
        g = TransitionGuard(name="blocker", check=lambda: False)
        td = TransitionDef(
            trigger="go", source=Light.RED, dest=Light.GREEN, guards=(g,),
        )
        sm = AutonomousStateMachine(
            name="forced", initial_state=Light.RED, transitions=(td,),
        )
        assert sm.fire("go") is None
        assert sm.state is Light.RED
        rec = sm.fire("go", force=True)
        assert rec is not None
        assert sm.state is Light.GREEN


class TestStateMachineSerialization:
    def test_to_dict(self) -> None:
        sm = _make_machine(initial=Light.RED)
        d = sm.to_dict()
        assert d["name"] == "traffic_light"
        assert d["state"] == "red"
        assert "history" in d
        assert isinstance(d["history"], list)

    def test_to_dict_with_history(self) -> None:
        sm = _make_machine(initial=Light.RED)
        sm.fire("go")
        sm.fire("slow")
        d = sm.to_dict()
        assert len(d["history"]) == 2
        for item in d["history"]:
            assert isinstance(item, dict)
            assert "from_state" in item
            assert "to_state" in item


class TestStateMachineTimeInState:
    def test_time_in_state(self) -> None:
        sm = _make_machine(initial=Light.RED)
        t = sm.time_in_current_state_ms
        assert isinstance(t, int)
        assert t >= 0
