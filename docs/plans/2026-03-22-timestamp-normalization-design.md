# Institutional-Grade Timestamp Normalization — Chetak Platform

> **Status**: FINAL (v4 — post brainstorming + user decisions)
> **Scope**: Cross-platform (all 7 services + 11 packages)
> **Impact**: ~80 files modified (big-bang), 5 new files, ~65 new tests
> **Dependencies**: Zero new — `chetak-config-common` pre-installed in deps-base for all services
> **Risk**: LOW — all changes are additive except KillSwitch float→int (verified: field unused by consumers)
> **Migration**: Big-bang (all 42 IST files + all 77 now_ms sites in ONE commit)
> **Naming**: `clock.py` (institutional convention)
> **Scope of now_ms()**: EVERYTHING — production + test files (user chose full consistency)

## Context

Audit of timestamp handling found 6 inconsistencies + 77 inline `int(time.time() * 1000)` calls + 42 independent IST definitions. Institutional quant firms (Two Sigma, DE Shaw) eliminate these by design with a single canonical clock module.

**Key audit findings:**
1. `datetime.utcnow()` (deprecated Python 3.12) in `chetak-events/base.py:41`
2. `KillSwitchSyncMessage.timestamp` uses `float` epoch-sec; ALL others use `int` epoch-ms
3. Intelligence service stores ISO string in Redis; all others use epoch-ms
4. `walk_forward.py` uses naive `fromisoformat()` — no timezone
5. `market_data_service.py` uses `fromisoformat()` assuming TZ — crashes on naive strings
6. IST timezone defined independently in 42 files (3 different construction patterns)

---

## Phase 1: Create `clock.py` module (zero deps, stdlib only)

**Name**: `clock.py` NOT `time.py` — avoids stdlib `time` collision. Institutional convention (Two Sigma: "clock", DE Shaw: "temporal").

**New**: `packages/chetak-config-common/src/chetak_config_common/clock.py` (~150 lines)

```
# Type alias (zero runtime cost, documentation in signatures)
EpochMs = NewType("EpochMs", int)

# Constants
IST: Final[timezone]              # timezone(timedelta(hours=5, minutes=30))
MARKET_OPEN_IST: Final[time]      # time(9, 15)
MARKET_CLOSE_IST: Final[time]     # time(15, 30)

# Wall clock (for timestamps in messages/events/DB)
now_ms() -> int                   # int(_clock() * 1_000) — injectable for tests
now_utc() -> datetime             # datetime.now(timezone.utc)

# Monotonic clock (for duration measurement — NOT for timestamps)
elapsed_ns() -> int               # time.monotonic_ns()

# Conversion: epoch-ms ↔ datetime (with validation bounds)
epoch_ms_to_utc(ms) -> datetime   # Raises ValueError if ms outside [2020, 2050]
utc_to_epoch_ms(dt) -> int        # Raises ValueError if naive

# Conversion: ISO string → datetime/epoch (fail-loud, no sentinel values)
parse_iso_utc(s) -> datetime      # Always returns UTC-aware. Raises ValueError on bad input.
iso_to_epoch_ms(s) -> int         # parse_iso_utc + utc_to_epoch_ms

# IST display (hot-path optimized — avoids datetime allocation)
to_ist_date_str(epoch_ms) -> str         # "YYYY-MM-DD" via gmtime on shifted ts
to_ist_datetime_str(epoch_ms) -> str     # "YYYY-MM-DD HH:MM:SS"

# Candle bucketing (called millions of times/day in indicator engine)
floor_to_interval(epoch_ms, interval_ms) -> int  # (epoch_ms // interval_ms) * interval_ms

# Trading day boundaries (for DB date-range queries)
trading_day_start_ms(d: date) -> int     # 09:15:00 IST on date d
trading_day_end_ms(d: date) -> int       # 15:30:00 IST on date d

# SQL helpers for TimescaleDB
trading_day_bucket_sql() -> str    # "AT TIME ZONE 'Asia/Kolkata'" for IST-aware daily bucketing

# Test injection (NOT for production)
set_clock(fn: Callable[[], float]) -> None
reset_clock() -> None
```

**Design decisions from Opus review:**
- `parse_iso_utc` NOT `safe_fromisoformat` — fail loudly, never return sentinel values
- `epoch_ms_to_utc` validates range `[2020-01-01, 2050-01-01]` — catches seconds-as-ms (gives ~1970) and nanos-as-ms (gives ~52000 AD)
- `set_clock()` enables test-time freezing without monkeypatching stdlib
- `EpochMs` NewType for documentation — zero runtime cost
- `floor_to_interval` replaces scattered `(ts // interval) * interval` in indicator engine
- `to_ist_date_str` uses `time.gmtime()` on IST-shifted epoch — avoids datetime allocation on hot path

**Separate module for optional pandas dep:**

**New**: `packages/chetak-config-common/src/chetak_config_common/df_compat.py` (~30 lines)

```python
def ensure_tz_naive(df: DataFrame, *cols: str) -> DataFrame:
    """Strip timezone from timestamp columns for merge_asof/joins.
    Handles: epoch-ms ints, tz-aware datetimes, ISO strings.
    Returns copy — never mutates input."""
```

Kept separate from `clock.py` because pandas is optional. `clock.py` remains zero-dependency.

**New**: `packages/chetak-config-common/tests/test_clock.py` (~35 tests)

| Test Class | Count | Covers |
|------------|-------|--------|
| `TestNowFunctions` | 4 | `now_ms()` range, `now_utc()` tz-aware, `elapsed_ns()` monotonic |
| `TestConversions` | 8 | epoch-ms↔datetime roundtrip, naive rejection, bounds validation |
| `TestParseIsoUtc` | 7 | naive, Z suffix, +00:00, +05:30, date-only, garbage → ValueError |
| `TestISTDisplay` | 4 | `to_ist_date_str` midnight rollover, market boundaries |
| `TestCandleBucketing` | 3 | 1m/5m/15m floor alignment |
| `TestTradingDayBounds` | 4 | start/end ms, weekend date, boundary equality |
| `TestClockInjection` | 3 | `set_clock`, `reset_clock`, frozen time |
| `TestEdgeCases` | 2 | year 2038, negative timestamp rejection |

## Phase 2: Fix 6 audit findings

| Fix | File | Change |
|-----|------|--------|
| T-1 | `chetak-events/base.py:41` | `datetime.utcnow()` → `now_ms()` from `chetak_config_common.clock` |
| T-2 | `chetak-models/kill_switch.py:51` | `timestamp: float = field(default_factory=time.time)` → `timestamp: int = field(default_factory=lambda: int(time.time() * 1_000))` (inline — zero-dep package can't import clock) |
| T-2b | backend `kill_switch_sync.py` + engine `kill_switch_sync.py` | Producer timestamps → `now_ms()` |
| T-3 | `intelligence_service.py:146` | `.isoformat()` → `now_ms()` |
| T-4 | `walk_forward.py:119-120` | `fromisoformat()` → `iso_to_epoch_ms()` |
| T-5 | `market_data_service.py:49-50` | `fromisoformat()` → `parse_iso_utc()` |

**Kill switch migration note**: `KillSwitchSyncMessage.timestamp` is written but never read by consumers (verified by codebase grep). Both sides serialize it to JSON and ignore it. No rolling migration needed — change is safe.

**`AdvancedOrderLeg.timestamp`** (float-seconds, used for TTL arithmetic): Leave as-is. Changing units would silently break TTL checks. Future: rename to `created_at_s` for clarity.

## Phase 3: IST deduplication (~42 files)

Replace ALL inline IST definitions with `from chetak_config_common.clock import IST`.

**Three patterns found:**
- `IST = timezone(timedelta(hours=5, minutes=30))` — 38 files
- `ZoneInfo("Asia/Kolkata")` — 2 files (strategy engine)
- Import from `chetak_models.market_calendar` — 2 files

After: `chetak_models.market_calendar` re-exports IST from `clock.py` for backward compat.

Files by service: backend (6), strategy-engine (10), feed-processor (3), worker (8), simulation (5), monitor (1), scripts (3), packages (6).

## Phase 4: `now_ms()` + `floor_to_interval()` adoption (ALL 77 call sites + tests)

Replace ALL `int(time.time() * 1000)` and `(ts // interval) * interval` across production AND test files:
- `feed-processor/processing/processor.py` (3 sites)
- `backend/main.py` (2 sites)
- `backend/messaging/events.py`
- `backend/repositories/postgres.py` (3 sites)
- `backend/core/broker_auth.py` (3 sites)
- `strategy-engine/communication/order_publisher.py`
- `strategy-engine/communication/ml_state_publisher.py`
- `strategy-engine/indicators/engine.py` (`floor_to_interval`)
- `worker/tasks/fill_persistence.py`
- + 3 more

## Phase 5: Simulation `fromisoformat` hardening (5 files)

Replace naive `fromisoformat()` in simulation engine with `parse_iso_utc()` / `iso_to_epoch_ms()`:
- `simulation/backtesting/engine.py:162-163,384`
- `simulation/backtesting/vectorized_engine.py:359,363`
- `simulation/api/backtest_routes.py:138-139`

## Phase 6: DataFrame tz normalization

Replace manual `.dt.tz_localize(None)` with `ensure_tz_naive()`:
- `worker/ml/multi_tf_features.py:80,93` (already patched — switch to `ensure_tz_naive`)

## Phase 7: Contract tests + lint enforcement

**New**: `tests/contract/test_timestamp_contracts.py` (~18 tests)

| Test Class | Verifies |
|------------|----------|
| `TestEpochMsConvention` | BaseEvent, KillSwitch, NormalizedTick default timestamps are epoch-ms (>1e12) |
| `TestNoDeprecatedDatetime` | Zero `datetime.utcnow()` in `packages/` and `services/*/src/` (grep-based) |
| `TestNoInlineIST` | Zero `timezone(timedelta(hours=5, minutes=30))` outside `clock.py` (grep-based) |
| `TestNoInlineEpochMs` | Zero `int(time.time() * 1000)` outside `clock.py` and `kill_switch.py` (grep-based) |
| `TestISTConsistency` | `chetak_config_common.clock.IST` == `chetak_models.market_calendar.IST` |
| `TestBoundaryEdgeCases` | 09:15 IST is market open, 15:30 IST boundary, midnight IST rollover |
| `TestSecondsVsMillisDetection` | `epoch_ms_to_utc(int(time.time()))` raises ValueError |

## Phase 8: Integration + E2E tests

**New**: `tests/contract/test_timestamp_integration.py` (~12 tests)

Tests that verify clock wiring is actually consumed end-to-end:

| Test | Verifies |
|------|----------|
| `test_base_event_timestamp_is_epoch_ms` | `BaseEvent()` default creates epoch-ms (>1.5e12), NOT epoch-s |
| `test_kill_switch_msg_timestamp_matches_convention` | `KillSwitchSyncMessage()` timestamp is `int` and >1e12 |
| `test_normalized_tick_received_at_is_epoch_ms` | `NormalizedTick` default `received_at` matches `now_ms()` range |
| `test_epoch_ms_roundtrip_through_db_timestamptz` | epoch-ms → `epoch_ms_to_utc()` → asyncpg INSERT → SELECT → `utc_to_epoch_ms()` → same epoch-ms (±1ms) |
| `test_ist_date_str_matches_datetime_conversion` | `to_ist_date_str(now_ms())` == `datetime.now(IST).strftime("%Y-%m-%d")` |
| `test_floor_to_interval_matches_indicator_engine` | `floor_to_interval(ts, 60_000)` == `(ts // 60_000) * 60_000` for 100 random ts |
| `test_parse_iso_utc_handles_api_input_variants` | All 5 formats from API clients produce identical datetime |
| `test_trading_day_bounds_bracket_market_hours` | `start_ms < market_open_epoch < market_close_epoch < end_ms` |
| `test_ensure_tz_naive_enables_merge_asof` | Two DataFrames with mixed tz → `ensure_tz_naive()` → `pd.merge_asof()` succeeds |
| `test_clock_injection_freezes_time_globally` | `set_clock()` → `now_ms()` returns frozen value → `reset_clock()` |
| `test_no_dead_timestamp_calculations` | Grep for `now_ms()` calls not assigned to variable or field (computed but unused) |
| `test_broker_tick_timestamp_unit_consistency` | Fyers `exch_feed_time * 1000` and Zerodha `last_trade_time * 1000` both produce epoch-ms range |

## Phase 9: Dependency + Infrastructure wiring

### 9a. Dependency verification

All shared packages are pre-installed in `deps-base` Docker image via:
```
pip install --prefix=/install /tmp/packages/chetak-config-common
```
No new requirements.txt changes needed — `chetak-config-common` is already available to all services.

**Verify after implementation:**
```bash
# Confirm clock module is importable in every service container
for svc in forge brain scout rider arena; do
  docker exec chetak-$svc python -c "from chetak_config_common.clock import now_ms, IST; print(f'{now_ms()=}, {IST=}')"
done
```

### 9b. Infrastructure policy updates

| Policy | File | Change |
|--------|------|--------|
| QCLAW hook | `.claude/settings.json` | Add `clock.py` to excluded files in QCLAW layering guard (it's Q-Logic, allowed to import stdlib only) |
| CI audit | `scripts/ci_audit.py` | Add check: scan for `datetime.utcnow()` and `timezone(timedelta(hours=5` in production source → FAIL |
| Docker | `infrastructure/docker/docker-compose.yml` | Add `TZ=UTC` to all service environments (explicit, prevents locale-dependent behavior) |
| deps-base | `infrastructure/docker/Dockerfile.deps-base` | No change — `chetak-config-common` already installed |

### 9c. Wiring verification (dead calculation detection)

3 suspicious disconnects found in audit — verify during implementation:

| Issue | File | Check |
|-------|------|-------|
| Fyers `exch_feed_time` unit | `feed-processor/broker_adapters/fyers_adapter.py` | Confirm `* 1000` applied before setting `NormalizedTick.timestamp` |
| Zerodha `last_trade_time` unit | `feed-processor/broker_adapters/zerodha_adapter.py` | Confirm epoch-seconds → epoch-ms conversion |
| Multi-TF candle subscriber lookback | `strategy-engine/data/multi_tf_candle_subscriber.py` | Confirm epoch conversion matches OHLCV table timestamp unit |

### 9d. Consumer wiring checklist

Every `clock.py` function must have at least ONE verified consumer:

| Function | Primary Consumer | Verified By |
|----------|-----------------|-------------|
| `now_ms()` | BaseEvent, order_publisher, main.py heartbeat | Contract test: `TestEpochMsConvention` |
| `now_utc()` | auth.py JWT expiry, audit.py log | Import grep |
| `IST` | daily_orchestrator, celery_app, market_data endpoints | Contract test: `TestISTConsistency` |
| `parse_iso_utc()` | market_data_service, backtest routes | Integration test: API input variants |
| `iso_to_epoch_ms()` | walk_forward.py, vectorized_engine.py | Integration test: date range queries |
| `epoch_ms_to_utc()` | fill_persistence, historical_writer | Integration test: DB roundtrip |
| `floor_to_interval()` | IndicatorEngine candle bucketing | Integration test: matches existing `//` pattern |
| `trading_day_start_ms()` | backtest data loading, OHLCV queries | Integration test: brackets market hours |
| `to_ist_date_str()` | Redis key generation, log formatting | Integration test: matches `datetime.now(IST).strftime` |
| `ensure_tz_naive()` | multi_tf_features.py merge_asof | Integration test: merge succeeds |
| `set_clock()` | Test fixtures | Unit test: frozen time |
| `elapsed_ns()` | OMS latency waterfall (future) | Unit test: monotonic |

## OHLCV Pipeline Impact Analysis

The OHLCV pipeline was traced end-to-end. It is **mostly clean** — timestamps flow as epoch-ms (ticks) → TIMESTAMPTZ (DB) → `time_bucket()` (aggregation) → TIMESTAMPTZ (candle tables) → epoch-ms or ISO-8601 (consumers).

**Touchpoints for clock.py:**

| Stage | Current Code | clock.py Replacement | Risk |
|-------|-------------|---------------------|------|
| Historical Writer | `_epoch_ms_to_dt()` private helper (duplicated) | `epoch_ms_to_utc()` from clock | LOW — identical logic, centralized |
| Backtest data_loader | `to_timestamp($2 / 1000.0)` in SQL | No change — SQL-side conversion is correct | NONE |
| Backtest data_loader return | `int(r["ts"].timestamp() * 1000)` | `utc_to_epoch_ms(r["ts"])` from clock | LOW — identical logic |
| IndicatorEngine VWAP | `tick.timestamp // 86_400_000` (day number) | `floor_to_interval(tick.timestamp, 86_400_000)` from clock | LOW — same integer math |
| market_data.py API input | `datetime.fromisoformat(start)` | `parse_iso_utc(start)` from clock | MEDIUM — adds TZ validation |
| ML multi_tf_features | `pd.to_datetime(..., utc=True).dt.tz_localize(None)` | `ensure_tz_naive(df, "timestamp")` from df_compat | LOW — same result |

**NOT impacted (no change needed):**
- `time_bucket()` SQL function — server-side, correct
- `ohlcv_*.ts` columns — TIMESTAMPTZ, correct
- Daily bucket UTC midnight — correct for UTC-denominated markets
- Kafka tick format — epoch-ms int, correct
- NormalizedTick.timestamp — epoch-ms int, correct

**OHLCV daily fixes** (found during clock audit — 3 bugs + 1 improvement):

Decision: **Keep UTC midnight storage. Fix queries with explicit `AT TIME ZONE`.**

| Bug | File | Fix |
|-----|------|-----|
| Column typo `timestamp` → `ts` | `worker/tasks/risk_tasks.py:71` | Change `timestamp::date` → `ts::date` |
| Column typo `timestamp` → `ts` | `backend/services/impl/market_data_service.py:98` | Change `MAX(timestamp)` → `MAX(ts)` |
| Bare `time_bucket` (UTC bucketing) | `worker/tasks/data_tasks.py:131` | Add `AT TIME ZONE 'Asia/Kolkata'` for IST-day alignment |
| 2-hour lookback misses early data | `worker/tasks/data_tasks.py:133` | Change to full-day range: `ts >= trading_day_start AND ts < trading_day_end` |

**No storage migration needed** — ohlcv_daily.ts stays UTC midnight. Queries that need IST-day boundaries add explicit timezone context.

## Phase 10: Documentation

- Root `CLAUDE.md` gotchas: timestamp convention (epoch-ms, `now_ms()`, `IST` singleton, never `datetime.utcnow()`)
- Root `CLAUDE.md` shared patterns: add `chetak_clock` (`clock.py`) to shared infra table
- `chetak-config-common/CLAUDE.md`: add `clock.py` + `df_compat.py` to module map
- Backend `CLAUDE.md`: add timestamp boundary rule for API endpoints
- Strategy-engine `CLAUDE.md`: add `_ist_now()` deprecated in favor of `now_utc().astimezone(IST)`
- `CHANGELOG.md`: timestamp normalization entry

## Verification (5-layer)

```bash
# Layer 1: Unit tests for clock module (isolated)
cd packages/chetak-config-common && pytest tests/test_clock.py -v

# Layer 2: Contract tests (cross-service timestamp enforcement)
pytest tests/contract/test_timestamp_contracts.py tests/contract/test_timestamp_integration.py -v

# Layer 3: Per-service regression (all existing tests still pass)
bash scripts/ci-local.sh --skip-frontend

# Layer 4: Docker wiring verification
./scripts/build.sh --no-deps  # rebuild service images only
docker compose -f infrastructure/docker/docker-compose.yml up -d
# Verify clock is importable in every container
for svc in forge brain scout rider arena; do
  docker exec chetak-$svc python -c "from chetak_config_common.clock import now_ms, IST; print(f'$svc: {now_ms()}')"
done
# Verify guru MergeError is gone
sleep 60 && docker logs chetak-guru 2>&1 | grep -i "MergeError"  # should be empty

# Layer 5: Lint enforcement (no regressions to inline patterns)
python scripts/ci_audit.py  # includes new timestamp checks
```

## Critical Files

| File | Role |
|------|------|
| `packages/chetak-config-common/src/chetak_config_common/clock.py` | **NEW** — canonical clock module (zero deps, ~150 lines) |
| `packages/chetak-config-common/src/chetak_config_common/df_compat.py` | **NEW** — optional pandas tz normalization |
| `packages/chetak-config-common/tests/test_clock.py` | **NEW** — 35 unit tests |
| `tests/contract/test_timestamp_contracts.py` | **NEW** — 18 enforcement contract tests |
| `tests/contract/test_timestamp_integration.py` | **NEW** — 12 integration + E2E tests |
| `packages/chetak-config-common/src/chetak_config_common/__init__.py` | MODIFY — export clock utilities |
| `packages/chetak-events/src/chetak_events/base.py` | MODIFY — fix deprecated utcnow |
| `packages/chetak-models/src/chetak_models/kill_switch.py` | MODIFY — float→int epoch-ms |
| `packages/chetak-models/src/chetak_models/market_calendar.py` | MODIFY — re-export IST from clock |
| `services/backend/src/services/impl/market_data_service.py` | MODIFY — parse_iso_utc |
| `services/simulation/src/backtesting/walk_forward.py` | MODIFY — iso_to_epoch_ms |
| `services/worker/src/tasks/data_tasks.py` | MODIFY — IST-aware daily bucketing + full-day range |
| `services/worker/src/tasks/risk_tasks.py` | MODIFY — fix column typo `timestamp` → `ts` |
| `scripts/ci_audit.py` | MODIFY — add timestamp convention checks |
| `.claude/settings.json` | MODIFY — QCLAW hook exclusion for clock.py |
| `infrastructure/docker/docker-compose.yml` | MODIFY — add TZ=UTC to all services |

## Test Impact Analysis (pre-verified)

**Tests that WILL PASS (no fix needed):**
- `test_risk.py::TestKillSwitchSyncMessage` (2 tests) — asserts `> 0`, works for float or int
- `test_messaging.py::TestDomainEvent` (3 tests) — field name/type unchanged
- `test_data_tasks.py` (6 tests) — all column-agnostic (check function names, not SQL columns)
- `test_risk_tasks.py::TestRunVaRPipeline` — fully mocked, never executes SQL

**Tests that WILL FAIL (fix required):**
- `worker/tests/test_platform_readiness.py:13` — hardcodes `IST = timezone(...)` → change to `from chetak_config_common.clock import IST`

**RUNTIME BREAKS (no test coverage — need new tests):**
- `market_data_service.py` SQL queries use `timestamp` column (doesn't exist, should be `ts`) — **zero unit tests** for `get_candles()`, `detect_gaps()`, `get_pipeline_status()`
- `risk_tasks.py` VaR SQL uses `timestamp` column — test mocks the entire function, never runs SQL

**DB schema context** (intentional split, NOT a bug):
- OHLCV tables (`ohlcv_1m/5m/15m/30m/1h/daily`): column `ts` (short, high-frequency)
- Other tables (`historical_ticks, fills, trade_log, risk_snapshots`): column `timestamp`
- This is by design — but 2 services query OHLCV tables with the wrong column name

**ACTIVE PRODUCTION BUGS found (column `timestamp` doesn't exist in `ohlcv_*`):**
1. `market_data_service.py:96-99` — 4 queries use `timestamp` on `ohlcv_1m`/`ohlcv_daily` → should be `ts`
2. `risk_tasks.py:70-77` — VaR query uses `timestamp` on `ohlcv_daily` → should be `ts`
3. `autonomous_tasks.py` — mixed (some queries correct, some wrong)

**New tests to add (Phase 7-8):**
- `test_market_data_service_sql.py` — verify `get_candles()`, `detect_gaps()`, `get_pipeline_status()` SQL uses `ts`
- `test_risk_tasks_sql.py` — verify `_compute_var()` SQL column names match schema
- Contract test: grep for `"timestamp"` in SQL strings querying `ohlcv_*` tables → MUST find ZERO matches (only `ts`)
- Contract test: grep for `"ts"` in SQL strings querying non-OHLCV tables → MUST find ZERO matches (only `timestamp`)

**Hypertable/partitioning impact**: NONE — `AT TIME ZONE` in SELECT queries does NOT affect hypertable chunk boundaries, unique constraints, compression, or retention policies. Safe to add.

## Wiring Risks to Verify During Implementation

| Risk | File | Verification |
|------|------|-------------|
| Fyers `exch_feed_time` unit | `fyers_adapter.py` | Confirm `* 1000` before NormalizedTick |
| Zerodha `last_trade_time` unit | `zerodha_adapter.py` | Confirm epoch-s → epoch-ms conversion |
| Multi-TF candle subscriber lookback | `multi_tf_candle_subscriber.py` | Confirm epoch unit matches OHLCV table |
| `AdvancedOrderLeg.timestamp` (float-s) | `advanced_orders.py` | DO NOT change — used in TTL arithmetic |
| Celery Beat IST schedule | `celery_app.py` | Verify crontab uses IST-aware times |
