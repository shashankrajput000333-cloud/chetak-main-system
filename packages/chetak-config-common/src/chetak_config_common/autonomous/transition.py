"""Autonomous lifecycle transition types.

Q-Logic layer — zero I/O, zero external deps.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any, Generic, TypeVar

S = TypeVar("S", bound=Enum)


@dataclass(frozen=True, slots=True)
class TransitionGuard:
    """Named predicate that must return True for transition to fire."""

    name: str
    check: Callable[..., bool]
    description: str = ""


@dataclass(frozen=True, slots=True)
class TransitionDef(Generic[S]):
    """Declarative transition definition."""

    trigger: str
    source: Any  # S | tuple[S, ...]  -- Any because frozen+Generic has runtime issues
    dest: S
    guards: tuple[TransitionGuard, ...] = ()
    priority: int = 0


@dataclass(frozen=True, slots=True)
class TransitionRecord:
    """Immutable audit record of a state transition."""

    from_state: str
    to_state: str
    trigger: str
    timestamp_ms: int
    reason: str
    actor: str
    guards_evaluated: tuple[str, ...]
    guards_passed: tuple[str, ...]
    metrics_snapshot: dict[str, float]
    manager: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return {
            "from_state": self.from_state,
            "to_state": self.to_state,
            "trigger": self.trigger,
            "timestamp_ms": self.timestamp_ms,
            "reason": self.reason,
            "actor": self.actor,
            "guards_evaluated": list(self.guards_evaluated),
            "guards_passed": list(self.guards_passed),
            "metrics_snapshot": dict(self.metrics_snapshot),
            "manager": self.manager,
        }
