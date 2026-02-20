# Backend Service (forge)

Backend service providing REST API, OMS, and orchestration for the Chetak trading platform.
Codename: **forge** | Port: **8000** | ~109 Python files

## Architecture (QCLAW Layers)

| Layer | Directory | Description |
|-------|-----------|-------------|
| Q-Command | `src/api/v1/endpoints/` | 13 endpoint files (REST handlers) |
| Q-Logic | `src/oms/`, `src/orchestrator/`, `src/options/`, `src/risk/`, `src/analytics/`, `src/reporting/` | OMS gateway, lifecycle, guards, monitoring, risk, order types |
| Q-Adapter | `src/oms/adapters/`, `src/oms/execution/adapters/`, `src/repositories/`, `src/core/`, `src/notifications/` | Database, Redis, Kafka, auth, cache, audit, tracing, middleware |

## Key Modules

| Path | Description | Layer |
|------|-------------|-------|
| `src/main.py` | FastAPI app lifecycle, startup/shutdown hooks | Command |
| `src/oms/gateway.py` | `LocalOMSGateway` (ABC-based, DI-injected) | Logic |
| `src/oms/lifecycle/order_lifecycle.py` | Order state machine (pending/filled/cancelled) | Logic |
| `src/oms/lifecycle/order_router.py` | Smart routing across execution adapters | Logic |
| `src/oms/guards/` | Kill switch, algo validator, risk layer 3, risk pipeline, slippage monitor | Logic |
| `src/oms/monitoring/business_metrics.py` | Prometheus business metrics (re-exported by `oms/metrics.py`) | Logic |
| `src/repositories/base.py` | 14 repository ABCs | Adapter |
| `src/repositories/postgres.py` | asyncpg implementations | Adapter |
| `src/api/deps.py` | DI factories (return ABC types, lazy-import Pg* inside body) | Adapter |
| `src/core/auth.py` | JWT authentication (PyJWT[crypto]) | Adapter |
| `src/core/middleware.py` | 6 middleware (CORS, timing, audit, etc.) | Adapter |

## Configuration

| Env Prefix | Key Settings |
|------------|--------------|
| `BACKEND_` | `BACKEND_POSTGRES_DSN`, `BACKEND_REDIS_URL` (DB 5), `BACKEND_KAFKA_BOOTSTRAP` |
| `AUTH_` | `AUTH_SECRET_KEY`, `AUTH_ALGORITHM=HS256`, `AUTH_ACCESS_TOKEN_EXPIRE_MINUTES` |
| `OMS_` | `OMS_KILL_SWITCH_ENABLED`, `OMS_MAX_ORDER_SIZE` |

## External Connections

| Service | Protocol | Details |
|---------|----------|---------|
| TimescaleDB (vault) | TCP :5432 | asyncpg connection pool |
| Redis (pulse) | TCP :6379 | DB 0 (Celery), DB 1 (feed), DB 2 (sessions), DB 3 (cache), DB 4 (ML), DB 5 (OMS) |
| Kafka (herald) | TCP :9092 | Producer: `order-events`, `trading.events.orders`, `trading.events.positions`, `audit-events` |
| Feed Processor (scout) | gRPC :50051 | Tick subscription (client) |
| Frontend (visor) | HTTP :8000 | REST API + WebSocket |

**Redis Pub/Sub Channels**: `orders:new` (receive from brain), `orders:ack` (publish to brain), `orders:fill` (publish to brain), `orders:cancel` (receive from brain), `killswitch:state` (bidirectional with brain).

**Shared Math**: Uses `fill_math` from `chetak-analytics-common` for `realized_pnl()`, `update_avg_price()`, `slippage_bps()` in `fill_tracker.py`.

## Key Patterns and Gotchas

- **DI factories** (`deps.py`): Always return ABC types; lazy-import `Pg*` inside function body.
- **OrderAckFactory** (`oms/models.py`): Use `.accepted()` / `.rejected()` / `.cancelled()` / `.duplicate()` -- never inline `OrderAck(...)`.
- **json_col** (`repositories/mapper.py`): Use `json_col(row, "field")` -- never inline `json.loads(row["x"]) if isinstance(...)`.
- **Protocol types** (`order_lifecycle.py`): Use `DBPool`, `EventBus`, `PubSubChannel` -- never `Any` for infra deps.
- **Guard methods**: Kill-switch/algo/idempotency checks are private methods, not inlined in `submit_order`.
- **Metrics**: `oms/metrics.py` re-exports from `business_metrics.py`. Never create duplicate metric names.
- **conftest.py**: `tests/conftest.py` imports `src.main` which triggers all OMS module imports.
- **Requirements**: Shared packages (chetak-infra-common, etc.) must NOT be in `requirements.txt` -- they are pre-installed in `deps-base`.

## Testing

```bash
cd services/backend && pytest tests/ -v --ignore=tests/integration
# 170 tests passing
```

## Common Changes

| Task | Files to Modify |
|------|----------------|
| Add API endpoint | `src/api/v1/endpoints/<name>.py` + register in `src/api/v1/router.py` |
| Add broker adapter | `src/oms/execution/adapters/<name>.py` + `@register_execution_adapter` |
| Add risk check | Via `chetak-risk-common` package (not in this service) |
| Add order type | `src/oms/order_types/` + `@register_order_type` |
| Add repository | ABC in `src/repositories/base.py`, impl in `src/repositories/postgres.py`, wire in `src/api/deps.py` |
| Add notification channel | `src/notifications/` + `@register_channel` |
