# Worker Service (rider / guru / scribe / sentinel)

Background worker running 15+ scheduled tasks via Celery Beat, plus standalone workers for ML training, projections, and compliance.
Codenames: **rider** (Celery), **guru** (ML), **scribe** (projections), **sentinel** (compliance) | ~25 Python files

## Architecture (QCLAW Layers)

| Layer | Directory | Description |
|-------|-----------|-------------|
| Q-Command | `src/celery_app.py`, `src/tasks/` | Celery app with Beat schedule, 10 task modules |
| Q-Logic | `src/ml/model_trainer.py`, `src/ml/feature_engineering.py`, `src/ml/validation.py`, `src/compliance/otr_calculator.py` | ML pipeline, feature engineering, PSI validation, OTR |
| Q-Adapter | `src/ml/model_publisher.py`, `src/db.py`, `src/notifications/` | Redis model store, database access, notification channels |
| Q-Worker | `src/compliance/compliance_worker.py`, `src/projections/projection_worker.py` | Compliance monitoring, event projections |

## Key Modules

| Path | Description | Layer |
|------|-------------|-------|
| `src/celery_app.py` | Beat schedule: 15+ periodic tasks (see schedule below) | Command |
| `src/tasks/` | 10 task modules (reconciliation, aggregation, ML, compliance, etc.) | Command |
| `src/ml/model_trainer.py` | XGBoost pipeline: fetch candles -> features -> train -> validate PSI -> publish | Logic |
| `src/ml/feature_engineering.py` | Feature extraction from OHLCV candles | Logic |
| `src/ml/validation.py` | Population Stability Index (PSI) validation | Logic |
| `src/ml/model_publisher.py` | Publish trained models to Redis DB 4 | Adapter |
| `src/compliance/otr_calculator.py` | OTR < 50 calculation (SEBI mandate), 60s interval | Logic |
| `src/compliance/compliance_worker.py` | Standalone compliance monitoring loop | Worker |
| `src/projections/projection_worker.py` | Event projection consumer (READY) | Worker |

## Celery Beat Schedule

| Task | Interval | Description |
|------|----------|-------------|
| Reconciliation | 5 min | Cross-check positions with broker |
| OHLCV aggregation (1m) | 1 min | Aggregate tick data into 1-minute candles |
| OHLCV aggregation (5m) | 5 min | Aggregate into 5-minute candles |
| Data compression | Daily | Compress old tick data |
| Data retention | Weekly | Purge expired historical data |
| EOD settlement | Daily 15:45 IST | End-of-day position settlement |
| Historical download | Daily 18:00 IST | Download daily OHLCV for all instruments |
| ML training | Daily 19:00 IST | Retrain XGBoost models |
| Daily narrative | Daily 20:00 IST | Generate trading day summary |
| Compliance report | Daily 16:00 IST | SEBI compliance summary |

## Worker Containers

| Container | Codename | Role | Port |
|-----------|----------|------|------|
| worker | rider | Celery Beat + workers (15 tasks) | 9100 (metrics) |
| worker-ml | guru | ML model training pipeline | -- |
| worker-projection | scribe | Kafka event projection consumer (READY — activate via `docker compose up -d scribe`; consumes `trading.events.orders` + `trading.events.positions` with forge-init dependency) | 9101 (metrics) |
| worker-compliance | sentinel | OTR calculator + compliance checks | 9102 (metrics) |

## Configuration

| Env Prefix | Key Settings |
|------------|--------------|
| `WORKER_` | `WORKER_REDIS_URL` (DB 0 for Celery broker), `WORKER_KAFKA_BOOTSTRAP` |
| `WORKER_` | `WORKER_POSTGRES_DSN`, `WORKER_REDIS_ML_DB=4`, `WORKER_REDIS_OMS_DB=5` |
| `ML_` | `ML_TRAINING_SYMBOLS`, `ML_PSI_THRESHOLD`, `ML_MODEL_TTL_HOURS` |

## External Connections

| Service | Protocol | Details |
|---------|----------|---------|
| Redis (pulse) DB 0 | TCP :6379 | Celery broker and result backend |
| Redis (pulse) DB 4 | TCP :6379 | ML model store (guru publishes, brain consumes) |
| Redis (pulse) DB 5 | TCP :6379 | OMS data for compliance (sentinel reads) |
| Kafka (herald) | TCP :9092 | `trading.events.risk` (compliance), `trading.events.orders` (projections, planned) |
| TimescaleDB (vault) | TCP :5432 | OHLCV tables, positions, orders |
| Notifications | HTTPS | Telegram, Email, Slack, Webhook |

## Key Patterns and Gotchas

- **ML pipeline**: fetch candles -> feature engineering -> XGBoost train -> PSI validation -> publish to Redis DB 4.
- **OTR monitoring**: Order-to-Trade Ratio must stay < 50 (SEBI mandate). Calculated every 60 seconds.
- **Projections READY**: `projection_worker.py` is fully wired to consume from `trading.events.orders` + `trading.events.positions` with Prometheus metrics on :9101. Activate via `docker compose -f infrastructure/docker/docker-compose.yml up -d scribe`. First start replays all historical Kafka events (`auto_offset_reset="earliest"` in `chetak_projections/consumer.py`).
- **model_publisher.py**: Intentionally NOT migrated to shared `RedisManager` -- separate concern.
- **guru image size**: 2.2GB (CPU-only PyTorch, optimized from 6.15GB).
- **worker-compliance**: Uses Redis DB 5 (OMS data), not DB 0 -- fixed in docker-compose audit.
- **Prometheus metrics**: rider on port 9100, scribe on port 9101, sentinel on port 9102. All scraped by watchtower (Prometheus).

## Testing

```bash
cd services/worker
# Worker tests require Celery and database fixtures
# Run with appropriate test infrastructure
pytest tests/ -v
```

## Common Changes

| Task | Files to Modify |
|------|----------------|
| Add scheduled task | `src/celery_app.py` (beat schedule) + `src/tasks/<name>.py` |
| Add ML feature | `src/ml/feature_engineering.py` |
| Add compliance check | `src/compliance/otr_calculator.py` or new check module |
| Add notification channel | `src/notifications/` + `@register_channel` |
