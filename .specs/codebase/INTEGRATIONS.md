# External Integrations

## Broker Market Data (Feed Processor)

### Fyers (Active)
**Purpose:** Real-time market data + order updates via WebSocket
**Location:** `services/feed-processor/src/broker_adapters/fyers_adapter.py`
**Auth:** 6-step automated TOTP login (`fyers_auth.py`) → `client_id:access_token`
**SDK:** `fyers-apiv3>=3.1.10` (FyersDataSocket, threaded WebSocket)
**Data:** L1 quotes + L2 depth, symbol, ltp, bid, ask, volume, sequence, exchange_time
**Order Updates:** `_on_order_update()` callback → Redis `orders:updates`

### Zerodha (Deferred)
**Purpose:** Real-time market data via KiteTicker
**Location:** `services/feed-processor/src/broker_adapters/zerodha_adapter.py`
**Auth:** OAuth (access_token + api_key)
**SDK:** `kiteconnect>=4.0.0` (KiteTicker, threaded WebSocket)
**Special:** Numeric instrument tokens with bidirectional mapping

### Upstox (Deferred)
**Purpose:** Real-time market data via protobuf WebSocket
**Location:** `services/feed-processor/src/broker_adapters/upstox_adapter.py`
**Auth:** OAuth access_token → signed WebSocket URL
**SDK:** `upstox-python-sdk>=2.0.0` + `websocket-client` (protobuf, NOT JSON)

### Shoonya (Deferred)
**Purpose:** Real-time market data via NorenApi
**Location:** `services/feed-processor/src/broker_adapters/shoonya_adapter.py`
**Auth:** 3-factor login (user_id + password + TOTP via `pyotp`)
**SDK:** smartapi-python (NorenApi, REST + threaded WebSocket)

## Message Queue — Kafka (Herald)

**Service:** confluentinc/cp-kafka 7.6.0 (KRaft mode)
**Implementation:** `aiokafka` via `KafkaProducerManager` (`chetak-infra-common`)
**Configuration:** `KafkaConfig` with per-class tuning (TICKS, ORDERS, EVENTS, LIFECYCLE)

**Topics (11):**

| Topic | Acks | Compression | Retention | Purpose |
|-------|------|-------------|-----------|---------|
| `market-data.ticks` | 1 | lz4 | 7d | Tick stream |
| `market-data.dlq` | 1 | lz4 | 30d | Tick dead letters |
| `order-events` | all | none | 90d | Order lifecycle (EventBus) |
| `audit-events` | all | lz4 | 365d | SEBI audit trail |
| `strategy.signals` | all | lz4 | 30d | Strategy signals |
| `risk.events` | all | lz4 | 90d | Risk monitoring |
| `trading.events.orders` | all | lz4 | 90d | CQRS order events |
| `trading.events.positions` | all | lz4 | 90d | CQRS position events |
| `trading.events.signals` | all | lz4 | 90d | CQRS signal events |
| `trading.events.risk` | all | lz4 | 90d | Compliance events |
| `trading.events.dlq` | all | lz4 | 30d | Projection DLQ |

## Cache / PubSub — Redis (Pulse)

**Service:** redis:7.2-alpine
**Implementation:** `RedisManager` (`chetak-infra-common`) — lazy multi-DB connections

**DB Allocation:**

| DB | Purpose | Key Patterns |
|----|---------|-------------|
| 0 | Celery broker | Celery task queue keys |
| 1 | Feed/Ticks | Latest tick cache per symbol |
| 2 | Sessions/Engine | `identity:session:*`, `perf:*`, `engine:positions:snapshot` |
| 3 | Cache/Instruments | `instruments:{exchange}:{symbol}` |
| 4 | ML models | Binary model storage |
| 5 | OMS | Order state, risk tracking |

**Pub/Sub Channels (8):**

| Channel | Direction | Purpose |
|---------|-----------|---------|
| `orders:new` | Engine → OMS | New order submissions |
| `orders:ack` | OMS → Engine | Acks/rejections |
| `orders:fill` | OMS → Engine | Fill notifications |
| `orders:cancel` | Engine → OMS | Cancel requests (EOD) |
| `orders:updates` | Broker → OMS | Real-time order status |
| `killswitch:state` | OMS ↔ Engine | Bidirectional kill switch sync |
| `instruments:updated` | Syncer → Mapper | Instrument cache hot-swap |
| `config:strategy_updated` | API → Engine | Strategy param reload |

## Database — TimescaleDB (Vault)

**Service:** timescale/timescaledb:2.17.2-pg14
**Driver:** asyncpg 0.30.0 (async connection pool)
**ORM:** SQLAlchemy 2.0.36 (async)
**Migrations:** Alembic 1.14.0
**Location:** `services/backend/src/repositories/` (12+ Pg* repository classes)

**Key tables:** orders, fills, strategies, instruments, users, risk_snapshots, backtest_results, performance_reports, trade_logs

## gRPC — Tick Streaming (Scout → Brain)

**Proto:** `proto/marketdata/v1/tick_service.proto`
**Service:** `TickService` (server-side streaming)
**RPCs:** StreamTicks, Subscribe, Unsubscribe, GetHealth
**Stubs:** `packages/chetak-stubs/` (generated via `scripts/generate_protos.py`)
**Latency:** ~100-200 µs (vs ~500 µs via Redis)

## Monitoring — Prometheus + Grafana + Tempo

**Prometheus:** Scrapes 8 service endpoints every 15s
**Grafana:** Dashboards at `:3001`
**Tempo:** OTLP traces via gRPC `:4317`
**AlertManager:** Alert routing at `:9094`
**OTel instrumentations:** FastAPI, asyncpg, redis, httpx, celery

**Metric prefixes:** `oms_*`, `engine_*`, `feed_*`, `worker_*`

## Background Jobs — Celery

**Broker:** Redis DB 0
**Workers:** rider (general), guru (ML), scribe (projections), sentinel (compliance)
**Beat schedule:** `reconcile-orders-5m` (5min), `aggregate-ohlcv-1m` (1min)
**Retry:** Exponential backoff, max 5 retries, 10min cap, jitter enabled

## Authentication

**Library:** PyJWT[crypto] 2.10.0 + passlib[bcrypt] 1.7.4
**Flow:** POST `/auth/login` → bcrypt verify → JWT issue → Redis DB 2 session
**Broker tokens:** IdentityService (`chetak-infra-common`) — Redis-backed leasing with proactive refresh

## Telegram Bot

**Location:** `services/telegram-bot/src/bot.py`
**Library:** python-telegram-bot >=20.0
**Features:** /status, /sh (safe commands), Claude Code integration
**Security:** Chat ID whitelist, forbidden pattern blocking (rm -rf, DROP TABLE, etc.)
