# Chetak Trading Platform -- Roadmap

> **Last Updated:** 2026-02-19 | **Current Version:** v2.2.0 (QCLAW Cavalry Edition)

## Current State

The platform is at **100% core implementation**:

- **19 Docker containers** (15 core + 4 optional via profiles) across 10 pods
- **11 shared Python packages** (`chetak-models`, `chetak-config-common`, `chetak-infra-common`, etc.)
- **900+ tests** (843 Python + 69 integration + 223 frontend)
- **8 registered strategies** with shared indicator engine and DI
- **Event sourcing (write side)** integrated into the live OMS order path
- **Live market verified** -- Fyers WebSocket ticks flowing end-to-end through gRPC to strategy engine
- **Improvement Phases 1-6 complete** -- DI, ABCs, retry utilities, structlog, OTel tracing, benchmarks
- **Comprehensive audit hardening** -- 12 critical/high fixes applied

---

## Phase 1: Near-Term (Next 2-4 Weeks)

### 1.1 CQRS Read-Side Integration

Wire `projection_worker.py` to consume live events from Kafka topics `trading.events.orders` and `trading.events.positions`. The projections package is built and tested (15 tests) but not yet subscribed to the live event stream.

| | |
|---|---|
| **Scope** | Medium |
| **Dependencies** | None -- package and migration (011) already exist |
| **Files** | `services/worker/src/projections/projection_worker.py`, `packages/chetak-projections/`, `alembic/versions/011_add_projection_tables.py` |

### 1.2 CI/CD Pipeline Hardening

Add Docker image build and push to CI. Current pipeline is lint + test only -- no deploy stage, no image registry push, no environment promotion.

| | |
|---|---|
| **Scope** | Medium |
| **Dependencies** | Container registry access (GHCR or private) |
| **Files** | `.github/workflows/ci.yml`, `scripts/build.sh` |

### 1.3 Grafana Dashboards

Create pre-built Grafana dashboards for OMS latency waterfall, strategy P&L, feed pipeline throughput, and worker task health. Prometheus metrics endpoints already exist on all 5 runtime services.

| | |
|---|---|
| **Scope** | Medium |
| **Dependencies** | None -- Prometheus scraping is live |
| **Files** | `monitoring/grafana/provisioning/dashboards/json/` |

---

## Phase 2: Medium-Term (1-3 Months)

### 2.1 Multi-Broker Live Trading

Only Fyers is live-tested. Zerodha (Kite Connect) and Angel One adapter stubs exist via `@register_execution_adapter` but need credential wiring, fill parsing, and live validation.

| | |
|---|---|
| **Scope** | Large (per broker) |
| **Dependencies** | Broker API credentials, sandbox/paper accounts |
| **Files** | `services/backend/src/oms/execution/adapters/`, `services/feed-processor/src/broker_adapters/`, `config.json` |

### 2.2 Production Deployment Guide

Document Docker Swarm or Kubernetes manifests, TLS termination (nginx/traefik), secrets management (Docker secrets or Vault), and environment promotion (dev -> staging -> prod).

| | |
|---|---|
| **Scope** | Large |
| **Dependencies** | Decision on orchestrator (Swarm vs K8s) |
| **Files** | `infrastructure/docker/`, `docs/` (new deployment guide) |

### 2.3 Frontend Test Coverage

The 223 frontend tests are Vitest snapshot/integration tests. True component-level unit tests with React Testing Library are missing. Target: cover critical flows (order placement, strategy CRUD, dashboard rendering).

| | |
|---|---|
| **Scope** | Medium |
| **Dependencies** | None |
| **Files** | `services/frontend/src/**/*.test.tsx` |

### 2.4 AlertManager Rules Tuning

Current alert rules in `alert_rules.yml` are defaults. Tune thresholds for: OMS latency p99, tick pipeline backpressure, strategy drawdown limits, OTR approaching SEBI threshold, disk/memory on TimescaleDB.

| | |
|---|---|
| **Scope** | Small |
| **Dependencies** | Production baseline metrics (need live data first) |
| **Files** | `monitoring/prometheus/alert_rules.yml`, `monitoring/alertmanager/alertmanager.yml` |

---

## Phase 3: Future (3-6 Months)

### 3.1 UX Polish

Frontend performance refinements: virtualized tables for large order books, WebSocket reconnection UX, accessibility (ARIA labels, keyboard navigation), mobile-responsive layout.

| | |
|---|---|
| **Scope** | Medium |
| **Dependencies** | None |
| **Files** | `services/frontend/src/` |

### 3.2 Options Trading Support

Extend OMS and strategy engine for F&O: options chain visualization, Greeks-aware position sizing (IV surface already built), multi-leg order types (spreads, strangles). Instrument master table and lot-size validation already exist.

| | |
|---|---|
| **Scope** | Large |
| **Dependencies** | Multi-broker live trading (2.1), options market data feed |
| **Files** | `services/backend/src/oms/order_types/`, `services/backend/src/options/`, `packages/chetak-strategies/` |

### 3.3 Walk-Forward Auto-Scheduling

Currently walk-forward optimization is triggered manually via API. Add automated weekly runs with parameter promotion: optimizer runs on weekends, results compared against live performance, auto-update strategy params if improvement exceeds threshold.

| | |
|---|---|
| **Scope** | Medium |
| **Dependencies** | CQRS read-side (1.1) for historical performance data |
| **Files** | `services/worker/src/tasks/simulation_tasks.py`, `services/simulation/src/backtesting/walk_forward.py` |

---

## Non-Goals (Explicitly Deferred)

These are out of scope for the next 6 months:

| Item | Reason |
|------|--------|
| **Kubernetes migration** | Docker Compose serves single-node deployment well. K8s adds operational complexity without proportional benefit at current scale. |
| **Multi-exchange support** | Platform is NSE/BSE focused. MCX, NCDEX, or international exchanges require different market data models and compliance regimes. |
| **HFT co-location** | Current tick-to-order latency (~50us in-process) is sufficient for retail algo trading. Co-location requires FPGA/kernel bypass networking -- different architecture entirely. |
| **Mobile app** | Web frontend with responsive design covers mobile use cases adequately. Native app is premature. |
| **Multi-tenant SaaS** | Platform is single-user/team. Multi-tenancy (auth isolation, billing, rate limiting per tenant) is a separate product decision. |

---

## How to Contribute

1. Pick an item from Phase 1 or 2
2. Read the relevant service README (`services/*/README.md`) and `docs/TECHNICAL_SPEC.md`
3. Follow QCLAW layering -- no infrastructure imports in Logic layer
4. Run tests before committing (`make test && make test-packages`)
5. Update `CHANGELOG.md` and `docs/design/IMPLEMENTATION_STATUS.md`
