# Strategy Engine (brain)

Real-time strategy execution engine processing ticks via gRPC and publishing orders via Redis.
Codename: **brain** | Ports: **8002** (health), **50061** (gRPC control plane) | ~40 Python files

## Architecture (QCLAW Layers)

| Layer | Directory | Description |
|-------|-----------|-------------|
| Q-Command | `src/main.py`, `src/health.py`, `src/communication/control_plane.py` | Entry points, health checks, gRPC control plane |
| Q-Logic | `src/signal_pipeline/`, `src/positions/` (except eod_handler), `src/risk/`, `src/strategies/`, `src/analytics/`, `src/ml/feature_computer.py`, `src/ml/signal_scorer.py`, `src/ml/drift_monitor.py` | Signal processing, position tracking, risk, strategy execution, ML safety |
| Q-Adapter | `src/communication/`, `src/ml/model_server.py`, `src/data/`, `src/external/` | gRPC consumer, Redis publisher, Kafka producer, ML model server |
| Q-Worker | `src/lifecycle/`, `src/positions/eod_handler.py`, `src/optimization/` | Daily orchestrator, EOD handling, param optimization |

## Key Modules

| Path | Description | Layer |
|------|-------------|-------|
| `src/engine.py` | `StrategyExecutionEngine` -- tick loop, strategy dispatch, OTel traced | Logic |
| `src/communication/order_publisher.py` | Rate limiter (10/s per strategy, 50/s aggregate), heartbeat, paper mode, fill queue 10K | Adapter |
| `src/communication/grpc_tick_consumer.py` | gRPC streaming client, `_reconnect_event` for soft reconnect | Adapter |
| `src/communication/kafka_producer.py` | Event publishing (lz4, acks=all, linger_ms=5) | Adapter |
| `src/communication/position_reporter.py` | Redis position snapshots for recovery | Adapter |
| `src/positions/position_manager.py` | Decimal-based avg_entry, unrealized/realized PnL | Logic |
| `src/risk/kill_switch.py` | 3-level halt + emergency squareoff callback | Logic |
| `src/risk/pre_trade_validator.py` | Pre-trade checks (<0.1ms latency) | Logic |
| `src/signal_pipeline/indicator_engine.py` | Shared `IndicatorEngine` (multi-timeframe: 1m, 5m, 15m) | Logic |
| `src/lifecycle/daily_orchestrator.py` | 6 phases keyed to IST market hours | Worker |
| `src/lifecycle/health_monitor.py` | 5 levels: HEALTHY -> WARNING -> THROTTLED -> PAUSED -> HALTED | Worker |
| `src/ml/model_server.py` | Hot-reload models from Redis DB 4 | Adapter |
| `src/ml/drift_monitor.py` | PSI-based feature drift detection | Logic |
| `src/risk/anomaly_detector.py` | Mahalanobis outlier detection on feature vectors | Logic |
| `src/positions/adaptive_sizer.py` | Half-Kelly + volatility + drawdown brake sizing | Logic |
| `src/strategies/registry.py` | Strategy registry with `@register_strategy` | Logic |

## Configuration

| Env Prefix | Key Settings |
|------------|--------------|
| `ENGINE_` | `ENGINE_REDIS_URL`, `ENGINE_REDIS_ML_DB=4`, `ENGINE_GRPC_TARGET=scout:50051` |
| `ENGINE_` | `ENGINE_PAPER_MODE`, `ENGINE_MAX_STRATEGIES`, `ENGINE_KILL_SWITCH_ENABLED` |
| `ENGINE_` | `ENGINE_INDICATOR_TIMEFRAMES=["1m","5m","15m"]` |

## External Connections

| Service | Protocol | Details |
|---------|----------|---------|
| Feed Processor (scout) | gRPC :50051 | Tick stream subscription (client) |
| Redis (pulse) DB 2 | TCP :6379 | Session state, config pub/sub (`config:strategy_updated`) |
| Redis (pulse) DB 5 | TCP :6379 | Order pub/sub (`orders:new`, `orders:ack`, `orders:fill`, `orders:cancel`, `killswitch:state`) |
| Redis (pulse) DB 4 | TCP :6379 | ML model store (hot-reload) |
| Redis (pulse) DB 5 | TCP :6379 | Position snapshots for recovery |
| Kafka (herald) | TCP :9092 | Event publishing (`strategy.signals`, `risk.events`) |
| Backend (forge) | HTTP :8000 | Fundamental data provider |
| ChartInk | HTTPS | External screener data |

## Key Patterns and Gotchas

- **Strategy DI**: Declare `required_deps` class attribute. Engine injects from `_dep_registry`.
- **Shared indicators**: Engine owns single `IndicatorEngine`, injects via `strategy._indicator_state`.
- **Signal class**: Requires `strategy_id` as first positional arg.
- **Paper mode**: `paper_mode` flag in EngineConfig; `OrderPublisher._simulate_fill()` for simulated fills.
- **gRPC reconnect**: `GrpcTickConsumer` uses `_reconnect_event` for soft reconnect on symbol change.
- **Sandbox**: `_restricted_builtins()` must set `__import__` AFTER removal loop (order matters).
- **NormalizedTick field**: Use `tick.price` not `tick.ltp` -- the field was renamed.
- **eod_manager.py**: DELETED -- do not recreate. EOD logic lives in `positions/eod_handler.py`.
- **Position recovery**: `_recover_positions()` reads Redis snapshots on startup.
- **OrderPublisher**: Subscribes to `orders:ack` for rejection notifications. Backpressure via `FILLS_BACKPRESSURE` counter.
- **Shared math**: Uses `fill_math` from `chetak-analytics-common` for `unrealized_pnl()`, `update_avg_price()` in `position_manager.py`.

## Testing

```bash
cd services/strategy-engine && pytest tests/ -v
# 300 tests passing
```

## Common Changes

| Task | Files to Modify |
|------|----------------|
| Add strategy | `src/strategies/builtin/<name>.py` + `@register_strategy("name")` |
| Add indicator | `packages/chetak-strategies/` (shared package, not in this service) |
| Add DI dependency | Register in `engine._dep_registry`, declare in strategy `required_deps` |
| Add risk check | `src/risk/` (engine-level) or `chetak-risk-common` (shared) |
| Add communication channel | `src/communication/` following existing adapter patterns |
