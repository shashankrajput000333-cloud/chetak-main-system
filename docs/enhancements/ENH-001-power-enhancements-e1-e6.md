# ENH-001: Power Enhancements E1-E6

> **Date**: 2026-02-22 | **Status**: COMPLETE | **Impact**: Production Infrastructure

## Summary

Six production-readiness modules following the "antigravity" pattern: standalone modules that wire into existing lifecycle hooks with zero breaking changes.

## Enhancements

### E1: Broker Rate Limiter (CRITICAL)

**Problem**: No per-broker rate limiting. Rapid signals flood broker APIs causing IP bans.

**Solution**: Token-bucket rate limiter with per-second and per-minute windows.

| Broker | Max/sec | Max/min | Burst |
|--------|---------|---------|-------|
| Fyers | 8 | 200 | 3 |
| Zerodha | 3 | 100 | 2 |
| Shoonya | 5 | 150 | 3 |
| Upstox | 5 | 150 | 3 |

**Files**:
- `services/backend/src/oms/guards/broker_rate_limiter.py` (NEW)
- `services/backend/src/oms/gateway.py` (wired into guard chain)
- `services/backend/src/oms/monitoring/business_metrics.py` (new metric)

**Metric**: `oms_broker_rate_limited_total{broker}` counter

### E2: Fill Quality Scorer (HIGH)

**Problem**: No aggregated fill quality tracking per broker — can't detect systemic broker degradation.

**Solution**: Rolling window scorer with composite score (40% fill rate + 30% slippage + 30% latency).

**Files**:
- `services/backend/src/oms/monitoring/fill_quality.py` (NEW)
- `services/backend/src/oms/lifecycle/fill_tracker.py` (wired into record_fill)

**Metrics**: `oms_fill_quality_score{broker,symbol}` gauge, `oms_fill_quality_degraded_total` counter

### E3: Market Regime Detector (HIGH)

**Problem**: Strategies use fixed parameters regardless of market conditions.

**Solution**: ATR ratio + ADX + price-vs-MA regime classification.

**Regimes**: `LOW_VOL_RANGE`, `HIGH_VOL_RANGE`, `TRENDING_UP`, `TRENDING_DOWN`, `CRISIS`

**Position sizing impact**:
- Crisis: 50% reduction
- High Vol: 75% reduction

**Files**:
- `packages/chetak-strategies/src/chetak_strategies/regime/detector.py` (NEW)
- `packages/chetak-strategies/src/chetak_strategies/regime/__init__.py` (NEW)
- `services/strategy-engine/src/engine.py` (wired into _evaluate_tick)

### E4: Performance Persistence (HIGH)

**Problem**: `PerformanceTracker` is in-memory — engine restart loses all Sharpe ratios, drawdowns, win rates.

**Solution**: Redis-backed persistence with 90-day retention.

**Redis keys**:
- `perf:{strategy_id}:{date}` — daily snapshot hash
- `perf:{strategy_id}:daily_returns` — list for Sharpe continuity

**Files**:
- `services/strategy-engine/src/analytics/performance_store.py` (NEW)
- `services/strategy-engine/src/main.py` (restore on boot)
- `services/strategy-engine/src/lifecycle/daily_orchestrator.py` (save at EOD/post-market)

### E5: Trade Journal Extensions (HIGH)

**Problem**: Trade journal data never persisted to Redis for cross-session analysis.

**Solution**: Added `flush_to_redis()` and `reset_daily()` to existing `TradeJournal`.

**Files**:
- `services/strategy-engine/src/analytics/trade_journal.py` (extended)
- `services/strategy-engine/src/lifecycle/daily_orchestrator.py` (flush at post-market)

### E6: Correlation Risk Monitor (MEDIUM)

**Problem**: Multiple strategies going long on correlated assets creates concentrated exposure.

**Solution**: Rolling Pearson correlation on return series with penalty multiplier.

**Penalty logic**:
- correlation >= max_threshold (0.7) → 0.3 (70% reduction)
- correlation >= warning_threshold (0.5) → linear 0.3 to 1.0
- correlation < warning_threshold → 1.0 (no penalty)

**Files**:
- `packages/chetak-strategies/src/chetak_strategies/risk/correlation_monitor.py` (NEW)
- `packages/chetak-strategies/src/chetak_strategies/risk/__init__.py` (NEW)
- `services/strategy-engine/src/engine.py` (wired into _handle_signal)

## Wiring Summary

### Guard Chain (gateway.py:submit_order)

```
kill_switch → algo_id → idempotency → risk_layer3 → risk_pipeline
→ quantity > 0 → wash_trade → broker_rate_limit → margin_simulator → broker routing
```

### Engine Tick Loop (engine.py:_evaluate_tick)

```
tick received → regime detection → ML safety (drift/anomaly) → correlation update
→ strategy.on_tick() → signal handling
```

### Engine Signal Handling (engine.py:_handle_signal)

```
signal received → regime-aware sizing → correlation penalty → pre-trade validation
→ journal.record_signal() → publish_order()
```

### Daily Orchestrator Lifecycle

| Phase | E1-E6 Actions |
|-------|---------------|
| `_pre_market()` | Reset regime detector, reset correlation monitor |
| `_eod()` | Save daily performance snapshots |
| `_post_market()` | Flush trade journal to Redis, reset journal, save all performance data |

## Test Summary

| Suite | New Tests | Total |
|-------|-----------|-------|
| Backend (forge) | +23 (E1: 14, E2: 9) | 202 |
| Strategy Engine (brain) | +16 (E4: 8, E5: 8) | 300 |
| Chetak Strategies | +26 (E3: 13, E6: 13) | 92 |
| **Total** | **+65** | **594** (services + strategies) |

## QCLAW Compliance

| Module | Layer | Infra Imports |
|--------|-------|---------------|
| `broker_rate_limiter.py` | Adapter (OMS guards) | None (uses OrderAckFactory) |
| `fill_quality.py` | Adapter (OMS monitoring) | None |
| `regime/detector.py` | **Logic** (chetak-strategies) | **ZERO** |
| `correlation_monitor.py` | **Logic** (chetak-strategies) | **ZERO** |
| `performance_store.py` | Adapter (strategy-engine) | RedisManager (correct) |
| `trade_journal.py` | Mixed (analytics + Redis flush) | RedisManager in flush only |

## Verification

```bash
# All new tests
cd services/backend && pytest tests/test_broker_rate_limiter.py tests/test_fill_quality.py -v
cd services/strategy-engine && pytest tests/test_performance_store.py tests/test_trade_journal_e5.py -v
cd packages/chetak-strategies && pytest tests/test_regime_detector.py tests/test_correlation_monitor.py -v

# Full regression (zero failures)
cd services/backend && pytest tests/ -v          # 202 passed
cd services/strategy-engine && pytest tests/ -v  # 300 passed
cd packages/chetak-strategies && pytest tests/ -v # 92 passed

# QCLAW compliance
grep -r "import asyncpg\|import redis\|import aiokafka" packages/chetak-strategies/src/chetak_strategies/regime/
grep -r "import asyncpg\|import redis\|import aiokafka" packages/chetak-strategies/src/chetak_strategies/risk/
```
