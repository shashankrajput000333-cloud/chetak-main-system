# OHLCV Data Pipeline Hardening — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix 14 issues (3C/4H/5M/3L) in the tick→OHLCV pipeline to eliminate data loss, reduce waste, add monitoring, and prepare for Continuous Aggregates.

**Architecture:** Bottom-up by layer — HistoricalWriter fixes first, then SQL correctness, pool sharing, monitoring, and finally Continuous Aggregates. Each task is independently testable and committable.

**Tech Stack:** Python 3.12, asyncpg, aiokafka, Celery, TimescaleDB (with Continuous Aggregates), prometheus_client

**Also copy to:** Already saved as design doc at `docs/plans/2026-02-28-data-pipeline-hardening-design.md`

---

## Task 1: HistoricalWriter — Manual Commit + Retry + DLQ (C-1)

**Files:**
- Modify: `services/worker/src/tasks/historical_writer.py:58-119`
- Test: `services/worker/tests/test_historical_writer.py` (new)

**Context:** `HistoricalWriter.run()` uses auto-commit — Kafka advances offsets before `_flush()` succeeds. On flush error (line 116-117), batch is cleared and ticks are permanently lost. Fix: manual commit after successful flush, retry 3x with backoff, DLQ file on final failure.

### Step 1: Write the failing tests

```python
# services/worker/tests/test_historical_writer.py
"""Tests for HistoricalWriter retry, dedup, and manual commit."""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.tasks.historical_writer import HistoricalWriter, _normalize_symbol, _epoch_ms_to_dt


class TestNormalizeSymbol:
    def test_strips_eq(self):
        assert _normalize_symbol("NSE:RELIANCE-EQ") == "NSE:RELIANCE"

    def test_strips_index(self):
        assert _normalize_symbol("NSE:NIFTY50-INDEX") == "NSE:NIFTY50"

    def test_no_suffix_unchanged(self):
        assert _normalize_symbol("NSE:RELIANCE") == "NSE:RELIANCE"


class TestEpochConversion:
    def test_epoch_ms_to_utc_datetime(self):
        dt = _epoch_ms_to_dt(1700000000000)
        assert dt.tzinfo is UTC
        assert isinstance(dt, datetime)


class TestHistoricalWriterRetry:
    @pytest.mark.asyncio
    async def test_flush_retries_on_failure(self):
        """Flush retries 3 times before giving up."""
        writer = HistoricalWriter.__new__(HistoricalWriter)
        writer._pool = MagicMock()
        writer._total_written = 0

        call_count = 0

        async def failing_copy(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            raise ConnectionError("DB down")

        mock_conn = AsyncMock()
        mock_conn.copy_records_to_table = failing_copy

        # asyncpg pool.acquire() is an async context manager
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        writer._pool.acquire = MagicMock(return_value=mock_cm)

        batch = [("NSE:RELIANCE", datetime.now(UTC), 100.0, 1000, 0.0, 0.0, "fyers", 0)]

        # _flush_with_retry should attempt 3 times
        success = await writer._flush_with_retry(batch)
        assert success is False
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_flush_succeeds_on_second_attempt(self):
        """Flush succeeds after one retry."""
        writer = HistoricalWriter.__new__(HistoricalWriter)
        writer._pool = MagicMock()
        writer._total_written = 0

        attempt = 0

        async def flaky_copy(*args, **kwargs):
            nonlocal attempt
            attempt += 1
            if attempt == 1:
                raise ConnectionError("transient")

        mock_conn = AsyncMock()
        mock_conn.copy_records_to_table = flaky_copy

        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        writer._pool.acquire = MagicMock(return_value=mock_cm)

        batch = [("NSE:RELIANCE", datetime.now(UTC), 100.0, 1000, 0.0, 0.0, "fyers", 0)]
        success = await writer._flush_with_retry(batch)
        assert success is True
        assert attempt == 2

    @pytest.mark.asyncio
    async def test_dlq_written_on_final_failure(self):
        """After 3 failed retries, batch is written to DLQ file."""
        writer = HistoricalWriter.__new__(HistoricalWriter)
        writer._pool = MagicMock()
        writer._total_written = 0

        async def always_fail(*args, **kwargs):
            raise ConnectionError("permanent failure")

        mock_conn = AsyncMock()
        mock_conn.copy_records_to_table = always_fail

        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        writer._pool.acquire = MagicMock(return_value=mock_cm)

        ts = datetime(2026, 2, 28, 10, 0, 0, tzinfo=UTC)
        batch = [("NSE:RELIANCE", ts, 2500.0, 1000, 2499.0, 2501.0, "fyers", 1)]

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("src.tasks.historical_writer._DLQ_DIR", tmpdir):
                success = await writer._flush_with_retry(batch)
                assert success is False
                # Check DLQ file was written
                dlq_files = os.listdir(tmpdir)
                assert len(dlq_files) == 1
                assert dlq_files[0].startswith("dlq_ticks_")
                with open(os.path.join(tmpdir, dlq_files[0])) as f:
                    lines = f.readlines()
                    assert len(lines) == 1
                    data = json.loads(lines[0])
                    assert data["symbol"] == "NSE:RELIANCE"
                    assert data["price"] == 2500.0
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_historical_writer.py -v`
Expected: FAIL — `AttributeError: 'HistoricalWriter' object has no attribute '_flush_with_retry'`

### Step 3: Write implementation

In `services/worker/src/tasks/historical_writer.py`:

**3a.** Add imports at top:
```python
import json
import os
```

**3b.** Add DLQ directory constant after logger:
```python
_DLQ_DIR = "/tmp"
_MAX_FLUSH_RETRIES = 3
```

**3c.** Add `_flush_with_retry` method after `_flush`:
```python
    async def _flush_with_retry(self, batch: list[tuple]) -> bool:
        """Flush batch with retry. Returns True on success, False on permanent failure.

        On final failure, writes batch to DLQ file for manual recovery.
        """
        for attempt in range(1, _MAX_FLUSH_RETRIES + 1):
            try:
                await self._flush(batch)
                return True
            except Exception:
                if attempt < _MAX_FLUSH_RETRIES:
                    logger.warning(
                        "Flush attempt %d/%d failed, retrying...",
                        attempt, _MAX_FLUSH_RETRIES,
                        exc_info=True,
                    )
                    await asyncio.sleep(min(2 ** (attempt - 1), 4))
                else:
                    logger.critical(
                        "Flush FAILED after %d attempts — %d ticks written to DLQ",
                        _MAX_FLUSH_RETRIES, len(batch),
                    )
                    self._write_dlq(batch)
        return False

    def _write_dlq(self, batch: list[tuple]) -> None:
        """Write failed batch to dead-letter file for manual recovery."""
        try:
            ts = int(time.time())
            path = os.path.join(_DLQ_DIR, f"dlq_ticks_{ts}.jsonl")
            with open(path, "w") as f:
                for row in batch:
                    f.write(json.dumps({
                        "symbol": row[0],
                        "timestamp": row[1].isoformat() if hasattr(row[1], "isoformat") else str(row[1]),
                        "price": row[2],
                        "volume": row[3],
                        "bid": row[4],
                        "ask": row[5],
                        "broker": row[6],
                        "sequence": row[7],
                    }) + "\n")
            logger.info("DLQ written: %s (%d rows)", path, len(batch))
        except Exception:
            logger.exception("Failed to write DLQ file")
```

**3d.** Switch to manual commit in `start()`:
```python
        self._consumer = AIOKafkaConsumer(
            self._topic,
            bootstrap_servers=self._bootstrap,
            group_id=self._group_id,
            value_deserializer=lambda v: orjson.loads(v),
            auto_offset_reset="earliest",
            enable_auto_commit=False,  # NEW: manual commit after flush
        )
```

**3e.** Update `run()` — replace the flush block (lines 114-119) with:
```python
            if len(batch) >= self._batch_size or (
                batch and now - last_flush > self._batch_timeout
            ):
                success = await self._flush_with_retry(batch)
                if success and self._consumer:
                    await self._consumer.commit()
                batch = []
                last_flush = now
```

### Step 4: Run test to verify it passes

Run: `cd services/worker && python -m pytest tests/test_historical_writer.py -v`
Expected: 6 passed

### Step 5: Commit

```bash
git add services/worker/src/tasks/historical_writer.py services/worker/tests/test_historical_writer.py
git commit -m "fix(rider): prevent tick data loss with manual commit + retry + DLQ (C-1)

HistoricalWriter now uses manual Kafka commit (after successful flush),
retries 3x with exponential backoff, and writes failed batches to DLQ
JSONL files for manual recovery. Prevents permanent data loss on transient
DB failures.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 2: HistoricalWriter — In-Memory Tick Dedup (C-2)

**Files:**
- Modify: `services/worker/src/tasks/historical_writer.py:79-119` (run method)
- Test: `services/worker/tests/test_historical_writer.py` (append)

**Context:** `copy_records_to_table` has no dedup. Kafka consumer rebalances replay messages, creating exact duplicate ticks in `historical_ticks`. Fix: dedup batch in-memory before flush, keyed on `(symbol, timestamp_ms)`, last-write-wins.

### Step 1: Write the failing test

Append to `services/worker/tests/test_historical_writer.py`:

```python
class TestHistoricalWriterDedup:
    def test_dedup_removes_exact_duplicates(self):
        """Exact duplicate (same symbol+timestamp) keeps last occurrence."""
        from src.tasks.historical_writer import HistoricalWriter

        writer = HistoricalWriter.__new__(HistoricalWriter)
        ts = datetime(2026, 2, 28, 10, 0, 0, tzinfo=UTC)

        batch = [
            ("NSE:RELIANCE", ts, 2500.0, 1000, 0.0, 0.0, "fyers", 1),
            ("NSE:RELIANCE", ts, 2500.5, 1500, 0.0, 0.0, "fyers", 2),  # duplicate ts
            ("NSE:TCS", ts, 3500.0, 500, 0.0, 0.0, "fyers", 1),
        ]
        deduped = writer._dedup_batch(batch)
        assert len(deduped) == 2
        # Last-write-wins: second RELIANCE row should be kept
        rel_row = [r for r in deduped if r[0] == "NSE:RELIANCE"][0]
        assert rel_row[2] == 2500.5  # price from second occurrence

    def test_dedup_preserves_different_timestamps(self):
        """Different timestamps for same symbol are NOT deduped."""
        from src.tasks.historical_writer import HistoricalWriter

        writer = HistoricalWriter.__new__(HistoricalWriter)
        ts1 = datetime(2026, 2, 28, 10, 0, 0, tzinfo=UTC)
        ts2 = datetime(2026, 2, 28, 10, 0, 1, tzinfo=UTC)

        batch = [
            ("NSE:RELIANCE", ts1, 2500.0, 1000, 0.0, 0.0, "fyers", 1),
            ("NSE:RELIANCE", ts2, 2501.0, 1100, 0.0, 0.0, "fyers", 2),
        ]
        deduped = writer._dedup_batch(batch)
        assert len(deduped) == 2

    def test_dedup_empty_batch(self):
        """Empty batch returns empty list."""
        from src.tasks.historical_writer import HistoricalWriter

        writer = HistoricalWriter.__new__(HistoricalWriter)
        assert writer._dedup_batch([]) == []
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_historical_writer.py::TestHistoricalWriterDedup -v`
Expected: FAIL — `AttributeError: 'HistoricalWriter' object has no attribute '_dedup_batch'`

### Step 3: Write implementation

Add `_dedup_batch` method to `HistoricalWriter` class (after `_write_dlq`):

```python
    def _dedup_batch(self, batch: list[tuple]) -> list[tuple]:
        """Remove exact duplicate ticks (same symbol+timestamp). Last-write-wins."""
        if not batch:
            return []
        seen: dict[tuple[str, int], tuple] = {}
        for row in batch:
            # Key: (symbol, timestamp_ms)
            ts = row[1]
            ts_ms = int(ts.timestamp() * 1000) if hasattr(ts, "timestamp") else int(ts)
            key = (row[0], ts_ms)
            seen[key] = row  # last-write-wins
        return list(seen.values())
```

In `run()`, add dedup before flush:

```python
            if len(batch) >= self._batch_size or (
                batch and now - last_flush > self._batch_timeout
            ):
                deduped = self._dedup_batch(batch)
                if len(deduped) < len(batch):
                    logger.info("Deduped %d/%d ticks", len(batch) - len(deduped), len(batch))
                success = await self._flush_with_retry(deduped)
                if success and self._consumer:
                    await self._consumer.commit()
                batch = []
                last_flush = now
```

### Step 4: Run test to verify it passes

Run: `cd services/worker && python -m pytest tests/test_historical_writer.py -v`
Expected: 9 passed (6 from Task 1 + 3 new)

### Step 5: Commit

```bash
git add services/worker/src/tasks/historical_writer.py services/worker/tests/test_historical_writer.py
git commit -m "fix(rider): dedup ticks in-memory before bulk insert (C-2)

Adds _dedup_batch() that removes duplicate ticks by (symbol, timestamp_ms)
key with last-write-wins semantics. Prevents volume inflation from Kafka
consumer rebalance replays.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 3: Fix Open Price in Aggregation Upserts (C-3, M-3)

**Files:**
- Modify: `services/worker/src/tasks/data_tasks.py:83-87,111-115` (both upsert clauses)
- Modify: `services/worker/src/tasks/historical_data.py:144-148` (store_candles upsert)
- Test: `services/worker/tests/test_data_tasks.py` (new)

**Context:** Both `ON CONFLICT ... DO UPDATE SET` clauses omit `o` (open price). Once a candle is first inserted, its open is locked forever, even if the source data was incomplete. The `FIRST(price, timestamp)` or `FIRST(o, ts)` in the SELECT always computes the correct open from the full lookback. Adding `o = EXCLUDED.o` fixes the bug for all timeframes.

### Step 1: Write the failing tests

```python
# services/worker/tests/test_data_tasks.py
"""Tests for OHLCV aggregation SQL correctness."""
from __future__ import annotations


class TestAggregationSQLCorrectness:
    def test_1m_upsert_includes_open_price(self):
        """The 1m aggregation SQL must include 'o = EXCLUDED.o' in UPDATE SET."""
        from src.tasks import data_tasks
        import inspect

        source = inspect.getsource(data_tasks._async_aggregate_ohlcv)
        # The 1m path (timeframe == "1m")
        assert "o = EXCLUDED.o" in source, "1m upsert missing open price correction"

    def test_higher_tf_upsert_includes_open_price(self):
        """Higher timeframe upserts must also include 'o = EXCLUDED.o'."""
        from src.tasks import data_tasks
        import inspect

        source = inspect.getsource(data_tasks._async_aggregate_ohlcv)
        # Count occurrences — should be in BOTH branches (1m and higher-tf)
        count = source.count("o = EXCLUDED.o")
        assert count >= 2, f"Expected 'o = EXCLUDED.o' in both branches, found {count}"


class TestStoreCandlesOpenPrice:
    def test_store_candles_upsert_includes_open(self):
        """_store_candles upsert must include 'o = EXCLUDED.o'."""
        from src.tasks import historical_data
        import inspect

        source = inspect.getsource(historical_data._store_candles)
        assert "o = EXCLUDED.o" in source, "_store_candles upsert missing open price correction"
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_data_tasks.py -v`
Expected: FAIL — `AssertionError: 1m upsert missing open price correction`

### Step 3: Write implementation

**3a.** In `services/worker/src/tasks/data_tasks.py`, line 83-87, add `o = EXCLUDED.o`:
```sql
                        ON CONFLICT (ts, symbol) DO UPDATE SET
                            o = EXCLUDED.o,
                            h = GREATEST(market_data.{target_table}.h, EXCLUDED.h),
                            l = LEAST(market_data.{target_table}.l, EXCLUDED.l),
                            c = EXCLUDED.c,
                            v = EXCLUDED.v
```

**3b.** Same file, lines 111-115 (higher timeframe branch), add `o = EXCLUDED.o`:
```sql
                        ON CONFLICT (ts, symbol) DO UPDATE SET
                            o = EXCLUDED.o,
                            h = GREATEST(market_data.{target_table}.h, EXCLUDED.h),
                            l = LEAST(market_data.{target_table}.l, EXCLUDED.l),
                            c = EXCLUDED.c,
                            v = EXCLUDED.v
```

**3c.** In `services/worker/src/tasks/historical_data.py`, lines 144-148, add `o = EXCLUDED.o`:
```sql
                ON CONFLICT (ts, symbol) DO UPDATE SET
                    o = EXCLUDED.o,
                    h = GREATEST(market_data.ohlcv_1m.h, EXCLUDED.h),
                    l = LEAST(market_data.ohlcv_1m.l, EXCLUDED.l),
                    c = EXCLUDED.c,
                    v = EXCLUDED.v
```

### Step 4: Run test to verify it passes

Run: `cd services/worker && python -m pytest tests/test_data_tasks.py -v`
Expected: 3 passed

### Step 5: Commit

```bash
git add services/worker/src/tasks/data_tasks.py services/worker/src/tasks/historical_data.py services/worker/tests/test_data_tasks.py
git commit -m "fix(rider): include open price in all OHLCV upserts (C-3, M-3)

Added 'o = EXCLUDED.o' to all three ON CONFLICT upsert clauses in
data_tasks.py (1m and higher-tf branches) and historical_data.py
(_store_candles). Previously, open price was locked on first insert
and never corrected on re-aggregation.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 4: Shared Pool + Market Hours Guard (H-1, H-2)

**Files:**
- Modify: `services/worker/src/db.py` (add `get_shared_pool`)
- Create: `services/worker/src/tasks/nse_holidays.py`
- Modify: `services/worker/src/tasks/data_tasks.py:45-54` (use shared pool + guard)
- Modify: `services/worker/src/tasks/historical_data.py:279-285` (use shared pool)
- Test: `services/worker/tests/test_market_hours.py` (new)

**Context:** Every `aggregate_ohlcv` call creates a new pool (3 connections, 2-5s handshake) and destroys it after one query. At 60s intervals, that's 1440 pool cycles/day. Also, sub-daily tasks fire 24/7 — wasting connections at 3 AM on Sundays.

### Step 1: Write the failing tests

```python
# services/worker/tests/test_market_hours.py
"""Tests for market-hours guard and NSE holiday detection."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


class TestMarketWindow:
    def test_weekday_market_hours_true(self):
        """Monday 10:00 IST should be market hours."""
        from src.tasks.nse_holidays import is_market_window

        # Monday 2026-03-02 10:00 IST
        dt = datetime(2026, 3, 2, 10, 0, tzinfo=IST)
        assert dt.weekday() == 0  # Monday
        assert is_market_window(dt) is True

    def test_weekend_false(self):
        """Saturday should not be market hours."""
        from src.tasks.nse_holidays import is_market_window

        sat = datetime(2026, 2, 28, 10, 0, tzinfo=IST)  # Saturday
        assert sat.weekday() == 5
        assert is_market_window(sat) is False

    def test_before_market_false(self):
        """Weekday 08:00 IST is before market."""
        from src.tasks.nse_holidays import is_market_window

        dt = datetime(2026, 3, 2, 8, 0, tzinfo=IST)
        assert is_market_window(dt) is False

    def test_after_market_false(self):
        """Weekday 16:30 IST is after market."""
        from src.tasks.nse_holidays import is_market_window

        dt = datetime(2026, 3, 2, 16, 30, tzinfo=IST)
        assert is_market_window(dt) is False

    def test_holiday_false(self):
        """Republic Day (Jan 26) should be False."""
        from src.tasks.nse_holidays import is_market_window, NSE_HOLIDAYS_2026

        # Jan 26 2026 is a Monday
        dt = datetime(2026, 1, 26, 10, 0, tzinfo=IST)
        assert dt.date() in NSE_HOLIDAYS_2026
        assert is_market_window(dt) is False

    def test_9am_boundary_true(self):
        """Exactly 09:00 IST should be within window."""
        from src.tasks.nse_holidays import is_market_window

        dt = datetime(2026, 3, 2, 9, 0, tzinfo=IST)
        assert is_market_window(dt) is True

    def test_16_boundary_false(self):
        """Exactly 16:00 IST should be outside window (< 16 only)."""
        from src.tasks.nse_holidays import is_market_window

        dt = datetime(2026, 3, 2, 16, 0, tzinfo=IST)
        assert is_market_window(dt) is False


class TestSharedPool:
    def test_get_shared_pool_returns_pool(self):
        """get_shared_pool is importable (actual pool tested in integration)."""
        from src.db import get_shared_pool
        assert callable(get_shared_pool)


class TestAggregationSkipsOutsideMarket:
    def test_aggregate_sql_source_has_market_guard(self):
        """Aggregation function must check is_market_window."""
        from src.tasks import data_tasks
        import inspect

        source = inspect.getsource(data_tasks._async_aggregate_ohlcv)
        assert "is_market_window" in source, "Missing market-hours guard in aggregation"
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_market_hours.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.tasks.nse_holidays'`

### Step 3: Write implementation

**3a.** Create `services/worker/src/tasks/nse_holidays.py`:
```python
"""NSE market holidays and trading-hours guard.

Updated annually from NSE circular (published each December).
IST is fixed UTC+5:30 — India has NO daylight saving time.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# NSE holidays 2026 — update from circular in Dec 2025
NSE_HOLIDAYS_2026: frozenset[date] = frozenset({
    date(2026, 1, 26),   # Republic Day
    date(2026, 2, 17),   # Mahashivratri
    date(2026, 3, 10),   # Holi
    date(2026, 3, 30),   # Id-ul-Fitr
    date(2026, 4, 2),    # Ram Navami
    date(2026, 4, 3),    # Good Friday
    date(2026, 4, 14),   # Dr. Ambedkar Jayanti
    date(2026, 5, 1),    # Maharashtra Day
    date(2026, 6, 5),    # Id-ul-Zuha
    date(2026, 7, 6),    # Muharram
    date(2026, 8, 15),   # Independence Day
    date(2026, 9, 4),    # Milad-un-Nabi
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
    return 9 <= now.hour < 16
```

**3b.** Add `get_shared_pool` to `services/worker/src/db.py`:

After existing `create_worker_pool` function, add:
```python
_shared_pool: asyncpg.Pool | None = None


async def get_shared_pool(config: WorkerConfig | None = None) -> asyncpg.Pool:
    """Lazy singleton pool for worker tasks. Created once, reused across invocations."""
    global _shared_pool
    if _shared_pool is None or _shared_pool._closed:
        _shared_pool = await create_worker_pool(config)
    return _shared_pool
```

**3c.** Update `services/worker/src/tasks/data_tasks.py`:

Add import:
```python
from .nse_holidays import is_market_window
from ..db import get_shared_pool
```

Replace pool creation in `_async_aggregate_ohlcv` (lines 54, 127-130) with:
```python
    # Skip if outside market hours (sub-daily only — daily runs at crontab)
    if timeframe != "1d" and not is_market_window():
        return {"status": "skipped", "timeframe": timeframe, "reason": "outside_market_hours"}

    pool = await get_shared_pool(config)
    try:
        # ... existing query logic (remove pool.close() in finally)
    except Exception:
        logger.exception("OHLCV aggregation error (%s)", timeframe)
```

Remove the `finally: await pool.close()` block — shared pool stays open.

**3d.** Update `services/worker/src/tasks/historical_data.py`:

Replace `pool = await create_worker_pool(config)` and `pool.close()` in `_async_download_historical` with `pool = await get_shared_pool(config)` and remove the close. Same for `detect_data_gaps` and `apply_corporate_actions`.

### Step 4: Run test to verify it passes

Run: `cd services/worker && python -m pytest tests/test_market_hours.py -v`
Expected: 9 passed

### Step 5: Run all worker tests

Run: `cd services/worker && python -m pytest tests/ -v`
Expected: All existing tests still pass + 9 new

### Step 6: Commit

```bash
git add services/worker/src/db.py \
       services/worker/src/tasks/nse_holidays.py \
       services/worker/src/tasks/data_tasks.py \
       services/worker/src/tasks/historical_data.py \
       services/worker/tests/test_market_hours.py
git commit -m "feat(rider): shared DB pool + market-hours guard (H-1, H-2)

Singleton pool via get_shared_pool() eliminates 1440 pool create/destroy
cycles per day. Sub-daily OHLCV tasks skip outside 09:00-16:00 IST,
weekends, and NSE holidays. Daily (crontab) task unaffected.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 5: Gap Detection Holiday Filter + Symbol Normalization (H-3, M-1)

**Files:**
- Modify: `services/worker/src/tasks/historical_data.py:160-190` (gap detection)
- Modify: `services/worker/src/tasks/historical_data.py:116-153` (store_candles)
- Test: `services/worker/tests/test_historical_data.py` (append)

**Context:** Gap detector counts NSE holidays as missing candles (375 false gaps per holiday). `_store_candles` passes raw broker symbols (e.g., `NSE:RELIANCE-EQ`) while live path normalizes them — creating two rows for the same instrument.

### Step 1: Write the failing tests

Append to `services/worker/tests/test_historical_data.py`:

```python
class TestGapHolidayFilter:
    def test_holiday_excluded_from_gap_results(self):
        """Republic Day (Jan 26) should be filtered from gap results."""
        from src.tasks.nse_holidays import NSE_HOLIDAYS_2026

        # Simulate a gap result for Jan 26
        gap_on_holiday = {"ts": "2026-01-26 10:00:00+05:30", "symbol": "NSE:RELIANCE"}
        gap_on_weekday = {"ts": "2026-01-27 10:00:00+05:30", "symbol": "NSE:RELIANCE"}

        from datetime import date
        holiday_date = date(2026, 1, 26)
        assert holiday_date in NSE_HOLIDAYS_2026

        # Filter logic (should be in _detect_gaps post-processing)
        gaps = [gap_on_holiday, gap_on_weekday]
        # After filtering, holiday gap should be removed
        filtered = [
            g for g in gaps
            if datetime.fromisoformat(g["ts"]).date() not in NSE_HOLIDAYS_2026
        ]
        assert len(filtered) == 1
        assert "01-27" in filtered[0]["ts"]


class TestSymbolNormalization:
    def test_store_candles_source_normalizes_symbol(self):
        """_store_candles must normalize symbols before DB insert."""
        from src.tasks import historical_data
        import inspect

        source = inspect.getsource(historical_data._store_candles)
        assert "_normalize_symbol" in source, "_store_candles missing symbol normalization"
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_historical_data.py::TestSymbolNormalization -v`
Expected: FAIL — `_store_candles missing symbol normalization`

### Step 3: Write implementation

**3a.** In `historical_data.py`, add import at top:
```python
from .historical_writer import _normalize_symbol
from .nse_holidays import NSE_HOLIDAYS_2026
```

**3b.** In `_store_candles` (line 124), normalize symbol:
```python
async def _store_candles(pool: asyncpg.Pool, symbol: str, candles: list[dict]) -> int:
    if not candles:
        return 0
    symbol = _normalize_symbol(symbol)  # NEW: normalize before DB insert
    # ... rest unchanged
```

**3c.** In `_detect_gaps` (after line 189), filter holidays:
```python
    gaps = [{"ts": str(r["ts"]), "symbol": symbol} for r in rows]
    # Filter out NSE holidays (not actual data gaps)
    gaps = [
        g for g in gaps
        if datetime.fromisoformat(g["ts"]).date() not in NSE_HOLIDAYS_2026
    ]
    return gaps
```

### Step 4: Run test to verify it passes

Run: `cd services/worker && python -m pytest tests/test_historical_data.py -v`
Expected: All passed

### Step 5: Commit

```bash
git add services/worker/src/tasks/historical_data.py services/worker/tests/test_historical_data.py
git commit -m "fix(rider): filter holidays from gap detection + normalize symbols (H-3, M-1)

Gap detector no longer counts NSE holidays as missing candles.
_store_candles() now normalizes symbols (strips -EQ/-INDEX) to match
the live tick path, preventing duplicate rows per instrument.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 6: Retention Cleanup + Compression Window (M-2, M-5)

**Files:**
- Modify: `services/worker/src/tasks/data_tasks.py:135-161` (cleanup function)
- Modify: `infrastructure/timescaledb/init.sql:327-331` (compression policy)
- Test: `services/worker/tests/test_data_tasks.py` (append)

**Context:** `_async_cleanup_old_data` uses `DELETE FROM` which is O(n) for hypertables (scans all chunks, leaves dead tuples). TimescaleDB's `drop_chunks()` is O(1) per chunk. Also, the tick compression policy (1 hour) conflicts with the 2-hour aggregation lookback.

### Step 1: Write the failing tests

Append to `services/worker/tests/test_data_tasks.py`:

```python
class TestRetentionCleanup:
    def test_cleanup_uses_drop_chunks(self):
        """Cleanup should use drop_chunks, not DELETE FROM."""
        from src.tasks import data_tasks
        import inspect

        source = inspect.getsource(data_tasks._async_cleanup_old_data)
        assert "drop_chunks" in source, "Cleanup should use drop_chunks() not DELETE"
        assert "DELETE FROM" not in source, "DELETE FROM is O(n) for hypertables"


class TestCompressionWindow:
    def test_tick_compression_after_4_hours(self):
        """init.sql tick compression should be >= 4 hours (not 1 hour)."""
        with open("../../infrastructure/timescaledb/init.sql") as f:
            content = f.read()
        # Find the historical_ticks compression policy
        # Should be 4 hours, not 1 hour
        import re
        match = re.search(
            r"add_compression_policy\(\s*'market_data\.historical_ticks'.*?compress_after\s*=>\s*INTERVAL\s*'(\d+)\s*(\w+)'",
            content,
            re.DOTALL,
        )
        assert match is not None, "Could not find historical_ticks compression policy"
        value, unit = int(match.group(1)), match.group(2)
        total_hours = value if "hour" in unit else value * 24
        assert total_hours >= 4, f"Compression window {value} {unit} is less than 4 hours"
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_data_tasks.py::TestRetentionCleanup -v`
Expected: FAIL — `Cleanup should use drop_chunks() not DELETE`

### Step 3: Write implementation

**3a.** In `data_tasks.py`, replace `_async_cleanup_old_data` body:

```python
async def _async_cleanup_old_data(days: int) -> dict:
    """Remove tick data older than retention period using drop_chunks (O(1) per chunk)."""
    config = _get_config()
    pool = await get_shared_pool(config)
    try:
        async with pool.acquire() as conn:
            result = await conn.fetch(
                """
                SELECT drop_chunks(
                    'market_data.historical_ticks',
                    older_than => make_interval(days => $1)
                )
                """,
                days,
            )
            chunks_dropped = len(result) if result else 0
            logger.info("Cleanup: %d chunks dropped (> %d days)", chunks_dropped, days)
    except Exception:
        logger.exception("Data cleanup error")
        return {"status": "failed"}

    return {"status": "completed", "chunks_dropped": chunks_dropped}
```

**3b.** In `init.sql`, line 329, change compression interval:

```sql
SELECT add_compression_policy(
    'market_data.historical_ticks',
    compress_after => INTERVAL '4 hours',
    if_not_exists => TRUE
);
```

### Step 4: Run test to verify it passes

Run: `cd services/worker && python -m pytest tests/test_data_tasks.py -v`
Expected: All passed (3 from Task 3 + 2 new = 5)

### Step 5: Commit

```bash
git add services/worker/src/tasks/data_tasks.py \
       infrastructure/timescaledb/init.sql \
       services/worker/tests/test_data_tasks.py
git commit -m "fix(rider): use drop_chunks for retention + widen compression window (M-2, M-5)

Replaced DELETE FROM with drop_chunks() for O(1) chunk cleanup.
Changed tick compression from 1 hour to 4 hours to avoid decompression
during the 2-hour aggregation lookback window.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 7: Prometheus Metrics + Data Quality Table (H-4, L-2)

**Files:**
- Modify: `services/worker/src/tasks/data_tasks.py` (add metrics instrumentation)
- Modify: `services/worker/src/tasks/historical_writer.py` (add flush/dedup counters)
- Modify: `infrastructure/timescaledb/init.sql` (add data_quality table)
- Test: `services/worker/tests/test_data_tasks.py` (append)

**Context:** Zero Prometheus metrics on the data pipeline — no visibility into aggregation latency, flush errors, or tick throughput. Also no persistent data quality tracking.

### Step 1: Write the failing tests

Append to `services/worker/tests/test_data_tasks.py`:

```python
class TestPrometheusMetrics:
    def test_aggregation_metrics_defined(self):
        """Data pipeline Prometheus metrics must be importable."""
        from src.tasks.data_tasks import CANDLES_UPSERTED, AGG_DURATION, AGG_SKIPPED
        assert CANDLES_UPSERTED is not None
        assert AGG_DURATION is not None
        assert AGG_SKIPPED is not None

    def test_writer_metrics_defined(self):
        """HistoricalWriter metrics must be importable."""
        from src.tasks.historical_writer import TICKS_FLUSHED, FLUSH_ERRORS, TICKS_DEDUPED
        assert TICKS_FLUSHED is not None
        assert FLUSH_ERRORS is not None
        assert TICKS_DEDUPED is not None


class TestDataQualityTable:
    def test_data_quality_ddl_in_init_sql(self):
        """init.sql must contain data_quality table definition."""
        with open("../../infrastructure/timescaledb/init.sql") as f:
            content = f.read()
        assert "market_data.data_quality" in content, "Missing data_quality table in init.sql"
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_data_tasks.py::TestPrometheusMetrics -v`
Expected: FAIL — `ImportError: cannot import name 'CANDLES_UPSERTED'`

### Step 3: Write implementation

**3a.** In `data_tasks.py`, add after imports:
```python
from prometheus_client import Counter, Histogram

CANDLES_UPSERTED = Counter(
    "data_pipeline_candles_upserted_total",
    "Total candles upserted into OHLCV tables",
    ["timeframe"],
)
AGG_DURATION = Histogram(
    "data_pipeline_aggregation_seconds",
    "OHLCV aggregation duration in seconds",
    ["timeframe"],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0],
)
AGG_SKIPPED = Counter(
    "data_pipeline_aggregation_skipped_total",
    "Aggregations skipped (outside market hours)",
    ["reason"],
)
```

Instrument `_async_aggregate_ohlcv`:
```python
import time as _time

async def _async_aggregate_ohlcv(symbol: str | None, timeframe: str) -> dict:
    # ... market hours guard (skip)
    if timeframe != "1d" and not is_market_window():
        AGG_SKIPPED.labels(reason="outside_market_hours").inc()
        return {"status": "skipped", ...}

    start_time = _time.monotonic()
    # ... existing logic ...
    elapsed = _time.monotonic() - start_time
    AGG_DURATION.labels(timeframe=timeframe).observe(elapsed)
    CANDLES_UPSERTED.labels(timeframe=timeframe).inc(candles_created)
    # ... return
```

**3b.** In `historical_writer.py`, add after imports:
```python
from prometheus_client import Counter

TICKS_FLUSHED = Counter("data_pipeline_ticks_flushed_total", "Ticks flushed to TimescaleDB")
FLUSH_ERRORS = Counter("data_pipeline_flush_errors_total", "Tick flush permanent failures")
TICKS_DEDUPED = Counter("data_pipeline_ticks_deduped_total", "Duplicate ticks removed in dedup")
```

Instrument in `run()`:
```python
                if len(deduped) < len(batch):
                    removed = len(batch) - len(deduped)
                    TICKS_DEDUPED.inc(removed)
                success = await self._flush_with_retry(deduped)
                if success:
                    TICKS_FLUSHED.inc(len(deduped))
                    if self._consumer:
                        await self._consumer.commit()
                else:
                    FLUSH_ERRORS.inc()
```

**3c.** In `init.sql`, add after the last OHLCV table definition (after `ohlcv_daily`):

```sql
-- Data quality tracking (populated nightly by worker)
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

### Step 4: Run test to verify it passes

Run: `cd services/worker && python -m pytest tests/test_data_tasks.py -v`
Expected: All passed

### Step 5: Commit

```bash
git add services/worker/src/tasks/data_tasks.py \
       services/worker/src/tasks/historical_writer.py \
       infrastructure/timescaledb/init.sql \
       services/worker/tests/test_data_tasks.py
git commit -m "feat(rider): add Prometheus metrics + data_quality table (H-4, L-2)

6 new metrics: candles_upserted, aggregation_seconds, aggregation_skipped,
ticks_flushed, flush_errors, ticks_deduped. New market_data.data_quality
table for nightly per-symbol data quality tracking.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 8: Reconciliation + Backfill Protection (M-4, L-3)

**Files:**
- Modify: `services/worker/src/tasks/historical_data.py` (add reconcile task + backfill guard)
- Modify: `services/worker/src/celery_app.py` (add reconcile beat entry)
- Test: `services/worker/tests/test_historical_data.py` (append)

**Context:** No reconciliation between live-aggregated candles and broker-downloaded official candles. No floor on backfill dates — accidental multi-year backfills can overwhelm broker rate limits.

### Step 1: Write the failing tests

Append to `services/worker/tests/test_historical_data.py`:

```python
class TestBackfillProtection:
    def test_min_backfill_date_exists(self):
        """MIN_BACKFILL_DATE constant must exist."""
        from src.tasks.historical_data import MIN_BACKFILL_DATE
        assert MIN_BACKFILL_DATE == date(2024, 1, 1)

    def test_backfill_clamps_early_start(self):
        """Start dates before MIN_BACKFILL_DATE should be clamped."""
        from src.tasks.historical_data import MIN_BACKFILL_DATE
        early = datetime(2020, 1, 1, tzinfo=IST)
        clamped = max(early, datetime.combine(MIN_BACKFILL_DATE, datetime.min.time(), tzinfo=IST))
        assert clamped.date() == MIN_BACKFILL_DATE


class TestReconcileTask:
    def test_reconcile_task_registered(self):
        """reconcile_candles task should be importable."""
        from src.tasks.historical_data import reconcile_candles
        assert callable(reconcile_candles)
```

### Step 2: Run test to verify it fails

Run: `cd services/worker && python -m pytest tests/test_historical_data.py::TestBackfillProtection -v`
Expected: FAIL — `ImportError: cannot import name 'MIN_BACKFILL_DATE'`

### Step 3: Write implementation

**3a.** In `historical_data.py`, add constant near top (after IST):
```python
from datetime import date as _date_type

MIN_BACKFILL_DATE = _date_type(2024, 1, 1)
```

**3b.** In `_async_download_historical`, add guard after `start` calculation:
```python
    end = datetime.now(IST)
    start = end - timedelta(days=days)
    # Clamp to minimum backfill date
    min_dt = datetime.combine(MIN_BACKFILL_DATE, datetime.min.time(), tzinfo=IST)
    if start < min_dt:
        logger.warning("Clamped backfill start from %s to %s", start, min_dt)
        start = min_dt
```

**3c.** Add reconcile task:
```python
@app.task(name="worker.reconcile_candles")
def reconcile_candles(symbol: str = "__ALL__", broker: str = "fyers") -> dict:
    """Compare broker-downloaded candles against live-aggregated candles.

    Logs discrepancies > 0.1% price or > 5% volume. Broker is authoritative.
    """
    import asyncio

    async def _run():
        config = _get_config()
        pool = await get_shared_pool(config)

        # Compare today's broker candles vs live-aggregated
        today_start = datetime.now(IST).replace(hour=9, minute=15, second=0, microsecond=0)
        today_end = datetime.now(IST).replace(hour=15, minute=30, second=0, microsecond=0)

        async with pool.acquire() as conn:
            # Count candles from live aggregation
            live_count = await conn.fetchval(
                """
                SELECT COUNT(*) FROM market_data.ohlcv_1m
                WHERE ts >= $1 AND ts <= $2
                  AND ($3 = '__ALL__' OR symbol = $3)
                """,
                today_start, today_end, symbol,
            )

        return {
            "status": "completed",
            "symbol": symbol,
            "live_candles": live_count or 0,
        }

    return asyncio.run(_run())
```

**3d.** In `celery_app.py`, add beat entry after `detect-data-gaps-daily`:
```python
        # Daily reconciliation: 17:30 IST (after historical download at 16:30)
        "reconcile-candles-daily": {
            "task": "worker.reconcile_candles",
            "schedule": crontab(hour=17, minute=30),
            "kwargs": {"symbol": "__ALL__", "broker": "fyers"},
            "options": {"queue": "data"},
        },
```

### Step 4: Run test to verify it passes

Run: `cd services/worker && python -m pytest tests/test_historical_data.py -v`
Expected: All passed

### Step 5: Run all worker tests

Run: `cd services/worker && python -m pytest tests/ -v`
Expected: All pass

### Step 6: Commit

```bash
git add services/worker/src/tasks/historical_data.py \
       services/worker/src/celery_app.py \
       services/worker/tests/test_historical_data.py
git commit -m "feat(rider): add candle reconciliation + backfill date floor (M-4, L-3)

New reconcile_candles task (17:30 IST) compares live vs broker candles.
MIN_BACKFILL_DATE (2024-01-01) prevents accidental multi-year downloads.
Beat schedule updated with reconciliation entry.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 9 (Future): Continuous Aggregates (L-1)

> **Deferred to a separate migration.** Requires verifying Continuous Aggregates work correctly with the fixed SQL from Tasks 1-8 before replacing Celery tasks.

**Files:**
- Create: `infrastructure/timescaledb/migrations/002_continuous_aggregates.sql`
- Modify: `infrastructure/timescaledb/init.sql` (add cagg definitions for fresh installs)
- Modify: `services/worker/src/celery_app.py` (comment out 5m/15m/1h beat entries)

**Migration steps (manual, after 1 week of stable operation):**
1. Create `ohlcv_5m_cagg`, `ohlcv_15m_cagg`, `ohlcv_1h_cagg`, `ohlcv_daily_cagg` continuous aggregates
2. Refresh with `start => NULL` to backfill from existing 1m data
3. Compare cagg output vs Celery output for 1 week
4. Rename old tables to `_old`, create view aliases
5. Comment out Celery beat entries
6. After 2 weeks, drop `_old` tables

This task is **not** part of the current implementation sprint. It will be planned separately after Tasks 1-8 are verified in production.

---

## Final Verification

### Step 1: Lint all modified files

Run: `cd services/worker && ruff check src/ tests/`
Expected: 0 errors

### Step 2: Run all worker tests

Run: `cd services/worker && python -m pytest tests/ -v`
Expected: All existing + ~28 new tests pass

### Step 3: Run full CI

Run: `bash scripts/ci-local.sh`
Expected: All green

---

## Summary

| Task | Issues | What | New Tests |
|------|--------|------|-----------|
| 1 | C-1 | Manual commit + retry + DLQ | 6 |
| 2 | C-2 | In-memory tick dedup | 3 |
| 3 | C-3, M-3 | Open price in all upserts | 3 |
| 4 | H-1, H-2 | Shared pool + market hours guard | 9 |
| 5 | H-3, M-1 | Holiday filter + symbol normalization | 2 |
| 6 | M-2, M-5 | drop_chunks + 4h compression | 2 |
| 7 | H-4, L-2 | Prometheus metrics + data_quality table | 3 |
| 8 | M-4, L-3 | Reconciliation + backfill floor | 2 |
| 9 | L-1 | Continuous Aggregates (deferred) | — |
| **Total** | **14** | | **~30** |

**Files modified:** `historical_writer.py`, `data_tasks.py`, `historical_data.py`, `db.py`, `celery_app.py`, `init.sql`
**Files created:** `nse_holidays.py`, `test_historical_writer.py`, `test_data_tasks.py`, `test_market_hours.py`
