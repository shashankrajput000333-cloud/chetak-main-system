# Chetak Verification Framework

> How to verify every critical subsystem works correctly — invariants, test patterns, and verification commands.
>
> **Audience:** Claude agents + human developers. For math formulas, see `QUANT_FINANCE_REFERENCE.md`.

---

## 1. Order Path Invariants

These invariants MUST hold at all times. Violation of any one indicates a critical bug.

### 1.1 Signal → Order Invariants

| # | Invariant | How to Verify | Location |
|---|-----------|---------------|----------|
| I-1 | Every signal has confidence in [0.0, 1.0] | `Signal.__init__` clamps via `max(0.0, min(1.0, confidence))` | `chetak-strategies/base.py` |
| I-2 | `on_signal()` never returns `None` for builtin strategies | All 8 builtins use default `BaseStrategy.on_signal()` which returns `OrderRequest(quantity=0)` | `chetak-strategies/base.py` |
| I-3 | ML penalty < 0.5 rejects signal (not reduces quantity) | `signal_service.py:handle_signal()` checks `if ml_penalty < 0.5: return` | `strategy-engine/services/signal_service.py` |
| I-4 | Combined penalty applies as single `int()` (no sequential truncation) | `qty = max(1, int(qty × combined_penalty))` — one multiplication, one truncation | `strategy-engine/services/signal_service.py` |
| I-5 | `publish_order()` return value is always checked | All callers check `if not await publisher.publish_order(order):` | `strategy-engine/communication/order_publisher.py` |
| I-6 | Shared indicators are injected per tick | `strategy._indicator_state = shared_indicators` before strategy eval | `strategy-engine/services/tick_evaluation.py` |

**Test command:**
```bash
cd services/strategy-engine && pytest tests/test_signal_service.py tests/test_pnl_publisher.py -v
cd packages/chetak-strategies && pytest tests/ -v
```

### 1.2 OMS Guard Chain Invariants

| # | Invariant | How to Verify | Location |
|---|-----------|---------------|----------|
| G-1 | Kill switch check is first guard | `submit_order()` starts with `_check_kill_switch()` | `backend/oms/gateway.py` |
| G-2 | Guard chain is under `_submit_lock` | `async with self._submit_lock:` wraps all guards | `backend/oms/gateway.py` |
| G-3 | Lock released before broker routing | Broker call is outside the `async with` block | `backend/oms/gateway.py` |
| G-4 | EOD squareoff bypasses `PreTradeValidator` | Orders tagged `eod_squareoff` skip validation | `strategy-engine/services/signal_service.py` |
| G-5 | RiskLayer3 `daily_count` incremented AFTER all guards pass | Not inside `RiskLayer3.check()` | `backend/oms/gateway.py` |
| G-6 | Idempotency key cleared on broker rejection | `del _idempotency_map[key]` in rejection path | `backend/oms/gateway.py` |
| G-7 | `OrderAckFactory` used for all rejections (never inline `OrderAck(...)`) | Grep: no raw `OrderAck(` in gateway | `backend/oms/models.py` |

**Test command:**
```bash
cd services/backend && pytest tests/test_oms_gateway.py tests/test_daily_loss_guard.py -v
```

### 1.3 Fill Processing Invariants

| # | Invariant | How to Verify | Location |
|---|-----------|---------------|----------|
| F-1 | `_process_fills` supervisor restarts `_fill_loop()` on crash | `run()` wraps `_fill_loop()` in `while True:` with 1s cooldown | `strategy-engine/services/fill_processing.py` |
| F-2 | PnL captured BEFORE `pm.on_fill()` mutates state | `before_qty`, `before_side`, `entry_price` read first | `strategy-engine/services/fill_processing.py` |
| F-3 | Partial fills record PnL | `close_qty = before_qty - after_qty` for partial reduction | `strategy-engine/services/fill_processing.py` |
| F-4 | Side flips record PnL | Flipped position PnL recorded for the closed portion | `strategy-engine/services/fill_processing.py` |
| F-5 | Fill tracker validates `fill_qty > 0` | `record_fill()` rejects zero/negative fills | `backend/oms/lifecycle/fill_tracker.py` |
| F-6 | Fill tracker deduplicates by `broker_fill_id` | `_fill_ids` set prevents double-counting | `backend/oms/lifecycle/fill_tracker.py` |
| F-7 | Overfill logged as WARNING | Total fills > ordered quantity triggers warning | `backend/oms/lifecycle/fill_tracker.py` |

**Test command:**
```bash
cd services/backend && pytest tests/test_fill_tracker.py -v
cd services/strategy-engine && pytest tests/test_fill_processing.py -v
```

### 1.4 State Machine Invariants

```
Order State Machine (valid transitions):
  NEW → SUBMITTED | REJECTED | PARTIAL | FILLED
  SUBMITTED → PARTIAL | FILLED | CANCELLED | REJECTED
  PARTIAL → FILLED | CANCELLED | REJECTED

Invalid transitions (must raise/log):
  FILLED → anything
  CANCELLED → anything
  REJECTED → anything (terminal states)
```

**Verification:**
```bash
cd services/backend && pytest tests/test_order_lifecycle.py -v
```

---

## 2. Quant Math Verification

### 2.1 PnL Arithmetic

**Invariant:** `realized_pnl(entry, close, qty, is_long=True) = (close - entry) × qty`

```python
# Verify:
from chetak_analytics_common.fill_math import realized_pnl
from decimal import Decimal

# Long profit
assert realized_pnl(Decimal("100"), Decimal("110"), 10, True) == Decimal("100")
# Long loss
assert realized_pnl(Decimal("100"), Decimal("90"), 10, True) == Decimal("-100")
# Short profit
assert realized_pnl(Decimal("100"), Decimal("90"), 10, False) == Decimal("100")
# Short loss
assert realized_pnl(Decimal("100"), Decimal("110"), 10, False) == Decimal("-100")
```

**Test command:**
```bash
cd packages/chetak-analytics-common && pytest tests/test_fill_math.py -v
```

### 2.2 Adaptive Sizer Properties

**Property:** `AdaptiveSizer.compute()` result is always in `[0, max_position_size]`.

```python
# Boundary tests:
sizer = AdaptiveSizer(base_capital=1_000_000.0)

# Zero price → qty = 0
assert sizer.compute(price=0) == 0

# Extreme drawdown → qty ≈ 10% of normal
qty_normal = sizer.compute(price=100, current_drawdown_pct=0)
qty_stress = sizer.compute(price=100, current_drawdown_pct=10)
assert qty_stress <= qty_normal * 0.15  # ~10% with some rounding tolerance

# Respects max_position_size
assert sizer.compute(price=0.01, max_position_size=50) <= 50
```

### 2.3 Correlation Penalty Properties

**Property:** `get_penalty()` returns value in [0.3, 1.0].

```python
# No positions → 1.0 (no penalty)
assert monitor.get_penalty("RELIANCE", {}) == 1.0

# High correlation → 0.3 (max penalty)
# Feed 100+ ticks of identical returns for two symbols
for i in range(150):
    monitor.update("A", 100 + i)
    monitor.update("B", 200 + 2*i)  # Perfectly correlated
penalty = monitor.get_penalty("A", {"strat1": ["B"]})
assert penalty <= 0.35  # Should be near 0.3
```

### 2.4 PSI Drift Detection

**Property:** PSI = 0 when reference == current distribution.

```python
from chetak_features.drift import compute_psi
import numpy as np

ref = np.random.randn(5000)
psi = compute_psi(ref, ref)  # Same distribution
assert psi < 0.01  # Should be ~0
```

**Test command:**
```bash
cd packages/chetak-features && pytest tests/ -v
```

---

## 3. Indian Market Rule Verification

### 3.1 Market Hours Enforcement

**Invariant:** No orders published outside 09:15-15:30 IST.

```bash
# Verify orchestrator phases:
cd services/strategy-engine && pytest tests/test_daily_orchestrator.py -v

# Check schedule boundaries:
grep -n "dt_time" services/strategy-engine/src/lifecycle/daily_orchestrator.py
# Expected: 09:15 MARKET_OPEN, 15:15 EOD, 15:30 POST_MARKET
```

### 3.2 Lot Size Validation

**Invariant:** F&O orders MUST be multiples of lot_size.

```python
from chetak_risk_common.checks import LotSizeCheck

check = LotSizeCheck()
# NIFTY lot = 25
result = check.check(order_qty=30, context={"lot_size": 25})
assert not result.approved  # 30 is not multiple of 25
result = check.check(order_qty=50, context={"lot_size": 25})
assert result.approved  # 50 is multiple of 25
```

**Test command:**
```bash
cd packages/chetak-risk-common && pytest tests/ -v
```

### 3.3 Circuit Limit Enforcement

**Invariant:** Orders rejected when price at circuit limit.

```python
from chetak_risk_common.checks import CircuitLimitCheck

check = CircuitLimitCheck()
# Stock at upper circuit (prev=100, current=120, limit=20%)
result = check.check(order, context={"prev_close": 100, "last_price": 120, "circuit_limit_pct": 20})
assert not result.approved  # 20% change = at circuit
```

### 3.4 Algo ID Validation

**Invariant:** Every order has a non-empty algo_id that maps to an approved entry.

```bash
# Check algo_id stamping:
grep -n "algo_id" services/strategy-engine/src/engine.py
grep -n "LEGACY_MANUAL" services/backend/src/oms/adapters/redis_order_subscriber.py
# Both should use "LEGACY_MANUAL" as fallback — must stay in sync
```

### 3.5 EOD Squareoff Timing

**Invariant:** Squareoff happens at 15:15 IST, BEFORE broker MIS squareoff (15:15-15:20).

```bash
grep -n "15.*15\|eod\|squareoff" services/strategy-engine/src/lifecycle/daily_orchestrator.py
# Verify EOD phase starts at dt_time(15, 15)
```

---

## 4. Cross-Service Integration Verification

### 4.1 Redis Key Contract

| Key | Verify With | Expected |
|-----|------------|----------|
| `engine:daily_pnl` | `redis-cli -n 2 GET engine:daily_pnl` | Float string, TTL ≤ 30s |
| `oms:heartbeat` | `redis-cli -n 5 GET oms:heartbeat` | Epoch string, TTL ≤ 8s |
| `engine:positions:snapshot` | `redis-cli -n 2 GET engine:positions:snapshot` | JSON with `"version": 2` |
| `identity:session:fyers` | `redis-cli -n 2 GET identity:session:fyers` | JSON BrokerSession |

### 4.2 Pub/Sub Channel Contract

```bash
# Monitor orders channel:
redis-cli -n 5 SUBSCRIBE orders:new
# Submit an order via API → should see JSON message

# Monitor kill switch:
redis-cli -n 5 SUBSCRIBE killswitch:state
# Activate kill switch via API → should see JSON with triggered=true, source=oms

# Monitor strategy kill switch:
redis-cli -n 2 SUBSCRIBE killswitch:strategy
# POST /risk/strategies/{id}/halt → should see JSON with action=halt
```

### 4.3 Heartbeat Verification

```bash
# Engine checks OMS heartbeat every 3s
# OMS writes heartbeat every 3s with 8s TTL
# If heartbeat missing for 8s → engine sets _oms_available=False → blocks all orders

# Verify heartbeat is alive:
redis-cli -n 5 TTL oms:heartbeat
# Expected: 5-8 (seconds remaining)

# Verify engine reads it:
grep -n "oms_available\|heartbeat" services/strategy-engine/src/lifecycle/health_monitor.py
```

### 4.4 Daily P&L Pipeline Verification

```
Engine tick loop
  → RealTimeMonitor.check_strategy() per strategy (per-tick)
  → _publish_daily_pnl() every 5s → Redis SET engine:daily_pnl (TTL 30s)
  → OMS DailyLossGuard.check() reads engine:daily_pnl on each order submission
```

```bash
# Verify engine publishes:
redis-cli -n 2 GET engine:daily_pnl
# Expected: float string (e.g., "-2500.50")

# Verify OMS reads:
grep -n "engine:daily_pnl" services/backend/src/oms/guards/daily_loss_guard.py
# Expected: await engine_redis.get("engine:daily_pnl")
```

---

## 5. Compliance Verification

### 5.1 OTR Monitoring

```bash
# Verify sentinel is running:
docker logs chetak-sentinel 2>&1 | grep -i "otr"

# Check OTR metrics:
curl -s http://localhost:9102/metrics | grep chetak_compliance_otr

# Expected metrics:
# chetak_compliance_otr_checks_total
# chetak_compliance_violations_total
# chetak_compliance_otr_ratio{algo_id="..."}
```

### 5.2 Audit Trail Completeness

```sql
-- Verify every order has algo_id:
SELECT COUNT(*) FROM orders WHERE algo_id IS NULL OR algo_id = '';
-- Expected: 0

-- Verify fills have timestamps:
SELECT COUNT(*) FROM fills WHERE timestamp IS NULL;
-- Expected: 0

-- Verify order state transitions are logged:
SELECT order_id, status, created_at FROM orders
ORDER BY created_at DESC LIMIT 10;
```

### 5.3 Kill Switch Audit

```bash
# Verify kill switch events are logged:
grep -n "kill_switch\|halt\|resume" services/backend/src/oms/guards/kill_switch.py | head -20

# Check Kafka for kill switch events:
# (requires kafka consumer)
kafka-console-consumer --bootstrap-server localhost:9092 --topic order-events --from-beginning | grep -i "kill"
```

---

## 6. Full System Verification Checklist

### Pre-Production (Run Before First Live Trade)

| # | Check | Command | Expected |
|---|-------|---------|----------|
| 1 | All tests pass | `bash scripts/ci-local.sh` | 0 failures |
| 2 | Docker stack healthy | `bash scripts/docker-verify.sh` | 15 containers healthy |
| 3 | API smoke test | `bash scripts/smoke-test-api.sh` | All 200 OK |
| 4 | Paper mode OFF | `grep PAPER_MODE infrastructure/docker/docker-compose.yml` | No matches |
| 5 | Fyers credentials set | `grep -c "FYERS_" .env` | 6+ entries |
| 6 | Daily loss limit configured | `grep ENGINE_DAILY_LOSS_LIMIT infrastructure/docker/docker-compose.yml` | 50000 |
| 7 | OMS heartbeat alive | `redis-cli -n 5 GET oms:heartbeat` | Non-null |
| 8 | Engine P&L publishing | `redis-cli -n 2 GET engine:daily_pnl` | Float string |
| 9 | Kill switch armed | `curl localhost:8000/api/v1/risk/kill-switch/status` | `state: armed` |
| 10 | Strategies loaded | `curl localhost:8000/api/v1/strategies` | 8 strategies |
| 11 | Instruments synced | `redis-cli -n 3 KEYS "instruments:*" \| wc -l` | > 0 |
| 12 | Token available | `redis-cli -n 2 GET identity:session:fyers` | Non-null |

### During Trading (Continuous Monitoring)

| # | Check | Frequency | Alert Threshold |
|---|-------|-----------|-----------------|
| 1 | OMS heartbeat TTL | Every 3s | TTL < 2s → warn |
| 2 | Engine daily_pnl TTL | Every 5s | Missing for 60s → alert |
| 3 | OTR ratio | Every 60s | > 40 → warn, > 50 → critical |
| 4 | Strategy P&L | Per tick | > daily_loss_limit → auto-halt |
| 5 | Portfolio drawdown | Per tick | > max_drawdown_pct → halt_engine |
| 6 | Tick lag | Per tick | Queue > 100 → load shedding |
| 7 | Fill rate | Per fill | FillQualityScorer < 0.5 → alert |

### Post-Trading (Daily)

| # | Check | When | Command |
|---|-------|------|---------|
| 1 | PnL reconciliation | 15:30 | Compare engine P&L vs broker P&L |
| 2 | Order audit | 16:00 | Verify all orders have algo_id |
| 3 | Fill completeness | 16:00 | Verify all orders → fills or cancels |
| 4 | OTR compliance | 15:45 | Check daily OTR report |
| 5 | Position snapshot | 15:30 | Verify Redis snapshot matches positions |

---

## 7. Test Suite Reference

| Suite | Count | Command | What It Covers |
|-------|-------|---------|----------------|
| Backend (forge) | 246 | `cd services/backend && pytest tests/ -v` | Guards, gateway, lifecycle, API |
| Strategy Engine (brain) | 318 | `cd services/strategy-engine && pytest tests/ -v` | Tick eval, signals, fills, positions |
| Feed Processor (scout) | 46 | `cd services/feed-processor && pytest tests/ -v` | Adapters, dispatcher, gRPC |
| Simulation (arena) | 56 | `cd services/simulation && pytest tests/ -v` | Smart execution, impact model |
| Strategies | 92 | `cd packages/chetak-strategies && pytest tests/ -v` | Indicators, strategies, regime |
| Risk Common | 23 | `cd packages/chetak-risk-common && pytest tests/ -v` | Risk checks, pipeline |
| Analytics Common | 53 | `cd packages/chetak-analytics-common && pytest tests/ -v` | Fill math, metrics |
| Features | 12 | `cd packages/chetak-features && pytest tests/ -v` | Feature registry, PSI, parity |
| Config Common | 51 | `cd packages/chetak-config-common && pytest tests/ -v` | Registry, retry, config |
| Infra Common | 17 | `cd packages/chetak-infra-common && pytest tests/ -v` | Redis, Kafka managers |
| Models | 5 | `cd packages/chetak-models && pytest tests/ -v` | DTOs, enums |
| Events | 7 | `cd packages/chetak-events && pytest tests/ -v` | Event publisher |
| Projections | 15 | `cd packages/chetak-projections && pytest tests/ -v` | CQRS projections |
| Broker Common | 7 | `cd packages/chetak-broker-common && pytest tests/ -v` | Broker base |
| Frontend (visor) | 467 | `cd services/frontend && npm test` | Components, hooks, pages |
| **Total** | **1,415+** | `bash scripts/ci-local.sh` | Full platform |
