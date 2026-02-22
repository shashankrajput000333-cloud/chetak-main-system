"""Global kill switch for emergency trading halt.

The kill switch is a safety mechanism that:
1. Immediately rejects all new order submissions
2. Cancels all open orders across all brokers
3. Persists state to Redis so it survives restarts
4. Can be triggered via API endpoint or risk breach

This module is pure Logic layer -- no direct infrastructure imports.
Redis persistence is injected via callbacks.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)

__all__ = ["KillSwitch", "KillSwitchState", "KillSwitchEvent"]


class KillSwitchState(str, Enum):
    ARMED = "armed"          # Normal operation, switch is ready
    TRIGGERED = "triggered"  # Kill switch active, all trading halted
    DISARMED = "disarmed"    # Manually disarmed, no auto-trigger


@dataclass
class KillSwitchEvent:
    """Immutable record of a kill switch state change."""
    state: KillSwitchState
    triggered_by: str  # "api:username", "risk:breach_type", "system:startup"
    reason: str
    timestamp_ms: int = field(default_factory=lambda: int(time.time() * 1000))
    cancelled_orders: int = 0


class KillSwitch:
    """Global trading kill switch.

    Thread-safe via single-writer pattern (only the main event loop mutates state).

    Args:
        on_state_change: Optional callback ``(state, triggered_by, reason)``
            invoked on every trigger/reset.  The adapter layer uses this to
            broadcast state changes to other services via Redis pub/sub.
    """

    def __init__(
        self,
        on_state_change: Callable[[KillSwitchState, str, str], None] | None = None,
    ) -> None:
        self._state: KillSwitchState = KillSwitchState.ARMED
        self._history: list[KillSwitchEvent] = []
        self._triggered_by: str = ""
        self._triggered_at_ms: int = 0
        self._reason: str = ""
        self._on_state_change = on_state_change

    @property
    def is_active(self) -> bool:
        """True when kill switch is triggered and all trading is halted."""
        return self._state == KillSwitchState.TRIGGERED

    @property
    def state(self) -> KillSwitchState:
        return self._state

    @property
    def triggered_by(self) -> str:
        return self._triggered_by

    @property
    def triggered_at_ms(self) -> int:
        return self._triggered_at_ms

    @property
    def reason(self) -> str:
        return self._reason

    @property
    def history(self) -> list[KillSwitchEvent]:
        return list(self._history)

    def trigger(self, triggered_by: str, reason: str, cancelled_orders: int = 0) -> KillSwitchEvent:
        """Activate the kill switch. All new orders will be rejected.

        Args:
            triggered_by: Who triggered it (e.g. "api:admin", "risk:daily_loss_limit").
            reason: Human-readable reason.
            cancelled_orders: Number of orders cancelled during activation.

        Returns:
            The event record.
        """
        event = KillSwitchEvent(
            state=KillSwitchState.TRIGGERED,
            triggered_by=triggered_by,
            reason=reason,
            cancelled_orders=cancelled_orders,
        )
        self._state = KillSwitchState.TRIGGERED
        self._triggered_by = triggered_by
        self._triggered_at_ms = event.timestamp_ms
        self._reason = reason
        self._history.append(event)
        logger.critical(
            "KILL SWITCH TRIGGERED by=%s reason=%s cancelled=%d",
            triggered_by, reason, cancelled_orders,
        )
        if self._on_state_change:
            self._on_state_change(self._state, triggered_by, reason)
        return event

    def reset(self, reset_by: str, reason: str = "manual reset") -> KillSwitchEvent:
        """Deactivate the kill switch and resume normal trading.

        Args:
            reset_by: Who reset it (e.g. "api:admin").
            reason: Human-readable reason.

        Returns:
            The event record.
        """
        event = KillSwitchEvent(
            state=KillSwitchState.ARMED,
            triggered_by=reset_by,
            reason=reason,
        )
        self._state = KillSwitchState.ARMED
        self._triggered_by = ""
        self._triggered_at_ms = 0
        self._reason = ""
        self._history.append(event)
        logger.warning("KILL SWITCH RESET by=%s reason=%s", reset_by, reason)
        if self._on_state_change:
            self._on_state_change(self._state, reset_by, reason)
        return event

    def check_order_allowed(self) -> tuple[bool, str]:
        """Check if a new order is allowed.

        Returns:
            (allowed, reason) -- if not allowed, reason explains why.
        """
        if self._state == KillSwitchState.TRIGGERED:
            return False, f"Kill switch active: {self._reason} (by {self._triggered_by})"
        return True, ""
