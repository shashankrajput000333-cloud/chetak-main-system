# Changelog

All notable changes to the Chetak Trading Platform will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- OpenClaw architecture adoption: CLAW layering, extension registries, Open/Closed principle
- `CONTRIBUTING.md` with extension guides for strategies, brokers, indicators, risk checks, order types, notification channels
- `CHANGELOG.md` (this file) following Keep a Changelog format
- `docs/API_REFERENCE.md` covering all REST, WebSocket, and gRPC endpoints
- `.cursor/rules/claw-architecture.mdc` enforcing CLAW layering in AI sessions
- `BrokerExecutionBase` ABC + `EXECUTION_REGISTRY` in `services/backend/src/oms/execution/`
- `RiskCheck` ABC + composable `RiskPipeline` in `services/backend/src/oms/risk/`
- Repository layer: `OrderRepo`, `StrategyRepo`, `UserRepo` in `services/backend/src/repositories/`
- `@register_strategy` decorator with auto-discovery in `packages/chetak-strategies/`
- `BaseIndicator` ABC + `INDICATOR_REGISTRY` in `packages/chetak-strategies/src/chetak_strategies/indicators/`
- `OrderTypeHandler` ABC + `ORDER_TYPE_REGISTRY` in `services/backend/src/oms/order_types/`
- `NotificationChannel` ABC + `CHANNEL_REGISTRY` in `services/worker/src/notifications/`

### Hardening Wave 1: Safety & Correctness (2026-02-14)

#### Added
- `services/backend/src/risk/__init__.py` -- proper Python package for risk module
- `services/backend/src/analytics/__init__.py` -- proper Python package for analytics module
- `alembic/versions/005_audit_log_immutable.py` -- Alembic migration: PL/pgSQL trigger making `audit_log` append-only (SEBI compliance)
- Idempotency key deduplication in `oms/gateway.py` via `_idempotency_map`

#### Fixed
- SQL injection prevention in `repositories/postgres.py` -- `frozenset` allowlists for `list_orders`, `update` (Strategy/User), `list_trades`
- Transaction atomicity in `oms/fill_tracker.py` -- `conn.transaction()` + `SELECT ... FOR UPDATE` row locking
- Bare `except Exception` replaced with typed catches in `backtest.py`, `monte_carlo.py`, `auth.py`
- `auth.py` `refresh_token` now raises `HTTPException` instead of returning raw `Response`

### Hardening Wave 2: Wiring & Persistence (2026-02-14)

#### Added
- `services/backend/src/api/deps.py` -- centralized FastAPI dependency injection (12 `get_*_repo` factories)
- `PgTradeLogRepository.aggregate_monthly_pnl()` and `.aggregate_by_strategy()` methods
- All stub API endpoints wired to real database repositories:
  - `trading.py` -- order CRUD via `PgOrderRepository`
  - `strategies.py` -- strategy CRUD via `PgStrategyRepository`
  - `backtest.py`, `walk_forward.py`, `monte_carlo.py` -- results from `Pg*ResultRepository`
  - `reporting.py`, `analytics.py` -- trade data from `PgTradeLogRepository`
  - `brokers.py` -- `BrokerSelector` singleton with live scoring
  - `orchestrator.py` -- `StrategyManager` deploy/undeploy/pause/resume

### Hardening Wave 3: Schema & Migration (2026-02-14)

#### Added
- `alembic/versions/006_add_orders_table.py` -- `orders` table: `BIGINT` price_paisa, `UNIQUE` idempotency_key, CHECK constraints, composite indexes
- `alembic/versions/007_add_strategies_table.py` -- `strategies` table: JSONB symbols/params, risk_budget, CHECK constraints
- `alembic/versions/008_add_users_table.py` -- `users` table: UNIQUE username/email, role CHECK
- `alembic/versions/009_add_indexes_and_constraints.py` -- composite indexes, partial indexes, `updated_at` triggers, CHECK constraints across trade_log, fills, margin_snapshot, audit_log, result tables

### Hardening Wave 4: Performance (2026-02-14)

#### Added
- `services/backend/src/core/cache.py` -- Redis DB 3 application-level cache (`AppCache`)
- `GET /healthz` and `GET /api/v1/debug/pool-stats` health/debug endpoints
- `PgOrderRepository.get_by_ids()`, `.count_active_by_symbol()` batch methods
- `PgFillRepository.get_by_order_ids()` batch method
- `core/config.py` -- `db_command_timeout`, `db_statement_cache_size` settings

#### Changed
- `core/database.py` -- asyncpg pool tuning: statement caching, command timeout, idle lifetime
- `notifications/in_app_notifier.py` -- pre-serialize JSON + `asyncio.gather` for concurrent WebSocket sends

### Hardening Wave 5: Testing Infrastructure (2026-02-14)

#### Added
- `services/backend/tests/mock_repos.py` -- 12 in-memory repository implementations
- `services/backend/tests/conftest.py` -- shared fixtures, httpx client, auth stubs, DI overrides
- `services/backend/tests/test_trading_endpoints.py` -- 15 trading endpoint tests
- `services/backend/tests/test_strategy_endpoints.py` -- 12 strategy CRUD tests
- `services/backend/tests/test_oms_gateway.py` -- 9 OMS gateway + idempotency tests
- `services/backend/tests/test_broker_selector.py` -- 16 broker selector tests
- `services/backend/tests/test_mock_repos.py` -- 9 mock repository validation tests
- Total: **61 backend unit tests**

### Integration Test Harness (2026-02-14)

#### Added
- `infrastructure/docker/docker-compose.test.yml` -- isolated test DB (TimescaleDB:15432, Redis:16379)
- `tests/integration/conftest.py` -- session pool, auto-migration (9 scripts), per-test rollback, `_SingleConnPool` adapter
- `tests/integration/test_order_repo.py` -- 13 order repository integration tests
- `tests/integration/test_strategy_repo.py` -- 10 strategy repository integration tests
- `tests/integration/test_fill_repo.py` -- 7 fill repository integration tests
- `tests/integration/test_trade_log_repo.py` -- 8 trade log aggregation tests
- `tests/integration/test_schema_constraints.py` -- 12 schema constraint + trigger tests
- `scripts/run-integration-tests.ps1` -- PowerShell test runner with Docker lifecycle
- `scripts/run-integration-tests.sh` -- Bash test runner for Linux/CI
- Root `pyproject.toml` with `integration` marker registration
- Total: **50 integration tests** against real PostgreSQL

### Historical Data Pipeline Fix (2026-02-14)

#### Added
- `alembic/versions/010_extend_historical_data.py` -- migration: adds `bid`/`ask`/`broker` to `historical_ticks`, `ratio_numerator`/`ratio_denominator`/`applied` to `corporate_actions`, unique index on `ohlcv_1m(ts, symbol)`
- `services/backend/src/api/v1/endpoints/market_data.py` -- 4 endpoints: `GET /candles`, `POST /download`, `GET /gaps`, `GET /status`
- 3 Celery Beat schedule entries in `celery_app.py`: `download-historical-daily` (16:30 IST), `detect-data-gaps-daily` (17:00), `apply-corp-actions-weekly` (Sun 04:00)
- Task routing for `worker.download_historical_data`, `worker.detect_data_gaps`, `worker.apply_corporate_actions`

#### Fixed
- `data_tasks.py` -- OHLCV aggregation INSERT now uses correct column names (`ts, o, h, l, c, v`) matching `ohlcv_1m` schema; DELETE cleanup uses `timestamp` column for `historical_ticks`
- `historical_data.py` -- `_store_candles` INSERT corrected to `ts, o, h, l, c, v`; `_apply_corporate_actions` UPDATE corrected to `o/h/l/c/v` + `ts` instead of `open/high/low/close/volume` + `bucket`
- `data_loader.py` -- primary source changed from on-the-fly tick aggregation to pre-aggregated `ohlcv_1m` with tick fallback; column aliases corrected (`o/h/l/c/v`)
- `init.sql` -- updated `historical_ticks` (added `bid`/`ask`/`broker`), `corporate_actions` (added `ratio_numerator`/`ratio_denominator`/`applied`), `ohlcv_1m` (added unique index)
- `router.py` -- registered `market_data` router at `/api/v1/market-data`

## [0.10.0] - 2025-02-14

### Added

- Phase 10: Local hardening closeout (Docker, health checks, metrics, config validation)
- Frontend feature gap closure: PIN challenge, broker credentials, advanced order types, dynamic watchlist
- Architecture documentation: `docs/design/ARCHITECTURE_HLD_LLD.md`
- Comprehensive system audit and enhancement plan

### Fixed

- TypeScript build errors in BrokersPage, WatchlistPanel, DashboardPage, PaperTradingTab
- Card component `title` prop type widened to `ReactNode`

## [0.9.0] - 2025-02-01

### Added

- 10-pod microservice architecture (Backend, Strategy Engine, Feed Processor, Worker, Simulation, Frontend, Monitoring)
- Shared packages: chetak-models, chetak-strategies, chetak-risk-common, chetak-config-common
- Docker Compose orchestration with TimescaleDB, Redis, Kafka (KRaft), Prometheus, Grafana
- gRPC tick streaming between Feed Processor and Strategy Engine
- OMS with order lifecycle, gateway, fill tracker, slippage monitor
- 5 built-in strategies: EMA Crossover, Momentum Intraday, ChartInk 920, Mean Reversion, ML Signal
- 4 broker feed adapters: Fyers, Zerodha, Upstox, Shoonya
- React frontend with dashboard, trading, strategies, simulation, orchestrator, broker management
- JWT authentication with refresh token rotation and CSRF protection
- Celery worker with ML training, EOD reconciliation, notification tasks
- Backtesting engine, paper trading engine, stock scanner
