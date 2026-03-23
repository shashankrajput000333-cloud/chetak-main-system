# Backend / Forge (OMS) - Claude Code Context

> Auto-loaded when working in `services/backend/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
uvicorn src.main:app --reload --port 8000
pytest tests/ -v                    # 682 tests expected
ruff check src/ tests/
```

## 9-Layer Architecture (2026-03-20)

```
1. RESOURCE (Q-Command) — api/v1/endpoints/*.py — Thin HTTP handlers, max 15 lines
2. DTO MAPPER — api/v1/mappers/*.py — dataclass ↔ Pydantic conversion
3. SERVICE (Q-Logic) — services/base.py (11 ABCs), services/impl/*.py (11 impls)
4. REPOSITORY (Q-Adapter) — repositories/base.py (14 ABCs), repositories/postgres.py
5. GATEWAY (Q-Adapter) — oms/gateway.py — OMS facade, 4 broker adapters
6. MESSAGING — chetak-events, Kafka + Redis pub/sub
7. DOMAIN — chetak-models, frozen dataclasses, enums
8. INFRASTRUCTURE — core/ (auth, redis_keys, error_handling, rbac, rate_limit, cache, request_cache)
9. GUARD PIPELINE — oms/guards/ — 10-guard chain (institutional-grade)
```

### DI Migration Status: COMPLETE (2026-03-24)
- **28/28 endpoint modules** use `Depends()` for service/component injection
- **Zero `request.app.state`** in endpoint files (auth.py CSRF/session deferred)
- **6 new DI providers** in `deps.py`: `get_oms_gateway`, `get_redis_reader`, `get_redis_writer`, `get_broker_token_store`, `get_arena_client`, `get_advanced_order_engine`
- **Contract test enforced**: `tests/contract/test_endpoint_di_contracts.py` (6 tests)

### Service Layer Pattern
- **ABCs** in `services/base.py` — zero infra imports (QCLAW Q-Logic)
- **Implementations** in `services/impl/*.py` — accept repos + RedisReader/RedisWriter protocols
- **DI factories** in `api/deps.py` — `get_*_service()` functions, request-scoped
- **Redis adapter** in `services/impl/redis_adapter.py` — bridges RedisManager to service protocols
- **Domain errors** in `core/error_handling.py` — ChetakError hierarchy (NotFoundError, ValidationError, etc.)
- **Redis keys** in `core/redis_keys.py` — ALL 44 Redis keys centralized (`RedisKeys` / `K` alias)
- **RBAC** in `core/rbac.py` — 28 permissions, 4 roles (admin/trader/viewer/system)
- **Anti-corruption** in `oms/execution/anti_corruption.py` — 4 broker translators

### Adding a New Service
1. Define ABC in `services/base.py`
2. Create `services/impl/<name>_service.py` implementing the ABC
3. Add DI factory `get_<name>_service()` in `api/deps.py`
4. Use `Depends(get_<name>_service)` in endpoints
5. Create mapper in `api/v1/mappers/` if needed

### Refactoring Endpoints to Service DI (Established Pattern)
1. Replace `Depends(get_*_repo)` with `Depends(get_*_service)` in endpoint signature
2. Delete inline business logic — call `await svc.method()` instead
3. In `tests/conftest.py`: add `app.dependency_overrides[get_*_service] = lambda: ServiceImpl(mock_repos...)`
4. Mock Redis in tests: `scan_iter` must be async generator, use `setex` not `set` when TTL, `get()` needs `**kwargs`
5. For dynamic response shapes (ML pipeline): use `model_config = ConfigDict(extra="allow")` on Pydantic models

## OMS Code Patterns (Established)

- **DI factories** (`deps.py`): Return ABC types, lazy-import Pg* inside function body
- **OrderAckFactory** (`oms/models.py`): Use `.accepted()/.rejected()/.cancelled()/.duplicate()` -- never inline `OrderAck(...)`
- **json_col** (`repositories/mapper.py`): Use `json_col(row, "field")` -- never inline `json.loads(row["x"]) if isinstance(...)`
- **Protocols** (`order_lifecycle.py`): Use `DBPool`, `EventBus`, `PubSubChannel` -- never `Any` for infra deps
- **Guard methods**: Kill-switch/algo/idempotency checks are private methods, not inline in `submit_order`
- **GuardPipeline** (`oms/guards/protocol.py`): `OrderGuard` Protocol + `GuardPipeline` executor. Guards are `@runtime_checkable` Protocol with `async check(request, context) -> OrderAck | None`. Pipeline runs guards in sequence, short-circuits on first rejection. 10 adapters wrap existing guards. Guards are ordered cheapest→most-expensive.
- **Guard chain** (`submit_order`): kill_switch -> algo_id -> idempotency -> risk_layer3 -> risk_pipeline -> quantity > 0 -> wash_trade -> broker_rate_limit -> daily_loss_guard -> margin_simulator -> broker routing. All guards return `OrderAck | None`.
- **RiskLayer3** (`oms/guards/risk_layer3.py`): Daily limit, max value (Decimal), duplicate/lot/circuit checks delegated to `chetak-risk-common` shared implementations. Wired into `submit_order` -- do NOT remove.
- **RiskLayer3 daily_count**: Incremented by `gateway.submit_order()` AFTER all guards pass, not inside `RiskLayer3.check()`. Prevents inflating count when downstream guards reject.
- **Lifecycle from_state**: Always capture `prev_status = managed.status` BEFORE updating status, then pass correct `OrderStatus` to `lifecycle.transition()`.
- **BaseEvent auto-populate**: Passing `event_id=""` and `timestamp=0` is intentional -- `BaseEvent.__post_init__` fills them with UUID + epoch ms.
- **Order state machine** (`order_lifecycle.py`): `NEW -> {SUBMITTED, REJECTED, PARTIAL, FILLED}` (PARTIAL/FILLED cover fast-fill race), `SUBMITTED -> {PARTIAL, FILLED, CANCELLED, REJECTED}`, `PARTIAL -> {FILLED, CANCELLED, REJECTED}`. The REJECTED transition covers broker-initiated rejections of partially-filled orders. Do NOT remove it.
- **submit_order serialization**: Guard chain + order creation protected by `_submit_lock` (asyncio.Lock). Lock is released BEFORE broker routing so parallel broker calls remain possible.
- **RiskPipelineGuard** (`oms/guards/risk_pipeline_guard.py`): Adapter wrapping `chetak-risk-common` RiskPipeline. Excludes checks already in RiskLayer3 via `_DEFAULT_EXCLUDED` frozenset. Only `position_concentration` active by default.
- **KillSwitch callback** (`oms/guards/kill_switch.py`): `on_state_change: Callable[[KillSwitchState, str, str], None]` -- injected by adapter layer for Redis pub/sub broadcast. Pure Logic, no infra imports.
- **KillSwitchSync** (`communication/kill_switch_sync.py`): Subscribes to `killswitch:state` Redis channel. Handles BOTH trigger (`triggered=True`) and reset (`triggered=False`) from engine. Filters by `source` to prevent feedback loops.
- **Kill switch activation order**: `activate_kill_switch()` triggers the switch FIRST (blocks new orders), THEN cancels existing orders with per-cancel error isolation, THEN does a second sweep for orders that received fills during the first pass.
- **Idempotency key cleanup**: On broker rejection, the idempotency key is cleared from `_idempotency_map` so engine retries are not permanently blocked.
- **FillTracker guards**: `record_fill()` validates `fill_qty > 0`, deduplicates by `broker_fill_id`, and logs OVERFILL warnings when total fills exceed ordered quantity.
- **FillTracker schema pitfalls** (`oms/lifecycle/fill_tracker.py`): `_persist_fill()` writes to `orders` + `fills` tables. Do NOT use `::uuid` cast (columns are VARCHAR/TEXT). Column names: `quantity` not `filled_qty`, `order_id` not `id` in WHERE. `broker_fill_id`, `executed_at`, `slippage_bps` columns do not exist. `db_pool` must be wired via `fill_tracker.configure(db_pool=db.pool)` in `main.py` lifespan.
- **OMS heartbeat**: 3s write, 8s TTL (reduced from 5s/10s to minimize blind spot during transient Redis hangs).
- **OutboxPublisher DI** (`gateway.py`): `set_outbox_publisher()` injects `OutboxPublisher`. `_durable_publish_order_event()` writes to outbox (at-least-once) then direct-publishes (best-effort). Wired in `main.py` lifespan alongside `set_redis_manager()`.
- **Outbox event routing** (`main.py`): `_outbox_event_handler` dispatches by `data.get("event")`: `"order_placed"` → `OrderPlacedEvent`, default → `OrderFilledEvent`. New event types need: (1) `outbox_publisher.write()` call at source, (2) `elif` branch in handler.
- **Kafka connect** (`main.py`): `_kafka_connect()` retries 5 times with 3s initial delay + exponential backoff (2s, 4s, 6s, 8s). Total window: 23s. Returns `(KafkaProducerManager, EventPublisher) | None`. Pass `initial_delay=0` in tests.

## Module Notes

- **OrderSubmissionService** (`oms/services/order_submission.py`): SRP service extracted from gateway. Owns guard chain execution, order creation, broker routing, and idempotency tracking. Gateway delegates `submit_order()` to this service. QCLAW Q-Logic layer.
- **OrderFillService** (`oms/services/order_fill.py`): SRP service extracted from gateway. Owns fill recording, state transitions (PARTIAL/FILLED), weighted average fill price, margin simulator updates, and kill switch fill fence (H-05). Protected by `_fill_lock` (asyncio.Lock) for concurrent fill safety.
- **OrderReconciliationService** (`oms/services/order_reconciliation.py`): SRP service extracted from gateway. Owns kill switch activation (trigger→cancel→sweep), cancel-all-for-strategy, and order cache queries. Kill switch activation order: trigger FIRST → cancel existing → second sweep for fills during cancel.
- **GuardPipeline** (`oms/guards/protocol.py`): `OrderGuard` Protocol + `GuardPipeline` executor with 10 guard adapters. Each adapter wraps an existing guard class to conform to the Protocol. `GuardContext` carries shared state (orders, positions, redis, config). See OMS Code Patterns for details.
- **BrokerRateLimiter** (`oms/guards/broker_rate_limiter.py`): Token-bucket per-broker rate limiter. Default limits loaded in `__init__`. Unknown brokers use fallback (5/s, 150/min). Wired after wash trade in guard chain.
- **FillQualityScorer** (`oms/monitoring/fill_quality.py`): Rolling window fill quality per broker+symbol. When fill_rate=0, slippage/latency scores are 0 (not 100). Wired in `fill_tracker.record_fill()`.
- **DailyLossGuard** (`oms/guards/daily_loss_guard.py`): Reads `engine:daily_pnl` from Redis DB 2 (written by brain every 5s). Fail-open on missing data or Redis errors. Fail-closed when confirmed loss exceeds `ENGINE_DAILY_LOSS_LIMIT` (default ₹50K). Wired after broker rate limiter in guard chain.
- **MarginRates** (`oms/risk/margin_rates.py`): Pure-function rate lookup by (segment, product_type). `detect_segment()` uses regex `\d+(?:CE|PE)$` (not `endswith`). Dict-based with overrides for broker-specific rates.
- **MarginSimulator FundsCache**: Constructor-injected (`funds_cache=self._funds_cache` in gateway). `max_margin` is dynamic: `available_capital × 0.80`. Without FundsCache, defaults to ₹25L × 0.80 = ₹20L.
- **Margin guard covers all orders**: Gateway runs MarginSimulator for equity AND derivatives (not just CE/PE). Product type determines rate: EQ+CNC=100%, EQ+MIS=20%, FO/OPT+NRML=15%.

## Broker Execution Adapters

All 4 adapters in `oms/execution/adapters/` implement the `BrokerExecutionBase` ABC.

### Core methods (abstract, all 4 adapters):
- `initialize()`, `place_order()`, `cancel_order()`, `get_order_status()`, `get_positions()`, `get_fills()`

### Extended methods (optional, added 2026-02-23):
- **`modify_order(broker_order_id, changes)`**: All 4 adapters — modify pending order without cancel+replace
- **`get_holdings()`**: All 4 adapters — delivery holdings (CNC equity)
- **`get_funds()`**: All 4 adapters → `BrokerFunds(available_cash, used_margin, total_balance, broker_data)`
- **`get_order_book()`**: All 4 adapters — all orders for current trading day
- **`position_convert(symbol, qty, from_product, to_product)`**: All 4 adapters — MIS↔CNC↔NRML
- **`get_option_chain(symbol, expiry)`**: Fyers + Upstox only (Zerodha/Shoonya return `[]`)
- **`shutdown()`**: All 4 adapters — closes httpx client

### Fyers Integration
- **Order execution**: `oms/execution/adapters/fyers_adapter.py:FyersExecution` -- takes `access_token` + `app_id` parameters
- **Auth flow**: `core/broker_auth.py:FyersAuthFlow` -- manual OAuth code exchange only. `refresh_token()` is `NotImplementedError`
- **NO auto-login in backend** -- unlike feed processor (scout), forge does NOT have TOTP auto-login. The backend requires a pre-generated `FYERS_ACCESS_TOKEN` in `.env` OR relies on scout's auto-generated token being shared
- **Token sharing**: Scout auto-generates tokens and shares via IdentityService (Redis DB 2). Forge reads at startup + subscribes to `identity:token_refreshed` pub/sub. See root `CLAUDE.md` IdentityService section.

### Intelligence Center API (`api/v1/endpoints/intelligence.py`)
- **6 endpoints** at `/api/v1/intelligence/`: leaderboard, allocation, ml-comparison, autopilot-log, override, config
- **Redis reads**: `autopilot:snapshot:{date}` + `autopilot:log:*` from DB 3, `ml:model:*:meta` from DB 4, `autopilot:config` from DB 3
- **Override**: POST sets 24h TTL override key in Redis DB 3, publishes `config:strategy_updated`
- **Auth**: All endpoints require `get_current_user` (JWT)

## Gotchas

- **RiskLayer3 duplicate detection**: 1-second TTL window. Tests submitting identical orders within 1s will be rejected. Use distinct orders in tests.
- **Decimal throughout**: `OrderFill.fill_price`, `OrderFill.fees`, `OrderRequest.price/stop_loss/target`, `SlippageRecord` prices, and `Position.avg_entry_price` are all `Decimal`. Use `Decimal(str(value))` when converting from float inputs. `PositionSnapshot` fields remain `float` (serialization DTO). Redis boundary: `str(decimal_value)` out, `Decimal(str(data["field"]))` in.
- **LEGACY_MANUAL algo_id sync**: Both `redis_order_subscriber.py` (OMS) and `engine.py:_stamp_algo_id()` use `"LEGACY_MANUAL"` as fallback algo_id. Keep in sync -- mismatch breaks SEBI audit trail.
- **PreTradeValidator check ordering**: Checks run cheapest -> most expensive. `_check_quantity()` (O(1)) must be first. Never add expensive checks before cheap validation.
- **CQRS status authority**: CQRS read side is **READY** -- projection consumer is fully wired. Activate via `docker compose -f infrastructure/docker/docker-compose.yml up -d scribe`. First start replays all historical Kafka events (`auto_offset_reset="earliest"`).
- **MarginSimulator lazy import**: `LocalOMSGateway.__init__` wraps `MarginSimulator` import in try/except -- degrades if scipy/numpy missing. Never make it an eager top-level import.
- **MarginSimulator fail-closed**: If `simulate_trade()` throws, the order is REJECTED (not bypassed). This prevents unhedged derivative exposure on simulator errors.
- **Wash trade guard uses OrderStatus enum**: Compare with `OrderStatus.FILLED`, not string `"FILLED"`. Values are lowercase (`"filled"`, `"cancelled"`), and `"CANCELED"` (single-L) does not exist.
- **OrderSide enum comparison**: Always compare `side == OrderSide.SELL`, NEVER `side.value == "SELL"` (values are lowercase). Uppercase comparison silently evaluates to False.
- **Derivative detection**: Use `symbol.endswith("CE")` or `symbol.endswith("PE")`, NOT `"CE" in symbol` -- the latter matches equities like "ICEMEN".
- **asyncpg DSN format**: `asyncpg.create_pool()` only accepts `postgresql://` scheme, NOT `postgresql+asyncpg://`. Always strip the dialect.
- **Users table column names**: DB column is `id` (not `user_id`), `is_admin` boolean (not `role` string), `pin_hash` (not `trading_pin_hash`).
- **init.sql vs Alembic**: Docker uses `infrastructure/timescaledb/init.sql` on first boot. New Alembic migrations MUST also update init.sql.
- **market_data.py pool access**: Uses `_get_pool(request)` helper, not repository DI. Do NOT use `Database.instance()` -- that method does not exist.
- **Strategy repository JSONB mapping**: `postgres.py:_to_record()` extracts `symbols`, `risk_budget`, `max_position_size` from `parameters` JSONB via `pop()`. `insert()` merges all fields INTO `parameters` JSONB. `update()` fetches current JSONB, merges changes, writes back. The DB has NO `symbols`, `params`, `enabled` columns — only `parameters` (JSONB) and `is_active` (boolean). `list_strategies(enabled=True)` queries `WHERE is_active = $1`.
- **Broker `connected` = has_token AND available**: `brokers.py:list_brokers()` cross-references `request.app.state.broker_tokens` with `BrokerSelector.is_available`. A broker without a token in the store shows `connected: false` even if scoring metrics look healthy.
- **Runtime broker credentials are in-memory**: `PUT /brokers/{name}/credentials` stores in `_runtime_broker_credentials` module dict — lost on restart. `_get_broker_credentials()` checks runtime dict first, then env vars. Future: persist to DB or vault.
- **Instrument search uses raw pool**: `instruments.py` uses `request.app.state.pool.fetch()` directly (not a repository). ILIKE search on `symbol` and `name` columns in `instruments` table.
- **OrderRequest.product_type**: Defaults to `ProductType.MIS`. All broker adapters read from the order. Engine publisher serializes it. OMS subscribers extract with MIS fallback.

## Frontend Integration Endpoints (added 5ec0a8f)

Schema enrichments (additive — no fields removed, all new fields have defaults):

| Endpoint | New Response Fields |
|----------|-------------------|
| `GET /strategies` | `id`, `type`, `parameters`, `created_at`, `updated_at` (aliases for existing data) |
| `GET /trading/orders` | `id`, `price` (paisa/100), `strategy_id`, `created_at`, `updated_at` |
| `GET /trading/positions` | `avg_price`, `avg_entry` (paisa/100), `ltp`, `pnl`, `pnl_percent` (nullable) |
| `GET /orchestrator/status` | `subscriptions: []`, `conflicts: []`, `total_strategies` |

New endpoints:

| Endpoint | Purpose |
|----------|---------|
| `POST /trading/positions/{symbol}/close` | Close position via counter-order (aggregates fills, submits market order) |
| `POST /strategies/{id}/enable` | Convenience wrapper → `update(enabled=True)` |
| `POST /strategies/{id}/disable` | Convenience wrapper → `update(enabled=False)` |
| `GET /strategies/{id}/metrics` | Per-strategy PnL/win-rate from `analytics.trade_journal` |
| `PUT /brokers/{name}/credentials` | Runtime credential storage (api_key, api_secret, totp_secret) |
| `POST /brokers/{name}/test` | Broker connection test (validates credentials) |
| `GET /instruments/search` | ILIKE search on `instruments` table (q, exchange, segment params) |
| `GET /dashboard/summary` | Aggregate: strategies + orders + positions + kill switch status |
| `GET /admin/kill-switch` | Alias for `/risk/kill-switch/status` |
| `POST /risk/strategies/{id}/halt` | Per-strategy halt via Redis `killswitch:strategy` channel (admin + PIN) |
| `POST /risk/strategies/{id}/resume` | Per-strategy resume via Redis `killswitch:strategy` channel (admin + PIN) |

WebSocket broadcast enrichments: `place_order` and `cancel_order` broadcasts now include `id`, `price`, `created_at` fields.

## Cross-Service Wiring (main.py lifespan)

| Background Task | Channel | Direction | Purpose |
|----------------|---------|-----------|---------|
| `oms-heartbeat-writer` | `oms:heartbeat` (Redis DB 5) | OMS → Engine | Engine blocks ALL orders if missing 8s |
| `redis-order-subscriber` | `orders:new` → `orders:ack` | Engine → OMS → Engine | Order submission + ack feedback loop |
| `orders:updates` listener | `orders:updates` (Redis DB 5) | Broker webhooks → OMS | Tier 1/2 fill + status updates |
| `orders:cancel` listener | `orders:cancel` (Redis DB 5) | Engine EOD → OMS | Cancel all orders for a strategy |
| `orders:cancel_ack` publisher | `orders:cancel_ack` (Redis DB 5) | OMS → Engine | Cancel result ack (cancelled/failed counts) |
| `orders:state` publisher | `orders:state` (Redis DB 5) | OMS → Engine/Frontend | Order state transitions |
| `orders:fill` publisher | `orders:fill` (Redis DB 5) | OMS → Engine | Fill notifications |
| `config:strategy_updated` | Redis DB 2 | Backend PATCH → Engine | Live strategy param hot-reload |
| `tick-relay` | `ticks:*` (Redis DB 1) | Scout → WS clients | Relays ticks to frontend WebSocket `symbol` subscribers |
| `fill-relay` | `orders:fill` (Redis DB 5) | OMS → WS clients | Relays fills to frontend WebSocket `positions` channel |
| `periodic-funds-fetch` | Broker REST APIs | Adapters → FundsCache | Updates FundsCache with real broker funds every 15 min |
| `outbox-sweep` | `fills_outbox` DB table | OMS internal | At-least-once fill delivery — sweeps pending outbox rows every 10s |

- **OMS heartbeat interval**: 3s write, 8s TTL. Engine reads `oms:heartbeat` every 3s; if missing, `_oms_available=False`.
- **Fill event precision**: `fill_tracker.py` sends `str(Decimal)` for `fill_price`, `avg_fill_price`, `fees` — preserves paisa precision for SEBI audit trail. Consumer uses `Decimal(str(value))` or `float(value)`.
- **OrderLifecycle Redis**: Wired with OMS Redis (DB 5) in lifespan. Publishes to `orders:state` on every transition. Previously `_redis=None` (silently skipped).
- **Order transport selectable**: `BACKEND_ORDER_TRANSPORT=stream` switches from `RedisOrderSubscriber` (pub/sub) to `StreamOrderSubscriber` (Redis Streams with consumer groups). Default: `pubsub`.
