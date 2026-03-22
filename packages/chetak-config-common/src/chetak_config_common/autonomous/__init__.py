"""Autonomous lifecycle management infrastructure."""
from __future__ import annotations

from chetak_config_common.autonomous.event_bus import LifecycleEvent, LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import (
    TransitionDef,
    TransitionGuard,
    TransitionRecord,
)

__all__ = [
    "AutonomousStateMachine",
    "LifecycleEvent",
    "LifecycleEventBus",
    "TransitionDef",
    "TransitionGuard",
    "TransitionRecord",
]
