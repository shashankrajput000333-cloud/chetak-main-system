"""Autonomous lifecycle management infrastructure."""
from __future__ import annotations

from chetak_config_common.autonomous.transition import (
    TransitionDef,
    TransitionGuard,
    TransitionRecord,
)

__all__ = ["TransitionDef", "TransitionGuard", "TransitionRecord"]
