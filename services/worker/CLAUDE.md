# Worker Service (Rider/Guru/Scribe/Sentinel) - Claude Code Context

> Auto-loaded when working in `services/worker/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
celery -A src.celery_app worker -l info         # rider (general tasks, default queue only)
celery -A src.celery_app beat -l info            # Beat scheduler (standalone)
pytest tests/ -v                                  # 319 tests expected (301 pass + 18 skip without ML libs)
ruff check src/ tests/

# Docker (rider) — must use -B for Beat + -Q for ALL routed queues:
celery -A src.celery_app worker -B -l info -Q celery,data,orders,maintenance,notifications,simulation,compliance
```

## 4-Container Architecture

| Container | Codename | What It Runs | Queue | Port |
|-----------|----------|-------------|-------|------|
| `chetak-rider` | rider | Celery worker + Beat scheduler + HistoricalWriter daemon | `default`, `data`, `notifications`, `simulation`, `compliance` | 9100 |
| `chetak-guru` | guru | Celery worker (ML only) | `ml_training` | - |
| `chetak-scribe` | scribe | Standalone Kafka consumer (NOT Celery) | n/a | 9101 |
| `chetak-sentinel` | sentinel | Standalone OTR compliance loop (NOT Celery) | n/a | 9102 |

**Key distinction**: Scribe and sentinel are NOT Celery workers. They run `projection_main.py` and `compliance_main.py` respectively — standalone asyncio processes that consume from Kafka directly.

## Celery Beat Schedule (IST-Timed)

All times are IST (Asia/Kolkata, UTC+5:30, no DST). Rationale for each timing:

| Task | Crontab (IST) | Why This Time |
|------|---------------|---------------|
| `data.sync-instruments` | 08:30 daily | Before pre-open (09:00). NSE publishes instrument files ~06:00 IST |
| `data.warmup-cache` | 08:45 daily | After instruments synced, before market open |
| `data.download-historical` | 16:30 daily | After post-market close (16:00). Brokers finalize OHLCV by ~16:15 |
| `maintenance.cleanup-old-data` | 02:00 daily | Low-activity window. T+1 settlement done by then |
| `maintenance.health-check` | Every 5 min | Continuous monitoring during all sessions |
| `maintenance.optimize-db` | 03:00 Sunday | Weekly vacuum. No trading activity |
| `maintenance.archive-logs` | 01:00 daily | Before cleanup at 02:00 |
| `notifications.daily-summary` | 16:15 daily | After market close, before historical download |
| `notifications.weekly-report` | 18:00 Saturday | Weekend review before next trading week |
| `ml.ensure-ml-ready` | 08:00 daily | Pre-market ML readiness: backfill data + train models if missing. `ml_training` queue |
| `ml.retrain-models` | 22:00 daily | After all market data finalized. GPU-intensive, no contention |
| `ml.feature-engineering` | 21:00 daily | Before retraining. Feature extraction pipeline |
| `ml.model-evaluation` | 06:00 daily | Early morning. Eval yesterday's model on overnight data |
| `simulation.run-scanner` | 08:00 daily | Before market. Scan for opportunities |
| `compliance.generate-report` | 15:45 daily | After MIS squareoff (15:15-15:20), before post-market |
| `compliance.otr-check` | Every 15 min (09:15-15:30) | During market hours only. SEBI OTR < 50 mandate |
| `compliance.audit-reconciliation` | 17:00 daily | After all settlements. Reconcile orders vs fills |
| `data.eod-settlement` | 15:35 daily | NOT 15:30 — 5min buffer for last trades to settle. T+1 starts here |
| `data.reconcile-intraday` | Every 5 min (09:15-15:30) | Tiered OHLCV reconciliation during market hours. `data` queue |
| `simulation.autopilot-daily` | 17:30 daily | After auto_backtest (17:00). Strategy allocation via StrategyAllocator |
| `data.download-bhavcopy` | 19:00 daily | After market close + data finalization. NSE bhavcopy delivery % |
| `data.factor-attribution` | 16:15 daily | After market close. Brinson-Fachler decomposition |
| `compliance.var-monitor` | Every 5 min | Portfolio VaR breach alerting. Compliance queue |
| `data.run-scanner-premarket` | 08:30 daily | Before market open. Chartink momentum scan |
| `data.score-news-sentiment` | Every 30 min (09-16) | FinBERT scoring of Indian financial news RSS feeds |

## Queue Routing

```
default      → maintenance.*, notifications.daily-summary
data         → data.*
notifications → notifications.weekly-report
ml_training  → ml.*
simulation   → simulation.*
compliance   → compliance.*
```

Guru container: `celery worker -Q ml_training` — only picks up ML tasks (GPU workloads).

## HistoricalWriter (Daemon Thread)

**Architecture**: NOT a Celery task. Runs as a daemon thread inside the rider worker process with its own asyncio event loop.

```
rider worker process
  ├── Celery worker (main thread)
  └── HistoricalWriter daemon thread
       └── asyncio.run(writer.run())
            └── Kafka consumer loop → TimescaleDB COPY bulk insert
```

**Startup**: `worker_ready` signal handler checks `HISTORICAL_WRITER_ENABLED=true` env var → spawns daemon thread.

**Shutdown**: `worker_process_shutdown` signal → sets `writer._shutdown = True` → thread joins with 10s timeout.

## Redis Connection Pattern (MANDATORY)

**ALWAYS use `get_redis(db)` from `src.db` for ALL Redis connections in worker tasks.** Never use `aioredis.from_url()` directly.

```python
from ..db import get_redis

# By DB number
r = await get_redis(3)

# By logical name (preferred — self-documenting)
r = await get_redis("ml")           # → DB 4
r = await get_redis("cache")        # → DB 3
r = await get_redis("oms")          # → DB 5
r = await get_redis("ml", decode_responses=False)  # Binary mode

# Always close in try/finally
try:
    await r.set("key", "value", ex=86400)
finally:
    await r.aclose()
```

**Three BANNED patterns** (enforced by QCLAW audit Check 7 + contract tests):
1. `os.environ.get("REDIS_URL", "redis://localhost:6379")` — localhost fails in Docker
2. `aioredis.from_url(url, db=N)` — `db=` kwarg silently ignored when URL has `/0` path
3. `aioredis.from_url(f"{url}/N")` — fragile string interpolation

**Logical name → DB mapping**: `REDIS_DB_MAP` in `src/db.py` is the single source of truth.

**Startup validation**: `validate_redis_connections()` runs at `worker_ready` signal — verifies all 6 DBs are reachable.

## Gotchas

### Celery & Beat
- **PROMETHEUS_MULTIPROC_DIR**: Must exist BEFORE any `prometheus_client` import. `celery_app.py` lines 25-28 create it at module load time. If moved to a function, metrics break silently.
- **BaseTaskWithRetry**: All tasks inherit from it. Provides `autoretry_for=(Exception,)`, exponential backoff (`retry_backoff=True`), max 3 retries. Override per-task via `max_retries` attribute.
- **`task_reject_on_worker_lost=True`**: Tasks requeue on worker crash (OOM kill, SIGKILL). Without this, killed tasks are silently lost.
- **Beat timezone**: `timezone = "Asia/Kolkata"` in `celery_app.py`. Crontabs use IST. If you see UTC in logs, the timezone config was overridden.
- **Docker command MUST include `-B` and `-Q`**: Without `-B`, Beat scheduler doesn't run (no scheduled tasks). Without `-Q celery,data,orders,...`, worker only consumes the default `celery` queue — all routed tasks (data, ML, compliance) are silently ignored. This was a production bug found 2026-02-24.
- **`asyncio.run()` not `get_event_loop()`**: Celery fork pool workers have no event loop. ALL async task functions must use `asyncio.run()`. Affected 5 files: `data_tasks.py`, `order_tasks.py`, `historical_data.py`, `notification_tasks.py`, `simulation_tasks.py`.
- **Worker prefetch**: `worker_prefetch_multiplier = 1` — one task at a time per worker process. Prevents long-running ML tasks from starving short tasks.

### HistoricalWriter
- **Daemon thread event loop**: Creates its own `asyncio.new_event_loop()`. Cannot share the Celery worker's event loop (Celery uses synchronous workers by default).
- **COPY bulk insert**: Uses `asyncpg.Connection.copy_records_to_table()` for ~100x faster inserts vs individual INSERTs. Batch size = 5000 rows.
- **Kafka consumer group**: `historical-writer-group` — separate from scribe's group. Both consume `market-data.ticks` independently.
- **Idempotency**: Uses `ON CONFLICT (symbol, timestamp) DO NOTHING` — safe to replay Kafka offsets.
- **7-day Kafka retention**: `market-data.ticks` has 7-day retention. HistoricalWriter must keep up or data is permanently lost. Monitor consumer lag via `kafka-consumer-groups`.

### Scribe & Sentinel
- **Scribe depends on forge-init**: Docker `depends_on: forge-init: condition: service_completed_successfully`. Do NOT remove — scribe needs DB tables created by forge init.
- **Sentinel OTR calculation**: Counts orders submitted in rolling 1-second windows. SEBI threshold is OTR < 50 orders/second. Alert fires at 40 (80% threshold).
- **Neither uses Celery**: Don't add `@app.task` decorators to scribe/sentinel code. They have their own `main()` entry points.

### Indian Market Timing
- **MIS squareoff**: Brokers force-close MIS positions 15:15-15:20 IST. EOD tasks must account for this.
- **T+1 settlement**: India uses T+1 equity settlement (since Jan 2023). `eod-settlement` at 15:35 captures day's activity.
- **No DST**: IST is fixed UTC+5:30 year-round. No daylight saving adjustments needed in Beat schedule.
- **Market holidays**: Beat runs every day including holidays. Tasks should check `is_trading_day()` before executing market-dependent logic. `nse_holidays.py` uses `exchange_calendars` XNSE calendar (lazy singleton with fallback hardcoded list if library unavailable).

### Task Modules
- **`tasks/__init__.py`**: Imports all 10 task modules for Celery autodiscovery. New task files MUST be added here or they won't be registered.
- **Modules**: `data_tasks`, `historical_data`, `historical_writer`, `maintenance_tasks`, `notification_tasks`, `order_tasks`, `ml_tasks`, `simulation_tasks`, `daily_narrative`, `compliance_report`, `backtest_tasks`, `instrument_tasks`, `nse_holidays`, `autopilot_tasks`, `reconciliation_tasks`, `autonomous_tasks`, `fill_persistence`, `bhavcopy_tasks`, `scanner_tasks`, `risk_tasks`, `attribution_tasks`, `sentiment_tasks`, `platform_readiness`.

### AutoPilot (`tasks/autopilot_tasks.py`)
- **`autopilot_daily`**: Celery task scheduled at 17:30 IST (after auto_backtest at 17:00). Reads backtest results + live performance, computes half-Kelly allocations via `StrategyAllocator` logic, updates strategies table (is_active + risk_budget), publishes `config:strategy_updated` for changed strategies.
- **Redis keys**: `autopilot:snapshot:{date}` (DB 3, 30-day TTL), `autopilot:log:{date}` (DB 3, 30-day TTL), `autopilot:config` (DB 3, persistent).
- **Queue**: `simulation` (same as backtest tasks).
- **Type duplication**: Contains lightweight copies of `StrategyScore`/`AllocationDecision` dataclasses from strategy-engine's `StrategyAllocator` — avoids cross-service import across Docker containers.

### Reconciliation (`tasks/reconciliation_tasks.py`)
- **Task name**: `worker.reconcile_intraday`
- **Schedule**: Every 5 min via Celery Beat
- **Queue**: `data`
- **Tiered approach**:
  - Tier 1: Open position symbols — reconciled every cycle
  - Tier 2: Strategy symbols (not in Tier 1) — reconciled every 3rd cycle
- **Reconciliation method**: Full broker OHLCV overwrite (NOT GREATEST/LEAST merge). Fetches candles from broker `get_historical()` and replaces `ohlcv_1m` rows.
- **Logging**: Corrections logged to `market_data.data_quality` table with before/after values.
- **Notifications**: Publishes summary to `recon:corrections` Redis pub/sub channel.
- **Broker credentials via IdentityService**: Uses `_redis_hgetall()` to read `identity:session:{broker}` HASH keys from Redis DB 2 (IdentityService format). Merges `access_token` (top-level field) with `metadata` JSON (broker-specific: `app_id` for Fyers, `api_key` for Zerodha). **Bug fixed 2026-03-09**: Previously used `GET` (string command) on HASH keys → always returned None → `no_broker_token` skip.
- **Fyers symbol suffix**: `_fetch_fyers_candles()` in `historical_data.py` converts canonical symbols to Fyers format (`-EQ`/`-INDEX` suffix) via `_to_fyers_symbol()`. Uses `date_format=0` (epoch seconds).
- **18 tests** covering tiered scheduling, overwrite logic, data_quality logging, pub/sub notification, HGETALL credential reading, and Fyers symbol conversion.

## ML Pipeline (`src/ml/`)

All ML modules are QCLAW Q-Logic (pure Python, no infra imports). ML framework imports are lazy (inside function bodies) to avoid hard dependencies.

- **FeatureExpander** (`ml/feature_expander.py`): Multi-timeframe feature engineering. `FeatureSpec` dataclass declares `(name, timeframes, aggregations)`. `expand(df, specs)` produces `"{name}_{tf}_{agg}"` columns. Aggregations: mean, std, min, max, last, slope. Uses only pandas/numpy — no TA-Lib dependency.
- **PurgedTimeSeriesCV** (`ml/purged_cv.py`): De Prado's purged K-fold cross-validation. Prevents information leakage at fold boundaries via purge zone (removes boundary samples) and embargo zone (gap after test fold). Exclusion zone = `max(purge, embargo)` — correctly unions overlapping windows. scikit-learn compatible `split()` generator.
- **ModelTrainerRegistry** (`ml/model_registry.py`): Registry pattern with `ModelTrainerProtocol` (`@runtime_checkable` Protocol). 4 trainers: XGBoost, LightGBM, CatBoost (optional), Linear (with StandardScaler pipeline). Auto-populated on import. Access via `get_trainer(name)`, `list_trainers()`.
- **BayesianHyperOptimizer** (`ml/hyperopt.py`): Optuna TPE-based hyperparameter search. Per-model search spaces in `_SEARCH_SPACES` dict. Uses PurgedTimeSeriesCV for evaluation, negative log loss as objective. Returns `OptimizationResult` (frozen dataclass).
- **Scoring** (`ml/scoring.py`): Strictly proper scoring rules — pure numpy. `brier_score()`, `log_loss_score()` (clipped), `calibration_error()` (ECE with weighted bins), `compute_all_scores()` (all 4 metrics). No sklearn dependency.
- **Auto-retrain** (`tasks/ml_tasks.py:_select_best_model()`): Orchestrates model selection — iterates model types, cross-validates with PurgedTimeSeriesCV, scores with proper scoring rules, selects best by lowest log loss. Called by `train_model` Celery task.

### Data Module (`src/data/`)

- **`health_check.py`**: `DataHealthReport` dataclass + `run_health_check()` — startup diagnostic checking OHLCV table row counts, gap detection, and staleness. Wired via `worker_ready` Celery signal in `celery_app.py`. Logs warnings for stale data (>2 trading days old) or missing symbols.
- **`yahoo_fetcher.py`**: OHLCV download with validation (H>=L, H>=max(O,C)), retry with exponential backoff + jitter, batch size 5 symbols per request, overnight gap warning logging.

### Fill Persistence (`tasks/fill_persistence.py`)
- **Two Celery Beat tasks**: `persist_fills` (every 5s) and `persist_trade_log` (every 5s)
- **Queue**: `data`
- **Mechanism**: Drains Redis Streams (`fills:persist` DB 5, `trade_log:persist` DB 2) using consumer groups + XACK for at-least-once delivery
- **Writes to**: `orders`, `fills`, `trade_log` tables with `fill_source` column (PAPER/LIVE/BACKTEST)
- **Idempotent**: Uses ON CONFLICT DO NOTHING on fills table
- **Redis Streams two-phase read**: `XREADGROUP` with `>` only returns NEW messages. Pending (delivered but not ACKed) messages require id=`"0"`. `_read_pending_and_new()` does both phases. Without this, a single failed batch permanently stalls the consumer.
- **`trade_log.net_value` is realized PnL**: Brain sends pre-computed `pnl` field in the Redis stream message. Worker must use it (not recompute as `exit_price * qty - fees`, which is gross exit proceeds). API uses `SUM(net_value) AS total_pnl`.

### Autonomous Tasks (`tasks/autonomous_tasks.py`)

- **Gap-aware download**: `daily_learning` queries DB for latest OHLCV date per symbol, skips symbols already up-to-date. Prevents redundant API calls.
- **`_DownloadCircuitBreaker`**: 3-state (closed/open/half-open), 3 failure threshold, 60s cooldown. Prevents cascade failures when broker API is down. Resets on successful download.
- **Audit logging**: Downloads logged to `download_log` table (symbol, date range, status, error message).
- **Challenger promotion**: `daily_learning` checks `model_server.evaluate_challenger_promotion()` after outcome recording — auto-promotes challenger models meeting 20-day/100-prediction criteria.

### ML Testing
- Tests use `pytest.importorskip()` for optional ML libs (xgboost, lightgbm, catboost, optuna). 15 tests skip locally but pass in Docker with `requirements-ml.txt`.
- ML task tests import `_select_best_model` inside test methods (not module-level) to avoid triggering Celery imports.
- **TrainingPipeline MUST receive `redis` parameter**: `pipeline.run(config, db_url, redis=redis_client)` — without `redis=`, models train but are never published to Redis DB 4 (engine never sees them) and drift references are never seeded. Fixed in `ml_tasks.py:_async_train_model` and `autonomous_tasks.py:_async_train_pipeline`.
