# Chetak Trading Platform — Data Flows Reference

> Authoritative reference for all inter-service communication. Updated 2026-03-09.

---

## High-Level Architecture

```
                          +-----------+
                          |  visor    |
                          | (frontend)|
                          +-----+-----+
                                |
                          HTTP/WS :3000
                                |
+----------+    gRPC     +------+------+    Redis pub/sub    +------------+
|  scout   | ---------> |   brain     | ------------------> |   forge    |
|  (feed)  |  :50051    | (strategy)  |   orders:new (DB5)  |  (backend) |
+----+-----+            +------+------+                     +------+-----+
     |                         |                                   |
     | Redis Streams (DB1)     | Redis (DB4, ML)                   | Kafka
     | Kafka (ticks)           | Redis (DB5, positions)            | (order-events)
     v                         v                                   v
+----------+            +------------+                      +------------+
|  pulse   |            |   guru     |                      |  herald    |
| (redis)  |            | (worker-ml)|                      |  (kafka)   |
+----------+            +------------+                      +------+-----+
                                                                   |
                        +------------------------------------------+
                        |                    |                      |
                  +-----+------+    +-------+------+    +----------+---+
                  |   rider    |    |   scribe     |    |   sentinel   |
                  |  (worker)  |    | (projection) |    | (compliance) |
                  +------------+    +--------------+    +--------------+
```

---

## 1. Redis DB Allocation

| DB | Purpose | Key Patterns | TTL | Producers | Consumers |
|----|---------|-------------|-----|-----------|-----------|
| 0 | Celery/Worker | (Celery internal) | Varies | Celery | rider, guru, scribe, sentinel |
| 1 | Feed/Ticks | `tick:{symbol}` (Redis Streams) | ~10K items/symbol (MAXLEN) | scout | brain, arena (paper trading) |
| 2 | Sessions/Engine | `sub:sym:{symbol}`, `sub:strat:{strategy_id}`, `config:strategy_updated` (pub/sub), `perf:{strategy_id}:daily_returns` (list), `perf:{strategy_id}:{date}` (hash), `journal:{strategy_id}:{date}` (stream), `engine:daily_pnl` (30s TTL), `engine:active_symbols` (JSON, no TTL), `identity:session:{broker}`, `trade_log:persist` (Redis Stream, consumer group `tradelog-writer-cg`) | 90 days (perf), 30s (daily_pnl), None (sub/config/identity/active_symbols) | forge, brain, scout | forge, brain, rider, scout |
| 3 | Cache/Sim/AutoPilot/Sentiment | `cache:{key}`, `backtest:result:{id}`, `backtest:index`, `autopilot:snapshot:{date}` (30-day TTL), `autopilot:log:{date}` (30-day TTL), `autopilot:config` (persistent), `autonomous:download:status` (hash), `sentiment:{symbol}` (2h TTL), `sentiment:summary:{date}` (24h TTL), `attribution:{date}` (24h TTL), `scanner:premarket:{date}` (24h TTL), `bhavcopy:{date}` (24h TTL), `universe:audit:{date}` (30-day TTL), `scanner:chartink:{date}` (24h TTL) | Configurable | forge, arena, rider, guru | forge, arena, brain |
| 4 | ML | `ml:model:{type}:champion`, `ml:model:{type}:meta`, `ml:model:updated` (pub/sub), `ml:challenger:{type}:shadow_log` (list), `ml:challenger:{type}:start_date`, `ml:drift_reference:{symbol}` (30-day TTL) | None (overwrite), 30 days (drift ref) | guru | brain (ModelServer) |
| 5 | OMS | `oms:book:{symbol}`, `oms:heartbeat` (3s write, 8s TTL), `engine:heartbeat`, `engine:positions:snapshot` (v2 with entries), `auth:refresh:revoked:{jti}`, `ws:session:{id}`, `ws:user_sessions:{user}`, `positions:{user_id}`, `position_details:{user_id}:{symbol}`, `open_orders:{user_id}`, `fills:persist` (Redis Stream, consumer group `fill-writer-cg`) | Various (8s heartbeat, 30s snapshot, 3600s sessions) | forge, brain, scribe | forge, brain, visor, rider |

**Access Pattern**: All services use `RedisManager` from `chetak-infra-common` for multi-DB lazy connections. Never use raw `aioredis.from_url()`.

---

## 2. Redis Pub/Sub Channels

| Channel | Message Format | Producer | Consumer | Purpose |
|---------|---------------|----------|----------|---------|
| `orders:new` | JSON (OrderRequest) | brain (OrderPublisher) | forge (RedisOrderSubscriber) | Order submission |
| `orders:ack` | JSON (OrderAck) | forge (OrderLifecycle) | brain (OrderPublisher) | Order acceptance/rejection |
| `orders:fill` | JSON (OrderFill) | forge (FillTracker) | brain (OrderPublisher) | Fill notifications |
| `orders:state` | JSON (OrderStateChange) | forge (OrderLifecycle) | (optional) | Order state transitions |
| `orders:cancel` | JSON (cancel request) | brain (EODHandler) | forge | EOD cancel-all |
| `orders:cancel_ack` | JSON (cancelled/failed counts) | forge | brain | Cancel result ack |
| `orders:updates` | JSON (order status) | Broker webhooks | forge (OMS Gateway) | Tier 1/2 real-time order status updates |
| `config:strategy_updated` | String (strategy_id) | forge | brain | Hot-reload strategy config |
| `ml:model:updated` | String (model_type:role) | guru (ModelPublisher) | brain (ModelServer) | Model update notifications |
| `auth:session_revoked` | String (jti) | forge (SessionRevocation) | forge | Logout broadcast |
| `killswitch:state` | JSON (KillSwitchSyncMessage) | forge (KillSwitchBroadcaster) / brain (KillSwitchSync) | forge (KillSwitchSubscriber) / brain (KillSwitchSync) | Bidirectional kill switch sync — each side filters by `source` field to ignore own events |
| `killswitch:strategy` | JSON (action, strategy_id, reason) | forge (halt/resume API) | brain (KillSwitchSync.start_strategy_listener) | Per-strategy halt/resume |
| `identity:token_refreshed` | JSON (broker, session) | scout (IdentityService) | forge (token subscriber) | Broker token refresh — forge re-inits adapter on receive |
| `instruments:updated` | String (exchange) | forge (InstrumentSyncer) | brain (SymbolMapper) | Hot-swap instrument cache after daily sync |
| `ticks:*` (pattern sub) | JSON (NormalizedTick) | forge (tick-relay task) | visor (WebSocket) | Relays ticks from Redis DB 1 to frontend WS `symbol` subscribers |
| `recon:corrections` | JSON (symbol, timeframe, corrections) | rider (reconciliation_tasks) | (subscribers) | OHLCV candle correction notifications after intra-day reconciliation |
| `engine:symbols_updated` | JSON (symbol list) | brain (DailyOrchestrator) | scout (processor.py) | Dynamic tick subscription update after universe/strategy symbol changes |

Order channels (`orders:*`) and `killswitch:state` operate on **Redis DB 5** (OMS). Engine/session channels (`config:*`, `killswitch:strategy`, `identity:*`, `instruments:*`) use **Redis DB 2**. ML model notifications use **DB 4**. `ticks:*` pattern subscription reads from **DB 1**.

---

## 3. Kafka Topics

| Topic | Status | Producer | Consumer | Format | Retention | Purpose |
|-------|--------|----------|----------|--------|-----------|---------|
| `market-data.ticks` | **Active** | scout | rider (historical writer) | JSON (LZ4) | 7 days | Tick archival |
| `order-events` | **Active** | forge (OrderLifecycle, FillTracker) | rider (tasks) | JSON | 90 days | Order state changes |
| `trading.events.orders` | **Active (write)** | forge (gateway.py, order_lifecycle.py via EventPublisher) | scribe (EventConsumer, NOT YET READING) | JSON (orjson) | 90 days | Event sourcing order stream |
| `trading.events.positions` | **Active (write)** | forge (fill_tracker.py via EventPublisher) | scribe (NOT YET READING) | JSON (orjson) | 90 days | Event sourcing fill/position stream |
| `trading.events.risk` | **Active** | sentinel (ComplianceWorker) | (monitoring) | JSON | 30 days | OTR violations |
| `trading.events.dlq` | **Active** | scribe | (manual review) | JSON | 30 days | Dead letter queue (provisioned in herald-init) |
| `audit-events` | **Active** | forge (AuditLogger) | (monitoring) | JSON | 1 year | Audit trail |
| `strategy.signals` | **Active** | brain (kafka_producer.py) | (analytics) | JSON | 30 days | Strategy signals |
| `risk.events` | **Active** | brain (kafka_producer.py) | (monitoring) | JSON | 30 days | Risk events from strategy engine |

**Producer config**: All Kafka producers use `KafkaProducerManager` from `chetak-infra-common` with `compression_type=lz4`, `acks=all`, `linger_ms=5`. Use `fire_and_forget()` for low-latency tick paths and `publish()` for durable order events.

> **Event Sourcing Status**: `chetak-events` is **INTEGRATED** into the live order path — `gateway.py`, `fill_tracker.py`, and `order_lifecycle.py` in forge all publish events via durable `EventPublisher`. `chetak-projections` (read side / `projection_worker.py`) is **READY** — scribe container (`chetak-scribe`) is fully wired to consume from `trading.events.orders` + `trading.events.positions` with Prometheus metrics on :9101 and `forge-init` dependency. Activate via `docker compose -f infrastructure/docker/docker-compose.yml up -d scribe`. Note: `auto_offset_reset="earliest"` means first start replays all historical Kafka events.

---

## 4. gRPC Services

### TickService (marketdata.v1) — Port 50051

- **Proto**: `proto/marketdata/v1/tick_service.proto`
- **Server**: scout (`grpc/grpc_service.py`)
- **Client**: brain (`communication/grpc_tick_consumer.py`), forge (`orchestrator/grpc_feed_adapter.py`)
- **Stubs**: `packages/chetak-stubs/src/chetak_stubs/marketdata/v1/`

| Method | Type | Request | Response | Purpose |
|--------|------|---------|----------|---------|
| StreamTicks | Server streaming | StreamTicksRequest | stream Tick | Real-time tick streaming |
| Subscribe | Unary | SubscribeRequest | SubscribeResponse | Symbol subscription management |
| Unsubscribe | Unary | UnsubscribeRequest | UnsubscribeResponse | Dynamic symbol unsubscription |
| GetHealth | Unary | Empty | HealthResponse | Health check |

**Performance**: `broadcast_tick()` short-circuits when no subscribers (avoids protobuf allocation). Typical latency < 200us.

### OrchestratorService (orchestrator.v1) — Port 50061

- **Proto**: `proto/orchestrator/v1/orchestrator_service.proto`
- **Server**: brain (`communication/control_plane.py`)
- **Client**: forge (planned)

| Method | Type | Request | Response | Purpose |
|--------|------|---------|----------|---------|
| StartStrategy | Unary | StartStrategyRequest | StrategyResponse | Deploy strategy |
| StopStrategy | Unary | StopStrategyRequest | StrategyResponse | Stop strategy |
| ListStrategies | Unary | ListStrategiesRequest | ListStrategiesResponse | List active strategies |

---

## 5. HTTP Inter-Service

| Caller | Callee | Endpoint | Method | Auth | Purpose |
|--------|--------|----------|--------|------|---------|
| brain | forge | `/api/v1/market-data/fundamentals/{symbol}` | GET | Service token | Company fundamentals for strategies |
| visor | forge | `/api/v1/*` | All | JWT Bearer | All frontend API calls |
| visor | forge | `/ws` | WebSocket | JWT (query param) | Real-time order/position/tick updates |
| forge | arena | `/backtest/run` | POST | Internal | Trigger backtests |
| messenger | forge | `/api/v1/*` | GET/POST | Bot token | Telegram bot commands |

**WebSocket Events** (visor <-> forge):

| Event | Direction | Payload | Purpose |
|-------|-----------|---------|---------|
| `order_update` | Server -> Client | OrderAck JSON | Order status changes |
| `position_update` | Server -> Client | Position JSON | Position changes |
| `tick` | Server -> Client | NormalizedTick JSON | Live price updates |
| `heartbeat` | Bidirectional | timestamp | Connection keepalive |

---

## 6. TimescaleDB Schema

### Schema: `public`

| Table | Type | Key Columns | Key Indexes | Purpose |
|-------|------|-------------|-------------|---------|
| users | Standard | id, username, email | username (unique) | User accounts |
| strategies | Standard | id, strategy_id, strategy_type | strategy_id (unique) | Strategy configs |
| strategy_sessions | Standard | id, session_id, strategy_id | session_id (unique) | Orchestrator tracking |
| orders | Standard | id, order_id, strategy_id, symbol, algo_id | strategy_id, symbol, status, algo_id | OMS records |
| fills | Standard | id, fill_id, order_id, strategy_id | order_id, strategy_id | Immutable fills |
| positions | Standard | id, strategy_id, symbol | (strategy_id, symbol) unique | Position snapshots |
| corporate_actions | Standard | id, symbol, action_type, ex_date | ex_date, symbol | Splits, dividends |
| broker_credentials | Standard | id, user_id, broker_name | (user_id, broker_name) unique | AES-256-GCM encrypted |
| risk_policies | Standard | id, scope, scope_id | (scope, scope_id) unique | Unified risk config |
| strategy_versions | Standard | id, strategy_id, version | (strategy_id, version) unique | Immutable param history |
| trade_journal | Standard | id, user_id, order_id | user_id, order_id | Trader annotations |
| instruments | Standard | instrument_id, symbol, exchange | (symbol, exchange) unique | NSE instrument master |
| fundamental_data | Standard | id, symbol | symbol (unique), sector | Company financials |
| audit_log | Standard | id, action, user_id | action, user_id, created_at | Immutable audit trail |
| algo_registry | Standard | algo_id (PK), strategy_name, approval_status | algo_id, approval_status | SEBI algo registration |
| trade_log | Standard | id, strategy_id, symbol, side, quantity | strategy_id, symbol | Immutable trade records |
| margin_snapshot | Standard | id, strategy_id, timestamp | strategy_id | Margin utilization snapshots |
| backtest_results | Standard | id, strategy_name, config, results | strategy_name | Backtest run results |
| walk_forward_results | Standard | id, strategy_name, config, results | strategy_name | Walk-forward optimization results |
| paper_trading_sessions | Standard | id, strategy_name, status | strategy_name | Paper trading session tracking |
| monte_carlo_results | Standard | id, strategy_name, results | strategy_name | Monte Carlo simulation results |
| risk_snapshots | Standard | id, strategy_id, timestamp, metrics | strategy_id | Risk metric point-in-time snapshots |
| performance_reports | Standard | id, strategy_id, period, metrics | strategy_id | Periodic performance reports |
| options_chain_cache | Standard | id, symbol, expiry, chain_data | (symbol, expiry) | Cached options chain data |
| order_state_log | Standard | id, order_id, prev_status, new_status | order_id | Order state transition audit trail |
| historical_pnl | Standard | id, strategy_id, date, realized_pnl | strategy_id, date | Historical P&L records |

### Schema: `market_data` (Hypertables)

| Table | Chunk Interval | Compression | Retention | Purpose |
|-------|---------------|-------------|-----------|---------|
| historical_ticks | 1 hour | After 1 hour (segmentby=symbol) | 90 days | Tick archival |
| ohlcv_1m | 1 day | After 7 days (segmentby=symbol) | None (permanent) | 1-minute candles |
| ohlcv_5m | 1 day | After 7 days (segmentby=symbol) | None (permanent) | 5-minute candles (re-aggregated from 1m) |
| ohlcv_15m | 1 day | After 7 days (segmentby=symbol) | None (permanent) | 15-minute candles (re-aggregated from 1m) |
| ohlcv_30m | 7 days | After 7 days (segmentby=symbol) | None (permanent) | 30-minute candles (re-aggregated from 1m) |
| ohlcv_1h | 1 day | After 7 days (segmentby=symbol) | None (permanent) | 1-hour candles (re-aggregated from 1m) |
| ohlcv_daily | 1 month | After 30 days (segmentby=symbol) | None (permanent) | Daily candles (aggregated at 15:35 IST) |
| data_quality | Standard | N/A | None | Data pipeline quality metrics |

### Schema: `ml_features` (Hypertables)

| Table | Chunk Interval | Retention | Purpose |
|-------|---------------|-----------|---------|
| feature_vectors | 7 days | 180 days | ML training features |
| download_log | Standard | None | Data download audit trail (source, dates, candle counts, validation errors) |

### Schema: `analytics` (Hypertables)

| Table | Chunk Interval | Purpose |
|-------|---------------|---------|
| strategy_performance | 1 day | Strategy metrics |

**DB init file**: `infrastructure/timescaledb/init.sql` — 35 tables across 4 schemas (26 public, 7 market_data, 1 ml_features, 1 analytics)

---

## 7. Order Flow Trace

```
+----------+     Signal      +-----------------+    Redis pub/sub    +------------------+
|  brain   | -------------> | OrderPublisher  | -----------------> | RedisOrderSubscr.|
| (engine) |                | (rate limited)  |   orders:new       |  (forge OMS)     |
+----------+                +-----------------+   (DB 5)           +--------+---------+
                                                                            |
                            +-----------------+                    +--------v---------+
                            | OrderPublisher  | <----------------- | OrderLifecycle   |
                            | (fill listener) |   orders:ack       | (submit_order)   |
                            +--------+--------+   orders:fill      +--------+---------+
                                     |              (DB 5)                  |
                            +--------v--------+                    +--------v---------+
                            | PositionManager |                    | Guards (11-step):|
                            | (Decimal math)  |                    |  kill_switch     |
                            +-----------------+                    |  algo_id         |
                                                                   |  idempotency     |
                                                                   |  risk_layer3     |
                                                                   |  risk_pipeline   |
                                                                   |  quantity > 0    |
                                                                   |  wash_trade      |
                                                                   |  broker_rate_lim |
                                                                   |  daily_loss_guard|
                                                                   |  margin_simulator|
                                                                   +--------+---------+
                                                                            |
                                                                   +--------v---------+
                                                                   | OrderRouter      |
                                                                   | -> Broker adapter|
                                                                   +--------+---------+
                                                                            |
                                                                   +--------v---------+
                                                                   | Kafka + DB write |
                                                                   | order-events     |
                                                                   | orders table     |
                                                                   +------------------+
```

**Step-by-step with file references**:

1. **Strategy generates Signal** — `engine.py: _handle_signal()`
2. **Signal to OrderPublisher** — `communication/order_publisher.py`
   - Rate limiter check: 10/s per strategy, 50/s aggregate
   - Serialize `OrderRequest` to JSON
   - Redis `PUBLISH orders:new` (DB 5)
3. **RedisOrderSubscriber receives order** — `oms/adapters/redis_order_subscriber.py`
   - Deserializes ALL fields: `algo_id`, `idempotency_key`, `broker_id`, `stop_loss`, `target`, `trailing_stop_pct`
4. **OrderLifecycle.submit_order()** — `oms/lifecycle/order_lifecycle.py`
   - Guard chain: kill_switch -> algo_id -> idempotency -> risk_layer3 -> risk_pipeline -> quantity > 0 -> wash_trade -> broker_rate_limit -> daily_loss_guard -> margin_simulator (derivatives only)
   - `OrderRouter.route_order()` -> Broker adapter places order
5. **OrderAck published** — Redis `PUBLISH orders:ack` (DB 5), Kafka `PRODUCE order-events`, DB `INSERT orders`, EventPublisher fire-and-forget `OrderPlacedEvent` -> Kafka `trading.events.orders`
6. **Fill received from broker** — `oms/lifecycle/fill_tracker.py`
   - Redis `PUBLISH orders:fill` (DB 5), DB `INSERT fills`, EventPublisher fire-and-forget `OrderFilledEvent` -> Kafka `trading.events.orders`
7. **Engine receives fill** — `communication/order_publisher.py` (fill queue, 10K max with backpressure)
8. **PositionManager.on_fill()** — `positions/position_manager.py`
   - Decimal-based `avg_entry_price`, `unrealized_pnl`, `realized_pnl`

---

## 8. Tick Flow Trace

```
+----------------+     SDK callback     +-------------------+     asyncio.Queue
| Broker WS      | --(thread)--------> | _bridge_tick()    | ----------------->
| (Fyers/Zerodha)|                     | (threadsafe)      |
+----------------+                     +-------------------+
                                                                        |
+----------------+     gRPC (<200us)   +-------------------+            |
|    brain       | <------------------ | TieredDispatcher  | <----------+
| (strategy eng) |                     |   dispatch(tick)  |  OptimizedFeedProcessor
+----------------+                     +--------+----------+  _validate_tick():
                                                |               price>0, volume>=0,
                  +-----------------------------+               timestamp sanity,
                  |                             |               bid<=ask, 20% deviation
                  v                             v
+----------------------------+   +----------------------------+
| Redis Streams (<500us)     |   | Kafka (<10ms)              |
| batch queue -> 5ms window  |   | market-data.ticks topic    |
| BinaryTickCodec (40 bytes) |   | LZ4, 5ms linger            |
| XADD tick:{symbol}         |   | (durable archival)         |
+----------------------------+   +----------------------------+
```

**Step-by-step**:

1. **Broker WebSocket -> SDK callback (thread)** — `broker_adapters/{fyers,zerodha,upstox,shoonya}_adapter.py`
   - `normalize()` produces `NormalizedTick` (use `tick.price`, NOT `tick.ltp`)
2. **Thread-to-async bridge** — `base.py: _bridge_tick()` via `call_soon_threadsafe` -> `asyncio.Queue`
3. **BrokerConnectionManager** — `broker_adapters/connection_manager.py` -> unified tick queue
4. **OptimizedFeedProcessor.run()** — `processing/processor.py`
   - `_validate_tick()`: 5 sanity checks (price > 0, volume >= 0, timestamp, bid <= ask, deviation < 20%)
5. **TieredDispatcher.dispatch(tick)** — `processing/dispatcher.py`
   - **gRPC** (< 200us): `broadcast_tick()` -> TickServicer -> brain; short-circuits when no subscribers
   - **Redis** (< 500us): batch queue -> 5ms window -> `BinaryTickCodec` (40 bytes) -> `XADD tick:{symbol}`
   - **Kafka** (< 10ms): queue -> `market-data.ticks` topic (LZ4, 5ms linger) for durable archival
6. **GrpcTickConsumer receives tick** — `communication/grpc_tick_consumer.py`
   - `engine.py: _evaluate_tick()` -> `strategy.on_tick()`
   - Uses `_reconnect_event` for soft reconnect on symbol change

---

## 9. ML Model Pipeline

```
+----------+    Train     +----------+    Redis DB4    +----------+    Inference
| rider    | ----------> | guru     | ------------->  | brain    | ----------->
| (celery  |  (schedule) | (ML wkr) |  model binary  | (ModelSvr)|  strategy
|  trigger)|             +----+-----+  + metadata     +----------+
+----------+                  |
                              | pub/sub: ml:model:updated
                              +------------------------------> brain subscribes
```

| Step | Actor | Storage | Key |
|------|-------|---------|-----|
| Training trigger | rider (Celery beat) | - | Scheduled task |
| Model training | guru | TimescaleDB `ml_features.feature_vectors` | Read features |
| Model publish | guru | Redis DB 4 | `ml:model:{type}:champion` (binary), `ml:model:{type}:meta` (JSON) |
| Update notification | guru | Redis DB 4 pub/sub | `ml:model:updated` channel |
| Model load | brain (ModelServer) | Redis DB 4 | Subscribes to updates, loads champion |
| Inference | brain | In-memory | Strategy calls `model_server.predict()` |

### 9.1 Feature Drift, Anomaly Detection & Adaptive Sizing

```
tick + indicators
      |
      +---> _extract_features() --> 8-D feature vector (relative features)
      |
      +---> DriftMonitor.observe(features)   --> drift_penalty  (1.0=ok, 0.5=warn, 0.1=severe)
      |     (PSI vs training reference)         emits engine_ml_feature_drift_psi gauge
      |
      +---> AnomalyDetector.check(features)  --> anomaly_penalty (1.0=normal, 0.5=anomalous)
      |     (Mahalanobis distance)               emits engine_anomalies_detected_total counter
      |
      +---> ml_penalty = min(drift, anomaly)
      |
      +---> if ml_penalty < 0.5: REJECT signal (engine_signals_rejected_total{reason="ml_safety"})
      |     if ml_penalty < 1.0: reduce position qty proportionally
      |
      +---> AdaptiveSizer.compute()          --> risk-adjusted quantity
            (half-Kelly + inverse-ATR + drawdown brake)
```

| Component | Location | Integration Point |
|-----------|----------|-------------------|
| `DriftMonitor` | `src/ml/drift_monitor.py` | Called in `_evaluate_tick()` per tick |
| `AnomalyDetector` | `src/risk/anomaly_detector.py` | Called in `_evaluate_tick()` per tick |
| `AdaptiveSizer` | `src/positions/adaptive_sizer.py` | Called in `_handle_signal()` for position sizing |

---

## 10. EOD (End of Day) Flow

```
DailyOrchestrator (brain)
  |
  | Phase: CLOSING (15:30 IST)
  v
EODHandler
  |
  +---> Redis PUBLISH orders:cancel (DB 5)  --> forge cancels pending orders
  |
  +---> PositionManager.square_off_all()
  |       |
  |       +---> OrderPublisher.publish_order() for each open position
  |
  +---> PositionManager.snapshot_to_redis()  --> Redis DB 5 positions:{user_id}
  |
  +---> PerformanceTracker.end_of_day()      --> Analytics
```

---

## 10b. Intra-Day Reconciliation Flow

```
QuoteValidator (scout)                     Reconciliation Task (rider)
  |                                          |
  | polls get_quote() every 30s              | Celery Beat every 5 min
  | for position symbols                     |
  v                                          v
Correction tick                            Tier 1: open position symbols (every cycle)
  |                                        Tier 2: strategy symbols (every 3rd cycle)
  | dispatcher.broadcast_tick()              |
  v                                          | broker get_historical() → full overwrite
brain receives corrected price               |
                                             v
                                           ohlcv_1m (TimescaleDB)
                                             |
                                             +---> market_data.data_quality (log)
                                             +---> Redis PUBLISH recon:corrections
```

**QuoteValidator** (scout): Runs as background task in `processor.start()`. Uses `run_in_executor` for sync broker HTTP calls. Only polls symbols with open positions.

**Reconciliation Task** (rider): `worker.reconcile_intraday` on `data` queue. Full broker OHLCV overwrite (NOT GREATEST/LEAST merge). Logs corrections to `market_data.data_quality` table, publishes summary to `recon:corrections` Redis channel.

---

## 10c. Universe Pipeline Flow

```
Worker (guru) — rank_universe_daily Celery beat task
  |
  +---> L1: OHLCV fetch → alpha signal ranking (6 filters)
  +---> L2: Sector diversification + turnover smoothing → top 20
  +---> Redis DB 3: universe:top20:{date} (24h TTL)
  +---> Redis DB 3: universe:audit:{date} (30d TTL)
  |
Worker (rider) — autopilot_run Celery beat task (17:30 IST)
  |
  +---> Reads universe:top20:{date} from Redis DB 3
  +---> Updates DB strategies.parameters.symbols for each active strategy
  +---> Writes engine:active_symbols (JSON) to Redis DB 2 (no TTL)
  |
Brain (daily_orchestrator) — _pre_open phase (09:10 IST)
  |
  +---> Collects symbols from all active strategies
  +---> Writes engine:active_symbols to Redis DB 2
  +---> Publishes engine:symbols_updated via Redis pub/sub (DB 2)
  |
Scout (processor.py + main.py) — tick subscription layer
  |
  +---> Startup: reads engine:active_symbols from Redis DB 2
  +---> Runtime: subscribes to engine:symbols_updated pub/sub
  +---> On change: SubscriptionManager.compute_diff() with position protection
  +---> Applies subscribe/unsubscribe to broker WebSocket
```

**Key invariants**:
- Benchmark symbols (NIFTY50, NIFTYBANK) are always included via `TradingDefaults.benchmark_symbols`
- Symbols with open positions are never unsubscribed (position guard in `SubscriptionManager`)
- `engine:active_symbols` has no TTL -- persists until next write
- Scout polls `engine:active_symbols` every 5 min as pub/sub fallback

---

## 11. Data Retention Summary

| Data Type | Storage | Retention | Cleanup Method |
|-----------|---------|-----------|----------------|
| Live ticks | Redis Streams (DB 1) | ~10K items/symbol | MAXLEN approximate trim |
| Paper fills | Redis Streams `fills:persist` (DB 5) | ~100K items | MAXLEN approximate trim + XACK |
| Trade log | Redis Streams `trade_log:persist` (DB 2) | ~100K items | MAXLEN approximate trim + XACK |
| Tick archive | Kafka `market-data.ticks` | 7 days | Kafka topic retention |
| Historical ticks | TimescaleDB hypertable | 90 days | TimescaleDB retention policy |
| 1m/5m/15m/1h/daily candles | TimescaleDB hypertables | Permanent | None |
| Order events | Kafka `order-events` | 90 days | Kafka topic retention |
| Audit log | TimescaleDB `audit_log` | Indefinite | Manual |
| ML features | TimescaleDB hypertable | 180 days | TimescaleDB retention policy |
| Strategy performance | TimescaleDB hypertable | Indefinite | Manual |
| WebSocket sessions | Redis (DB 5) | 3600s | TTL expiry |
| JWT revocations | Redis (DB 5) | Token expiry | TTL expiry |
| ML models | Redis (DB 4) | Until overwritten | Manual |
| Backtest results | Redis (DB 3) | Indefinite | Manual |
| Celery tasks | Redis (DB 0) | Varies | Celery result backend TTL |

---

## 12. Network Topology (Docker)

| Network | Purpose | Members |
|---------|---------|---------|
| `chetak-infra` | Infrastructure services | vault (pg), pulse (redis), herald (kafka) |
| `chetak-app` | Application services | forge, brain, scout, rider, guru, scribe, sentinel, arena |
| `chetak-edge` | Edge/external-facing | visor (nginx), messenger (telegram), watchtower, mirror |

All `chetak-app` services can reach `chetak-infra`. Only `chetak-edge` services expose external ports.

---

## 13. Serialization Formats

| Path | Format | Library | Compression | Notes |
|------|--------|---------|-------------|-------|
| Redis pub/sub (orders) | JSON | `orjson` | None | Fast serialize, human-readable |
| Redis Streams (ticks) | Binary | `BinaryTickCodec` | None | 40 bytes/tick, custom struct |
| Kafka (ticks) | JSON | `orjson` | LZ4 | Durable, schema-flexible |
| Kafka (order events) | JSON | `orjson` | LZ4 | Durable, schema-flexible |
| gRPC (ticks) | Protobuf | `grpcio` + `protobuf` | HTTP/2 | Lowest latency path |
| WebSocket (frontend) | JSON | `orjson` | None | Browser-compatible |
| ML models | Binary | `pickle` / `joblib` | None | Stored in Redis DB 4 |

---

## 14. Monitoring Data Flows

```
+------------------+     /metrics     +--------------+     PromQL     +----------+
| All services     | --------------> | watchtower   | ------------> | mirror   |
| (Prometheus      |   :9090 scrape  | (prometheus) |               | (grafana)|
|  client libs)    |                 +--------------+               +----+-----+
+------------------+                                                     |
                                                              unified alerting
                                                              (16 rules, 7 groups)
                                                                     |
                                                                     v
                                                              +--------------+
                                                              |  Telegram    |
                                                              | (contact pt) |
                                                              +--------------+
```

| Service | Metrics Port | Key Metrics |
|---------|-------------|-------------|
| forge (backend) | 8000 | `oms_orders_submitted_total`, `oms_order_fill_latency_seconds`, `oms_open_positions` |
| brain (engine) | 8002 | `engine_ticks_received_total`, `engine_signals_generated_total`, `engine_risk_checks_total` |
| scout (feed) | 8001 | `feed_ticks_received_total`, `feed_tick_processing_seconds`, `feed_ticks_dropped_total` |
| rider (worker) | 9100 | `worker_tasks_completed_total`, `worker_ml_training_seconds` |
| guru (worker-ml) | 9100 | `worker_ml_training_seconds`, `worker_ml_models_published_total` |
| scribe (projection) | 9101 | `chetak_projection_events_processed_total`, `chetak_projection_lag_seconds`, `chetak_projection_errors_total` |
| sentinel (compliance) | 9102 | `chetak_compliance_otr_checks_total`, `chetak_compliance_violations_total`, `chetak_compliance_otr_ratio` |

**Logging**: All services use `structlog` (configured via `chetak-config-common`). JSON format in production, console format in development. Logs collected by tracker (promtail) -> chronicle (loki) -> mirror (grafana).

**Tracing**: OpenTelemetry spans on engine hot path (`evaluate_tick`, `handle_signal`, `process_fill`). Traces exported to tracer (tempo) via OTLP (port 4317).

---

## 15. Cross-Boundary Consistency Model

> **Important**: The platform uses **best-effort eventual consistency** between storage layers. See [`docs/design/FORENSIC_AUDIT_2026-02-24.md`](design/FORENSIC_AUDIT_2026-02-24.md) for the full audit.

**Write pattern**: All services follow DB INSERT first, then Kafka publish (fire-and-forget), then Redis update (fire-and-forget). Failures in downstream writes are logged but do not roll back upstream writes.

**Known consistency gaps** (accepted as architectural tradeoff):

| Scenario | DB | Kafka | Redis | Engine State | Impact |
|----------|-----|-------|-------|-------------|--------|
| Normal operation | OK | OK | OK | OK | Consistent |
| Kafka down during order | OK | LOST | OK | OK | Event stream gap, CQRS projection stale |
| Redis down during fill | OK | OK | LOST | STALE | Engine position diverges from DB |
| Projection consumer crash | OK | OK | PARTIAL | STALE | Position view corrupted until manual recovery |
| Redis pub/sub order loss | N/A | N/A | N/A | DIVERGED | Engine thinks order submitted, OMS never received |

**Mitigation**: Position recovery on engine restart reads from DB (source of truth). Daily reconciliation compares engine positions against DB positions. Kill switch as safety net for divergence.
