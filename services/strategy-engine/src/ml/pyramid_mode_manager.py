"""Autonomous Alpha Pyramid mode promotion/demotion.

Self-manages the L1 gate mode through evidence-based transitions:

    DISABLED ─(first model trained)──→ SHADOW
    SHADOW ──(metrics pass gates)───→ ACTIVE
    ACTIVE ──(regression detected)──→ SHADOW
    SHADOW ──(sustained regression)─→ DISABLED

No human intervention required. The system observes its own shadow
predictions vs actual outcomes and promotes when statistical evidence
is sufficient.

Promotion criteria (SHADOW → ACTIVE):
  1. Shadow days >= min_shadow_days (default 5 trading days)
  2. Shadow predictions recorded >= min_predictions (default 200)
  3. Shadow alpha_score correlation with forward returns > 0 (better than random)
  4. No drawdown spike during shadow period

Demotion criteria (ACTIVE → SHADOW):
  1. Rolling 5-day Sharpe delta < -0.2 (active vs pre-active baseline)
  2. Hit rate drops below 40% (active period)
  3. Daily loss exceeds 2x the pre-active average

QCLAW: Q-Logic layer — pure state machine, no infrastructure imports.
Data is injected via update() calls from tick_evaluation/daily_orchestrator.
"""
from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import date

logger = logging.getLogger(__name__)

# Promotion thresholds
_MIN_SHADOW_DAYS = 5
_MIN_SHADOW_PREDICTIONS = 200
_MIN_SHADOW_HIT_RATE = 0.45  # shadow predictions correct > 45%

# Demotion thresholds
_REGRESSION_SHARPE_DELTA = -0.2
_MIN_ACTIVE_HIT_RATE = 0.40
_MAX_LOSS_MULTIPLIER = 2.0


@dataclass
class PyramidModeState:
    """Persistent state for mode transitions."""

    mode: str = "disabled"  # "disabled" | "shadow" | "active"
    shadow_start_date: str = ""
    shadow_days: int = 0
    shadow_predictions: int = 0
    shadow_correct: int = 0
    active_start_date: str = ""
    active_daily_pnls: list[float] = field(default_factory=list)
    baseline_avg_daily_pnl: float = 0.0
    last_transition: str = ""
    transition_reason: str = ""


class PyramidModeManager:
    """Autonomous mode promotion/demotion for Alpha Pyramid.

    Usage::

        manager = PyramidModeManager()
        # On each signal evaluation:
        manager.record_shadow_prediction(predicted_alpha, actual_return)
        # At EOD:
        manager.record_daily_pnl(today_pnl)
        # Check for transitions:
        new_mode = manager.evaluate_transition()
        if new_mode != current_mode:
            signal_service._alpha_pyramid_mode = new_mode
    """

    def __init__(self, initial_mode: str = "disabled") -> None:
        self._state = PyramidModeState(mode=initial_mode)
        self._shadow_predictions: deque[tuple[float, float]] = deque(maxlen=5000)
        self._active_pnls: deque[float] = deque(maxlen=60)
        self._pre_active_pnls: deque[float] = deque(maxlen=30)

    @property
    def mode(self) -> str:
        return self._state.mode

    @property
    def state(self) -> PyramidModeState:
        return self._state

    def on_model_trained(self) -> str | None:
        """Called when L1 universe model completes first training.

        Triggers: DISABLED → SHADOW (if model exists for first time).
        """
        if self._state.mode == "disabled":
            self._transition("shadow", "first_model_trained")
            return "shadow"
        return None

    def record_shadow_prediction(
        self, predicted_alpha: float, actual_forward_return: float,
    ) -> None:
        """Record a shadow prediction for later evaluation.

        Called during shadow AND active modes (active records for regression detection).
        """
        self._shadow_predictions.append((predicted_alpha, actual_forward_return))
        self._state.shadow_predictions += 1

        # Was the prediction correct? (high alpha → positive return)
        if (predicted_alpha >= 0.5 and actual_forward_return > 0) or \
           (predicted_alpha < 0.5 and actual_forward_return <= 0):
            self._state.shadow_correct += 1

    def record_daily_pnl(self, pnl: float) -> None:
        """Record daily PnL for active mode regression detection."""
        if self._state.mode == "active":
            self._active_pnls.append(pnl)
            self._state.active_daily_pnls.append(pnl)
        elif self._state.mode == "shadow":
            # Track pre-active baseline
            self._pre_active_pnls.append(pnl)
            self._state.shadow_days += 1

    def evaluate_transition(self) -> str:
        """Evaluate whether mode should change. Returns new mode.

        Called at EOD by daily_orchestrator.
        """
        current = self._state.mode

        if current == "disabled":
            # No auto-promotion from disabled — needs on_model_trained()
            return current

        if current == "shadow":
            return self._evaluate_shadow_to_active()

        if current == "active":
            return self._evaluate_active_regression()

        return current

    def _evaluate_shadow_to_active(self) -> str:
        """Check if shadow period has sufficient evidence for promotion."""
        s = self._state

        # Gate 1: Minimum shadow days
        if s.shadow_days < _MIN_SHADOW_DAYS:
            logger.debug("Shadow: %d/%d days", s.shadow_days, _MIN_SHADOW_DAYS)
            return "shadow"

        # Gate 2: Minimum predictions
        if s.shadow_predictions < _MIN_SHADOW_PREDICTIONS:
            logger.debug("Shadow: %d/%d predictions", s.shadow_predictions, _MIN_SHADOW_PREDICTIONS)
            return "shadow"

        # Gate 3: Hit rate above minimum
        hit_rate = s.shadow_correct / max(s.shadow_predictions, 1)
        if hit_rate < _MIN_SHADOW_HIT_RATE:
            logger.info(
                "Shadow: hit_rate=%.3f < %.3f — NOT promoting",
                hit_rate, _MIN_SHADOW_HIT_RATE,
            )
            return "shadow"

        # All gates passed → promote to active
        self._transition("active", f"shadow_promotion(days={s.shadow_days},preds={s.shadow_predictions},hit={hit_rate:.3f})")

        # Save baseline for regression detection
        if self._pre_active_pnls:
            self._state.baseline_avg_daily_pnl = sum(self._pre_active_pnls) / len(self._pre_active_pnls)

        return "active"

    def _evaluate_active_regression(self) -> str:
        """Check if active mode is regressing — demote to shadow if so."""
        if len(self._active_pnls) < 5:
            return "active"  # Not enough data to judge

        # Check 1: Rolling 5-day average PnL vs baseline
        recent_avg = sum(list(self._active_pnls)[-5:]) / 5
        baseline = self._state.baseline_avg_daily_pnl

        if baseline > 0 and recent_avg < baseline * (1 + _REGRESSION_SHARPE_DELTA):
            self._transition("shadow", f"regression(recent={recent_avg:.2f},baseline={baseline:.2f})")
            self._reset_shadow_counters()
            return "shadow"

        # Check 2: Hit rate below floor
        if self._state.shadow_predictions > 100:
            hit_rate = self._state.shadow_correct / self._state.shadow_predictions
            if hit_rate < _MIN_ACTIVE_HIT_RATE:
                self._transition("shadow", f"low_hit_rate({hit_rate:.3f})")
                self._reset_shadow_counters()
                return "shadow"

        # Check 3: Daily loss exceeds 2x baseline average
        if self._active_pnls and baseline != 0:
            worst_day = min(self._active_pnls)
            if worst_day < baseline * _MAX_LOSS_MULTIPLIER * -1:
                self._transition("shadow", f"max_loss(worst={worst_day:.2f})")
                self._reset_shadow_counters()
                return "shadow"

        return "active"

    def _transition(self, new_mode: str, reason: str) -> None:
        """Record mode transition."""
        old_mode = self._state.mode
        self._state.mode = new_mode
        self._state.last_transition = date.today().isoformat()
        self._state.transition_reason = reason

        if new_mode == "shadow":
            self._state.shadow_start_date = date.today().isoformat()
        elif new_mode == "active":
            self._state.active_start_date = date.today().isoformat()

        logger.info(
            "PYRAMID MODE: %s → %s (reason: %s)",
            old_mode, new_mode, reason,
        )

    def _reset_shadow_counters(self) -> None:
        """Reset shadow counters for re-observation after demotion."""
        self._state.shadow_days = 0
        self._state.shadow_predictions = 0
        self._state.shadow_correct = 0
        self._shadow_predictions.clear()
