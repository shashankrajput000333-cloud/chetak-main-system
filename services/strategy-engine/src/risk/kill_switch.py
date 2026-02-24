"""Kill switch and dead man switch for emergency trading halt.

Three levels:
  1. **Strategy halt** -- pause one strategy, cancel its pending orders
  2. **Engine halt** -- dead man switch timeout, emergency square-off
  3. **System halt** -- critical failure, cancel all, attempt square-off

The kill switch is checked inline on every tick evaluation and by the
``RealTimeMonitor`` on every portfolio check.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Coroutine
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class KillSwitchLevel(str, Enum):
    STRATEGY = "strategy"
    ENGINE = "engine"
    SYSTEM = "system"


class KillSwitch:
    """Kill switch with dead man switch (heartbeat monitoring).

    Usage::

        ks = KillSwitch(heartbeat_timeout_sec=120)
        ks.heartbeat()              # call periodically
        if ks.is_dead_man_triggered():
            ks.halt_engine("timeout")
    """

    def __init__(
        self,
        heartbeat_timeout_sec: int = 120,
        squareoff_callback: Callable[[], Coroutine[Any, Any, None]] | None = None,
    ) -> None:
        self.heartbeat_timeout_sec = heartbeat_timeout_sec
        self._last_heartbeat: float = time.monotonic()
        self._halted_strategies: set[str] = set()
        self._engine_halted: bool = False
        self._engine_halt_reason: str = ""
        self._halt_reasons: dict[str, str] = {}  # strategy_id -> reason
        self._squareoff_callback = squareoff_callback
        self._squareoff_task: asyncio.Task[None] | None = None

    # ── Heartbeat ──────────────────────────────────────────────────────

    def heartbeat(self) -> None:
        """Record heartbeat.  Must be called periodically."""
        self._last_heartbeat = time.monotonic()

    def is_dead_man_triggered(self) -> bool:
        """Check if heartbeat timeout has elapsed."""
        return (time.monotonic() - self._last_heartbeat) > self.heartbeat_timeout_sec

    # ── Strategy-level halt ────────────────────────────────────────────

    def halt_strategy(self, strategy_id: str, reason: str) -> None:
        """Halt a specific strategy.  Caller must cancel pending orders."""
        self._halted_strategies.add(strategy_id)
        self._halt_reasons[strategy_id] = reason
        logger.critical(
            "KILL SWITCH [STRATEGY]: %s halted. Reason: %s",
            strategy_id,
            reason,
        )

    def is_strategy_halted(self, strategy_id: str) -> bool:
        return strategy_id in self._halted_strategies

    def resume_strategy(self, strategy_id: str) -> None:
        """Resume a halted strategy (manual action)."""
        self._halted_strategies.discard(strategy_id)
        self._halt_reasons.pop(strategy_id, None)
        logger.info("Strategy %s resumed", strategy_id)

    # ── Engine-level halt ──────────────────────────────────────────────

    def halt_engine(self, reason: str, detail: str = "") -> None:
        """Emergency halt: stop all strategies, square off positions."""
        self._engine_halted = True
        self._engine_halt_reason = reason
        logger.critical("KILL SWITCH [ENGINE]: HALT. Reason: %s %s", reason, detail)

        # Trigger emergency squareoff if callback is registered
        if self._squareoff_callback is not None:
            try:
                loop = asyncio.get_running_loop()
                self._squareoff_task = loop.create_task(
                    self._squareoff_callback(),
                    name="emergency-squareoff",
                )
            except RuntimeError:
                logger.error(
                    "Cannot schedule emergency squareoff -- no running event loop"
                )

    def is_engine_halted(self) -> bool:
        return self._engine_halted

    @property
    def is_active(self) -> bool:
        """Alias for ``is_engine_halted()`` — satisfies ``GlobalHaltProtocol``."""
        return self._engine_halted

    def resume_engine(self) -> None:
        """Resume engine (manual action after investigation)."""
        self._engine_halted = False
        self._engine_halt_reason = ""
        self._last_heartbeat = time.monotonic()
        logger.info("Engine resumed")

    @property
    def halt_reason(self) -> str:
        """Return the reason the engine was halted, or empty string."""
        return self._engine_halt_reason

    def strategy_halt_reason(self, strategy_id: str) -> str:
        """Return halt reason for a specific strategy."""
        return self._halt_reasons.get(strategy_id, "")

    # ── Queries ────────────────────────────────────────────────────────

    @property
    def halted_strategies(self) -> set[str]:
        return self._halted_strategies.copy()

    def get_halt_reason(self, strategy_id: str) -> str | None:
        return self._halt_reasons.get(strategy_id)

    def get_status(self) -> dict:
        return {
            "engine_halted": self._engine_halted,
            "halted_strategies": list(self._halted_strategies),
            "dead_man_triggered": self.is_dead_man_triggered(),
            "seconds_since_heartbeat": time.monotonic() - self._last_heartbeat,
        }
