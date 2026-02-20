# Chetak Trading Platform -- Implementation Status

> **Last Updated:** 2026-02-19 | **Version:** QCLAW v2.2 Cavalry Edition | **All Phases Complete**

---

## Current State Summary

| Metric | Value |
|--------|-------|
| **Version** | v2.2.0 (QCLAW Cavalry Edition) |
| **Python Tests** | 554 (unit) + 69 (integration) = 623 |
| **Frontend Tests** | 223 (vitest) |
| **Package Tests** | 98 (events, projections, risk-common, strategies, models) |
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

See [CLAUDE.md Kafka Topics Reference](../../CLAUDE.md) for the full 10-topic table. Key topics:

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

### ML Pipeline Phase 1 (2026-02-21)

- Live Feature Drift Detection: PSI-based `DriftMonitor` with penalty multipliers
- Mahalanobis Anomaly Detection: `AnomalyDetector` with chi-squared dimensionality-aware thresholds
- Adaptive Position Sizing: Half-Kelly + volatility scaling + drawdown brake `AdaptiveSizer`
- 2 new Prometheus metrics: `engine_ml_feature_drift_psi`, `engine_anomalies_detected_total`

---

## Test Summary

| Service | Tests | Status |
|---------|-------|--------|
| Backend + OMS (forge) | 170 | PASS |
| Strategy Engine (brain) | 257 | PASS |
| Feed Processor (scout) | 42 | PASS |
| Simulation (arena) | 25 | PASS |
| Frontend (visor) | 223 | PASS |
| **Service Total** | **717** | **ALL PASS** |

| Package / Additional Suite | Tests | Status |
|---------------------------|-------|--------|
| chetak-strategies | 65 | PASS |
| chetak-projections | 15 | PASS |
| chetak-events | 7 | PASS |
| chetak-risk-common | 6 | PASS |
| chetak-models | 5 | PASS |
| Integration (Docker DB) | 69 | PASS |
| **Additional Total** | **167** | **ALL PASS** |

| | | |
|---|---|---|
| **Grand Total** | **884** | **ALL PASS** |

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
              │  42 tests   │───>│  257 tests   │───>│  170 tests  │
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
              │  Backend Unit: 170  |  Strategy Engine: 257    │
              │  Strategies: 65     |  Simulation: 25          │
              │  Frontend: 223      |  Feed Processor: 42      │
              │  Integration: 69    |  Packages: 98            │
              │  Total: 884 tests (verified 2026-02-21)        │
              └────────────────────────────────────────────────┘
```

---

## How to Run

```bash
# Service tests
cd services/backend && pytest tests/ -v --ignore=tests/integration   # 170 tests
cd services/strategy-engine && pytest tests/ -v                       # 257 tests
cd services/feed-processor && pytest tests/ -v                        # 42 tests
cd services/simulation && pytest tests/ -v                            # 25 tests
cd services/frontend && npm test                                      # 223 tests

# Package tests
cd packages/chetak-strategies && pytest tests/ -v                     # 65 tests
cd packages/chetak-projections && pytest tests/ -v                    # 15 tests
cd packages/chetak-events && pytest tests/ -v                         # 7 tests
cd packages/chetak-risk-common && pytest tests/ -v                    # 6 tests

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
