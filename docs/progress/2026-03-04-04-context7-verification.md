# Platform Audit — Phase 17: Context7 Library Verification

> Generated 2026-03-04 as part of the 17-phase comprehensive platform audit.

## Summary

| Severity | Count | Details |
|----------|-------|---------|
| CRITICAL | 0 | - |
| HIGH | 2 | Celery asyncio.get_event_loop(), TanStack Query v5 onSuccess |
| MEDIUM | 3 | f-string SQL, isLoading vs isPending, no StrictMode |
| LOW | 1 | Misleading aioredis import alias |

## Libraries Verified

### 1. FastAPI (forge, brain, arena, scout)

**Context7 query**: FastAPI lifespan events, dependency injection, middleware patterns

**Findings**: CLEAN
- `services/backend/src/main.py` uses modern `@asynccontextmanager` lifespan pattern (not deprecated `@app.on_event`)
- `services/backend/src/api/deps.py` uses proper `Depends()` injection
- Middleware chain correctly ordered: CORS -> rate limiting -> auth

### 2. Pydantic v2 (all Python services)

**Context7 query**: Pydantic v2 model_validator, field_validator, ConfigDict

**Findings**: CLEAN
- All models use Pydantic v2 syntax (`model_validator`, `ConfigDict`)
- No legacy v1 `@validator` or inner `class Config` found
- `chetak-models` uses `@dataclass(frozen=True, slots=True)` correctly

### 3. Celery (rider, guru, sentinel)

**Context7 query**: Celery beat schedule crontab, task routing, asyncio in workers

**Findings**: 2 HIGH

| Issue | File | Severity | Status |
|-------|------|----------|--------|
| `asyncio.get_event_loop()` in `compliance_report.py` | `services/worker/src/tasks/compliance_report.py:192` | HIGH | **FIXED** |
| `asyncio.get_event_loop()` in `daily_narrative.py` | `services/worker/src/tasks/daily_narrative.py:193` | HIGH | **FIXED** |

**Detail**: `asyncio.get_event_loop()` is deprecated in Python 3.12+ and fragile in Celery fork pool workers (no default event loop exists). These 2 files were missed during the 2026-02-24 bulk fix that corrected 5 other task files. Both now use `asyncio.run()`.

### 4. Redis / redis-py async (all services)

**Context7 query**: redis-py async, connection pool, pub/sub, streams

**Findings**: 1 LOW

| Issue | File | Severity |
|-------|------|----------|
| Import alias `import redis.asyncio as aioredis` is misleading | `packages/chetak-infra-common/` | LOW |

**Detail**: The codebase correctly uses `redis.asyncio` (not the deprecated standalone `aioredis` package), but some files alias it as `aioredis` which could confuse future developers. Functional — no bug.

### 5. asyncpg / SQLAlchemy (forge, rider)

**Context7 query**: asyncpg connection pool, prepared statements, COPY protocol

**Findings**: 1 MEDIUM

| Issue | File | Severity |
|-------|------|----------|
| f-string SQL in some queries | `services/worker/src/tasks/` | MEDIUM |

**Detail**: Most queries correctly use parameterized `$1, $2` placeholders, but a few worker task files construct SQL via f-strings for table/column names (not user input). Not exploitable (values are hardcoded constants), but inconsistent with the project standard. The critical paths (OMS, fill processing) all use parameterized queries correctly.

### 6. React 19 (visor)

**Context7 query**: React 19 use hook, concurrent features, StrictMode

**Findings**: 1 MEDIUM

| Issue | File | Severity |
|-------|------|----------|
| No StrictMode wrapper in development | `services/frontend/src/main.tsx` | MEDIUM |

**Detail**: React 19 recommends `<StrictMode>` in development to catch common bugs (double-render detection, deprecated API warnings). The app renders directly without StrictMode. Not a production issue but reduces development-time bug detection.

### 7. TanStack Query v5 (visor)

**Context7 query**: TanStack Query v5 useQuery, useMutation, queryClient

**Findings**: 1 HIGH, 1 MEDIUM

| Issue | File(s) | Severity |
|-------|---------|----------|
| 20+ `onSuccess` mutation callbacks | 10 frontend page files | HIGH |
| `isLoading` instead of `isPending` | Several query hooks | MEDIUM |

**Detail (HIGH)**: TanStack Query v5 deprecated `onSuccess`/`onError`/`onSettled` callbacks on `useMutation`. They still work in v5 but will break in v6. The recommended pattern is to use the promise returned by `mutateAsync()` or handle in the `mutate()` callbacks at the call site. ~20 occurrences across 10 pages. Estimated migration effort: ~2 hours.

**Detail (MEDIUM)**: v5 renamed `isLoading` to `isPending` for mutations (queries kept `isLoading` for backward compat but `isPending` is preferred). Several hooks use the old name.

## Remediation Summary

| Finding | Action | Status |
|---------|--------|--------|
| Celery `get_event_loop()` x2 | Replaced with `asyncio.run()` | FIXED |
| TanStack Query `onSuccess` x20 | Deferred — works in v5, ~2hr effort | DEFERRED |
| f-string SQL in worker tasks | Accepted — hardcoded constants, not user input | ACCEPTED |
| `isLoading` vs `isPending` | Deferred — functional, cosmetic in v5 | DEFERRED |
| No React StrictMode | Deferred — development convenience only | DEFERRED |
| `aioredis` import alias | Accepted — functional, style preference | ACCEPTED |
