---
name: platform-audit
description: Run a comprehensive 17-phase audit across code, docs, architecture, OOP/SOLID, design patterns, quant correctness, Indian market compliance, functional correctness, feasibility, Context7 library verification, and generate architecture diagrams + lifecycle feature tracking — then harden all findings
user-invocable: true
---

# Platform Audit & Hardening

Systematic audit of the Chetak Trading Platform across 17 phases in 5 tiers. Run periodically (weekly recommended) or after major changes.

## Tier Organization

| Tier | Phases | Focus | When to Run |
|------|--------|-------|-------------|
| **A: Infrastructure** | 1-8 | Docs, architecture, config, QCLAW, depth, tests | Every session / weekly |
| **B: Design Quality** | 9-10 | OOP/SOLID principles, system design patterns | After refactoring or new features |
| **C: Domain Correctness** | 11-14 | Quant finance, Indian market, functional correctness, feasibility | Before live trading / monthly |
| **D: Visualization** | 15-16 | Architecture diagrams, lifecycle feature matrix | After architecture changes / monthly |
| **E: Context7 Verification** | 17 | Library usage vs latest docs, deprecation scan, API correctness | After dependency upgrades / quarterly |

**Quick modes**: Run `--tier-a` for infra-only, `--tier-bc` for design+domain, `--tier-e` for library verification, `--full` for all 17 phases.

---

# TIER A: INFRASTRUCTURE (Phases 1-8)

## Phase 1: Documentation vs Code Sync

Check that architecture docs match actual code structure.

### Steps

1. **Scan architecture docs for claims**:
```
Grep for these patterns in docs/design/:
- "EventPublisher" — verify the import/class actually exists in the referenced service
- "source of truth is Kafka" — verify the OMS write path actually goes through Kafka
- "no direct DB writes" — check if services write to DB directly
- Module layout claims — compare with actual `ls` output
- Method counts on ABCs — compare with actual class definitions
```

2. **Cross-check IMPLEMENTATION_STATUS.md**:
```
For each row marked "DONE":
- Verify the file/class exists
- Verify it has tests
- Verify it's actually wired into the service startup
```

3. **Check Kafka topic names**:
```
Compare topic names in:
- Code (grep for Kafka topic strings in services/)
- Docs (docs/design/ references)
- Docker config (infrastructure/docker/docker-compose.yml herald-init section)
Report any mismatches.
```

4. **Check README.md**:
```
- Verify all referenced files/commands exist
- Verify pod numbering matches CLAUDE.md
- Check for stale .env.example references
```

5. **Check test count baselines**:
```
Compare test counts in:
- Root CLAUDE.md Test Count Baseline table
- docs/design/IMPLEMENTATION_STATUS.md Test Summary
- MEMORY.md current state
All three MUST agree. If not, flag the stale source.
```

## Phase 2: Architecture Review (Quant/HFT Focus)

Critical checks for a live trading system.

### CRITICAL (Money-Loss Prevention)

1. **Order field round-trip**: Compare fields published by `OrderPublisher` (strategy-engine) with fields deserialized by `RedisOrderSubscriber` (backend). All fields must survive the round-trip, especially `algo_id` (SEBI), `stop_loss`, `target`, `trailing_stop_pct`.

2. **Fill delivery guarantees**: Check fill queue in `order_publisher.py`:
   - Queue size (should be >= 10,000)
   - Uses `put()` with timeout (not `put_nowait()`)
   - Backpressure counter exists
   - ERROR-level logging on fill loss

3. **Redis connection failure handling**: Verify `publish_order()` handles `self._redis is None` gracefully (returns failure, doesn't raise unhandled exception).

4. **Decimal arithmetic**: Verify all money fields (`avg_entry_price`, `unrealized_pnl`, `realized_pnl`, `fill_price`) use `Decimal`, not `float`.

5. **Kill switch squareoff**: Verify `halt_engine()` triggers position squareoff (not just sets a flag).

### HIGH (Architecture Gaps)

6. **Position recovery**: Verify engine recovers positions from Redis snapshots on restart.
7. **Order ack processing**: Verify engine subscribes to `orders:ack` (not just `orders:fill`).
8. **Tick validation**: Verify feed processor validates ticks (price > 0, volume >= 0, timestamp sanity, bid <= ask, price deviation).
9. **Duplicate detection**: Verify `_recent_keys` uses TTL-based expiry (not unbounded set).
10. **OMS heartbeat**: Verify engine monitors OMS availability.
11. **Zero-subscriber optimization**: Verify `broadcast_tick()` short-circuits when no subscribers.
12. **Rate limiting**: Verify order rate limiter exists (per-strategy + aggregate).

## Phase 3: Agent/Skills/Hooks Configuration

### Steps

1. **Validate agent key file paths**:
```
For each .claude/agents/*.md:
- Extract all file paths from "Key Files" section
- Glob each path — flag any that don't resolve
```

2. **Validate skill references**:
```
For each .claude/skills/*/SKILL.md:
- Check class names match actual exports
- Check command examples are valid
```

3. **Check hook health**:
```
For each hook in .claude/settings.json:
- Verify the command runs without error on current OS
- Check grep patterns match current project structure
- Verify ruff hook uses --config pyproject.toml (prevents isort mismatches)
```

4. **Check deny rules cover dangerous operations**:
```
Required deny rules:
- rm -rf
- docker system prune
- docker compose down -v
- git clean -f
- git push --force
- git reset --hard
```

5. **Clean settings.local.json**: Remove session artifacts (shell loop fragments, /tmp paths, hook testing commands).

## Phase 4: QCLAW Layering

Verify zero infrastructure imports in Logic layer.

```
Grep for these imports in:
- services/backend/src/oms/ (exclude adapters/ and repositories/)
- packages/chetak-strategies/
- packages/chetak-risk-common/
- packages/chetak-models/
- packages/chetak-analytics-common/

Prohibited imports:
asyncpg, redis, aioredis, aiokafka, confluent_kafka, grpc, grpcio,
httpx, requests, aiohttp, fyers_apiv3, kiteconnect
```

## Phase 5: Implementation Depth Verification

**WHY THIS PHASE EXISTS**: Three previous audits missed hollow implementations — methods with proper structure, docstrings, and call sites whose bodies were just `logger.info()`. This phase catches "looks complete but does nothing" code.

### Steps

1. **Lifecycle method substance audit**:
```
Read each method body in these lifecycle-critical files:
- services/strategy-engine/src/lifecycle/daily_orchestrator.py
- services/strategy-engine/src/lifecycle/health_monitor.py
- services/strategy-engine/src/engine.py (startup/shutdown/recovery)
- services/backend/src/oms/gateway.py (lifecycle hooks)

For each method with a multi-line docstring:
- Extract action verbs from docstring (load, warm, subscribe, flush, publish, trigger, update, refresh, connect)
- Count substantive statements in body (exclude: logger.*, pass, return None, comments, trivial assignments)
- If claimed actions > 2x actual substantive statements → flag as HOLLOW
```

2. **Boot vs Runtime parity**:
```
Compare main.py:_run() boot sequence with daily_orchestrator phase handlers:
- Boot does DB strategy load → Does any phase handler reload strategies? (should: pre_market)
- Boot does risk policy load → Does any phase handler refresh policies? (should: pre_market)
- Boot does indicator warmup → Does any phase handler re-warm? (should: pre_market)
- Boot subscribes tick consumer → Does pre_open re-subscribe for symbol changes?
If boot does X but no runtime path re-does X → flag as MISSING_RUNTIME_EQUIVALENT
```

3. **Kafka publish verification**:
```
For any method claiming "publish to Kafka" in its docstring:
- Verify it actually calls KafkaProducerManager.publish() or fire_and_forget()
- logger.info({"event": ...}) is NOT a Kafka publish — it's a log
```

4. **NotImplementedError stub scan**:
```
Grep for 'raise NotImplementedError' across all services.
For each hit, verify it's either:
(a) An ABC method intended to be overridden, OR
(b) A documented known gap in MEMORY.md/IMPLEMENTATION_STATUS.md
Flag any undocumented NotImplementedError in non-ABC classes.
```

### Severity Classification

- **CRITICAL**: Hollow method in money/order path
- **HIGH**: Hollow method in daily lifecycle (strategy reload, risk refresh, EOD, recovery)
- **MEDIUM**: Hollow method in observability (Kafka audit events, report generation)
- **LOW**: Hollow method in non-critical paths (overnight maintenance)

## Phase 6: Test Coverage Verification

```bash
# Run ALL 16 test suites (use python -m pytest on Windows)
cd services/backend && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/strategy-engine && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/feed-processor && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/simulation && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/worker && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-strategies && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-config-common && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-analytics-common && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-infra-common && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-projections && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-risk-common && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-events && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-models && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-features && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd packages/chetak-broker-common && python -m pytest tests/ -v --tb=short 2>&1 | tail -5
cd services/frontend && npm test -- --run 2>&1 | tail -5
```

Compare counts against root CLAUDE.md Test Count Baseline table. Flag any regressions.

## Phase 7: Context & Memory Sync

1. **CLAUDE.md**: Verify all file patterns, pod references, and gotchas are current
2. **MEMORY.md**: Verify architecture notes match actual code
3. **Progress docs**: Create `docs/progress/YYYY-MM-DD-NN.md` for this audit session

## Phase 8: Report & Remediate

### Output Format

```markdown
# Platform Audit Report — YYYY-MM-DD

## Summary
- Docs vs Code: X anomalies (Y CRITICAL, Z HIGH)
- Architecture: X findings (Y CRITICAL, Z HIGH)
- Agent/Config: X stale, Y missing
- QCLAW violations: X
- Implementation depth: X hollow methods (Y CRITICAL, Z HIGH)
- Test regressions: X
- OOP/SOLID violations: X
- Design pattern issues: X
- Quant correctness: X findings
- Indian market: X findings
- Functional correctness: X gaps
- Feasibility concerns: X

## CRITICAL Findings (fix immediately)
1. [file:line] Description — Fix: ...

## HIGH Findings (fix this session)
1. [file:line] Description — Fix: ...

## MEDIUM Findings (fix next session)
1. [file:line] Description — Fix: ...

## Actions Taken
- [x] Fixed ...
- [ ] Deferred ...
```

After fixing, run all tests again to verify zero regressions.

---

# TIER B: DESIGN QUALITY (Phases 9-10)

## Phase 9: OOP & SOLID Principles Audit

Verify code follows Object-Oriented and SOLID design principles. Focus on recently changed files and critical paths.

### 9A: Single Responsibility Principle (SRP)

```
For each service, check that key classes have ONE reason to change:

Critical files to audit:
- services/backend/src/oms/gateway.py              → Should only orchestrate, not compute
- services/strategy-engine/src/engine.py            → Facade only, delegates to services
- services/feed-processor/src/processing/processor.py → Processing pipeline, not business logic
- services/strategy-engine/src/services/tick_evaluation.py → Tick loop, not ML/risk/signal

Smell checks:
1. Class has > 5 public methods with unrelated concerns → Flag LARGE_CLASS
2. Method takes > 5 parameters → Flag GOD_METHOD (should be split or use parameter object)
3. File > 300 lines → Flag BLOATED_FILE (project standard is max 300)
4. Class both reads data AND writes data AND processes data → Flag MIXED_CONCERNS
```

### 9B: Open/Closed Principle (OCP)

```
Verify extension points use registries/protocols, not if/elif chains:

1. Strategy selection → @register_strategy decorator (NOT switch on strategy_name)
2. Risk checks → @register_risk_check (NOT hardcoded list)
3. Broker adapters → @register_execution_adapter (NOT if broker == "fyers")
4. Order types → @register_order_type (NOT switch on order_type)
5. Notification channels → @register_channel (NOT if channel == "telegram")
6. Guard pipeline → OrderGuard Protocol + adapters (NOT monolithic validate())

Grep for anti-patterns:
- `if.*strategy_type.*==` in non-registry code
- `elif.*broker.*==` outside adapter factory
- Long if/elif chains (> 3 branches) deciding behavior by type
```

### 9C: Liskov Substitution Principle (LSP)

```
For each ABC or Protocol:
1. BaseStrategy → Verify all 11 builtin strategies implement required methods
2. OrderGuard Protocol → Verify all 10 guard adapters have matching signatures
3. ExecutionAdapter ABC → Verify all 4 broker adapters respect return types
4. BrokerFeedAdapter → Verify all 4 feed adapters implement connect/subscribe/on_tick

Check for violations:
- Subclass raises NotImplementedError for inherited methods (except documented stubs)
- Subclass changes return type (e.g., returns None where parent returns list)
- Subclass adds preconditions parent doesn't require
```

### 9D: Interface Segregation Principle (ISP)

```
Check that clients aren't forced to depend on methods they don't use:

1. Engine imports from oms/ → Should only import types, not implementation
2. Strategy classes → required_deps should be minimal (don't inject unused deps)
3. Worker tasks → Should import task-specific helpers, not entire service modules
4. Feed processor → BrokerFeedAdapter should have small interface per capability

Flag: Class/module imports > 10 names from a single module → WIDE_DEPENDENCY
```

### 9E: Dependency Inversion Principle (DIP)

```
High-level modules should not depend on low-level modules:

1. Engine depends on Protocol/ABC, not concrete Redis/Kafka classes
2. OMS Gateway uses injected dependencies (rate_limiter, risk_manager)
3. Strategies receive deps via constructor injection (required_deps pattern)
4. Fill processing uses Decimal math from chetak-analytics-common (not hand-rolled)

Check for violations:
- Direct instantiation of Redis/asyncpg/Kafka in Logic layer classes
- import from services/ in packages/ (packages should never import services)
- Concrete class in type hints where Protocol would suffice
```

### Severity for Phase 9

- **CRITICAL**: SRP violation in order/money path (risk of side-effect cascades)
- **HIGH**: OCP violation requiring code changes to add new strategy/broker/check type
- **MEDIUM**: LSP/ISP/DIP violations in non-critical paths
- **LOW**: Style-level OOP issues (long methods, minor coupling)

## Phase 10: System Design Patterns Audit

Verify the platform uses design patterns correctly and consistently.

### 10A: Creational Patterns

```
1. Registry Pattern (most critical):
   - Grep for @register_* decorators → Verify all are populated at import time
   - Verify no duplicate registrations (same name, different class)
   - Verify get() returns copy/factory, not shared mutable instance

2. Factory Pattern:
   - BrokerAdapterFactory → Verify creates correct adapter by broker_name
   - ExecutionAdapterFactory → Verify paper vs live mode selection
   - Check: factory never returns None without raising — should raise ValueError

3. Singleton Pattern:
   - RedisManager → Verify single instance per service (not per-module)
   - KafkaProducerManager → Verify single instance, lazy init
   - Check: No accidental double-init (startup creates two instances)

4. Builder Pattern:
   - GuardPipeline → Verify _build_default_pipeline follows builder pattern
   - EngineConfig → Verify Pydantic model validates all fields at construction
```

### 10B: Structural Patterns

```
1. Facade Pattern:
   - engine.py → Verify delegates to services, doesn't implement business logic
   - gateway.py → Verify orchestrates guards + execution, thin wrapper
   - Check: Facade methods should be < 15 lines each

2. Adapter Pattern:
   - 4 broker feed adapters → Verify consistent interface (connect, subscribe, on_tick)
   - 4 broker execution adapters → Verify consistent interface (place_order, cancel_order)
   - GuardPipeline adapters → Verify 10 adapters wrap different risk checks uniformly
   - Check: Adapters should NOT add business logic (transform only)

3. Decorator Pattern:
   - @async_retry → Verify proper wrapping (preserves function signature)
   - @register_* → Verify registration doesn't modify the decorated class
   - RateLimiter.dependency() → Verify FastAPI dependency injection pattern

4. Proxy Pattern:
   - Forge backtest proxy routes → Verify enrichment + forwarding (not re-implementation)
   - Frontend nginx proxy → Verify correct routing rules
```

### 10C: Behavioral Patterns

```
1. Observer Pattern (Pub/Sub):
   - Redis pub/sub channels → Verify all publishers have subscribers
   - Verify no orphan channels (published but never consumed)
   - Verify no zombie subscriptions (subscribe but never process)
   - Cross-reference: Root CLAUDE.md Redis Pub/Sub Channels table

2. Strategy Pattern:
   - BaseStrategy → 11 concrete strategies → Verify polymorphic dispatch
   - Execution algorithms (TWAP/VWAP/Iceberg/Adaptive) → Verify common interface
   - Regime detection (HMM/Hurst/SectorRotation) → Verify interchangeable

3. Chain of Responsibility:
   - GuardPipeline → 10 guards in sequence → Verify short-circuit on failure
   - Middleware chain in FastAPI → Verify auth → rate_limit → handler order
   - Check: Chain should return on first failure, not continue

4. Command Pattern:
   - OrderRequest → Verify immutable command object (frozen dataclass)
   - Signal → Verify immutable (confidence clamped at construction)
   - Check: Commands should not mutate after creation

5. State Pattern:
   - DailyOrchestrator → 6 phases → Verify no invalid transitions
   - OrderStatus enum → Verify state machine transitions are enforced
   - KillSwitch → Verify binary state with proper transition guards
```

### 10D: Concurrency Patterns

```
1. Producer-Consumer:
   - Tick pipeline: scout → Kafka → brain → strategy eval → order publish
   - Fill pipeline: broker → OMS → fill_tracker → engine
   - Check: Queue sizes, backpressure handling, poison pill on shutdown

2. Background Task Pattern:
   - _background_tasks: set[asyncio.Task] → Verify all tasks registered
   - Verify done_callback + discard pattern (prevents memory leak)
   - Verify shutdown cancels all tasks (no zombie coroutines)

3. Retry with Backoff:
   - @async_retry decorator → Verify exponential backoff
   - Broker REST adapters → _request_with_retry → Verify retryable status codes
   - DB auto-reconnect → Verify max retries + circuit breaker

4. Event Sourcing:
   - EventPublisher.publish() → Verify durable (not fire_and_forget for orders)
   - Outbox pattern → Verify sweep interval + at-least-once delivery
   - Check: No event path uses fire_and_forget for money-critical events
```

### Severity for Phase 10

- **CRITICAL**: Pattern misuse in order/money path (e.g., mutable command objects, broken chain)
- **HIGH**: Missing pattern where needed (e.g., no retry on broker API, orphan pub/sub)
- **MEDIUM**: Inconsistent pattern usage (e.g., some adapters use factory, others don't)
- **LOW**: Pattern opportunity missed (could simplify code but not a bug)

---

# TIER C: DOMAIN CORRECTNESS (Phases 11-14)

## Phase 11: Quant Finance Correctness Audit

Verify all financial math, risk models, and trading logic are correct.

### 11A: PnL & Money Math

```
Verify against docs/QUANT_FINANCE_REFERENCE.md:

1. Realized PnL calculation:
   - Formula: (exit_price - avg_entry_price) × quantity × side_multiplier
   - Location: packages/chetak-analytics-common/src/chetak_analytics_common/fill_math.py
   - Check: Uses Decimal, handles partial fills, accounts for brokerage

2. Unrealized PnL calculation:
   - Formula: (current_price - avg_entry_price) × open_quantity × side_multiplier
   - Location: fill_math.py:unrealized_pnl()
   - Check: Uses Decimal, updates with each tick

3. Average entry price (FIFO vs Weighted):
   - Formula: weighted_avg = (old_avg × old_qty + fill_price × fill_qty) / (old_qty + fill_qty)
   - Location: fill_math.py:update_avg_price()
   - Check: Handles partial exits correctly (avg doesn't change on exit)

4. Slippage calculation:
   - Formula: |fill_price - signal_price| / signal_price × 10000 (bps)
   - Location: fill_math.py:slippage_bps()
   - Check: Always positive, handles zero signal_price
```

### 11B: Position Sizing

```
1. Kelly Criterion:
   - Formula: f* = (p × b - q) / b where p=win_rate, b=avg_win/avg_loss, q=1-p
   - Fractional Kelly: f* × fraction (typically 0.25-0.5)
   - Location: packages/chetak-strategies/position_sizing.py
   - Check: Clamped to [0, max_position_pct], handles edge cases (p=0, b=0)

2. Square-root impact model:
   - Formula: impact = η × σ × √(Q / ADV) where η≈0.5, σ=daily_vol
   - Location: services/simulation/src/execution/impact_model.py
   - Check: Symmetric for buy/sell, scales correctly with volume

3. Adaptive sizing (ML-adjusted):
   - Formula: base_qty × ml_confidence × regime_multiplier × correlation_penalty
   - Location: services/strategy-engine/src/positions/adaptive_sizer.py
   - Check: ml_confidence in [0,1], regime_multiplier in (0,1], penalty in [0.3,1.0]
```

### 11C: Risk Models

```
1. VaR (Value at Risk):
   - Historical VaR: percentile of return distribution
   - Parametric VaR: μ - z_α × σ (assumes normal)
   - Check: Confidence levels (95%, 99%), holding period adjustment (√T scaling)

2. Maximum drawdown:
   - Formula: max(peak - trough) / peak over all running peaks
   - Check: Resets on new equity high, handles negative equity

3. Sharpe Ratio:
   - Formula: (R_p - R_f) / σ_p, annualized: SR × √252
   - Check: Risk-free rate for India (~7% 10Y gov bond), annualization factor

4. OTR (Order-to-Trade Ratio):
   - Formula: orders_placed / orders_traded over rolling window
   - SEBI limit: OTR < 50
   - Location: services/worker/src/tasks/compliance_tasks.py
   - Check: Correct window (daily), correct denominator (executed, not placed)
```

### 11D: Signal Pipeline Math

```
1. Indicator calculations:
   - RSI: Wilder's smoothing (NOT Cutler's) — verify exponential moving average of gains/losses
   - MACD: EMA(12) - EMA(26), signal = EMA(9) of MACD line
   - Bollinger Bands: SMA(20) ± 2σ, bb_position = (price - lower) / (upper - lower)
   - ATR: Wilder's smoothing of True Range

2. Signal confidence aggregation:
   - Multiple signals → weighted combination clamped to [0, 1]
   - ML penalty: < 0.5 rejects signal, < 1.0 reduces quantity proportionally
   - Regime penalty: crisis → 50% size, high_vol → 75% size

3. Feature vector correctness:
   - 18 features, indices immutable (changing silently corrupts all ML models)
   - Nullable features (13-17) can be NaN; non-nullable clipped to bounds
   - Online/offline parity: byte-identical output (test_parity.py)
```

### Severity for Phase 11

- **CRITICAL**: Wrong PnL formula, wrong Decimal usage in money path
- **HIGH**: Wrong sizing formula, wrong risk metric, wrong indicator math
- **MEDIUM**: Missing edge case handling, wrong annualization factor
- **LOW**: Documentation doesn't match formula comment

## Phase 12: Indian Market Specifics Audit

Verify all India-specific trading rules, market hours, and regulatory compliance.

### 12A: Market Hours & Sessions

```
Verify all time-based logic uses IST (Asia/Kolkata, UTC+5:30, NO DST):

1. Market sessions:
   - Pre-open: 09:00-09:08 IST (random close in 09:08-09:15)
   - Normal trading: 09:15-15:30 IST
   - Post-market: 15:40-16:00 IST
   - Location: daily_orchestrator.py phase transitions
   - Check: All times hardcoded as IST, not UTC offset

2. Celery beat schedules:
   - All crontab entries use IST hours
   - Location: services/worker/src/celery_app.py
   - Check: No UTC times in beat schedule

3. OHLCV candle boundaries:
   - 1m candles: 09:15:00-09:15:59, etc.
   - Daily candle: 09:15-15:30 IST
   - Check: First candle starts at 09:15, not 09:00

4. Holidays:
   - NSE holidays list: services/worker/src/tasks/nse_holidays.py
   - Check: Current year holidays included, holiday guard in daily_orchestrator
```

### 12B: NSE/BSE Trading Rules

```
1. Circuit limits:
   - Individual stock: ±2%, ±5%, ±10%, ±20% (based on stock category)
   - Index MWCB: 10%/15%/20% from opening price
   - Location: packages/chetak-risk-common/checks.py (CircuitLimitCheck)
   - Location: services/strategy-engine/src/services/mwcb_monitor.py
   - Check: Opening price is set correctly, percentages match NSE rules

2. Lot sizes:
   - FnO: Instrument-specific (NIFTY=25, BANKNIFTY=15, stocks vary)
   - Location: packages/chetak-risk-common/checks.py (LotSizeCheck)
   - Check: Lot size lookup from instruments table, not hardcoded

3. Tick sizes:
   - Equity: ₹0.05 (5 paisa)
   - FnO: ₹0.05
   - Check: Order prices rounded to tick size before submission

4. Product types:
   - MIS (intraday, auto-squareoff), CNC (delivery), NRML (overnight FnO)
   - Location: chetak_models/enums.py:ProductType
   - Check: MIS squareoff before 15:15 IST, NRML margin check
```

### 12C: SEBI Compliance

```
1. algo_id on all orders:
   - SEBI mandate: Every algo order must carry unique algo_id
   - Location: OMS guard chain (AlgoIdGuard)
   - Check: Orders without algo_id are REJECTED, never reach broker

2. OTR monitoring:
   - SEBI limit: OTR < 50
   - Location: services/worker/src/tasks/compliance_tasks.py (sentinel)
   - Check: Monitored per algo_id, breach triggers alert

3. Audit trail:
   - Every order action logged with timestamp, user, reason
   - Location: services/backend/src/core/audit.py → Kafka audit-events
   - Check: Audit log includes order_id, action, timestamp, user_id

4. Kill switch mandate:
   - Exchange can trigger kill switch on brokers
   - Platform kill switch must squareoff all positions
   - Location: oms/guards/kill_switch.py + communication/kill_switch_sync.py
   - Check: Kill switch is bidirectional, persisted, and triggers squareoff
```

### 12D: Currency & Formatting

```
1. All prices in INR (₹), never USD ($)
   - Check: Frontend formatINR() uses en-IN locale
   - Check: No $ symbol anywhere in display code

2. Indian number formatting:
   - ₹1,00,000 (lakh), ₹1,00,00,000 (crore)
   - Location: services/frontend/src/lib/formatters.ts
   - Check: formatINR, formatCompact use Indian grouping

3. Database prices:
   - NUMERIC(15,2) in DB
   - avg_price_paisa in some APIs → divide by 100 for display
   - Check: No double-conversion (paisa→rupees→paisa)
```

### Severity for Phase 12

- **CRITICAL**: SEBI compliance gap (missing algo_id, OTR unchecked)
- **HIGH**: Wrong market hours, wrong circuit limits, wrong lot sizes
- **MEDIUM**: Formatting issues ($ instead of ₹), holiday list stale
- **LOW**: Minor IST offset inconsistencies in non-critical paths

## Phase 13: Functional Correctness Audit

End-to-end verification of each major feature path.

### 13A: Order Flow (Critical Path)

```
Trace complete order lifecycle:

1. Signal generation:
   strategy.on_tick(tick) → Signal(direction, confidence) → signal_service.handle_signal()
   Check: Confidence clamped [0,1], direction is BUY/SELL/HOLD

2. Order creation:
   signal → adaptive_sizer → pre_trade_validator → OrderRequest
   Check: Quantity > 0, price > 0, algo_id set, product_type set

3. Order submission:
   order_publisher.publish() → Redis orders:new → OMS subscriber
   Check: All fields serialized (14 fields), orjson encoding

4. OMS guard chain:
   11 guards in sequence → accept/reject
   Check: Short-circuit on first failure, rejection reason logged

5. Broker execution:
   ExecutionAdapter.place_order() → broker API → order_id
   Check: Retry on timeout, rate limit respected

6. Fill processing:
   broker webhook → orders:updates → fill_tracker → position update → PnL
   Check: Decimal arithmetic, partial fill handling, overfill rejection

7. Event publishing:
   OrderPlacedEvent, OrderFilledEvent → Kafka trading.events.orders
   Check: Durable publish (not fire_and_forget)
```

### 13B: Tick Pipeline (Performance Path)

```
Trace tick from broker to strategy:

1. Broker WebSocket → adapter.on_tick() → NormalizedTick
   Check: All 8 metadata fields populated, price > 0

2. NormalizedTick → deviation check → dedup → dispatcher
   Check: Deviation threshold configurable per symbol, regime-aware

3. dispatcher → gRPC → brain tick consumer → tick_evaluation
   Check: gRPC streaming, batched if needed, < 1ms latency target

4. tick_evaluation → regime_detector → ml_check → strategy.on_tick()
   Check: Pipeline order correct, each step < 100μs

5. strategy.on_tick() → Signal → order pipeline (see 13A)
   Check: Strategy can return None (no signal), no error
```

### 13C: Daily Lifecycle (Operational Path)

```
Trace each of the 6 orchestrator phases:

1. _pre_market() (09:00):
   - Reload strategies from DB ✓
   - Reset regime_detector ✓
   - Reset correlation_monitor ✓
   - Reset trade_journal ✓
   - Warm indicators ✓
   Check: Each step in try/except, failures don't cascade

2. _pre_open() (09:00):
   - Pre-open auction simulation
   - MWCB opening price setup
   Check: Opening price sourced from Redis tick or first-tick fallback

3. _market_open() (09:15):
   - Start gRPC tick consumer
   - Begin tick evaluation loop
   Check: Consumer connects, ticks flow, strategies evaluate

4. _eod() (15:15):
   - Record PnL BEFORE squareoff
   - Execute squareoff (cancel orders, close positions)
   - Snapshot positions to Redis
   Check: PnL recorded before positions change, squareoff timeout

5. _post_market() (15:30):
   - Stop gRPC consumer
   - Flush performance_store
   - Persist trade_journal
   Check: Clean shutdown, no data loss

6. _overnight() (15:45):
   - Maintenance tasks
   Check: Non-critical, failures logged but don't block next day
```

### 13D: Kill Switch (Safety Path)

```
Trace kill switch activation:

1. Trigger: API POST → Redis killswitch:state → both engine + OMS
2. OMS: Reject all new orders immediately
3. Engine: Cancel all pending orders via orders:cancel
4. Engine: Squareoff all open positions
5. Engine: Stop tick evaluation
6. Persist: Kill switch state survives restart
7. Resume: API POST → unlock → engine resumes

Check each step:
- Bidirectional (engine can trigger, OMS can trigger)
- Per-strategy kill switch also works (killswitch:strategy channel)
- Kill switch survives container restart
- Fill fence: fills received AFTER kill switch are still processed (don't lose money)
```

### 13E: ML Pipeline (Intelligence Path)

```
1. Feature computation: tick → FeatureComputer → 18-dim vector
2. Drift detection: PSI comparison with reference distribution
3. Anomaly detection: Mahalanobis distance from training distribution
4. Model inference: champion model → probability → confidence
5. Penalty application: ml_penalty < 0.5 → reject, < 1.0 → reduce size

Check:
- Feature indices immutable
- Drift triggers retrain (not just alert)
- Anomaly uses correct threshold for dimensionality
- Model accuracy tracked and compared (champion vs challenger)
```

### Severity for Phase 13

- **CRITICAL**: Order flow gap (orders created but not submitted, fills lost)
- **HIGH**: Lifecycle gap (phase skipped, recovery fails)
- **MEDIUM**: ML pipeline gap (drift undetected, wrong threshold)
- **LOW**: Minor flow inefficiency (unnecessary step, extra latency)

## Phase 14: Feasibility & Scalability Audit

Assess system capacity, bottlenecks, and production readiness.

### 14A: Throughput Analysis

```
1. Tick ingestion capacity:
   - Target: 50,000 ticks/sec (50 symbols × 1000 ticks/sec)
   - Bottleneck: gRPC streaming, Kafka batch size, Redis pub/sub fan-out
   - Check: Batch sizes configured, compression enabled (lz4)

2. Order throughput:
   - Target: 100 orders/sec (across all strategies)
   - Bottleneck: 11-guard pipeline, Redis pub/sub, broker rate limits
   - Check: Guard pipeline < 1ms total, broker rate limiter configured

3. OHLCV aggregation:
   - Target: 1-minute candles for 50+ symbols within 5 seconds
   - Bottleneck: TimescaleDB bulk insert, asyncpg pool size
   - Check: Pool size >= 5, bulk insert used (not row-by-row)
```

### 14B: Latency Budget

```
Total tick-to-order latency budget: < 10ms

| Stage | Budget | Actual (measure) |
|-------|--------|-------------------|
| Broker WS → NormalizedTick | < 1ms | Check adapter parsing |
| Deviation check + dedup | < 0.5ms | Check processor pipeline |
| gRPC to brain | < 1ms | Check network latency |
| Regime + ML check | < 2ms | Check model inference |
| Strategy evaluation | < 2ms | Check on_tick() complexity |
| Position sizing | < 0.5ms | Check Kelly + ML adjust |
| Order publish to Redis | < 1ms | Check serialization |
| OMS guard chain | < 1ms | Check 11 guards |
| Broker API call | < 500ms | External (not controllable) |
```

### 14C: Memory & Resource Usage

```
1. Docker resource limits:
   - Verify all containers have memory + CPU limits
   - Check: No container uses > 80% of its limit in normal operation
   - Reference: infrastructure/CLAUDE.md Resource Limits table

2. Redis memory:
   - maxmemory 1gb, allkeys-lru eviction
   - Check: DB 1 (ticks) doesn't grow unbounded, TTLs set
   - Check: DB 5 (OMS) heartbeats have TTL (8s)

3. Kafka retention:
   - Check: Topic retention configured (not unlimited)
   - Check: Consumer groups have reasonable lag

4. TimescaleDB:
   - Hypertable compression enabled after 7 days
   - Check: Compression policies active, chunk size appropriate
```

### 14D: Failure Modes

```
1. Single point of failure analysis:
   - Redis down → Orders fail (critical)
   - Kafka down → Events lost but orders via Redis still work
   - TimescaleDB down → Writes fail, reads from Redis cache
   - Check: Each failure mode has graceful degradation

2. Recovery time:
   - Engine restart → Position recovery from Redis (target: < 5s)
   - DB reconnect → Exponential backoff (target: < 30s)
   - Broker disconnect → Auto-reconnect + token refresh
   - Check: Recovery procedures tested, timeout configured

3. Data loss scenarios:
   - Redis crash → Tick data lost (acceptable), positions recoverable from DB
   - Kafka crash → Events buffered in outbox, retried on recovery
   - Check: Outbox pattern covers all critical events
```

### Severity for Phase 14

- **CRITICAL**: Unbounded memory growth, missing backpressure, no recovery path
- **HIGH**: Latency budget exceeded, resource limit missing, single point of failure unmitigated
- **MEDIUM**: Suboptimal configuration, unnecessary resource usage
- **LOW**: Performance optimization opportunity

---

# TIER D: VISUALIZATION (Phases 15-16)

## Phase 15: Architecture & Flow Diagrams

Generate Mermaid diagrams for all major system flows. Output as code blocks in the audit report.

### 15A: System Architecture Overview

```mermaid
graph LR
    subgraph "Data Ingestion (Pod 4: Scout)"
        BrokerWS[Broker WebSocket] --> FP[Feed Processor]
        FP --> Kafka[Herald/Kafka]
        FP --> gRPC[gRPC Stream]
    end
    subgraph "Strategy Engine (Pod 6: Brain)"
        gRPC --> TE[Tick Evaluator]
        TE --> SS[Signal Service]
        SS --> OP[Order Publisher]
    end
    subgraph "OMS (Pod 5: Forge)"
        OP --> |Redis orders:new| GP[Guard Pipeline]
        GP --> EA[Execution Adapter]
        EA --> |Broker API| Broker[Broker]
    end
    subgraph "Storage"
        Kafka --> HW[Historical Writer]
        HW --> DB[(Vault/TimescaleDB)]
        GP --> |Events| Kafka
    end
```

### 15B: Order Flow Diagram

Generate detailed sequence diagram showing:
1. Signal → Order → Broker → Fill → PnL update
2. Include all Redis channels, Kafka topics, and DB writes
3. Mark synchronous vs asynchronous steps

### 15C: Daily Lifecycle Timeline

Generate Gantt chart showing:
1. All 6 daily phases with IST timestamps
2. Celery beat tasks overlaid on timeline
3. Market sessions (pre-open, normal, post-market)

### 15D: Data Flow Diagram

Generate diagram showing:
1. All Redis DB allocations (DB 0-5) with key patterns
2. All Kafka topics with producers and consumers
3. All gRPC services
4. Database schemas and tables

### 15E: Kill Switch Flow

Generate sequence diagram showing:
1. Kill switch trigger → propagation → squareoff → persist
2. Both directions (API-triggered and exchange-triggered)
3. Per-strategy kill switch variant

### 15F: ML Pipeline Flow

Generate diagram showing:
1. Feature computation → drift check → anomaly → inference → penalty
2. Training loop: data → features → purged CV → model selection → deploy
3. Champion/challenger model switching

### Diagram Output

For each diagram:
1. Generate Mermaid syntax in code blocks
2. Verify diagram compiles (no syntax errors)
3. Include in audit report under "Architecture Diagrams" section
4. Optionally generate via Figma MCP if available

## Phase 16: Market Lifecycle Feature Matrix

Track every platform feature across the 6 daily lifecycle phases.

### 16A: Feature × Phase Matrix

Generate a comprehensive matrix showing which features are active in which lifecycle phase:

```
| Feature | Pre-Market | Pre-Open | Market Open | EOD | Post-Market | Overnight |
|---------|-----------|----------|-------------|-----|-------------|-----------|
| Tick ingestion | ✗ | ✗ | ✓ | ✓ (until 15:15) | ✗ | ✗ |
| Strategy evaluation | ✗ | ✗ | ✓ | ✗ | ✗ | ✗ |
| Order submission | ✗ | ✗ | ✓ | ✗ (reject) | ✗ | ✗ |
| Kill switch | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| ...etc for ALL features... |
```

### 16B: Feature Categories to Track

```
1. Data Pipeline:
   - Tick ingestion (broker WS)
   - OHLCV aggregation (1m/5m/15m/1h/daily)
   - Historical data backfill
   - Instrument sync
   - Data quality monitoring

2. Trading:
   - Strategy evaluation
   - Signal generation
   - Position sizing (Kelly/ML-adjusted)
   - Order submission
   - Fill processing
   - PnL tracking

3. Risk:
   - Pre-trade validation (11 guards)
   - Kill switch (global + per-strategy)
   - OTR monitoring
   - Margin checking
   - Circuit limit checking
   - Daily loss limit

4. ML Pipeline:
   - Feature computation
   - Drift monitoring
   - Anomaly detection
   - Model inference
   - Accuracy tracking
   - Auto-retrain (Celery task)

5. Infrastructure:
   - OMS heartbeat
   - Broker token refresh
   - Redis connection monitoring
   - Kafka consumer health
   - DB connection pool

6. Observability:
   - Prometheus metrics
   - Kafka audit events
   - Trade journal
   - Performance tracking
   - Daily P&L publisher

7. Regime Intelligence:
   - RegimeDetector (HMM/Hurst/SectorRotation)
   - Regime state publishing
   - Deviation threshold scaling
   - Position size adjustment

8. Parity & Simulation:
   - Backtesting (event-driven/vectorized)
   - Walk-forward optimization
   - Stress testing
   - Monte Carlo simulation
   - Live vs backtest parity tracking
```

### 16C: Feature Wiring Verification

For each feature in the matrix:
1. Identify the **activation point** (where it starts in code)
2. Identify the **deactivation point** (where it stops)
3. Verify the phase transition triggers start/stop correctly
4. Flag any features that are "always on" but should be phase-gated
5. Flag any features that are "never on" (dormant code)

### 16D: System Service × Feature Matrix

```
| Feature | Scout | Forge | Brain | Rider | Guru | Arena | Sentinel | Scribe | Visor |
|---------|-------|-------|-------|-------|------|-------|----------|--------|-------|
| Tick ingestion | ✓ primary | relay | ✓ consumer | writer | | | | | display |
| Order flow | | ✓ OMS | ✓ publisher | | | | | events | display |
| ...etc... |
```

This matrix shows which services participate in each feature, enabling quick identification of:
- Single points of failure
- Services with too many responsibilities
- Features spanning too many services (fragility risk)

### Output Format

Generate all matrices as Markdown tables in the audit report. Include:
1. Feature × Phase matrix (lifecycle view)
2. Feature × Service matrix (architecture view)
3. Feature activation/deactivation points (wiring view)
4. Dormant feature list (features coded but not active)

---

# TIER E: CONTEXT7 LIBRARY VERIFICATION (Phase 17)

## Phase 17: Context7 Library & Dependency Audit

Use the Context7 MCP tools (`resolve-library-id` + `query-docs`) to verify the platform's library usage against up-to-date documentation. Catches deprecated APIs, incorrect usage patterns, missing best practices, and version-specific gotchas.

**Why this phase exists**: Chetak uses 40+ libraries across Python and TypeScript. Library APIs change across versions — a pattern that works in v4 may be deprecated in v5. Context7 provides live documentation lookup to catch these mismatches without manual doc-reading.

### 17A: Python Backend Libraries (Critical)

For each library below, use Context7 to resolve the library ID, then query for the specific usage patterns found in the codebase:

```
1. FastAPI (forge, brain, arena, scout):
   Context7 query: "FastAPI lifespan events, dependency injection, middleware patterns"
   Verify against codebase:
   - services/backend/src/main.py — lifespan context manager pattern
   - services/backend/src/api/deps.py — Depends() injection
   - Check: Using modern lifespan (not deprecated @app.on_event)
   - Check: Proper async dependency cleanup

2. Pydantic v2 (all Python services):
   Context7 query: "Pydantic v2 model_validator, field_validator, ConfigDict"
   Verify against codebase:
   - All request/response models in api/v1/endpoints/
   - packages/chetak-models/ shared models
   - Check: Using v2 syntax (model_validator not @validator)
   - Check: ConfigDict not inner class Config
   - Check: Field() not Field(...) for required fields

3. SQLAlchemy / asyncpg (forge):
   Context7 query: "asyncpg connection pool, prepared statements, COPY protocol"
   Verify against codebase:
   - services/backend/src/repositories/postgres.py
   - Check: Pool creation with proper min/max sizes
   - Check: Using parameterized queries ($1, $2), never f-strings
   - Check: COPY protocol for bulk inserts (historical writer)

4. Celery (rider, guru, sentinel):
   Context7 query: "Celery beat schedule crontab, task routing, chain/group"
   Verify against codebase:
   - services/worker/src/celery_app.py — beat schedule format
   - services/worker/src/tasks/ — task definitions
   - Check: Using crontab() not timedelta for scheduled tasks
   - Check: Task routes match queue names
   - Check: asyncio.run() in tasks (not get_event_loop())

5. Redis / aioredis (all services):
   Context7 query: "redis-py async, connection pool, pub/sub, streams"
   Verify against codebase:
   - packages/chetak-infra-common/ — RedisManager
   - Check: Using redis.asyncio (not deprecated aioredis standalone)
   - Check: Pub/sub uses proper async iteration
   - Check: Connection pooling (not new connection per operation)

6. aiokafka (scout, rider):
   Context7 query: "aiokafka producer batching, consumer group, manual commit"
   Verify against codebase:
   - packages/chetak-infra-common/ — KafkaProducerManager
   - services/worker/src/projections/ — consumer
   - Check: Manual commit (not auto-commit for critical events)
   - Check: Producer batching + lz4 compression
   - Check: Consumer error handling + DLQ

7. numpy (chetak-features, chetak-strategies, guru):
   Context7 query: "numpy float32 arrays, vectorized operations, copy vs view"
   Verify against codebase:
   - packages/chetak-features/src/ — FeatureComputer
   - Check: Using np.float32 (not float64) for feature vectors
   - Check: No accidental copies in hot path
   - Check: Version constraint (numpy>=1.26 for reproducibility)

8. gRPC / grpcio (scout ↔ brain):
   Context7 query: "grpc python async server, streaming, keepalive, interceptors"
   Verify against codebase:
   - services/feed-processor/src/grpc/ — server
   - services/strategy-engine/src/communication/grpc_tick_consumer.py — client
   - Check: Using grpc.aio (async variant)
   - Check: Keepalive configured for long-lived streams
   - Check: Proper channel close on shutdown
```

### 17B: Python ML Libraries

```
9. scikit-learn (guru, chetak-strategies):
   Context7 query: "sklearn cross-validation, pipeline, scoring metrics"
   Verify against codebase:
   - services/worker/src/tasks/ml_tasks.py
   - Check: PurgedTimeSeriesCV not standard KFold (financial data leakage)
   - Check: Proper scoring (Brier score, log loss, not just accuracy)

10. XGBoost / LightGBM / CatBoost (guru):
    Context7 query: "xgboost early stopping, categorical features, GPU training"
    Verify against codebase:
    - services/worker/src/tasks/ml_tasks.py — ModelTrainerRegistry
    - Check: Early stopping configured
    - Check: eval_metric matches task (binary classification)
    - Check: Thread safety for concurrent training

11. Optuna (guru):
    Context7 query: "optuna Bayesian optimization, pruning, storage backend"
    Verify against codebase:
    - services/worker/src/tasks/ml_tasks.py — BayesianHyperOptimizer
    - Check: Using TPE sampler (not random)
    - Check: Pruning enabled for early stopping
    - Check: Study storage (in-memory OK for single worker)
```

### 17C: TypeScript Frontend Libraries

```
12. React 19 (visor):
    Context7 query: "React 19 use hook, server components, concurrent features"
    Verify against codebase:
    - services/frontend/src/ — all components
    - Check: Not using deprecated lifecycle methods
    - Check: Proper Suspense boundaries for async
    - Check: StrictMode enabled in development

13. TanStack Query v5 (visor):
    Context7 query: "TanStack Query v5 useQuery, useMutation, queryClient"
    Verify against codebase:
    - services/frontend/src/api/ — query hooks
    - Check: Using v5 API (not v4 deprecated patterns)
    - Check: Proper staleTime/gcTime configuration
    - Check: Error boundaries for query failures

14. Zustand v5 (visor):
    Context7 query: "Zustand v5 create store, subscriptions, devtools"
    Verify against codebase:
    - services/frontend/src/stores/ — 9 stores
    - Check: Using v5 create() pattern
    - Check: No unnecessary re-renders (selector pattern)
    - Check: Cross-store access via getState() not hooks

15. Vite 6 (visor):
    Context7 query: "Vite 6 configuration, proxy setup, build optimization"
    Verify against codebase:
    - services/frontend/vite.config.ts
    - Check: Proxy configuration for /api routes
    - Check: Build optimization (tree-shaking, code splitting)
    - Check: Environment variable handling (import.meta.env)

16. Tailwind CSS v4 (visor):
    Context7 query: "Tailwind CSS v4 configuration, dark mode, custom utilities"
    Verify against codebase:
    - services/frontend/src/styles/globals.css
    - Check: v4 CSS-first configuration (not tailwind.config.js)
    - Check: Dark mode using CSS variables
    - Check: Custom theme tokens for Indian market colors
```

### 17D: Infrastructure Libraries

```
17. Docker Compose (infrastructure):
    Context7 query: "Docker Compose profiles, healthchecks, depends_on conditions"
    Verify against codebase:
    - infrastructure/docker/docker-compose.yml
    - Check: Healthchecks on all services
    - Check: depends_on conditions (not just service names)
    - Check: Profile usage for optional services

18. TimescaleDB (vault):
    Context7 query: "TimescaleDB hypertable compression, continuous aggregates, retention"
    Verify against codebase:
    - infrastructure/timescaledb/init.sql
    - Check: Compression policies on hypertables
    - Check: Chunk interval matches query patterns
    - Check: Retention policies for old data

19. Prometheus client (all Python services):
    Context7 query: "prometheus_client python, multiprocess mode, custom collectors"
    Verify against codebase:
    - services/*/src/metrics.py
    - Check: PROMETHEUS_MULTIPROC_DIR for Celery workers
    - Check: No duplicate metric names across services
    - Check: Histogram buckets appropriate for latency measurement
```

### 17E: Broker SDK Verification

```
20. Fyers API v3:
    Context7 query: "fyers_apiv3 websocket, order placement, historical data"
    Verify against codebase:
    - services/feed-processor/src/broker_adapters/fyers_adapter.py
    - Check: WebSocket reconnection handling
    - Check: Order response parsing
    - Check: Rate limit compliance

21. python-telegram-bot v20.7:
    Context7 query: "python-telegram-bot v20 async, handlers, conversation"
    Verify against codebase:
    - services/telegram-bot/src/bot.py
    - Check: Using v20 async patterns (not v13 blocking)
    - Check: Proper handler registration
    - Check: Error handling in handlers
```

### 17F: Deprecation Scan

```
After all library checks, compile a deprecation report:

1. For each library, check if the version in requirements.txt has known deprecations
2. Cross-reference Context7 migration guides for:
   - Pydantic v1 → v2 patterns still lingering
   - FastAPI deprecated event handlers
   - SQLAlchemy 1.4 → 2.0 patterns
   - React class components or legacy lifecycle methods
   - Zustand v4 → v5 API changes

3. Output format:
   | Library | Our Version | Latest | Deprecated APIs Found | Migration Effort |
   |---------|-------------|--------|----------------------|-----------------|
   | FastAPI | 0.109 | 0.115 | @app.on_event (if any) | Low |
   | ... | ... | ... | ... | ... |
```

### Context7 Execution Protocol

```
For each library check:
1. Call resolve-library-id with library name
2. Call query-docs with the resolved ID + specific usage query
3. Compare Context7 response with actual codebase patterns (grep)
4. Flag any mismatches as:
   - CRITICAL: Deprecated API in money/order path
   - HIGH: Deprecated API in active code path
   - MEDIUM: Suboptimal pattern (works but not recommended)
   - LOW: Cosmetic (style difference from docs)

Rate limiting: Max 3 Context7 calls per library to stay within tool limits.
Prioritize: Backend (1-8) > ML (9-11) > Frontend (12-16) > Infra (17-19) > Broker (20-21)
```

### Severity for Phase 17

- **CRITICAL**: Using API removed in current version, security vulnerability in dependency
- **HIGH**: Using deprecated API that will break on next upgrade, missing best practice in money path
- **MEDIUM**: Suboptimal pattern, missing recommended configuration
- **LOW**: Style difference from docs, unused import from library

---

# EXECUTION GUIDE

## Running the Full Audit

```
1. Create tasks for all 17 phases
2. Dispatch parallel agents:
   - Agent 1: Phases 1, 3 (docs, config)
   - Agent 2: Phase 2 (architecture — money-critical, needs careful review)
   - Agent 3: Phases 4, 5 (QCLAW, depth)
   - Agent 4: Phases 9, 10 (OOP/SOLID, patterns)
   - Agent 5: Phases 11, 12 (quant, Indian market)
   - Agent 6: Phases 13, 14 (functional, feasibility)
3. Run Phase 6 directly (tests — need shell access)
4. After all agents: Phase 7 (memory sync)
5. After all agents: Phases 15, 16 (diagrams, matrices — need all findings)
6. Final: Phase 8 (compile report with all 16 phase results)
```

## Running Quick Audits

```
# Infrastructure only (weekly, ~5 min)
Phases 1-8 only — same as original audit

# Design quality (after refactoring)
Phases 9-10 only — OOP/SOLID + patterns

# Pre-live trading (before enabling live mode)
Phases 2, 11, 12, 13 — architecture + quant + Indian market + functional

# Monthly comprehensive
All 17 phases — full report with diagrams and matrices
```

## Agent Assignments

| Phase(s) | Recommended Agent | Why |
|----------|------------------|-----|
| 1 | platform-auditor | Docs vs code matching |
| 2 | trading-systems-reviewer | Money-loss prevention expertise |
| 3 | Explore | File path validation |
| 4, 5 | compliance-reviewer | QCLAW + implementation depth |
| 6 | Direct (Bash) | Needs shell access for test runs |
| 7 | Direct | Memory file updates |
| 8 | Direct | Report compilation |
| 9 | superpowers:code-reviewer | OOP/SOLID code quality |
| 10 | feature-dev:code-explorer | Design pattern analysis |
| 11 | trading-systems-reviewer | Quant finance correctness |
| 12 | compliance-reviewer | SEBI + market rules |
| 13 | feature-dev:code-explorer | End-to-end flow tracing |
| 14 | performance-analyzer | Throughput + latency analysis |
| 15 | Direct | Mermaid diagram generation |
| 16 | Direct | Matrix compilation |
| 17 | Direct | Context7 MCP tool access for resolve-library-id + query-docs |
