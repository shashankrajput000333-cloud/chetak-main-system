"""Autonomous universe rotation manager -- weekly symbol universe evaluation and rotation.

Q-Logic layer -- zero I/O. Pure state machine + filter pipeline.
Data comes in via SymbolMetrics, decisions go out via RotationResult.

State Machine:
  STABLE --(start_eval)--> EVALUATING
  EVALUATING --(changes_found)--> ROTATING
  EVALUATING --(no_changes)--> STABLE
  ROTATING --(applied)--> COOLDOWN
  COOLDOWN --(cooldown_elapsed)--> STABLE
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from enum import Enum
from typing import Any

from chetak_config_common.autonomous.event_bus import LifecycleEventBus
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.transition import TransitionDef, TransitionGuard
from chetak_config_common.clock import now_ms

logger = logging.getLogger(__name__)


class UniverseState(str, Enum):
    STABLE = "stable"
    EVALUATING = "evaluating"
    ROTATING = "rotating"
    COOLDOWN = "cooldown"


@dataclass(frozen=True, slots=True)
class SymbolMetrics:
    """Per-symbol data for universe evaluation. Passed in externally."""

    symbol: str
    avg_daily_volume_inr: float
    avg_spread_pct: float
    return_20d: float
    sector: str
    information_coefficient: float
    weeks_flagged: int = 0


@dataclass(frozen=True, slots=True)
class RotationResult:
    """Result of universe evaluation."""

    symbols_to_add: tuple[str, ...]
    symbols_to_remove: tuple[str, ...]
    symbols_to_reduce: tuple[str, ...]
    symbols_watch_only: tuple[str, ...]
    unchanged: tuple[str, ...]
    reason_map: dict[str, str]


class UniverseRotationManager(AutonomousStateMachine[UniverseState]):
    """Weekly symbol universe evaluator and rotator.

    Single global instance. Evaluates symbol universe weekly.
    Pure Q-Logic -- the filtering pipeline itself has no I/O
    (data is passed in via SymbolMetrics).

    6-step filter pipeline:
      1. Liquidity (volume with hysteresis)
      2. Spread (bid-ask with hysteresis)
      3. Momentum (rank-based percentile)
      4. Sector cap (max %% of universe per sector)
      5. Alpha decay (IC below threshold)
      6. Universe cap (max total symbols)

    Graduated removal:
      Week 1 (weeks_flagged=0): reduce allocation by 50%%
      Week 2 (weeks_flagged=1): watch only (10%%)
      Week 3+ (weeks_flagged>=2): full removal
    """

    def __init__(
        self,
        *,
        event_bus: LifecycleEventBus | None = None,
        min_volume_inr: float = 10_00_00_000,
        min_volume_remove: float = 5_00_00_000,
        max_spread_pct: float = 0.10,
        max_spread_remove: float = 0.15,
        momentum_add_percentile: float = 0.50,
        momentum_remove_percentile: float = 0.30,
        sector_cap_pct: float = 0.35,
        max_universe_size: int = 50,
        ic_remove_percentile: float = 0.05,
        ic_remove_days: int = 20,
        cooldown_weeks: int = 1,
    ) -> None:
        self._min_volume_inr = min_volume_inr
        self._min_volume_remove = min_volume_remove
        self._max_spread_pct = max_spread_pct
        self._max_spread_remove = max_spread_remove
        self._momentum_add_pct = momentum_add_percentile
        self._momentum_remove_pct = momentum_remove_percentile
        self._sector_cap_pct = sector_cap_pct
        self._max_universe_size = max_universe_size
        self._ic_remove_pct = ic_remove_percentile
        self._ic_remove_days = ic_remove_days
        self._cooldown_weeks = cooldown_weeks
        self._last_result: RotationResult | None = None
        self._rotation_count: int = 0

        # Internal flags for transition guards
        self._has_changes: bool = False
        self._no_changes: bool = False

        transitions = self._build_transitions()
        super().__init__(
            name="universe_rotation",
            initial_state=UniverseState.STABLE,
            transitions=transitions,
            event_bus=event_bus,
        )

    def _build_transitions(self) -> tuple[TransitionDef[UniverseState], ...]:
        return (
            TransitionDef(
                trigger="start_evaluation",
                source=UniverseState.STABLE,
                dest=UniverseState.EVALUATING,
                guards=(),
            ),
            TransitionDef(
                trigger="changes_found",
                source=UniverseState.EVALUATING,
                dest=UniverseState.ROTATING,
                guards=(
                    TransitionGuard("has_changes", lambda: self._has_changes),
                ),
            ),
            TransitionDef(
                trigger="no_changes",
                source=UniverseState.EVALUATING,
                dest=UniverseState.STABLE,
                guards=(
                    TransitionGuard("no_changes", lambda: self._no_changes),
                ),
            ),
            TransitionDef(
                trigger="applied",
                source=UniverseState.ROTATING,
                dest=UniverseState.COOLDOWN,
                guards=(),
            ),
            TransitionDef(
                trigger="cooldown_elapsed",
                source=UniverseState.COOLDOWN,
                dest=UniverseState.STABLE,
                guards=(),
            ),
        )

    # --- Public API ---

    def start_evaluation(self) -> None:
        """Begin weekly evaluation. STABLE -> EVALUATING."""
        self._has_changes = False
        self._no_changes = False
        self.fire("start_evaluation", reason="weekly_evaluation")

    def evaluate(
        self,
        current_universe: set[str],
        candidates: list[SymbolMetrics],
    ) -> RotationResult:
        """Run 6-step filter pipeline. EVALUATING -> ROTATING or STABLE.

        Returns RotationResult with add/remove/reduce/watch decisions.
        Pure function on the input data -- no I/O.
        """
        result = self._run_filters(current_universe, candidates)
        self._last_result = result

        has_changes = (
            len(result.symbols_to_add) > 0
            or len(result.symbols_to_remove) > 0
            or len(result.symbols_to_reduce) > 0
            or len(result.symbols_watch_only) > 0
        )

        if has_changes:
            self._has_changes = True
            self._no_changes = False
            self.fire("changes_found", reason="rotation_needed")
        else:
            self._has_changes = False
            self._no_changes = True
            self.fire("no_changes", reason="universe_stable")

        return result

    def apply_rotation(self) -> None:
        """Mark rotation as applied. ROTATING -> COOLDOWN."""
        self._rotation_count += 1
        self.fire("applied", reason="rotation_applied")

    def complete_cooldown(self) -> None:
        """End cooldown period. COOLDOWN -> STABLE."""
        self.fire("cooldown_elapsed", reason="cooldown_complete")

    @property
    def last_result(self) -> RotationResult | None:
        return self._last_result

    @property
    def weeks_since_rotation(self) -> int:
        return self._rotation_count

    # --- Filter Pipeline ---

    def _run_filters(
        self,
        current_universe: set[str],
        candidates: list[SymbolMetrics],
    ) -> RotationResult:
        to_add: set[str] = set()
        to_remove: set[str] = set()
        to_reduce: set[str] = set()
        to_watch: set[str] = set()
        reasons: dict[str, str] = {}

        by_symbol = {c.symbol: c for c in candidates}

        # Step 1: Liquidity filter
        self._filter_liquidity(
            current_universe, candidates, to_add, to_remove, to_reduce, to_watch, reasons,
        )

        # Step 2: Spread filter
        self._filter_spread(
            current_universe, candidates, to_add, to_remove, to_reduce, to_watch, reasons,
        )

        # Step 3: Momentum filter (rank-based)
        self._filter_momentum(current_universe, candidates, to_add, to_remove, reasons)

        # Step 4: Sector cap (only applies to symbols not already in graduated removal)
        effective_universe = (current_universe | to_add) - to_remove - to_reduce - to_watch
        self._filter_sector_cap(effective_universe, by_symbol, to_remove, reasons)

        # Step 5: Alpha decay (IC below threshold)
        self._filter_alpha_decay(
            current_universe, by_symbol, to_remove, to_reduce, to_watch, reasons,
        )

        # Step 6: Universe cap
        effective_universe = (current_universe | to_add) - to_remove
        self._filter_universe_cap(effective_universe, to_add, to_remove, by_symbol, reasons)

        unchanged = current_universe - to_remove - to_reduce - to_watch
        return RotationResult(
            symbols_to_add=tuple(sorted(to_add - current_universe)),
            symbols_to_remove=tuple(sorted(to_remove)),
            symbols_to_reduce=tuple(sorted(to_reduce - to_remove)),
            symbols_watch_only=tuple(sorted(to_watch - to_remove)),
            unchanged=tuple(sorted(unchanged)),
            reason_map=reasons,
        )

    def _filter_liquidity(
        self,
        current: set[str],
        candidates: list[SymbolMetrics],
        to_add: set[str],
        to_remove: set[str],
        to_reduce: set[str],
        to_watch: set[str],
        reasons: dict[str, str],
    ) -> None:
        for m in candidates:
            if m.symbol not in current and m.avg_daily_volume_inr >= self._min_volume_inr:
                to_add.add(m.symbol)
                reasons.setdefault(m.symbol, "liquidity_add")
            if m.symbol in current and m.avg_daily_volume_inr < self._min_volume_remove:
                if m.weeks_flagged >= 2:
                    to_remove.add(m.symbol)
                    reasons[m.symbol] = "liquidity_remove"
                elif m.weeks_flagged >= 1:
                    to_watch.add(m.symbol)
                    reasons[m.symbol] = "liquidity_watch"
                else:
                    to_reduce.add(m.symbol)
                    reasons[m.symbol] = "liquidity_reduce"

    def _filter_spread(
        self,
        current: set[str],
        candidates: list[SymbolMetrics],
        to_add: set[str],
        to_remove: set[str],
        to_reduce: set[str],
        to_watch: set[str],
        reasons: dict[str, str],
    ) -> None:
        for m in candidates:
            if m.symbol in to_add and m.avg_spread_pct > self._max_spread_pct:
                to_add.discard(m.symbol)
                if m.symbol in reasons and reasons[m.symbol] == "liquidity_add":
                    del reasons[m.symbol]
            if m.symbol in current and m.avg_spread_pct > self._max_spread_remove:
                if m.weeks_flagged >= 2:
                    to_remove.add(m.symbol)
                    reasons[m.symbol] = "spread_remove"
                elif m.weeks_flagged >= 1:
                    to_watch.add(m.symbol)
                    reasons.setdefault(m.symbol, "spread_watch")
                else:
                    to_reduce.add(m.symbol)
                    reasons.setdefault(m.symbol, "spread_reduce")

    def _filter_momentum(
        self,
        current: set[str],
        candidates: list[SymbolMetrics],
        to_add: set[str],
        to_remove: set[str],
        reasons: dict[str, str],
    ) -> None:
        if not candidates:
            return
        sorted_by_return = sorted(candidates, key=lambda m: m.return_20d)
        n = len(sorted_by_return)

        add_rank = int(n * self._momentum_add_pct)
        remove_rank = int(n * self._momentum_remove_pct)

        add_threshold = sorted_by_return[add_rank].return_20d if add_rank < n else float("inf")
        remove_threshold = sorted_by_return[remove_rank].return_20d if remove_rank < n else float("-inf")

        for m in candidates:
            if m.symbol in to_add and m.return_20d < add_threshold:
                to_add.discard(m.symbol)
                if m.symbol in reasons and reasons[m.symbol] == "liquidity_add":
                    del reasons[m.symbol]
            if (
                m.symbol in current
                and m.symbol not in to_remove
                and m.return_20d <= remove_threshold
                and m.weeks_flagged >= 2
            ):
                to_remove.add(m.symbol)
                reasons.setdefault(m.symbol, "momentum_remove")

    def _filter_sector_cap(
        self,
        effective_universe: set[str],
        by_symbol: dict[str, SymbolMetrics],
        to_remove: set[str],
        reasons: dict[str, str],
    ) -> None:
        if not effective_universe:
            return

        sector_counts: dict[str, list[str]] = defaultdict(list)
        for sym in effective_universe:
            if sym in by_symbol:
                sector_counts[by_symbol[sym].sector].append(sym)

        universe_size = len(effective_universe)
        max_per_sector = max(1, int(universe_size * self._sector_cap_pct))

        for sector, symbols in sector_counts.items():
            if len(symbols) > max_per_sector:
                ranked = sorted(
                    symbols,
                    key=lambda s: by_symbol[s].return_20d if s in by_symbol else 0.0,
                )
                excess = len(symbols) - max_per_sector
                for sym in ranked[:excess]:
                    to_remove.add(sym)
                    reasons[sym] = "sector_cap"

    def _filter_alpha_decay(
        self,
        current: set[str],
        by_symbol: dict[str, SymbolMetrics],
        to_remove: set[str],
        to_reduce: set[str],
        to_watch: set[str],
        reasons: dict[str, str],
    ) -> None:
        if not by_symbol:
            return

        ic_values = sorted(m.information_coefficient for m in by_symbol.values())
        if not ic_values:
            return
        n = len(ic_values)
        threshold_idx = max(0, int(n * self._ic_remove_pct))
        ic_threshold = ic_values[threshold_idx] if threshold_idx < n else 0.0

        for sym in current:
            if sym in by_symbol and sym not in to_remove:
                m = by_symbol[sym]
                if m.information_coefficient <= ic_threshold and m.weeks_flagged >= 2:
                    to_remove.add(sym)
                    reasons[sym] = "alpha_decay"

    def _filter_universe_cap(
        self,
        effective_universe: set[str],
        to_add: set[str],
        to_remove: set[str],
        by_symbol: dict[str, SymbolMetrics],
        reasons: dict[str, str],
    ) -> None:
        projected_size = len(effective_universe)
        if projected_size <= self._max_universe_size:
            return

        def _blended_score(sym: str) -> float:
            if sym not in by_symbol:
                return 0.0
            m = by_symbol[sym]
            vol_norm = min(m.avg_daily_volume_inr / self._min_volume_inr, 2.0) * 0.1
            return m.return_20d * 0.4 + m.information_coefficient * 0.4 + vol_norm * 0.2

        all_syms = sorted(effective_universe, key=_blended_score)
        excess = projected_size - self._max_universe_size

        for sym in all_syms[:excess]:
            if sym in to_add:
                to_add.discard(sym)
            else:
                to_remove.add(sym)
            reasons[sym] = "universe_cap"

    # --- Serialization ---

    def to_dict(self) -> dict[str, Any]:
        """Serialize current state + rotation-specific fields."""
        base = super().to_dict()
        base.update({
            "rotation_count": self._rotation_count,
            "last_result_adds": len(self._last_result.symbols_to_add) if self._last_result else 0,
            "last_result_removes": len(self._last_result.symbols_to_remove) if self._last_result else 0,
            "updated_ms": now_ms(),
        })
        return base
