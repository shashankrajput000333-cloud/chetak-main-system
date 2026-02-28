# Roadmap

**Current Milestone:** M3 — Live Trading (Fyers)
**Status:** IN PROGRESS (~60%)

---

## M1 — First Docker Startup

**Goal:** Full stack boots, health checks pass, API responds, no crashes
**Target:** All 15 containers healthy with seed data loaded
**Status:** COMPLETE (2026-02-23)

### Features

**Documentation Sync** - COMPLETE

- Fixed stale test counts across 5 docs (1042 → 1124, per-service counts updated)
- Documented 5 system flows (order, tick, lifecycle, snapshot, kill switch)
- Rewrote docs/README.md as master documentation index
- Added Inter-Component Wiring Round 2 section to IMPLEMENTATION_STATUS.md

**P0 Gap Fixes (3 critical + 3 high)** - COMPLETE

- Remove default strategy fallback (was deploying live orders on empty DB)
- Kafka retry with error logging (was silently disabling event sourcing)
- IdentityService skip when no brokers configured
- Feed processor subscription deduplication
- Fyers timestamp normalization to epoch ms
- Price deviation SOD reset (prevent gap-up rejection)

**Spec-Driven Setup** - COMPLETE

- Brownfield mapping: 6 codebase docs (STACK, ARCHITECTURE, CONVENTIONS, STRUCTURE, TESTING, INTEGRATIONS)
- Project init: PROJECT.md + ROADMAP.md + STATE.md
- Combined ~18k tokens of structured project knowledge

**Docker Build & Boot** - COMPLETE

- `./scripts/build.sh` succeeds: deps-base + 7 service images (forge, brain, scout, rider, guru, arena, visor)
- `docker compose up -d` brings all 15 containers to healthy
- Init containers complete: forge-init (migrations), herald-init (Kafka topics) exit 0
- `.env.example` synced: added 6 missing Fyers vars to match docker-compose.yml
- Fixed: pandas/numpy version conflict (worker + simulation), lucide-react/React 19 (frontend), Prometheus multiproc dir (worker Dockerfile), UserRecord column mapping (backend)

**Bootstrap & Seed Data** - COMPLETE

- `scripts/bootstrap.sh --password admin123` runs all 7 steps
- 8 strategies seeded (7 active, ML disabled by default)
- 8 instruments seeded (NSE equities + indices)
- 8 Redis symbol-broker mappings (DB 2)
- Admin user with bcrypt password hash

**Smoke Tests** - COMPLETE

- forge API `:8000`: login + `GET /api/v1/strategies/` returns 8 strategies
- scout metrics `:8001/metrics`: Prometheus metrics responding
- brain metrics `:8002/metrics`: Prometheus metrics responding
- visor `:3000`: frontend loads (HTTP 200)
- Prometheus `:9090`: healthy
- Grafana `:3001`: healthy

**API Endpoint Hardening** - COMPLETE

- 27/27 GET endpoints return HTTP 200 (all endpoint groups tested)
- Fixed 9 missing DB tables (init.sql out of sync with Alembic migrations 002 + 003)
- Fixed `Database.instance()` bug in market_data.py (nonexistent method → DI pattern)
- DB now has 34 tables (was 16); all reporting, backtest, walk-forward, paper-trading endpoints functional

---

## M2 — Paper Trading

**Goal:** Engine executes strategies with simulated fills, PnL tracking works end-to-end
**Target:** 1 full market day in paper mode with no crashes
**Status:** COMPLETE (2026-02-24)

### Features

**Fyers Paper Mode** - COMPLETE

- Fyers TOTP auto-login wired in scout (6-step `fyers_auth.py`)
- Tick stream verified: Fyers WebSocket → gRPC → engine (~34/s live, ~12/s gRPC)
- Paper mode fills via `OrderPublisher._simulate_fill`
- Position tracking + PnL recording + trade journal entries wired
- Signal → order pipeline fixed: `on_signal()` default returns `OrderRequest(quantity=0)` for adaptive sizer (was silently dropping all signals for 9 days)
- Anomaly detector feature normalization: 8 relative features replacing 11 raw (Mahalanobis scale fix)

**Daily Lifecycle Validation** - COMPLETE

- First full market day passed 2026-02-24: market_open → eod (15:15) → post_market (15:30)
- Pre-market: strategy reload from DB, position recovery from Redis snapshot, indicator warmup
- Market open: strategies activate, tick processing, signal generation
- EOD: squareoff with 30s timeout, PnL snapshot, cancel ack channel
- Post-market: deactivate, position snapshot v2, PerformanceStore save
- 651K ticks persisted, OHLCV pipeline running (1m → 5m → 15m → 1h → daily)
- HistoricalWriter crash fixed (epoch-ms → datetime for asyncpg TIMESTAMPTZ)
- Celery Beat enabled (`-B` flag + `-Q` all queues)

**OHLCV Pipeline** - COMPLETE

- Higher-timeframe tables: `ohlcv_5m`, `ohlcv_15m`, `ohlcv_1h`, `ohlcv_daily` in init.sql
- Hypertable partitioning + compression enabled
- Worker aggregation: 1m ticks → ohlcv_1m (60s) → higher TFs (re-aggregate from 1m)
- Celery Beat schedules: 15m, 1h, daily aggregation

**Monitoring & Alerts** - COMPLETE

- 5 Grafana dashboards (Overview, Order Flow, Strategy & Risk, Feed Pipeline, Workers & Simulation)
- Paper trading dashboard: 25 panels — system health, tick pipeline, orders/fills, P&L/risk, strategy status
- 8 Prometheus trading alert rules: tick queue, fill processing, strategy paused, broker disconnect, no ticks, publish failures, drop rate, gRPC backpressure
- Telegram bot: `/pnl`, `/positions`, `/kill`, `/status` commands operational

**Platform Hardening** - COMPLETE

- Platform audit: 3 CRITICAL + 14 HIGH findings fixed (3d2e75e)
- Forensic flow audit: 41 issues identified, 22 fixed (P0 5/5, P1 8/8, P2 9/12)
- Cross-service order flow wiring: OMS heartbeat, orders:ack feedback loop, config hot-reload, fill price precision
- Shared broker token cache: IdentityService (scout stores → forge reads + subscribes)
- 4 broker adapters: field mappings verified against SDK source, dynamic subscription wired

**Frontend API Integration** - COMPLETE

- 9 new backend endpoints: position close, strategy enable/disable/metrics, broker credentials/test, instrument search, dashboard summary, admin kill-switch alias
- Enriched response schemas: StrategyResponse, OrderListItem, PositionItem, Orchestrator status
- WebSocket relay: tick relay (Redis DB 1 → WS) + fill relay (Redis DB 5 → WS positions channel)

### Resolved (carried to M3 or fixed)

- ~~9 frontend integration endpoints lack tests~~ FIXED (2026-02-27): 12 tests added, backend now 246
- ~~smoke-test-api.sh stale~~ FIXED (2026-02-27): Updated to 31 endpoints
- ~~DriftMonitor inactive~~ FIXED (2026-02-27): DriftReferenceLoader loads from Redis at pre-market
- ~~Funds → MarginSimulator not wired~~ FIXED (2026-02-27): FundsCache wired into RiskContextBuilder
- EOD handler fires twice (harmless — cancel acks idempotent, carried to M3)
- 3 P2 forensic audit items deferred to M3: Kafka overflow buffer (C-02), gRPC backpressure (H-01), Kafka-first writes (H-07)

---

## M3 — Live Trading (Fyers)

**Goal:** Real orders placed and filled via Fyers with all risk checks active
**Target:** 1 week of profitable or break-even trading with full audit trail
**Status:** IN PROGRESS (~60%)

### Completed

**M3 Live Trading Hardening** - COMPLETE (2026-02-28)

5 tasks, 16 new tests, 13 files across 3 services:
1. FundsCache periodic update — `_periodic_funds_fetch()` every 15 min, falls through brokers
2. Engine daily P&L publisher — `engine:daily_pnl` Redis key (5s throttle, 30s TTL)
3. OMS DailyLossGuard — fail-open on missing data, fail-closed on confirmed loss > limit
4. Proactive token refresh — IdentityService.start() in scout, async refreshers per broker
5. Per-strategy halt/resume API — POST endpoints on `killswitch:strategy` Redis channel

**Broker Auth Flow** - COMPLETE

- IdentityService proactive refresh wired in scout (5-min check loop, 60-min pre-expiry refresh)
- Async refreshers registered per broker in connection_manager.py
- Fyers TOTP auto-login re-runs via refresher callback

**Broker Adapter Resilience** - PARTIAL COMPLETE

- Retry/backoff for all 4 broker REST adapters (429, 5xx, timeout) — DONE (2026-02-27)
- GrpcOMSGateway implementation (OMS_MODE=remote) — PENDING (all stubs, crashes if used)

### Remaining

**Risk Hardening** - PARTIAL

- ~~Wire `get_funds()` into RiskContextBuilder~~ DONE (FundsCache periodic update)
- ~~Daily loss guard~~ DONE (DailyLossGuard reads engine:daily_pnl)
- Verify margin simulator with real Fyers margin requirements
- Stress-test kill switch sync (OMS ↔ Engine bidirectional)
- Verify OTR calculator produces correct metrics for SEBI
- ~~Wire `killswitch:strategy` listener in brain~~ DONE (KillSwitchSync.start_strategy_listener())

**First Real Order** - PENDING

- Docker full-stack verification after M3 merge
- Place a single real Fyers order during market hours
- Verify: signal → order → Fyers API → fill → PnL recorded → audit trail

**CQRS Read Side Activation** - PLANNED

- Enable scribe (projection worker) to consume live Kafka topics
- Verify trading.events.orders and trading.events.positions projections
- Switch dashboard reads from direct DB to projections

**Deferred Architecture Items** - PLANNED

- C-02: Kafka secondary overflow buffer
- C-08: Redis Streams for order path (biggest reliability improvement)
- H-01: gRPC backpressure queued model
- H-07: Kafka-first write pattern (event sourcing purity)
- DriftMonitor auto-reference from training data

---

## Future Considerations

- Additional brokers: Zerodha, Upstox, Shoonya (adapters exist, need auth + testing)
- Options strategies: concrete implementations using OptionsStrategy base class
- ML training pipeline: automated DriftMonitor.set_reference() from historical data
- Multi-host deployment: Kubernetes manifests, TLS, secrets management
- Strategy backtesting: run historical data through strategies with PnL analysis
- Frontend polish: real-time PnL charts, position heatmap, trade journal view
