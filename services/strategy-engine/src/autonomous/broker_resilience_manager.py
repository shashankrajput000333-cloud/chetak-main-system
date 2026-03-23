"""Broker resilience manager — connection health + failover orchestration.

Q-Logic layer — zero I/O.  Protocol + state enum stub for future implementation.

State Machine (designed, not yet active):
  HEALTHY ──(errors_exceeding_threshold)──→ DEGRADED
  DEGRADED ──(recovery_confirmed)──→ HEALTHY
  DEGRADED ──(timeout_exceeded)──→ FAILOVER
  FAILOVER ──(failover_complete)──→ RECOVERY
  RECOVERY ──(health_check_passed)──→ HEALTHY
"""
from __future__ import annotations

import logging
from enum import Enum
from typing import Any, Protocol, runtime_checkable

from chetak_config_common.autonomous.event_bus import LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import TransitionDef

logger = logging.getLogger(__name__)


class BrokerResilienceState(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILOVER = "failover"
    RECOVERY = "recovery"


@runtime_checkable
class BrokerFailoverStrategy(Protocol):
    """Protocol for broker failover strategies.

    Implementations must define how to select an alternative broker
    when the primary becomes unhealthy.
    """

    def select_fallback(self, primary: str, available: list[str]) -> str | None:
        """Select a fallback broker from available options.

        Returns broker name or None if no suitable fallback exists.
        """
        ...

    def can_failover(self, primary: str) -> bool:
        """Check if failover is possible for the given primary broker."""
        ...


class BrokerResilienceManager(AutonomousStateMachine[BrokerResilienceState]):
    """Monitors broker connection health and orchestrates failover.

    Stub implementation — always stays in HEALTHY state.
    Full implementation will add health checks, error rate tracking,
    failover orchestration, and recovery verification.
    """

    def __init__(
        self,
        broker_name: str,
        event_bus: LifecycleEventBus | None = None,
    ) -> None:
        transitions = (
            TransitionDef(
                trigger="degrade",
                source=BrokerResilienceState.HEALTHY,
                dest=BrokerResilienceState.DEGRADED,
            ),
            TransitionDef(
                trigger="recover",
                source=BrokerResilienceState.DEGRADED,
                dest=BrokerResilienceState.HEALTHY,
            ),
            TransitionDef(
                trigger="failover",
                source=BrokerResilienceState.DEGRADED,
                dest=BrokerResilienceState.FAILOVER,
            ),
            TransitionDef(
                trigger="failover_complete",
                source=BrokerResilienceState.FAILOVER,
                dest=BrokerResilienceState.RECOVERY,
            ),
            TransitionDef(
                trigger="health_check_passed",
                source=BrokerResilienceState.RECOVERY,
                dest=BrokerResilienceState.HEALTHY,
            ),
        )
        super().__init__(
            name=f"broker_resilience:{broker_name}",
            initial_state=BrokerResilienceState.HEALTHY,
            transitions=transitions,
            event_bus=event_bus,
        )
        self._broker_name = broker_name

    def evaluate(self) -> str:
        """Evaluate broker health.  Stub: always returns current state."""
        return self.state_name

    def to_dict(self) -> dict[str, Any]:
        base = super().to_dict()
        base["broker_name"] = self._broker_name
        return base
