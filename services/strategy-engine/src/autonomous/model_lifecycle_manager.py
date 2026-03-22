"""Autonomous model lifecycle manager -- champion/challenger with auto-demotion.

Q-Logic layer -- zero I/O, zero external deps (except chetak_clock).

State Machine:
  TRAINING --(cv_acceptable)--> SHADOW
  SHADOW --(beats_champion + min_days + min_predictions)--> CHAMPION
  CHAMPION --(psi > 0.3)--> DEMOTED
  CHAMPION --(calibration_mae > 0.1)--> DEMOTED
  CHAMPION --(feature_flip tau < 0.5)--> DEMOTED
  CHAMPION --(accuracy < 45% for N days)--> DEMOTED
  CHAMPION --(3 loss days)--> DEMOTED (immediate)
  DEMOTED --(cooldown_elapsed)--> SHADOW (re-enter for re-evaluation)
  DEMOTED --(demotion_count >= max)--> ARCHIVED
  ARCHIVED --(regime_match + revival_eligible)--> SHADOW (revival)
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from enum import Enum
from typing import Any

from chetak_config_common.autonomous.event_bus import LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import TransitionDef, TransitionGuard, TransitionRecord
from chetak_config_common.clock import now_ms

logger = logging.getLogger(__name__)


class ModelState(str, Enum):
    TRAINING = "training"
    SHADOW = "shadow"
    CHAMPION = "champion"
    DEMOTED = "demoted"
    ARCHIVED = "archived"


@dataclass(frozen=True, slots=True)
class ArchivedModel:
    """Cold storage for demoted models. Regime-tagged for revival."""

    model_type: str
    model_version: str
    archived_at_ms: int
    regime_at_demotion: str
    demotion_count: int
    peak_accuracy: float
    revival_eligible: bool


class ModelLifecycleManager(AutonomousStateMachine[ModelState]):
    """Per-model-type lifecycle manager with champion/challenger promotion,
    auto-demotion on drift/degradation, graveyard archival, and Thompson
    Sampling revival.

    One instance per model_type. Wraps around the existing ModelServer
    (does not replace it -- adds lifecycle state machine on top)."""

    def __init__(
        self,
        model_type: str,
        *,
        event_bus: LifecycleEventBus | None = None,
        min_shadow_days: int = 20,
        min_shadow_predictions: int = 100,
        promotion_accuracy_margin: float = 0.02,
        psi_threshold: float = 0.3,
        calibration_threshold: float = 0.1,
        feature_flip_threshold: float = 0.5,
        accuracy_floor: float = 0.45,
        accuracy_floor_days: int = 10,
        demotion_cooldown_days: int = 5,
        max_demotions_before_archive: int = 2,
    ) -> None:
        self._model_type = model_type

        # Config thresholds
        self._min_shadow_days = min_shadow_days
        self._min_shadow_predictions = min_shadow_predictions
        self._promotion_margin = promotion_accuracy_margin
        self._psi_threshold = psi_threshold
        self._calibration_threshold = calibration_threshold
        self._feature_flip_threshold = feature_flip_threshold
        self._accuracy_floor = accuracy_floor
        self._accuracy_floor_days = accuracy_floor_days
        self._demotion_cooldown_ms = demotion_cooldown_days * 86_400_000
        self._max_demotions = max_demotions_before_archive

        # Shadow tracking
        self._shadow_correct: int = 0
        self._shadow_total: int = 0
        self._shadow_start_ms: int = 0
        self._champion_accuracy: float = 0.0

        # Champion health
        self._psi_value: float = 0.0
        self._calibration_mae: float = 0.0
        self._feature_tau: float = 1.0
        self._accuracy_below_floor_days: int = 0
        self._consecutive_loss_days: int = 0
        self._peak_accuracy: float = 0.0

        # Training gate
        self._cv_acceptable: bool = False

        # Demotion tracking
        self._total_demotions: int = 0
        self._current_regime: str = "unknown"

        # Archive
        self._archived_model: ArchivedModel | None = None

        # Build transitions (closures capture self)
        transitions = self._build_transitions()

        super().__init__(
            name="model_lifecycle",
            initial_state=ModelState.TRAINING,
            transitions=transitions,
            event_bus=event_bus,
        )

    def _build_transitions(self) -> tuple[TransitionDef[ModelState], ...]:
        return (
            TransitionDef(
                trigger="train_complete",
                source=ModelState.TRAINING,
                dest=ModelState.SHADOW,
                guards=(
                    TransitionGuard("cv_acceptable", lambda: self._cv_acceptable),
                ),
            ),
            TransitionDef(
                trigger="promote",
                source=ModelState.SHADOW,
                dest=ModelState.CHAMPION,
                guards=(
                    TransitionGuard("shadow_min_days", lambda: self._shadow_days_elapsed() >= self._min_shadow_days),
                    TransitionGuard("shadow_min_preds", lambda: self._shadow_total >= self._min_shadow_predictions),
                    TransitionGuard("beats_champion", lambda: self._shadow_accuracy_value() > self._champion_accuracy + self._promotion_margin),
                ),
            ),
            TransitionDef(
                trigger="demote_psi",
                source=ModelState.CHAMPION,
                dest=ModelState.DEMOTED,
                guards=(
                    TransitionGuard("psi_above_threshold", lambda: self._psi_value > self._psi_threshold),
                ),
            ),
            TransitionDef(
                trigger="demote_calibration",
                source=ModelState.CHAMPION,
                dest=ModelState.DEMOTED,
                guards=(
                    TransitionGuard("calibration_diverged", lambda: self._calibration_mae > self._calibration_threshold),
                ),
            ),
            TransitionDef(
                trigger="demote_feature_flip",
                source=ModelState.CHAMPION,
                dest=ModelState.DEMOTED,
                guards=(
                    TransitionGuard("feature_flipped", lambda: self._feature_tau < self._feature_flip_threshold),
                ),
            ),
            TransitionDef(
                trigger="demote_accuracy",
                source=ModelState.CHAMPION,
                dest=ModelState.DEMOTED,
                guards=(
                    TransitionGuard("accuracy_below_floor", lambda: self._accuracy_below_floor_days >= self._accuracy_floor_days),
                ),
            ),
            TransitionDef(
                trigger="demote_immediate",
                source=ModelState.CHAMPION,
                dest=ModelState.DEMOTED,
                guards=(
                    TransitionGuard("consecutive_losses", lambda: self._consecutive_loss_days >= 3),
                ),
            ),
            TransitionDef(
                trigger="archive",
                source=ModelState.DEMOTED,
                dest=ModelState.ARCHIVED,
                guards=(
                    TransitionGuard("too_many_demotions", lambda: self._total_demotions >= self._max_demotions),
                ),
            ),
            TransitionDef(
                trigger="recover",
                source=ModelState.DEMOTED,
                dest=ModelState.SHADOW,
                guards=(
                    TransitionGuard("cooldown_elapsed", lambda: self._demotion_cooldown_elapsed()),
                    TransitionGuard("not_archive_bound", lambda: self._total_demotions < self._max_demotions),
                ),
            ),
            TransitionDef(
                trigger="revive",
                source=ModelState.ARCHIVED,
                dest=ModelState.SHADOW,
                guards=(
                    TransitionGuard("revival_eligible", lambda: self._total_demotions < 3),
                ),
            ),
        )

    # --- Public API ---

    @property
    def model_type(self) -> str:
        """Model type this manager tracks."""
        return self._model_type

    @property
    def demotion_count(self) -> int:
        """Total lifetime demotions."""
        return self._total_demotions

    @property
    def shadow_accuracy(self) -> float:
        """Current shadow accuracy (0.0 if no predictions)."""
        return self._shadow_accuracy_value()

    @property
    def shadow_predictions(self) -> int:
        """Number of shadow predictions recorded."""
        return self._shadow_total

    @property
    def shadow_days(self) -> int:
        """Days elapsed in shadow mode."""
        return self._shadow_days_elapsed()

    @property
    def archived_model(self) -> ArchivedModel | None:
        """Return archived model info if in ARCHIVED state."""
        return self._archived_model

    @property
    def consecutive_loss_days(self) -> int:
        """Current consecutive loss days count."""
        return self._consecutive_loss_days

    def record_training_complete(self, cv_score: float, min_cv: float = 0.0) -> None:
        """Called when model training finishes. Transitions TRAINING->SHADOW if cv acceptable."""
        self._cv_acceptable = cv_score >= min_cv
        if self._cv_acceptable:
            self.fire("train_complete", reason=f"cv_score={cv_score:.4f}")

    def record_shadow_result(
        self, predicted: float, actual: float, champion_accuracy: float
    ) -> None:
        """Record shadow prediction outcome. Tracks accuracy for promotion check."""
        self._shadow_total += 1
        # Simple directional accuracy: both positive or both negative
        if (predicted > 0.5 and actual > 0.5) or (predicted <= 0.5 and actual <= 0.5):
            self._shadow_correct += 1
        self._champion_accuracy = champion_accuracy
        # Track peak accuracy
        acc = self._shadow_accuracy_value()
        if acc > self._peak_accuracy:
            self._peak_accuracy = acc

    def record_champion_metrics(
        self,
        *,
        psi: float = 0.0,
        calibration_mae: float = 0.0,
        feature_kendall_tau: float = 1.0,
        daily_accuracy: float = 1.0,
        daily_pnl: float = 0.0,
    ) -> None:
        """Record daily champion health metrics for demotion evaluation."""
        self._psi_value = psi
        self._calibration_mae = calibration_mae
        self._feature_tau = feature_kendall_tau

        # Track accuracy floor violations
        if daily_accuracy < self._accuracy_floor:
            self._accuracy_below_floor_days += 1
        else:
            self._accuracy_below_floor_days = 0

        # Track consecutive loss days
        if daily_pnl < 0:
            self._consecutive_loss_days += 1
        else:
            self._consecutive_loss_days = 0

    def evaluate_daily(self) -> str:
        """Called at EOD. Evaluates all demotion/promotion/archive transitions."""
        state = self.state

        if state == ModelState.SHADOW:
            self.fire("promote", reason="shadow_criteria_met")

        elif state == ModelState.CHAMPION:
            # Try demotion triggers in priority order
            if self._psi_value > self._psi_threshold:
                self.fire("demote_psi", reason=f"psi={self._psi_value:.3f}")
            elif self._calibration_mae > self._calibration_threshold:
                self.fire("demote_calibration", reason=f"calibration_mae={self._calibration_mae:.3f}")
            elif self._feature_tau < self._feature_flip_threshold:
                self.fire("demote_feature_flip", reason=f"feature_tau={self._feature_tau:.3f}")
            elif self._accuracy_below_floor_days >= self._accuracy_floor_days:
                self.fire("demote_accuracy", reason=f"accuracy_below_floor_for={self._accuracy_below_floor_days}_days")
            elif self._consecutive_loss_days >= 3:
                self.fire("demote_immediate", reason=f"consecutive_loss_days={self._consecutive_loss_days}")

        elif state == ModelState.DEMOTED:
            # Check archive first (higher priority)
            if self._total_demotions >= self._max_demotions:
                self.fire("archive", reason=f"demotion_count={self._total_demotions}")
            else:
                self.fire("recover", reason="cooldown_elapsed")

        elif state == ModelState.ARCHIVED:
            pass  # Revival is triggered externally

        return self.state_name

    def get_archived_model(self) -> ArchivedModel | None:
        """Return archived model info if in ARCHIVED state."""
        return self._archived_model

    @staticmethod
    def select_challenger_thompson(
        candidates: list[ArchivedModel],
    ) -> ArchivedModel | None:
        """Thompson Sampling: select challenger from archived models.

        Sample from Beta(peak_accuracy * 100 + 1, (1 - peak_accuracy) * 100 + 1).
        Higher posterior sample = selected. Returns None if no eligible candidates."""
        eligible = [c for c in candidates if c.revival_eligible]
        if not eligible:
            return None

        best_sample = -1.0
        best_candidate: ArchivedModel | None = None

        for candidate in eligible:
            alpha = candidate.peak_accuracy * 100 + 1
            beta = (1 - candidate.peak_accuracy) * 100 + 1
            sample = random.betavariate(alpha, beta)
            if sample > best_sample:
                best_sample = sample
                best_candidate = candidate

        return best_candidate

    # --- State hooks ---

    def on_enter(self, state: ModelState, record: TransitionRecord) -> None:
        """Reset counters on state entry."""
        if state == ModelState.SHADOW:
            self._shadow_correct = 0
            self._shadow_total = 0
            self._shadow_start_ms = now_ms()
            self._champion_accuracy = 0.0
        elif state == ModelState.CHAMPION:
            self._psi_value = 0.0
            self._calibration_mae = 0.0
            self._feature_tau = 1.0
            self._accuracy_below_floor_days = 0
            self._consecutive_loss_days = 0
        elif state == ModelState.DEMOTED:
            self._total_demotions += 1
        elif state == ModelState.ARCHIVED:
            self._archived_model = ArchivedModel(
                model_type=self._model_type,
                model_version=f"v{self._total_demotions}",
                archived_at_ms=now_ms(),
                regime_at_demotion=self._current_regime,
                demotion_count=self._total_demotions,
                peak_accuracy=self._peak_accuracy,
                revival_eligible=self._total_demotions < 3,
            )

    # --- Serialization ---

    def to_dict(self) -> dict[str, Any]:
        """Serialize current state + model-lifecycle-specific fields."""
        base = super().to_dict()
        base.update({
            "model_type": self._model_type,
            "demotion_count": self._total_demotions,
            "shadow_accuracy": self._shadow_accuracy_value(),
            "shadow_predictions": self._shadow_total,
            "shadow_days": self._shadow_days_elapsed(),
            "peak_accuracy": self._peak_accuracy,
            "consecutive_loss_days": self._consecutive_loss_days,
            "psi_value": self._psi_value,
            "calibration_mae": self._calibration_mae,
            "feature_tau": self._feature_tau,
        })
        return base

    # --- Internal helpers ---

    def _shadow_accuracy_value(self) -> float:
        """Compute shadow accuracy."""
        if self._shadow_total == 0:
            return 0.0
        return self._shadow_correct / self._shadow_total

    def _shadow_days_elapsed(self) -> int:
        """Days elapsed since entering shadow."""
        if self._shadow_start_ms == 0:
            return 0
        elapsed_ms = now_ms() - self._shadow_start_ms
        return max(0, elapsed_ms // 86_400_000)

    def _demotion_cooldown_elapsed(self) -> bool:
        """Check if minimum demotion cooldown duration has passed."""
        return self.time_in_current_state_ms >= self._demotion_cooldown_ms

