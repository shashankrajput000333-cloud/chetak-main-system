> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Market Data Sync Documentation

## Overview

The Chetak platform implements a sophisticated multi-tier market data distribution architecture that ingests live ticks from four brokers and distributes them with microsecond-level latency guarantees.

## Architecture Components

### Feed Processor (Pod 4)

**Location**: `services/feed-processor/src/`

The Feed Processor is the central ingestion service that maintains WebSocket connections to all brokers and normalizes tick data.

**Port**: 8001 (gRPC server)

### Broker Adapters

**Location**: `services/feed-processor/src/broker_adapters/`

Four broker adapters extend `BrokerAdapterBase`:

1. **Fyers**: `fyers_adapter.py`
2. **Zerodha**: `zerodha_adapter.py`
3. **Upstox**: `upstox_adapter.py`
4. **Shoonya**: `shoonya_adapter.py`

Each adapter implements:
- `connect()` - Establish WebSocket connection
- `subscribe(symbols: list[str])` - Subscribe to symbols
- `unsubscribe(symbols: list[str])` - Unsubscribe from symbols
- `disconnect()` - Clean shutdown
- `on_tick(data)` - Normalize tick data to common format

**Base Class**: `services/feed-processor/src/broker_adapters/base.py`

```python
class BrokerAdapterBase(ABC):
    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def subscribe(self, symbols: list[str]) -> None: ...

    @abstractmethod
    async def unsubscribe(self, symbols: list[str]) -> None: ...

    @abstractmethod
    async def disconnect(self) -> None: ...
```

### Connection Manager

**Location**: `services/feed-processor/src/broker_adapters/connection_manager.py`

Manages broker connections with health monitoring and automatic failover:

- **Health Checks**: Periodic ping/pong every 30 seconds
- **Reconnect Logic**: Exponential backoff (1s, 2s, 4s, 8s, max 60s)
- **Failover**: Automatic switch to backup broker on connection loss
- **Connection Pooling**: Maintains connection pool per broker

**Key Methods**:
- `add_broker(broker_name: str, adapter: BrokerAdapterBase)` - Register broker
- `connect_all()` - Connect all registered brokers
- `subscribe_symbol(symbol: str, broker: str | None)` - Subscribe to symbol
- `health_check_loop()` - Background health monitoring

## Tiered Distribution

The platform distributes tick data through three parallel paths, each optimized for different latency and durability requirements:

### 1. Critical Path: gRPC Server-Streaming

**Latency**: <200μs
**Transport**: gRPC bidirectional streaming
**Consumers**: Strategy Engine (Pod 6)

```python
# services/feed-processor/src/grpc_server.py
class MarketDataServicer:
    async def StreamTicks(
        self, request_iterator, context
    ) -> AsyncIterator[TickProto]:
        # Server-streaming to strategy engine
        async for tick in tick_queue:
            yield TickProto(
                symbol=tick.symbol,
                ltp=tick.ltp,
                volume=tick.volume,
                timestamp=tick.timestamp
            )
```

**Backend Subscriber**: `services/backend/src/orchestrator/grpc_feed_adapter.py`

```python
class GrpcFeedAdapter:
    async def subscribe(self, symbols: list[str]) -> None:
        """Subscribe to symbols via gRPC"""
        request = SubscribeRequest(symbols=symbols)
        async for tick in self.stub.StreamTicks(request):
            await self._handle_tick(tick)
```

### 2. Fast Path: Redis Streams

**Latency**: <500μs
**Redis DB**: 1 (Feed/Ticks)
**Encoding**: BinaryTickCodec (40 bytes per tick)

```python
# Tick format in Redis Streams
{
    "s": "NSE:NIFTY 50",       # symbol (2 bytes + length)
    "l": 19850.50,              # ltp (8 bytes, double)
    "v": 125000,                # volume (4 bytes, uint32)
    "t": 1708085400123          # timestamp (8 bytes, uint64)
}
# Total: ~40 bytes (vs 200+ bytes JSON)
```

**Stream Key**: `market-data:ticks:{symbol}`

**Consumers**:
- Strategy Engine (backup path)
- Backend services (via `RedisTickSubscriber`)

### 3. Durable Path: Kafka

**Latency**: <2ms
**Topic**: `market-data.ticks`
**Format**: JSON with LZ4 compression
**Retention**: 7 days

**Purpose**:
- Archival storage
- Replay for backtesting
- Audit trail
- Data science/ML model training

```json
{
    "symbol": "NSE:NIFTY 50",
    "ltp": 19850.50,
    "bid": 19850.00,
    "ask": 19851.00,
    "volume": 125000,
    "oi": 1500000,
    "timestamp": "2024-02-16T09:30:00.123Z",
    "broker": "zerodha"
}
```

## Historical Data

### OHLCV Candles

**Storage**: TimescaleDB table `market_data.ohlcv_1m`
**Timeframe**: 1-minute candles (base resolution)
**Aggregation**: Higher timeframes (5m, 15m, 1h, 1d) aggregated on-demand

```sql
-- infrastructure/timescaledb/init.sql
CREATE TABLE market_data.ohlcv_1m (
    time TIMESTAMPTZ NOT NULL,
    symbol TEXT NOT NULL,
    open DECIMAL(20, 4) NOT NULL,
    high DECIMAL(20, 4) NOT NULL,
    low DECIMAL(20, 4) NOT NULL,
    close DECIMAL(20, 4) NOT NULL,
    volume BIGINT NOT NULL,
    PRIMARY KEY (time, symbol)
);

SELECT create_hypertable(
    'market_data.ohlcv_1m',
    'time',
    chunk_time_interval => INTERVAL '1 day'
);
```

### Download Tasks

**Service**: Worker (Pod 7)
**Location**: `services/worker/src/tasks/historical_data.py`

**Celery Beat Schedule**:
- `download-historical-daily` - 16:30 IST (after market close)
- `detect-data-gaps` - 17:00 IST
- `apply-corp-actions-weekly` - Sunday 04:00 IST

```python
@shared_task
async def download_historical_data(
    symbol: str,
    start_date: str,
    end_date: str,
    interval: str = "1m"
) -> dict:
    """
    Download historical OHLCV data from broker APIs

    - Zerodha: Up to 60 days of 1-minute data
    - Fyers: Up to 365 days of 1-minute data
    - Fallback to Yahoo Finance for older data
    """
    # Implementation in historical_data.py
    ...
```

### Data Gap Detection

**Location**: `services/worker/src/tasks/historical_data.py`

```python
@shared_task
async def detect_data_gaps() -> dict:
    """
    Detect gaps in historical data and auto-fill

    - Queries TimescaleDB for missing candles
    - Compares with market calendar (trading days)
    - Triggers download tasks for gaps
    - Logs gaps to postgres.data_gaps table
    """
    # Implementation in historical_data.py
    ...
```

### Corporate Actions Adjustment

**Frequency**: Weekly (Sunday 04:00 IST)
**Purpose**: Adjust historical prices for stock splits and dividends

```python
@shared_task
async def apply_corporate_actions() -> dict:
    """
    Apply corporate actions to historical data

    - Fetch split/dividend data from NSE
    - Adjust OHLCV prices retroactively
    - Mark adjusted candles in database
    """
    # Implementation in historical_data.py
    ...
```

## Data Flow Diagram

```
Broker WebSocket (Zerodha/Fyers/Upstox/Shoonya)
    |
    v
BrokerAdapter (normalize tick format)
    |
    v
ConnectionManager (health check, failover)
    |
    +----> gRPC Stream -----> Strategy Engine (<200μs)
    |
    +----> Redis Stream (DB 1) ---> Backend/Strategies (<500μs)
    |
    +----> Kafka (market-data.ticks) ---> Archive (<2ms)
```

## Subscription Management

### From Backend

**Location**: `services/backend/src/orchestrator/grpc_feed_adapter.py`

```python
class GrpcFeedAdapter:
    async def subscribe(self, symbols: list[str]) -> None:
        """Subscribe to symbols via gRPC"""
        request = SubscribeRequest(symbols=symbols)
        async for tick in self.stub.StreamTicks(request):
            await self._process_tick(tick)

    async def unsubscribe(self, symbols: list[str]) -> None:
        """Unsubscribe from symbols"""
        request = UnsubscribeRequest(symbols=symbols)
        await self.stub.Unsubscribe(request)
```

### From Strategy Engine

**Location**: `services/strategy-engine/src/engine.py`

Strategies declare required symbols in their configuration:

```python
# Strategy subscription via engine
strategy_config = {
    "strategy_id": "mean_reversion_nifty",
    "symbols": ["NSE:NIFTY 50", "NSE:BANKNIFTY"],
    "timeframe": "1m"
}

# Engine subscribes on strategy activation
await feed_adapter.subscribe(strategy_config["symbols"])
```

## Monitoring and Observability

### Metrics Tracked

1. **Latency**:
   - WebSocket → Feed Processor (broker latency)
   - Feed Processor → gRPC consumer (distribution latency)
   - Feed Processor → Redis (write latency)

2. **Connection Health**:
   - Active connections per broker
   - Reconnect attempts
   - Failover events

3. **Data Quality**:
   - Tick rate per symbol
   - Gap detection events
   - Price anomalies (circuit breaker triggers)

### Logging

**Location**: Feed Processor logs to stdout, collected by Docker

```python
logger.info(
    "tick_received",
    symbol=tick.symbol,
    ltp=tick.ltp,
    broker=tick.broker,
    latency_us=latency
)
```

## Configuration

### Broker Priority

Feed Processor uses all four brokers simultaneously, with failover priority:

1. **Primary**: Zerodha (most reliable API)
2. **Primary**: Fyers (low latency)
3. **Backup**: Upstox
4. **Backup**: Shoonya

**Config**: `services/feed-processor/config.yml`

```yaml
brokers:
  zerodha:
    enabled: true
    priority: 1
  fyers:
    enabled: true
    priority: 1
  upstox:
    enabled: true
    priority: 2
  shoonya:
    enabled: true
    priority: 2
```

## Best Practices

1. **Always Use Multi-Broker**: Enable at least two brokers for redundancy
2. **Monitor Latency**: Set alerts if gRPC latency > 500μs
3. **Regular Gap Checks**: Run `detect_data_gaps` daily
4. **Corporate Actions**: Apply weekly adjustments for accurate backtests
5. **Replay Testing**: Use Kafka topic for strategy replay before live deployment

## Troubleshooting

### High Latency

**Symptom**: gRPC latency > 1ms

**Diagnosis**:
- Check network latency to broker
- Verify Redis performance (should be <100μs writes)
- Check CPU usage on Feed Processor pod

**Solution**:
- Reduce number of subscribed symbols
- Scale Feed Processor horizontally
- Use Redis pipelining for batch writes

### Connection Drops

**Symptom**: Frequent broker reconnects

**Diagnosis**:
- Check broker API rate limits
- Verify WebSocket keep-alive settings
- Review broker connection logs

**Solution**:
- Increase reconnect backoff
- Switch to backup broker
- Contact broker support for API stability

### Data Gaps

**Symptom**: Missing candles in TimescaleDB

**Diagnosis**:
- Run `detect_data_gaps` task
- Check broker historical data availability
- Verify market calendar (holiday vs actual gap)

**Solution**:
- Trigger manual backfill task
- Use alternate broker for historical download
- Check corporate actions (splits may cause apparent gaps)
