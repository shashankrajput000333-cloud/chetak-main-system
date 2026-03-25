# Platform Overhaul Master Plan v1.0

> **Date**: 2026-03-25 | **Status**: APPROVED | **Sprints**: 8 | **Tasks**: 47
> **Context**: Full-day forensic audit across 12 pipelines, API layer, ML feedback, DB persistence, UI, quant correctness, development workflows.
> **Design Principle**: TDD-first. Every task starts with failing tests, then implementation, then verification.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Diagrams](#2-architecture-diagrams)
3. [Sprint 1: Data Foundation + Backup](#3-sprint-1-data-foundation--backup)
4. [Sprint 2: ML Pipeline Unblock](#4-sprint-2-ml-pipeline-unblock)
5. [Sprint 3: Feedback Loop Wiring](#5-sprint-3-feedback-loop-wiring)
6. [Sprint 4: API Layer Redesign](#6-sprint-4-api-layer-redesign)
7. [Sprint 5: Dashboard + Reports](#7-sprint-5-dashboard--reports)
8. [Sprint 6: Quant Correctness](#8-sprint-6-quant-correctness)
9. [Sprint 7: Persistence + Schema](#9-sprint-7-persistence--schema)
10. [Sprint 8: Integration Tests + Monitoring Agent](#10-sprint-8-integration-tests--monitoring-agent)
11. [Claude Agent: Production Lifecycle Monitor](#11-claude-agent-production-lifecycle-monitor)
12. [CLAUDE.md Updates](#12-claudemd-updates)
13. [CI Pipeline Updates](#13-ci-pipeline-updates)
14. [Verification & Acceptance Criteria](#14-verification--acceptance-criteria)

---

## 1. Executive Summary

### Root Cause
Every pipeline's components exist and pass unit tests individually. The failures are consistently **last-mile wiring**: wrong config values, uncalled functions, disconnected consumers, ephemeral storage without DB fallback. Each gap is 5-50 lines to fix but cascades catastrophically.

### What This Plan Achieves

| Metric | Before | After |
|--------|--------|-------|
| Historical data | 15mo, 11 symbols | 10yr, 202 symbols |
| ML models trained | 0 (never) | 10+ per symbol, auto-promote |
| Symbol selection | Hardcoded 7 | Dynamic top-20, daily rotation |
| Dashboard accuracy | Lies after 15:30 IST | Correct 24/7 (DB fallback) |
| Daily reports | Manual API queries | Auto JSON + file + frontend page |
| P&L accuracy | Overstated (no fees) | Transaction costs deducted |
| Data safety | 0 backups | Daily pg_dump + rsync to local |
| E2E tests | 0 | ~200 across 4 pipelines |
| Production monitoring | Manual | Claude agent + health watchdog |

### Design Principles

1. **TDD-First**: Every task starts with failing tests, then implementation
2. **Reuse > Rebuild**: 90% of infrastructure exists. Wire, don't rewrite
3. **DB Fallback**: Every Redis-sourced API has a persistent DB fallback
4. **Meta Envelope**: Every API response includes market_phase + data_freshness
5. **Celery chain()**: Dependent tasks use chain/chord, not independent schedules
6. **Wiring = Verified**: New CI stage validates all code is wired end-to-end

---

## 2. Architecture Diagrams

### 2.1 Daily Lifecycle (IST Timeline)

```mermaid
gantt
    title Chetak Daily Lifecycle (IST)
    dateFormat HH:mm
    axisFormat %H:%M

    section Overnight
    Claude platform-auditor     :02:00, 30min
    pg_dump backup + rsync      :03:00, 30min

    section Pre-Market
    pre_market orchestrator     :06:00, 15min
    ensure_ml_ready             :08:00, 30min
    sync_instruments            :08:30, 10min
    rank_universe_premarket     :08:30, 15min
    READINESS GATE              :crit, 09:00, 15min

    section Market Hours
    market_open                 :09:15, 1min
    tick_processing             :09:15, 375min
    fill_processing             :09:15, 375min
    health_check_2m             :09:15, 375min

    section Post-Market
    EOD squareoff               :15:15, 15min
    post_market flush           :15:30, 15min
    eod_summary (notify)        :15:45, 5min
    daily_narrative (report)    :15:50, 10min

    section Evening Pipeline
    download_historical         :active, 16:00, 30min
    train_ml_models             :16:30, 60min
    auto_backtest               :17:30, 30min
    autopilot_daily             :18:00, 15min
    walk_forward_validate       :23:00, 30min
    bulk_historical_download    :22:00, 120min
```

### 2.2 API Data Flow with Meta Envelope

```mermaid
flowchart TD
    FE[Frontend] -->|REST + WS| BE[Backend forge:8000]

    subgraph "Response Envelope (ALL endpoints)"
        META["meta: {
            market_phase: open|closed,
            data_freshness: live|stale,
            prices_as_of_ms: 1234567890,
            next_refresh_ms: 3000,
            trading_mode: paper|live
        }"]
    end

    subgraph "Read Path (Redis Primary, DB Fallback)"
        R1[Redis engine:daily_pnl] -->|30s TTL| D1[Dashboard today_pnl]
        DB1[DB trade_log aggregate] -->|Fallback| D1
        R2[Redis ticks:symbol] -->|Live| P1[Positions LTP]
        DB2[DB ohlcv_daily last close] -->|Fallback| P1
        R3[Redis perf:*] -->|90d TTL| W1[Win Rate]
        DB3[DB trade_log COUNT] -->|Fallback| W1
    end

    subgraph "WebSocket (with sequence numbers)"
        WS["seq: 12345, channel: orders|ticks|decisions|regime"]
        WS -->|"resume(last_seq)"| REPLAY[Server replays missed events]
    end
```

### 2.3 ML Feedback Loop (Corrected Wiring)

```mermaid
flowchart TD
    TICK[Tick Arrives] --> IND[IndicatorEngine]
    IND --> STRAT[Strategy.on_tick]
    STRAT --> SIG[Signal]
    SIG --> SS[SignalService.handle_signal]

    SS --> ML_PRED[ModelServer.predict]
    ML_PRED --> ML_SCORE[ml_penalty 0.0-1.0]
    ML_SCORE --> SIZING[AdaptiveSizer + Penalties]
    SIZING --> ORDER[OrderRequest]

    ORDER --> FILL[Fill Processing]
    FILL --> OUTCOME["Record Outcome
    (actual P&L from fills table)"]

    OUTCOME --> ACC[AccuracyTracker]
    ACC --> PERSIST["Persist to DB
    ml_features.prediction_audit"]

    PERSIST --> DL["daily_learning task (16:45)
    Read from prediction_audit table"]

    DL --> CHECK["check_promotion()
    challenger > champion by 2%?"]
    CHECK -->|Yes| PROMOTE[Swap Redis model keys]
    CHECK -->|No| KEEP[Keep current champion]

    DL --> DEGRADE{Accuracy < 45% for 3 days?}
    DEGRADE -->|Yes| RETRAIN[train_models_batch.delay]
    RETRAIN --> ML_PRED

    subgraph "Currently Broken (FIX in Sprint 2-3)"
        style OUTCOME fill:#f96
        style PERSIST fill:#f96
        style CHECK fill:#f96
    end
```

### 2.4 Data Download Safety Architecture

```mermaid
flowchart TD
    START[bulk_historical_download task] --> META[Read data_sync_metadata table]
    META --> GAP["Compute gaps per symbol:
    last_date → today"]

    GAP --> BATCH["Batch 10 symbols per yf.download()
    sleep 3s + random(0,1) between batches"]

    BATCH --> DL[yf.download with repair=True]

    DL --> VALIDATE["Validate:
    1. Row count vs exchange_calendars
    2. High >= Low
    3. Volume >= 0
    4. No >20% gap vs prev close
    5. Compute SHA-256 checksum"]

    VALIDATE -->|Pass| INSERT["Upsert to ohlcv_daily
    ON CONFLICT DO UPDATE"]
    VALIDATE -->|Fail| DLQ["Log to data_quality table
    skip symbol, continue batch"]

    INSERT --> UPDATE_META["Update data_sync_metadata:
    last_date, row_count, checksum"]

    DL -->|429 Rate Limit| BACKOFF["Exponential backoff:
    5s * 2^attempt + random(0,2)
    max 3 retries per batch"]
    BACKOFF --> DL

    DL -->|Network Error| CIRCUIT["Circuit breaker:
    3 consecutive failures = 60s pause"]
    CIRCUIT --> DL
```

### 2.5 Backup & Restore Architecture

```mermaid
flowchart TD
    subgraph VPS["VPS 160.250.205.59"]
        VAULT[chetak-vault TimescaleDB]
        VAULT -->|"03:00 IST daily"| PGDUMP["pg_dump --format=custom
        trading_db > /backups/daily/"]
        PGDUMP --> OHLCV["Separate OHLCV dump:
        pg_dump --table 'market_data.ohlcv_*'
        > /backups/ohlcv/"]
        OHLCV --> SYNC_META["Write sync_status.json:
        {date, tables, row_counts, schema_version}"]
    end

    subgraph LOCAL["Local PC (Windows)"]
        RSYNC["rsync over SSH (03:30 IST)
        /backups/ → C:/chetak-backups/"]
        RSYNC --> ARCHIVE["30-day rolling retention
        weekly full + daily differential"]
    end

    VPS -->|rsync| LOCAL

    subgraph RESTORE["Fresh VPS Deploy"]
        NEW_VPS[New VPS] --> DOCKER["docker compose up -d
        vault pulse herald"]
        DOCKER --> COPY["scp latest.dump from local/VPS"]
        COPY --> PG_RESTORE["pg_restore -d trading_db latest.dump"]
        PG_RESTORE --> VERIFY["Verify: row counts match sync_status.json"]
        VERIFY --> START["docker compose up -d (all services)"]
    end
```

### 2.6 Production Monitoring Architecture

```mermaid
flowchart TD
    subgraph "Claude Agent (Scheduled)"
        CLAUDE["production-lifecycle-monitor
        Daily 02:00 IST via CronCreate"]
        CLAUDE --> API_CHECK["Check 9 API endpoints:
        /health, /pipeline-status,
        /ml-comparison, /market-data/status,
        /autopilot-log, /trading/orders,
        /reports/pnl, /strategies,
        /risk/kill-switch/status"]
        API_CHECK --> REPORT["Generate structured audit report"]
        REPORT --> SAVE["Save to /var/reports/audit/"]
    end

    subgraph "Hawkeye Monitor (Continuous)"
        HW["27 event types across 4 sources"]
        HW --> CLI[CLI Sink - stdout]
        HW --> DIGEST["DailyDigestSink - NEW
        Accumulates RICH events
        Publishes at 16:00 IST"]
    end

    subgraph "Health Check Task (Every 2min)"
        HC["Extended health check:
        + Data freshness
        + ML model age
        + Universe ranking age
        + Pipeline failure count"]
        HC --> REDIS["platform:health:today Redis key"]
    end

    subgraph "Frontend System Monitor Page"
        FE["New /system-monitor page
        useSystemHealth() 10s
        usePipelineStatus() 30s
        useReadinessStatus() 30s"]
    end

    REDIS --> FE
    DIGEST --> FILE["JSON file: /var/reports/daily/"]
    DIGEST --> EMAIL["Email via SMTP (optional)"]
    FILE --> FE_REPORT["Frontend /reports page"]
```

---

## 3. Sprint 1: Data Foundation + Backup

**Duration**: 3-4 days | **Depends on**: Nothing | **Unblocks**: Sprint 2 (ML), Sprint 4 (API)

### Task 1.1: Add `data_sync_metadata` Table

**Files**: `infrastructure/timescaledb/init.sql`

**TDD**:
```python
# tests/integration/test_data_sync_metadata.py
class TestDataSyncMetadata:
    async def test_table_exists(self, pool):
        row = await pool.fetchval(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema='market_data' AND table_name='data_sync_metadata'"
        )
        assert row == 1

    async def test_upsert_metadata(self, pool):
        await pool.execute("""
            INSERT INTO market_data.data_sync_metadata
            (symbol, resolution, first_date, last_date, row_count, checksum, source)
            VALUES ('NSE:RELIANCE', '1d', '2016-01-01', '2026-03-25', 2500, 'sha256...', 'yahoo')
            ON CONFLICT (symbol, resolution) DO UPDATE SET
            last_date = EXCLUDED.last_date, row_count = EXCLUDED.row_count,
            checksum = EXCLUDED.checksum, last_synced_at = NOW()
        """)
        row = await pool.fetchrow(
            "SELECT * FROM market_data.data_sync_metadata WHERE symbol='NSE:RELIANCE'"
        )
        assert row['row_count'] == 2500

    async def test_gap_detection_query(self, pool):
        """Symbols where last_date < yesterday should need sync."""
        # Insert stale record
        await pool.execute("""
            INSERT INTO market_data.data_sync_metadata
            (symbol, resolution, first_date, last_date, row_count, source)
            VALUES ('NSE:TCS', '1d', '2024-01-01', '2025-12-31', 500, 'yahoo')
        """)
        stale = await pool.fetch(
            "SELECT symbol FROM market_data.data_sync_metadata "
            "WHERE last_date < CURRENT_DATE - INTERVAL '1 day'"
        )
        assert any(r['symbol'] == 'NSE:TCS' for r in stale)
```

**Schema** (add to init.sql):
```sql
CREATE TABLE market_data.data_sync_metadata (
    symbol VARCHAR(50) NOT NULL,
    resolution VARCHAR(10) NOT NULL,  -- '1m', '5m', '1d'
    first_date DATE,
    last_date DATE,
    row_count INTEGER DEFAULT 0,
    checksum VARCHAR(64),             -- SHA-256 of data
    source VARCHAR(20) DEFAULT 'yahoo',
    last_synced_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (symbol, resolution)
);
CREATE INDEX idx_sync_stale ON market_data.data_sync_metadata (last_date);
```

### Task 1.2: Fix Celery Beat `years=10`

**File**: `services/worker/src/celery_app.py` line ~254

**Change**: `"years": 1` -> `"years": 10`

**TDD**:
```python
# tests/contract/test_celery_beat_config.py
def test_bulk_download_years_is_10():
    """Bulk download must fetch 10 years, not 1."""
    from services.worker.src.celery_app import app
    sched = app.conf.beat_schedule.get("bulk-historical-download", {})
    assert sched.get("kwargs", {}).get("years") == 10, \
        "bulk_historical_download must use years=10 for full Nifty 200 history"
```

### Task 1.3: Safe Batch Download with Integrity Checks

**File**: `services/worker/src/tasks/historical_data.py`

**TDD**:
```python
# tests/test_safe_download.py
class TestSafeBatchDownload:
    def test_batch_size_10(self):
        """Download batches must not exceed 10 symbols per call."""
        batches = list(_create_batches(symbols=list(range(25)), batch_size=10))
        assert len(batches) == 3
        assert len(batches[0]) == 10
        assert len(batches[2]) == 5

    def test_ohlcv_validation_rejects_invalid(self):
        """High < Low should be rejected."""
        import pandas as pd
        df = pd.DataFrame({'Open': [100], 'High': [90], 'Low': [95],
                          'Close': [92], 'Volume': [1000]})
        errors = validate_ohlcv(df, symbol="TEST")
        assert len(errors) > 0
        assert "High < Low" in errors[0]

    def test_ohlcv_validation_accepts_valid(self):
        df = pd.DataFrame({'Open': [100], 'High': [105], 'Low': [95],
                          'Close': [102], 'Volume': [1000]})
        errors = validate_ohlcv(df, symbol="TEST")
        assert len(errors) == 0

    def test_gap_detection_finds_missing_days(self):
        """Compare downloaded dates against exchange calendar."""
        import pandas as pd
        dates = pd.DatetimeIndex(['2026-03-23', '2026-03-25'])  # Missing 24th
        gaps = detect_gaps(dates, exchange='XNSE',
                          start='2026-03-23', end='2026-03-25')
        assert '2026-03-24' in [str(g) for g in gaps]

    def test_checksum_changes_on_data_change(self):
        import pandas as pd
        df1 = pd.DataFrame({'Close': [100, 101]})
        df2 = pd.DataFrame({'Close': [100, 102]})
        assert compute_checksum(df1) != compute_checksum(df2)

    @pytest.mark.asyncio
    async def test_rate_limit_backoff(self):
        """On 429, must wait exponentially before retry."""
        attempts = []
        async def mock_download(*args, **kwargs):
            attempts.append(time.time())
            if len(attempts) < 3:
                raise Exception("429 Too Many Requests")
            return pd.DataFrame({'Close': [100]})
        # First retry after ~5s, second after ~10s
        await download_with_backoff(mock_download, "TEST", backoff_base=5)
        assert len(attempts) == 3
        assert attempts[1] - attempts[0] >= 4  # ~5s
        assert attempts[2] - attempts[1] >= 9  # ~10s
```

**Implementation Pattern** (yfinance Context7 API reference):
```python
import yfinance as yf
import hashlib
import time
import random

BATCH_SIZE = 10
SLEEP_BETWEEN = 3.0
MAX_RETRIES = 3
BACKOFF_BASE = 5

async def safe_bulk_download(
    symbols: list[str],
    years: int = 10,
    source: str = "yahoo",
    pool = None,
) -> dict:
    """Download OHLCV with rate limiting, validation, and metadata tracking."""
    from exchange_calendars import get_calendar
    cal = get_calendar("XNSE")
    end_date = date.today()
    start_date = end_date - timedelta(days=years * 365)

    results = {"downloaded": 0, "skipped": 0, "failed": 0, "gaps": []}

    # Check existing metadata to skip up-to-date symbols
    existing = await _load_sync_metadata(pool, source)

    for i in range(0, len(symbols), BATCH_SIZE):
        batch = symbols[i:i + BATCH_SIZE]

        # Filter: only symbols that need updating
        batch_to_download = []
        for sym in batch:
            meta = existing.get((sym, "1d"))
            if meta and meta["last_date"] >= end_date - timedelta(days=2):
                results["skipped"] += 1
                continue
            batch_to_download.append(sym)

        if not batch_to_download:
            continue

        # Download with retry + backoff
        for attempt in range(MAX_RETRIES):
            try:
                # yfinance bulk download (Context7: yf.download)
                df = yf.download(
                    batch_to_download,
                    start=str(start_date),
                    end=str(end_date),
                    interval="1d",
                    threads=False,
                    repair=True,
                    auto_adjust=True,
                    timeout=30,
                )
                break
            except Exception as e:
                if "429" in str(e) or attempt < MAX_RETRIES - 1:
                    wait = BACKOFF_BASE * (2 ** attempt) + random.uniform(0, 2)
                    logger.warning("Rate limited, waiting %.1fs (attempt %d)", wait, attempt + 1)
                    await asyncio.sleep(wait)
                else:
                    logger.error("Failed batch %s: %s", batch_to_download, e)
                    results["failed"] += len(batch_to_download)
                    break

        # Validate + upsert per symbol
        for sym in batch_to_download:
            sym_df = df[sym] if len(batch_to_download) > 1 else df
            sym_df = sym_df.dropna()

            # Validate OHLCV integrity
            errors = validate_ohlcv(sym_df, symbol=sym)
            if errors:
                logger.warning("Validation errors for %s: %s", sym, errors)
                await _log_data_quality(pool, sym, errors)
                continue

            # Detect gaps against exchange calendar
            gaps = detect_gaps(sym_df.index, exchange="XNSE",
                              start=str(start_date), end=str(end_date))
            if gaps:
                results["gaps"].extend([(sym, str(g)) for g in gaps])

            # Upsert to DB
            await _upsert_ohlcv_daily(pool, sym, sym_df)

            # Update metadata
            checksum = compute_checksum(sym_df)
            await _upsert_sync_metadata(pool, sym, "1d",
                first_date=sym_df.index[0].date(),
                last_date=sym_df.index[-1].date(),
                row_count=len(sym_df),
                checksum=checksum,
                source=source,
            )
            results["downloaded"] += 1

        # Rate limit: sleep between batches
        await asyncio.sleep(SLEEP_BETWEEN + random.uniform(0, 1))

    return results
```

### Task 1.4: Backup Scripts

**Files**: `scripts/backup-daily.sh`, `scripts/restore-from-backup.sh`

**TDD**:
```python
# tests/test_backup_scripts.py
class TestBackupScripts:
    def test_backup_script_exists(self):
        assert Path("scripts/backup-daily.sh").exists()

    def test_restore_script_exists(self):
        assert Path("scripts/restore-from-backup.sh").exists()

    def test_backup_script_is_executable(self):
        assert os.access("scripts/backup-daily.sh", os.X_OK)

    def test_backup_creates_dump_file(self):
        """Integration: run backup and verify file created."""
        result = subprocess.run(
            ["bash", "scripts/backup-daily.sh", "--dry-run"],
            capture_output=True, text=True,
        )
        assert "DRY RUN" in result.stdout
        assert "pg_dump" in result.stdout
```

**backup-daily.sh**:
```bash
#!/bin/bash
set -euo pipefail

BACKUP_DIR="/backups/daily"
OHLCV_DIR="/backups/ohlcv"
DATE=$(date +%Y%m%d_%H%M%S)
CONTAINER="chetak-vault"
DB_NAME="trading_db"
DB_USER="chetak"
RETENTION_DAYS=30

mkdir -p "$BACKUP_DIR" "$OHLCV_DIR"

echo "[$(date)] Starting daily backup..."

# Full DB dump (custom format for selective restore)
docker exec "$CONTAINER" pg_dump \
    -U "$DB_USER" -d "$DB_NAME" \
    --format=custom --compress=9 \
    --no-owner --no-privileges \
    > "$BACKUP_DIR/trading_db_${DATE}.dump"

echo "[$(date)] Full dump: $(du -h $BACKUP_DIR/trading_db_${DATE}.dump | cut -f1)"

# Separate OHLCV dump (largest tables, for quick data-only restore)
docker exec "$CONTAINER" pg_dump \
    -U "$DB_USER" -d "$DB_NAME" \
    --format=custom --compress=9 \
    --table='market_data.ohlcv_*' \
    --table='market_data.historical_ticks' \
    --table='market_data.data_sync_metadata' \
    > "$OHLCV_DIR/ohlcv_${DATE}.dump"

echo "[$(date)] OHLCV dump: $(du -h $OHLCV_DIR/ohlcv_${DATE}.dump | cut -f1)"

# Generate sync metadata
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -t -A -c "
SELECT json_build_object(
    'backup_date', '${DATE}',
    'schema_version', 'v1.0',
    'tables', (SELECT json_agg(json_build_object(
        'schema', schemaname, 'table', tablename,
        'rows', n_live_tup
    )) FROM pg_stat_user_tables),
    'ohlcv_daily_rows', (SELECT COUNT(*) FROM market_data.ohlcv_daily),
    'ohlcv_1m_rows', (SELECT COUNT(*) FROM market_data.ohlcv_1m),
    'ticks_rows', (SELECT COUNT(*) FROM market_data.historical_ticks),
    'strategies_count', (SELECT COUNT(*) FROM strategies),
    'instruments_count', (SELECT COUNT(*) FROM instruments)
);" > "$BACKUP_DIR/sync_status_${DATE}.json"

# Cleanup old backups
find "$BACKUP_DIR" -name "*.dump" -mtime +${RETENTION_DAYS} -delete
find "$OHLCV_DIR" -name "*.dump" -mtime +${RETENTION_DAYS} -delete

echo "[$(date)] Backup complete. Files in $BACKUP_DIR"
```

**restore-from-backup.sh**:
```bash
#!/bin/bash
set -euo pipefail

BACKUP_FILE="${1:-$(ls -t /backups/daily/trading_db_*.dump | head -1)}"
CONTAINER="chetak-vault"
DB_NAME="trading_db"
DB_USER="chetak"

echo "[$(date)] Restoring from: $BACKUP_FILE"

# Drop existing data (careful!)
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -c "
    DROP SCHEMA IF EXISTS market_data CASCADE;
    DROP SCHEMA IF EXISTS ml_features CASCADE;
    DROP SCHEMA IF EXISTS analytics CASCADE;
"

# Restore
cat "$BACKUP_FILE" | docker exec -i "$CONTAINER" pg_restore \
    -U "$DB_USER" -d "$DB_NAME" \
    --no-owner --no-privileges --clean --if-exists

# Verify
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -c "
    SELECT schemaname, tablename, n_live_tup
    FROM pg_stat_user_tables
    ORDER BY n_live_tup DESC
    LIMIT 20;
"

echo "[$(date)] Restore complete. Verify row counts above."
```

### Task 1.5: Fix Task Ordering with Celery chain()

**File**: `services/worker/src/celery_app.py`

**TDD**:
```python
# tests/contract/test_task_ordering.py
def test_download_before_train():
    """Download must complete BEFORE training starts."""
    from celery_app import app
    download_hour = app.conf.beat_schedule["download-historical"]["schedule"].hour
    train_hour = app.conf.beat_schedule["retrain-models"]["schedule"].hour
    assert download_hour < train_hour, \
        f"Download ({download_hour}:00) must run before train ({train_hour}:00)"

def test_backtest_before_autopilot():
    """Backtest must complete BEFORE autopilot allocates."""
    from celery_app import app
    bt = app.conf.beat_schedule["auto-backtest-daily"]["schedule"]
    ap = app.conf.beat_schedule["autopilot-daily"]["schedule"]
    # backtest hour < autopilot hour
    assert bt.hour < ap.hour or (bt.hour == ap.hour and bt.minute < ap.minute)
```

**Implementation**: Reorder beat schedule:
```python
# FIXED ordering (was: train 16:00, download 16:30 — backwards)
"download-historical": {
    "schedule": crontab(hour=16, minute=0),    # 16:00 (was 16:30)
    "queue": "data",
},
"retrain-models": {
    "schedule": crontab(hour=17, minute=0),    # 17:00 (was 16:00)
    "queue": "ml_training",
},
"auto-backtest-daily": {
    "schedule": crontab(hour=17, minute=30),   # 17:30 (was 17:00)
    "queue": "simulation",
},
"autopilot-daily": {
    "schedule": crontab(hour=18, minute=0),    # 18:00 (was 17:30)
    "queue": "simulation",
},
"bulk-historical-download": {
    "schedule": crontab(hour=22, minute=0),
    "kwargs": {"years": 10, "source": "yahoo"},  # FIXED: was years=1
    "queue": "data",
},
```

### Sprint 1 Verification

```bash
# After Sprint 1, verify:
# 1. data_sync_metadata table exists
docker exec chetak-vault psql -U chetak -d trading_db \
  -c "SELECT COUNT(*) FROM market_data.data_sync_metadata;"

# 2. Historical data downloaded (check after bulk download runs)
docker exec chetak-vault psql -U chetak -d trading_db \
  -c "SELECT COUNT(DISTINCT symbol), MIN(ts::date), MAX(ts::date) FROM market_data.ohlcv_daily;"

# 3. Backup exists
ls -la /backups/daily/

# 4. Task ordering correct
cd services/worker && pytest tests/contract/test_task_ordering.py -v

# 5. All Sprint 1 tests pass
pytest tests/integration/test_data_sync_metadata.py -v
pytest tests/test_safe_download.py -v
```

---

## 4. Sprint 2: ML Pipeline Unblock

**Duration**: 2-3 days | **Depends on**: Sprint 1 (data) | **Unblocks**: Sprint 3 (feedback)

### Task 2.1: Verify ML Dependencies in Docker

**File**: `infrastructure/docker/Dockerfile.deps-base`

**TDD**:
```python
# tests/contract/test_ml_dependencies.py
def test_xgboost_importable():
    import xgboost  # Should not raise ImportError

def test_lightgbm_importable():
    import lightgbm

def test_catboost_importable():
    import catboost

def test_scikit_learn_importable():
    from sklearn.model_selection import TimeSeriesSplit
```

### Task 2.2: Fix Outcome Heuristic (Use Actual P&L)

**File**: `services/worker/src/tasks/autonomous_tasks.py` (daily_learning)

**TDD**:
```python
# tests/test_outcome_heuristic.py
class TestOutcomeFromFills:
    def test_buy_then_sell_higher_is_win(self):
        """BUY at 100, SELL at 110 = win (not just BUY=win)."""
        fills = [
            {"side": "buy", "fill_price_paisa": 10000, "order_id": "o1"},
            {"side": "sell", "fill_price_paisa": 11000, "order_id": "o1"},
        ]
        outcome = compute_trade_outcome(fills)
        assert outcome == 1  # win

    def test_buy_then_sell_lower_is_loss(self):
        """BUY at 100, SELL at 90 = loss."""
        fills = [
            {"side": "buy", "fill_price_paisa": 10000, "order_id": "o1"},
            {"side": "sell", "fill_price_paisa": 9000, "order_id": "o1"},
        ]
        outcome = compute_trade_outcome(fills)
        assert outcome == 0  # loss

    def test_sell_then_buy_lower_is_win(self):
        """Short: SELL at 100, BUY at 90 = win."""
        fills = [
            {"side": "sell", "fill_price_paisa": 10000, "order_id": "o1"},
            {"side": "buy", "fill_price_paisa": 9000, "order_id": "o1"},
        ]
        outcome = compute_trade_outcome(fills)
        assert outcome == 1  # win (short trade)
```

### Task 2.3: Add prediction_audit Table

**File**: `infrastructure/timescaledb/init.sql`

**Schema**:
```sql
CREATE TABLE ml_features.prediction_audit (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    model_type VARCHAR(50) NOT NULL,
    prediction FLOAT NOT NULL,
    actual_direction FLOAT,
    actual_pnl FLOAT,
    confidence FLOAT,
    regime VARCHAR(20),
    strategy_id VARCHAR(100),
    correct BOOLEAN,
    PRIMARY KEY (ts, symbol, model_type)
);
SELECT create_hypertable('ml_features.prediction_audit', 'ts', chunk_time_interval => INTERVAL '7 days');
ADD retention_policy('ml_features.prediction_audit', INTERVAL '180 days');
```

### Task 2.4: Wire check_promotion() in daily_learning

**File**: `services/worker/src/tasks/autonomous_tasks.py`

**TDD**:
```python
# tests/test_daily_learning_promotion.py
class TestDailyLearningPromotion:
    @pytest.mark.asyncio
    async def test_challenger_promoted_when_better(self):
        """If challenger accuracy > champion for 20+ days, promote."""
        redis = MockRedis()
        # Set champion accuracy 60%, challenger 70%, 100+ predictions
        redis.hset("ml:accuracy:champion:xgboost", mapping={"correct": 60, "total": 100})
        redis.hset("ml:accuracy:challenger:xgboost", mapping={"correct": 70, "total": 100})
        redis.set("ml:challenger:xgboost:start_date", "2026-03-01")

        promoted = await _check_and_promote_challengers(redis, today="2026-03-25")
        assert promoted == ["xgboost"]

    @pytest.mark.asyncio
    async def test_challenger_not_promoted_insufficient_data(self):
        """If challenger has < 100 predictions, don't promote."""
        redis = MockRedis()
        redis.hset("ml:accuracy:challenger:xgboost", mapping={"correct": 9, "total": 10})
        promoted = await _check_and_promote_challengers(redis, today="2026-03-25")
        assert promoted == []
```

---

## 5. Sprint 3: Feedback Loop Wiring

**Duration**: 2-3 days | **Depends on**: Sprint 2 (ML) | **Unblocks**: Sprint 5 (dashboard)

### Task 3.1: Connect Backtest Results -> Autopilot Allocation

**File**: `services/worker/src/tasks/autopilot_tasks.py`

**TDD**:
```python
# tests/test_autopilot_backtest_integration.py
class TestAutopilotReadsBacktest:
    @pytest.mark.asyncio
    async def test_allocation_weighted_by_backtest_sharpe(self):
        """Strategies with higher backtest Sharpe get more allocation."""
        redis = MockRedis()
        # Strategy A: Sharpe 2.0, Strategy B: Sharpe 0.5
        redis.set("backtest:ranking:strat_a:2026-03-25",
                   json.dumps({"sharpe": 2.0, "max_dd": 0.05}))
        redis.set("backtest:ranking:strat_b:2026-03-25",
                   json.dumps({"sharpe": 0.5, "max_dd": 0.15}))

        allocations = await _compute_autopilot_allocations(
            redis, strategies=["strat_a", "strat_b"], budget=10000
        )
        assert allocations["strat_a"] > allocations["strat_b"]
```

### Task 3.2: Connect Walk-Forward -> Strategy Disable

**File**: `services/worker/src/tasks/autopilot_tasks.py`

**TDD**:
```python
# tests/test_walkforward_disable.py
class TestWalkForwardDisable:
    @pytest.mark.asyncio
    async def test_strategy_disabled_if_not_viable_3_days(self):
        """If walk-forward says not viable for 3 consecutive runs, disable."""
        redis = MockRedis()
        for d in ["2026-03-23", "2026-03-24", "2026-03-25"]:
            redis.set(f"autonomous:walkforward:results:strat_bad:{d}",
                       json.dumps({"viable": False, "sharpe": -0.5}))

        disabled = await _check_walkforward_viability(redis, ["strat_bad"])
        assert "strat_bad" in disabled
```

### Task 3.3: Persist Regime Win-Rate

**File**: `services/strategy-engine/src/analytics/performance_tracker.py`

**TDD**:
```python
# tests/test_regime_persistence.py
class TestRegimeWinRatePersistence:
    @pytest.mark.asyncio
    async def test_save_and_restore(self):
        tracker = PerformanceTracker()
        tracker.record_regime_outcome("strat_a", "normal", win=True)
        tracker.record_regime_outcome("strat_a", "normal", win=False)

        # Save to Redis
        await tracker.save_regime_outcomes(redis)

        # New tracker restores
        tracker2 = PerformanceTracker()
        await tracker2.restore_regime_outcomes(redis)

        wr = tracker2.get_regime_win_rate("strat_a", "normal")
        assert wr == 0.5  # 1 win / 2 total
```

---

## 6. Sprint 4: API Layer Redesign

**Duration**: 3-4 days | **Depends on**: Sprint 1 (data) | **Unblocks**: Sprint 5 (dashboard)

### Task 4.1: Response Meta Envelope

**File**: `services/backend/src/api/v1/schemas/envelope.py` (NEW)

**TDD**:
```python
# tests/test_response_envelope.py
class TestResponseEnvelope:
    def test_meta_includes_market_phase(self):
        meta = build_response_meta()
        assert meta.market_phase in ("pre_market", "open", "post_market", "closed")

    def test_meta_includes_trading_mode(self):
        meta = build_response_meta()
        assert meta.trading_mode in ("paper", "live")

    def test_next_refresh_varies_by_phase(self):
        open_meta = build_response_meta(phase="open")
        closed_meta = build_response_meta(phase="closed")
        assert open_meta.next_refresh_ms < closed_meta.next_refresh_ms

    def test_stale_detection(self):
        old_ts = now_ms() - 120_000  # 2 min ago
        meta = build_response_meta(prices_as_of_ms=old_ts, phase="open")
        assert meta.is_stale is True

    def test_fresh_during_market(self):
        meta = build_response_meta(prices_as_of_ms=now_ms(), phase="open")
        assert meta.is_stale is False
```

**Implementation** (FastAPI Context7 reference - response models):
```python
# services/backend/src/api/v1/schemas/envelope.py
from __future__ import annotations
from pydantic import BaseModel
from chetak_config_common.clock import now_ms, IST
from datetime import datetime, time as dt_time

class ResponseMeta(BaseModel):
    timestamp_ms: int
    market_phase: str          # pre_market|open|post_market|closed
    data_freshness: str        # live|delayed|closing|stale
    prices_as_of_ms: int | None = None
    next_refresh_ms: int
    trading_mode: str          # paper|live
    is_stale: bool

_REFRESH_MS = {
    "open": 3_000, "pre_market": 10_000,
    "post_market": 30_000, "closed": 300_000,
}

def get_market_phase() -> str:
    now = datetime.now(IST).time()
    if dt_time(9, 0) <= now < dt_time(9, 15):
        return "pre_market"
    elif dt_time(9, 15) <= now < dt_time(15, 30):
        return "open"
    elif dt_time(15, 30) <= now < dt_time(16, 0):
        return "post_market"
    return "closed"

def build_response_meta(
    prices_as_of_ms: int | None = None,
    phase: str | None = None,
    trading_mode: str = "paper",
) -> ResponseMeta:
    phase = phase or get_market_phase()
    ts = now_ms()
    stale = False
    freshness = "live"

    if prices_as_of_ms and phase == "open":
        age_ms = ts - prices_as_of_ms
        if age_ms > 60_000:
            stale = True
            freshness = "stale"
        elif age_ms > 15_000:
            freshness = "delayed"
    elif phase in ("post_market", "closed"):
        freshness = "closing"

    return ResponseMeta(
        timestamp_ms=ts,
        market_phase=phase,
        data_freshness=freshness,
        prices_as_of_ms=prices_as_of_ms,
        next_refresh_ms=_REFRESH_MS[phase],
        trading_mode=trading_mode,
        is_stale=stale,
    )
```

### Task 4.2: Dashboard DB Fallback

**File**: `services/backend/src/services/impl/system_service.py`

**TDD**:
```python
# tests/test_dashboard_fallback.py
class TestDashboardDBFallback:
    @pytest.mark.asyncio
    async def test_pnl_from_redis_when_fresh(self):
        redis = MockRedis()
        redis.set("engine:daily_pnl", "1234.56")
        svc = SystemServiceImpl(redis_reader=redis, trade_log_repo=mock_repo)
        result = await svc.get_today_pnl()
        assert result == 1234.56

    @pytest.mark.asyncio
    async def test_pnl_from_db_when_redis_empty(self):
        redis = MockRedis()  # No key set
        mock_repo = AsyncMock()
        mock_repo.aggregate_today_pnl.return_value = -100.89
        svc = SystemServiceImpl(redis_reader=redis, trade_log_repo=mock_repo)
        result = await svc.get_today_pnl()
        assert result == -100.89

    @pytest.mark.asyncio
    async def test_win_rate_from_db_fallback(self):
        redis = MockRedis()  # No perf:* keys
        mock_repo = AsyncMock()
        mock_repo.compute_win_rate.return_value = 0.45
        svc = SystemServiceImpl(redis_reader=redis, trade_log_repo=mock_repo)
        result = await svc.get_win_rate()
        assert result == 0.45
```

### Task 4.3: Market Session Endpoint

**File**: `services/backend/src/api/v1/endpoints/system_health.py`

**TDD**:
```python
# tests/test_market_session.py
class TestMarketSession:
    def test_returns_phase(self, client):
        resp = client.get("/api/v1/system/market-session")
        assert resp.status_code == 200
        data = resp.json()
        assert data["phase"] in ("pre_market", "open", "post_market", "closed")
        assert "next_transition_ms" in data
        assert "is_holiday" in data
        assert "trading_mode" in data
```

### Task 4.4: WebSocket Sequence Numbers

**File**: `services/backend/src/ws/manager.py` (or wherever WS broadcasts happen)

**TDD**:
```python
# tests/test_ws_sequence.py
class TestWebSocketSequence:
    def test_messages_have_sequence(self):
        msg = build_ws_message(channel="orders", data={"order_id": "123"})
        assert "seq" in msg
        assert isinstance(msg["seq"], int)

    def test_sequence_monotonic(self):
        msg1 = build_ws_message(channel="orders", data={})
        msg2 = build_ws_message(channel="orders", data={})
        assert msg2["seq"] > msg1["seq"]

    def test_resume_replays_missed(self):
        # Simulate: client last saw seq=100, server is at seq=105
        missed = get_missed_events(last_seq=100, current_seq=105)
        assert len(missed) == 5
```

### Task 4.5: Positions Enriched with LTP

**File**: `services/backend/src/api/v1/endpoints/trading.py`

**TDD**:
```python
# tests/test_positions_ltp.py
class TestPositionsLTP:
    @pytest.mark.asyncio
    async def test_ltp_from_redis_ticks(self):
        redis = MockRedis()
        redis.set("ticks:NSE:RELIANCE", orjson.dumps({"price": 1410.50}))
        positions = [Position(symbol="NSE:RELIANCE", quantity=10, avg_entry=1400.0)]
        enriched = await enrich_positions_with_ltp(positions, redis)
        assert enriched[0].ltp == 1410.50
        assert enriched[0].pnl == pytest.approx(105.0)  # (1410.50 - 1400) * 10

    @pytest.mark.asyncio
    async def test_ltp_fallback_to_ohlcv(self):
        redis = MockRedis()  # No tick data
        ohlcv_repo = AsyncMock()
        ohlcv_repo.get_last_close.return_value = 1405.0
        positions = [Position(symbol="NSE:RELIANCE", quantity=10, avg_entry=1400.0)]
        enriched = await enrich_positions_with_ltp(positions, redis, ohlcv_repo)
        assert enriched[0].ltp == 1405.0
        assert enriched[0].pnl == pytest.approx(50.0)
```

---

## 7. Sprint 5: Dashboard + Reports

**Duration**: 3-4 days | **Depends on**: Sprint 4 (API) | **Unblocks**: Sprint 8 (tests)

### Task 5.1: Daily Report JSON Endpoint

**File**: `services/backend/src/api/v1/endpoints/reporting.py`

Extend existing `daily_narrative.py` to return JSON. Add endpoint:
```
GET /api/v1/reports/daily?date=2026-03-25
Returns: { data: DailyReport, meta: ResponseMeta }
```

### Task 5.2: Paper Mode Badge from API

Add `trading_mode` to `/dashboard/summary` response. Read from `OMS_MODE` env var.

### Task 5.3: Activity Page with Real Events

Replace 30 hardcoded demo events with `GET /api/v1/audit-log?limit=50&types=signal,order,fill,risk`.

### Task 5.4: Frontend SystemMonitor Page

Wire existing `useSystemHealth()` + `usePipelineStatus()` hooks into new page.

### Task 5.5: Frontend Reports Page

Wire new `/reports/daily` endpoint into a Reports page with cards + tables.

### Task 5.6: Frontend Real-Time WebSocket Wiring

**Files**: `services/frontend/src/hooks/`, `services/frontend/src/components/widgets/`

Wire the backend WebSocket channels that exist but the frontend never subscribes to:

**TDD**:
```typescript
// tests/hooks/useDecisionsFeed.test.ts
describe('useDecisionsFeed', () => {
  it('subscribes to decisions channel', () => {
    const { result } = renderHook(() => useWebSocket('decisions'));
    expect(result.current.isConnected).toBe(true);
  });
  it('receives signal events', async () => {
    // Simulate WS message
    act(() => mockWs.send({ seq: 1, channel: 'decisions', data: { type: 'signal', strategy_id: 'ema-1' }}));
    expect(result.current.data).toHaveLength(1);
  });
  it('replays missed events on reconnect', async () => {
    act(() => mockWs.disconnect());
    act(() => mockWs.reconnect());
    // Should send resume(last_seq) on reconnect
    expect(mockWs.lastSentMessage).toMatchObject({ type: 'resume', last_seq: 1 });
  });
});
```

**Implementation**:
1. Wire `useWebSocket('decisions')` → DecisionFeed widget (currently shows "Waiting for decisions...")
2. Wire `useWebSocket('orders')` → OrdersTable real-time updates (currently REST polling only)
3. Wire `useWebSocket('regime')` → RegimeIndicator widget
4. Add replay-on-reconnect logic (send `{type: "resume", last_seq: N}`)
5. Backend: Publish to `decisions` channel from `signal_service.py` on every signal accept/reject

### Task 5.7: Hawkeye DailyDigestSink

**File**: `services/monitor/src/sinks/daily_digest.py` (NEW)

**TDD**:
```python
# services/monitor/tests/test_daily_digest.py
class TestDailyDigestSink:
    @pytest.mark.asyncio
    async def test_accumulates_rich_events(self):
        sink = DailyDigestSink(output_dir="/tmp/reports")
        await sink.emit({"tier": "RICH", "type": "signal", "data": {}})
        await sink.emit({"tier": "MINIMAL", "type": "health", "data": {}})
        assert len(sink._events) == 1  # Only RICH

    @pytest.mark.asyncio
    async def test_publishes_at_cutoff_time(self):
        sink = DailyDigestSink(output_dir="/tmp/reports", cutoff_hour=16)
        for i in range(5):
            await sink.emit({"tier": "RICH", "type": "fill", "data": {"id": i}})
        report = await sink.publish()
        assert report["event_count"] == 5
        assert Path(f"/tmp/reports/digest-{date.today()}.json").exists()

    @pytest.mark.asyncio
    async def test_resets_after_publish(self):
        sink = DailyDigestSink(output_dir="/tmp/reports")
        await sink.emit({"tier": "RICH", "type": "signal", "data": {}})
        await sink.publish()
        assert len(sink._events) == 0
```

---

## 8. Sprint 6: Quant Correctness

**Duration**: 2-3 days | **Depends on**: Sprint 2 (ML) | **Unblocks**: Sprint 7 (persistence)

### Task 6.1: Transaction Cost Deduction

**File**: `services/strategy-engine/src/services/fill_processing.py`

**TDD**:
```python
# tests/test_transaction_costs.py
class TestTransactionCosts:
    def test_stt_deducted_on_sell(self):
        """STT = 0.025% on sell side for MIS."""
        pnl = compute_realized_pnl(
            entry_price=1000.0, exit_price=1050.0,
            quantity=10, side="buy",
            fees_paisa=0, product_type="MIS",
        )
        # Gross: (1050 - 1000) * 10 = 500
        # STT on sell: 1050 * 10 * 0.00025 = 2.625
        # Brokerage: ~20 per trade (both sides) = 40
        # GST on brokerage: 40 * 0.18 = 7.2
        # Exchange: (1000*10 + 1050*10) * 0.0000345 = 0.71
        # Net: 500 - 2.625 - 40 - 7.2 - 0.71 = ~449.47
        assert pnl < 500.0  # Must be less than gross
        assert pnl > 440.0  # But not ridiculously low

    def test_no_stt_for_buy(self):
        """STT applies only on sell side for equity MIS."""
        # Verify the formula doesn't double-count
        pass

    def test_zero_fees_for_paper_mode(self):
        """Paper mode should still deduct estimated fees for realism."""
        pass
```

### Task 6.2: Centralize Risk-Free Rate

**File**: `packages/chetak-config-common/src/chetak_config_common/constants.py`

```python
RISK_FREE_RATE = 0.07  # 7% annual (India 10Y GSec yield)
```

**TDD**: Grep all usages of `0.06` and `0.07` for risk_free_rate; verify they all import from constants.

### Task 6.3: Win-Rate from Closed Trades

**File**: `services/backend/src/services/impl/analytics_service.py`

**TDD**:
```python
# tests/test_win_rate_closed_trades.py
class TestWinRateClosedTrades:
    def test_win_rate_from_trade_log(self):
        """Win rate = trades with positive net_value / total closed trades."""
        trades = [
            {"net_value": 100}, {"net_value": -50}, {"net_value": 200},
            {"net_value": -30}, {"net_value": 50},
        ]
        wr = compute_win_rate_from_trades(trades)
        assert wr == 0.6  # 3 wins / 5 total

    def test_excludes_zero_pnl_trades(self):
        trades = [{"net_value": 0}, {"net_value": 100}, {"net_value": -50}]
        wr = compute_win_rate_from_trades(trades)
        assert wr == 0.5  # 1 win / 2 non-zero
```

### Task 6.4: Per-Strategy Daily Loss Limits

**File**: `services/backend/src/oms/guards/daily_loss_guard.py`

Read per-strategy limit from `strategies.parameters.daily_loss_limit` instead of global `ENGINE_DAILY_LOSS_LIMIT`.

---

## 9. Sprint 7: Persistence + Schema

**Duration**: 2-3 days | **Depends on**: Sprint 6 | **Unblocks**: Sprint 8 (tests)

### Task 7.1: signals_log Table + Persistence

Via Redis Stream from `signal_service.py` -> worker drain -> DB.

### Task 7.2: regime_log Table + Persistence

Engine publishes regime transitions to Redis Stream -> worker drain -> DB.

### Task 7.3: daily_snapshots Table + EOD Writer

Worker task at 15:45 IST writes portfolio state to DB.

### Task 7.4: Performance Redis -> DB Vacuum

Hourly worker task reads `perf:*` Redis keys, writes to `strategy_performance` table.

### Task 7.5: Alembic Migration

Create `services/backend/alembic/versions/0002_overhaul_tables.py` with all new tables (prediction_audit, signals_log, regime_log, daily_snapshots, data_sync_metadata, pipeline_status).

### Task 7.6: Dormant Endpoint Activation

**Files**: `services/worker/src/tasks/`, `services/backend/src/api/v1/endpoints/`

Two endpoints exist with no data writers — fix both:

**7.6a**: `snapshot_margin` — write margin utilization to `margin_snapshot` table
```python
# TDD: tests/test_margin_snapshot.py
class TestMarginSnapshot:
    @pytest.mark.asyncio
    async def test_snapshot_written_to_db(self, pool):
        await write_margin_snapshot(pool, broker="fyers",
            total_available=20000, total_used=8500, utilization_pct=42.5)
        row = await pool.fetchrow("SELECT * FROM margin_snapshot ORDER BY timestamp DESC LIMIT 1")
        assert row['utilization_pct'] == pytest.approx(42.5)

    @pytest.mark.asyncio
    async def test_endpoint_returns_data(self, client, token):
        resp = await client.get("/api/v1/reports/margin", headers=auth(token))
        assert resp.status_code == 200
        assert resp.json()['peak_utilization_pct'] > 0
```
- Worker task: Read FundsCache from Redis DB 5, write to `margin_snapshot` table every 15 min during market hours
- Add to beat_schedule: `crontab(minute='*/15', hour='9-15')`

**7.6b**: `fundamentals` data writer (optional — defer if not needed for trading)
- If implemented: yfinance `Ticker.info` for Nifty 50 symbols, daily at 18:00 IST
- If deferred: Remove endpoint or return `{"status": "not_available", "reason": "fundamentals ingestion not configured"}`

### Task 7.7: Strategy Metrics Aggregation Cache

**File**: `services/backend/src/services/impl/strategy_service.py`

**TDD**:
```python
# tests/test_metrics_cache.py
class TestMetricsCache:
    @pytest.mark.asyncio
    async def test_cache_hit_returns_cached(self):
        redis = MockRedis()
        redis.set("metrics:ema-crossover-1:1400", json.dumps({"win_rate": 0.6}))
        result = await get_strategy_metrics("ema-crossover-1", redis)
        assert result["win_rate"] == 0.6  # From cache

    @pytest.mark.asyncio
    async def test_cache_miss_computes_from_db(self):
        redis = MockRedis()  # No cached value
        mock_repo = AsyncMock()
        mock_repo.aggregate_metrics.return_value = {"win_rate": 0.55, "total_pnl": 1200}
        result = await get_strategy_metrics("ema-crossover-1", redis, mock_repo)
        assert result["win_rate"] == 0.55  # Computed from DB

    @pytest.mark.asyncio
    async def test_cache_refreshed_hourly(self):
        """Celery task refreshes metrics cache every hour."""
        # Verify beat_schedule has the task
        from celery_app import app
        assert "refresh-metrics-cache" in app.conf.beat_schedule
```

### Task 7.8: Response Model Consistency Middleware

**File**: `services/backend/src/api/v1/middleware/response_wrapper.py` (NEW)

Wrap ALL API responses in standard `{data: ..., meta: ...}` envelope:

**TDD**:
```python
# tests/test_response_wrapper.py
class TestResponseWrapper:
    def test_dict_response_wrapped(self, client):
        """Plain dict response gets wrapped with meta envelope."""
        resp = client.get("/api/v1/dashboard/summary")
        body = resp.json()
        assert "data" in body
        assert "meta" in body
        assert "market_phase" in body["meta"]

    def test_list_response_wrapped(self, client):
        """List response gets wrapped as {data: [...], meta: {...}}."""
        resp = client.get("/api/v1/strategies/")
        body = resp.json()
        assert "data" in body
        assert isinstance(body["data"], list)
        assert "meta" in body

    def test_error_response_has_meta(self, client):
        """Error responses also include meta."""
        resp = client.get("/api/v1/trading/orders/nonexistent")
        body = resp.json()
        assert "meta" in body
```

---

## 10. Sprint 8: Integration Tests + Monitoring Agent

**Duration**: 3-4 days | **Depends on**: All previous sprints

### Task 8.1: Order Lifecycle E2E (40 tests)

```
tick injection -> strategy signal -> order published -> OMS guard chain
-> fill received -> position updated -> P&L correct -> dashboard reflects
```

### Task 8.2: ML Pipeline E2E (30 tests)

```
OHLCV data exists -> training task runs -> model published to Redis
-> brain loads model -> next tick uses new model -> prediction recorded
```

### Task 8.3: Data Integrity E2E (50 tests)

```
Paper fill -> Redis Stream -> worker drain -> DB fills table
-> API /trading/orders returns correct data
-> API /reports/pnl matches DB aggregate
-> Dashboard matches reports
```

### Task 8.4: Backup/Restore E2E (10 tests)

```
Run backup script -> verify dump file exists -> destroy DB
-> run restore script -> verify row counts match sync_status.json
```

### Task 8.5: OTR Cancellation Bug Fix

**File**: `services/backend/src/oms/guards/risk_layer3.py`

**Bug**: Cancelled orders do NOT decrement OTR counter. Place 1000-qty → cancel → OTR still shows 1000-qty.

**TDD**:
```python
# tests/test_otr_cancellation.py
class TestOTRCancellation:
    def test_otr_increments_on_new_order(self):
        guard = RiskLayer3(daily_limit=100)
        guard.record_order(symbol="RELIANCE", qty=10, price=1000)
        assert guard.current_otr == 10_000  # 10 * 1000

    def test_otr_decrements_on_cancel(self):
        guard = RiskLayer3(daily_limit=100)
        guard.record_order(symbol="RELIANCE", qty=10, price=1000)
        guard.record_cancel(symbol="RELIANCE", qty=10, price=1000)
        assert guard.current_otr == 0  # Decremented

    def test_otr_rejects_over_limit(self):
        guard = RiskLayer3(daily_limit=50)
        for i in range(51):
            guard.record_order(symbol="RELIANCE", qty=1, price=1000)
        ack = guard.check(OrderRequest(symbol="RELIANCE", qty=1, price=1000))
        assert ack.rejected  # OTR > 50
```

### Task 8.6: API Response Validation Agent

**File**: `.claude/agents/api-response-validator.md` (NEW)

Claude agent that validates ALL API endpoints return correct data with proper envelope, correct types, and no stale data:

```
For each endpoint:
  1. Call endpoint with valid auth
  2. Verify response has {data: ..., meta: ...} envelope
  3. Verify meta.market_phase matches current time
  4. Verify meta.trading_mode matches OMS_MODE
  5. Verify data types match Pydantic schema
  6. Verify numeric fields are not null when data should exist
  7. Cross-validate: dashboard P&L == reports P&L
  8. Cross-validate: positions LTP matches ticks Redis
  9. Cross-validate: strategy count matches DB
  10. Report: PASS/FAIL per endpoint with specific field-level details
```

### Task 8.7: Schedule 14 Orphaned Celery Tasks

**File**: `services/worker/src/celery_app.py`

14 `@app.task` decorated functions not in `beat_schedule`. For each:
- If needed: add to `beat_schedule` with correct IST crontab
- If ad-hoc only: add comment `# ad-hoc: called by <caller>`
- If dead code: remove `@app.task` decorator

**TDD**:
```python
# tests/contract/test_celery_task_wiring.py
def test_all_tasks_either_scheduled_or_documented():
    """Every @app.task must be in beat_schedule OR have '# ad-hoc' comment."""
    import ast, inspect
    from celery_app import app

    beat_names = {v["task"] for v in app.conf.beat_schedule.values()}
    all_tasks = {name for name in app.tasks if name.startswith("worker.")}

    for task_name in all_tasks:
        if task_name not in beat_names:
            # Must have ad-hoc comment in source
            source = inspect.getsource(app.tasks[task_name])
            assert "# ad-hoc" in source or "# called-by" in source, \
                f"Task {task_name} not in beat_schedule and not documented as ad-hoc"
```

---

## 11. Claude Agent: Production Lifecycle Monitor

**File**: `.claude/agents/production-lifecycle-monitor.md`

```markdown
---
model: sonnet
description: Monitors the live Chetak trading platform on VPS via API calls.
  Runs autonomously on schedule to verify all pipelines are healthy.
tools: [Bash, Read, Write, Grep, Glob, WebFetch]
---

# Production Lifecycle Monitor

## Purpose
Autonomously monitor the live Chetak trading platform running on VPS
(160.250.205.59:8000) by making API calls and analyzing responses.

## Schedule
- **Daily 02:00 IST**: Full platform audit (all 9 checks)
- **Daily 16:15 IST**: Post-market P&L verification
- **On-demand**: When user requests status check

## Authentication
```bash
TOKEN=$(curl -s -X POST http://160.250.205.59:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}' | jq -r '.access_token')
```

## Checks (9 Total)

### Check 1: System Health
```bash
curl -s http://160.250.205.59:8000/health
# Expected: {"status":"alive","service":"backend","pod":5}
curl -s http://160.250.205.59:8000/healthz
# Expected: {"status":"ok","db":"ok","redis":"ok"}
```
**FAIL if**: status != "ok" or db != "ok" or redis != "ok"

### Check 2: Pipeline Task Execution
```bash
curl -s "http://160.250.205.59:8000/api/v1/system/pipeline-status?date=$(date +%Y-%m-%d)" \
  -H "Authorization: Bearer $TOKEN"
```
**FAIL if**: any task has status="failed" and retry_count >= 3
**WARN if**: total_completed < expected_daily_tasks (19)

### Check 3: ML Model Status
```bash
curl -s "http://160.250.205.59:8000/api/v1/intelligence/ml-comparison" \
  -H "Authorization: Bearer $TOKEN"
```
**FAIL if**: ALL symbols have champion_model="none" (no models trained)
**WARN if**: any symbol has prediction_count=0

### Check 4: Data Freshness
```bash
curl -s "http://160.250.205.59:8000/api/v1/market-data/status" \
  -H "Authorization: Bearer $TOKEN"
```
**FAIL if**: ohlcv_1m_latest_ts is > 2 trading days old
**WARN if**: ticks_row_count hasn't grown since last check

### Check 5: Autopilot Activity
```bash
curl -s "http://160.250.205.59:8000/api/v1/intelligence/autopilot-log" \
  -H "Authorization: Bearer $TOKEN"
```
**FAIL if**: empty array (autopilot never ran)
**WARN if**: last entry > 2 days old

### Check 6: Today's Trading Summary
```bash
curl -s "http://160.250.205.59:8000/api/v1/dashboard/summary" \
  -H "Authorization: Bearer $TOKEN"
```
**Report**: total_orders_today, filled_orders, today_pnl, total_equity
**FAIL if**: kill_switch_active=true unexpectedly

### Check 7: P&L Consistency
```bash
DASHBOARD_PNL=$(curl -s .../dashboard/summary | jq '.today_pnl')
REPORTS_PNL=$(curl -s .../reports/pnl | jq '.total_realized')
```
**WARN if**: abs(DASHBOARD_PNL - REPORTS_PNL) > 10 (should match after Sprint 4)

### Check 8: Strategy Status
```bash
curl -s "http://160.250.205.59:8000/api/v1/strategies/" \
  -H "Authorization: Bearer $TOKEN"
```
**Report**: active count, inactive count, strategy types
**WARN if**: active_strategies < 5 (too few trading)

### Check 9: Kill Switch
```bash
curl -s "http://160.250.205.59:8000/api/v1/risk/kill-switch/status" \
  -H "Authorization: Bearer $TOKEN"
```
**FAIL if**: is_active=true (should be armed, not triggered)

## Output Format
```json
{
  "audit_date": "2026-03-25",
  "overall_status": "PASS|WARN|FAIL",
  "checks": [
    {"name": "System Health", "status": "PASS", "details": "..."},
    {"name": "ML Models", "status": "FAIL", "details": "0 models trained"},
    ...
  ],
  "recommendations": [
    "Trigger ML training manually: POST /autonomous/seed/ml",
    "Check OHLCV data: ohlcv_1m_latest is 2 days stale"
  ]
}
```

## Save Report
Write to: `docs/reports/audit/audit-{date}.json`
If FAIL: Create a TODO in the next Claude Code session with findings.
```

---

## 12. CLAUDE.md Updates

Add to root CLAUDE.md after "Implementation Discipline" section:

```markdown
## Wiring Definition (Mandatory for ALL New Code)

Code is WIRED when ALL of these are true:
1. **EXPORTED** from its module
2. **IMPORTED** by at least one non-test consumer
3. **REGISTERED** (if decorated: @register_*, @app.task → in beat_schedule)
4. **MOUNTED** (endpoints in router.py, widgets in registry + layout)
5. **CALLED** (non-test code actually invokes it)
6. **DATA SOURCE EXISTS** (if endpoint reads, something writes)
7. **TESTED** (at least one test exercises it)
8. **DOCUMENTED** (Redis keys/Kafka topics in CLAUDE.md if new)

### Unwired Anti-Patterns (BLOCK in CI)
- Endpoint in router but no data writer → dormant
- Widget in registry but not in layout → invisible
- @app.task but not in beat_schedule → never runs
- Service defined but never instantiated in main.py → dead code
- Function exported but grep shows only 1 match → orphan
- Redis key used but not documented in Redis DB Allocation → undocumented
```

---

## 13. CI Pipeline Updates

Add to `scripts/ci-local.sh`:

```bash
# Stage 2.6: Wiring Verification
echo "=== Stage 2.6: Wiring Checks ==="
WIRING_FAILS=0

# Check all endpoint modules mounted in router
for f in services/backend/src/api/v1/endpoints/*.py; do
  mod=$(basename "$f" .py)
  [[ "$mod" == "__init__" ]] && continue
  if ! grep -q "$mod" services/backend/src/api/v1/router.py 2>/dev/null; then
    echo "FAIL: Endpoint module '$mod' not in router.py"
    WIRING_FAILS=$((WIRING_FAILS + 1))
  fi
done

# Check Celery tasks are either in beat_schedule or explicitly ad-hoc
# (tasks with no schedule must have a comment "# ad-hoc: called by X")

echo "Wiring checks: $WIRING_FAILS failures"
[ "$WIRING_FAILS" -gt 0 ] && exit 1
```

---

## 14. Verification & Acceptance Criteria

### Per-Sprint Verification Commands

```bash
# Sprint 1: Data Foundation
docker exec chetak-vault psql -U chetak -d trading_db \
  -c "SELECT COUNT(*) FROM market_data.data_sync_metadata WHERE last_date > '2020-01-01';"
# Expected: 202 (one per Nifty 200 symbol)

ls -la /backups/daily/*.dump
# Expected: at least 1 backup file

# Sprint 2: ML Pipeline
curl -s .../intelligence/ml-comparison | jq '.[0].champion_model'
# Expected: NOT "none"

# Sprint 3: Feedback Loops
curl -s .../intelligence/autopilot-log | jq 'length'
# Expected: > 0

# Sprint 4: API Layer
curl -s .../dashboard/summary | jq '.meta.market_phase'
# Expected: "closed" (if after hours)
curl -s .../dashboard/summary | jq '.meta.trading_mode'
# Expected: "paper"

# Sprint 5: Dashboard + Reports
curl -s .../reports/daily?date=2026-03-26 | jq '.data.pnl'
# Expected: numeric value (not null)

# Sprint 6: Quant Correctness
curl -s .../reports/pnl | jq '.total_charges'
# Expected: > 0 (transaction costs deducted)

# Sprint 7: Persistence
docker exec chetak-vault psql -U chetak -d trading_db \
  -c "SELECT COUNT(*) FROM analytics.signals_log;"
# Expected: > 0 (signals persisted)

# Sprint 8: Integration Tests
cd tests && pytest integration/ -v --tb=short
# Expected: ~200 tests pass
```

### Final System Sanity Check (After All 8 Sprints)

```bash
# 1. Data completeness
docker exec chetak-vault psql -U chetak -d trading_db -c "
SELECT 'ohlcv_daily' as tbl, COUNT(*) as rows, COUNT(DISTINCT symbol) as symbols,
       MIN(ts::date) as earliest, MAX(ts::date) as latest
FROM market_data.ohlcv_daily;"
# Expected: ~500K rows, 202 symbols, earliest ~2016-01-01

# 2. ML models trained
curl -s .../intelligence/ml-comparison | jq '[.[] | select(.champion_model != "none")] | length'
# Expected: > 5

# 3. Dashboard consistent with reports (after market day)
DASH=$(curl -s .../dashboard/summary | jq '.data.today_pnl')
REPORT=$(curl -s .../reports/pnl | jq '.total_realized')
echo "Dashboard: $DASH, Report: $REPORT"
# Expected: within ±1.0 of each other

# 4. Backup exists and is restorable
ls -la /backups/daily/trading_db_*.dump | tail -1
# Expected: file from today

# 5. All tests pass
bash scripts/ci-local.sh
# Expected: 0 failures across all stages including wiring checks

# 6. Production monitor agent runs clean
# (Invoke production-lifecycle-monitor agent)
# Expected: overall_status = "PASS"
```

---

## Appendix A: Files Modified Per Sprint

| Sprint | Files Modified | Files Created | Tests Added |
|--------|---------------|---------------|-------------|
| 1 | celery_app.py, historical_data.py | init.sql (alter), backup-daily.sh, restore-from-backup.sh, test_*.py | ~25 |
| 2 | autonomous_tasks.py, daily_learner.py | init.sql (alter), prediction_audit tests | ~20 |
| 3 | autopilot_tasks.py, performance_tracker.py | walkforward integration tests | ~15 |
| 4 | system_service.py, trading.py, system_health.py, ws manager | envelope.py, test_*.py | ~25 |
| 5 | reporting.py, dashboard.py, ws.ts, DecisionFeed.tsx | Reports page, SystemMonitor page, DailyDigestSink | ~25 |
| 6 | fill_processing.py, analytics_service.py, daily_loss_guard.py | constants.py update, test_*.py | ~20 |
| 7 | init.sql, performance_store.py, signal_service.py, strategy_service.py | Alembic migration, drain tasks, response_wrapper.py, margin writer | ~25 |
| 8 | risk_layer3.py, celery_app.py | 4 E2E suites, 2 agent definitions, OTR fix | ~220 |
| **Total** | ~30 files | ~20 files | **~375 tests** |

## Appendix B: Complete Task Inventory (54 Tasks)

| Sprint | Tasks | IDs |
|--------|-------|-----|
| Sprint 1: Data Foundation | 5 tasks | 1.1-1.5 |
| Sprint 2: ML Pipeline | 4 tasks | 2.1-2.4 |
| Sprint 3: Feedback Loops | 3 tasks | 3.1-3.3 |
| Sprint 4: API Layer | 5 tasks | 4.1-4.5 |
| Sprint 5: Dashboard + Reports | 7 tasks | 5.1-5.7 |
| Sprint 6: Quant Correctness | 4 tasks | 6.1-6.4 |
| Sprint 7: Persistence + Schema | 8 tasks | 7.1-7.8 |
| Sprint 8: Integration + Monitoring | 7 tasks | 8.1-8.7 |
| Agents | 2 definitions | production-lifecycle-monitor, api-response-validator |
| Config updates | 2 tasks | CLAUDE.md wiring def, CI pipeline stage 2.6 |
| **Total** | **54 tasks + 2 agents + 2 config updates** | |

## Appendix C: Estimated Test Count After All Sprints

| Suite | Current | Added | New Total |
|-------|---------|-------|-----------|
| Backend (forge) | 682 | +70 | ~752 |
| Strategy Engine (brain) | 544 | +35 | ~579 |
| Worker (rider) | 319 | +55 | ~374 |
| Frontend (visor) | 673 | +30 | ~703 |
| Contract Tests | 95 | +30 | ~125 |
| Integration Tests | 80 | +220 | ~300 |
| **Total** | **~3,400** | **~375** | **~3,775** |

## Appendix D: Discussion Topics Covered (Completeness Checklist)

Every topic from the 2026-03-25 discussion session:

| Topic | Sprint | Task(s) | Status |
|-------|--------|---------|--------|
| Same hardcoded symbols | 1-3 | 1.2, 3.1 | Covered (years=10 + backtest→autopilot) |
| APIs serving stale data after hours | 4 | 4.1, 4.2 | Covered (meta envelope + DB fallback) |
| UI shows fake Activity data | 5 | 5.3 | Covered (real audit_log events) |
| UI decision feed empty | 5 | 5.6 | Covered (WS decisions channel wiring) |
| Paper mode badge hardcoded | 5 | 5.2 | Covered (trading_mode from API) |
| ML never trained | 1-2 | 1.2, 2.1-2.4 | Covered (data + deps + outcome fix) |
| No historical data (10yr) | 1 | 1.2, 1.3 | Covered (years=10, safe batch) |
| No integration tests | 8 | 8.1-8.4 | Covered (200+ E2E tests) |
| No database backup | 1 | 1.4 | Covered (pg_dump + rsync) |
| Autopilot orchestration | 1, 3 | 1.5, 3.1-3.2 | Covered (chain() + feedback wiring) |
| Telegram optional | 5 | 5.7 | Covered (file + email primary) |
| Daily system status reporting | 5, 11 | 5.1, 5.7, monitor agent | Covered (JSON endpoint + digest + agent) |
| Claude agent monitoring VPS | 11, 8 | monitor agent, 8.6 | Covered (9-point + API validator) |
| P&L missing transaction costs | 6 | 6.1 | Covered (STT + brokerage + GST) |
| Win-rate wrong calculation | 6 | 6.3 | Covered (closed trades, not snapshots) |
| Risk-free rate inconsistent | 6 | 6.2 | Covered (centralize to 7%) |
| Per-strategy loss limits | 6 | 6.4 | Covered |
| Signal history not persisted | 7 | 7.1 | Covered (signals_log table) |
| Regime history not persisted | 7 | 7.2 | Covered (regime_log table) |
| Performance Redis-only | 7 | 7.4 | Covered (hourly vacuum to DB) |
| CLAUDE.md wiring rules | 12 | CLAUDE.md update | Done (already applied) |
| CI wiring verification | 13 | ci-local.sh stage 2.6 | Covered |
| 14 orphaned Celery tasks | 8 | 8.7 | Covered (schedule or document) |
| Dormant endpoints (margin, fundamentals) | 7 | 7.6 | Covered |
| OTR cancellation bug | 8 | 8.5 | Covered |
| Strategy metrics cache staleness | 7 | 7.7 | Covered |
| Response model inconsistency | 7 | 7.8 | Covered |
| WebSocket sequence numbers | 4 | 4.4 | Covered |
| Positions LTP null | 4 | 4.5 | Covered |
| Market session endpoint | 4 | 4.3 | Covered |
| Feedback loops (5 total) | 2-3 | 2.2-2.4, 3.1-3.3 | Covered |
| Walk-forward results unused | 3 | 3.2 | Covered |
| Backtest results not fed to autopilot | 3 | 3.1 | Covered |
| Data download rate limiting | 1 | 1.3 | Covered (batch 10, sleep 3s, backoff) |
| Data integrity checking | 1 | 1.3 | Covered (OHLCV validation, gap detection, checksum) |
| Data versioning metadata | 1 | 1.1 | Covered (data_sync_metadata table) |
| Fresh VPS deploy restore | 1 | 1.4 | Covered (restore-from-backup.sh) |
| Production quant system behavior | 6, research | Research doc | Covered (Alpaca/Bloomberg/LEAN patterns) |
| API response validation agent | 8 | 8.6 | Covered |
| Hawkeye DailyDigestSink | 5 | 5.7 | Covered |
| Frontend WS channel wiring | 5 | 5.6 | Covered |
