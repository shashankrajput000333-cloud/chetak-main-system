"""Autonomous adaptive risk manager -- dynamic platform-wide risk limits based on volatility regime.

Q-Logic layer -- zero I/O. Pure state machine over VolatilityRegimeDetector.

State Machine:
  RELAXED --(vol > 12%)--> NORMAL
  NORMAL --(vol > 20%)--> CAUTIOUS
  CAUTIOUS --(vol > 30%)--> DEFENSIVE
  DEFENSIVE --(vol < 25% for 5 days)--> CAUTIOUS
  CAUTIOUS --(vol < 18% for 5 days)--> NORMAL
  NORMAL --(vol < 10% for 5 days)--> RELAXED
  Any --(kill_switch_fired)--> DEFENSIVE (immediate)

Key asymmetry: tightening is immediate; loosening requires 5 consecutive days (hysteresis).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Any

from chetak_config_common.autonomous.detectors import VolatilityRegimeDetector
from chetak_config_common.autonomous.event_bus import LifecycleEvent, LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import TransitionDef, TransitionGuard
from chetak_config_common.clock import now_ms

logger = logging.getLogger(__name__)


class RiskRegime(str, Enum):
    RELAXED = "relaxed"
    NORMAL = "normal"
    CAUTIOUS = "cautious"
    DEFENSIVE = "defensive"


# Ordered severity: higher index = tighter risk controls
_REGIME_ORDER: dict[RiskRegime, int] = {
    RiskRegime.RELAXED: 0,
    RiskRegime.NORMAL: 1,
    RiskRegime.CAUTIOUS: 2,
    RiskRegime.DEFENSIVE: 3,
}

# Mapping from VolatilityRegimeDetector regime names to RiskRegime
_DETECTOR_TO_RISK: dict[str, RiskRegime] = {
    "low_vol": RiskRegime.RELAXED,
    "normal": RiskRegime.NORMAL,
    "high_vol": RiskRegime.CAUTIOUS,
    "crisis": RiskRegime.DEFENSIVE,
}


@dataclass(frozen=True, slots=True)
class RiskMultipliers:
    """Risk multipliers for a given regime."""

    position_size: float
    daily_loss_limit: float
    sector_cap: float
    kelly_fraction: float


_MULTIPLIER_TABLE: dict[RiskRegime, RiskMultipliers] = {
    RiskRegime.RELAXED: RiskMultipliers(
        position_size=1.2,
        daily_loss_limit=1.2,
        sector_cap=0.35,
        kelly_fraction=1.0,
    ),
    RiskRegime.NORMAL: RiskMultipliers(
        position_size=1.0,
        daily_loss_limit=1.0,
        sector_cap=0.30,
        kelly_fraction=1.0,
    ),
    RiskRegime.CAUTIOUS: RiskMultipliers(
        position_size=0.6,
        daily_loss_limit=0.7,
        sector_cap=0.20,
        kelly_fraction=0.7,
    ),
    RiskRegime.DEFENSIVE: RiskMultipliers(
        position_size=0.3,
        daily_loss_limit=0.5,
        sector_cap=0.10,
        kelly_fraction=0.4,
    ),
}


class AdaptiveRiskManager(AutonomousStateMachine[RiskRegime]):
    """Global adaptive risk manager -- adjusts platform-wide risk limits by volatility regime.

    Single instance per engine process.  Wraps VolatilityRegimeDetector and translates
    its regime output into state machine transitions with asymmetric timing:
    - Tightening (higher risk regime): immediate
    - Loosening (lower risk regime): only after detector confirms hysteresis period
    """

    def __init__(
        self,
        *,
        event_bus: LifecycleEventBus | None = None,
        vol_lookback: int = 20,
        hysteresis_days: int = 5,
        vol_thresholds: tuple[float, ...] = (0.12, 0.20, 0.30),
    ) -> None:
        self._vol_detector = VolatilityRegimeDetector(
            lookback=vol_lookback,
            hysteresis_days=hysteresis_days,
            thresholds=(vol_thresholds[0], vol_thresholds[1], vol_thresholds[2]),
        )

        transitions = self._build_transitions()

        super().__init__(
            name="adaptive_risk",
            initial_state=RiskRegime.NORMAL,
            transitions=transitions,
            event_bus=event_bus,
        )

    def _build_transitions(self) -> tuple[TransitionDef[RiskRegime], ...]:
        """Build all possible tightening and loosening transitions.

        Tightening transitions use a guard that checks if the detector regime
        is more severe than the current state.
        Loosening transitions use a guard that checks if the detector has
        confirmed a less severe regime (with hysteresis already satisfied).
        Kill switch transitions use force=True so they bypass guards.
        """
        return (
            # --- Tightening (immediate) ---
            TransitionDef(
                trigger="tighten_to_normal",
                source=RiskRegime.RELAXED,
                dest=RiskRegime.NORMAL,
                guards=(
                    TransitionGuard(
                        "vol_above_relaxed",
                        lambda: _REGIME_ORDER.get(
                            _DETECTOR_TO_RISK.get(self._vol_detector.regime, RiskRegime.NORMAL),
                            1,
                        ) >= _REGIME_ORDER[RiskRegime.NORMAL],
                    ),
                ),
            ),
            TransitionDef(
                trigger="tighten_to_cautious",
                source=(RiskRegime.RELAXED, RiskRegime.NORMAL),
                dest=RiskRegime.CAUTIOUS,
                guards=(
                    TransitionGuard(
                        "vol_above_normal",
                        lambda: _REGIME_ORDER.get(
                            _DETECTOR_TO_RISK.get(self._vol_detector.regime, RiskRegime.NORMAL),
                            1,
                        ) >= _REGIME_ORDER[RiskRegime.CAUTIOUS],
                    ),
                ),
            ),
            TransitionDef(
                trigger="tighten_to_defensive",
                source=(RiskRegime.RELAXED, RiskRegime.NORMAL, RiskRegime.CAUTIOUS),
                dest=RiskRegime.DEFENSIVE,
                guards=(
                    TransitionGuard(
                        "vol_crisis",
                        lambda: _DETECTOR_TO_RISK.get(
                            self._vol_detector.regime, RiskRegime.NORMAL
                        ) == RiskRegime.DEFENSIVE,
                    ),
                ),
            ),
            # --- Loosening (hysteresis -- detector already handles the 5-day check) ---
            TransitionDef(
                trigger="loosen_to_cautious",
                source=RiskRegime.DEFENSIVE,
                dest=RiskRegime.CAUTIOUS,
                guards=(
                    TransitionGuard(
                        "detector_below_defensive",
                        lambda: _REGIME_ORDER.get(
                            _DETECTOR_TO_RISK.get(self._vol_detector.regime, RiskRegime.NORMAL),
                            1,
                        ) <= _REGIME_ORDER[RiskRegime.CAUTIOUS],
                    ),
                ),
            ),
            TransitionDef(
                trigger="loosen_to_normal",
                source=RiskRegime.CAUTIOUS,
                dest=RiskRegime.NORMAL,
                guards=(
                    TransitionGuard(
                        "detector_below_cautious",
                        lambda: _REGIME_ORDER.get(
                            _DETECTOR_TO_RISK.get(self._vol_detector.regime, RiskRegime.NORMAL),
                            1,
                        ) <= _REGIME_ORDER[RiskRegime.NORMAL],
                    ),
                ),
            ),
            TransitionDef(
                trigger="loosen_to_relaxed",
                source=RiskRegime.NORMAL,
                dest=RiskRegime.RELAXED,
                guards=(
                    TransitionGuard(
                        "detector_low_vol",
                        lambda: _DETECTOR_TO_RISK.get(
                            self._vol_detector.regime, RiskRegime.NORMAL
                        ) == RiskRegime.RELAXED,
                    ),
                ),
            ),
            # --- Kill switch emergency (uses force=True, guards are nominal) ---
            TransitionDef(
                trigger="kill_switch_relaxed",
                source=RiskRegime.RELAXED,
                dest=RiskRegime.DEFENSIVE,
                guards=(),
            ),
            TransitionDef(
                trigger="kill_switch_normal",
                source=RiskRegime.NORMAL,
                dest=RiskRegime.DEFENSIVE,
                guards=(),
            ),
            TransitionDef(
                trigger="kill_switch_cautious",
                source=RiskRegime.CAUTIOUS,
                dest=RiskRegime.DEFENSIVE,
                guards=(),
            ),
        )

    # --- Public API -----------------------------------------------------------

    def record_daily_return(self, daily_return: float) -> None:
        """Feed a daily return to the vol detector and evaluate transitions."""
        self._vol_detector.update(daily_return)
        self.evaluate()

    def evaluate(self) -> str:
        """Evaluate transitions based on current vol regime. Returns state name."""
        detected = _DETECTOR_TO_RISK.get(self._vol_detector.regime, RiskRegime.NORMAL)
        detected_order = _REGIME_ORDER[detected]
        current_order = _REGIME_ORDER[self.state]

        if detected_order > current_order:
            # Tightening -- immediate.  Try highest severity first.
            if detected_order >= _REGIME_ORDER[RiskRegime.DEFENSIVE]:
                self.fire("tighten_to_defensive", reason="vol_crisis")
            elif detected_order >= _REGIME_ORDER[RiskRegime.CAUTIOUS]:
                self.fire("tighten_to_cautious", reason="vol_high")
            elif detected_order >= _REGIME_ORDER[RiskRegime.NORMAL]:
                self.fire("tighten_to_normal", reason="vol_above_relaxed")

        elif detected_order < current_order:
            # Loosening -- detector already passed hysteresis.
            if self.state == RiskRegime.DEFENSIVE:
                self.fire("loosen_to_cautious", reason="vol_subsided")
            elif self.state == RiskRegime.CAUTIOUS:
                self.fire("loosen_to_normal", reason="vol_normalized")
            elif self.state == RiskRegime.NORMAL:
                self.fire("loosen_to_relaxed", reason="vol_low")

        return self.state_name

    def on_kill_switch(self, event: LifecycleEvent | None = None) -> None:
        """Emergency: force to DEFENSIVE regardless of current state.

        Can be called directly or as event handler.
        """
        if self.state == RiskRegime.DEFENSIVE:
            return  # Already at maximum protection

        # Use the state-specific kill switch trigger with force=True
        trigger_map = {
            RiskRegime.RELAXED: "kill_switch_relaxed",
            RiskRegime.NORMAL: "kill_switch_normal",
            RiskRegime.CAUTIOUS: "kill_switch_cautious",
        }
        trigger = trigger_map.get(self.state)
        if trigger:
            self.fire(trigger, reason="kill_switch_emergency", force=True)

    @property
    def multipliers(self) -> RiskMultipliers:
        """Current risk multipliers based on state."""
        return _MULTIPLIER_TABLE[self.state]

    @property
    def annualized_vol(self) -> float:
        """Current annualized volatility from detector."""
        return self._vol_detector.annualized_vol

    @property
    def vol_regime(self) -> str:
        """Current volatility regime from detector (may differ from state due to hysteresis)."""
        return self._vol_detector.regime

    def get_multipliers_dict(self) -> dict[str, float | str | int]:
        """JSON-serializable dict of multipliers + metadata for Redis."""
        m = self.multipliers
        return {
            "regime": self.state_name,
            "position_size": m.position_size,
            "daily_loss_limit": m.daily_loss_limit,
            "sector_cap": m.sector_cap,
            "kelly_fraction": m.kelly_fraction,
            "annualized_vol": self.annualized_vol,
            "vol_regime": self.vol_regime,
            "updated_ms": now_ms(),
        }

    # --- Serialization --------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize current state + risk-specific fields."""
        base = super().to_dict()
        m = self.multipliers
        base.update({
            "annualized_vol": self.annualized_vol,
            "vol_regime": self.vol_regime,
            "position_size": m.position_size,
            "daily_loss_limit": m.daily_loss_limit,
            "sector_cap": m.sector_cap,
            "kelly_fraction": m.kelly_fraction,
        })
        return base
