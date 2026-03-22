"""Cross-service kill switch contracts.

Provides:
- ``GlobalHaltProtocol`` — minimal shared interface for kill switches
- ``KillSwitchSource`` / ``KillSwitchSyncMessage`` — Redis pub/sub wire format

Redis channel: ``killswitch:state``
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol, runtime_checkable


@runtime_checkable
class GlobalHaltProtocol(Protocol):
    """Minimal contract shared by OMS and Engine kill switches.

    Both kill switches expose a boolean global-halt gate.  The sync
    adapters (``KillSwitchBroadcaster``, ``KillSwitchSubscriber``,
    ``KillSwitchSync``) can depend on this Protocol instead of
    concrete classes, enabling easier mocking in tests.

    OMS satisfies this via ``is_active`` property + ``trigger()`` method.
    Engine satisfies this via ``is_active`` property alias + ``halt_engine()``
    (which does not match ``trigger()`` — callers must use the concrete type
    for engine-specific features like per-strategy halt and dead-man switch).
    """

    @property
    def is_active(self) -> bool:
        """True when trading is globally halted."""
        ...


class KillSwitchSource(str, Enum):
    OMS = "oms"
    ENGINE = "engine"
    MANUAL = "manual"


@dataclass(frozen=True, slots=True)
class KillSwitchSyncMessage:
    """Cross-service kill switch state change."""

    source: KillSwitchSource
    triggered: bool  # True = triggered, False = reset
    reason: str
    timestamp: int = field(default_factory=lambda: int(time.time() * 1_000))  # epoch-ms (platform canonical format)
    triggered_by: str = ""
