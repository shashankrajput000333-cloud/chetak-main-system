# Chetak Trading Platform -- Implementation Status

> **Last Updated:** 2026-02-21 | **Version:** QCLAW v2.2 Cavalry Edition | **All Phases Complete**

---

## Current State Summary

| Metric | Value |
|--------|-------|
| **Version** | v2.2.0 (QCLAW Cavalry Edition) |
| **Service Tests** | 530 (unit) + 69 (integration) = 599 |
| **Frontend Tests** | 223 (vitest) |
| **Package Tests** | 218 (strategies, config-common, analytics-common, infra-common, projections, events, risk-common, models) |
| **Docker Containers** | 15 (all healthy) |
| **Shared Packages** | 11 |
| **Registered Strategies** | 8 |
| **Build Phases** | All complete (Phases 0-11 + Hardening Waves 1-5 + Enhancements E-I) |
| **Live Verified** | 2026-02-17 14:50 IST (Fyers ticks ~34/s, gRPC ~12/s) |

---

## QCLAW v2.2 Architecture

| Component | Status | Notes |
|-----------|--------|-------|
| **Event Sourcing (write)** | INTEGRATED | `chetak-events` wired into gateway.py, fill_tracker.py, order_lifecycle.py via fire-and-forget EventPublisher |
| **CQRS (read)** | BUILT, NOT LIVE | `chetak-projections` package built + 15 tests passing. Scribe container wired to consume from `trading.events.orders` + `trading.events.positions` with Prometheus metrics on :9101, but **projection consumer not yet active in production** |
| **SEBI Compliance** | DONE | Algo Registry, Order Tagging, OTR Monitoring |
| **Performance** | DONE | `orjson` + LZ4 + 5ms linger; 31K tps benchmark (3 strategies, 10 symbols) |

### Kafka Topics

See [CLAUDE.md Kafka Topics Reference](../../CLAUDE.md) for the full 11-topic table. Key topics:

- `order-events` -- OMS internal EventBus (active)
- `trading.events.orders` -- EventPublisher structured events (active write; projection consumer wired, not yet active)
- `trading.events.positions` -- EventPublisher position events (active write; projection consumer wired, not yet active)
- `trading.events.dlq` -- Projection consumer dead-letter queue (active)
- `market-data.ticks` -- Feed processor (active)

### Improvement Roadmap (All 6 Phases Complete)

- **P0-P1**: DI factories return ABCs, OrderRouter public API, OrderAckFactory, Protocols, guard methods, json_col
- **CI**: GitHub Actions (lint + test-backend + test-frontend + integration + docker-build on master)
- **P4**: `@async_retry` utility, `Registry[T]`, 5 registry migrations
- **P5**: structlog configuration, OTel trace spans on engine hot path
- **P6**: Tick throughput benchmark (31K tps), k6 engine scenario

### Feature Highlights (2026-02-18)

- Event Sourcing Integration into live OMS order path
- 4 New Strategies: VwapReversion, MacdMomentum, SupertrendFollow, StochasticScalper
- Worker Metrics: scribe (9101), sentinel (9102) Prometheus endpoints
- Paper Trading E2E: session_registry, live_tick_consumer, wired routes
- Integration Tests: conftest.py, test_order_flow, test_tick_pipeline, test_paper_trading

### Remaining Audit Fixes (2026-02-21)

- 11 findings resolved (2 HIGH, 5 MEDIUM, 4 LOW): PARTIAL→REJECTED transition, rate limiter return check, quantity validation, protobuf timestamp, algo_id SEBI gap, paper mode zero price, EOD cancel logging, fill timestamp validation, adaptive sizer clamp, signal.price comment, after-hours startup logging
- 8 new tests added (5 backend, 3 strategy-engine)

### DailyOrchestrator Phase Handlers (2026-02-21)

- All 6 phase handlers now fully implemented (were logging-only stubs)
- Pre-market: daily state reset + DB strategy/risk reload + hot-swap deploy
- Pre-open: warmup + tick subscription update + position recovery
- Market open: strategy activation + heartbeat
- EOD: daily PnL recording + squareoff
- Post-market: deactivation + tick consumer stop + Redis daily report
- Overnight: summary logging + indicator buffer cleanup
- Lifecycle events published to Kafka (was logging-only)
- 24 new tests, engine can now run 24/7 without restart between trading days

### System Audit: Phases 4b-7 (2026-02-21)

- **Phase 4b**: 11 critical logic flaw fixes (load shedding MTM, exit+re-entry race, emergency squareoff lock, fill DLQ, kill switch conditional reset, drawdown unrealized PnL, config hot-reload validation, idempotency TTL, OMS reconciliation, shutdown fill drain)
- **Phase 5**: 7 design enhancements — `identity_service.py` (broker token leasing), `instrument_sync.py` (MDaaS pipeline), `MarketCalendar` ABC + US + Crypto calendars, `kafka_config.py` (topic-class producer/consumer), `precision.py` (Decimal math), `auto_rectifier.py` (position discrepancy fix), gRPC heartbeat watchdog
- **Phase 7**: All Phase 5 modules wired into live system lifecycle — IdentityService (pre-market start/post-market stop), InstrumentSyncer (pre-market daily sync), PositionRectifier (post-market reconciliation), MarketCalendar (orchestrator parameterization), kafka_config (KafkaEventProducer), precision.py (PositionManager `_to_decimal`)


### ML Pipeline Phase 1 (2026-02-21)

- Live Feature Drift Detection: PSI-based `DriftMonitor` with penalty multipliers
- Mahalanobis Anomaly Detection: `AnomalyDetector` with chi-squared dimensionality-aware thresholds
- Adaptive Position Sizing: Half-Kelly + volatility scaling + drawdown brake `AdaptiveSizer`
- 2 new Prometheus metrics: `engine_ml_feature_drift_psi`, `engine_anomalies_detected_total`

---

## Test Summary

| Service | Tests | Status |
|---------|-------|--------|
| Backend + OMS (forge) | 179 | PASS |
| Strategy Engine (brain) | 284 | PASS |
| Feed Processor (scout) | 42 | PASS |
| Simulation (arena) | 25 | PASS |
| Frontend (visor) | 223 | PASS |
| **Service Total** | **753** | **ALL PASS** |

| Package | Tests | Status |
|---------|-------|--------|
| chetak-strategies | 66 | PASS |
| chetak-config-common | 51 | PASS |
| chetak-analytics-common | 51 | PASS |
| chetak-infra-common | 17 | PASS |
| chetak-projections | 15 | PASS |
| chetak-events | 7 | PASS |
| chetak-risk-common | 6 | PASS |
| chetak-models | 5 | PASS |
| **Package Total** | **218** | **ALL PASS** |

| Additional Suite | Tests | Status |
|------------------|-------|--------|
| Integration (Docker DB) | 69 | PASS |

| | | |
|---|---|---|
| **Grand Total** | **1040** | **ALL PASS** |

---

## Grafana Dashboards (5 total)

| Dashboard | UID | Panels | Metrics Covered |
|-----------|-----|--------|-----------------|
| Chetak Overview | `chetak-overview` | 10 | Feed rate, connections, errors, strategies, signals, fill latency, slippage, worker failures, CPU, memory |
| Chetak Order Flow | `chetak-order-flow` | 12 | Submit/fill/reject rates, latency waterfall (p50/p95/p99), phase latency, slippage, risk failures, daily stats |
| Chetak Strategy & Risk | `chetak-strategy-risk` | 13 | Per-strategy signals, eval latency, P&L, drawdown, exposure, ML inference, rate limits, kill switch |
| Chetak Feed Pipeline | `chetak-feed-pipeline` | 11 | Tick throughput, processing latency, gRPC/Kafka/Redis paths, backpressure, sequence integrity, broker health |
| Chetak Workers & Simulation | `chetak-workers` | 12 | Celery tasks, TimescaleDB writes, ML training, batch sizes, simulation, worker resources |

## Remaining Work

| Item | Scope | Priority |
|------|-------|----------|
| UX polish | Frontend performance refinements, accessibility | Low |
| Frontend test coverage | Currently 0 frontend unit tests (223 are snapshot/integration) | Medium |
| Production deployment guide | Docker Swarm / K8s manifests, TLS, secrets management | Medium |

---

## Architecture Diagram

```
                     ┌──────────────────────────────────────────────┐
                     │           Shared Packages (11)               │
                     │  chetak-models  chetak-config-common         │
                     │  chetak-features  chetak-strategies          │
                     │  chetak-broker-common  chetak-risk-common    │
                     │  chetak-infra-common  chetak-events          │
                     │  chetak-projections  chetak-stubs            │
                     │  chetak-analytics-common                     │
                     └──────────────────────────────────────────────┘
                                         │
                     ┌───────────────────┼───────────────────┐
                     │                   │                   │
              ┌──────▼──────┐    ┌───────▼──────┐    ┌──────▼──────┐
              │  Pod 4: MDF │    │ Pod 6: Engine│    │ Pod 5: OMS  │
              │  42 tests   │───>│  284 tests   │───>│  179 tests  │
              │  gRPC/Redis │    │  Strategies  │    │  API/Orch   │
              │  Kafka      │    │  Risk/ML     │    │  DI/Cache   │
              └─────────────┘    └──────────────┘    └──────┬──────┘
                     │                                       │
              ┌──────▼──────┐                        ┌───────▼──────┐
              │  Pod 7:     │                        │ Pod 9:       │
              │  Worker     │                        │ Frontend UI  │
              │  Celery +   │                        │ React/Vite   │
              │  :9100 met. │                        │ 223 tests    │
              └──────┬──────┘                        └───────▲──────┘
                     │                                       │
              ┌──────▼──────┐                               │
              │ Pod 8:      │-------------------------------┘
              │ Simulation  │
              │ 25 tests    │
              └──────┬──────┘
                     │
              ┌──────▼────────────────────────────────────────┐
              │ Pod 10: Monitoring                            │
              │ Prometheus + Grafana + Loki + AlertManager    │
              │ (scrapes Pods 4/5/6/7/8 metrics)              │
              └───────────────────────────────────────────────┘

              ┌────────────────────────────────────────────────┐
              │  Testing Infrastructure                        │
              │  Backend Unit: 179  |  Strategy Engine: 284    │
              │  Strategies: 66     |  Simulation: 25          │
              │  Frontend: 223      |  Feed Processor: 42      │
              │  Integration: 69    |  Packages: 218           │
              │  Total: 1040 tests (verified 2026-02-21)       │
              └────────────────────────────────────────────────┘
```

---

## How to Run

```bash
# Service tests
cd services/backend && pytest tests/ -v --ignore=tests/integration   # 179 tests
cd services/strategy-engine && pytest tests/ -v                       # 284 tests
cd services/feed-processor && pytest tests/ -v                        # 42 tests
cd services/simulation && pytest tests/ -v                            # 25 tests
cd services/frontend && npm test                                      # 223 tests

# Package tests
cd packages/chetak-strategies && pytest tests/ -v                     # 66 tests
cd packages/chetak-projections && pytest tests/ -v                    # 15 tests
cd packages/chetak-events && pytest tests/ -v                         # 7 tests
cd packages/chetak-risk-common && pytest tests/ -v                    # 6 tests
cd packages/chetak-config-common && pytest tests/ -v                  # 51 tests
cd packages/chetak-infra-common && pytest tests/ -v                   # 17 tests
cd packages/chetak-analytics-common && pytest tests/ -v               # 51 tests
cd packages/chetak-models && pytest tests/ -v                         # 5 tests

# Integration tests (requires Docker DB)
# Windows:
.\scripts\run-integration-tests.ps1
# Linux/macOS:
./scripts/run-integration-tests.sh

# Regenerate gRPC stubs
python scripts/generate_protos.py

# Lint
ruff check services/ packages/
```

---

For completed phase details, see [IMPLEMENTATION_STATUS_ARCHIVE.md](IMPLEMENTATION_STATUS_ARCHIVE.md).
