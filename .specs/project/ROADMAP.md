# Roadmap

**Current Milestone:** M1 — First Docker Startup
**Status:** COMPLETE

---

## M1 — First Docker Startup

**Goal:** Full stack boots, health checks pass, API responds, no crashes
**Target:** All 15 containers healthy with seed data loaded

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
- DB now has 25 tables (was 16); all reporting, backtest, walk-forward, paper-trading endpoints functional

---

## M2 — Paper Trading

**Goal:** Engine executes strategies with simulated fills, PnL tracking works end-to-end
**Target:** 1 full market day in paper mode with no crashes

### Features

**Fyers Paper Mode** - PLANNED

- Configure Fyers sandbox/paper credentials
- Verify tick stream from Fyers WebSocket → gRPC → engine
- Paper mode fills (OrderPublisher._simulate_fill)
- Position tracking, PnL recording, trade journal entries

**Daily Lifecycle Validation** - PLANNED

- Pre-market phase: strategy reload, position recovery
- Market open: strategies activate, process ticks, generate signals
- EOD: squareoff with 30s timeout, PnL snapshot
- Post-market: deactivate, position snapshot v2

**Monitoring & Alerts** - PLANNED

- Grafana dashboards: order flow, PnL, latency histograms
- Prometheus alert rules: kill switch triggers, fill failures, queue backpressure
- Telegram bot: /status command returns live system state

---

## M3 — Live Trading (Fyers)

**Goal:** Real orders placed and filled via Fyers with all risk checks active
**Target:** 1 week of profitable or break-even trading with full audit trail

### Features

**Broker Auth Flow** - PLANNED

- Wire IdentityService refresher callback for Fyers
- Implement Fyers token refresh (currently NotImplementedError)
- Test auto-login during market hours reconnection

**Risk Hardening** - PLANNED

- Verify margin simulator with real Fyers margin requirements
- Stress-test kill switch sync (OMS ↔ Engine bidirectional)
- Verify OTR calculator produces correct metrics for SEBI

**CQRS Read Side Activation** - PLANNED

- Enable scribe (projection worker) to consume live Kafka topics
- Verify trading.events.orders and trading.events.positions projections
- Switch dashboard reads from direct DB to projections

**Broker Adapter Resilience** - PLANNED

- Retry/backoff for transient HTTP errors in Fyers adapter
- GrpcOMSGateway implementation (for OMS_MODE=remote, future multi-host)

---

## Future Considerations

- Additional brokers: Zerodha, Upstox, Shoonya (adapters exist, need auth + testing)
- Options strategies: concrete implementations using OptionsStrategy base class
- ML training pipeline: automated DriftMonitor.set_reference() from historical data
- Multi-host deployment: Kubernetes manifests, TLS, secrets management
- Strategy backtesting: run historical data through strategies with PnL analysis
- Frontend polish: real-time PnL charts, position heatmap, trade journal view
