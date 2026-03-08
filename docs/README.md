# Chetak Trading Platform -- Documentation

![CI](https://github.com/shashankrajput000333-cloud/chetak-main-system/actions/workflows/ci.yml/badge.svg)

**QCLAW v2.3 "Cavalry Edition"** | Updated: 2026-03-09

## Documentation Map

| Directory | Purpose | Contents |
|-----------|---------|----------|
| [`design/`](design/) | Implementation tracking | `IMPLEMENTATION_STATUS.md`, `FORENSIC_AUDIT_2026-02-24.md` |
| [`adr/`](adr/) | Architecture Decision Records | ADR-001 through ADR-009 (CLAW, Registry, Redis, TimescaleDB, Price, Events, Deps-base, Naming, UI) |
| [`workflows/`](workflows/) | How-to guides | Add endpoint, strategy, broker; run backtest; go-live; troubleshoot; Telegram |
| [`user-guides/`](user-guides/) | End-user guides | Quick start |
| [`plans/`](plans/) | Active implementation plans | Current plans + forward-test runbook |
| [`archive/`](archive/) | Historical docs | All superseded design docs, progress logs, architecture flows, broker docs, .specs |

## Service Naming (Cavalry Edition)

| Codename | Role | Port |
|----------|------|------|
| **vault** | TimescaleDB (PostgreSQL 14) | 5432 |
| **pulse** | Redis 7.2+ | 6379 |
| **herald** | Kafka 3.6 (KRaft) | 9092 |
| **scout** | Market Data Feed | 8001, 50051 |
| **forge** | Backend API + OMS | 8000 |
| **brain** | Strategy Engine | 8002 |
| **rider** | Celery Worker | 9100 |
| **guru** | ML Worker | - |
| **scribe** | Projection Worker | 9101 |
| **sentinel** | Compliance Worker | 9102 |
| **arena** | Simulation | 8003 |
| **visor** | React Frontend | 3000 |
| **watchtower** | Prometheus | 9090 |
| **mirror** | Grafana | 3001 |
| **bugle** | AlertManager | 9094 |
| **messenger** | Telegram Bot | - |

Container names follow the pattern `chetak-<codename>` (e.g., `chetak-forge`).

## Start Here

1. **Root CLAUDE.md**: `../CLAUDE.md` -- Agent context, quick reference, all gotchas
2. **Technical Spec**: [`TECHNICAL_SPEC.md`](TECHNICAL_SPEC.md) -- Authoritative module reference (7 services + 11 packages)
3. **Data Flows**: [`DATA_FLOWS.md`](DATA_FLOWS.md) -- Redis keys, Kafka topics, gRPC, DB schema, flow traces
4. **System Principles**: [`SYSTEM_PRINCIPLES.md`](SYSTEM_PRINCIPLES.md) -- Defense-in-depth, signal pipeline, kill switch, QCLAW
5. **Quant Reference**: [`QUANT_FINANCE_REFERENCE.md`](QUANT_FINANCE_REFERENCE.md) -- Position sizing, risk math, Indian market constants
6. **Verification**: [`VERIFICATION_FRAMEWORK.md`](VERIFICATION_FRAMEWORK.md) -- Invariants, verification commands, checklists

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

## Broker Reference

Broker SDK gotchas, auth flows, and rate limits are documented in:
- Root `CLAUDE.md` -- Broker Adapters section (comprehensive)
- `services/feed-processor/CLAUDE.md` -- Fyers SDK internals, all 4 adapter field mappings
- Archived full documentation: `archive/broker-documentation-full/`

## Contributing to Docs

1. **Architecture changes** go in existing living docs (`TECHNICAL_SPEC.md`, `DATA_FLOWS.md`, `SYSTEM_PRINCIPLES.md`)
2. **New decisions** get an ADR in `adr/` using the `_TEMPLATE.md`
3. **Workflow guides** go in `workflows/`
4. **Never dump status files at `docs/` root** -- they belong in specific directories
5. **Never create new design docs** -- update existing living references instead
