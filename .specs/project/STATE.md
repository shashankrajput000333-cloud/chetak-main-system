# State

**Last Updated:** 2026-02-28
**Current Work:** M3 IN PROGRESS — Live trading hardening merged (5 tasks, 16 tests). Next: Docker verify + first real Fyers order

---

## Recent Decisions (Last 60 days)

### AD-001: Remove default strategy fallback (2026-02-23)

**Decision:** Engine starts with 0 strategies if DB is empty (was deploying hardcoded EMA crossover)
**Reason:** Fallback could place live orders with no user intent; `ema_crossover` type may not be registered
**Trade-off:** Must run bootstrap.sh or API to deploy strategies before engine does anything useful
**Impact:** `services/strategy-engine/src/main.py` — fallback block replaced with warning log

### AD-002: Kafka graceful degradation with retry (2026-02-23)

**Decision:** 3 retries with exponential backoff before disabling event sourcing; error-level log on failure
**Reason:** Silent `logger.warning` hid Kafka unavailability — OMS ran without audit trail
**Trade-off:** 6 extra seconds on startup if Kafka is truly down
**Impact:** `services/backend/src/main.py` — retry loop around KafkaProducerManager init

### AD-003: IdentityService conditional start (2026-02-23)

**Decision:** Skip IdentityService start when no refresher callbacks registered
**Reason:** Empty refresh loop burns CPU; no broker credentials configured yet
**Trade-off:** Must register refreshers before IdentityService auto-manages tokens
**Impact:** `services/strategy-engine/src/lifecycle/daily_orchestrator.py`

### AD-004: Defense-in-depth daily loss guard (2026-02-28)

**Decision:** OMS reads `engine:daily_pnl` from Redis as independent daily loss check; fail-open on missing data
**Reason:** Engine monitors P&L but if engine is down, OMS had no loss awareness — could accept unlimited orders
**Trade-off:** Fail-open means if engine hasn't started publishing yet, guard is inactive. 30s TTL means stale data auto-expires.
**Impact:** `services/backend/src/oms/guards/daily_loss_guard.py` (new), `gateway.py` guard chain, `tick_evaluation.py` publisher

### AD-005: Proactive token refresh via IdentityService (2026-02-28)

**Decision:** IdentityService.start() called in scout processor; async refreshers registered per broker in connection_manager
**Reason:** Tokens expired mid-session causing silent failures — auto-login only ran on WebSocket reconnect, not proactively
**Trade-off:** Adds 5-min background loop; refresher runs _load_credentials in executor (blocking TOTP auto-login)
**Impact:** `services/feed-processor/src/processing/processor.py`, `broker_adapters/connection_manager.py`

---

## Active Blockers

_None currently active._

---

## Lessons Learned

### L-001: Default fallback strategies are dangerous (2026-02-23)

**Context:** Code had `else: deploy default EMA crossover` on empty DB
**Problem:** In production, empty DB = fallback deploys live strategy with real symbols
**Solution:** Replace with warning log, require explicit strategy deployment
**Prevents:** Accidental live trading without user intent

### L-002: Version pins must be tested together (2026-02-23)

**Context:** `pandas==2.2.0` + `numpy>=2.0.0` in worker/simulation requirements
**Problem:** pandas 2.2.0 requires `numpy<2` — pip resolution fails in Docker build
**Solution:** Use range `pandas>=2.2.2,<3` (2.2.2+ supports numpy 2.x)
**Prevents:** Silent version drift between packages

### L-003: Prometheus multiproc needs early initialization (2026-02-23)

**Context:** Celery worker imported metrics module before setting `PROMETHEUS_MULTIPROC_DIR`
**Problem:** Counter/Gauge creation tries to open mmap files in nonexistent directory
**Solution:** Pre-create dir in Dockerfile + set env var; also reorder imports in celery_app.py
**Prevents:** Worker crash loops that look like "healthy" container restarts

### L-004: DB column names vs code model names diverge (2026-02-23)

**Context:** `PgUserRepository._to_record()` used `row["user_id"]` but table has `id` column
**Problem:** Login endpoint returns 500 with KeyError — completely blocks authentication
**Solution:** Map actual DB columns (`id`, `is_admin`, `pin_hash`) to model fields
**Prevents:** Silent API failures from schema/code drift

### L-005: init.sql must stay in sync with Alembic migrations (2026-02-23)

**Context:** Alembic migrations 002 + 003 defined 9 tables (trade_log, backtest_results, etc.) not present in `infrastructure/timescaledb/init.sql`
**Problem:** Docker creates tables from init.sql on first boot, not Alembic — 8 API endpoints returned 500 with `UndefinedTableError`
**Why missed in dev:** Two separate schema management paths existed (init.sql for Docker, Alembic for dev) with no process to keep them in sync. Unit tests mock the DB layer entirely — `PgTradeLogRepository` tests never touch a real table. Integration tests use a fixture DB that runs Alembic, not init.sql. So the split was invisible until Docker was the first environment to use init.sql as the sole schema source.
**Solution:** Copy all CREATE TABLE + CREATE INDEX statements from migrations into init.sql
**Prevents:** Endpoints that work in dev (where Alembic runs) but fail in Docker (where init.sql runs)
**Process fix:** Any new Alembic migration MUST also update init.sql — add to PR checklist

### L-006: Avoid singleton accessors not defined on the class (2026-02-23)

**Context:** `market_data.py` called `Database.instance()` but `Database` class has no such method
**Problem:** All 3 market-data endpoints returned 500 with `AttributeError`
**Why missed in dev:** `market_data.py` was written by a different author/phase than the DI convention in `api/deps.py`. No unit tests exist for the market-data endpoints — they were scaffolded but never tested. The import `from ....core.database import Database` passes static analysis (class exists), but `.instance()` is a runtime-only failure. Python doesn't flag missing methods at import time.
**Solution:** Use the established DI pattern (`Request` → `main_module.db` → `pool`) from `api/deps.py`
**Prevents:** Cargo-cult singleton patterns that bypass the actual DI convention
**Process fix:** All new endpoints must have at least one smoke test hitting the actual route

### L-007: Docker testing catches an entire class of bugs that unit tests cannot (2026-02-23)

**Context:** M1 Docker testing found 12 issues across 2 sessions (7 during Docker build/boot, 5 during API endpoint testing)
**Root cause categories:**
1. **Dual schema paths** (L-005): init.sql vs Alembic — unit tests mock DB, so missing tables are invisible
2. **Dead code paths** (L-006): Endpoints scaffolded but never called — no test, no dev usage, no static analysis catch
3. **Cross-package version matrices** (L-002): pandas+numpy, lucide-react+React — pip/npm resolve locally but fail in clean Docker build
4. **Process ordering** (L-003): Prometheus multiproc dir must exist before metric imports — works in dev (dir pre-exists), fails in fresh container
5. **Schema/code drift** (L-004): DB column `id` vs code `user_id` — unit tests mock the row, never hit real schema
6. **Protobuf gencode/runtime mismatch**: Stubs generated with protobuf 6.x on dev machine, Docker runtime has protobuf 5.x — works locally because same version, fails in Docker where versions diverge
7. **Python `{}` is dict not set**: `set[str] = {}` type-annotates a dict literal — mypy doesn't flag it, only crashes at runtime when `.update()` receives strings instead of tuples
**Lesson:** Unit tests validate logic; Docker tests validate integration. Every bug found in Docker was invisible to pytest because: (a) DB is mocked, (b) endpoints are never called, (c) imports succeed even when methods don't exist, (d) version resolution differs from clean install. A CI step that does `docker compose up` + `curl` every endpoint would catch all 12 of these automatically.
**Recommendation:** Add a `scripts/smoke-test-api.sh` that curls all GET endpoints and asserts HTTP 200. Run after `docker compose up` in CI.

### L-008: Windows worktree cleanup needs git worktree prune (2026-02-28)

**Context:** `git worktree remove .worktrees/m3-hardening` after M3 merge
**Problem:** "Permission denied" on Windows — file locks prevent directory removal
**Solution:** Use `git worktree prune` to clear stale references, then `git branch -d` to delete branch. Physical dir may need manual removal after IDE restarts.
**Prevents:** Blocked branch cleanup on Windows when using worktree-based workflows

---

## Preferences

**Model Guidance Shown:** 2026-02-23
