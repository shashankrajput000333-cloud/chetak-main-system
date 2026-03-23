"""Paper-to-live promotion manager -- 3-gate graduated promotion pipeline.

Q-Logic layer -- zero I/O.  Pure state machine with configurable gate
thresholds.

State Machine:
  PAPER       --(min_trades >= 50 AND sharpe > 0.5)--> SHADOW_LIVE
  SHADOW_LIVE --(parity_drift < 30% AND sharpe > 0.5 AND days >= 10)--> GRADUATED
  GRADUATED   --(user_pin_confirmed)--> LIVE
  {any}       --(degradation_detected)--> PAPER  (demotion)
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

    Three gates control each transition:

    1. PAPER -> SHADOW_LIVE: strategy must demonstrate statistical edge
       (``min_trades`` completed with ``sharpe > min_sharpe``).
    2. SHADOW_LIVE -> GRADUATED: shadow execution must track paper closely
       (``parity_drift < max_parity_drift``, Sharpe still above threshold,
       minimum 10 days in shadow).
    3. GRADUATED -> LIVE: manual confirmation gate requiring explicit
       user PIN/confirmation (``user_confirmed=True`` in metrics).

    Demotion back to PAPER is available from any promoted state via
    ``demote(reason=...)``.

    All thresholds are configurable via constructor kwargs.
    """

    def __init__(
        self,
        strategy_id: str,
        event_bus: LifecycleEventBus | None = None,
        *,
        min_trades: int = 50,
        min_sharpe: float = 0.5,
        max_parity_drift: float = 30.0,
        min_shadow_days: int = 10,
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
        self._min_trades = min_trades
        self._min_sharpe = min_sharpe
        self._max_parity_drift = max_parity_drift
        self._min_shadow_days = min_shadow_days

    def evaluate(self, metrics: dict[str, Any] | None = None) -> str:
        """Evaluate promotion gates for the current state.

        Args:
            metrics: Dictionary of strategy performance metrics.
                PAPER gate keys: ``total_trades``, ``sharpe_ratio``
                SHADOW_LIVE gate keys: ``parity_drift_pct``, ``sharpe_ratio``,
                    ``days_in_state``
                GRADUATED gate keys: ``user_confirmed``

        Returns:
            The (possibly new) state name after evaluation.
        """
        if metrics is None:
            metrics = {}

        current = self.state

        if current == PaperToLiveState.PAPER:
            trades = metrics.get("total_trades", 0)
            sharpe = metrics.get("sharpe_ratio", 0.0)
            if trades >= self._min_trades and sharpe > self._min_sharpe:
                self.fire(
                    "promote_shadow",
                    reason=f"trades={trades} sharpe={sharpe:.3f}",
                    metrics={
                        "total_trades": float(trades),
                        "sharpe_ratio": sharpe,
                    },
                )

        elif current == PaperToLiveState.SHADOW_LIVE:
            parity = metrics.get("parity_drift_pct", 100.0)
            sharpe = metrics.get("sharpe_ratio", 0.0)
            days = metrics.get("days_in_state", 0)
            if (
                parity < self._max_parity_drift
                and sharpe > self._min_sharpe
                and days >= self._min_shadow_days
            ):
                self.fire(
                    "promote_graduated",
                    reason=f"parity={parity:.1f}% sharpe={sharpe:.3f} days={days}",
                    metrics={
                        "parity_drift_pct": parity,
                        "sharpe_ratio": sharpe,
                        "days_in_state": float(days),
                    },
                )

        elif current == PaperToLiveState.GRADUATED:
            if metrics.get("user_confirmed", False):
                self.fire(
                    "promote_live",
                    reason="user confirmed promotion to live",
                    actor="user",
                )

        # LIVE state: no automatic transitions (demotion is explicit)

        return self.state_name

    def demote(self, *, reason: str = "") -> str:
        """Demote strategy back to PAPER from any promoted state.

        Args:
            reason: Human-readable demotion reason for audit trail.

        Returns:
            The new state name (always "paper" on success).
        """
        record = self.fire("demote", reason=reason)
        if record is None:
            logger.warning(
                "Demotion failed for %s (current state: %s)",
                self._strategy_id,
                self.state_name,
            )
        return self.state_name

    def to_dict(self) -> dict[str, Any]:
        base = super().to_dict()
        base["strategy_id"] = self._strategy_id
        base["thresholds"] = {
            "min_trades": self._min_trades,
            "min_sharpe": self._min_sharpe,
            "max_parity_drift": self._max_parity_drift,
            "min_shadow_days": self._min_shadow_days,
        }
        return base
