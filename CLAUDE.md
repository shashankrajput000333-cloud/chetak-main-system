# Chetak Trading Platform - Claude Code Agent Context

> **Purpose**: Master context file for Claude Code agents. Auto-loaded on session start.
> Service-specific context: `services/backend/CLAUDE.md` | `services/strategy-engine/CLAUDE.md` | `services/feed-processor/CLAUDE.md` | `services/frontend/CLAUDE.md` | `services/simulation/CLAUDE.md` | `services/worker/CLAUDE.md` | `services/telegram-bot/CLAUDE.md` | `infrastructure/CLAUDE.md`

## Tech Stack

Python 3.12+ (FastAPI, Celery, pytest, ruff) | TypeScript 5.x (React, Vite, vitest) | TimescaleDB + Redis + Kafka

**Agent Setup**: [View Setup Guide](docs/AGENT_SETUP.md) | [View Workflows](docs/AGENT_WORKFLOWS.md)

**VPS Server**: [Server Operations Record](infrastructure/vps/SERVER.md) — READ before ANY server change. IP: `160.250.205.59`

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
| 10 | Monitoring | **watchtower/mirror** | 9090/3001 | `monitoring/` |
| 10b | Flower (monitoring-full) | **flower** | 5555 | _(mher/flower:2.0)_ |
| 10c | Celery Exporter (monitoring-full) | **celery-exporter** | 9808 | _(danihodovic/celery-exporter)_ |
| 11 | Telegram Bot | **messenger** | - | `services/telegram-bot/src/` |
| 12 | Monitor | **hawkeye** | - | `services/monitor/src/` |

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
- **CQRS**: Writes -> Kafka. Reads -> Redis/TimescaleDB Projections (`chetak-projections`). Read side is **READY** — activate via `docker compose -f infrastructure/docker/docker-compose.yml up -d scribe`. First start replays all historical Kafka events (`auto_offset_reset="earliest"`).
- **SEBI Compliance**: `algo_id` mandatory on all orders. OTR < 50 monitored by worker.
- **Low Latency**: `orjson` serialization, `lz4` compression, batched producers.

## Extension Points (Registry Pattern)

```python
@register_strategy("name")      # New trading strategy
@register_indicator("name")     # New technical indicator
@register_execution_adapter("name")  # New broker
@register_risk_check            # New risk check
@register_order_type("name")    # New order type
@register_channel("name")       # New notification channel
```

## Environment Setup

**First-time setup:**
1. `cp .env.example .env` and fill in credentials
2. Required env vars for Docker: `POSTGRES_*`, `REDIS_URL`, `KAFKA_BOOTSTRAP_SERVERS`
3. Fyers broker vars (leave empty for paper mode): `FYERS_CLIENT_ID`, `FYERS_SECRET_KEY`, `FYERS_ACCESS_TOKEN`, `FYERS_FY_ID`, `FYERS_TOTP_KEY`, `FYERS_PIN`, `FYERS_APP_ID`
4. Monitoring: `GRAFANA_ADMIN_PASSWORD` (default: `change-me-local`)
5. `git config core.hooksPath .githooks` (enables pre-push CI gate — runs lint + all ~1,988 tests before every push)

**Required tools:** Python 3.12+, Node.js 20+, Docker + Docker Compose, `ruff`, `mypy`

## Key Commands

```bash
# Backend
cd services/backend && uvicorn src.main:app --reload --port 8000

# Frontend
cd services/frontend && npm run dev

# Tests — see "Test Count Baseline" table below for all 17 suites (2460 total)
# Example: cd services/backend && pytest tests/ -v

# Local CI (runs lint + QCLAW + all ~2460 tests)
bash scripts/ci-local.sh              # Full pipeline
bash scripts/ci-local.sh --lint-only  # Lint + QCLAW only
bash scripts/ci-local.sh --skip-frontend  # Python-only
make ci                               # Same via Makefile

# Integration tests (requires Docker DB)
./scripts/run-integration-tests.ps1   # Windows
./scripts/run-integration-tests.sh    # Linux/macOS

# Docker full stack (project name: chetak)
cp .env.example .env                # First time only — then edit with your credentials
./scripts/build.sh                  # Build deps-base + all services
./scripts/build.sh --deps-only      # Only rebuild shared deps-base image
./scripts/build.sh --no-deps        # Only rebuild service images (deps-base unchanged)
docker compose -f infrastructure/docker/docker-compose.yml up -d

# Docker verification (full lifecycle)
bash scripts/docker-verify.sh                  # Build + boot + verify + report
bash scripts/docker-verify.sh --skip-build     # Verify running stack
bash scripts/docker-verify.sh --teardown       # Verify then bring down
bash scripts/ci-local.sh --docker              # CI + Docker verification

# First-run bootstrap (after docker compose up)
bash scripts/bootstrap.sh --password <admin_pw>   # Full setup
bash scripts/bootstrap.sh --skip-market-data       # Skip synthetic OHLCV
# Default logins after bootstrap:
#   Chetak UI (localhost:3000): admin / <your --password>
#   Grafana (localhost:3001):   admin / change-me-local  (set via GRAFANA_ADMIN_PASSWORD in .env)

# API smoke test (after bootstrap -- curls GET endpoints, asserts HTTP 200)
bash scripts/smoke-test-api.sh                     # Uses admin123 default
bash scripts/smoke-test-api.sh --password <pw>     # Custom admin password

# Pre-live readiness check (after docker compose up + bootstrap)
bash scripts/pre-live-check.sh                     # Checks containers, endpoints, engine, Redis, DB, paper mode

# Strategy deployment (list/create/enable/disable via forge API)
bash scripts/deploy-strategy.sh --list                                     # List all strategies
bash scripts/deploy-strategy.sh --type ema_crossover --symbols "NSE:RELIANCE,NSE:TCS" --budget 50000
bash scripts/deploy-strategy.sh --enable <strategy_id>                     # Enable a strategy
bash scripts/deploy-strategy.sh --disable <strategy_id>                    # Disable a strategy

# Live trading (CAUTION: sends real orders)
docker compose -f infrastructure/docker/docker-compose.yml \
               -f infrastructure/docker/docker-compose.live.yml up -d brain

# Lint
ruff check services/ packages/
mypy services/backend/src/

# Doc lint (naming, paths, sprawl detection)
bash scripts/doc-lint.sh

# Contract tests (cross-service type boundary verification)
pytest tests/contract/ -v                          # All contract tests

# Doc auto-sync (generate CLAUDE.md tables from code)
bash scripts/sync-doc-values.sh                    # Update CLAUDE.md tables in-place
bash scripts/sync-doc-values.sh --check            # CI mode: exit 1 if stale
bash scripts/sync-doc-values.sh --counts-only      # Show test counts only

# Deferred work backlog scanner
bash scripts/deferred-backlog.sh                   # Print aged TODO/FIXME/DEFERRED items
bash scripts/deferred-backlog.sh --age 14          # Flag items >14 days old
bash scripts/deferred-backlog.sh --output FILE     # Save markdown report

# Archive deprecation header (idempotent)
bash scripts/archive-deprecation.sh                # Add headers to AI-generated archive docs
bash scripts/archive-deprecation.sh --verify       # Check only, don't modify
```

## File Patterns

| Pattern | Description |
|---------|-------------|
| `src/api/v1/endpoints/*.py` | API routes (Q-Command layer) |
| `src/oms/**/*.py` | Order Management System (Q-Logic layer) — services/ (SRP), guards/ (pipeline), execution/ |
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

## Implementation Discipline (Mandatory)

Every agent and session MUST follow these 8 rules. They are non-negotiable.

### Rule 1: Discovery Before Code
Before creating or modifying ANY file:
1. **Glob** for existing files matching what you're about to build (e.g., `**/Widget*.tsx`, `**/use*.ts`)
2. **Grep** for existing implementations of the same concept (e.g., `useWebSocket`, `PinChallenge`, `formatINR`)
3. **Read** the relevant registry/router/index file that would wire the new code (e.g., `widget-registry.ts`, `router.py`, `main.py`)
4. Document what you found BEFORE writing any new code

### Rule 2: Wire Everything You Build
After creating ANY new component, endpoint, hook, store, widget, task, or service:
1. Verify it is **imported** in the consuming file (router, registry, page, main.py, celery_app.py)
2. Verify it is **rendered/called** — an import without usage is dead code
3. **Grep for the export name** across the codebase — if only 1 result (the definition itself), it's unwired
4. **Run tests** — new code without exercising tests may be silently broken

### Rule 3: Validate After Implementation
After completing ANY implementation:
1. **Type-check**: `npx tsc --noEmit` (frontend) or `mypy` (backend)
2. **Lint**: `ruff check --config pyproject.toml` (Python) or `npm run lint` (frontend)
3. **Test**: Run relevant suite, verify pass count hasn't dropped
4. **Smoke-test**: Verify the component actually renders / endpoint actually responds
NEVER claim "done" without running verification commands and reporting output.

### Rule 4: Use Existing Components First
Before building ANY new element, check these inventories:
- **Frontend**: `components/ui/` (25+ shadcn), `components/trading/`, `components/forms/`, `components/charts/`, `hooks/`, `stores/`, `lib/formatters.ts`, `lib/api.ts`
- **Backend**: `chetak-models`, `chetak-config-common` (@async_retry, Registry), `chetak-infra-common` (RedisManager, KafkaProducerManager), `chetak-analytics-common` (fill_math), `chetak-risk-common`, `chetak-events`
If existing code does 80% of what you need, EXTEND it — don't rebuild.

### Rule 5: No Orphaned Code
Every file you create must have at least ONE consumer. Verify with grep — definition + at least one import = 2+ matches.

### Rule 6: Depth Over Speed — No Shortcuts
NEVER propose "quick fix", "simplified version", or "we can add this later". Every implementation must be researched, complete, comprehensive, and planned. Anti-patterns: hardcoding data ("for now"), skipping tests ("later"), proposing simplified versions, rewriting instead of extending.

### Rule 7: Anti-Amnesia — Read Before You Act
At the start of ANY implementation task: read `CLAUDE.md`, read relevant service `CLAUDE.md`, run `git log --oneline -20`, run `git diff --stat HEAD~5`, check memory. Prevents rebuilding what was already built in a prior session.

### Rule 8: Verify Before You Call — No API Guessing
When using ANY library API not verified in this session: check `node_modules/<pkg>/dist/*.d.ts`, or use Context7 MCP, or use Perplexity, or read source. NEVER assume API from memory. High-risk: react-grid-layout v1→v2, recharts v2→v3, lightweight-charts v4→v5, motion vs framer-motion, Tailwind v3→v4.

## Shared Infrastructure Patterns

- **`RedisManager`** (`chetak-infra-common`): Multi-DB lazy connections. Use `await manager.get(db)` not raw `aioredis.from_url()`
- **`KafkaProducerManager`** (`chetak-infra-common`): `publish()` (durable) or `fire_and_forget()` (low-latency ticks)
- **`@async_retry()`** (`chetak-config-common`): Decorator for retryable async ops. Never hand-roll retry loops.
- **`Registry[T]`** (`chetak-config-common`): Generic registry. Use for all dict-based registries.
- **`fill_math`** (`chetak-analytics-common`): `realized_pnl()`, `unrealized_pnl()`, `update_avg_price()`, `slippage_bps()`, `weighted_avg_price()`. Never hand-roll PnL/avg price math.
- **`DuplicateOrderCheck`** (`chetak-risk-common`): Configurable key composition. Used by PreTradeValidator (engine) and RiskLayer3 (OMS). **`LotSizeCheck`**, **`CircuitLimitCheck`** also in shared package.

## Gotchas

> Service-specific gotchas: see `services/backend/CLAUDE.md`, `services/strategy-engine/CLAUDE.md`, `services/feed-processor/CLAUDE.md`

### Docker & Infrastructure
- **Windows worktree cleanup**: `git worktree remove` fails with "Permission denied" on Windows (file locks). Use `git worktree prune` to clear stale references, then `git branch -d` to delete the branch. The physical directory may need manual removal after IDE restarts.
- **CI requirements path**: `services/backend/requirements/base.txt` (not root-level `requirements.txt`)
- **nginx.conf hostnames**: `services/frontend/nginx.conf` has baked-in `proxy_pass` hostnames (e.g., `forge:8000`). Must rebuild visor image after any hostname change.
- **Monitoring configs**: 5 files in `monitoring/` contain Docker hostnames -- check all when renaming services.
- **Shared packages in requirements.txt**: Local shared packages must NOT be listed in service `requirements.txt` — they are pre-installed in `deps-base` `/install` prefix. Use `requirements-dev.txt` with `-e ../../packages/<name>` for local dev only.
- **Docker container names**: All containers are project-prefixed: `chetak-vault`, `chetak-pulse`, etc. Never use bare names in skills or docs.
- **Confluent Kafka binary**: `confluentinc/cp-kafka` uses `kafka-topics` (no `.sh`). Always use `kafka-topics` in scripts targeting `chetak-herald`.
- **Scribe depends on forge-init**: `worker-projection` (scribe) has `forge-init: condition: service_completed_successfully`. Do not remove this dependency.
- **OTLP tracing disabled by default**: All `*_OTLP_ENDPOINT` env vars are blank in docker-compose.yml. `configure_tracing()` defaults to empty string (= disabled). Only enable via `--profile monitoring-full` or explicit env override. Do NOT hardcode `http://tracer:4317` in Python code.
- **Grafana alerting provisioning**: Env vars (`$VAR`) in `provisioning/alerting/` YAML files are expanded by `os.ExpandEnv` BEFORE YAML parsing. Numeric env var values (e.g., chat ID `0`) lose their quotes and become YAML integers → Grafana rejects with "cannot unmarshal number". Use non-numeric defaults: `${VAR:-not-configured}`. Rule group intervals must be multiples of 10s (Grafana scheduler tick).
- **Visor image staleness**: `chetak/visor:dev` is a snapshot — does NOT auto-update when frontend code changes. After modifying `services/frontend/`, rebuild: `docker compose -f infrastructure/docker/docker-compose.yml build visor && docker compose -f infrastructure/docker/docker-compose.yml up -d visor`.

### API Endpoints
- **Dormant endpoints (no data source)**: `GET /reports/margin` reads `margin_snapshot` table (no writer exists — always empty). `GET /market-data/fundamentals/{symbol}` reads `fundamental_data` table (ingestion script exists at `scripts/ingest_fundamentals.py` but is never scheduled — always 404). See `docs/API_CONTRACT.md` for `[DORMANT]` tags.
- **Unmounted endpoint modules**: `algo_management.py` and `queries.py` have route decorators but are NOT imported in `router.py` — dead code, unreachable.
- **Endpoint code ≠ endpoint wired**: Always verify BOTH that (1) the endpoint code reads from a data source AND (2) something actively writes to that data source. An endpoint that queries an empty table is functionally dead. See `docs/API_CONTRACT.md` reliability tags.

### Indicator & Strategy Pipeline
- **Indicator key contract**: Every strategy's `indicators.get("key")` must match keys produced by `IndicatorEngine`. Test: `test_indicator_key_contracts.py` (21 parameterized tests). New strategies MUST pass this test.
- **ATR uses Wilder's smoothing**: `_atr()` in `indicators/engine.py` uses SMA seed + exponential. NOT `np.mean()`. Verified against TradingView. Test: `test_atr_wilders.py`.
- **Shared IndicatorEngine warmup**: `warmup_all()` MUST pass `indicator_engine=engine._shared_indicators`. Without this, shared engine starts cold (20-min delay). Fixed in both `main.py` and `daily_orchestrator.py`.
- **AdaptiveSizer floor-of-1**: For accounts where `capital >= price` but half-Kelly computes qty=0, sizer returns 1. Prevents small accounts from being unable to trade.
- **`_stamp_algo_id` must propagate ALL fields**: When reconstructing frozen `OrderRequest`, include `product_type=order.product_type` and `metadata=order.metadata`. Missing fields revert to defaults (CNC→MIS = forced squareoff).
- **Kill switch fill fence shared**: `OrderReconciliationService._fill_service` wired in `gateway.configure()`. Both services share `_kill_switch_cancelling` flag. Without this, fills slip through during cancel sweep.
- **MetaLabeler regime**: `tick_evaluation.py` MetaLabeler call uses local `current_regime` variable, NOT `getattr(self, '_current_regime')` (TickEvaluationService has no such attribute).

### Code & Types
- **react-grid-layout v2 API**: Uses `ResponsiveGridLayout` + `useContainerWidth()` hook. NOT `WidthProvider(Responsive)` (v1 pattern). Check `node_modules/react-grid-layout/dist/index.d.ts` for actual exports.
- **Widget wiring is TWO steps**: (1) Register in `widget-registry.ts` with lazy import AND (2) add widget ID to at least one layout in `useLayoutPersist.ts`. Missing step 2 = registered but invisible. Use `code-completeness-verifier` agent to detect.
- **Python 3.12 UnionType**: `get_type_hints()` with `X | None` returns `types.UnionType`, not `typing.Union`. Handle both in type-checking tests.
- **Decimal/float boundary at runtime**: `Position.avg_entry_price` and `OrderFill.fill_price` are `Decimal`. Tick prices and config percentages are `float`. Python raises `TypeError` for `Decimal * float`. At computation boundaries (paper fills, exit checks, trailing stops), convert with `float(decimal_val)` or `Decimal(str(float_val))`. Unit tests don't catch this because they mock the tick→position pipeline.
- **`orders` table has NO `algo_id` column**: Store `algo_id` in the `metadata JSONB` column instead. The `fills` table also lacks `algo_id`. Always cross-check column names against `init.sql` before writing INSERTs.
- **Paper mode Redis gap**: `OrderPublisher.connect()` starts pub/sub + heartbeat (live mode only). Paper mode must call `connect_redis()` instead — otherwise `self._redis` is `None` and all stream writes (`fills:persist`) silently return.
- **NormalizedTick field**: Use `tick.price` not `tick.ltp` -- the field was renamed during model consolidation.
- **Signal.confidence clamped**: `Signal.__init__` clamps to [0, 1]. Strategies cannot set confidence > 1.0 or < 0.0.
- **detect_segment uses regex**: `endswith("CE")` falsely matches "RELIANCE". Use `margin_rates.detect_segment()` which requires `\d+(?:CE|PE)$` (digit before CE/PE).
- **OrderRequest.product_type**: Defaults to `ProductType.MIS`. Flows: engine publisher → Redis → OMS subscriber → broker adapter. All boundaries use `.get("product_type", "MIS")` fallback.
- **conftest.py loads everything**: `tests/conftest.py` imports `src.main` which triggers all OMS module imports.
- **TickEvaluationService Redis params**: `redis_manager` and `redis_db` are optional kwargs (default `None`/`2`). When constructing in tests, ALL 16+ required keyword args must be passed — use `MagicMock()` for deps you're not testing.
- **Prometheus metrics**: Never create duplicate metric names. Grep actual metric strings before writing docs or dashboards. Prefixes: `oms_`, `engine_`, `feed_`, `worker_`.
- **Lazy imports for optional deps**: `scipy`, `py_vollib_vectorized`, `tsfresh`, `pypfopt`, `QuantLib`, `transformers`, `newspaper4k` are optional. Use `__getattr__` lazy-load in `__init__.py` or import inside function bodies — never eager imports.
- **chetak_models module names**: `chetak_models.order` (singular), NOT `chetak_models.orders`. Also `.enums`, `.tick`, `.kill_switch`.
- **IndicatorEngine location**: `strategy-engine/src/signal_pipeline/indicator_engine.py` is a re-export. Edit `packages/chetak-strategies/src/chetak_strategies/indicators/engine.py` instead.

### Kafka & Redis
- **Kafka topic names**: Hyphens (`order-events`) for EventBus, dots (`trading.events.orders`) for EventPublisher. See Kafka Topics Reference below.

### Database
- **Instruments table NULL unique constraint**: PostgreSQL treats NULLs as distinct in UNIQUE. Use `WHERE NOT EXISTS` instead of `ON CONFLICT` for equity rows.
- **init.sql vs Alembic**: Docker uses `infrastructure/timescaledb/init.sql` on first boot. New Alembic migrations MUST also update init.sql. DB has 39 tables across `public`, `market_data`, `ml_features`, `analytics` schemas.
- **`exchange_calendars` not installed locally**: Worker `nse_holidays.py` uses lazy `_get_xnse()` singleton with fallback to hardcoded 2026 holidays. Tests work without the library. Only available inside Docker (in `requirements.txt`). Do NOT add to `requirements-dev.txt` — the fallback is intentional for local dev.
- **Strategies table JSONB mapping**: `strategies` table stores ALL config in `parameters` JSONB column + `is_active` boolean. There are NO separate `symbols`, `params`, `enabled`, `risk_budget`, or `max_position_size` columns. Code extracts via `params.pop("symbols", [])`. See `postgres.py:_to_record()`.
- **TIMESTAMPTZ columns**: `created_at` and `updated_at` in strategies/orders tables are `TIMESTAMPTZ DEFAULT NOW()`, not epoch integers. Never pass `int` for these — let DB default handle INSERT, use `NOW()` for UPDATE. Read via `_ts_to_epoch_ms()` converter.

### Broker Adapters
- **Broker auto-login**: Fyers + Upstox + Shoonya have headless TOTP auto-login. Zerodha requires browser OAuth only. See `services/feed-processor/CLAUDE.md` for details.
- **Upstox Cloudflare**: `upstox_auth.py` uses `curl_cffi` for TLS fingerprinting. Standard `requests` gets 403 from `service.upstox.com`.
- **Zerodha instrument cache**: `zerodha_adapter.py:_fetch_instruments()` fetches NSE + NFO (~52K instruments) on `connect()`. Required for `subscribe()` to work.
- **SHOONYA_USER_ID env var**: `ShoonyaCredentials.user_id` with `SHOONYA_` prefix → env var is `SHOONYA_USER_ID` (not `SHOONYA_USER`).
- **Fyers NIFTYBANK symbol**: Fyers uses `NSE:NIFTYBANK` (not `NSE:BANKNIFTY`). All seed scripts and strategy configs must use `NSE:NIFTYBANK`. Mismatch causes health monitor auto-halt (no ticks → 30s heartbeat timeout).
- **Fyers REST vs WebSocket auth**: WebSocket gets full `CLIENT_ID:ACCESS_TOKEN` token. REST `FyersModel` gets raw token only (SDK internally prepends `client_id:`). Pass wrong format → "Could not authenticate". REST also needs suffixed symbols (`-EQ`/`-INDEX`) and `date_format` matching range format: `0`=epoch seconds, `1`=YYYY-MM-DD strings. `cont_flag` must also be `int` not `str`. See `fyers_adapter.py`.
- **Gap recovery unreachable**: All 4 brokers set `sequence=0` → `if seq > 0` guard prevents gap detection. Code kept for forward compat.
- **Upstox protobuf fallback**: Raw wire-format decoder (`_decode_protobuf_raw`) activates when SDK stubs unavailable. Less accurate but prevents tick drops.

### Dependencies
- **pandas version**: Must use `pandas>=2.2.2` with `numpy>=2.0.0`. pandas 2.2.0 requires `numpy<2` — causes Docker build failure.
- **lucide-react version**: Must use `lucide-react>=0.400` with React 19.
- **Celery Prometheus multiproc**: `PROMETHEUS_MULTIPROC_DIR` must exist BEFORE any `prometheus_client` imports. Worker Dockerfile pre-creates it.
- **curl_cffi**: Required by `upstox_auth.py` for Cloudflare bypass. Bundles libcurl — no system deps needed.
- **redis version pin**: ALL shared packages (`chetak-infra-common`, `chetak-projections`) must pin `redis>=5.0,<6.0`. Celery 5.4's kombu calls `ConnectionPool.get_connection(command_name)` — API removed in redis 7.x. Unbounded `redis>=5.0` pulls 7.3 which crashes.
- **yfinance API version**: v1.2.0 changed column names `Open/High/Low/Close` → `open/high/low/close`. `yahoo_fetcher.py` uses `row.get("Open", row.get("open"))` for compat.

### VPS Deployment
- **Docker DNS in containers**: Fresh VPS Docker can't resolve `deb.debian.org`. Add `"dns": ["8.8.8.8", "8.8.4.4"]` to `/etc/docker/daemon.json`. Without this, all `apt-get` inside Dockerfiles hang forever.
- **Bcrypt hash shell escaping**: `$2b$12$...` hashes get destroyed by bash `$` interpolation. NEVER pass bcrypt through shell variables or `psql -c`. Use Python `asyncpg` inside the container instead.
- **CSF vs firewalld**: CWP servers have CSF pre-installed. CSF and firewalld CANNOT coexist. Use CSF only. Edit `/etc/csf/csf.conf` TCP_IN, then `csf -r`.
- **VPS server record**: `infrastructure/vps/SERVER.md` — READ before ANY server change.

### Audit Process
- **Cross-verify before flagging "missing"**: Search ALL services + packages with MULTIPLE keyword patterns before reporting a feature gap. Position reconciliation, corporate actions, stale order cleanup are ALL already built.
- **`postgres.py` is 1,002 lines**: God file with 14 repository ABCs in single implementation. Decomposition target (see ADR-012). Use `base.py` ABCs as the stable interface.
- **~460 `except Exception` blocks in services**: Most are intentional resilience (log properly). Order-path exceptions all use `logger.error/exception`. Zero bare `except:` or `except Exception: pass` in services (verified by contract tests).
- **CD pipeline incomplete**: `.github/workflows/cd.yml` has real structure (staging/prod jobs, canary, health checks) but docker pull/up steps are commented out. Not production-deployable yet.
- **MyPy not in CI**: Type checking is manual-only. `ci-local.sh` and GitHub Actions both lack MyPy step.

### Docs & History
- **Historical docs**: `docs/archive/` and `docs/progress/` are point-in-time records -- never update during renames.
- **gRPC codegen**: Use `grpcio-tools>=1.68.0,<1.69`. Codegen deps in `scripts/requirements-codegen.txt`, NOT runtime requirements.
- **Service file counts drift**: Service READMEs have file counts that silently become stale. Always verify with `Glob`.

## Test Count Baseline (2026-03-16)

| Suite | Expected | Command |
|-------|----------|---------|
| Backend (forge) | 498 | `cd services/backend && pytest tests/ -v` |
| Strategy Engine (brain) | 544 | `cd services/strategy-engine && pytest tests/ -v` |
| Feed Processor (scout) | 168 | `cd services/feed-processor && pytest tests/ -v` |
| Simulation (arena) | 106 | `cd services/simulation && pytest tests/ -v` |
| Strategies | 381 | `cd packages/chetak-strategies && pytest tests/ -v` |
| Events | 7 | `cd packages/chetak-events && pytest tests/ -v` |
| Projections | 15 | `cd packages/chetak-projections && pytest tests/ -v` |
| Risk Common | 34 | `cd packages/chetak-risk-common && pytest tests/ -v` |
| Models | 8 | `cd packages/chetak-models && pytest tests/ -v` |
| Config Common | 51 | `cd packages/chetak-config-common && pytest tests/ -v` |
| Infra Common | 17 | `cd packages/chetak-infra-common && pytest tests/ -v` |
| Analytics Common | 82 | `cd packages/chetak-analytics-common && pytest tests/ -v` |
| Features | 12 | `cd packages/chetak-features && pytest tests/ -v` |
| Broker Common | 7 | `cd packages/chetak-broker-common && pytest tests/ -v` |
| Worker (rider) | 319 | `cd services/worker && pytest tests/ -v` |
| Frontend (visor) | 673 | `cd services/frontend && npm test` |
| Contract Tests | 95 | `pytest tests/contract/ -v` |
| Monitor (hawkeye) | 46 | `cd services/monitor && pytest tests/ -v` |
| **Total** | **~3,200** | |

> **Note**: Worker has 1 pre-existing failure (`test_model_registry.py::TestLinearTrainer` — scikit-learn version compat, `multi_class` param removed). 17 tests skip without ML libs (tsfresh, xgboost, etc.). Analytics-common has 6 skips without pypfopt/QuantLib.

## Redis Pub/Sub Channels

| Channel | Used By | Purpose |
|---------|---------|---------|
| `orders:new` | Strategy Engine → OMS | New order submissions |
| `orders:ack` | OMS → Strategy Engine | Order acknowledgements/rejections |
| `orders:fill` | OMS → Strategy Engine | Fill notifications |
| `orders:cancel` | Strategy Engine → OMS | Cancel requests (EOD) |
| `orders:cancel_ack` | OMS → Strategy Engine | Cancel result ack (cancelled/failed counts) |
| `killswitch:state` | OMS ↔ Engine (bidirectional) | Kill switch sync — each side ignores own events |
| `orders:updates` | Broker webhooks → OMS Gateway | Tier 1 & 2 real-time order status updates |
| `instruments:updated` | InstrumentSyncer → SymbolMapper | Hot-swap instrument cache after daily sync |
| `config:strategy_updated` | Backend API → Strategy Engine | Live strategy param hot-reload with bounds validation |
| `identity:token_refreshed` | Scout → Forge (via IdentityService) | Broker token refresh notification — forge re-inits adapter on receive |
| `killswitch:strategy` | Forge API → Engine | Per-strategy halt/resume |
| `ticks:*` (pattern sub) | Forge tick-relay → Frontend WS | Relays ticks from Redis DB 1 to WebSocket symbol subscribers |
| `recon:corrections` | Worker → subscribers | OHLCV candle correction notifications from intra-day reconciliation |

## Redis DB Allocation

| DB | Purpose |
|----|---------|
| 0 | Celery/Worker |
| 1 | Feed/Ticks |
| 2 | Sessions/Engine (incl. `engine:daily_pnl` — 30s TTL, read by OMS DailyLossGuard) |
| 3 | Cache/Sim/Instruments/AutoPilot/Sentiment (incl. `sentiment:{symbol}` 2h TTL, `attribution:{date}`, `scanner:premarket:{date}`, `bhavcopy:{date}`, `platform:readiness:status` 24h TTL) |
| 4 | ML |
| 5 | OMS |

### Shared Broker Token Cache (IdentityService)
- Scout stores `BrokerSession` via `IdentityService.store_session()` after auto-login (Redis DB 2, key `identity:session:{broker}`)
- **Storage is Redis HASH (HSET), not STRING (SET)**: Must read with `HGETALL`, never `GET`. Fields: `broker`, `access_token`, `refresh_token`, `expires_at`, `metadata` (JSON string). `GET` on a HASH key returns `None` silently.
- Forge reads via `IdentityService.get_active_sessions()` at startup
- Forge subscribes to `identity:token_refreshed` pub/sub for live updates (no polling)
- `BrokerSession.metadata` carries broker-specific creds (app_id, api_key, etc.)
- Shoonya: `_session_token` extracted from `ret["susertoken"]` in `_login()`. Zerodha: requires manual OAuth first

## Kafka Topics Reference

| Topic | Used By | Status |
|-------|---------|--------|
| `order-events` | OMS (OrderLifecycle, FillTracker via EventBus) | Active |
| `audit-events` | AuditLogger (core/audit.py) | Active |
| `market-data.ticks` | Feed processor | Active |
| `market-data.dlq` | Feed processor (dead letters) | Active |
| `strategy.signals` | Strategy engine (kafka_producer.py) | Active |
| `risk.events` | Strategy engine (kafka_producer.py) | Active |
| `trading.events.orders` | EventPublisher (gateway, fill_tracker, order_lifecycle) | Active (write); projection consumer ready — activate scribe |
| `trading.events.positions` | EventPublisher (fill_tracker) | Active (write); projection consumer ready — activate scribe |
| `trading.events.signals` | EventPublisher (chetak-events) | Active (provisioned; not yet consumed) |
| `trading.events.risk` | Compliance worker (sentinel) | Active |
| `trading.events.dlq` | Projection consumer DLQ | Active |

## Agent Skills

Skills are auto-discovered by Claude Code. Use `/help` to see available skills in the current session.

### Audit & Hardening Workflow

| Asset | Path | Purpose |
|-------|------|---------|
| `/platform-audit` skill | `.claude/skills/platform-audit/SKILL.md` | 17-phase comprehensive audit across 5 tiers (run weekly or after major changes) |
| `platform-auditor` agent | `.claude/agents/platform-auditor.md` | Subagent for running the audit autonomously |
| `continuous-hardening` agent | `.claude/agents/continuous-hardening.md` | Lightweight checks during everyday dev |

### Review Agents

| Agent | Focus |
|-------|-------|
| `security-reviewer` | OWASP Top 10, SEBI compliance, QCLAW layering, secret scanning |
| `trading-systems-reviewer` | Order flow, risk checks, OTR, position sizing, strategy correctness |
| `performance-analyzer` | Tick pipeline latency, hot path blocking I/O, Redis/Kafka configs |
| `compliance-reviewer` | OTR calculator, audit log, kill switch, SEBI mandates |
| `database-reviewer` | SQL injection, missing indexes, N+1 patterns, TimescaleDB |
| `docker-reviewer` | deps-base compatibility, requirements.txt, container security |
| `frontend-implementer` | Hard-gate discovery, shadcn/existing-component-first, wiring checklist |
| `backend-implementer` | Hard-gate discovery, QCLAW compliance, shared-package reuse, wiring checklist |
| `code-completeness-verifier` | Post-implementation wiring audit, orphan detection, fake data detection |

### Hooks (Auto-Enforced)

| Hook | Trigger | Action |
|------|---------|--------|
| Sensitive file guard | PreToolUse Edit/Write | Blocks `.env`, credentials, secrets, keys |
| Lock file guard | PreToolUse Edit/Write | Blocks manual edits to lock files |
| QCLAW layering guard | PreToolUse Edit/Write | Blocks infra imports in Logic layer (oms/, strategies/) |
| Deleted file guard | PreToolUse Write | Blocks recreation of `eod_manager.py`, per-service `generated/` dirs |
| Doc sprawl guard | PreToolUse Write | Blocks new `.md` files in `docs/design/` — update existing docs instead |
| Ruff auto-fix | PostToolUse Edit/Write | Auto-runs `ruff check --fix` on edited `.py` files |

## Documentation Tracking

**IMPORTANT**: All changes must be documented. After completing work:

| Change Type | Update These Files |
|-------------|-------------------|
| Feature/Fix | `CHANGELOG.md`, `docs/design/IMPLEMENTATION_STATUS.md` |
| Architecture Decision | Create `docs/adr/ADR-NNN-title.md`, update CHANGELOG |
| Enhancement/Tuning | Create `docs/adr/ADR-NNN-title.md` (use ADR format), update CHANGELOG |

Quick commands:
- ADR template: `docs/adr/_TEMPLATE.md`

## Documentation Hygiene — NEVER Create Duplicate Docs

**UPDATE existing docs. Do NOT create new architecture/design documents.** The authoritative references are:
- `docs/TECHNICAL_SPEC.md` — module reference (update this for any structural change)
- `docs/DATA_FLOWS.md` — inter-service communication (update this for any wiring change)
- `docs/SYSTEM_PRINCIPLES.md` — defense-in-depth, signal pipeline, kill switch, QCLAW composition
- `docs/QUANT_FINANCE_REFERENCE.md` — sizing, risk math, PnL formulas, Indian market constants
- `docs/VERIFICATION_FRAMEWORK.md` — invariants, verification commands, checklists
- `services/*/CLAUDE.md` — per-service gotchas and patterns

Before creating any new `.md` file in `docs/design/`, verify:
1. No existing doc already covers the same topic (grep `docs/design/` for keywords)
2. The information can't be added to TECHNICAL_SPEC.md or DATA_FLOWS.md instead
3. The new doc has a clear owner and won't become stale

**Allowed new doc types**: ADRs (`docs/adr/`), enhancements (`docs/enhancements/`), progress logs (`docs/progress/`). These are append-only records, not living references.

## Documentation Sync Policy

### What MUST be updated after code changes

| Change Type | Update Required |
|-------------|----------------|
| New/modified Redis key or DB | Root `CLAUDE.md` Redis sections + `docs/DATA_FLOWS.md` Section 1-2 |
| New/modified Kafka topic | Root `CLAUDE.md` Kafka Topics Reference + `docs/DATA_FLOWS.md` Section 3 |
| New/modified gRPC method | `docs/DATA_FLOWS.md` Section 4 |
| New API endpoint | `docs/TECHNICAL_SPEC.md` endpoint table |
| New DB table/column | `docs/DATA_FLOWS.md` Section 6 + `infrastructure/timescaledb/init.sql` |
| Service port change | Root `CLAUDE.md` Quick Reference + `docs/README.md` naming table |
| New shared package | Root `CLAUDE.md` + create `packages/<name>/CLAUDE.md` |
| Architecture decision | New ADR in `docs/adr/` using template |
| Feature status change | `docs/design/IMPLEMENTATION_STATUS.md` |

### Service Naming Convention

All documentation MUST use cavalry codenames (ADR-008). Quick reference:
- Frontend = `visor` (NOT arena, NOT frontend)
- Simulation = `arena` (NOT frontend)
- Database = `vault` (NOT postgres, NOT timescaledb)
- Cache = `pulse` (NOT redis)
- Message bus = `herald` (NOT kafka)
- Full table: `docs/README.md` Service Naming section

## Reference Documentation

| Document | Purpose |
|----------|---------|
| [`docs/TECHNICAL_SPEC.md`](docs/TECHNICAL_SPEC.md) | Authoritative module reference — all 7 services + 11 packages |
| [`docs/DATA_FLOWS.md`](docs/DATA_FLOWS.md) | Redis keys, Kafka topics, gRPC, DB schema, order/tick flow traces |
| [`docs/SYSTEM_PRINCIPLES.md`](docs/SYSTEM_PRINCIPLES.md) | Defense-in-depth, signal pipeline, kill switch, lifecycle, QCLAW |
| [`docs/QUANT_FINANCE_REFERENCE.md`](docs/QUANT_FINANCE_REFERENCE.md) | Position sizing, risk math, PnL formulas, Indian market constants |
| [`docs/VERIFICATION_FRAMEWORK.md`](docs/VERIFICATION_FRAMEWORK.md) | Invariants, verification commands, checklists |
| [`docs/ARCHITECTURE_DIAGRAMS.md`](docs/ARCHITECTURE_DIAGRAMS.md) | 21 Mermaid diagrams — all platform flows end-to-end |
| `services/*/README.md` | Per-service agent landing pages (architecture, modules, patterns) |
| `services/*/CLAUDE.md` | Per-service gotchas, patterns, and module notes |
| `docs/design/IMPLEMENTATION_STATUS.md` | Current implementation status |
| `docs/AGENT_WORKFLOWS.md` | Agent roles, workflows, debugging protocols |

**Note:** `IMPLEMENTATION_BLUEPRINT.md` has been deleted (was deprecated). Use `docs/TECHNICAL_SPEC.md` as the authoritative module reference.

## Common Workflow Quick Reference

| Task | Files to Check |
|------|---------------|
| Modify order flow | `order_publisher.py` (brain) → `redis_order_subscriber.py` (forge) → `order_lifecycle.py` → `fill_tracker.py` → back to `order_publisher.py` |
| Modify fill persistence | `order_publisher.py:_persist_paper_fill` (brain) → Redis Stream `fills:persist` (DB 5) + `fill_processing.py:_persist_trade_log` → `trade_log:persist` (DB 2) → `tasks/fill_persistence.py` (rider) → DB tables |
| Add API endpoint | `api/v1/endpoints/` + `api/v1/router.py` + `api/deps.py` + `repositories/base.py` + `repositories/postgres.py` |
| Add strategy | `packages/chetak-strategies/builtin/` + `@register_strategy` + `required_deps` for DI + `regime_affinity` dict + `adjust_for_regime()` |
| Add broker | `oms/execution/adapters/` + `@register_execution_adapter` + `broker_adapters/` (scout) |
| Add risk check | `packages/chetak-risk-common/checks.py` + `@register_risk_check` |
| Add Celery task | `services/worker/src/tasks/` + beat schedule in `celery_app.py` |
| Modify tick pipeline | `processor.py` → `dispatcher.py` → `grpc_service.py` (scout) |
| First-run setup | `scripts/bootstrap.sh` — seeds admin password, 19 strategies, Nifty 200 instruments (202 from JSON), market data, Redis mappings |
| Modify daily lifecycle | `lifecycle/daily_orchestrator.py` (brain) — phases call engine internals; `_kafka_producer` set by `main.py` |
| Modify kill switch | `oms/guards/kill_switch.py` (Logic) + `oms/adapters/kill_switch_sync.py` (OMS) + `communication/kill_switch_sync.py` (engine) + `chetak_models/kill_switch.py` (shared) |
| Add options strategy | `packages/chetak-strategies/options/` (base in `__init__.py`) + new module in `options/` + `@register_strategy` |
| Modify symbol mapping | `oms/symbols/mapper.py` (forge) + `infra-common/instrument_sync.py` + Redis DB 3 `instruments:*` keys |
| Add arena proxy route | `api/v1/endpoints/backtest.py` (Pydantic model + route + `_arena_request()` forwarding) |
| Modify margin check | `oms/risk/margin_simulator.py` + `oms/risk/margin_rates.py` (forge) — FundsCache-injected, segment×product-type rates; covers ALL orders in `gateway.py:submit_order()` |
| Modify engine logic | `services/` dir: `tick_evaluation.py`, `signal_service.py`, `fill_processing.py`, `strategy_lifecycle.py`, `position_recovery.py`. Facade: `engine.py` |
| Add OMS guard | `oms/guards/` (new guard class) + `oms/guards/protocol.py` (add adapter + register in `_build_default_pipeline`) + `tests/test_<guard>.py` |
| Add durable event | Call `outbox_publisher.write(channel, payload)` from source + add `elif` branch in `main.py:_outbox_event_handler` |
| Add background task | Follow `_write_oms_heartbeat()` pattern: async function + `asyncio.create_task()` in lifespan + cancel in shutdown |
| Trigger ML cold-start | `POST /api/v1/autonomous/seed/ml` or guru auto-triggers `ensure_platform_ready` on boot (30s countdown) |

## Context Loading Priority

When starting work, read in this order:

1. This file (`CLAUDE.md`) - already loaded
2. `docs/TECHNICAL_SPEC.md` - authoritative module reference
3. `docs/DATA_FLOWS.md` - inter-service communication reference
4. `docs/design/IMPLEMENTATION_STATUS.md` - current status
5. Specific service's `CLAUDE.md` + `README.md` - service-level context
6. `docs/AGENT_WORKFLOWS.md` - agent roles & workflows
