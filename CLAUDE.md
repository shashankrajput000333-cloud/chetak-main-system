# Chetak Trading Platform - Claude Code Agent Context

> **Purpose**: Master context file for Claude Code agents. Auto-loaded on session start.

## Tech Stack

Python 3.12+ (FastAPI, Celery, pytest, ruff) | TypeScript 5.x (React, Vite, vitest) | TimescaleDB + Redis + Kafka

**Agent Setup**: [View Setup Guide](docs/AGENT_SETUP.md) | [View Workflows](docs/AGENT_WORKFLOWS.md)

## Quick Reference

| Pod | Service | Codename | Port | Key Files |
|-----|---------|----------|------|-----------|
| 1 | TimescaleDB | **vault** | 5432 | _(stock image)_ |
| 2 | Redis | **pulse** | 6379 | _(stock image)_ |
| 3 | Kafka | **herald** | 9092 | _(stock image)_ |
| 4 | Feed Processor | **scout** | 8001 | `services/feed-processor/src/` |
| 5 | Backend/OMS | **forge** | 8000 | `services/backend/src/` |
| 6 | Strategy Engine | **brain** | 8002 | `services/strategy-engine/src/` |
| 7a | Worker/Celery | **rider** | 9100 | `services/worker/src/` |
| 7b | Worker ML | **guru** | - | `services/worker/src/` |
| 7c | Projection | **scribe** | 9101 | `services/worker/src/` |
| 7d | Compliance | **sentinel** | 9102 | `services/worker/src/` |
| 8 | Simulation | **arena** | 8003 | `services/simulation/src/` |
| 9 | Frontend | **visor** | 3000 | `services/frontend/src/` |
| 10 | Monitoring | **watchtower/mirror/bugle** | 9090/3001/9094 | `monitoring/` |

## Architecture: QCLAW (Quantitative CLAW)

Every service follows **QCLAW** (Quantitative Command-Logic-Adapter-Worker):

```
Q-Command  → Market Interface (API endpoints, gRPC handlers, FIX gateway)
Q-Logic    → Alpha Generation & Risk (Pure functions, Algo ID validation)
Q-Adapter  → Connectivity (EventPublisher, Redis, TimescaleDB)
Q-Worker   → Projections & Compliance (EventConsumer, OTRCalculator)
```

**Critical Rule**: Q-Logic layer must have ZERO imports from `asyncpg`, `redis`, `aiokafka`, `grpc`, `httpx`, or broker SDKs.

**QCLAW Implementation Details**:
- **Event Sourcing**: Source of Truth is Kafka (`chetak-events`). DB is a projection.
- **CQRS**: Writes -> Kafka. Reads -> Redis/TimescaleDB Projections (`chetak-projections`).
- **SEBI Compliance**: `algo_id` mandatory on all orders. OTR < 50 monitored by worker.
- **Low Latency**: `orjson` serialization, `lz4` compression, batched producers.

## Extension Points (Registry Pattern)

Add new capabilities without modifying core code:

```python
@register_strategy("name")      # New trading strategy
@register_indicator("name")     # New technical indicator
@register_execution_adapter("name")  # New broker
@register_risk_check            # New risk check
@register_order_type("name")    # New order type
@register_channel("name")       # New notification channel
```

## Key Commands

```bash
# Backend
cd services/backend && uvicorn src.main:app --reload --port 8000

# Frontend
cd services/frontend && npm run dev

# Tests (backend)
cd services/backend && pytest tests/ -v --ignore=tests/integration

# Tests (strategy engine)
cd services/strategy-engine && pytest tests/ -v

# Tests (simulation)
cd services/simulation && pytest tests/ -v

# Tests (feed processor)
cd services/feed-processor && pytest tests/ -v

# Tests (shared packages)
cd packages/chetak-infra-common && pytest tests/ -v
cd packages/chetak-config-common && pytest tests/ -v
cd packages/chetak-strategies && pytest tests/ -v
cd packages/chetak-events && pytest tests/ -v
cd packages/chetak-risk-common && pytest tests/ -v
cd packages/chetak-projections && pytest tests/ -v
cd packages/chetak-models && pytest tests/ -v
cd packages/chetak-analytics-common && pytest tests/ -v

# Tests (frontend)
cd services/frontend && npm test

# Integration tests (requires Docker DB)
./scripts/run-integration-tests.ps1   # Windows
./scripts/run-integration-tests.sh    # Linux/macOS

# Docker full stack (project name: chetak)
./scripts/build.sh                  # Build deps-base + all services
./scripts/build.sh --deps-only      # Only rebuild shared deps-base image
./scripts/build.sh --no-deps        # Only rebuild service images (deps-base unchanged)
docker compose -f infrastructure/docker/docker-compose.yml up -d

# Lint
ruff check services/ packages/
mypy services/backend/src/
```

## File Patterns

| Pattern | Description |
|---------|-------------|
| `src/api/v1/endpoints/*.py` | API routes (Q-Command layer) |
| `src/oms/**/*.py` | Order Management System (Q-Logic layer) |
| `src/repositories/*.py` | Database access (Q-Adapter layer) |
| `src/tasks/*.py` | Celery tasks (Q-Worker layer) |
| `src/communication/*.py` | Strategy engine Redis/gRPC (Q-Adapter) |
| `src/signal_pipeline/*.py` | Indicator engine, signal aggregation (Q-Logic) |
| `packages/chetak-strategies/` | Shared strategy library (Q-Logic) |
| `tests/test_*.py` | Unit tests (Q-Logic layer) |
| `tests/integration/` | Integration tests (Q-Adapter + DB layer) |

## Code Standards

- Python 3.12+, `from __future__ import annotations` in every file
- Type hints on ALL function signatures
- Pydantic v2 for API request/response schemas; `@dataclass(frozen=True, slots=True)` for shared models (`chetak-models`)
- Async-first: all I/O must be `async def`
- Max 15 lines of business logic per API handler
- Max 300 lines per file

## OMS Code Patterns (Established)

- **DI factories** (`deps.py`): Return ABC types, lazy-import Pg* inside function body
- **OrderAckFactory** (`oms/models.py`): Use `.accepted()/.rejected()/.cancelled()/.duplicate()` -- never inline `OrderAck(...)`
- **json_col** (`repositories/mapper.py`): Use `json_col(row, "field")` -- never inline `json.loads(row["x"]) if isinstance(...)`
- **Protocols** (`order_lifecycle.py`): Use `DBPool`, `EventBus`, `PubSubChannel` -- never `Any` for infra deps
- **Guard methods**: Kill-switch/algo/idempotency checks are private methods, not inline in `submit_order`
- **Guard chain** (`submit_order`): kill_switch → algo_id → idempotency → risk_layer3 → risk_pipeline → broker routing. All guards return `OrderAck | None`.
- **RiskLayer3** (`oms/guards/risk_layer3.py`): Daily limit, max value (Decimal), duplicate TTL, lot size, circuit limit. Wired into `submit_order` — do NOT remove.
- **Lifecycle from_state**: Always capture `prev_status = managed.status` BEFORE updating status, then pass correct `OrderState` to `lifecycle.transition()`.
- **BaseEvent auto-populate**: Passing `event_id=""` and `timestamp=0` is intentional — `BaseEvent.__post_init__` fills them with UUID + epoch ms.
- **RiskPipelineGuard** (`oms/guards/risk_pipeline_guard.py`): Adapter wrapping `chetak-risk-common` RiskPipeline. Excludes checks already in RiskLayer3 via `_DEFAULT_EXCLUDED` frozenset. Only `position_concentration` active by default.
- **KillSwitch callback** (`oms/guards/kill_switch.py`): `on_state_change: Callable[[KillSwitchState, str, str], None]` — injected by adapter layer for Redis pub/sub broadcast. Pure Logic, no infra imports.

## Strategy Engine DI Pattern

Strategies declare dependencies via `required_deps` class attribute. Engine injects from `_dep_registry`:

```python
class MyStrategy(BaseStrategy):
    required_deps = ("model_server", "fundamental_provider")
    def __init__(self, model_server=None, fundamental_provider=None): ...
```

Available DI deps: `model_server` (ML inference), `fundamental_provider` (company financials via backend API).

## Shared Infrastructure Patterns

- **`RedisManager`** (`chetak-infra-common`): Multi-DB lazy connections. Use `await manager.get(db)` not raw `aioredis.from_url()`
- **`KafkaProducerManager`** (`chetak-infra-common`): `publish()` (durable) or `fire_and_forget()` (low-latency ticks)
- **`@async_retry()`** (`chetak-config-common`): Decorator for retryable async ops. Never hand-roll retry loops.
- **`Registry[T]`** (`chetak-config-common`): Generic registry. Use for all dict-based registries.
- **`fill_math`** (`chetak-analytics-common`): `realized_pnl()`, `unrealized_pnl()`, `update_avg_price()`, `slippage_bps()`, `weighted_avg_price()`. Used by `position_manager.py` (brain) and `fill_tracker.py` (forge). Never hand-roll PnL/avg price math.

## Gotchas

- **Prometheus metrics**: `oms/metrics.py` re-exports from `business_metrics.py`. Never create duplicate metric names.
- **conftest.py loads everything**: `tests/conftest.py` imports `src.main` which triggers all OMS module imports. New test files in `tests/` inherit this.
- **Python 3.12 UnionType**: `get_type_hints()` with `X | None` returns `types.UnionType`, not `typing.Union`. Handle both in type-checking tests.
- **CI requirements path**: `services/backend/requirements/base.txt` (not root-level `requirements.txt`)
- **nginx.conf hostnames**: `services/frontend/nginx.conf` has baked-in `proxy_pass` hostnames (e.g., `forge:8000`). Must rebuild visor image after any hostname change.
- **Monitoring configs**: 6 files in `monitoring/` contain Docker hostnames -- check all when renaming services.
- **Shared packages in requirements.txt**: Local shared packages (chetak-infra-common, chetak-config-common, etc.) must NOT be listed in service `requirements.txt` — they are pre-installed in `deps-base` `/install` prefix. Listing them causes Docker build failure (pip tries PyPI). Use `requirements-dev.txt` with `-e ../../packages/<name>` for local dev only.
- **Historical docs**: `docs/archive/` and `docs/progress/` are point-in-time records -- never update during renames.
- **gRPC codegen**: `generate_protos.py` post-processes `_pb2_grpc.py` for relative imports. Use `grpcio-tools>=1.68.0,<1.69`. Codegen deps are in `scripts/requirements-codegen.txt`, NOT runtime requirements.
- **NormalizedTick field**: Use `tick.price` not `tick.ltp` -- the field was renamed during the model consolidation.
- **Kafka topic names**: `order-events` (hyphen) is the EventBus topic, `trading.events.orders` (dots) is the EventPublisher topic. Both must exist in herald-init. Topic `audit-events` is used by `core/audit.py`.
- **Docker container names**: All containers are project-prefixed: `chetak-vault`, `chetak-pulse`, `chetak-herald`, etc. Never use bare names (`vault`) in skills or docs.
- **RiskLayer3 duplicate detection**: 1-second TTL window. Tests submitting identical orders (same strategy/symbol/side/qty) within 1s will be rejected. Use distinct orders in tests.
- **Decimal throughout**: `OrderFill.fill_price`, `OrderFill.fees`, `OrderRequest.price/stop_loss/target`, `SlippageRecord` prices, and `Position.avg_entry_price` are all `Decimal`. Use `Decimal(str(value))` when converting from float inputs. `PositionSnapshot` fields remain `float` (serialization DTO, not used for calculations). Redis serialization boundary: `str(decimal_value)` out, `Decimal(str(data["field"]))` in.
- **engine.py `_process_fills` resilience**: Fill processing block MUST be wrapped in try/except. An unhandled exception kills the asyncio task permanently — engine becomes deaf to all fills with no auto-restart.
- **Paper/live mode parity**: Paper mode fill paths in `order_publisher.py` must match live path behavior: `await put()` with timeout (not `put_nowait`), ERROR-level logging, and FILLS_BACKPRESSURE metric on queue full.
- **Confluent Kafka binary**: `confluentinc/cp-kafka` uses `kafka-topics` (no `.sh`). Apache/Bitnami images use `kafka-topics.sh`. Always use `kafka-topics` in scripts targeting `chetak-herald`.
- **CQRS status authority**: `docs/TECHNICAL_SPEC.md` and `docs/DATA_FLOWS.md` are authoritative for integration status. CQRS read side is **BUILT, NOT LIVE** — projection consumer is wired but not actively reading from live topics. Do not upgrade status without verifying actual Kafka consumer group activity.
- **Kill switch sync feedback loop**: Both OMS `KillSwitchSubscriber` and engine `KillSwitchSync._listen()` filter by `source` field — OMS ignores `source=oms`, engine ignores `source=engine`. Never remove these guards.
- **Position snapshot v2**: `engine:positions:snapshot` Redis key now has `"version": 2` with per-position entries. `_recover_positions()` handles v1 (metadata-only, logs warning) and v2 (full restore). Keep backward compat.
- **Scribe depends on forge-init**: `worker-projection` (scribe) has `forge-init: condition: service_completed_successfully` in docker-compose. DB migrations must complete before projection consumer starts. Do not remove this dependency.
- **Metric name verification**: Always grep actual metric strings from `services/*/src/metrics.py` and `oms/monitoring/business_metrics.py` before writing docs or Grafana dashboards. Metric names use specific prefixes: `oms_`, `engine_`, `feed_`, `worker_` — never guess from memory.
- **Service file counts drift**: Service READMEs have file/module counts that silently become stale. When auditing docs, always verify counts with `find` / `Glob` rather than trusting documented numbers.

## Test Count Baseline (2026-02-19)

| Suite | Expected | Command |
|-------|----------|---------|
| Backend (forge) | 170 | `cd services/backend && pytest tests/ -v --ignore=tests/integration` |
| Strategy Engine (brain) | 221 | `cd services/strategy-engine && pytest tests/ -v` |
| Feed Processor (scout) | 42 | `cd services/feed-processor && pytest tests/ -v` |
| Simulation (arena) | 25 | `cd services/simulation && pytest tests/ -v` |
| Strategies | 65 | `cd packages/chetak-strategies && pytest tests/ -v` |
| Events | 7 | `cd packages/chetak-events && pytest tests/ -v` |
| Projections | 15 | `cd packages/chetak-projections && pytest tests/ -v` |
| Risk Common | 6 | `cd packages/chetak-risk-common && pytest tests/ -v` |
| Models | 5 | `cd packages/chetak-models && pytest tests/ -v` |
| Config Common | 51 | `cd packages/chetak-config-common && pytest tests/ -v` |
| Infra Common | 17 | `cd packages/chetak-infra-common && pytest tests/ -v` |
| Analytics Common | 28 | `cd packages/chetak-analytics-common && pytest tests/ -v` |
| Frontend (visor) | 223 | `cd services/frontend && npm test` |
| **Total** | **875** | |

## Redis Pub/Sub Channels

| Channel | Used By | Purpose |
|---------|---------|---------|
| `orders:new` | Strategy Engine → OMS | New order submissions |
| `orders:ack` | OMS → Strategy Engine | Order acknowledgements/rejections |
| `orders:fill` | OMS → Strategy Engine | Fill notifications |
| `orders:cancel` | Strategy Engine → OMS | Cancel requests (EOD) |
| `killswitch:state` | OMS ↔ Engine (bidirectional) | Kill switch sync — each side ignores own events |

## Redis DB Allocation

| DB | Purpose |
|----|---------|
| 0 | Celery/Worker |
| 1 | Feed/Ticks |
| 2 | Sessions/Engine |
| 3 | Cache/Sim |
| 4 | ML |
| 5 | OMS |

## Agent Skills

Skills are auto-discovered by Claude Code. Use `/help` to see available skills in the current session.

### Audit & Hardening Workflow

| Asset | Path | Purpose |
|-------|------|---------|
| `/platform-audit` skill | `.claude/skills/platform-audit/SKILL.md` | 7-phase comprehensive audit (run weekly or after major changes) |
| `platform-auditor` agent | `.claude/agents/platform-auditor.md` | Subagent for running the audit autonomously |
| `continuous-hardening` agent | `.claude/agents/continuous-hardening.md` | Lightweight checks during everyday dev |

**Audit phases**: Docs vs Code sync, Architecture review (quant/HFT), Agent/config validation, QCLAW layering, Test coverage, Context/memory sync, Report & remediate.

### Review Agents

| Agent | Focus |
|-------|-------|
| `security-reviewer` | OWASP Top 10, SEBI compliance, QCLAW layering, secret scanning |
| `trading-systems-reviewer` | Order flow, risk checks, OTR, position sizing, strategy correctness |
| `performance-analyzer` | Tick pipeline latency, hot path blocking I/O, Redis/Kafka configs |
| `compliance-reviewer` | OTR calculator, audit log, kill switch, SEBI mandates |
| `database-reviewer` | SQL injection, missing indexes, N+1 patterns, TimescaleDB |
| `docker-reviewer` | deps-base compatibility, requirements.txt, container security |

### Hooks (Auto-Enforced)

| Hook | Trigger | Action |
|------|---------|--------|
| Sensitive file guard | PreToolUse Edit/Write | Blocks `.env`, credentials, secrets, keys |
| Lock file guard | PreToolUse Edit/Write | Blocks manual edits to lock files |
| QCLAW layering guard | PreToolUse Edit/Write | Blocks infra imports in Logic layer (oms/, strategies/) |
| Deleted file guard | PreToolUse Write | Blocks recreation of `eod_manager.py`, per-service `generated/` dirs |
| Ruff auto-fix | PostToolUse Edit/Write | Auto-runs `ruff check --fix` on edited `.py` files |

## Event Sourcing Status

> **IMPORTANT**: `chetak-events` is **INTEGRATED** into the live order path. `LocalOMSGateway` (gateway.py), `FillTracker` (fill_tracker.py), and `OrderLifecycle` (order_lifecycle.py) all publish events via fire-and-forget `EventPublisher` to Kafka. `chetak-projections` (the CQRS read side) is **BUILT, NOT LIVE** — `projection_worker.py` (scribe) is wired to consume from `trading.events.orders` + `trading.events.positions`, routes to OrderBookView/PositionView (Redis DB 5) and PnLView (TimescaleDB), with Prometheus metrics on :9101, but the consumer is not yet actively reading from live topics.

## Kafka Topics Reference

| Topic | Used By | Status |
|-------|---------|--------|
| `order-events` | OMS (OrderLifecycle, FillTracker via EventBus) | Active |
| `audit-events` | AuditLogger (core/audit.py) | Active |
| `market-data.ticks` | Feed processor | Active |
| `market-data.dlq` | Feed processor (dead letters) | Active |
| `strategy.signals` | Strategy engine (kafka_producer.py) | Active |
| `risk.events` | Strategy engine (kafka_producer.py) | Active |
| `trading.events.orders` | EventPublisher (gateway, fill_tracker, order_lifecycle) | Active (write); projection consumer wired, not yet active |
| `trading.events.positions` | EventPublisher (fill_tracker) | Active (write); projection consumer wired, not yet active |
| `trading.events.signals` | EventPublisher (chetak-events) | Active (provisioned; not yet consumed) |
| `trading.events.risk` | Compliance worker (sentinel) | Active |
| `trading.events.dlq` | Projection consumer DLQ | Active |

## Documentation Tracking

**IMPORTANT**: All changes must be documented. After completing work:

| Change Type | Update These Files |
|-------------|-------------------|
| Feature/Fix | `CHANGELOG.md`, `docs/design/IMPLEMENTATION_STATUS.md` |
| Architecture Decision | Create `docs/adr/ADR-NNN-title.md`, update CHANGELOG |
| Enhancement/Tuning | Create `docs/enhancements/ENH-NNN-title.md`, update CHANGELOG |
| Session Work | Create `docs/progress/YYYY-MM-DD-NN.md` |

Quick commands:
- ADR template: `docs/adr/_TEMPLATE.md`
- Enhancement template: `docs/enhancements/_TEMPLATE.md`

## Reference Documentation

| Document | Purpose |
|----------|---------|
| [`docs/TECHNICAL_SPEC.md`](docs/TECHNICAL_SPEC.md) | Authoritative module reference — all 7 services + 11 packages |
| [`docs/DATA_FLOWS.md`](docs/DATA_FLOWS.md) | Redis keys, Kafka topics, gRPC, DB schema, order/tick flow traces |
| `services/*/README.md` | Per-service agent landing pages (architecture, modules, patterns) |
| `docs/design/IMPLEMENTATION_STATUS.md` | Current implementation status |
| `docs/AGENT_WORKFLOWS.md` | Agent roles, workflows, debugging protocols |

**Note:** `docs/design/IMPLEMENTATION_BLUEPRINT.md` is **deprecated** — it contains stale `app/` paths and structures. Use `TECHNICAL_SPEC.md` instead.

## Common Workflow Quick Reference

| Task | Files to Check |
|------|---------------|
| Modify order flow | `order_publisher.py` (brain) → `redis_order_subscriber.py` (forge) → `order_lifecycle.py` → `fill_tracker.py` → back to `order_publisher.py` |
| Add API endpoint | `api/v1/endpoints/` + `api/v1/router.py` + `api/deps.py` + `repositories/base.py` + `repositories/postgres.py` |
| Add strategy | `packages/chetak-strategies/builtin/` + `@register_strategy` + `required_deps` for DI |
| Add broker | `oms/execution/adapters/` + `@register_execution_adapter` + `broker_adapters/` (scout) |
| Add risk check | `packages/chetak-risk-common/checks.py` + `@register_risk_check` |
| Add Celery task | `services/worker/src/tasks/` + beat schedule in `celery_app.py` |
| Modify tick pipeline | `processor.py` → `dispatcher.py` → `grpc_service.py` (scout) |
| Modify kill switch | `oms/guards/kill_switch.py` (Logic) + `oms/adapters/kill_switch_sync.py` (OMS broadcast/subscribe) + `communication/kill_switch_sync.py` (engine sync) + `chetak_models/kill_switch.py` (shared model) |

## Context Loading Priority

When starting work, read in this order:

1. This file (`CLAUDE.md`) - already loaded
2. `docs/TECHNICAL_SPEC.md` - authoritative module reference
3. `docs/DATA_FLOWS.md` - inter-service communication reference
4. `docs/design/IMPLEMENTATION_STATUS.md` - current status
5. Specific service's `README.md` - service-level context
6. `docs/AGENT_WORKFLOWS.md` - agent roles & workflows

## Parallel Work Guidelines

When multiple agents work concurrently:

1. **File Locking**: One agent per file at a time
2. **Service Isolation**: Different agents can work on different pods
3. **Shared Packages**: Coordinate changes to `packages/` directory
4. **Test Before Commit**: Run tests in your pod before marking complete

