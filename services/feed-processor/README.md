# Feed Processor (scout)

Real-time market data processor connecting to broker SDKs and distributing ticks via gRPC, Redis Streams, and Kafka.
Codename: **scout** | Ports: **8001** (health), **50051** (gRPC) | ~15 Python files

## Architecture (QCLAW Layers)

| Layer | Directory | Description |
|-------|-----------|-------------|
| Q-Command | `src/main.py`, `src/health.py`, `src/grpc/grpc_service.py` | Entry points, health, gRPC tick server |
| Q-Logic | `src/processing/codec.py` | BinaryTickCodec (40-byte compact encoding) |
| Q-Adapter | `src/processing/processor.py`, `src/processing/dispatcher.py`, `src/broker_adapters/` | Feed processing, tiered dispatch, broker connections |

## Key Modules

| Path | Description | Layer |
|------|-------------|-------|
| `src/main.py` | Service entry, broker adapter lifecycle | Command |
| `src/grpc/grpc_service.py` | `TickServicer` -- StreamTicks, Subscribe, GetHealth RPCs | Command |
| `src/processing/processor.py` | `OptimizedFeedProcessor` -- 5 tick validation checks | Adapter |
| `src/processing/dispatcher.py` | `TieredDispatcher` -- gRPC<200us, Redis<500us, Kafka<10ms, circuit breakers | Adapter |
| `src/processing/codec.py` | `BinaryTickCodec` -- 40 bytes per tick, compact binary encoding | Logic |
| `src/broker_adapters/base.py` | `BrokerAdapterBase` ABC with thread-to-async bridge | Adapter |
| `src/broker_adapters/connection_manager.py` | Multi-broker connection management, exponential backoff | Adapter |
| `src/broker_adapters/fyers_adapter.py` | Fyers WebSocket adapter | Adapter |
| `src/broker_adapters/fyers_auth.py` | TOTP auto-login, credential refresh callback | Adapter |

## Tick Validation (5 Checks)

1. Price > 0
2. Volume >= 0
3. Timestamp within valid range
4. Bid <= Ask (when present)
5. Price deviation < 20% from previous tick

## Configuration

| Env Prefix | Key Settings |
|------------|--------------|
| `FEED_` | `FEED_REDIS_URL`, `FEED_KAFKA_BOOTSTRAP`, `FEED_GRPC_PORT=50051` |
| `FEED_` | `FEED_BATCH_WINDOW_MS=5`, `FEED_BATCH_MAX_SIZE=50` |
| `BROKER_` | `BROKER_FYERS_APP_ID`, `BROKER_FYERS_SECRET`, `BROKER_FYERS_TOTP_KEY` |

## External Connections

| Service | Protocol | Details |
|---------|----------|---------|
| gRPC server | :50051 | Serves tick streams to brain (strategy engine) |
| Redis (pulse) DB 1 | TCP :6379 | Tick streams (`ticks:{symbol}` pub/sub), batch writes (5ms window, max 50) |
| Kafka (herald) | TCP :9092 | Producer: `market-data.ticks`, `market-data.dlq` (dead letters) |
| Broker APIs | WebSocket | Fyers, Zerodha, Upstox, Shoonya (SDK callbacks) |

## Tiered Dispatch Architecture

```
Broker WebSocket
    |
    v
OptimizedFeedProcessor (validate + normalize)
    |
    v
TieredDispatcher
    |-- Tier 1: gRPC broadcast   (<200us, strategy engine)
    |-- Tier 2: Redis Streams     (<500us, live consumers)
    |-- Tier 3: Kafka publish     (<10ms, durable storage)

Each tier has independent circuit breakers.
```

## Key Patterns and Gotchas

- **Thread-to-async bridge**: Broker SDK callbacks run in threads. Use `call_soon_threadsafe` to push into `asyncio.Queue`.
- **Exponential backoff**: Reconnection uses backoff with jitter on broker disconnects.
- **Credential refresher**: `_credential_refresher` callback re-runs auto-login for fresh tokens on reconnection.
- **Batch Redis writes**: 5ms window, max 50 ticks per batch to reduce round-trips.
- **gRPC short-circuit**: `broadcast_tick()` returns immediately when no subscribers (avoids protobuf allocation).
- **NormalizedTick**: Use `tick.price` not `tick.ltp` -- field was renamed during model consolidation.
- **Proto stubs**: Import from `chetak_stubs.marketdata.v1`, not local `src/generated/` (deleted).
- **gRPC codegen**: Use `grpcio-tools>=1.68.0,<1.69`. Stubs generated via `scripts/generate_protos.py`.

## Testing

```bash
cd services/feed-processor && pytest tests/ -v
# 42 tests passing
```

## Common Changes

| Task | Files to Modify |
|------|----------------|
| Add broker adapter | `src/broker_adapters/<name>_adapter.py` extending `BrokerAdapterBase` |
| Add tick validation | `src/processing/processor.py` (`_validate_tick` method) |
| Add dispatch tier | `src/processing/dispatcher.py` (`TieredDispatcher`) |
| Change encoding | `src/processing/codec.py` (`BinaryTickCodec`) |
| Add gRPC RPC | `proto/marketdata/v1/tick_service.proto` + regenerate stubs |
