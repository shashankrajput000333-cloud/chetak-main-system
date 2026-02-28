# OHLCV Data Pipeline Hardening — Design Document

**Date:** 2026-02-28
**Author:** Shashank + Claude
**Scope:** 14 issues (3 Critical, 4 High, 5 Medium, 3 Low)
**Services:** Worker (rider), TimescaleDB (vault)
**Approach:** Bottom-up by layer — fixes build on each other

---

## Problem Statement

The OHLCV data pipeline (ticks → 1m → 5m/15m/1h/daily) has 14 identified issues ranging from data loss on flush failure to wasted DB connections on weekends. A full audit of `data_tasks.py`, `historical_writer.py`, `historical_data.py`, `db.py`, and `init.sql` revealed:

- **3 Critical**: Tick data loss, volume inflation, wrong open price
- **4 High**: Pool churn, 24/7 firing, holiday-blind gaps, no metrics
- **5 Medium**: Symbol mismatch, slow cleanup, cascading errors, no reconciliation, compression conflict
- **3 Low**: Continuous aggregates, quality table, backfill protection

## Architecture Decisions

### AD-1: Layer-by-layer fix ordering (not severity-based)

**Context:** Issues span 3 files and 2 infra layers (TimescaleDB policies, Celery scheduling). Some have dependencies (H-1 pool sharing benefits all tasks; C-3 open fix must precede L-1 continuous aggregates).

**Decision:** Fix bottom-up: Writer → SQL → Pool/Scheduling → Monitoring → Continuous Aggregates.

**Rationale:** Each layer is independently testable. Pool fix benefits all subsequent work. Continuous aggregates added last — they depend on correct SQL first.

### AD-2: In-memory dedup for ticks (not staging table)

**Context:** C-2 volume inflation comes from Kafka rebalance replays inserting duplicate ticks. Options: (a) staging table + ON CONFLICT, (b) in-memory dict dedup, (c) unique index + COPY to temp table.

**Decision:** In-memory dict dedup before COPY. Key: `(symbol, timestamp_ms)`, last-write-wins.

**Rationale:** `historical_ticks` legitimately has sub-second data. Adding a unique index would require schema changes and break the append-only design. In-memory dedup handles the common case (exact replay duplicates) with zero schema changes.

### AD-3: Continuous Aggregates as views aliased to existing table names

**Context:** L-1 replaces Celery re-aggregation (5m/15m/1h/daily) with TimescaleDB Continuous Aggregates. But backtester and engine query `ohlcv_5m`, `ohlcv_15m`, etc.

**Decision:** Create continuous aggregates with `_cagg` suffix, then alias via `CREATE VIEW ohlcv_5m AS SELECT * FROM ohlcv_5m_cagg`. Drop old tables after migration verification.

**Rationale:** Zero code changes needed in consumers. View aliases maintain backward compatibility.

### AD-4: Manual Kafka commit (not auto-commit) for HistoricalWriter

**Context:** C-1 data loss happens because auto-commit advances offsets before flush succeeds.

**Decision:** Switch to `enable_auto_commit=False` + manual `await consumer.commit()` after successful flush.

**Rationale:** At-least-once delivery is acceptable (dedup handles duplicates via AD-2). At-most-once (current auto-commit) causes data loss.

### AD-5: NSE holidays as Python constant (not DB table)

**Context:** H-2 and H-3 need market holiday awareness. Options: (a) DB table, (b) Python set, (c) external API.

**Decision:** Python set constant in `nse_holidays.py`, manually updated annually (NSE publishes calendar in December).

**Rationale:** Only ~15 holidays per year. DB lookup adds latency and a failure mode. External API adds dependency. A Python set is simple, fast, and auditable.

---

## Design by Layer

### Layer 1: HistoricalWriter (C-1, C-2)

**File:** `services/worker/src/tasks/historical_writer.py`

**C-1: Flush failure → data loss**

Before:
```
consume (auto-commit) → batch → flush (error) → batch=[] → ticks lost
```

After:
```
consume (manual commit) → batch → flush → commit → batch=[]
                                    ↓ (error, 3 retries)
                              DLQ file + CRITICAL log
```

Changes:
- `AIOKafkaConsumer(enable_auto_commit=False)`
- `await self._consumer.commit()` after successful `_flush()`
- Retry loop (3 attempts, exponential backoff 1s/2s/4s) in `run()` before giving up
- On final failure: write batch as JSONL to `/tmp/dlq_ticks_{epoch}.jsonl` + log CRITICAL
- Add `data_pipeline_flush_errors_total` Prometheus counter

**C-2: Volume inflation from duplicate ticks**

Before:
```
batch = [(sym, ts, price, vol, ...), ...]  # may contain exact duplicates
COPY batch → historical_ticks  # duplicates inserted
```

After:
```
batch = [(sym, ts, price, vol, ...), ...]
deduped = {(sym, ts_ms): row for row in batch}  # last-write-wins
COPY deduped.values() → historical_ticks
```

Changes:
- Dedup dict keyed on `(symbol, int(timestamp.timestamp() * 1000))` before `_flush()`
- Log dedup count: `"Deduped %d/%d ticks"`
- Add `data_pipeline_ticks_deduped_total` counter

### Layer 2: Aggregation SQL (C-3, M-3)

**Files:** `services/worker/src/tasks/data_tasks.py`, `services/worker/src/tasks/historical_data.py`

**C-3 + M-3: Open price locked on first insert**

Before (both `data_tasks.py:83-87` and `historical_data.py:144-148`):
```sql
ON CONFLICT (ts, symbol) DO UPDATE SET
    h = GREATEST(...), l = LEAST(...), c = EXCLUDED.c, v = EXCLUDED.v
```

After:
```sql
ON CONFLICT (ts, symbol) DO UPDATE SET
    o = EXCLUDED.o,
    h = GREATEST(...), l = LEAST(...), c = EXCLUDED.c, v = EXCLUDED.v
```

Why `o = EXCLUDED.o` is safe:
- `EXCLUDED.o` comes from `FIRST(price, timestamp)` (ticks) or `FIRST(o, ts)` (1m candles)
- Both compute the correct open from the full lookback window every time
- Re-aggregation always produces the right open — overwriting is correct

### Layer 3: Shared Pool + Market Hours (H-1, H-2)

**Files:** `services/worker/src/db.py`, `services/worker/src/tasks/data_tasks.py`

**H-1: Pool churn (create+destroy every 60s)**

Add to `db.py`:
```python
_shared_pool: asyncpg.Pool | None = None

async def get_shared_pool(config: WorkerConfig | None = None) -> asyncpg.Pool:
    """Lazy singleton pool for worker tasks. Created once, reused."""
    global _shared_pool
    if _shared_pool is None or _shared_pool._closed:
        _shared_pool = await create_worker_pool(config)
    return _shared_pool
```

Update `data_tasks.py` and `historical_data.py`: replace `pool = await create_worker_pool(...)` + `pool.close()` with `pool = await get_shared_pool(...)` (no close).

Keep `create_worker_pool()` for one-off tasks that need isolation.

**H-2: Tasks fire 24/7**

Add `services/worker/src/tasks/nse_holidays.py`:
```python
"""NSE market holidays and trading hours."""
from __future__ import annotations
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# NSE holidays 2026 (update annually from NSE circular in December)
NSE_HOLIDAYS_2026: frozenset[date] = frozenset({
    date(2026, 1, 26),   # Republic Day
    date(2026, 2, 17),   # Mahashivratri (tentative)
    date(2026, 3, 10),   # Holi
    date(2026, 3, 30),   # Id-ul-Fitr (tentative)
    date(2026, 4, 2),    # Ram Navami
    date(2026, 4, 3),    # Good Friday
    date(2026, 4, 14),   # Dr. Ambedkar Jayanti
    date(2026, 5, 1),    # Maharashtra Day
    date(2026, 6, 5),    # Id-ul-Zuha (tentative)
    date(2026, 7, 6),    # Muharram (tentative)
    date(2026, 8, 15),   # Independence Day
    date(2026, 9, 4),    # Milad-un-Nabi (tentative)
    date(2026, 10, 2),   # Mahatma Gandhi Jayanti
    date(2026, 10, 20),  # Dussehra
    date(2026, 11, 9),   # Diwali (Laxmi Pujan)
    date(2026, 11, 10),  # Diwali (Balipratipada)
    date(2026, 11, 30),  # Guru Nanak Jayanti
    date(2026, 12, 25),  # Christmas
})

def is_market_window(now: datetime | None = None) -> bool:
    """True if within NSE extended session (09:00-16:00 IST, weekday, non-holiday)."""
    if now is None:
        now = datetime.now(IST)
    if now.weekday() >= 5:
        return False
    if now.date() in NSE_HOLIDAYS_2026:
        return False
    hour = now.hour
    return 9 <= hour < 16
```

Add early-return guard to `_async_aggregate_ohlcv()`:
```python
if not is_market_window():
    return {"status": "skipped", "reason": "outside_market_hours", ...}
```

### Layer 4: Gap Detection + Symbol Normalization (H-3, M-1)

**Files:** `services/worker/src/tasks/historical_data.py`

**H-3: Gap detector ignores holidays**

Post-filter in Python after the SQL query:
```python
gaps = [g for g in gaps if _parse_date(g["ts"]) not in NSE_HOLIDAYS_2026]
```

Simpler than modifying the SQL query (which would need to pass a holiday array).

**M-1: Symbol normalization mismatch**

Apply `_normalize_symbol()` in `_store_candles()`:
```python
from ..tasks.historical_writer import _normalize_symbol
# ... in _store_candles:
symbol = _normalize_symbol(symbol)
```

Or extract `_normalize_symbol` to a shared utility (`services/worker/src/utils.py`).

### Layer 5: Retention + Compression (M-2, M-5)

**Files:** `services/worker/src/tasks/data_tasks.py`, `infrastructure/timescaledb/init.sql`

**M-2: DELETE instead of drop_chunks()**

Replace:
```python
DELETE FROM market_data.historical_ticks WHERE timestamp < NOW() - make_interval(days => $1)
```

With:
```python
SELECT drop_chunks('market_data.historical_ticks', older_than => make_interval(days => $1))
```

Note: `add_retention_policy` in init.sql already handles this automatically. The Celery task becomes a safety net / manual trigger only.

**M-5: Compression window conflicts with lookback**

In `init.sql`, change:
```sql
-- Before
compress_after => INTERVAL '1 hour'
-- After
compress_after => INTERVAL '4 hours'
```

4 hours > 2-hour lookback window, ensuring the aggregation always reads uncompressed data.

### Layer 6: Monitoring (H-4, L-2)

**Files:** `services/worker/src/tasks/data_tasks.py`, `services/worker/src/tasks/historical_writer.py`, `infrastructure/timescaledb/init.sql`

**H-4: Prometheus metrics**

```python
from prometheus_client import Counter, Histogram, Gauge

CANDLES_UPSERTED = Counter("data_pipeline_candles_upserted_total", "Candles upserted", ["timeframe"])
AGG_DURATION = Histogram("data_pipeline_aggregation_seconds", "Aggregation duration", ["timeframe"])
TICKS_FLUSHED = Counter("data_pipeline_ticks_flushed_total", "Ticks flushed to DB")
FLUSH_ERRORS = Counter("data_pipeline_flush_errors_total", "Tick flush failures")
TICKS_DEDUPED = Counter("data_pipeline_ticks_deduped_total", "Duplicate ticks removed")
AGG_SKIPPED = Counter("data_pipeline_aggregation_skipped_total", "Aggregations skipped", ["reason"])
```

**L-2: Data quality summary table**

```sql
CREATE TABLE IF NOT EXISTS market_data.data_quality (
    ts DATE NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    candle_count_1m INTEGER DEFAULT 0,
    gap_count INTEGER DEFAULT 0,
    max_gap_minutes INTEGER DEFAULT 0,
    volume_total BIGINT DEFAULT 0,
    first_candle_ts TIMESTAMPTZ,
    last_candle_ts TIMESTAMPTZ,
    reconciled BOOLEAN DEFAULT FALSE,
    broker_mismatch_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (ts, symbol)
);
```

Populated by a nightly task at 17:30 IST (after download + reconciliation).

### Layer 7: Reconciliation + Backfill (M-4, L-3)

**File:** `services/worker/src/tasks/historical_data.py`

**M-4: No reconciliation**

New task `reconcile_candles`: runs at 17:00 IST (after historical download).
1. For each symbol, fetch official broker 1m candles for today
2. Compare against live-aggregated `ohlcv_1m` candles
3. Log discrepancies > 0.1% price or > 5% volume
4. Broker candle is authoritative — overwrite on mismatch
5. Update `data_quality.reconciled = TRUE`

**L-3: Backfill date floor**

Add constant:
```python
MIN_BACKFILL_DATE = date(2024, 1, 1)
```

Check in `_async_download_historical()`:
```python
if start.date() < MIN_BACKFILL_DATE:
    start = datetime.combine(MIN_BACKFILL_DATE, time.min, tzinfo=IST)
    logger.warning("Clamped backfill start to %s", MIN_BACKFILL_DATE)
```

### Layer 8: Continuous Aggregates (L-1)

**Files:** `infrastructure/timescaledb/init.sql` (or migration), `services/worker/src/celery_app.py`

Create continuous aggregates for 5m, 15m, 1h, daily:

```sql
-- Example: 5-minute continuous aggregate
CREATE MATERIALIZED VIEW market_data.ohlcv_5m_cagg
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('5 minutes', ts) AS ts,
    symbol,
    FIRST(o, ts) AS o,
    MAX(h) AS h,
    MIN(l) AS l,
    LAST(c, ts) AS c,
    SUM(v)::bigint AS v
FROM market_data.ohlcv_1m
GROUP BY time_bucket('5 minutes', ts), symbol
WITH NO DATA;

SELECT add_continuous_aggregate_policy('market_data.ohlcv_5m_cagg',
    start_offset => INTERVAL '2 hours',
    end_offset => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '5 minutes');

-- Alias for backward compatibility
CREATE OR REPLACE VIEW market_data.ohlcv_5m_view AS
SELECT * FROM market_data.ohlcv_5m_cagg;
```

Migration strategy:
1. Create `_cagg` views alongside existing tables
2. Verify data matches for 1 week
3. Rename old tables to `_old`, create view aliases with original names
4. Comment out Celery beat entries (keep code as fallback)
5. After 2 weeks stable, drop `_old` tables

Celery beat changes: Comment out `aggregate-ohlcv-5m`, `aggregate-ohlcv-15m`, `aggregate-ohlcv-1h`. Keep `aggregate-ohlcv-1m` (ticks→1m) and `aggregate-ohlcv-daily` active until daily cagg is verified.

---

## Task Summary

| # | Layer | Issues | Key Changes |
|---|-------|--------|-------------|
| 1 | HistoricalWriter | C-1, C-2 | Manual commit, retry+DLQ, in-memory dedup |
| 2 | Aggregation SQL | C-3, M-3 | Add `o = EXCLUDED.o` to all upserts |
| 3 | Pool + Scheduling | H-1, H-2 | Singleton pool, market-hours guard |
| 4 | Gap + Symbols | H-3, M-1 | Holiday filter, normalize in _store_candles |
| 5 | Retention + Compression | M-2, M-5 | drop_chunks(), 4h compression window |
| 6 | Monitoring | H-4, L-2 | Prometheus metrics, data_quality table |
| 7 | Reconciliation | M-4, L-3 | Broker reconcile task, backfill floor |
| 8 | Continuous Aggregates | L-1 | TimescaleDB caggs, Celery fallback disabled |

**Estimated new tests:** 25-30
**Files modified:** 5 (data_tasks.py, historical_writer.py, historical_data.py, db.py, init.sql)
**Files created:** 2 (nse_holidays.py, migration SQL)
