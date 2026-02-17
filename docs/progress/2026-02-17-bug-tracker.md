# Bug Tracker — 2026-02-17 Live Monitoring Session

## Bugs Found & Fixed

### BUG-001: Strategy Engine warm-up queries wrong table
- **Severity**: HIGH
- **File**: `services/strategy-engine/src/lifecycle/warmup.py:126-146`
- **Issue**: Queries `candles_1m` with columns `time_bucket, open, high, low, close, volume`
- **Actual**: Table is `market_data.ohlcv_1m` with columns `ts, symbol, o, h, l, c, v`
- **Fix**: Updated SQL to `SELECT symbol, ts, o, h, l, c, v FROM market_data.ohlcv_1m`
- **Status**: FIXED

### BUG-002: Password defaults inconsistent across services
- **Severity**: HIGH
- **Files**:
  - `packages/chetak-config-common/src/chetak_config_common/base.py` — `chetak_dev`
  - `services/backend/src/core/config.py` — `chetak`
  - `services/backend/alembic/env.py` — `chetak`
  - `services/worker/src/config.py` — `chetak`
  - `services/strategy-engine/src/main.py` — `chetak`
- **Actual**: Docker-compose uses `change-me-local`
- **Fix**: All defaults aligned to `change-me-local`
- **Status**: FIXED

### BUG-003: Frontend healthcheck fails (IPv6)
- **Severity**: MEDIUM
- **File**: `infrastructure/docker/docker-compose.yml:489`
- **Issue**: `localhost` resolves to `::1` on some systems, wget fails
- **Fix**: Changed to `127.0.0.1`
- **Status**: FIXED

### BUG-004: worker-compliance wrong Redis DB
- **Severity**: HIGH
- **File**: `infrastructure/docker/docker-compose.yml:421`
- **Issue**: Used Redis DB 0 (Celery) instead of DB 5 (OMS) — OTR calculator can't read order data
- **Fix**: Changed to `redis://redis:6379/5`, added Kafka and Redis depends_on
- **Status**: FIXED

### BUG-005: worker-compliance missing Kafka bootstrap
- **Severity**: MEDIUM
- **File**: `infrastructure/docker/docker-compose.yml`
- **Issue**: `WORKER_KAFKA_BOOTSTRAP` not set, compliance worker falls back to default but misses Kafka depends_on
- **Fix**: Added `WORKER_KAFKA_BOOTSTRAP: kafka:9092` and `kafka` to depends_on
- **Status**: FIXED

### BUG-006: telegram-bot restart loop (no token)
- **Severity**: LOW
- **File**: `infrastructure/docker/docker-compose.yml`
- **Issue**: Starts without `TELEGRAM_BOT_TOKEN`, crashes, restarts indefinitely
- **Fix**: Added `profiles: ["telegram"]` — only starts with `--profile telegram`
- **Status**: FIXED

### BUG-007: Backend database URL uses sync driver
- **Severity**: MEDIUM
- **File**: `services/backend/src/core/config.py:17`
- **Issue**: Default `postgresql://` instead of `postgresql+asyncpg://` — requires driver conversion at runtime
- **Fix**: Changed default to `postgresql+asyncpg://`
- **Status**: FIXED

### BUG-008: worker-projection/compliance wrong healthcheck
- **Severity**: HIGH
- **File**: `infrastructure/docker/docker-compose.yml`
- **Issue**: Used Dockerfile's Celery healthcheck (`celery -A src.celery_app inspect ping`), but these are standalone Python scripts, not Celery workers — healthcheck always fails
- **Fix**: Overrode with `python -c "import os,signal; os.kill(1, 0)"` (check PID 1 alive)
- **Status**: FIXED

### BUG-009: worker-compliance algo_id query fails on existing DB
- **Severity**: MEDIUM
- **File**: `services/worker/src/compliance/otr_calculator.py:104-112`
- **Issue**: `column "algo_id" does not exist` when DB was created before init.sql migration ran the ALTER TABLE
- **Root Cause**: Column exists (init.sql `DO $$ ... END $$` adds it), but error was from stale container before restart
- **Status**: RESOLVED (column verified present, new container starts clean)

### BUG-010: OTR calculator queries uppercase status values
- **Severity**: HIGH
- **File**: `services/worker/src/compliance/otr_calculator.py:108`
- **Issue**: `WHERE status = 'FILLED'` but orders table uses lowercase: `filled`
- **Fix**: Changed to `status = 'filled'`
- **Status**: FIXED

## Monitoring Observations (Live Session)

| Time (IST) | Service | Observation | Status |
|-------------|---------|-------------|--------|
| 11:39 | frontend | unhealthy (IPv6 healthcheck bug) | FIXED → healthy |
| 11:39 | worker-compliance | unhealthy (wrong Redis DB, missing Kafka) | FIXED → healthy |
| 11:39 | worker-projection | unhealthy (wrong healthcheck) | FIXED → healthy |
| 11:39 | telegram-bot | restart loop (no token) | FIXED → stopped (profile) |
| 11:39 | strategy-engine | healthy, receiving ticks via gRPC | OK |
| 11:39 | feed-processor | healthy, streaming ticks | OK |
| 11:39 | backend | healthy | OK |
| 11:39 | kafka | healthy, 10 topics, 1 consumer group | OK |
| 11:39 | redis | healthy, 10 tick streams in DB 1 | OK |
| 11:39 | timescaledb | healthy | OK |
| 11:50 | ALL 17 CONTAINERS | **ALL HEALTHY** after rebuild + deploy | VERIFIED |

## Data Flow Verification (Live Market 11:44 IST)

- Fyers WebSocket → Feed Processor: 10 symbols subscribed
- Redis DB 1: 9,313 NIFTY50 ticks streamed (real-time, latest 11:44 IST)
- gRPC Feed → Strategy Engine: 2 symbols streaming (NIFTY50, RELIANCE)
- Kafka: 10 topics created, projection-worker consumer group active
- Strategy Engine: EMA crossover strategy deployed, tick evaluation loop running
- Daily Orchestrator: market_open phase, EOD scheduled in ~4 hours

## Architecture Changes Applied

1. Monitoring stack split into profiles: `monitoring-full` (Loki/Promtail/Tempo) vs default (Prometheus/Grafana/Alertmanager)
2. Prometheus scrape target added for worker-ml
3. ChetakBaseSettings default password aligned with docker-compose
4. Strategy engine warm-up query fixed to match actual DB schema
5. OTR calculator dead code cleaned up, status case fixed
6. Worker healthchecks changed from Celery inspect to PID check
7. Docker profiles added for telegram-bot and monitoring-full
