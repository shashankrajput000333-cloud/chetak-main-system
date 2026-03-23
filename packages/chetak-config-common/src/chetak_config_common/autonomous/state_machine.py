"""Generic autonomous state machine base class.

Q-Logic layer -- zero I/O, zero external deps (except chetak_clock).
"""
from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable
from enum import Enum
from typing import Any, Generic, TypeVar

from chetak_config_common.autonomous.event_bus import LifecycleEvent, LifecycleEventBus
from chetak_config_common.autonomous.transition import (
    TransitionDef,
    TransitionRecord,
)
from chetak_config_common.clock import now_ms

logger = logging.getLogger(__name__)

S = TypeVar("S", bound=Enum)


class AutonomousStateMachine(Generic[S]):
    """Base for all autonomous lifecycle managers.

    Generic over an Enum state type.  Provides:
    - Declarative transitions with named guards
    - Ring-buffer history of TransitionRecords
    - Subclass hooks (on_enter / on_exit)
    - LifecycleEventBus integration
    - may_fire() dry-run check
    - force mode to bypass guards
    - Serialization (to_dict / get_audit_trail)
    """

    # Type alias for the persistence callback.  The callback receives a
    # JSON-serializable dict (``TransitionRecord.to_dict()``) and should
    # publish it to a durable transport (e.g. Redis Stream).  It MUST NOT
    # raise — exceptions are caught and logged.
    PersistCallback = Callable[[dict[str, Any]], None]

    def __init__(
        self,
        *,
        name: str,
        initial_state: S,
        transitions: tuple[TransitionDef[S], ...],
        event_bus: LifecycleEventBus | None = None,
        max_history: int = 1000,
    ) -> None:
        self._name = name
        self._state: S = initial_state
        self._transitions = transitions
        self._event_bus = event_bus
        self._history: deque[TransitionRecord] = deque(maxlen=max_history)
        self._state_entered_ms: int = now_ms()
        self._on_persist: AutonomousStateMachine.PersistCallback | None = None

    def set_persist_callback(self, callback: PersistCallback) -> None:
        """Wire a persistence callback for durable transition audit trail.

        Called after every successful ``fire()`` with the TransitionRecord
        dict.  Must be non-blocking (fire-and-forget).
        """
        self._on_persist = callback

    @property
    def state(self) -> S:
        """Current state."""
        return self._state

    @property
    def state_name(self) -> str:
        """String value of the current state."""
        return self._state.value if hasattr(self._state, "value") else str(self._state)

    @property
    def name(self) -> str:
        """Machine name (used in logging and event_type)."""
        return self._name

    @property
    def history(self) -> list[TransitionRecord]:
        """Snapshot of transition history (oldest first)."""
        return list(self._history)

    @property
    def last_transition(self) -> TransitionRecord | None:
        """Most recent transition, or None if no transitions yet."""
        return self._history[-1] if self._history else None

    @property
    def time_in_current_state_ms(self) -> int:
        """Milliseconds since the last state change."""
        return max(0, now_ms() - self._state_entered_ms)

    def fire(
        self,
        trigger: str,
        *,
        reason: str = "",
        actor: str = "",
        metrics: dict[str, float] | None = None,
        force: bool = False,
    ) -> TransitionRecord | None:
        """Attempt a state transition.

        Returns a TransitionRecord on success, None if the transition
        cannot fire (no matching def, wrong source state, or guard failure).
        """
        tdef = self._find_transition(trigger)
        if tdef is None:
            return None

        guards_evaluated: list[str] = []
        guards_passed: list[str] = []

        if not force:
            for guard in tdef.guards:
                guards_evaluated.append(guard.name)
                try:
                    if guard.check():
                        guards_passed.append(guard.name)
                    else:
                        logger.debug(
                            "%s: guard %r failed for trigger %r",
                            self._name,
                            guard.name,
                            trigger,
                        )
                        return None
                except Exception:
                    logger.warning(
                        "%s: guard %r raised exception",
                        self._name,
                        guard.name,
                        exc_info=True,
                    )
                    return None
        else:
            guards_evaluated = [g.name for g in tdef.guards]
            guards_passed = list(guards_evaluated)

        old_state = self._state
        record = TransitionRecord(
            from_state=old_state.value if hasattr(old_state, "value") else str(old_state),
            to_state=tdef.dest.value if hasattr(tdef.dest, "value") else str(tdef.dest),
            trigger=trigger,
            timestamp_ms=now_ms(),
            reason=reason,
            actor=actor or f"autonomous:{self._name}",
            guards_evaluated=tuple(guards_evaluated),
            guards_passed=tuple(guards_passed),
            metrics_snapshot=dict(metrics) if metrics else {},
            manager=self._name,
        )

        self.on_exit(old_state, record)
        self._state = tdef.dest
        self._state_entered_ms = now_ms()
        self._history.append(record)
        self.on_enter(tdef.dest, record)

        if self._event_bus is not None:
            event = LifecycleEvent(
                source_manager=self._name,
                event_type=f"{self._name}_{trigger}",
                from_state=record.from_state,
                to_state=record.to_state,
                timestamp_ms=record.timestamp_ms,
                metadata=record.metrics_snapshot,
            )
            self._event_bus.emit(event)

        # Persist transition to durable storage (fire-and-forget)
        if self._on_persist is not None:
            try:
                self._on_persist(record.to_dict())
            except Exception:
                logger.warning(
                    "%s: persist callback failed (non-blocking)",
                    self._name,
                    exc_info=True,
                )

        logger.info(
            "%s: %s -> %s (trigger=%s, reason=%s)",
            self._name,
            record.from_state,
            record.to_state,
            trigger,
            reason,
        )
        return record

    def may_fire(self, trigger: str) -> tuple[bool, list[str]]:
        """Dry-run check.  Returns (can_fire, failed_guard_names)."""
        tdef = self._find_transition(trigger)
        if tdef is None:
            return False, ["no_matching_transition"]

        failed: list[str] = []
        for guard in tdef.guards:
            try:
                if not guard.check():
                    failed.append(guard.name)
            except Exception:
                failed.append(guard.name)
        return len(failed) == 0, failed

    def on_enter(self, state: S, record: TransitionRecord) -> None:
        """Called after entering *state*.  Override in subclasses."""

    def on_exit(self, state: S, record: TransitionRecord) -> None:
        """Called before leaving *state*.  Override in subclasses."""

    def to_dict(self) -> dict[str, Any]:
        """Serialize current state + recent history."""
        return {
            "name": self._name,
            "state": self.state_name,
            "state_entered_ms": self._state_entered_ms,
            "history": [r.to_dict() for r in self._history],
        }

    def get_audit_trail(self, limit: int = 50) -> list[dict[str, Any]]:
        """Recent transitions as JSON-serializable dicts."""
        records = list(self._history)[-limit:]
        return [r.to_dict() for r in records]

    def _find_transition(self, trigger: str) -> TransitionDef[S] | None:
        """Find a matching TransitionDef for *trigger* from current state."""
        for tdef in self._transitions:
            if tdef.trigger != trigger:
                continue
            source = tdef.source
            if isinstance(source, tuple):
                if self._state in source:
                    return tdef
            elif self._state == source:
                return tdef
        return None
