# Chetak System Principles & Design Rationale

> How all pieces compose together — defense-in-depth, quant principles, Indian market rules, and system design patterns.
>
> **Audience:** Claude agents + human developers. Read alongside `TECHNICAL_SPEC.md` (module reference) and `DATA_FLOWS.md` (wiring).

---

## 1. Defense-in-Depth Order Path

Every order passes through **three independent safety layers** before reaching the broker. Each layer operates with different failure assumptions and time horizons.

### Layer 1: Engine Pre-Trade (< 0.1 ms, inline)

**Location:** `strategy-engine/src/risk/pre_trade_validator.py`

Runs synchronously inside the tick loop, between signal generation and order publish. Zero network latency — pure arithmetic on local state.

```
Signal → ML Safety Gate → Adaptive Sizing → Combined Penalty → PreTradeValidator → Publish
```

**6 checks, cheapest first:**

| # | Check | Cost | Threshold | Rationale |
|---|-------|------|-----------|-----------|
| 1 | Quantity > 0 | O(1) | Hard | Catches sizing edge cases (penalty rounds to 0) |
| 2 | Position size | O(1) | `max_position_size` (default 1000) | Prevents concentration in single symbol |
| 3 | Order value | O(1) | ₹5,00,000 | Capital preservation per-order cap |
| 4 | Price deviation | O(1) | 5% equity, 200% options | Rejects stale/erroneous prices |
| 5 | Exposure | O(1) | ₹20,00,000 total | Portfolio-level notional limit |
| 6 | Duplicate | O(log n) | 1s window, `strategy:symbol:side` key | Prevents signal spam → order flood |

**Design choice:** Cheapest checks first so expensive checks never run on obviously bad orders. Options get 200% deviation allowance because option prices legitimately swing 10-50x intraday.

### Layer 2: Engine Risk Monitors (per-tick, async)

**Location:** `strategy-engine/src/risk/realtime_monitor.py`

Runs on every tick in the evaluation loop, before strategy evaluation. Operates on aggregate state — portfolio-level, not per-order.

| Monitor | Trigger | Action | Recovery |
|---------|---------|--------|----------|
| `check_strategy()` | Per-strategy loss > `daily_loss_limit` | `halt_strategy(sid)` — active circuit breaker | Manual reset required |
| `check_portfolio()` | Portfolio drawdown > `max_drawdown_pct` | `halt_engine()` — global stop | Manual reset required |
| `check_portfolio()` | Dead man switch (no ticks for 30s) | Warning log | Auto-recovers on next tick |

**Design choice:** Per-strategy halt (not global) for individual loss breaches. One bad strategy shouldn't stop the entire system. Global halt only for portfolio-level drawdown.

### Layer 3: OMS Guard Chain (1-10 ms, network)

**Location:** `backend/src/oms/gateway.py:submit_order()`

Runs inside OMS, after receiving order via Redis pub/sub. Sequential guard chain — first rejection stops the chain.

| # | Guard | Purpose | Failure Mode |
|---|-------|---------|-------------|
| 1 | Kill switch | Global/per-strategy halt gate | Fail-closed |
| 2 | Algo registry | SEBI algo_id validation (60s cache) | Fail-closed |
| 3 | Idempotency | Duplicate `idempotency_key` (15min TTL) | Fail-closed |
| 4 | RiskLayer3 | Daily limit, max value, duplicate, lot size, circuit | Fail-closed |
| 5 | RiskPipeline | Position concentration (% of capital) | Fail-closed |
| 6 | Quantity > 0 | Final quantity validation | Fail-closed |
| 7 | Wash trade | Same symbol, opposite side within 1s | Fail-closed |
| 8 | Broker rate limit | Token-bucket per broker (5-10 req/s) | Fail-closed |
| 9 | Daily loss guard | Aggregate P&L from Redis < -₹50K | **Fail-open** on missing data |
| 10 | Margin simulator | Derivatives only: delta + margin limits | **Fail-closed** on error |
| 11 | Broker routing | Route to live/paper adapter | N/A |

**Design choices:**
- **Guard 9 is fail-open:** If engine hasn't started (no `engine:daily_pnl` key), OMS allows orders. Better to trade than lock out during engine restart.
- **Guard 10 is fail-closed:** If margin calculation errors, reject the order. Unhedged derivative exposure is too dangerous.
- **Guard order matters:** Kill switch first (O(1) property check) → algo validation → cheap checks → expensive checks (rate limiter, margin sim).
- **`_submit_lock`** serializes the entire guard chain + order creation. Released BEFORE broker routing so parallel broker calls remain possible.

### Cross-Layer Redundancy

| Check | Engine (Layer 1) | OMS (Layer 3) | Why Both? |
|-------|------------------|---------------|-----------|
| Duplicate | `strategy:symbol:side`, 1s | `strategy:symbol:side:qty`, 1s | Engine-side catches before network; OMS-side catches if engine sends duplicates |
| Position size | `max_position_size` | Position concentration | Engine checks absolute qty; OMS checks % of capital |
| Order value | ₹5L cap | Max order value check | Same check, different data sources (engine vs OMS state) |
| Quantity > 0 | After adaptive sizer | After all guards | Catches edge cases at both boundaries |

**This is intentional redundancy, not waste.** If engine is compromised or sends malformed orders, OMS catches them independently.

---

## 2. Signal Processing Pipeline

### Full Signal → Order Flow

```
1. Tick arrives (gRPC from scout)
2. Shared indicators computed (IndicatorEngine.on_tick)
3. Regime detection (RegimeDetector.detect) → CRISIS/HIGH_VOL/TRENDING/LOW_VOL
4. ML safety checks:
   a. DriftMonitor.check() → PSI per feature vs reference
   b. AnomalyDetector.detect() → Mahalanobis distance on feature vector
   c. ml_penalty = combined confidence (0.0-1.0)
5. Correlation monitor updated with new tick price
6. Strategy evaluation (strategy.on_tick(tick)) → Signal or None
7. Signal confidence clamped to [0.0, 1.0]
8. ML gate: if ml_penalty < 0.5 → signal rejected (hard floor)
9. strategy.on_signal(signal) → OrderRequest(quantity=0) [all 8 builtins use default]
10. AdaptiveSizer.compute() → qty from min(kelly, volatility, drawdown_brake)
11. Combined penalty = ml_penalty × regime_penalty × correlation_penalty
12. Final qty = max(1, int(qty × combined_penalty))
13. PreTradeValidator.validate() → 6 checks
14. OrderPublisher.publish_order() → Redis orders:new
```

### Three Sizing Signals (Conservative Minimum)

AdaptiveSizer computes three independent size estimates and takes the **minimum** (most conservative):

**Half-Kelly Fraction:** `f* = (win_rate × avg_win - (1-win_rate) × avg_loss) / avg_win`, halved for variance reduction. Optimal growth rate with reduced drawdown.

**Volatility Scale:** `min(1.0, target_risk% / atr%)`. Targets constant risk per trade regardless of volatility. Low-vol stocks get larger positions; high-vol get smaller.

**Drawdown Brake:** Linear ramp from 1.0 → 0.1 as drawdown goes from 2% → 10%. At max drawdown, position size is 10% of normal. Protects capital during adverse conditions.

```python
combined = min(kelly_scale, vol_scale, dd_scale)  # Most conservative wins
risk_capital = base_capital × combined × target_risk_pct
qty = int(risk_capital / price)
qty = max(0, min(qty, max_position_size))
```

### Multiplicative Penalty Model

Three penalties are multiplied together — never applied sequentially with intermediate `int()` truncation (which cascades to zero):

| Penalty | Range | Source | Effect |
|---------|-------|--------|--------|
| ML | 0.0 - 1.0 | DriftMonitor + AnomalyDetector | < 0.5 rejects signal entirely |
| Regime | 0.5, 0.75, 1.0 | RegimeDetector | CRISIS=50% cut, HIGH_VOL=25% cut |
| Correlation | 0.3 - 1.0 | CorrelationRiskMonitor | High correlation with existing positions → size cut |

**Formula:** `final_qty = max(1, int(base_qty × ml × regime × corr))`

**Example:** 100 shares × 0.8 (ML) × 0.75 (HIGH_VOL) × 0.6 (corr=0.6) = max(1, int(36)) = 36 shares.

---

## 3. Market Regime Awareness

### RegimeDetector Algorithm

**Location:** `packages/chetak-strategies/regime/detector.py` (Q-Logic, pure math)

Per-symbol, per-tick classification:

```
1. Compute ATR (14-period simple average of true ranges)
2. ATR ratio = current_atr / historical_mean_atr (100-tick window)
3. Compute ADX (14-period smoothed directional index, needs 28 bars min)
4. Price vs 50-SMA = (price - sma_50) / sma_50

Classification (order matters):
  if atr_ratio >= 3.0 → CRISIS         (extreme volatility)
  elif adx >= 25.0:
    if price_vs_ma > 0.5% → TRENDING_UP
    elif price_vs_ma < -0.5% → TRENDING_DOWN
  elif atr_ratio >= 1.5 → HIGH_VOL_RANGE (volatile but range-bound)
  else → LOW_VOL_RANGE                  (mean-reversion favorable)
```

**Strategy adaptation:** Regime is injected into strategies as `self._current_regime`. Strategies can (but currently don't need to) adjust behavior based on regime. The sizing penalty handles the main adaptation.

### Correlation Risk Monitor

**Location:** `packages/chetak-strategies/risk/correlation_monitor.py` (Q-Logic, pure math)

Tracks rolling Pearson correlation of tick-by-tick returns across all held symbols:

```
For new signal on symbol X:
  max_corr = max(|correlation(X, Y)| for Y in all_existing_positions)

  if max_corr >= 0.7 → penalty = 0.3  (70% size cut)
  if 0.5 <= max_corr < 0.7 → linear interpolation 1.0 → 0.3
  if max_corr < 0.5 → penalty = 1.0   (no cut)
```

**Design choice:** Using Pearson (linear) correlation, not rank correlation. Sufficient for intraday tick-by-tick returns. Lookback = 100 ticks, minimum 20 samples for valid correlation.

---

## 4. Kill Switch Architecture

### Two Kill Switches, Two Channels

| Switch | Scope | Channel | Redis DB | Direction |
|--------|-------|---------|----------|-----------|
| Global | All strategies, all orders | `killswitch:state` | 5 | Bidirectional (engine ↔ OMS) |
| Per-strategy | Single strategy | `killswitch:strategy` | 2 | OMS → Engine |

### Global Kill Switch Flow

```
Trigger (either side):
  Engine: RealTimeMonitor detects drawdown → halt_engine() → broadcast to killswitch:state
  OMS: API POST /risk/kill-switch/activate → trigger() → callback → broadcast to killswitch:state

Both sides:
  - Filter by source (OMS ignores OMS-sourced, engine ignores engine-sourced) → prevents feedback loop
  - On trigger: block all new orders, engine stops evaluating strategies
  - On reset: resume trading

Reset:
  API POST /risk/kill-switch/deactivate → reset() → callback → broadcast reset
```

### Per-Strategy Kill Switch Flow

```
API POST /risk/strategies/{id}/halt → Redis publish to killswitch:strategy (DB 2)
  → Engine KillSwitchSync._listen_strategy_channel() → halt_strategy(sid)
  → Strategy skipped in tick evaluation loop

API POST /risk/strategies/{id}/resume → Redis publish
  → Engine resume_strategy(sid)
  → Strategy re-enabled
```

### Auto-Reset Rules (Pre-Market)

At 06:00 IST, pre-market phase auto-clears ONLY system/transient halts:
- Cleared: `source="system:shutdown"`, `"eod"`, `"system:post_market"`, `""`, `"Health monitor:*"`
- NOT cleared: `"Daily loss limit breached"`, `"Max drawdown"` — require manual operator reset

**Design choice:** Risk-based halts survive overnight. An operator must consciously reset them after reviewing what happened.

---

## 5. Daily Lifecycle (4 Phases)

### Phase Schedule (IST, No DST)

| Phase | IST Time | Duration | Key Actions |
|-------|----------|----------|-------------|
| PRE_MARKET | 06:00 | 3h 10m | Reload strategies from DB, reset regime/correlation/journal, warm up indicators, load drift reference, auto-clear system halts |
| PRE_OPEN | 09:10 | 5 min | Warm up with historical candles, update tick subscriptions, position recovery from Redis |
| MARKET_OPEN | 09:15 | 6h | Start gRPC tick consumer, evaluate strategies, publish signals, intraday position sync every 15 min |
| EOD | 15:15 | 15 min | Record PnL BEFORE squareoff, cancel pending orders, close all positions (market orders), snapshot positions to Redis |
| POST_MARKET | 15:30 | 6.5h | Stop tick consumer, flush performance store, persist trade journal, save drift reference, position reconciliation |
| OVERNIGHT | 22:00 | 8h | Log daily summary, clear indicator buffers |

### EOD Squareoff Protocol (15:15 IST)

**Critical ordering:** PnL recorded BEFORE squareoff because position state changes after close orders are published.

```
1. Record daily PnL for each strategy (realized + unrealized)
2. Cancel all pending orders (Redis orders:cancel → OMS cancels → orders:cancel_ack)
3. Close all open positions (counter market orders tagged "eod_squareoff")
4. EOD squareoff orders bypass PreTradeValidator (tagged, intentional)
5. Snapshot positions to Redis (engine:positions:snapshot, v2 format)
6. Save performance data to Redis (perf:{strategy_id}:daily_returns)
```

**Fill confirmation is async:** `execute_squareoff()` counts `close_orders_published` (submitted), NOT confirmed fills. Fills arrive later via `fill_processing` loop.

### Pre-Market Isolation Pattern

Each pre-market step is individually wrapped in try/except:

```python
try:
    await self._reload_strategies()
except Exception:
    logger.error("Failed to reload strategies", exc_info=True)
    # Continue — other steps still run

try:
    self._regime_detector.reset()
except Exception:
    logger.error("Failed to reset regime detector", exc_info=True)
    # Continue

# ... 8+ more steps, each independent
```

**New pre-market steps MUST follow this pattern.** One failure must NOT cascade.

---

## 6. Cross-Service Communication Contracts

### Redis Key/Channel Contracts

| Key/Channel | DB | Writer | Reader | TTL | Format |
|-------------|-----|--------|--------|-----|--------|
| `engine:daily_pnl` | 2 | Brain (every 5s) | Forge (DailyLossGuard) | 30s | `str(float)` |
| `engine:positions:snapshot` | 2 | Brain (EOD + periodic) | Brain (startup recovery) | None | JSON v2 |
| `oms:heartbeat` | 5 | Forge (every 3s) | Brain (every 3s check) | 8s | `str(epoch)` |
| `identity:session:{broker}` | 2 | Scout (after login) | Forge (startup + sub) | None | JSON BrokerSession |
| `perf:{sid}:{date}` | 2 | Brain (EOD) | Brain (startup restore) | 90 days | Hash |
| `instruments:{exchange}:{symbol}` | 3 | Syncer (daily 08:30) | Forge + Brain | 2 days | Hash |

### Pub/Sub Channel Contracts

| Channel | DB | Publisher | Subscriber | Delivery | Payload |
|---------|-----|----------|------------|----------|---------|
| `orders:new` | 5 | Brain | Forge | **At-most-once** | JSON OrderRequest |
| `orders:ack` | 5 | Forge | Brain | At-most-once | JSON OrderAck |
| `orders:fill` | 5 | Forge | Brain | At-most-once | JSON fill data |
| `orders:cancel` | 5 | Brain (EOD) | Forge | At-most-once | JSON cancel request |
| `orders:cancel_ack` | 5 | Forge | Brain | At-most-once | JSON {cancelled, failed} |
| `killswitch:state` | 5 | Both (filter by source) | Both | At-most-once | JSON KillSwitchEvent |
| `killswitch:strategy` | 2 | Forge (API) | Brain | At-most-once | JSON {action, strategy_id} |
| `config:strategy_updated` | 2 | Forge (API) | Brain | At-most-once | JSON strategy params |
| `identity:token_refreshed` | 2 | Scout | Forge | At-most-once | JSON {broker, token} |
| `instruments:updated` | 3 | Syncer | Forge mapper | At-most-once | JSON {synced_at, total} |

**All Redis pub/sub is at-most-once delivery.** If subscriber is not listening, messages are lost. This is the most significant architectural limitation.

### Kafka Topic Contracts

| Topic | Writer | Consumer | Delivery | Partitions |
|-------|--------|----------|----------|------------|
| `market-data.ticks` | Scout | HistoricalWriter (rider), Scribe | **At-least-once** | 6 |
| `order-events` | Forge (EventBus) | Scribe (projection) | At-least-once | 3 |
| `trading.events.orders` | Forge (EventPublisher) | Scribe (wired, not live) | At-least-once (durable) | 3 |
| `strategy.signals` | Brain | Workers | At-least-once | 3 |
| `risk.events` | Brain | Workers | At-least-once | 3 |
| `trading.events.risk` | Sentinel (OTR) | Workers | At-least-once | 1 |

**Kafka provides at-least-once delivery** (consumer offsets + broker acks). This is why the order path should eventually migrate from Redis pub/sub to Kafka/Redis Streams (C-08).

---

## 7. SEBI Compliance Framework

### Algo ID Mandate

Every order MUST carry an `algo_id` that maps to an approved entry in `algo_registry` table:

```
Order submitted → AlgoRegistryValidator checks algo_id
  → Not in approved set? → REJECTED (fail-closed)
  → "LEGACY_MANUAL" always allowed (backward compat for manual orders)
  → Approved algo_ids cached for 60s
```

**Database schema:** `algo_registry(algo_id, strategy_name, version, approval_status, exchange_approval_ref, ...)`

**Both services sync on fallback:** Engine (`engine.py:_stamp_algo_id()`) and OMS (`redis_order_subscriber.py`) both use `"LEGACY_MANUAL"` as fallback. Must stay in sync.

### OTR (Order-to-Trade Ratio) Monitoring

**SEBI mandate:** OTR < 50 orders per trade.

**Implementation:** Sentinel container runs `OTRCalculator` in a background loop:

```
Every 60 seconds:
  For each algo_id:
    orders = COUNT(*) from orders WHERE algo_id AND created_at >= today
    trades = COUNT(*) WHERE status = 'filled'
    otr = orders / max(trades, 1)
    if otr >= 50 → ComplianceViolationEvent to Kafka
```

**Alert threshold:** 40 (80% of limit) triggers early warning.

**Current gap:** Alert fires but does NOT auto-halt the algorithm. Operator must manually intervene.

### Audit Trail

| Data Point | Storage | Retention |
|-----------|---------|-----------|
| Order (with algo_id, timestamps) | TimescaleDB `orders` | Indefinite |
| Fill (with fees, fill_price) | TimescaleDB `fills` | Indefinite |
| Risk rejections | Kafka `risk.events` | 7-day topic retention |
| Kill switch events | Kafka `order-events` | 7-day topic retention |
| OTR violations | Kafka `trading.events.risk` | 7-day topic retention |

---

## 8. Design Principles Summary

### Conservative by Default
- Position sizing: minimum of three methods (Kelly, volatility, drawdown brake)
- Penalties: multiplicative (compound, never additive)
- Guards: fail-closed except where fail-open is explicitly justified

### Fail-Open vs Fail-Closed Decision Matrix

| Scenario | Choice | Rationale |
|----------|--------|-----------|
| Kill switch state unknown | Fail-closed | Safety over availability |
| Daily P&L data missing (engine starting) | Fail-open | Don't block legitimate trading on transient absence |
| Margin calculation error (derivatives) | Fail-closed | Unhedged derivative risk too dangerous |
| ML model unavailable | Fail-open (penalty = 1.0) | Trade with reduced confidence, don't stop |
| Correlation data insufficient (<20 samples) | Fail-open (penalty = 1.0) | No correlation data ≠ high correlation |
| Broker rate limit error | Fail-closed | Avoid overwhelming broker API |

### QCLAW Layer Discipline

| Layer | Allowed Imports | Example |
|-------|----------------|---------|
| Q-Logic | `numpy`, `math`, `dataclasses`, `chetak_models` | `RegimeDetector`, `CorrelationRiskMonitor`, `AdaptiveSizer`, `KillSwitch` |
| Q-Adapter | `redis`, `asyncpg`, `aiokafka`, `grpc`, `httpx` | `OrderPublisher`, `KillSwitchSync`, `RedisOrderSubscriber` |
| Q-Command | `fastapi`, `pydantic` | API endpoints |
| Q-Worker | `celery`, `aiokafka` | Beat tasks, projection consumers |

**Critical rule:** Q-Logic MUST have zero infrastructure imports. If you need Redis/Kafka in a Logic class, you're in the wrong layer — use a callback or adapter.

---

## 9. Extension Points

### Adding a New Strategy

```python
# 1. packages/chetak-strategies/builtin/my_strategy.py
@register_strategy("my_strategy")
class MyStrategy(BaseStrategy):
    required_deps = ("model_server",)  # DI dependencies

    async def on_tick(self, tick) -> Signal | None:
        indicators = self._indicator_state or self._indicator_engine.on_tick(tick)
        # ... logic using self.get_param("key", default) ...
        return Signal(symbol=tick.symbol, direction="BUY", confidence=0.8)

# 2. Import in builtin/__init__.py for auto-registration
# 3. Add to DB via API or bootstrap script
```

### Adding a New OMS Guard

```python
# 1. services/backend/src/oms/guards/my_guard.py
class MyGuard:
    async def check(self, request: OrderRequest) -> OrderAck | None:
        if bad_condition:
            return OrderAckFactory.rejected(request, "reason")
        return None  # Allow

# 2. Wire in gateway.py:
#    - Add to __init__(): self._my_guard = MyGuard()
#    - Add to submit_order() guard chain (respect ordering: cheap before expensive)
# 3. Write tests: test_my_guard.py
```

### Adding a New Risk Check

```python
# packages/chetak-risk-common/checks.py
@register_risk_check
class MyRiskCheck(RiskCheck):
    name = "my_check"
    cost = 10  # Higher cost = runs later in pipeline

    def check(self, order: OrderRequest, context: RiskContext) -> RiskCheckResult:
        if context.order_value > max_value:
            return RiskCheckResult(approved=False, check_name=self.name, reason="Too expensive")
        return RiskCheckResult(approved=True, check_name=self.name, reason="")
```
