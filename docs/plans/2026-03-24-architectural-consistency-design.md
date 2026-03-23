# Architectural Consistency Overhaul — Design Document

> **Date**: 2026-03-24
> **Status**: APPROVED — pending deep technical implementation plan
> **Approach**: Bottom-Up (Approach A) — infrastructure first, then features
> **Scope**: 4 feature gaps + 6 systemic patterns + 28/28 DI migration

---

## Context

Production investigation (2026-03-23/24) revealed systemic issues beyond the Redis bugs:
- 2 CRITICAL API gaps (manual orders stub, missing risk metrics)
- 3 MAJOR API gaps (no order state WS relay, no advanced order broadcast)
- 6 systemic patterns (DI bypass, config scatter, silent degradation, no startup validation)

Root cause: services built piecemeal over 3 months. Backend/brain/scout have clean architecture, but worker tasks and some backend endpoints were built ad-hoc.

## Approach: Bottom-Up

Fix infrastructure first → DI migration → feature gaps → contract tests.
Features built on solid foundation. Avoids double-work of wiring features through app.state then migrating to DI.

---

## Phase 1: Infrastructure Consistency

### 1A: Backend Startup Validation
- Add `_validate_startup()` to `main.py` lifespan
- Checks: DB pool (SELECT 1), Redis DB 2+5 (sentinel write/read), Kafka (if enabled)
- Fail-hard on DB/Redis. Warn on optional deps (Kafka, MarginSimulator)
- Same pattern as worker's `validate_redis_connections()`

### 1B: Config Centralization (BackendConfig)
- Create `BackendConfig(ChetakBaseSettings)` with env prefix `BACKEND_`
- Replace all `os.environ.get()` in main.py and endpoints
- Fields: cors_origins, daily_loss_limit, oms_mode, environment, config_path
- Broker env vars via structured config, not scattered getenv

### 1C: Silent Degradation → Logged Warnings
- Upgrade every `try/except: pass` around optional infra
- Add `logger.warning("Component X unavailable — degraded mode")`
- Affected: MarginSimulator, IdentityService, Kafka, AlgoRegistry, SymbolMapper

---

## Phase 2: Complete DI Migration (28/28 Endpoints)

### Remaining ~10 endpoints to migrate:
| Endpoint File | Current Pattern | Target Service |
|--------------|----------------|----------------|
| trading.py | app.state.oms_gateway, pool | OrderService (new) |
| risk.py | app.state.redis_manager | RiskQueryService (new) |
| advanced_orders.py | app.state.oms_gateway | OrderService |
| brokers.py | app.state.broker_tokens, pool | BrokerService (existing) |
| market_data.py | app.state.pool | MarketDataService (existing) |
| chat.py | app.state.redis_manager, oms_gateway | ChatService (existing) |
| autonomous_lifecycle.py | app.state.redis_manager | RedisReader protocol |
| intelligence.py | app.state.redis_manager | RedisReader protocol |
| system_health.py | app.state.redis_manager | SystemService (existing) |
| dashboard.py | mixed | SystemService (existing) |

### Migration pattern per endpoint:
1. Replace `request.app.state.X` with `Depends(get_X_service)`
2. Move business logic into service method (max 15 lines in handler)
3. Update test to override DI
4. Verify endpoint still works

### Contract test:
- Zero `request.app.state` in endpoint files (source scan)

---

## Phase 3: Feature Gaps

### Gap 1 (CRITICAL): Manual Orders → Full OMS Routing
- `trading.py:place_order()` → `await order_service.submit(OrderRequest(source="manual", algo_id="MANUAL_UI"))`
- Full 11-step guard chain: kill switch → algo_id → idempotency → risk → margin → broker
- Returns `OrderAck` (accepted/rejected with reason) instead of always "queued"
- Same fix for `close_position()` — counter-order through OMS
- `algo_id="MANUAL_UI"` for SEBI audit trail distinction

### Gap 2 (CRITICAL): Create `/risk/metrics` Aggregate Endpoint
- Single GET endpoint aggregating: VaR, concentration HHI, regime, OTR, kill switch, daily P&L, margin used
- Reads from Redis (engine:daily_pnl, autonomous:risk:multipliers) + RiskService methods
- Replaces 6 separate polling endpoints with one dashboard snapshot

### Gap 3 (MAJOR): `_relay_orders_state_to_ws()`
- New relay task in main.py subscribing to `orders:state` (Redis DB 5)
- Broadcasts order lifecycle (NEW→SUBMITTED→PARTIAL→FILLED/REJECTED/CANCELLED) to WS `orders` channel
- Follows `_relay_fills_to_positions()` pattern

### Gap 4 (MAJOR): Advanced Orders WS Broadcast
- Add `await in_app_notifier.broadcast_channel("orders", event)` after each bracket/cover/GTT/TWAP/iceberg placement
- Same pattern as trading.py:127

---

## Phase 4: Contract Tests + Documentation

### New Contract Tests:
- `test_no_app_state_in_endpoints` — zero app.state in endpoint files
- `test_all_endpoints_use_service_di` — every handler has Depends()
- `test_manual_order_routes_through_oms` — trading.py calls submit_order
- `test_risk_metrics_endpoint_exists` — /risk/metrics responds 200
- `test_orders_state_relay_subscribed` — main.py has orders:state subscription
- `test_advanced_orders_broadcast` — advanced_orders.py has broadcast_channel
- `test_startup_validation_exists` — main.py has validation function

### Documentation:
- CLAUDE.md — update patterns
- backend/CLAUDE.md — 28/28 DI complete
- IMPLEMENTATION_STATUS.md — enterprise architecture complete
- CHANGELOG.md — feature entry
- Agent memory — update active work items

---

## Estimation

| Phase | Files | Tests | Effort |
|-------|-------|-------|--------|
| Phase 1: Infrastructure | 3-5 | 5 | 1 session |
| Phase 2: DI Migration | 10-15 | 15 | 1-2 sessions |
| Phase 3: Feature Gaps | 5-8 | 10 | 1 session |
| Phase 4: Tests + Docs | 5-8 | 7 | 0.5 session |
| **Total** | **~35** | **~37** | **3-4 sessions** |

---

## Next Step

Deep technical implementation plan with full code reads, exact line numbers, and task-by-task breakdown. Use `superpowers:writing-plans` skill.
