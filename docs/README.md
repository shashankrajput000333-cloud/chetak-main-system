# Chetak Trading Platform -- Documentation

![CI](https://github.com/shashankrajput000333-cloud/chetak-main-system/actions/workflows/ci.yml/badge.svg)

**QCLAW v2.2 "Cavalry Edition"** | Updated: 2026-02-23

## Documentation Map

| Directory | Purpose | Contents |
|-----------|---------|----------|
| [`design/`](design/) | Architecture & design docs | System architecture, OMS, strategy engine, worker, ML, frontend |
| [`adr/`](adr/) | Architecture Decision Records | ADR-001 through ADR-008 (CLAW, Registry, Redis, TimescaleDB, Price, Events, Deps-base, Naming) |
| [`workflows/`](workflows/) | How-to guides | Add endpoint, add strategy, add broker, run backtest, go-live |
| [`user-guides/`](user-guides/) | End-user guides | Quick start |
| [`enhancements/`](enhancements/) | Enhancement proposals | ENH-001 (Power E1-E6), ENH-002 (DDD Refactoring) |
| [`progress/`](progress/) | Session progress logs | Daily development logs |
| [`learnings/`](learnings/) | Research & learnings | HFT repos, orderbook, strategy learnings |
| [`tdd/`](tdd/) | Technical Design Docs | OMS TDD |
| [`broker-documentation/`](broker-documentation/) | Broker API reference | Fyers, Zerodha, Upstox, Shoonya endpoints & summaries |
| [`architecture/`](architecture/) | Phase 8-12 architecture + system flows | Startup flow, order/tick/lifecycle flows, audit findings, 19 architecture docs |
| [`archive/`](archive/) | Historical/stale docs | AI-generated status dumps, old completion reports |

## Service Naming (Cavalry Edition)

All Docker services use cavalry-themed codenames since v2.1:

| Codename | Role | Port | Old Name |
|----------|------|------|----------|
| **vault** | TimescaleDB (PostgreSQL 14) | 5432 | timescaledb |
| **pulse** | Redis 7.2+ | 6379 | redis |
| **herald** | Kafka 3.6 (KRaft) | 9092 | kafka |
| **scout** | Market Data Feed | 8001, 50051 | feed-processor |
| **forge** | Backend API + OMS | 8000 | backend |
| **brain** | Strategy Engine | 8002 | strategy-engine |
| **rider** | Celery Worker | 9100 | worker |
| **guru** | ML Worker | 9100 | worker-ml |
| **scribe** | Projection Worker | 9101 | worker-projection |
| **sentinel** | Compliance Worker | 9102 | worker-compliance |
| **arena** | Simulation | 8003 | simulation |
| **visor** | React Frontend | 3000 | frontend |
| **watchtower** | Prometheus | 9090 | prometheus |
| **mirror** | Grafana | 3001 | grafana |
| **bugle** | AlertManager | 9094 | alertmanager |

Container names follow the pattern `chetak-<codename>` (e.g., `chetak-forge`).

## Start Here

1. **Technical Spec**: [`TECHNICAL_SPEC.md`](TECHNICAL_SPEC.md) -- Authoritative module-by-module reference (all 7 services + 11 packages)
2. **Data Flows**: [`DATA_FLOWS.md`](DATA_FLOWS.md) -- Redis keys, Kafka topics, gRPC, DB schema, order/tick flow traces
3. **Roadmap**: [`ROADMAP.md`](ROADMAP.md) -- 3-phase priorities with scope, dependencies, and file paths
4. **Architecture**: [`design/SYSTEM_ARCHITECTURE.md`](design/SYSTEM_ARCHITECTURE.md) -- 10-pod topology, Event Sourcing, CQRS
5. **Quick Start**: [`user-guides/QUICK_START.md`](user-guides/QUICK_START.md) -- Get the stack running

## Key Architecture Docs

| Document | What it covers |
|----------|---------------|
| [`design/SYSTEM_ARCHITECTURE.md`](design/SYSTEM_ARCHITECTURE.md) | Full system topology, QCLAW layers, Kafka topics |
| [`design/OMS_ARCHITECTURE.md`](design/OMS_ARCHITECTURE.md) | Order management, risk engine, position tracking |
| [`design/STRATEGY_ENGINE_ARCHITECTURE.md`](design/STRATEGY_ENGINE_ARCHITECTURE.md) | Tick processing, signal generation, strategy registry |
| [`design/WORKER_ARCHITECTURE.md`](design/WORKER_ARCHITECTURE.md) | Celery tasks, projections, compliance workers |
| [`design/MARKET_DATA_FEED_ARCHITECTURE.md`](design/MARKET_DATA_FEED_ARCHITECTURE.md) | Feed processor, gRPC, Redis streams |
| [`design/FRONTEND_ARCHITECTURE.md`](design/FRONTEND_ARCHITECTURE.md) | React components, stores, WebSocket |
| [`design/AI_ML_ARCHITECTURE.md`](design/AI_ML_ARCHITECTURE.md) | ML pipeline, feature store, model serving |
| [`architecture/system_startup_flow.md`](architecture/system_startup_flow.md) | **System flows**: order, tick, daily lifecycle, position snapshot, kill switch sync |
| [`design/IMPLEMENTATION_STATUS.md`](design/IMPLEMENTATION_STATUS.md) | What's done, what's pending |

## How-To Workflows

| Workflow | Guide |
|----------|-------|
| Add an API endpoint | [`workflows/add-api-endpoint.md`](workflows/add-api-endpoint.md) |
| Add a trading strategy | [`workflows/add-strategy.md`](workflows/add-strategy.md) |
| Add a new broker | [`workflows/add-broker.md`](workflows/add-broker.md) |
| Run a backtest | [`workflows/run-backtest.md`](workflows/run-backtest.md) |
| Go live checklist | [`workflows/go-live-checklist.md`](workflows/go-live-checklist.md) |
| Troubleshoot an order | [`workflows/troubleshoot-order.md`](workflows/troubleshoot-order.md) |
| Set up Telegram bot | [`workflows/TELEGRAM_SETUP.md`](workflows/TELEGRAM_SETUP.md) |

## Broker API Reference

| Broker | Endpoints | Summary |
|--------|-----------|---------|
| Fyers (active) | [`broker-documentation/fyers/ENDPOINTS.md`](broker-documentation/fyers/ENDPOINTS.md) | [`SUMMARY.md`](broker-documentation/fyers/SUMMARY.md) |
| Zerodha (deferred) | [`broker-documentation/zerodha/ENDPOINTS.md`](broker-documentation/zerodha/ENDPOINTS.md) | [`SUMMARY.md`](broker-documentation/zerodha/SUMMARY.md) |
| Upstox (deferred) | [`broker-documentation/upstox/ENDPOINTS.md`](broker-documentation/upstox/ENDPOINTS.md) | [`SUMMARY.md`](broker-documentation/upstox/SUMMARY.md) |
| Shoonya (deferred) | [`broker-documentation/shoonya/ENDPOINTS.md`](broker-documentation/shoonya/ENDPOINTS.md) | [`SUMMARY.md`](broker-documentation/shoonya/SUMMARY.md) |

## External Tracking

- **Notion**: [Chetak Trading Platform](https://www.notion.so/30938c0dd01f818d9bd9e358fdd67f05) -- Roadmap, Strategy Playbook, Trading Journal, Operations Dashboard
- **GitHub**: Issues and PRs on the main repo
- **CLAUDE.md**: Agent context at repo root

## Contributing to Docs

1. **Architecture changes** go in `design/` -- update existing files, don't create new ones
2. **New decisions** get an ADR in `adr/` using the `_TEMPLATE.md`
3. **Workflow guides** go in `workflows/`
4. **Session logs** go in `progress/` as `YYYY-MM-DD-NN.md`
5. **Never dump status files at `docs/` root** -- they go to `archive/` or don't get created
