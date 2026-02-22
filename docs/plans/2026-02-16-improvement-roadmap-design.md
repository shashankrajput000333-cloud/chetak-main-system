# Chetak Platform Improvement Roadmap — Design

> **Date**: 2026-02-16
> **Approach**: Fix Foundation First (Approach A)
> **Input**: CODE_PATTERN_ANALYSIS.md findings + IMPLEMENTATION_STATUS.md remaining work

## Overview

Interleaved roadmap that addresses code quality anti-patterns (P0-P2) alongside infrastructure gaps (CI/CD, observability, load testing). Code quality fixes come first because they're low-risk, high-payoff, and make infrastructure work easier.

## Phase 1: P0 Fixes — DI Layer + Encapsulation

### 1a. Fix `deps.py` return types

- Change all 12 `get_*_repo` factory return types from concrete `Pg*Repository` to ABC `*Repository`
- Move concrete `Pg*` imports inside function bodies
- **Files**: `services/backend/src/api/deps.py`

### 1b. OrderRouter public API

- Add `get_broker_positions(broker_name)` and `get_broker_order_status(broker_name, broker_order_id)` to `OrderRouter`
- Replace `self._router._adapters.get(...)` in `gateway.py` with new public methods
- **Files**: `services/backend/src/oms/order_router.py`, `services/backend/src/oms/gateway.py`

## Phase 2: P1 Fixes — Quick Wins

### 2a. `json_col()` utility

- New `services/backend/src/repositories/mapper.py` with `json_col(row, key, default)` helper
- Replace ~50 identical `json.loads(row["x"]) if isinstance(...)` patterns in `postgres.py`
- **Files**: `repositories/mapper.py` (new), `repositories/postgres.py`

### 2b. `OrderAckFactory`

- Static factory with `accepted()` and `rejected()` methods in `oms/models.py`
- Replace 4+ inline `OrderAck(...)` constructions in `gateway.py`
- **Files**: `services/backend/src/oms/models.py`, `services/backend/src/oms/gateway.py`

### 2c. Protocol types for `OrderLifecycle`

- Define `EventBus`, `PubSubChannel`, `DBPool` Protocols
- Replace `Any | None` typing on `_db_pool`, `_kafka`, `_redis`
- **Files**: `services/backend/src/oms/order_lifecycle.py`

### 2d. Extract guards from `submit_order`

- Pull kill-switch, algo validation, idempotency into private methods
- Target: reduce `submit_order` from ~120 to ~60 lines
- **Files**: `services/backend/src/oms/gateway.py`

### 2e. Hoist inline imports

- Move `import time` and `from .business_metrics import ...` to module level
- **Files**: `services/backend/src/oms/gateway.py`

## Phase 3: CI/CD Pipeline

- GitHub Actions workflow: lint (ruff + mypy + eslint), test (pytest + vitest), build (Docker)
- Triggers: push to master, PRs
- **Files**: `.github/workflows/ci.yml`

## Phase 4: P2 Fixes — Shared Utilities

### 4a. Shared `async_retry`

- New `packages/chetak-common/` package with `async_retry()` utility
- Replace 3 independent retry implementations
- **Files**: `packages/chetak-common/` (new package)

### 4b. Generic `Registry[T]`

- Base class in `chetak-common` for all 5 registries
- ~100 lines of duplicated registration logic eliminated
- **Files**: `packages/chetak-common/`, then update 5 registry files

## Phase 5: Observability

- `structlog` for structured JSON logging across all services
- OpenTelemetry traces for order hot path
- Prometheus alert rules for latency SLOs
- **Files**: service `main.py` files, `chetak-config-common/tracing.py`, `monitoring/`

## Phase 6: Load Testing

- k6 scripts for key endpoints
- Baseline benchmarks matching CLAUDE.md targets
- **Files**: `tests/load/` (new directory)

## Success Criteria

- All existing 569 tests continue passing after each phase
- `mypy` reports no new errors
- No QCLAW layer violations introduced
- CI pipeline green on master after Phase 3
