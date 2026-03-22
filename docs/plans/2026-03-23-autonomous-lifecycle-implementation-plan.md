# Autonomous Lifecycle Management — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build 7 autonomous lifecycle managers with a shared state machine base, statistical detectors, cross-manager event bus, API endpoints, and frontend visibility.

**Architecture:** Independent managers extending `AutonomousStateMachine[S]` in `chetak-config-common`, wired via in-process `LifecycleEventBus` in strategy-engine, with Redis bridge to OMS and DB audit trail. TDD throughout — tests first, implementation second.

**Tech Stack:** Python 3.12+, pytest, dataclasses, enums, asyncio, Redis (aioredis), asyncpg, FastAPI, React/TypeScript

**Design doc:** `docs/plans/2026-03-23-autonomous-lifecycle-design.md`

---

## Phase 1: Core Infrastructure (chetak-config-common) — ~65 tests

> Foundation classes that all 7 managers depend on. Must be solid before any manager work.

### Task 1: TransitionDef, TransitionGuard, TransitionRecord

**Files:**
- Create: `packages/chetak-config-common/src/chetak_config_common/autonomous/__init__.py`
- Create: `packages/chetak-config-common/src/chetak_config_common/autonomous/transition.py`
- Test: `packages/chetak-config-common/tests/test_transition.py`

**Step 1: Write failing tests**

```python
"""Tests for autonomous transition types."""
from __future__ import annotations

import pytest
from enum import Enum

from chetak_config_common.autonomous.transition import (
    TransitionDef,
    TransitionGuard,
    TransitionRecord,
)


class Color(str, Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"


class TestTransitionGuard:
    def test_guard_creation(self) -> None:
        guard = TransitionGuard(
            name="always_true",
            check=lambda: True,
            description="Always passes",
        )
        assert guard.name == "always_true"
        assert guard.check() is True

    def test_guard_is_frozen(self) -> None:
        guard = TransitionGuard(name="x", check=lambda: True)
        with pytest.raises(AttributeError):
            guard.name = "y"  # type: ignore[misc]


class TestTransitionDef:
    def test_single_source(self) -> None:
        td = TransitionDef(trigger="go", source=Color.RED, dest=Color.GREEN)
        assert td.trigger == "go"
        assert td.source == Color.RED
        assert td.dest == Color.GREEN
        assert td.guards == ()

    def test_tuple_source(self) -> None:
        td = TransitionDef(trigger="go", source=(Color.RED, Color.BLUE), dest=Color.GREEN)
        assert Color.RED in td.source
        assert Color.BLUE in td.source

    def test_with_guards(self) -> None:
        g = TransitionGuard(name="ok", check=lambda: True)
        td = TransitionDef(trigger="go", source=Color.RED, dest=Color.GREEN, guards=(g,))
        assert len(td.guards) == 1

    def test_is_frozen(self) -> None:
        td = TransitionDef(trigger="go", source=Color.RED, dest=Color.GREEN)
        with pytest.raises(AttributeError):
            td.trigger = "stop"  # type: ignore[misc]


class TestTransitionRecord:
    def test_creation(self) -> None:
        rec = TransitionRecord(
            from_state="red",
            to_state="green",
            trigger="go",
            timestamp_ms=1000,
            reason="test",
            actor="autonomous:test",
            guards_evaluated=("g1", "g2"),
            guards_passed=("g1", "g2"),
            metrics_snapshot={"sharpe": 1.5},
            manager="test_manager",
        )
        assert rec.from_state == "red"
        assert rec.to_state == "green"
        assert rec.metrics_snapshot["sharpe"] == 1.5

    def test_is_frozen(self) -> None:
        rec = TransitionRecord(
            from_state="a", to_state="b", trigger="t",
            timestamp_ms=0, reason="", actor="",
            guards_evaluated=(), guards_passed=(),
            metrics_snapshot={}, manager="m",
        )
        with pytest.raises(AttributeError):
            rec.from_state = "c"  # type: ignore[misc]

    def test_to_dict(self) -> None:
        rec = TransitionRecord(
            from_state="a", to_state="b", trigger="t",
            timestamp_ms=1000, reason="r", actor="a",
            guards_evaluated=("g1",), guards_passed=("g1",),
            metrics_snapshot={"x": 1.0}, manager="m",
        )
        d = rec.to_dict()
        assert d["from_state"] == "a"
        assert d["to_state"] == "b"
        assert isinstance(d, dict)
```

**Step 2: Run tests — expect FAIL (module not found)**

```bash
cd packages/chetak-config-common && pytest tests/test_transition.py -v
```

**Step 3: Implement transition.py**

```python
"""Autonomous lifecycle transition types.

Q-Logic layer — zero I/O, zero external deps.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Generic, TypeVar

S = TypeVar("S", bound=Enum)


@dataclass(frozen=True, slots=True)
class TransitionGuard:
    """Named predicate that must return True for transition to fire."""

    name: str
    check: Callable[..., bool]
    description: str = ""


@dataclass(frozen=True, slots=True)
class TransitionDef(Generic[S]):
    """Declarative transition definition."""

    trigger: str
    source: Any  # S | tuple[S, ...]
    dest: S
    guards: tuple[TransitionGuard, ...] = ()
    priority: int = 0


@dataclass(frozen=True, slots=True)
class TransitionRecord:
    """Immutable audit record of a state transition."""

    from_state: str
    to_state: str
    trigger: str
    timestamp_ms: int
    reason: str
    actor: str
    guards_evaluated: tuple[str, ...]
    guards_passed: tuple[str, ...]
    metrics_snapshot: dict[str, float]
    manager: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_state": self.from_state,
            "to_state": self.to_state,
            "trigger": self.trigger,
            "timestamp_ms": self.timestamp_ms,
            "reason": self.reason,
            "actor": self.actor,
            "guards_evaluated": list(self.guards_evaluated),
            "guards_passed": list(self.guards_passed),
            "metrics_snapshot": dict(self.metrics_snapshot),
            "manager": self.manager,
        }
```

**Step 4: Create `__init__.py`**

```python
"""Autonomous lifecycle management infrastructure."""
from __future__ import annotations

from chetak_config_common.autonomous.transition import (
    TransitionDef,
    TransitionGuard,
    TransitionRecord,
)

__all__ = ["TransitionDef", "TransitionGuard", "TransitionRecord"]
```

**Step 5: Run tests — expect PASS**

```bash
cd packages/chetak-config-common && pytest tests/test_transition.py -v
```

**Step 6: Commit**

```bash
git add packages/chetak-config-common/src/chetak_config_common/autonomous/ packages/chetak-config-common/tests/test_transition.py
git commit -m "feat: autonomous transition types — TransitionDef, TransitionGuard, TransitionRecord"
```

---

### Task 2: LifecycleEventBus

**Files:**
- Create: `packages/chetak-config-common/src/chetak_config_common/autonomous/event_bus.py`
- Test: `packages/chetak-config-common/tests/test_event_bus.py`
- Modify: `packages/chetak-config-common/src/chetak_config_common/autonomous/__init__.py`

**Step 1: Write failing tests**

```python
"""Tests for LifecycleEventBus — in-process cross-manager coordination."""
from __future__ import annotations

import pytest

from chetak_config_common.autonomous.event_bus import LifecycleEvent, LifecycleEventBus


class TestLifecycleEvent:
    def test_creation(self) -> None:
        event = LifecycleEvent(
            source_manager="risk",
            event_type="risk_limits_tightened",
            from_state="normal",
            to_state="cautious",
            timestamp_ms=1000,
        )
        assert event.source_manager == "risk"
        assert event.event_type == "risk_limits_tightened"
        assert event.metadata == {}

    def test_with_metadata(self) -> None:
        event = LifecycleEvent(
            source_manager="risk",
            event_type="test",
            from_state="a",
            to_state="b",
            timestamp_ms=0,
            metadata={"regime": "crisis"},
        )
        assert event.metadata["regime"] == "crisis"


class TestEventBusSubscription:
    def test_subscribe_and_emit(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("test_event", received.append)
        event = LifecycleEvent(
            source_manager="m", event_type="test_event",
            from_state="a", to_state="b", timestamp_ms=0,
        )
        bus.emit(event)
        assert len(received) == 1
        assert received[0] is event

    def test_no_cross_contamination(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("type_a", received.append)
        event = LifecycleEvent(
            source_manager="m", event_type="type_b",
            from_state="a", to_state="b", timestamp_ms=0,
        )
        bus.emit(event)
        assert len(received) == 0

    def test_wildcard_subscription(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("*", received.append)
        for etype in ["a", "b", "c"]:
            bus.emit(LifecycleEvent(
                source_manager="m", event_type=etype,
                from_state="x", to_state="y", timestamp_ms=0,
            ))
        assert len(received) == 3

    def test_multiple_handlers(self) -> None:
        bus = LifecycleEventBus()
        r1: list[LifecycleEvent] = []
        r2: list[LifecycleEvent] = []
        bus.subscribe("ev", r1.append)
        bus.subscribe("ev", r2.append)
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="ev",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
        assert len(r1) == 1
        assert len(r2) == 1

    def test_unsubscribe(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        bus.subscribe("ev", received.append)
        bus.unsubscribe("ev", received.append)
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="ev",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
        assert len(received) == 0


class TestEventBusErrorIsolation:
    def test_handler_exception_does_not_propagate(self) -> None:
        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []

        def bad_handler(event: LifecycleEvent) -> None:
            raise RuntimeError("boom")

        bus.subscribe("ev", bad_handler)
        bus.subscribe("ev", received.append)  # Should still fire
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="ev",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
        assert len(received) == 1  # Second handler still called

    def test_emit_with_no_subscribers(self) -> None:
        bus = LifecycleEventBus()
        # Should not raise
        bus.emit(LifecycleEvent(
            source_manager="m", event_type="nobody_listens",
            from_state="a", to_state="b", timestamp_ms=0,
        ))
```

**Step 2: Run — expect FAIL**

```bash
cd packages/chetak-config-common && pytest tests/test_event_bus.py -v
```

**Step 3: Implement event_bus.py**

```python
"""In-process lifecycle event bus for cross-manager coordination.

Synchronous dispatch within the strategy-engine process.
NOT Redis pub/sub. Exceptions in handlers are logged, not propagated.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LifecycleEvent:
    """Cross-manager coordination event."""

    source_manager: str
    event_type: str
    from_state: str
    to_state: str
    timestamp_ms: int
    metadata: dict[str, Any] = field(default_factory=dict)


LifecycleHandler = Callable[[LifecycleEvent], None]


class LifecycleEventBus:
    """In-process synchronous pub/sub for cross-manager coordination."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[LifecycleHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: LifecycleHandler) -> None:
        """Register handler for event type. '*' matches all."""
        self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: LifecycleHandler) -> None:
        """Remove handler."""
        handlers = self._handlers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)

    def emit(self, event: LifecycleEvent) -> None:
        """Synchronously dispatch to all matching handlers."""
        for handler in self._handlers.get(event.event_type, []):
            try:
                handler(event)
            except Exception:
                logger.warning(
                    "Event handler error for %s", event.event_type, exc_info=True
                )
        for handler in self._handlers.get("*", []):
            try:
                handler(event)
            except Exception:
                logger.warning(
                    "Wildcard handler error for %s", event.event_type, exc_info=True
                )
```

**Step 4: Update `__init__.py` with new exports**

**Step 5: Run — expect PASS**

```bash
cd packages/chetak-config-common && pytest tests/test_event_bus.py -v
```

**Step 6: Commit**

```bash
git add packages/chetak-config-common/
git commit -m "feat: LifecycleEventBus — in-process cross-manager coordination"
```

---

### Task 3: AutonomousStateMachine[S] Base Class

**Files:**
- Create: `packages/chetak-config-common/src/chetak_config_common/autonomous/state_machine.py`
- Test: `packages/chetak-config-common/tests/test_state_machine.py`
- Modify: `packages/chetak-config-common/src/chetak_config_common/autonomous/__init__.py`

**Step 1: Write failing tests (~25 tests)**

Test classes covering:
- `TestStateMachineInit` — initial state, name, empty history
- `TestStateMachineTransitions` — fire() valid/invalid, guard evaluation, guard failure returns None
- `TestStateMachineTupleSource` — transitions with multiple valid source states
- `TestStateMachineGuards` — all guards must pass, short-circuit on failure
- `TestStateMachineHistory` — records appended, ring buffer max_history honored
- `TestStateMachineHooks` — on_enter/on_exit called in correct order
- `TestStateMachineEventBus` — events emitted on transition
- `TestStateMachineMayFire` — may_fire returns (bool, failed_guards)
- `TestStateMachineForce` — force=True skips guards
- `TestStateMachineSerialization` — to_dict/from_dict roundtrip
- `TestStateMachineTimeInState` — time_in_current_state_ms computed correctly
- `TestStateMachineActor` — actor field recorded in TransitionRecord

**Step 2: Run — expect FAIL**

```bash
cd packages/chetak-config-common && pytest tests/test_state_machine.py -v
```

**Step 3: Implement state_machine.py**

Key implementation details:
- Uses `chetak_config_common.clock.now_ms()` for timestamps
- `fire()` finds matching TransitionDef by trigger + source state
- Evaluates guards left-to-right, short-circuits on first failure
- Calls `on_exit()` → state update → `on_enter()` → emit event
- History is `collections.deque(maxlen=max_history)`
- `to_dict()` serializes state name (string) + last N history records
- `from_dict()` looks up enum member by value to restore state

**Step 4: Run — expect PASS**

```bash
cd packages/chetak-config-common && pytest tests/test_state_machine.py -v
```

**Step 5: Run full config-common suite to check no regressions**

```bash
cd packages/chetak-config-common && pytest tests/ -v
```

Expected: All existing tests pass + ~25 new tests pass.

**Step 6: Commit**

```bash
git add packages/chetak-config-common/
git commit -m "feat: AutonomousStateMachine[S] — generic base with guards, history, hooks, event emission"
```

---

### Task 4: CUSUMDetector

**Files:**
- Create: `packages/chetak-config-common/src/chetak_config_common/autonomous/detectors.py`
- Test: `packages/chetak-config-common/tests/test_detectors.py`

**Step 1: Write failing tests (~10 tests)**

Test classes:
- `TestCUSUMBasic` — initialization, score starts at 0
- `TestCUSUMAlarm` — persistent negative returns trigger alarm
- `TestCUSUMNormalReturns` — normal returns don't trigger alarm
- `TestCUSUMBurnin` — no alarm during burnin period
- `TestCUSUMReset` — reset clears state
- `TestCUSUMSmallShift` — small persistent shift detected within ~20 updates
- `TestCUSUMMathematical` — verify S_t = max(0, S_{t-1} + (loss_t - k)) formula exactly

Each test constructs `CUSUMDetector(k=0.5, h=5.0, target_mean=0.0, burnin=30)` and feeds sequences of returns.

**Step 2: Run — expect FAIL**

**Step 3: Implement CUSUMDetector in detectors.py**

```python
class CUSUMDetector:
    def __init__(self, k: float = 0.5, h: float = 5.0,
                 target_mean: float = 0.0, burnin: int = 30) -> None:
        self._k = k
        self._h = h
        self._target_mean = target_mean
        self._burnin = burnin
        self._score: float = 0.0
        self._count: int = 0
        self._std: float = 0.0
        self._sum_sq: float = 0.0
        self._sum: float = 0.0

    def update(self, value: float) -> bool:
        self._count += 1
        self._sum += value
        self._sum_sq += value * value
        if self._count <= self._burnin:
            if self._count == self._burnin:
                mean = self._sum / self._count
                var = self._sum_sq / self._count - mean * mean
                self._std = max(var ** 0.5, 1e-10)
                self._target_mean = mean  # Auto-calibrate from burnin
            return False
        z = (self._target_mean - value) / self._std  # Positive when underperforming
        self._score = max(0.0, self._score + z - self._k)
        return self._score > self._h

    @property
    def score(self) -> float:
        return self._score

    @property
    def is_alarmed(self) -> bool:
        return self._score > self._h

    def reset(self) -> None:
        self._score = 0.0
        self._count = 0
        self._sum = 0.0
        self._sum_sq = 0.0
```

**Step 4: Run — expect PASS**

**Step 5: Commit**

```bash
git commit -m "feat: CUSUMDetector — cumulative sum for persistent shift detection"
```

---

### Task 5: SPRTDetector

**Files:**
- Modify: `packages/chetak-config-common/src/chetak_config_common/autonomous/detectors.py`
- Test: `packages/chetak-config-common/tests/test_detectors.py` (append)

**Step 1: Write failing tests (~10 tests)**

Test classes:
- `TestSPRTBasic` — initialization, starts at 'continue'
- `TestSPRTBrokenStrategy` — persistent negative returns → 'accept_h1'
- `TestSPRTHealthyStrategy` — persistent positive returns → 'accept_h0'
- `TestSPRTBoundaries` — verify log(beta/(1-alpha)) and log((1-beta)/alpha) boundaries
- `TestSPRTReset` — reset clears state
- `TestSPRTOptimality` — reaches decision in fewer samples than Sharpe window

**Step 2-5: Implement, test, commit**

```bash
git commit -m "feat: SPRTDetector — sequential probability ratio test for strategy health"
```

---

### Task 6: VolatilityRegimeDetector

**Files:**
- Modify: `packages/chetak-config-common/src/chetak_config_common/autonomous/detectors.py`
- Test: `packages/chetak-config-common/tests/test_detectors.py` (append)

**Step 1: Write failing tests (~10 tests)**

Test classes:
- `TestVolRegimeClassification` — correct regime for known vol levels
- `TestVolRegimeHysteresis` — requires 5 consecutive days before switching
- `TestVolRegimeNoWhipsaw` — alternating vol doesn't cause regime change
- `TestVolRegimeAnnualization` — sqrt(252) annualization correct
- `TestVolRegimeDaysInRegime` — counter tracks correctly
- `TestVolRegimeImmediateTighten` — tightening is immediate (no hysteresis)

**Step 2-5: Implement, test, commit**

```bash
git commit -m "feat: VolatilityRegimeDetector — rolling vol classification with hysteresis"
```

---

### Task 7: Full Phase 1 integration test + package export

**Files:**
- Modify: `packages/chetak-config-common/src/chetak_config_common/autonomous/__init__.py`
- Test: Run full suite

**Step 1: Update __init__.py with all exports**

```python
from chetak_config_common.autonomous.transition import (
    TransitionDef, TransitionGuard, TransitionRecord,
)
from chetak_config_common.autonomous.state_machine import AutonomousStateMachine
from chetak_config_common.autonomous.event_bus import LifecycleEvent, LifecycleEventBus
from chetak_config_common.autonomous.detectors import (
    CUSUMDetector, SPRTDetector, VolatilityRegimeDetector,
)

__all__ = [
    "TransitionDef", "TransitionGuard", "TransitionRecord",
    "AutonomousStateMachine",
    "LifecycleEvent", "LifecycleEventBus",
    "CUSUMDetector", "SPRTDetector", "VolatilityRegimeDetector",
]
```

**Step 2: Run full config-common suite**

```bash
cd packages/chetak-config-common && pytest tests/ -v
```

Expected: ~51 existing + ~65 new = ~116 total. All pass.

**Step 3: Run ruff lint**

```bash
ruff check --config pyproject.toml packages/chetak-config-common/
```

**Step 4: Commit**

```bash
git commit -m "feat: Phase 1 complete — autonomous infrastructure (65 new tests)"
```

---

## Phase 2: P0 Managers — StrategyHealthManager + AdaptiveRiskManager (~50 tests)

> Highest-impact managers. Strategy auto-disable prevents bleeding capital. Adaptive risk limits protect against regime shifts.

### Task 8: StrategyHealthManager — States and Transitions

**Files:**
- Create: `services/strategy-engine/src/autonomous/__init__.py`
- Create: `services/strategy-engine/src/autonomous/strategy_health_manager.py`
- Test: `services/strategy-engine/tests/test_strategy_health_manager.py`

**Step 1: Write failing tests (~30 tests)**

Test class structure:
- `TestStrategyHealthInit` — starts ACTIVE, CUSUM/SPRT initialized
- `TestDegradation` — persistent losses trigger ACTIVE→DEGRADED
- `TestCatastrophicDisable` — large single loss triggers immediate DISABLED
- `TestDegradedToDisabled` — 5 days degraded without recovery → DISABLED
- `TestDegradedRecovery` — CUSUM reset + positive streak → ACTIVE
- `TestDisabledCooldown` — cooldown elapsed + regime favorable → COOLDOWN
- `TestShadowRecovery` — profitable shadow + min trades + Sharpe → ACTIVE
- `TestLockoutEscalation` — 1st disable: 20 trades, 2nd: next day, 3rd+: manual
- `TestSizingInDegraded` — get_sizing_multiplier() returns 0.5
- `TestRecordDailyReturn` — CUSUM/SPRT updated, state evaluated
- `TestEventEmission` — strategy_disabled/strategy_recovered events emitted
- `TestSerialization` — to_dict/from_dict preserves CUSUM/SPRT state

Key test pattern (matches existing `test_pyramid_mode_manager.py` style):
```python
class TestDegradation:
    def test_persistent_loss_triggers_degraded(self) -> None:
        from src.autonomous.strategy_health_manager import StrategyHealthManager
        mgr = StrategyHealthManager(strategy_id="test_strat")
        # Feed 30 burnin returns (normal)
        for _ in range(30):
            mgr.record_daily_return(0.001)
        # Feed persistent losses — CUSUM should alarm
        for _ in range(25):
            mgr.record_daily_return(-0.003)
        assert mgr.state_name == "degraded"
```

**Step 2: Run — expect FAIL**

```bash
cd services/strategy-engine && pytest tests/test_strategy_health_manager.py -v
```

**Step 3: Implement strategy_health_manager.py**

- `StrategyHealthState(str, Enum)` with 5 states
- Extends `AutonomousStateMachine[StrategyHealthState]`
- Owns: `CUSUMDetector`, `SPRTDetector`, lockout counter
- `record_daily_return(pnl: float)`: feeds CUSUM + SPRT, calls `evaluate()`
- `evaluate()`: checks guards, fires transitions if applicable
- `get_sizing_multiplier()`: 1.0 for ACTIVE, 0.5 for DEGRADED, 0.0 for others
- `_compute_lockout()`: reads history for disable count in 30-day window

**Step 4: Run — expect PASS**

**Step 5: Commit**

```bash
git commit -m "feat: StrategyHealthManager — CUSUM/SPRT degradation detection with lockout escalation"
```

---

### Task 9: AdaptiveRiskManager — Regime-Based Risk Limits

**Files:**
- Create: `services/strategy-engine/src/autonomous/adaptive_risk_manager.py`
- Test: `services/strategy-engine/tests/test_adaptive_risk_manager.py`

**Step 1: Write failing tests (~20 tests)**

Test classes:
- `TestAdaptiveRiskInit` — starts NORMAL
- `TestTighteningImmediate` — high vol → immediate CAUTIOUS/DEFENSIVE
- `TestLooseningHysteresis` — requires 5 consecutive low-vol days
- `TestMultiplierTable` — correct multipliers for each regime
- `TestKillSwitchEmergency` — kill_switch event → immediate DEFENSIVE
- `TestNoWhipsaw` — alternating vol doesn't cause regime flip
- `TestRecordDailyReturn` — vol detector updated, transitions evaluated
- `TestRiskMultiplierDict` — get_multipliers() returns dict for Redis
- `TestEventEmission` — risk_limits_tightened/loosened events emitted
- `TestSerialization` — to_dict/from_dict roundtrip

**Step 2-5: Implement, test, commit**

```bash
git commit -m "feat: AdaptiveRiskManager — volatility regime overlay with dynamic risk limits"
```

---

### Task 10: Wire P0 Managers into Engine

**Files:**
- Modify: `services/strategy-engine/src/engine.py` (constructor + DI)
- Modify: `services/strategy-engine/src/services/tick_evaluation.py` (sizing multiplier)
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py` (pre_market + eod)
- Test: `services/strategy-engine/tests/test_autonomous_wiring.py`

**Step 1: Write integration tests (~10 tests)**

- `TestAutonomousWiring` — engine has _lifecycle_bus, _adaptive_risk_manager, _strategy_health_managers dict
- `TestHealthManagerPerStrategy` — one manager created per loaded strategy
- `TestDegradedSizingApplied` — degraded strategy gets 0.5x sizing
- `TestRiskMultiplierPublished` — risk multipliers written to Redis key pattern
- `TestEODEvaluation` — daily orchestrator calls evaluate() on all managers

**Step 2: Implement wiring (minimal — constructor additions + 3 calls in orchestrator)**

**Step 3: Run engine tests**

```bash
cd services/strategy-engine && pytest tests/ -v
```

Expected: All existing ~544 pass + ~10 new pass.

**Step 4: Commit**

```bash
git commit -m "feat: wire P0 autonomous managers — StrategyHealth per-strategy + AdaptiveRisk global"
```

---

## Phase 3: P1 Managers — ModelLifecycle + KillSwitchRecovery (~45 tests)

### Task 11: ModelLifecycleManager

**Files:**
- Create: `services/strategy-engine/src/autonomous/model_lifecycle_manager.py`
- Test: `services/strategy-engine/tests/test_model_lifecycle_manager.py`

**Step 1: Write failing tests (~25 tests)**

- `TestModelLifecycleStates` — 5 states, all transitions
- `TestPSIDemotion` — PSI > 0.3 triggers CHAMPION→DEMOTED
- `TestCalibrationDemotion` — reliability MAE > 0.1 triggers demotion
- `TestFeatureFlipDemotion` — Kendall τ < 0.5 triggers demotion
- `TestAccuracyFloorDemotion` — < 45% for 10 days triggers demotion
- `TestImmediateDemotion` — 3 loss days with Sharpe < -1.0
- `TestArchival` — 2 demotions → ARCHIVED
- `TestRevival` — matching regime + no champion → SHADOW
- `TestThompsonSampling` — selection biases toward historically good models
- `TestModelGraveyard` — ArchivedModel creation, regime tagging

**Step 2-5: Implement, test, commit**

```bash
git commit -m "feat: ModelLifecycleManager — auto-demotion with graveyard and Thompson Sampling"
```

---

### Task 12: KillSwitchRecoveryManager

**Files:**
- Create: `services/strategy-engine/src/autonomous/kill_switch_recovery_manager.py`
- Test: `services/strategy-engine/tests/test_kill_switch_recovery_manager.py`

**Step 1: Write failing tests (~20 tests)**

- `TestRecoveryStates` — 6 states, all transitions
- `TestLockoutEscalation` — 1st trigger: 20 trades, 2nd: next day, 3rd+: manual
- `TestCapitalRamp` — 4 phases (25%→50%→75%→100%)
- `TestRetriggerDuringRecovery` — any recovery state → TRIGGERED
- `TestRegimeConditionalRecovery` — can't recover in same regime as trigger
- `TestVolNormalized` — recovery requires vol < 1.5x pre-trigger
- `TestManualLockout` — 3rd trigger requires manual reset, automatic recovery blocked
- `TestGetCapitalMultiplier` — returns correct fraction per ramp phase
- `TestEventEmission` — kill_switch_triggered/recovered events

**Step 2-5: Implement, test, commit**

```bash
git commit -m "feat: KillSwitchRecoveryManager — graduated recovery with lockout escalation"
```

---

### Task 13: Wire P1 Managers + Cross-Manager Events

**Files:**
- Modify: `services/strategy-engine/src/engine.py`
- Modify: `services/strategy-engine/src/autonomous/coordinator.py` (create)
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py`
- Test: `services/strategy-engine/tests/test_autonomous_coordinator.py`

**Step 1: Write integration tests (~10 tests)**

- `TestCoordinator` — all managers registered, event bus wired
- `TestKillSwitchCrossEvent` — kill switch trigger → risk goes DEFENSIVE
- `TestModelDemotionCrossEvent` — model demotion → strategy health DEGRADED
- `TestRiskTighteningCrossEvent` — risk tightened → CUSUM tolerance widened

**Step 2-5: Implement coordinator, wire, test, commit**

```bash
git commit -m "feat: autonomous coordinator — cross-manager event wiring + P1 managers"
```

---

## Phase 4: P2 Managers — UniverseRotation (~15 tests)

### Task 14: UniverseRotationManager

**Files:**
- Create: `services/strategy-engine/src/autonomous/universe_rotation_manager.py`
- Test: `services/strategy-engine/tests/test_universe_rotation_manager.py`

**Step 1: Write failing tests (~15 tests)**

- `TestUniverseStates` — 4 states
- `TestLiquidityFilter` — removes below ₹5Cr, adds above ₹10Cr
- `TestSpreadFilter` — removes above 0.15%
- `TestMomentumFilter` — rank-based filtering
- `TestSectorCap` — 35% cap enforced
- `TestGraduatedRemoval` — 3-week staged removal
- `TestCooldown` — 1-week cooldown after rotation

**Step 2-5: Implement, test, commit**

```bash
git commit -m "feat: UniverseRotationManager — weekly liquidity/momentum rotation"
```

---

## Phase 5: Persistence + API (~20 tests)

### Task 15: DB Table + Redis Keys

**Files:**
- Modify: `infrastructure/timescaledb/init.sql` (add autonomous_transitions table)
- Create: `services/backend/src/repositories/autonomous_repo.py`
- Modify: `services/backend/src/core/redis_keys.py` (add autonomous keys)
- Test: Integration test (can be skipped for unit test suite — verify with smoke test)

**Step 1: Add table to init.sql**

Add `autonomous_transitions` CREATE TABLE + indexes as specified in design doc.

**Step 2: Add Redis key constants**

Add to `redis_keys.py`:
```python
class Autonomous:
    STATE_PREFIX = "autonomous:state:"
    RISK_MULTIPLIERS = "autonomous:risk:multipliers"
    LOCKOUT_PREFIX = "autonomous:lockout:"
    UNIVERSE_PENDING = "autonomous:universe:pending"
    UNIVERSE_CURRENT = "autonomous:universe:current"
    RECOVERY_RAMP = "autonomous:recovery:ramp"
```

**Step 3: Commit**

```bash
git commit -m "feat: autonomous persistence — DB table, Redis keys, repository"
```

---

### Task 16: API Endpoints

**Files:**
- Create: `services/backend/src/api/v1/endpoints/autonomous_lifecycle.py`
- Modify: `services/backend/src/api/v1/router.py` (mount new endpoints)
- Test: `services/backend/tests/test_autonomous_lifecycle_api.py`

**Step 1: Write failing tests (~12 tests)**

- `TestDecisionsEndpoint` — GET /autonomous/decisions returns all manager states
- `TestTimelineEndpoint` — GET /autonomous/timeline returns ordered records
- `TestRiskRegimeEndpoint` — GET /autonomous/risk-regime returns current regime + multipliers
- `TestOverrideEndpoint` — POST /autonomous/override with PIN, verify force transition
- `TestHealthSummary` — GET /autonomous/health-summary per-strategy health

These endpoints read from Redis (autonomous:state:*) and DB (autonomous_transitions).

**Step 2-5: Implement, test, commit**

```bash
git commit -m "feat: autonomous lifecycle API — 8 new endpoints for decisions, timeline, overrides"
```

---

### Task 17: Redis Bridge — Risk Multiplier Publishing

**Files:**
- Create: `services/strategy-engine/src/communication/risk_multiplier_publisher.py`
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py` (publish in tick loop)
- Modify: `services/backend/src/oms/guards/daily_loss_guard.py` (read multiplier)
- Test: `services/strategy-engine/tests/test_risk_multiplier_publisher.py`
- Test: `services/backend/tests/test_daily_loss_guard_adaptive.py`

**Step 1: Write failing tests (~8 tests)**

- `TestRiskMultiplierPublish` — writes correct JSON to Redis DB 5
- `TestRiskMultiplierTTL` — key has 120s TTL
- `TestDailyLossGuardReadsMultiplier` — DailyLossGuard scales limit by multiplier
- `TestDailyLossGuardFallback` — missing key → uses default limit (fail-open)

**Step 2-5: Implement, test, commit**

```bash
git commit -m "feat: risk multiplier Redis bridge — engine publishes, OMS reads"
```

---

## Phase 6: Future Interface Stubs + Documentation (~10 tests)

### Task 18: PaperToLive + BrokerResilience Stubs

**Files:**
- Create: `services/strategy-engine/src/autonomous/paper_to_live_manager.py` (state enum + stub class)
- Create: `services/strategy-engine/src/autonomous/broker_resilience_manager.py` (state enum + Protocol)
- Test: `services/strategy-engine/tests/test_future_managers.py`

**Step 1: Write tests for interface contracts (~10 tests)**

- Verify state enums have correct members
- Verify PaperToLiveManager has placeholder evaluate() that returns current state
- Verify BrokerFailoverStrategy Protocol has correct method signatures
- Verify stub classes can be instantiated without error

**Step 2-5: Implement stubs, test, commit**

```bash
git commit -m "feat: future manager stubs — PaperToLive + BrokerResilience interfaces designed"
```

---

### Task 19: Final Integration + Documentation

**Files:**
- Modify: `docs/design/IMPLEMENTATION_STATUS.md`
- Modify: `CHANGELOG.md`
- Verify: All test suites pass

**Step 1: Run full test suites**

```bash
cd packages/chetak-config-common && pytest tests/ -v    # ~116 expected
cd services/strategy-engine && pytest tests/ -v          # ~544 + ~130 = ~674 expected
cd services/backend && pytest tests/ -v                  # ~682 + ~20 = ~702 expected
```

**Step 2: Update docs**

- Add to `IMPLEMENTATION_STATUS.md`: Autonomous Lifecycle Management section
- Add to `CHANGELOG.md`: Feature entry

**Step 3: Run CI**

```bash
bash scripts/ci-local.sh --skip-frontend
```

**Step 4: Final commit**

```bash
git commit -m "docs: autonomous lifecycle management complete — ~190 new tests, 7 managers"
```

---

## Summary

| Phase | Tasks | Tests | Components |
|-------|-------|-------|------------|
| Phase 1: Infrastructure | Tasks 1-7 | ~65 | TransitionDef, EventBus, StateMachine, CUSUM, SPRT, VolRegime |
| Phase 2: P0 Managers | Tasks 8-10 | ~50 | StrategyHealthManager, AdaptiveRiskManager, engine wiring |
| Phase 3: P1 Managers | Tasks 11-13 | ~45 | ModelLifecycleManager, KillSwitchRecoveryManager, coordinator |
| Phase 4: P2 Manager | Task 14 | ~15 | UniverseRotationManager |
| Phase 5: Persistence + API | Tasks 15-17 | ~20 | DB table, Redis keys, 8 API endpoints, risk bridge |
| Phase 6: Future + Docs | Tasks 18-19 | ~10 | PaperToLive stub, BrokerResilience Protocol, docs |
| **Total** | **19 tasks** | **~205** | |

**Commit cadence:** One commit per task (19 commits). Each task is TDD: test first, implement, verify, commit.

**Dependencies:** Phase 1 must complete before Phase 2-4 (managers depend on base class). Phase 2 can start immediately after Phase 1. Phase 3-4 can run after Phase 2 (need engine wiring). Phase 5 can run in parallel with Phase 3-4. Phase 6 runs last.

**Critical path:** Phase 1 → Phase 2 → Phase 3 → Phase 5 → Phase 6
