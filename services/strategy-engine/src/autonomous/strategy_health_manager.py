"""Autonomous strategy health manager — CUSUM/SPRT degradation + lockout escalation.

Q-Logic layer — zero I/O. Pure state machine over statistical detectors.

State Machine:
  ACTIVE ──(cusum_alarm)──→ DEGRADED
  ACTIVE ──(catastrophic_loss)──→ DISABLED (immediate)
  DEGRADED ──(5 days + no recovery)──→ DISABLED
  DEGRADED ──(cusum_reset + positive streak)──→ ACTIVE
  DISABLED ──(cooldown_elapsed + regime_favorable)──→ COOLDOWN
  COOLDOWN ──(cooldown_duration_passed)──→ SHADOW_RECOVERY
  SHADOW_RECOVERY ──(shadow_profitable + min_trades)──→ ACTIVE
"""
from __future__ import annotations

import logging
from collections import deque
from enum import Enum
from typing import Any

from chetak_config_common.autonomous.detectors import CUSUMDetector, SPRTDetector
from chetak_config_common.autonomous.event_bus import LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import TransitionDef, TransitionGuard, TransitionRecord
from chetak_config_common.clock import now_ms

logger = logging.getLogger(__name__)


class StrategyHealthState(str, Enum):
    ACTIVE = "active"
    DEGRADED = "degraded"
    DISABLED = "disabled"
    COOLDOWN = "cooldown"
    SHADOW_RECOVERY = "shadow_recovery"


class StrategyHealthManager(AutonomousStateMachine[StrategyHealthState]):
    """Per-strategy health manager with CUSUM shift detection and lockout escalation.

    One instance per strategy.  Owns its own CUSUM + SPRT detectors and lockout
    counter.  Prevents bleeding capital on broken strategies by disabling them
    and requiring proof of recovery before reactivation.
    """

    def __init__(
        self,
        strategy_id: str,
        *,
        event_bus: LifecycleEventBus | None = None,
        cusum_k: float = 0.5,
        cusum_h: float = 5.0,
        cusum_burnin: int = 30,
        sprt_alpha: float = 0.05,
        sprt_beta: float = 0.10,
        sprt_h0_mean: float = 0.001,
        sprt_h1_mean: float = -0.001,
        sprt_sigma: float = 0.01,
        max_degraded_days: int = 5,
        catastrophic_loss_multiple: float = 3.0,
        recovery_positive_streak: int = 3,
        min_shadow_trades: int = 50,
        min_cooldown_ms: int = 3_600_000,
    ) -> None:
        self._strategy_id = strategy_id

        # Detector config
        self._cusum = CUSUMDetector(k=cusum_k, h=cusum_h, burnin=cusum_burnin)
        self._sprt = SPRTDetector(
            alpha=sprt_alpha,
            beta=sprt_beta,
            h0_mean=sprt_h0_mean,
            h1_mean=sprt_h1_mean,
            sigma=sprt_sigma,
        )

        # Thresholds
        self._max_degraded_days = max_degraded_days
        self._catastrophic_loss_multiple = catastrophic_loss_multiple
        self._recovery_streak = recovery_positive_streak
        self._min_shadow_trades = min_shadow_trades
        self._min_cooldown_ms = min_cooldown_ms

        # Internal counters
        self._days_degraded: int = 0
        self._positive_streak: int = 0
        self._is_catastrophic_loss: bool = False
        self._cusum_recovered: bool = False  # tracks score returning to 0 after alarm
        self._daily_losses: deque[float] = deque(maxlen=100)
        self._shadow_trade_count: int = 0
        self._shadow_pnl: float = 0.0
        self._trades_since_disable: int = 0
        self._manual_reset_granted: bool = False

        # Build transitions (closures capture self)
        transitions = self._build_transitions()

        super().__init__(
            name="strategy_health",
            initial_state=StrategyHealthState.ACTIVE,
            transitions=transitions,
            event_bus=event_bus,
        )

    def _build_transitions(self) -> tuple[TransitionDef[StrategyHealthState], ...]:
        return (
            TransitionDef(
                trigger="degrade",
                source=StrategyHealthState.ACTIVE,
                dest=StrategyHealthState.DEGRADED,
                guards=(
                    TransitionGuard("cusum_alarm", lambda: self._cusum.is_alarmed),
                ),
            ),
            TransitionDef(
                trigger="disable_catastrophic",
                source=StrategyHealthState.ACTIVE,
                dest=StrategyHealthState.DISABLED,
                guards=(
                    TransitionGuard("catastrophic_loss", lambda: self._is_catastrophic_loss),
                ),
            ),
            TransitionDef(
                trigger="disable_catastrophic_from_degraded",
                source=StrategyHealthState.DEGRADED,
                dest=StrategyHealthState.DISABLED,
                guards=(
                    TransitionGuard("catastrophic_loss", lambda: self._is_catastrophic_loss),
                ),
            ),
            TransitionDef(
                trigger="disable_prolonged",
                source=StrategyHealthState.DEGRADED,
                dest=StrategyHealthState.DISABLED,
                guards=(
                    TransitionGuard(
                        "degraded_too_long",
                        lambda: self._days_degraded >= self._max_degraded_days,
                    ),
                    TransitionGuard(
                        "no_recovery_signal",
                        lambda: self._positive_streak < self._recovery_streak,
                    ),
                ),
            ),
            TransitionDef(
                trigger="recover_direct",
                source=StrategyHealthState.DEGRADED,
                dest=StrategyHealthState.ACTIVE,
                guards=(
                    TransitionGuard("cusum_reset", lambda: self._cusum_recovered),
                    TransitionGuard(
                        "positive_streak",
                        lambda: self._positive_streak >= self._recovery_streak,
                    ),
                ),
            ),
            TransitionDef(
                trigger="begin_cooldown",
                source=StrategyHealthState.DISABLED,
                dest=StrategyHealthState.COOLDOWN,
                guards=(
                    TransitionGuard("lockout_allows", lambda: self._lockout_allows_recovery()),
                    TransitionGuard(
                        "not_manual_lockout",
                        lambda: self._compute_lockout_type() != "manual" or self._manual_reset_granted,
                    ),
                ),
            ),
            TransitionDef(
                trigger="enter_shadow",
                source=StrategyHealthState.COOLDOWN,
                dest=StrategyHealthState.SHADOW_RECOVERY,
                guards=(
                    TransitionGuard("cooldown_elapsed", lambda: self._cooldown_elapsed()),
                ),
            ),
            TransitionDef(
                trigger="reactivate",
                source=StrategyHealthState.SHADOW_RECOVERY,
                dest=StrategyHealthState.ACTIVE,
                guards=(
                    TransitionGuard("shadow_profitable", lambda: self._shadow_pnl > 0),
                    TransitionGuard(
                        "shadow_min_trades",
                        lambda: self._shadow_trade_count >= self._min_shadow_trades,
                    ),
                ),
            ),
        )

    # ─── Public API ──────────────────────────────────────────────────────

    @property
    def strategy_id(self) -> str:
        return self._strategy_id

    @property
    def cusum_score(self) -> float:
        return self._cusum.score

    @property
    def sprt_status(self) -> str:
        return self._sprt.decision

    @property
    def disable_count_30d(self) -> int:
        return self._count_recent_disables()

    @property
    def days_in_degraded(self) -> int:
        return self._days_degraded

    @property
    def shadow_trades(self) -> int:
        return self._shadow_trade_count

    @property
    def shadow_pnl(self) -> float:
        return self._shadow_pnl

    def record_daily_return(self, daily_pnl: float) -> None:
        """Record a daily return.  Updates CUSUM/SPRT and evaluates transitions."""
        # Update detectors
        self._cusum.update(daily_pnl)
        self._sprt.update(daily_pnl)

        # Track CUSUM recovery: once alarmed, if score drops back to 0
        # the shift has reversed and we can consider recovery
        if self._cusum.is_alarmed and self._cusum.score == 0.0:
            self._cusum_recovered = True

        # Track positive streak
        if daily_pnl > 0:
            self._positive_streak += 1
        else:
            self._positive_streak = 0

        # Track daily losses for catastrophic detection
        if daily_pnl < 0:
            self._daily_losses.append(abs(daily_pnl))

        # Check for catastrophic loss
        self._is_catastrophic_loss = False
        if daily_pnl < 0 and len(self._daily_losses) >= 2:
            # Compare current loss to average of all prior losses (excluding current)
            prior_losses = list(self._daily_losses)[:-1]
            if prior_losses:
                avg_loss = sum(prior_losses) / len(prior_losses)
                if avg_loss > 0 and abs(daily_pnl) > self._catastrophic_loss_multiple * avg_loss:
                    self._is_catastrophic_loss = True

        # Track days in degraded
        if self.state == StrategyHealthState.DEGRADED:
            self._days_degraded += 1

        # Evaluate all possible transitions
        self.evaluate()

    def record_trade(self, pnl: float) -> None:
        """Record individual trade P&L (for shadow mode tracking)."""
        self._trades_since_disable += 1
        if self.state == StrategyHealthState.SHADOW_RECOVERY:
            self._shadow_trade_count += 1
            self._shadow_pnl += pnl

    def evaluate(self) -> str:
        """Evaluate all possible transitions from current state.  Returns new state name."""
        state = self.state

        if state == StrategyHealthState.ACTIVE:
            # Check catastrophic first (higher priority)
            if self._is_catastrophic_loss:
                self.fire("disable_catastrophic", reason="catastrophic_loss")
            elif self._cusum.is_alarmed:
                self.fire("degrade", reason="cusum_alarm")

        elif state == StrategyHealthState.DEGRADED:
            # Check catastrophic first
            if self._is_catastrophic_loss:
                self.fire("disable_catastrophic_from_degraded", reason="catastrophic_loss_degraded")
            # Then check direct recovery (positive outcome)
            elif self._cusum_recovered and self._positive_streak >= self._recovery_streak:
                self.fire("recover_direct", reason="cusum_reset_positive_streak")
            # Then check prolonged degradation
            elif self._days_degraded >= self._max_degraded_days and self._positive_streak < self._recovery_streak:
                self.fire("disable_prolonged", reason="prolonged_degradation")

        elif state == StrategyHealthState.DISABLED:
            self.fire("begin_cooldown", reason="lockout_satisfied")

        elif state == StrategyHealthState.COOLDOWN:
            self.fire("enter_shadow", reason="cooldown_elapsed")

        elif state == StrategyHealthState.SHADOW_RECOVERY:
            self.fire("reactivate", reason="shadow_recovery_complete")

        return self.state_name

    def get_sizing_multiplier(self) -> float:
        """Returns 1.0 for ACTIVE, 0.5 for DEGRADED, 0.0 for others."""
        if self.state == StrategyHealthState.ACTIVE:
            return 1.0
        if self.state == StrategyHealthState.DEGRADED:
            return 0.5
        return 0.0

    def get_lockout_type(self) -> str:
        """Returns 'none', 'trade_count', 'next_day', or 'manual'."""
        if self.state not in (StrategyHealthState.DISABLED, StrategyHealthState.COOLDOWN):
            return "none"
        return self._compute_lockout_type()

    def acknowledge_manual_reset(self) -> bool:
        """For 3rd+ disable: manual reset to start recovery."""
        if self.state != StrategyHealthState.DISABLED:
            return False
        if self._compute_lockout_type() != "manual":
            return False
        self._manual_reset_granted = True
        logger.info(
            "Manual reset acknowledged for strategy %s (disable count: %d)",
            self._strategy_id,
            self._count_recent_disables(),
        )
        return True

    # ─── State hooks ─────────────────────────────────────────────────────

    def on_enter(self, state: StrategyHealthState, record: TransitionRecord) -> None:
        """Reset counters on state entry."""
        if state == StrategyHealthState.DEGRADED:
            self._days_degraded = 0
            self._cusum_recovered = False
        elif state == StrategyHealthState.DISABLED:
            self._trades_since_disable = 0
            self._manual_reset_granted = False
        elif state == StrategyHealthState.SHADOW_RECOVERY:
            self._shadow_trade_count = 0
            self._shadow_pnl = 0.0
        elif state == StrategyHealthState.ACTIVE:
            # Reset detectors on full recovery
            self._cusum.reset()
            self._sprt.reset()
            self._positive_streak = 0
            self._days_degraded = 0
            self._is_catastrophic_loss = False
            self._cusum_recovered = False
            self._daily_losses.clear()

    # ─── Serialization ───────────────────────────────────────────────────

    def to_dict(self) -> dict[str, Any]:
        """Serialize current state + health-specific fields."""
        base = super().to_dict()
        base.update({
            "strategy_id": self._strategy_id,
            "cusum_score": self._cusum.score,
            "sprt_status": self._sprt.decision,
            "days_in_degraded": self._days_degraded,
            "positive_streak": self._positive_streak,
            "shadow_trades": self._shadow_trade_count,
            "shadow_pnl": self._shadow_pnl,
            "disable_count_30d": self._count_recent_disables(),
            "lockout_type": self._compute_lockout_type() if self.state == StrategyHealthState.DISABLED else "none",
            "sizing_multiplier": self.get_sizing_multiplier(),
        })
        return base

    # ─── Internal helpers ────────────────────────────────────────────────

    def _compute_lockout_type(self) -> str:
        """Count disables in last 30 days from history."""
        recent_disables = self._count_recent_disables()
        if recent_disables >= 3:
            return "manual"
        if recent_disables >= 2:
            return "next_day"
        return "trade_count"

    def _count_recent_disables(self) -> int:
        """Count transitions to disabled in the last 30 days."""
        thirty_days_ms = 30 * 24 * 3600 * 1000
        cutoff = now_ms() - thirty_days_ms
        return sum(
            1 for r in self._history
            if r.to_state == "disabled" and r.timestamp_ms > cutoff
        )

    def _lockout_allows_recovery(self) -> bool:
        """Check if the lockout condition is satisfied for recovery."""
        lockout = self._compute_lockout_type()
        if lockout == "manual":
            return self._manual_reset_granted
        if lockout == "next_day":
            # For next_day lockout, require at least min_cooldown_ms elapsed
            return self.time_in_current_state_ms >= self._min_cooldown_ms
        # trade_count lockout: need 20 trades on other strategies
        return self._trades_since_disable >= 20

    def _cooldown_elapsed(self) -> bool:
        """Check if minimum cooldown duration has passed."""
        return self.time_in_current_state_ms >= self._min_cooldown_ms
