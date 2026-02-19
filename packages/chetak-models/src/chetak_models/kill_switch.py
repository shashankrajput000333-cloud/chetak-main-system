"""Cross-service kill switch sync message.

Serialized over Redis pub/sub channel ``killswitch:state`` for
bidirectional OMS <-> Engine kill switch coordination.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import time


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
    timestamp: float = field(default_factory=time.time)
    triggered_by: str = ""
