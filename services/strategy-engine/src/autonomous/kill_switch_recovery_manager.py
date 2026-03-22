"""Autonomous kill switch recovery manager -- graduated recovery after kill switch events.

Q-Logic layer -- zero I/O. Pure state machine over recovery phases.

State Machine:
  IDLE --(kill_switch_fires)--> TRIGGERED
  TRIGGERED --(immediate)--> LOCKOUT
  LOCKOUT --(lockout_elapsed + errors_cleared)--> VERIFYING
  VERIFYING --(regime_ok + vol_normalized)--> RAMPING
  RAMPING --(all_phases_complete)--> RECOVERED
  RECOVERED --(immediate)--> IDLE
  Any recovery state --(re-trigger)--> TRIGGERED (safety absolute)

Lockout escalation (30-day window):
  1 trigger  -> trade_count (wait N trades)
  2 triggers -> next_day (time-based)
  3+ triggers -> manual (operator acknowledgement required)

Capital ramp (4 phases):
  Phase 1: 25%  | Phase 2: 50%  | Phase 3: 75%  | Phase 4: 100%
"""
from __future__ import annotations

import logging
from enum import Enum
from typing import Any

from chetak_config_common.autonomous.event_bus import LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import TransitionDef, TransitionGuard, TransitionRecord
from chetak_config_common.clock import now_ms

logger = logging.getLogger(__name__)


class RecoveryState(str, Enum):
    IDLE = "idle"
    TRIGGERED = "triggered"
    LOCKOUT = "lockout"
    VERIFYING = "verifying"
    RAMPING = "ramping"
    RECOVERED = "recovered"


_RAMP_MULTIPLIERS: tuple[float, ...] = (0.25, 0.50, 0.75, 1.0)


class KillSwitchRecoveryManager(AutonomousStateMachine[RecoveryState]):
    """Global kill switch recovery manager -- graduated recovery with lockout escalation.

    Single instance per engine process.  Wraps AROUND the existing KillSwitch --
    does NOT replace it.  Adds recovery state machine with lockout escalation
    and capital ramping after kill switch events.
    """

    def __init__(
        self,
        *,
        event_bus: LifecycleEventBus | None = None,
        trade_count_lockout: int = 20,
        vol_normalization_factor: float = 1.5,
        ramp_phases: int = 4,
        ramp_trades_per_phase: int = 10,
    ) -> None:
        # Config
        self._trade_count_lockout = trade_count_lockout
        self._vol_normalization_factor = vol_normalization_factor
        self._ramp_phases = ramp_phases
        self._ramp_trades_per_phase = ramp_trades_per_phase

        # Internal state
        self._pre_trigger_vol: float = 0.0
        self._current_vol: float = 0.0
        self._trigger_regime: str = ""
        self._current_regime: str = ""
        self._trades_since_trigger: int = 0
        self._ramp_phase: int = 0
        self._ramp_trades: int = 0
        self._manual_reset_granted: bool = False

        transitions = self._build_transitions()

        super().__init__(
            name="kill_switch_recovery",
            initial_state=RecoveryState.IDLE,
            transitions=transitions,
            event_bus=event_bus,
        )

    def _build_transitions(self) -> tuple[TransitionDef[RecoveryState], ...]:
        return (
            TransitionDef(
                trigger="trigger",
                source=RecoveryState.IDLE,
                dest=RecoveryState.TRIGGERED,
                guards=(),
            ),
            TransitionDef(
                trigger="begin_lockout",
                source=RecoveryState.TRIGGERED,
                dest=RecoveryState.LOCKOUT,
                guards=(),
            ),
            TransitionDef(
                trigger="begin_verify",
                source=RecoveryState.LOCKOUT,
                dest=RecoveryState.VERIFYING,
                guards=(
                    TransitionGuard("lockout_elapsed", lambda: self._lockout_elapsed()),
                    TransitionGuard("not_manual_blocked", lambda: self._not_manual_blocked()),
                ),
            ),
            TransitionDef(
                trigger="begin_ramp",
                source=RecoveryState.VERIFYING,
                dest=RecoveryState.RAMPING,
                guards=(
                    TransitionGuard("regime_ok", lambda: self._regime_ok()),
                    TransitionGuard("vol_normalized", lambda: self._vol_normalized()),
                ),
            ),
            TransitionDef(
                trigger="complete_ramp",
                source=RecoveryState.RAMPING,
                dest=RecoveryState.RECOVERED,
                guards=(
                    TransitionGuard("all_phases_complete", lambda: self._ramp_phase > self._ramp_phases),
                ),
            ),
            TransitionDef(
                trigger="complete",
                source=RecoveryState.RECOVERED,
                dest=RecoveryState.IDLE,
                guards=(),
            ),
            # Re-trigger from any recovery state
            TransitionDef(
                trigger="retrigger",
                source=(
                    RecoveryState.LOCKOUT,
                    RecoveryState.VERIFYING,
                    RecoveryState.RAMPING,
                    RecoveryState.RECOVERED,
                ),
                dest=RecoveryState.TRIGGERED,
                guards=(),
            ),
        )

    # --- Public API -----------------------------------------------------------

    def on_kill_switch_triggered(self, reason: str = "") -> None:
        """Called when kill switch fires.  IDLE -> TRIGGERED -> LOCKOUT.

        If already in a recovery state, re-triggers (any -> TRIGGERED -> LOCKOUT).
        Records pre-trigger volatility and regime for recovery verification.
        """
        # Snapshot pre-trigger conditions
        self._pre_trigger_vol = self._current_vol
        self._trigger_regime = self._current_regime

        if self.state == RecoveryState.IDLE:
            self.fire("trigger", reason=reason, force=True)
        else:
            # Re-trigger from any recovery state
            self.fire("retrigger", reason=reason, force=True)

        # Immediately advance to LOCKOUT
        self.fire("begin_lockout", reason="immediate_lockout", force=True)

    def record_trade(self) -> None:
        """Record a trade (for trade-count lockout and ramp phase tracking)."""
        self._trades_since_trigger += 1

        if self.state == RecoveryState.RAMPING:
            self._ramp_trades += 1
            # Check if current phase is complete
            if self._ramp_trades >= self._ramp_trades_per_phase:
                self._ramp_phase += 1
                self._ramp_trades = 0

    def record_vol(self, current_vol: float) -> None:
        """Record current volatility (for vol normalization check)."""
        self._current_vol = current_vol

    def set_regime(self, current_regime: str) -> None:
        """Set current regime (for regime-conditional recovery)."""
        self._current_regime = current_regime

    def evaluate(self) -> str:
        """Evaluate transitions.  Returns current state name."""
        state = self.state

        if state == RecoveryState.LOCKOUT:
            self.fire("begin_verify", reason="lockout_satisfied")

        elif state == RecoveryState.VERIFYING:
            self.fire("begin_ramp", reason="verification_passed")

        elif state == RecoveryState.RAMPING:
            self.fire("complete_ramp", reason="ramp_complete")

        # Chain: RECOVERED -> IDLE is always immediate
        if self.state == RecoveryState.RECOVERED:
            self.fire("complete", reason="recovery_complete", force=True)

        return self.state_name

    def acknowledge_manual_reset(self) -> bool:
        """For 3rd+ trigger: manual reset to start recovery.  Returns success."""
        if self.state != RecoveryState.LOCKOUT:
            return False
        if self._compute_lockout_type() != "manual":
            return False
        self._manual_reset_granted = True
        logger.info(
            "Manual reset acknowledged for kill switch recovery (trigger count: %d)",
            self.trigger_count_30d,
        )
        return True

    def get_capital_multiplier(self) -> float:
        """Returns capital fraction based on state.

        IDLE/RECOVERED: 1.0
        RAMPING: 0.25/0.50/0.75/1.0 per phase
        All others: 0.0
        """
        if self.state in (RecoveryState.IDLE, RecoveryState.RECOVERED):
            return 1.0
        if self.state == RecoveryState.RAMPING:
            idx = min(self._ramp_phase - 1, len(_RAMP_MULTIPLIERS) - 1)
            return _RAMP_MULTIPLIERS[max(0, idx)]
        return 0.0

    # --- Properties -----------------------------------------------------------

    @property
    def trigger_count_30d(self) -> int:
        """Count triggers in the last 30 days."""
        return self._count_recent_triggers()

    @property
    def lockout_type(self) -> str:
        """Current lockout type: trade_count | next_day | manual."""
        return self._compute_lockout_type()

    @property
    def ramp_phase(self) -> int:
        """Current ramp phase (0 = not ramping, 1-4 during ramp)."""
        return self._ramp_phase

    @property
    def trades_since_trigger(self) -> int:
        """Trades recorded since last trigger."""
        return self._trades_since_trigger

    @property
    def pre_trigger_vol(self) -> float:
        """Volatility at the time of the last trigger."""
        return self._pre_trigger_vol

    @property
    def trigger_regime(self) -> str:
        """Regime at the time of the last trigger."""
        return self._trigger_regime

    # --- State hooks ----------------------------------------------------------

    def on_enter(self, state: RecoveryState, record: TransitionRecord) -> None:
        """Reset counters on state entry."""
        if state == RecoveryState.LOCKOUT:
            self._trades_since_trigger = 0
            self._ramp_phase = 0
            self._ramp_trades = 0
            self._manual_reset_granted = False
        elif state == RecoveryState.RAMPING:
            self._ramp_phase = 1
            self._ramp_trades = 0
        elif state == RecoveryState.IDLE:
            self._ramp_phase = 0
            self._ramp_trades = 0
            self._trades_since_trigger = 0
            self._manual_reset_granted = False

    # --- Serialization --------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize current state + recovery-specific fields."""
        base = super().to_dict()
        base.update({
            "trigger_count_30d": self.trigger_count_30d,
            "lockout_type": self._compute_lockout_type(),
            "ramp_phase": self._ramp_phase,
            "trades_since_trigger": self._trades_since_trigger,
            "pre_trigger_vol": self._pre_trigger_vol,
            "trigger_regime": self._trigger_regime,
            "current_vol": self._current_vol,
            "current_regime": self._current_regime,
            "capital_multiplier": self.get_capital_multiplier(),
        })
        return base

    # --- Internal helpers ------------------------------------------------------

    def _compute_lockout_type(self) -> str:
        """Count triggers in last 30 days from history."""
        recent_triggers = self._count_recent_triggers()
        if recent_triggers >= 3:
            return "manual"
        if recent_triggers >= 2:
            return "next_day"
        return "trade_count"

    def _count_recent_triggers(self) -> int:
        """Count transitions to triggered in the last 30 days."""
        thirty_days_ms = 30 * 24 * 3600 * 1000
        cutoff = now_ms() - thirty_days_ms
        return sum(
            1 for r in self._history
            if r.to_state == "triggered" and r.timestamp_ms > cutoff
        )

    def _lockout_elapsed(self) -> bool:
        """Check if the lockout condition is satisfied for recovery."""
        lockout = self._compute_lockout_type()
        if lockout == "manual":
            return self._manual_reset_granted and self._trades_since_trigger >= self._trade_count_lockout
        if lockout == "next_day":
            # For next_day lockout, require time elapsed (use time_in_current_state_ms)
            return self.time_in_current_state_ms >= 24 * 3600 * 1000
        # trade_count lockout: need N trades
        return self._trades_since_trigger >= self._trade_count_lockout

    def _not_manual_blocked(self) -> bool:
        """Check if not blocked by manual lockout requirement."""
        if self._compute_lockout_type() == "manual":
            return self._manual_reset_granted
        return True

    def _regime_ok(self) -> bool:
        """Check if regime has changed from trigger regime."""
        return self._current_regime != self._trigger_regime

    def _vol_normalized(self) -> bool:
        """Check if volatility has normalized below threshold."""
        if self._pre_trigger_vol <= 0:
            return True
        return self._current_vol < self._pre_trigger_vol * self._vol_normalization_factor
