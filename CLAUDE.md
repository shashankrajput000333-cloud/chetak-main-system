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
| 11 | Telegram Bot | **messenger** | - | `services/telegram-bot/src/` |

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

# Tests — see "Test Count Baseline" table below for all 13 suites (1055 total)
# Example: cd services/backend && pytest tests/ -v

# Integration tests (requires Docker DB)
./scripts/run-integration-tests.ps1   # Windows
./scripts/run-integration-tests.sh    # Linux/macOS

# Docker full stack (project name: chetak)
cp .env.example .env                # First time only — then edit with your credentials
./scripts/build.sh                  # Build deps-base + all services
./scripts/build.sh --deps-only      # Only rebuild shared deps-base image
./scripts/build.sh --no-deps        # Only rebuild service images (deps-base unchanged)
docker compose -f infrastructure/docker/docker-compose.yml up -d

# First-run bootstrap (after docker compose up)
bash scripts/bootstrap.sh --password <admin_pw>   # Full setup
bash scripts/bootstrap.sh --skip-market-data       # Skip synthetic OHLCV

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
| `src/services/*.py` | Engine application services: tick eval, signals, fills, lifecycle, recovery |
| `src/signal_pipeline/*.py` | Indicator engine, signal aggregation (Q-Logic) |
| `packages/chetak-strategies/` | Shared strategy library (Q-Logic) |
| `packages/chetak-strategies/regime/` | Market regime detection (Q-Logic, pure math) |
| `packages/chetak-strategies/risk/` | Correlation risk monitor (Q-Logic, pure math) |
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
- **Guard chain** (`submit_order`): kill_switch → algo_id → idempotency → risk_layer3 → risk_pipeline → quantity > 0 → wash_trade → broker_rate_limit → margin_simulator (derivatives only) → broker routing. All guards return `OrderAck | None`.
- **RiskLayer3** (`oms/guards/risk_layer3.py`): Daily limit, max value (Decimal), duplicate/lot/circuit checks delegated to `chetak-risk-common` shared implementations. Wired into `submit_order` — do NOT remove.
- **Lifecycle from_state**: Always capture `prev_status = managed.status` BEFORE updating status, then pass correct `OrderStatus` to `lifecycle.transition()`.
- **BaseEvent auto-populate**: Passing `event_id=""` and `timestamp=0` is intentional — `BaseEvent.__post_init__` fills them with UUID + epoch ms.
- **Order state machine** (`order_lifecycle.py`): `PARTIAL → {FILLED, CANCELLED, REJECTED}`. The REJECTED transition covers broker-initiated rejections (margin call, credit limit) of partially-filled orders. Do NOT remove it.
- **RiskPipelineGuard** (`oms/guards/risk_pipeline_guard.py`): Adapter wrapping `chetak-risk-common` RiskPipeline. Excludes checks already in RiskLayer3 via `_DEFAULT_EXCLUDED` frozenset. Only `position_concentration` active by default.
- **KillSwitch callback** (`oms/guards/kill_switch.py`): `on_state_change: Callable[[KillSwitchState, str, str], None]` — injected by adapter layer for Redis pub/sub broadcast. Pure Logic, no infra imports.
- **RiskLayer3 daily_count**: Incremented by `gateway.submit_order()` AFTER all guards pass, not inside `RiskLayer3.check()`. This prevents inflating the count when downstream guards (risk_pipeline, wash_trade, etc.) reject the order.
- **KillSwitchSync** (`communication/kill_switch_sync.py`): Wired in engine `main.py` — subscribes to `killswitch:state` Redis channel. Filters by `source=oms` to prevent feedback loops. Must be shut down before engine shutdown.

## Module Reference Notes

- **BrokerRateLimiter** (`oms/guards/broker_rate_limiter.py`): Token-bucket per-broker rate limiter. Default limits loaded in `__init__`. Unknown brokers use fallback (5/s, 150/min). Wired after wash trade in guard chain.
- **FillQualityScorer** (`oms/monitoring/fill_quality.py`): Rolling window fill quality per broker+symbol. When fill_rate=0, slippage/latency scores are 0 (not 100). Wired in `fill_tracker.record_fill()`.
- **RegimeDetector** (`chetak_strategies/regime/detector.py`): Pure math (QCLAW Logic). Wired into `services/tick_evaluation.py:_evaluate_tick()` before strategy eval. Strategies can access `self._current_regime`. Reset daily in `_pre_market()`.
- **CorrelationRiskMonitor** (`chetak_strategies/risk/correlation_monitor.py`): Pure math (QCLAW Logic). Penalty multiplied into quantity in `services/signal_service.py:handle_signal()`. Correlation cache invalidated on every `update()`. Reset daily in `_pre_market()`.
- **PerformanceStore** (`strategy-engine/analytics/performance_store.py`): Redis DB 2. Keys: `perf:{strategy_id}:daily_returns` (list), `perf:{strategy_id}:{date}` (hash). 90-day TTL. Restore on boot in `main.py`, save at EOD/post-market.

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
- **`DuplicateOrderCheck`** (`chetak-risk-common`): Configurable key composition (`include_strategy_id`, `include_quantity`). Used by PreTradeValidator (engine) and RiskLayer3 (OMS). **`LotSizeCheck`**, **`CircuitLimitCheck`** also in shared package.

## Gotchas

### Docker & Infrastructure
- **CI requirements path**: `services/backend/requirements/base.txt` (not root-level `requirements.txt`)
- **nginx.conf hostnames**: `services/frontend/nginx.conf` has baked-in `proxy_pass` hostnames (e.g., `forge:8000`). Must rebuild visor image after any hostname change.
- **Monitoring configs**: 6 files in `monitoring/` contain Docker hostnames -- check all when renaming services.
- **Shared packages in requirements.txt**: Local shared packages (chetak-infra-common, chetak-config-common, etc.) must NOT be listed in service `requirements.txt` — they are pre-installed in `deps-base` `/install` prefix. Listing them causes Docker build failure (pip tries PyPI). Use `requirements-dev.txt` with `-e ../../packages/<name>` for local dev only.
- **Docker container names**: All containers are project-prefixed: `chetak-vault`, `chetak-pulse`, `chetak-herald`, etc. Never use bare names (`vault`) in skills or docs.
- **Confluent Kafka binary**: `confluentinc/cp-kafka` uses `kafka-topics` (no `.sh`). Apache/Bitnami images use `kafka-topics.sh`. Always use `kafka-topics` in scripts targeting `chetak-herald`.
- **Scribe depends on forge-init**: `worker-projection` (scribe) has `forge-init: condition: service_completed_successfully` in docker-compose. DB migrations must complete before projection consumer starts. Do not remove this dependency.

### Engine & Fill Processing
- **DailyOrchestrator phase order matters**: Phase handlers access engine internals directly. `_pre_market()` reloads strategies from DB (connects/disconnects its own `DatabaseReader`). `_post_market()` sets `_grpc_consumer = None` — subsequent phases must handle None consumer. `_eod()` records PnL BEFORE squareoff (position state changes after).
- **engine.py `_process_fills` resilience**: Fill processing block MUST be wrapped in try/except. An unhandled exception kills the asyncio task permanently — engine becomes deaf to all fills with no auto-restart.
- **Paper/live mode parity**: Paper mode fill paths in `order_publisher.py` must match live path behavior: `await put()` with timeout (not `put_nowait`), ERROR-level logging, and FILLS_BACKPRESSURE metric on queue full.
- **Load shedding drains to 10**: When tick queue exceeds 100, engine drains oldest ticks until 10 remain (keeps newest). Never revert to single-tick-drop — it processes stale data while discarding fresh.
- **PnL recording captures pre-fill state**: `_process_fills()` must read `before_qty`, `before_side`, `entry_price` BEFORE calling `pm.on_fill()`. After on_fill, position state has changed. Flipped positions (side change) must also be recorded.
- **EOD squareoff bypasses risk**: Orders tagged `eod_squareoff` skip `_pre_trade.validate()` in `publish_order()`. Adding new tags to the bypass list requires careful review.
- **Kill switch sync feedback loop**: Both OMS `KillSwitchSubscriber` and engine `KillSwitchSync._listen()` filter by `source` field — OMS ignores `source=oms`, engine ignores `source=engine`. Never remove these guards.
- **Position snapshot v2**: `engine:positions:snapshot` Redis key now has `"version": 2` with per-position entries. `_recover_positions()` handles v1 (metadata-only, logs warning) and v2 (full restore). Keep backward compat.
- **`publish_order()` return value**: `OrderPublisher.publish_order()` returns `bool`. ALL callers in engine.py (`_handle_signal`, `publish_order`) must check the return value — unchecked returns silently drop rate-limited/failed orders.
- **Engine tick loop ordering** (`_evaluate_tick`): regime detection → ML safety (drift/anomaly) → correlation update → strategy eval. New pre-strategy checks must be inserted respecting this order.
- **DailyOrchestrator lifecycle wiring**: New engine modules need: reset in `_pre_market()`, save/snapshot in `_eod()`, flush/persist in `_post_market()`. Currently wired: regime_detector, correlation_monitor, trade_journal, performance_store.
- **DailyOrchestrator pre_market isolation**: Each pre_market step is individually wrapped in try/except. One failure (e.g., DB reload) must NOT cascade to skip subsequent steps (e.g., instrument sync). New pre_market steps must follow this pattern.
- **PreTradeValidator attribute path**: Duplicate tracker is at `_pre_trade._dup_check._recent_keys` (DuplicateOrderCheck from chetak-risk-common), NOT `_pre_trade._recent_orders`. The old attribute name never existed — code referencing it crashes silently.
- **Strategy shared indicators**: All 8 builtin strategies MUST use `self._indicator_state or self._indicator_engine.on_tick(tick)`. Engine sets `strategy._indicator_state = shared_indicators` per tick — bypassing this wastes CPU recomputing 14+ indicators per strategy per symbol.
- **Tick evaluation error isolation**: Shared indicators, regime detector, correlation monitor, and ML safety (drift/anomaly) are each wrapped in their own try/except in `tick_evaluation.py`. Exit signal handling is also isolated per-signal. Never collapse these into a single try block.
- **Partial fill PnL**: `fill_processing.py` records PnL on full close, side flip, AND partial reduction. `close_qty = before_qty - after_qty` for partials. Never assume PnL only on position close.
- **Position snapshot completeness**: `position_reporter.py` serializes `last_price` and `daily_realized_pnl` per strategy. Both are critical for recovery: `last_price` drives `total_exposure` calculation, `daily_realized_pnl` drives daily loss limits. Missing fields → exposure=0 or loss limit bypassed after restart.

### OMS & Orders
- **RiskLayer3 duplicate detection**: 1-second TTL window. Tests submitting identical orders (same strategy/symbol/side/qty) within 1s will be rejected. Use distinct orders in tests.
- **Decimal throughout**: `OrderFill.fill_price`, `OrderFill.fees`, `OrderRequest.price/stop_loss/target`, `SlippageRecord` prices, and `Position.avg_entry_price` are all `Decimal`. Use `Decimal(str(value))` when converting from float inputs. `PositionSnapshot` fields remain `float` (serialization DTO, not used for calculations). Redis serialization boundary: `str(decimal_value)` out, `Decimal(str(data["field"]))` in.
- **LEGACY_MANUAL algo_id sync**: Both `redis_order_subscriber.py` (OMS) and `engine.py:_stamp_algo_id()` use `"LEGACY_MANUAL"` as fallback algo_id. Keep these in sync — mismatch breaks SEBI audit trail.
- **PreTradeValidator check ordering**: Checks run cheapest → most expensive. `_check_quantity()` (O(1), no state) must be first. Never add expensive checks (e.g., DB lookups) before cheap validation.
- **CQRS status authority**: `docs/TECHNICAL_SPEC.md` and `docs/DATA_FLOWS.md` are authoritative for integration status. CQRS read side is **BUILT, NOT LIVE** — projection consumer is wired but not actively reading from live topics. Do not upgrade status without verifying actual Kafka consumer group activity.
- **MarginSimulator lazy import**: `LocalOMSGateway.__init__` wraps `MarginSimulator` import in try/except — gracefully degrades if scipy/numpy are missing. Never make it an eager top-level import.
- **Wash trade guard uses OrderStatus enum**: Compare with `OrderStatus.FILLED`, not string `"FILLED"`. OrderStatus values are lowercase (`"filled"`, `"cancelled"`, `"rejected"`), and `"CANCELED"` (single-L) does not exist.
- **OrderSide enum comparison**: Always compare `side == OrderSide.SELL`, NEVER `side.value == "SELL"` (values are lowercase `"sell"`, `"buy"`). The uppercase comparison silently evaluates to False — sell positions show as 0 qty.
- **Derivative detection**: Use `symbol.endswith("CE")` or `symbol.endswith("PE")`, NOT `"CE" in symbol` — the latter matches equities like "ICEMEN", "IPCEPT", etc.
- **asyncpg DSN format**: `asyncpg.create_pool()` and `asyncpg.connect()` only accept `postgresql://` scheme, NOT `postgresql+asyncpg://` (SQLAlchemy dialect). Always strip: `dsn = url.replace("postgresql+asyncpg://", "postgresql://")`.
- **Worker Kafka message keys**: Feed dispatcher sends compact keys `"t"` (timestamp), `"q"` (sequence), `"b"` (broker). Historical writer and other Kafka consumers must use these, NOT `"ts"`, `"seq"`, `"broker"`.

### Code & Types
- **Python 3.12 UnionType**: `get_type_hints()` with `X | None` returns `types.UnionType`, not `typing.Union`. Handle both in type-checking tests.
- **IndicatorEngine location**: `services/strategy-engine/src/signal_pipeline/indicator_engine.py` is a re-export. Actual implementation is `packages/chetak-strategies/src/chetak_strategies/indicators/engine.py` — edit the package, not the re-export.
- **NormalizedTick field**: Use `tick.price` not `tick.ltp` -- the field was renamed during the model consolidation.
- **Signal.confidence clamped**: `Signal.__init__` clamps to [0, 1]. Strategies cannot set confidence > 1.0 or < 0.0.
- **conftest.py loads everything**: `tests/conftest.py` imports `src.main` which triggers all OMS module imports. New test files in `tests/` inherit this.
- **Prometheus metrics**: `oms/metrics.py` re-exports from `business_metrics.py`. Never create duplicate metric names. Always grep actual metric strings from `services/*/src/metrics.py` and `oms/monitoring/business_metrics.py` before writing docs or Grafana dashboards. Prefixes: `oms_`, `engine_`, `feed_`, `worker_`.
- **Service file counts drift**: Service READMEs have file/module counts that silently become stale. When auditing docs, always verify counts with `find` / `Glob` rather than trusting documented numbers.
- **Lazy imports for optional deps**: `scipy` (iv_surface), `py_vollib_vectorized` (options.greeks) are optional. Their `__init__.py` modules MUST use `__getattr__` lazy-load pattern — never eager `from .module import Class`. Eager imports cascade through `conftest.py` and destroy entire test suites.
- **chetak_models module names**: Module is `chetak_models.order` (singular), NOT `chetak_models.orders` (plural). Also `chetak_models.enums`, `chetak_models.tick`, `chetak_models.kill_switch`.

### Kafka & Redis
- **Kafka topic names**: Hyphens (`order-events`) for EventBus, dots (`trading.events.orders`) for EventPublisher. See Kafka Topics Reference table below for full list.

### Database
- **Instruments table NULL unique constraint**: `UNIQUE (symbol, exchange, segment, expiry_date, strike_price, option_type)` includes nullable columns. PostgreSQL treats NULLs as distinct in UNIQUE, so `ON CONFLICT` won't match equity rows (where expiry/strike/option are NULL). Use `WHERE NOT EXISTS` pattern instead.

### Docs & History
- **Historical docs**: `docs/archive/` and `docs/progress/` are point-in-time records -- never update during renames.
- **gRPC codegen**: `generate_protos.py` post-processes `_pb2_grpc.py` for relative imports. Use `grpcio-tools>=1.68.0,<1.69`. Codegen deps are in `scripts/requirements-codegen.txt`, NOT runtime requirements.

## Test Count Baseline (2026-02-22)

| Suite | Expected | Command |
|-------|----------|---------|
| Backend (forge) | 202 | `cd services/backend && pytest tests/ -v` |
| Strategy Engine (brain) | 300 | `cd services/strategy-engine && pytest tests/ -v` |
| Feed Processor (scout) | 42 | `cd services/feed-processor && pytest tests/ -v` |
| Simulation (arena) | 25 | `cd services/simulation && pytest tests/ -v` |
| Strategies | 92 | `cd packages/chetak-strategies && pytest tests/ -v` |
| Events | 7 | `cd packages/chetak-events && pytest tests/ -v` |
| Projections | 15 | `cd packages/chetak-projections && pytest tests/ -v` |
| Risk Common | 23 | `cd packages/chetak-risk-common && pytest tests/ -v` |
| Models | 5 | `cd packages/chetak-models && pytest tests/ -v` |
| Config Common | 51 | `cd packages/chetak-config-common && pytest tests/ -v` |
| Infra Common | 17 | `cd packages/chetak-infra-common && pytest tests/ -v` |
| Analytics Common | 53 | `cd packages/chetak-analytics-common && pytest tests/ -v` |
| Frontend (visor) | 223 | `cd services/frontend && npm test` |
| **Total** | **1055** | |

## Redis Pub/Sub Channels

| Channel | Used By | Purpose |
|---------|---------|---------|
| `orders:new` | Strategy Engine → OMS | New order submissions |
| `orders:ack` | OMS → Strategy Engine | Order acknowledgements/rejections |
| `orders:fill` | OMS → Strategy Engine | Fill notifications |
| `orders:cancel` | Strategy Engine → OMS | Cancel requests (EOD) |
| `killswitch:state` | OMS ↔ Engine (bidirectional) | Kill switch sync — each side ignores own events |
| `orders:updates` | Broker webhooks → OMS Gateway | Tier 1 & 2 real-time order status updates |
| `instruments:updated` | InstrumentSyncer → SymbolMapper | Hot-swap instrument cache after daily sync |
| `config:strategy_updated` | Backend API → Strategy Engine | Live strategy param hot-reload with bounds validation |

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
| `/platform-audit` skill | `.claude/skills/platform-audit/SKILL.md` | 8-phase comprehensive audit (run weekly or after major changes) |
| `platform-auditor` agent | `.claude/agents/platform-auditor.md` | Subagent for running the audit autonomously |
| `continuous-hardening` agent | `.claude/agents/continuous-hardening.md` | Lightweight checks during everyday dev |

**Audit phases**: Docs vs Code sync, Architecture review (quant/HFT), Agent/config validation, QCLAW layering, Implementation depth, Test coverage, Context/memory sync, Report & remediate.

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
| First-run setup | `scripts/bootstrap.sh` — seeds admin password, 8 strategies, 8 instruments, market data, Redis mappings |
| Modify daily lifecycle | `lifecycle/daily_orchestrator.py` (brain) — phases call engine internals; `_kafka_producer` set by `main.py` |
| Modify kill switch | `oms/guards/kill_switch.py` (Logic) + `oms/adapters/kill_switch_sync.py` (OMS broadcast/subscribe) + `communication/kill_switch_sync.py` (engine sync) + `chetak_models/kill_switch.py` (shared model) |
| Add options strategy | `packages/chetak-strategies/options.py` (base) + `builtin/` + `@register_strategy` |
| Modify symbol mapping | `oms/symbols/mapper.py` (forge) + `infra-common/instrument_sync.py` + Redis DB 3 `instruments:*` keys |
| Modify margin check | `oms/risk/margin_simulator.py` (forge) — shadow portfolio Greeks; called in `gateway.py:submit_order()` |
| Modify engine logic | `services/` dir: `tick_evaluation.py` (tick loop, regime, ML safety), `signal_service.py` (signal→order, sizing, algo_id), `fill_processing.py` (fill loop, DLQ), `strategy_lifecycle.py` (deploy/undeploy), `position_recovery.py` (Redis snapshots). Engine facade: `engine.py` |

## Context Loading Priority

When starting work, read in this order:

1. This file (`CLAUDE.md`) - already loaded
2. `docs/TECHNICAL_SPEC.md` - authoritative module reference
3. `docs/DATA_FLOWS.md` - inter-service communication reference
4. `docs/design/IMPLEMENTATION_STATUS.md` - current status
5. Specific service's `README.md` - service-level context
6. `docs/AGENT_WORKFLOWS.md` - agent roles & workflows

