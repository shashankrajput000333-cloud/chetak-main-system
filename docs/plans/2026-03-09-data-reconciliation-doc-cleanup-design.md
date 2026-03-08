# Data Reconciliation + Documentation Cleanup — Design

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add quant-desk-grade data reconciliation (quote validation + tiered DB reconciliation) and consolidate 350 docs down to ~30 active files.

**Architecture:** Two-layer reconciliation — Scout injects correction ticks from quote API every 30s (fixes live indicators), Worker reconciles DB candles every 5-15 min (fixes backtests/warm-up). Documentation nuclear cleanup archives 500K+ of stale mega-docs, merges .specs/ and architecture flows into living docs.

**Tech Stack:** Python (asyncio, httpx), Celery Beat, Redis pub/sub, TimescaleDB, Fyers/Zerodha/Upstox/Shoonya quote APIs

---

## Constraints

- **Broker-agnostic** — works with whichever broker is connected via adapter pattern
- **Fyers rate limits**: 10 req/s, 200/min, 100K/day. Quotes accept 50 symbols/request.
- **Auto-correct + audit trail** — broker data overwrites, corrections logged to `data_quality` table
- **Forward-compat** — reconciliation publishes `recon:corrections` pub/sub for future candle-reading strategies

---

## Part 1: Quote Validator (Scout — Live Strategy Fix)

### What it does

Background task in feed processor polls broker REST quote API every 30s for symbols with open positions. Compares quote LTP/volume against last dispatched tick. If divergence > 0.1%, injects a synthetic correction `NormalizedTick` into the dispatcher pipeline. Strategies and indicators see corrected data within 30s.

### Data flow

```
Every 30s during market hours (09:20-15:30):

  1. Read position symbols from Redis DB 2 (engine:positions)
  2. Batch quote via broker adapter: adapter.get_quote(symbols)
     → 1 API call per 50 symbols
  3. For each symbol:
     Compare quote.ltp vs self._last_prices[symbol]
     If abs(deviation) > 0.1%:
       Create NormalizedTick(price=quote.ltp, volume=quote.volume,
                             source="quote_correction")
       Dispatch via self._dispatcher.broadcast_tick(correction_tick)
       Increment quote_corrections_total Prometheus counter
  4. Log corrections for audit
```

### Thresholds

| Check | Threshold | Action |
|-------|-----------|--------|
| LTP divergence | > 0.1% | Inject correction tick |
| Volume divergence | > 5% | Inject correction tick |
| Quote stale (no change in 60s during market) | — | Log warning, increment stale_quote counter |

### Error handling

- Broker token expired → skip cycle, log warning
- Broker API 429 → back off, retry next cycle
- No positions open → skip (no API calls)
- Weekend/holiday → skip via `is_trading_day()` check

### API budget

```
Tier 1: ~20 symbols → 1 API call every 30s
= 2 req/min = 1% of Fyers minute budget
= 720 req/day = 0.7% of daily budget
```

### Files

- **NEW**: `services/feed-processor/src/processing/quote_validator.py` (~120 lines)
- **MODIFY**: `services/feed-processor/src/processing/processor.py` (wire as background task)
- **NEW**: `services/feed-processor/tests/test_quote_validator.py` (~6 tests)

---

## Part 2: Tiered Intra-Day DB Reconciliation (Worker)

### What it does

Celery Beat task runs every 5 min during market hours. Fetches today's 1m candles from broker REST API for tiered symbol sets. Compares against DB `ohlcv_1m`. Overwrites discrepant candles (broker authoritative, full overwrite not GREATEST/LEAST). Logs corrections to `data_quality` table. Publishes to `recon:corrections` Redis channel.

### Tiers

| Tier | Symbols | Frequency | Source |
|------|---------|-----------|--------|
| Tier 1 | Open positions | Every 5 min (every cycle) | Redis DB 2 `engine:positions` |
| Tier 2 | Active strategy watchlist | Every 15 min (every 3rd cycle) | DB `strategies WHERE is_active` |
| Tier 3 | Full universe | EOD only (16:30) | Existing `download_historical_data` task |

### DB operations

```sql
-- Intra-day: broker full overwrite (NOT GREATEST/LEAST)
INSERT INTO market_data.ohlcv_1m (ts, symbol, o, h, l, c, v)
VALUES ($1, $2, $3, $4, $5, $6, $7)
ON CONFLICT (ts, symbol) DO UPDATE SET
    o = EXCLUDED.o,
    h = EXCLUDED.h,
    l = EXCLUDED.l,
    c = EXCLUDED.c,
    v = EXCLUDED.v;

-- Log correction
INSERT INTO market_data.data_quality (ts, symbol, metric_name, metric_value, metadata)
VALUES ($1, $2, 'recon_correction', $3, $4);
```

### Forward-compat pub/sub

```python
await redis.publish("recon:corrections", orjson.dumps({
    "symbol": symbol, "ts": candle_ts,
    "field": field, "old": old_val, "new": new_val,
}))
```

### API budget

```
Tier 1: 20 symbols × 12 cycles/hr × 6.25 hrs = 1,500/day
Tier 2: 50 symbols × 4 cycles/hr × 6.25 hrs  = 1,250/day
Total: ~2,750/day = 2.75% of Fyers 100K limit
Peak: 20 req in 3s = ~7 req/s (under 10 req/s)
```

### Error handling

- Broker token expired → skip cycle, log warning, increment `recon_skipped_no_token`
- Broker API 429 → back off remaining symbols, retry next cycle
- Empty candles from broker → skip symbol (don't overwrite with nothing)
- DB pool unavailable → BaseTaskWithRetry (3 retries, exponential backoff)
- Weekend/holiday → check `is_trading_day()` + `NSE_HOLIDAYS_2026`, skip silently

### Files

- **NEW**: `services/worker/src/tasks/reconciliation_tasks.py` (~180 lines)
- **MODIFY**: `services/worker/src/tasks/__init__.py` (add import)
- **MODIFY**: `services/worker/src/celery_app.py` (add Beat schedule)
- **NEW**: `services/worker/tests/test_reconciliation_tasks.py` (~8 tests)

---

## Part 3: Documentation Nuclear Cleanup

### Phase 1: Archive the Obvious (Pure File Moves)

Move to `docs/archive/`:

| Category | Files | Size |
|----------|-------|------|
| 8 mega design docs | SYSTEM_ARCHITECTURE, STRATEGY_ENGINE_ARCHITECTURE, OMS_ARCHITECTURE, MARKET_DATA_FEED_ARCHITECTURE, FRONTEND_ARCHITECTURE, WORKER_ARCHITECTURE, ML_MODULE_ARCHITECTURE, AI_ML_ARCHITECTURE | 932K |
| 3 stale analysis docs | CODE_PATTERN_ANALYSIS, DOMAIN_ANALYSIS, DOMAIN_GROUPING | 136K |
| 1 duplicate diagram | design/ARCHITECTURE_DIAGRAMS.md | 20K |
| 1 TDD doc | docs/tdd/ | 44K |
| 18 progress logs | docs/progress/ | ~50K |
| ~25 completed plans | docs/plans/ (completed only) | ~80K |
| 6 learnings | docs/learnings/ | ~15K |
| 4 enhancements | docs/enhancements/ | ~12K |
| 1 security report | docs/security/ | ~5K |

Keep in `docs/plans/`: only 3-5 active/recent plans.

### Phase 2: Consolidate

| Action | From | Into |
|--------|------|------|
| Merge `.specs/project/` (3 files) | PROJECT, ROADMAP, STATE | Root CLAUDE.md "Project Status" section |
| Delete `.specs/codebase/` (6 files) | ARCHITECTURE, CONVENTIONS, etc. | Already in CLAUDE.md + service CLAUDEs |
| Merge `docs/architecture/` (18 flows) | system_startup_flow, order_flow, etc. | `docs/DATA_FLOWS.md` new sections |
| Consolidate broker docs (26 files) | `docs/broker-documentation/` | 1 file: `docs/BROKER_REFERENCE.md` |
| Merge duplicate diagrams | `docs/ARCHITECTURE_DIAGRAMS.md` (35K) | `docs/DATA_FLOWS.md` |
| Remove stale | `docs/README.md` (v2.2), `OTEL_AUDIT.md` | Archive |

### Phase 3: Update Living Docs

| Doc | Updates |
|-----|---------|
| `docs/TECHNICAL_SPEC.md` | StrategyAllocator, AutoPilot, Intelligence Center API, DailyOHLCProvider, QuoteValidator, ReconciliationTask, 8 cash equity strategies |
| `docs/DATA_FLOWS.md` | Autopilot Redis keys, intelligence API, reconciliation flow, merged architecture diagrams |
| `docs/design/IMPLEMENTATION_STATUS.md` | Intelligence Center, AutoPilot, Cash Equity, Reconciliation all marked complete |
| `docs/SYSTEM_PRINCIPLES.md` | Tiered reconciliation principle, data quality tracking |
| Root `CLAUDE.md` | Reconciliation Beat schedule, data_quality table, test counts |
| Service CLAUDEs | Worker + feed-processor: new module docs |

### Final Active Doc Inventory (~30 files)

```
Root:           CLAUDE.md, README.md, CHANGELOG.md, CONTRIBUTING.md
docs/:          TECHNICAL_SPEC.md, DATA_FLOWS.md, SYSTEM_PRINCIPLES.md,
                QUANT_FINANCE_REFERENCE.md, VERIFICATION_FRAMEWORK.md,
                AGENT_WORKFLOWS.md, AGENT_SETUP.md, BROKER_REFERENCE.md
docs/adr/:      11 ADR files (append-only)
docs/design/:   IMPLEMENTATION_STATUS.md, FORENSIC_AUDIT_2026-02-24.md
docs/plans/:    3-5 active plans only
docs/workflows/: 7 how-to guides
docs/archive/:  ~300 files (read-only, historical)
services/:      7 CLAUDE.md files
packages/:      11 CLAUDE.md files
```

---

## Testing

### Reconciliation Tests (~14 total)

**Quote Validator** (6 tests):
1. `test_detects_ltp_divergence` — quote vs last tick > 0.1% triggers correction
2. `test_injects_correction_tick` — correction tick dispatched with source flag
3. `test_batch_quote_under_50_symbols` — single API call for ≤50 symbols
4. `test_skip_no_positions` — no API calls when no positions open
5. `test_skip_weekend_holiday` — no execution on non-trading days
6. `test_handles_broker_token_expired` — graceful skip on missing token

**DB Reconciliation** (8 tests):
1. `test_tier1_fetches_position_symbols` — reads positions from Redis
2. `test_tier2_fetches_strategy_symbols` — queries active strategies from DB
3. `test_tier_selection_by_cycle` — cycle 0,1,2 = Tier 1; cycle 3 = Tier 1+2
4. `test_broker_overwrite_corrects_candle` — full overwrite, not GREATEST/LEAST
5. `test_correction_logged_to_data_quality` — audit record written
6. `test_publishes_recon_corrections` — Redis pub/sub message sent
7. `test_skip_on_no_broker_token` — graceful skip
8. `test_rate_limit_gap` — ≥0.15s between broker API calls

### Documentation Verification

- Phase 1: Count active docs < 80
- Phase 2: `grep -r "\.specs/" CLAUDE.md docs/` — no broken references
- Phase 3: `bash scripts/sync-doc-values.sh --check` — test counts in sync
