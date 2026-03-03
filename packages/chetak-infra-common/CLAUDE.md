# chetak-infra-common — Claude Code Context

> Auto-loaded when working in `packages/chetak-infra-common/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
cd packages/chetak-infra-common && pytest tests/ -v   # 17 tests expected
ruff check src/ tests/
```

## Purpose

Foundational infrastructure library. Q-Adapter layer. Provides Redis multi-DB management, Kafka producer with QCLAW defaults, topic-class-aware config factories, instrument synchronization, centralized broker token management, and Decimal-precision financial math.

## Module Map

| Module | Key Exports | Used By |
|--------|------------|---------|
| `redis_manager.py` | `RedisManager` | All 7 services |
| `kafka_producer.py` | `KafkaProducerManager` | forge, brain, scout, rider |
| `kafka_config.py` | `TopicClass`, `make_producer_config()`, `make_consumer_config()` | All Kafka services |
| `instrument_sync.py` | `Instrument`, `InstrumentSyncer` | brain (daily_orchestrator) |
| `identity_service.py` | `IdentityService`, `BrokerSession` | scout (active), forge (reads) |
| `precision.py` | `to_money()`, `pnl_diff()`, `safe_divide()`, `bps()` | forge, brain |

## RedisManager

Lazy multi-DB connections. One pool per `(db, decode_responses)` tuple.

```python
mgr = RedisManager("redis://pulse:6379")
r = await mgr.get(5)              # OMS DB
r = await mgr.get(4, decode_responses=False)  # ML DB (binary)
```

**Convenience properties**: `.oms` (DB5), `.cache` (DB3), `.feed` (DB1), `.ml` (DB4) — return `None` if not yet accessed.

**Gotcha**: URL strips trailing `/N` so any DB number can be appended. `RedisManager("redis://pulse:6379/0")` becomes `redis://pulse:6379/{db}`.

## KafkaProducerManager

```python
async with KafkaProducerManager("herald:9092") as producer:
    await producer.publish("order-events", {"order_id": "123"})      # Durable (send_and_wait)
    await producer.fire_and_forget("market.ticks", tick_dict)        # Low-latency
```

**Defaults**: lz4 compression, acks=all, linger=5ms, orjson serialization for dicts, passthrough for bytes.

## TopicClass Config Factories

| Class | Acks | Compression | Linger | Use Case |
|-------|------|-------------|--------|----------|
| TICKS | 1 | lz4 | 5ms | High-throughput, accept minor loss |
| ORDERS | all | none | 0ms | Durability-critical, strict ordering |
| EVENTS | all | lz4 | 10ms | Balanced (fills, positions) |
| LIFECYCLE | all | none | 0ms | System control messages |

## InstrumentSyncer

Orchestrates multi-broker instrument metadata sync to Redis DB 3.

```python
syncer = InstrumentSyncer(redis_manager=mgr)
syncer.register_source("zerodha", zerodha_fetcher_coro)
results = await syncer.sync_all()  # {zerodha: 50000}
lot = await syncer.get_lot_size("NFO", "NIFTY23NOV100CE")  # O(1)
```

- Redis keys: `instruments:{exchange}:{symbol}` (HSET, 48h TTL)
- Publishes to `instruments:updated` channel on sync completion
- Normalizes broker-specific field names (Zerodha `tradingsymbol` vs Fyers `symbol`)
- **Status**: Active via Celery beat task `sync_instruments` at 08:30 IST (rider). Sources configured from broker env vars. Publishes `instruments:updated` on completion — scout refreshes metadata cache.

## IdentityService

Centralized broker token leasing with proactive refresh.

- Background worker checks every 5 min for tokens expiring within 60 min
- Per-broker `asyncio.Lock` prevents concurrent login attempts
- Redis-backed (DB 2): survives pod restarts
- **Status**: Active in scout (`processor.py` calls `start()`), async refreshers registered per broker in `connection_manager.py`

## precision.py

```python
from chetak_infra_common.precision import to_money, pnl_diff, safe_divide
entry = to_money(1523.45)       # Decimal("1523.45"), ROUND_HALF_UP
pnl = pnl_diff(entry, exit_, qty, is_long=True)  # Decimal
```

All values quantized to 2 decimal places (paisa precision). Float→str→Decimal conversion path avoids representation artifacts.

## Gotchas

- **RedisManager binary mode**: Use `decode_responses=False` for DB 4 (ML models). Separate connection pool per decode setting.
- **KafkaProducerManager not started**: Both `publish()` and `fire_and_forget()` raise `RuntimeError` if producer not started.
- **InstrumentSyncer normalization**: Bad/unparseable instruments skip with warning, not exception. Broker tokens merge if same instrument from multiple sources.
- **IdentityService `lease_token()`**: Returns empty string if no refresher registered or refresh fails.
- **precision float conversion**: `to_money(1523.456789)` rounds to `Decimal("1523.46")`. Invalid inputs return `ZERO` with warning.
- **Pod name defaults**: `pulse`, `herald`, `vault` hardcoded in `ChetakBaseSettings`. Must match docker-compose service names.
