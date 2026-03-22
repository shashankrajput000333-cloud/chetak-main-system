# Autonomous Lifecycle Management System — Design Document

> **Date**: 2026-03-23
> **Status**: Approved
> **Scope**: 7 autonomous managers for institutional-grade lifecycle management
> **Priority**: P0 (StrategyHealth + AdaptiveRisk) → P1 (ModelLifecycle + KillSwitchRecovery) → P2 (UniverseRotation + PaperToLive design) → P3 (BrokerResilience design)

---

## 1. Problem Statement

Chetak has individual lifecycle components (kill switch, health monitor, strategy states, ML champion/challenger, autopilot) but they operate independently with no coordination, no graduated responses, and no autonomous recovery. Institutional quant firms use multi-tiered state machines with cross-manager event coordination for autonomous operation without human intervention.

**Current gaps:**
- Strategy disable is manual — no CUSUM/SPRT-based automatic degradation detection
- Kill switch recovery requires manual reset — no graduated re-entry or lockout escalation
- Risk limits are static — don't adapt to volatility regime changes
- ML models only auto-promote, never auto-demote on drift/calibration breakdown
- Symbol universe is fixed — no liquidity/alpha-decay rotation
- No paper-to-live promotion pipeline
- No broker failover interface

## 2. Architecture: Independent Managers + Event Bus (Approach C)

Each of the 7 areas gets its own self-contained manager class extending a shared `AutonomousStateMachine` base. Managers are independently testable but coordinate via a synchronous in-process `LifecycleEventBus` for cross-manager reactions.

**Why Approach C:**
- Extends the existing `PyramidModeManager` pattern naturally
- Each manager testable in isolation (pure Q-Logic, zero I/O)
- Cross-manager coordination without tight coupling
- Event bus is in-process (not Redis pub/sub) — no network latency for safety-critical reactions

### Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    Strategy Engine (brain)                    │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ Strategy      │  │ Adaptive     │  │ Model        │      │
│  │ Health Mgr    │  │ Risk Mgr     │  │ Lifecycle Mgr│      │
│  │ (per-strat)   │  │ (global)     │  │ (per-model)  │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
│         │                  │                  │              │
│  ┌──────┴──────────────────┴──────────────────┴──────┐      │
│  │              LifecycleEventBus (in-process)        │      │
│  └──────┬──────────────────┬──────────────────┬──────┘      │
│         │                  │                  │              │
│  ┌──────┴───────┐  ┌──────┴───────┐  ┌──────┴───────┐      │
│  │ KillSwitch   │  │ Universe     │  │ PaperToLive  │      │
│  │ Recovery Mgr │  │ Rotation Mgr │  │ Mgr (FUTURE) │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│                                                              │
│  ┌──────────────┐                                            │
│  │ Broker       │                                            │
│  │ Resilience   │                                            │
│  │ Mgr (FUTURE) │                                            │
│  └──────────────┘                                            │
│                                                              │
│  ═══════════ Redis Bridge (DB 3/5) ════════════             │
│    autonomous:risk:multipliers → DailyLossGuard (forge)      │
│    autonomous:state:* → API endpoints (forge)                │
│    autonomous_transitions table → Audit trail (DB)           │
└─────────────────────────────────────────────────────────────┘
```

## 3. Core Infrastructure

### 3.1 Package Location

```
packages/chetak-config-common/src/chetak_config_common/autonomous/
├── __init__.py              # Public exports
├── state_machine.py         # AutonomousStateMachine[S] generic base
├── event_bus.py             # LifecycleEventBus (in-process pub/sub)
├── transition.py            # TransitionDef, TransitionGuard, TransitionRecord
├── detectors.py             # CUSUMDetector, SPRTDetector, VolatilityRegimeDetector
└── constants.py             # Shared thresholds, enums
```

**Rationale for `chetak-config-common`:** The base class is pure Q-Logic (zero I/O, zero external deps). Other services may need it in future (e.g., worker for universe rotation, forge for risk regime reading). Shared package follows existing pattern (Registry[T], @async_retry, chetak_clock).

### 3.2 TransitionDef & TransitionRecord

```python
@dataclass(frozen=True, slots=True)
class TransitionGuard:
    """Named predicate that must return True for transition to fire."""
    name: str                              # e.g. "sharpe_above_threshold"
    check: Callable[..., bool]             # Pure function, no I/O
    description: str = ""                  # Human-readable for audit

@dataclass(frozen=True, slots=True)
class TransitionDef(Generic[S]):
    """Declarative transition definition."""
    trigger: str                           # e.g. "promote", "demote"
    source: S | tuple[S, ...]             # Valid source state(s)
    dest: S                               # Target state
    guards: tuple[TransitionGuard, ...] = ()  # ALL must pass
    priority: int = 0                      # Higher = checked first

@dataclass(frozen=True, slots=True)
class TransitionRecord:
    """Immutable audit record of a state transition."""
    from_state: str
    to_state: str
    trigger: str
    timestamp_ms: int                      # UTC epoch-ms via chetak_clock.now_ms()
    reason: str
    actor: str                             # "autonomous:<manager_name>" or "api:<user_id>"
    guards_evaluated: tuple[str, ...]
    guards_passed: tuple[str, ...]
    metrics_snapshot: dict[str, float]
    manager: str
```

### 3.3 AutonomousStateMachine[S] Base Class

```python
S = TypeVar("S", bound=Enum)

class AutonomousStateMachine(Generic[S]):
    """Base for all autonomous lifecycle managers.

    Provides:
    - Declarative transitions with guard conditions
    - Automatic audit trail (append-only ring buffer)
    - may_fire() checks before attempting transition
    - Event emission to LifecycleEventBus
    - Serialization for Redis/DB persistence
    - on_enter()/on_exit() hooks for subclass behavior
    """

    def __init__(
        self,
        *,
        name: str,
        initial_state: S,
        transitions: tuple[TransitionDef[S], ...],
        event_bus: LifecycleEventBus | None = None,
        max_history: int = 1000,
    ) -> None: ...

    # --- State queries ---
    @property
    def state(self) -> S: ...
    @property
    def state_name(self) -> str: ...
    @property
    def history(self) -> list[TransitionRecord]: ...
    @property
    def last_transition(self) -> TransitionRecord | None: ...
    @property
    def time_in_current_state_ms(self) -> int: ...

    # --- Transition execution ---
    def fire(
        self, trigger: str, *, reason: str = "", actor: str = "",
        metrics: dict[str, float] | None = None, force: bool = False,
    ) -> TransitionRecord | None:
        """Attempt transition. Returns record if successful, None if guards fail.

        1. Find matching TransitionDef (trigger + current source state)
        2. Evaluate all guards (short-circuit on first failure)
        3. Call on_exit(old_state, record)
        4. Update state
        5. Append TransitionRecord to history
        6. Call on_enter(new_state, record)
        7. Emit LifecycleEvent to event_bus (if wired)
        """

    def may_fire(self, trigger: str) -> tuple[bool, list[str]]:
        """Check if trigger can fire. Returns (can_fire, failed_guard_names)."""

    # --- Hooks (override in subclasses) ---
    def on_enter(self, state: S, record: TransitionRecord) -> None: ...
    def on_exit(self, state: S, record: TransitionRecord) -> None: ...

    # --- Serialization ---
    def to_dict(self) -> dict: ...
    @classmethod
    def from_dict(cls, data: dict, **kwargs) -> Self: ...
    def get_audit_trail(self, limit: int = 50) -> list[dict]: ...
```

### 3.4 LifecycleEventBus

```python
@dataclass(frozen=True, slots=True)
class LifecycleEvent:
    """Cross-manager coordination event."""
    source_manager: str          # e.g. "kill_switch_recovery"
    event_type: str              # e.g. "kill_switch_triggered"
    from_state: str
    to_state: str
    timestamp_ms: int
    metadata: dict[str, Any] = field(default_factory=dict)

LifecycleHandler = Callable[[LifecycleEvent], None]

class LifecycleEventBus:
    """In-process synchronous pub/sub for cross-manager coordination.

    NOT Redis pub/sub. Synchronous dispatch within strategy-engine process.
    Exceptions in handlers are logged but don't propagate (fail-open).
    Wildcard '*' subscription matches all event types.
    """

    def __init__(self) -> None:
        self._handlers: dict[str, list[LifecycleHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: LifecycleHandler) -> None: ...
    def emit(self, event: LifecycleEvent) -> None: ...
    def unsubscribe(self, event_type: str, handler: LifecycleHandler) -> None: ...
```

### 3.5 Statistical Detectors (Q-Logic, Pure Math)

#### CUSUMDetector

Detects small persistent shifts faster than Sharpe windows. Originally from manufacturing quality control (Page, 1954). Used by Renaissance Technologies (per published descriptions) for strategy monitoring.

```python
class CUSUMDetector:
    """Cumulative Sum control chart for persistent shift detection.

    Tracks: S_t = max(0, S_{t-1} + (loss_t - k))
    Alarm when: S_t > threshold h
    """

    def __init__(
        self,
        k: float = 0.5,           # Allowable slack (std devs)
        h: float = 5.0,           # Decision threshold
        target_mean: float = 0.0,  # Expected return
        burnin: int = 30,          # Samples before activation
    ) -> None: ...

    def update(self, value: float) -> bool:
        """Add observation. Returns True if alarm triggered."""

    @property
    def score(self) -> float: ...      # Current CUSUM statistic
    @property
    def is_alarmed(self) -> bool: ...

    def reset(self) -> None: ...
```

#### SPRTDetector

Sequential Probability Ratio Test — optimal stopping for distinguishing "strategy broken" from "normal variance" at given error rates. Requires minimum observations (Neyman-Pearson optimal).

```python
class SPRTDetector:
    """Sequential Probability Ratio Test for strategy health.

    H0: Strategy alpha = h0_mean (working normally)
    H1: Strategy alpha = h1_mean (broken)
    Log-likelihood ratio accumulated sequentially.
    """

    def __init__(
        self,
        alpha: float = 0.05,      # Type I error (false alarm rate)
        beta: float = 0.10,       # Type II error (missed break rate)
        h0_mean: float = 0.0,     # Expected return under H0
        h1_mean: float = -0.001,  # Expected return under H1 (broken)
        sigma: float = 0.01,      # Return volatility estimate
    ) -> None: ...

    def update(self, value: float) -> str:
        """Returns 'continue' | 'accept_h0' | 'accept_h1'."""

    @property
    def log_likelihood_ratio(self) -> float: ...
    @property
    def observations(self) -> int: ...
    @property
    def decision(self) -> str: ...

    def reset(self) -> None: ...
```

#### VolatilityRegimeDetector

Rolling volatility regime classification with hysteresis to prevent whipsaw.

```python
class VolatilityRegimeDetector:
    """Classify volatility regime with hysteresis.

    Regimes: LOW_VOL (<12%), NORMAL (12-20%), HIGH_VOL (20-30%), CRISIS (>30%)
    Requires 5 consecutive days in new regime before switching.
    """

    def __init__(
        self,
        lookback: int = 20,
        hysteresis_days: int = 5,
        thresholds: tuple[float, ...] = (0.12, 0.20, 0.30),
    ) -> None: ...

    def update(self, daily_return: float) -> str:
        """Returns 'low_vol' | 'normal' | 'high_vol' | 'crisis'."""

    @property
    def regime(self) -> str: ...
    @property
    def annualized_vol(self) -> float: ...
    @property
    def days_in_regime(self) -> int: ...
```

## 4. Manager Specifications

### Manager Location

```
services/strategy-engine/src/autonomous/
├── __init__.py
├── strategy_health_manager.py      # P0
├── adaptive_risk_manager.py        # P0
├── model_lifecycle_manager.py      # P1
├── kill_switch_recovery_manager.py # P1
├── universe_rotation_manager.py    # P2
├── paper_to_live_manager.py        # P2 (FUTURE implementation)
├── broker_resilience_manager.py    # P3 (FUTURE implementation)
└── coordinator.py                  # Wires all managers + event bus
```

### 4.1 StrategyHealthManager (P0 — Implement Now)

**Purpose:** Auto-disable degrading strategies, auto-re-enable after statistical recovery.

**One instance per strategy** — each has its own CUSUM/SPRT state, lockout counter.

#### State Machine

```
ACTIVE ──(cusum_alarm + sprt_not_h0)──→ DEGRADED
ACTIVE ──(catastrophic_loss)──────────→ DISABLED (immediate)
DEGRADED ──(degraded_too_long)────────→ DISABLED
DEGRADED ──(cusum_reset + positive)───→ ACTIVE (direct recovery)
DISABLED ──(cooldown_elapsed)─────────→ COOLDOWN
COOLDOWN ──(cooldown_complete)────────→ SHADOW_RECOVERY
SHADOW_RECOVERY ──(shadow_proven)─────→ ACTIVE
```

#### States

| State | Behavior |
|-------|----------|
| `ACTIVE` | Normal operation, full position sizing |
| `DEGRADED` | 50% position sizing, no new strategy entries, monitoring |
| `DISABLED` | Fully stopped, no tick evaluation |
| `COOLDOWN` | Waiting period before shadow testing |
| `SHADOW_RECOVERY` | Paper-only evaluation, proving recovery |

#### Guard Conditions

| Guard | Condition | Threshold |
|-------|-----------|-----------|
| `cusum_alarm` | CUSUM score > h | h=5.0 (~20 trades for detection) |
| `sprt_not_rejected_h0` | SPRT hasn't concluded "still working" | Prevents false disable |
| `degraded_duration_exceeded` | Days in DEGRADED > max | 5 trading days |
| `no_recovery_signal` | No 3+ consecutive positive P&L days | Recovery indicator |
| `catastrophic_loss` | Single-day loss > 3× strategy daily_loss_limit | Immediate |
| `cooldown_elapsed` | Time since disable > lockout period | See escalation table |
| `regime_favorable` | Current regime in strategy.regime_affinity (>0.3) | Uses existing HMM + affinity matrix |
| `cooldown_complete` | Min 1 hour since cooldown start | Floor |
| `shadow_profitable` | Cumulative shadow P&L > 0 | Over full shadow period |
| `shadow_min_trades` | Shadow generated ≥ N trades | min(50, 5d × avg_daily_trades) |
| `sharpe_acceptable` | Shadow Sharpe within 1σ of regime-conditional historical | Uses backtest reference |

#### Escalating Lockout

| Trigger Count (30-day window) | Lockout Duration | Recovery Type |
|-------------------------------|-----------------|---------------|
| 1st | 20 trades on other strategies | Automatic |
| 2nd | Until next trading day open | Automatic + Telegram notification |
| 3rd+ | Manual reset required (API/Telegram) | Manual only |

**Rationale for trade-count lockout:** Time-based lockouts (e.g., 4 hours) punish small accounts disproportionately. A ₹10K account with 5 signals/day wastes half the trading day. Trade-count ensures enough market observations for recovery validation.

#### Integration Points

- **TickEvaluationService**: Checks `health_manager.state` — skips strategy if DISABLED/COOLDOWN/SHADOW_RECOVERY
- **AdaptiveSizer**: Reads `health_manager.state` — applies 0.5× multiplier if DEGRADED
- **DailyOrchestrator._eod()**: Calls `record_daily_return()` + `evaluate()` on all managers
- **DailyOrchestrator._pre_market()**: Calls `evaluate()` for re-enable checks

### 4.2 AdaptiveRiskManager (P0 — Implement Now)

**Purpose:** Dynamically adjust platform-wide risk limits based on volatility regime.

**Single global instance** — affects all strategies uniformly.

#### State Machine

```
RELAXED ──(vol > 12%)──→ NORMAL
NORMAL ──(vol > 20%)──→ CAUTIOUS
CAUTIOUS ──(vol > 30% or crisis)──→ DEFENSIVE
DEFENSIVE ──(vol < 25% for 5d)──→ CAUTIOUS
CAUTIOUS ──(vol < 18% for 5d)──→ NORMAL
NORMAL ──(vol < 10% for 5d)──→ RELAXED
Any ──(kill_switch_fired)──→ DEFENSIVE (immediate via event bus)
```

#### Risk Multiplier Table

| Regime | Position Size × | Daily Loss Limit × | Sector Cap | Kelly Fraction × |
|--------|-----------------|---------------------|------------|------------------|
| RELAXED | 1.2 | 1.2 | 35% | 1.0 |
| NORMAL | 1.0 | 1.0 | 30% | 1.0 |
| CAUTIOUS | 0.6 | 0.7 | 20% | 0.7 |
| DEFENSIVE | 0.3 | 0.5 | 10% | 0.4 |

#### Hysteresis

Loosening transitions require 5 consecutive days of lower volatility. Tightening is immediate (safety-first asymmetry). This prevents whipsaw during regime transition periods.

#### Integration Points

- **Engine tick loop**: Reads `risk_manager.multipliers` for AdaptiveSizer scaling
- **Redis bridge** (DB 5): Publishes `autonomous:risk:multipliers` every 30s (120s TTL) → DailyLossGuard reads
- **LifecycleEventBus**: Subscribes to `kill_switch_triggered` → immediate DEFENSIVE
- **LifecycleEventBus**: Publishes `risk_limits_tightened` / `risk_limits_loosened`

### 4.3 ModelLifecycleManager (P1 — Implement Now)

**Purpose:** Extend existing champion/challenger with auto-demotion, model graveyard, Thompson Sampling.

**One instance per model_type** — wraps existing ModelServer.

#### State Machine

```
TRAINING ──(cv_acceptable)──→ SHADOW
SHADOW ──(beats_champion + min_days)──→ CHAMPION
CHAMPION ──(psi > 0.3)──→ DEMOTED
CHAMPION ──(calibration > 0.1)──→ DEMOTED
CHAMPION ──(feature_flip τ < 0.5)──→ DEMOTED
CHAMPION ──(accuracy < 45% for 10d)──→ DEMOTED
DEMOTED ──(cooldown + retrain)──→ SHADOW
DEMOTED ──(demotion_count ≥ 2)──→ ARCHIVED
ARCHIVED ──(regime_match + no_champion)──→ SHADOW (revival)
```

#### Demotion Triggers (Evaluated Daily at EOD)

| Trigger | Metric | Threshold | Window |
|---------|--------|-----------|--------|
| PSI drift | Population Stability Index on predictions | > 0.2 investigate, > 0.3 auto-demote | Daily |
| Calibration | Reliability diagram MAE | > 0.1 | Rolling 100 predictions |
| Feature flip | Kendall's τ of top-5 SHAP features vs training | < 0.5 | Weekly |
| Accuracy floor | Rolling accuracy | < 45% for 10+ days | 10-day window |
| Immediate | 3 consecutive loss days, model Sharpe < -1.0 | — | 3 days |

#### Model Graveyard

```python
@dataclass(frozen=True, slots=True)
class ArchivedModel:
    model_type: str
    model_version: str
    archived_at_ms: int
    regime_at_demotion: str          # HMM regime when demoted
    demotion_count: int
    training_features: tuple[str, ...]
    hyperparams: dict[str, Any]
    peak_accuracy: float             # Best during champion period
    cv_scores: dict[str, float]
    revival_eligible: bool           # False after 3+ demotions
```

#### Thompson Sampling for Challenger Selection

When selecting next challenger from graveyard: sample from `Beta(successes+1, failures+1)` per archived model. Higher posterior mean = more likely selected. Balances exploitation (historically good models) with exploration (untested in current regime).

### 4.4 KillSwitchRecoveryManager (P1 — Implement Now)

**Purpose:** Graduated recovery after kill switch events with lockout escalation.

**Wraps existing KillSwitch — does NOT replace it.** Adds recovery state machine around it.

#### State Machine

```
IDLE ──(kill_switch_fires)──→ TRIGGERED
TRIGGERED ──(immediate)──→ LOCKOUT
LOCKOUT ──(lockout_elapsed + errors_cleared)──→ VERIFYING
VERIFYING ──(regime_ok + vol_ok + no_loss)──→ RAMPING
RAMPING ──(all_phases_complete)──→ RECOVERED
RECOVERED ──(immediate)──→ IDLE
Any recovery state ──(re-trigger)──→ TRIGGERED (safety absolute)
```

#### Lockout Escalation (30-Day Window)

| Count | Lockout | Type |
|-------|---------|------|
| 1st | 20 trades on other strategies | Automatic |
| 2nd | Next trading day open | Automatic + notification |
| 3rd+ | Manual reset (API/Telegram) | Manual only |

#### Capital Ramp (RAMPING State)

| Phase | Duration | Capital % |
|-------|----------|-----------|
| 1 | 10 trades or 2h | 25% |
| 2 | 10 trades or 2h | 50% |
| 3 | 10 trades or 2h | 75% |
| 4 | No new trigger | 100% |

#### Recovery Guard Conditions

| Guard | Condition |
|-------|-----------|
| `lockout_elapsed` | Lockout duration passed (per escalation table) |
| `error_conditions_cleared` | Original trigger condition no longer active |
| `regime_different_from_trigger` | Current HMM regime ≠ regime at trigger time, OR time > 10 trading days |
| `vol_normalized` | 20-tick rolling volatility < 1.5× pre-trigger level |
| `no_unrealized_loss` | Surviving positions have non-negative unrealized P&L |
| `ramp_complete` | All 4 phases passed without re-trigger |

### 4.5 UniverseRotationManager (P2 — Implement Now)

**Purpose:** Weekly symbol universe evaluation and rotation.

**Schedule:** Celery task Sunday 18:00 IST → changes applied Monday pre-market.

#### State Machine

```
STABLE ──(weekly_eval)──→ EVALUATING
EVALUATING ──(changes_found)──→ ROTATING
EVALUATING ──(no_changes)──→ STABLE
ROTATING ──(applied)──→ COOLDOWN
COOLDOWN ──(1_week)──→ STABLE
```

#### Filtering Pipeline (Sequential)

| Step | Filter | Add Condition | Remove Condition |
|------|--------|--------------|-----------------|
| 1 | Liquidity | 20-day avg volume > ₹10Cr | < ₹5Cr (hysteresis) |
| 2 | Spread | Avg bid-ask < 0.1% | > 0.15% (hysteresis) |
| 3 | Momentum | 20-day return rank > 50th pct | < 30th pct for 2 weeks |
| 4 | Sector cap | — | Sector > 35% → remove lowest-ranked |
| 5 | Alpha decay | — | 20-day IC < 5th percentile for 20+ days |
| 6 | Universe cap | — | Cap at 50 active symbols |

#### Graduated Removal

- Week 1: Flag, reduce allocation by 50%
- Week 2: If still failing, reduce to 10% (watch only)
- Week 3: Full removal from active universe

### 4.6 PaperToLiveManager (P2 — Design Now, FUTURE Implementation)

**Purpose:** 3-gate paper-to-live promotion system.

**Requires:** Account size > ₹50K or multiple funded broker accounts.

#### State Machine

```
BACKTEST_ONLY ──(Gate 1)──→ PAPER_TESTING
PAPER_TESTING ──(Gate 2)──→ PAPER_VALIDATED
PAPER_VALIDATED ──(Gate 3a)──→ LIVE_RAMP_1 (1 lot)
LIVE_RAMP_1 ──(Gate 3b)──→ LIVE_RAMP_2 (max/2)
LIVE_RAMP_2 ──(Gate 3c)──→ LIVE_FULL (100%)
Any LIVE ──(regression)──→ DEMOTED → PAPER_TESTING
```

#### Gate Definitions

| Gate | Criteria | Duration |
|------|----------|----------|
| Gate 1 (Statistical) | Deflated Sharpe > 1.2 (Bonferroni for N strategies), Calmar > 0.3, max DD < 15% | One-time backtest |
| Gate 2 (Paper) | 30 trading days, IC within 2σ of backtest, turnover within 20%, paper DD < 1.5× backtest DD | 30 days min |
| Gate 3 (Live Ramp) | Each tier: min(10 trades, 5 days) with cumulative P&L > 0 | 3 tiers × ~5 days |

### 4.7 BrokerResilienceManager (P3 — Design Now, FUTURE Implementation)

**Purpose:** Connection resilience now, broker failover when secondary funded.

#### State Machine

```
CONNECTED ──(3 heartbeat misses)──→ DEGRADED
DEGRADED ──(30s no data)──→ DISCONNECTED
DISCONNECTED ──(5 min no recovery)──→ GRACEFUL_EXIT
DISCONNECTED ──(reconnect OK)──→ CONNECTED
GRACEFUL_EXIT ──(positions squared)──→ DISCONNECTED
```

#### Future Failover Interface (Plug-and-Play)

```python
class BrokerFailoverStrategy(Protocol):
    """Interface for future broker failover."""
    async def get_secondary_broker(self) -> str | None: ...
    async def initiate_failover(self, from_broker: str, to_broker: str) -> bool: ...
    async def verify_primary(self, broker: str) -> bool: ...
    async def staged_return(self, from_broker: str, to_broker: str, phase: int) -> float: ...
```

When secondary broker is funded, implement this protocol and inject into BrokerResilienceManager. No other code changes needed.

## 5. Cross-Manager Event Coordination

### Event Types

| Event | Source | Subscribers |
|-------|--------|-------------|
| `kill_switch_triggered` | KillSwitchRecovery | AdaptiveRisk → DEFENSIVE, all StrategyHealth record lockout |
| `kill_switch_recovered` | KillSwitchRecovery | AdaptiveRisk re-evaluate |
| `risk_limits_tightened` | AdaptiveRisk | StrategyHealth widen CUSUM tolerance |
| `risk_limits_loosened` | AdaptiveRisk | StrategyHealth restore CUSUM tolerance |
| `strategy_disabled` | StrategyHealth | (informational — Telegram notification) |
| `strategy_recovered` | StrategyHealth | (informational — Telegram notification) |
| `model_demoted` | ModelLifecycle | StrategyHealth (ml_signal) → DEGRADED |
| `model_promoted` | ModelLifecycle | (informational) |
| `universe_rotated` | UniverseRotation | StrategyHealth — remove managers for removed symbols |

### Event Flow Examples

```
Kill switch fires:
  → KillSwitchRecovery: IDLE → TRIGGERED → LOCKOUT
    → emits "kill_switch_triggered"
      → AdaptiveRisk: → DEFENSIVE (immediate)
      → All StrategyHealth: records trigger for lockout counting
      → UniverseRotation: freezes pending rotation

Model demoted:
  → ModelLifecycle: CHAMPION → DEMOTED
    → emits "model_demoted" {model_type: "xgboost_signal_nifty"}
      → StrategyHealth (ml_signal strategy): ACTIVE → DEGRADED
```

## 6. Persistence Layer

### 6.1 New DB Table

```sql
CREATE TABLE IF NOT EXISTS autonomous_transitions (
    id BIGSERIAL PRIMARY KEY,
    manager TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    from_state TEXT NOT NULL,
    to_state TEXT NOT NULL,
    trigger TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '',
    metrics_snapshot JSONB,
    guards_evaluated TEXT[],
    guards_passed TEXT[],
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_autonomous_transitions_time
    ON autonomous_transitions (timestamp DESC);
CREATE INDEX idx_autonomous_transitions_manager
    ON autonomous_transitions (manager, timestamp DESC);
CREATE INDEX idx_autonomous_transitions_entity
    ON autonomous_transitions (manager, entity_id, timestamp DESC);
```

### 6.2 New Redis Keys (DB 3)

| Key | Type | TTL | Purpose |
|-----|------|-----|---------|
| `autonomous:state:{manager}:{entity_id}` | JSON | None | Current state + recent history |
| `autonomous:risk:multipliers` | JSON | 120s | Risk regime multipliers for OMS |
| `autonomous:lockout:{strategy_id}` | JSON | None | Lockout counter + timestamps |
| `autonomous:universe:pending` | JSON | 7d | Pending universe changes |
| `autonomous:universe:current` | SET | None | Active symbol universe |
| `autonomous:recovery:ramp` | JSON | None | Kill switch recovery ramp phase |

### 6.3 New Redis Key (DB 5 — OMS)

| Key | Type | TTL | Purpose |
|-----|------|-----|---------|
| `autonomous:risk:multipliers` | JSON | 120s | Published by engine, read by DailyLossGuard |

## 7. API Endpoints

### New endpoints under `/api/v1/autonomous/`

| Method | Path | Response | Purpose |
|--------|------|----------|---------|
| GET | `/decisions` | `[{manager, entity_id, current_state, last_transition, time_in_state_ms}]` | All manager states |
| GET | `/decisions/{manager}` | `{manager, entities: [{entity_id, state, history}]}` | Single manager detail |
| GET | `/timeline?since=&limit=50` | `[TransitionRecord]` | Cross-manager audit trail |
| GET | `/risk-regime` | `{regime, multipliers, vol, days_in_regime, next_evaluation}` | Current risk regime |
| POST | `/override` | `{manager, entity_id, action, pin}` | Manual override (force transition) |
| GET | `/overrides` | `[{manager, entity_id, action, overridden_at, overridden_by, expires_at}]` | Active overrides |
| GET | `/universe` | `{active, pending_add, pending_remove, next_rotation}` | Universe state |
| GET | `/health-summary` | `{strategies: [{id, health_state, cusum_score, sprt_status, lockout}]}` | All strategy health |

### Modified Existing Endpoints

- `GET /autonomous/battle-plan`: Add `risk_regime` and `multipliers` fields
- `GET /autonomous/report-card`: Add `autonomous_decisions_30d` count
- `PATCH /strategies/{id}`: Record autonomous actor in `strategy_versions`

## 8. Frontend Visibility

### New Page: `/autonomous`

1. **Timeline view**: Vertical timeline of all autonomous decisions, color-coded by manager
2. **Risk regime indicator**: Current regime badge with multiplier table
3. **Strategy health grid**: Per-strategy cards with CUSUM gauge, SPRT status, state badge
4. **Model lifecycle cards**: Champion/challenger/archived per model type
5. **Universe changes**: Pending adds/removes, next rotation countdown

### Enhanced Existing Pages

- **Strategy list**: Health state badge (colored dot), autonomous decision count
- **Kill switch panel**: Recovery state, lockout counter, ramp progress bar
- **Intelligence center**: Risk regime overlay on allocation donut chart

## 9. Engine DI Wiring

```python
# engine.py __init__() additions:

# Lifecycle event bus (in-process)
self._lifecycle_bus = LifecycleEventBus()

# Global managers
self._adaptive_risk_manager = AdaptiveRiskManager(event_bus=self._lifecycle_bus)
self._kill_switch_recovery = KillSwitchRecoveryManager(
    kill_switch=self._kill_switch,
    event_bus=self._lifecycle_bus,
)
self._universe_rotation = UniverseRotationManager(event_bus=self._lifecycle_bus)

# Per-entity managers (created during strategy/model loading)
self._strategy_health_managers: dict[str, StrategyHealthManager] = {}
self._model_lifecycle_managers: dict[str, ModelLifecycleManager] = {}

# Cross-manager subscriptions
self._lifecycle_bus.subscribe("kill_switch_triggered",
    self._adaptive_risk_manager.on_kill_switch)
self._lifecycle_bus.subscribe("risk_limits_tightened",
    lambda e: self._adjust_cusum_tolerance(wider=True))
self._lifecycle_bus.subscribe("risk_limits_loosened",
    lambda e: self._adjust_cusum_tolerance(wider=False))
self._lifecycle_bus.subscribe("model_demoted",
    self._on_model_demoted)
```

## 10. Daily Orchestrator Integration

```python
# _pre_market() additions:
# After existing strategy reload:
for sid in self._strategy_health_managers:
    self._strategy_health_managers[sid].evaluate()  # Re-enable checks
self._adaptive_risk_manager.evaluate()  # Vol regime check
self._universe_rotation.apply_pending()  # Monday changes

# _eod() additions:
# After existing PnL recording:
for sid, pnl in strategy_daily_pnls.items():
    if sid in self._strategy_health_managers:
        self._strategy_health_managers[sid].record_daily_return(pnl)
        self._strategy_health_managers[sid].evaluate()
for model_type in self._model_lifecycle_managers:
    self._model_lifecycle_managers[model_type].evaluate_daily()
await self._adaptive_risk_manager.publish_risk_multipliers(redis)
```

## 11. Testing Strategy

| Component | Tests | Scope |
|-----------|-------|-------|
| AutonomousStateMachine base | ~25 | Transitions, guards, history, serialization |
| CUSUMDetector + SPRTDetector | ~20 | Mathematical correctness, edge cases |
| VolatilityRegimeDetector | ~10 | Classification, hysteresis |
| LifecycleEventBus | ~10 | Subscribe, emit, error isolation |
| StrategyHealthManager | ~30 | Full lifecycle, lockout escalation, shadow |
| AdaptiveRiskManager | ~20 | Regime transitions, multipliers, hysteresis |
| ModelLifecycleManager | ~25 | Promotion, demotion, graveyard, Thompson |
| KillSwitchRecoveryManager | ~20 | Lockout, ramp phases, re-trigger |
| UniverseRotationManager | ~15 | Filter pipeline, graduated removal |
| Coordinator (integration) | ~15 | Cross-manager event flows |
| **Total (NOW)** | **~190** | |
| PaperToLiveManager (FUTURE) | ~20 | 3-gate system |
| BrokerResilienceManager (FUTURE) | ~15 | Connection states |

## 12. Research References

- Lopez de Prado, M. (2018). *Advances in Financial Machine Learning*. Ch. 8 (model graveyard), Ch. 11-12 (strategy selection bias, deflated Sharpe)
- Bailey, D.H. & Lopez de Prado, M. (2014). "The Deflated Sharpe Ratio"
- Page, E.S. (1954). "Continuous Inspection Schemes" (CUSUM)
- Wald, A. (1947). "Sequential Analysis" (SPRT)
- Kolm, P.N., Tütüncü, R., & Fabozzi, F.J. (2014). "60 Years of Portfolio Optimization"
- Bifet, A. & Gavalda, R. (2007). "Learning from Time-Changing Data with Adaptive Windowing" (ADWIN)
- NautilusTrader actor lifecycle model (on_degrade, on_fault states)
- SEBI Circular HO/47/11/16(2)2025-MRD-POD2/I/4113/2026 (OTR framework, effective April 2026)

## 13. Implementation Markers

| Feature | Status | Notes |
|---------|--------|-------|
| AutonomousStateMachine base | **NOW** | Foundation for all managers |
| Detectors (CUSUM, SPRT, VolRegime) | **NOW** | Pure math, zero deps |
| LifecycleEventBus | **NOW** | In-process coordination |
| StrategyHealthManager | **NOW** (P0) | Highest impact |
| AdaptiveRiskManager | **NOW** (P0) | Second highest impact |
| ModelLifecycleManager | **NOW** (P1) | Extends existing ModelServer |
| KillSwitchRecoveryManager | **NOW** (P1) | Wraps existing KillSwitch |
| UniverseRotationManager | **NOW** (P2) | Weekly Celery task |
| PaperToLiveManager | **FUTURE** | Interface designed, needs ₹50K+ |
| BrokerResilienceManager (connection) | **FUTURE** | Extend existing watchdog |
| BrokerResilienceManager (failover) | **FUTURE** | Needs secondary funded broker |
| Autonomous API endpoints | **NOW** | 8 new endpoints |
| Autonomous frontend page | **NOW** | Timeline + health grid + regime |
| DB autonomous_transitions table | **NOW** | Audit trail |
| Redis autonomous keys | **NOW** | State persistence + OMS bridge |
