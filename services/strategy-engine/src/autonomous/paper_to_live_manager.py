"""Paper-to-live promotion manager — 3-gate graduated promotion pipeline.

Q-Logic layer — zero I/O.  Pure state machine stub for future implementation.

State Machine (designed, not yet active):
  PAPER ──(min_trades + sharpe_ok)──→ SHADOW_LIVE
  SHADOW_LIVE ──(tracking_error_low + risk_ok)──→ GRADUATED
  GRADUATED ──(ops_checklist_passed)──→ LIVE
  {any} ──(degradation_detected)──→ PAPER (demotion)
"""
from __future__ import annotations

import logging
from enum import Enum
from typing import Any

from chetak_config_common.autonomous.event_bus import LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import TransitionDef

logger = logging.getLogger(__name__)


class PaperToLiveState(str, Enum):
    PAPER = "paper"
    SHADOW_LIVE = "shadow_live"
    GRADUATED = "graduated"
    LIVE = "live"


class PaperToLiveManager(AutonomousStateMachine[PaperToLiveState]):
    """Graduated promotion from paper trading to live trading.

    Stub implementation — always stays in PAPER state.
    Full implementation will add gates for Sharpe, tracking error,
    max drawdown, and operational checklist.
    """

    def __init__(
        self,
        strategy_id: str,
        event_bus: LifecycleEventBus | None = None,
    ) -> None:
        transitions = (
            TransitionDef(
                trigger="promote_shadow",
                source=PaperToLiveState.PAPER,
                dest=PaperToLiveState.SHADOW_LIVE,
            ),
            TransitionDef(
                trigger="promote_graduated",
                source=PaperToLiveState.SHADOW_LIVE,
                dest=PaperToLiveState.GRADUATED,
            ),
            TransitionDef(
                trigger="promote_live",
                source=PaperToLiveState.GRADUATED,
                dest=PaperToLiveState.LIVE,
            ),
            TransitionDef(
                trigger="demote",
                source=(
                    PaperToLiveState.SHADOW_LIVE,
                    PaperToLiveState.GRADUATED,
                    PaperToLiveState.LIVE,
                ),
                dest=PaperToLiveState.PAPER,
            ),
        )
        super().__init__(
            name=f"paper_to_live:{strategy_id}",
            initial_state=PaperToLiveState.PAPER,
            transitions=transitions,
            event_bus=event_bus,
        )
        self._strategy_id = strategy_id

    def evaluate(self) -> str:
        """Evaluate promotion gates.  Stub: always returns current state."""
        return self.state_name

    def to_dict(self) -> dict[str, Any]:
        base = super().to_dict()
        base["strategy_id"] = self._strategy_id
        return base
