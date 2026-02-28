# P0 Full Sweep — Design Document

> **Status:** Approved | **Date:** 2026-03-01 | **Author:** Shashank + Claude
>
> **Context7 verified:** redis-py v6.4.0, Redis Streams docs, asyncpg transactions
>
> **SOLID audit:** All 5 items reviewed — 3 refined (P0-1 LSP/DIP, P0-4 SRP, P0-5 SRP)

## Goal

Fix all 5 P0 items from `docs/GAP_AUDIT_2026-03-01.md` before first real-money trade. Defense-in-depth hardening across fill accounting, ML persistence, event delivery, order transport, and loss enforcement.

## Architecture

Five independent fixes across 3 services (forge, brain, arena) and 2 shared packages. Each fix is backward-compatible with feature flags or defaults. Deployment order: safest first (additive parameter) → riskiest last (kill switch activation).

## Tech Stack

Python 3.12, asyncpg (transactions), redis-py (Streams API), FastAPI, chetak-analytics-common (fill_math), chetak-infra-common (RedisManager)

---

## P0-3: Transaction Costs in Live PnL

**Gap:** `fill_math.realized_pnl()` computes pure `(close - entry) × qty` — fees never subtracted. Live PnL overstated by ~0.05-0.15% per trade.

**Fix:** Add optional `fees: Decimal = Decimal("0")` to `realized_pnl()`. Pass `fill.fees` from `PositionManager.on_fill()`.

### Files

- Modify: `packages/chetak-analytics-common/src/chetak_analytics_common/fill_math.py:90-110`
- Modify: `services/strategy-engine/src/positions/position_manager.py:116-119`
- Test: `packages/chetak-analytics-common/tests/test_fill_math.py`
- Test: `services/strategy-engine/tests/test_position_manager_fees.py` (new)

### Design

```python
# fill_math.py
def realized_pnl(
    avg_entry_price: Decimal,
    close_price: Decimal,
    qty: int,
    is_long: bool,
    fees: Decimal = _ZERO,  # NEW — backward-compatible
) -> Decimal:
    qty_d = Decimal(qty)
    if is_long:
        return (close_price - avg_entry_price) * qty_d - fees
    return (avg_entry_price - close_price) * qty_d - fees
```

```python
# position_manager.py:116
realized = _realized_pnl(
    pos.avg_entry_price, fill_price, close_qty,
    is_long=(pos.side == OrderSide.BUY),
    fees=fill.fees,  # NEW
)
```

### SOLID

- **OCP:** Optional parameter with default — existing callers unchanged.
- No violations.

### Risk: Zero

---

## P0-5: Champion/Challenger ML Accuracy Persistence

**Gap:** All 8 accuracy tracking dicts in `ModelServer` are plain instance variables. Reset on engine restart. Auto-promote needs 100+ predictions to activate (~8 hours).

**Fix:** Extract `AccuracyTracker` class (SRP). Persist to Redis DB 4, restore on connect, save at post-market.

### Files

- Modify: `services/strategy-engine/src/ml/model_server.py:73-82`
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py`
- Test: `services/strategy-engine/tests/test_accuracy_tracker.py` (new)

### Design

```python
# New class — extracted from ModelServer (SRP)
class AccuracyTracker:
    """Track and persist champion/challenger prediction accuracy."""

    def __init__(self, model_types: tuple[str, ...]) -> None:
        self._model_types = model_types
        self._champion_predictions: dict[str, int] = {}
        self._champion_correct: dict[str, int] = {}
        self._champion_accuracy: dict[str, float] = {}
        self._challenger_predictions: dict[str, int] = {}
        self._challenger_correct: dict[str, int] = {}
        self._challenger_accuracy: dict[str, float] = {}

    def record(self, model_type: str, role: str, correct: bool) -> None:
        preds = getattr(self, f"_{role}_predictions")
        corr = getattr(self, f"_{role}_correct")
        acc = getattr(self, f"_{role}_accuracy")
        preds[model_type] = preds.get(model_type, 0) + 1
        if correct:
            corr[model_type] = corr.get(model_type, 0) + 1
        total = preds[model_type]
        acc[model_type] = corr.get(model_type, 0) / total if total > 0 else 0.0

    async def save(self, redis: Redis) -> None:
        """Persist to Redis DB 4. Called at post-market."""
        for model_type in self._model_types:
            for role in ("champion", "challenger"):
                key = f"ml:{role}:{model_type}:accuracy"
                data = {
                    "predictions": getattr(self, f"_{role}_predictions").get(model_type, 0),
                    "correct": getattr(self, f"_{role}_correct").get(model_type, 0),
                    "accuracy": getattr(self, f"_{role}_accuracy").get(model_type, 0.0),
                }
                await redis.set(key, orjson.dumps(data), ex=30 * 86400)  # 30-day TTL

    async def restore(self, redis: Redis) -> None:
        """Restore from Redis DB 4. Called on connect."""
        for model_type in self._model_types:
            for role in ("champion", "challenger"):
                key = f"ml:{role}:{model_type}:accuracy"
                raw = await redis.get(key)
                if raw is None:
                    continue
                data = orjson.loads(raw)
                getattr(self, f"_{role}_predictions")[model_type] = data["predictions"]
                getattr(self, f"_{role}_correct")[model_type] = data["correct"]
                getattr(self, f"_{role}_accuracy")[model_type] = data["accuracy"]
```

```python
# ModelServer delegates
class ModelServer:
    def __init__(self, ...):
        ...
        self._accuracy = AccuracyTracker(model_types)
```

### Wiring

- `ModelServer.connect()` → `await self._accuracy.restore(self._redis)`
- `daily_orchestrator._post_market()` → `await self._model_server.save_accuracy()`

### SOLID

- **SRP (fixed):** AccuracyTracker owns accuracy state. ModelServer owns model loading + inference.
- **Testability:** AccuracyTracker testable without XGBoost model setup.

### Risk: Low (fail-open on restore failure)

---

## P0-2: Outbox Pattern for Fill Writes

**Gap:** `FillTracker.record_fill()` does 4 independent writes (DB → Redis → Kafka → EventPublisher). Partial failure = inconsistent state.

**Fix:** Write fill + outbox rows in single asyncpg transaction. Background supervisor publishes unsent events via channel registry (OCP).

### Files

- Modify: `infrastructure/timescaledb/init.sql`
- Modify: `services/backend/src/oms/lifecycle/fill_tracker.py:198-229`
- Create: `services/backend/src/oms/lifecycle/outbox_publisher.py`
- Modify: `services/backend/src/main.py`
- Test: `services/backend/tests/test_outbox_publisher.py` (new)

### Schema

```sql
CREATE TABLE IF NOT EXISTS fills_outbox (
    id          SERIAL PRIMARY KEY,
    fill_id     TEXT NOT NULL,
    channel     TEXT NOT NULL,
    payload     JSONB NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sent_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_outbox_pending
    ON fills_outbox (status, created_at) WHERE status = 'pending';
```

### Design (Context7-verified asyncpg transaction)

```python
# fill_tracker.py — atomic fill + outbox insert
async with self._db_pool.acquire() as conn:
    async with conn.transaction():
        await conn.execute("INSERT INTO fills (...) VALUES (...)", ...)
        await conn.executemany(
            "INSERT INTO fills_outbox (fill_id, channel, payload) VALUES ($1, $2, $3)",
            [(fill_id, ch, payload) for ch, payload in outbox_entries],
        )
# Then attempt inline publish (happy path, low-latency)
# Mark outbox rows as 'sent' on inline success
```

```python
# outbox_publisher.py — channel registry (OCP)
ChannelPublisher = Callable[[bytes], Awaitable[None]]

class OutboxPublisher:
    def __init__(self, db_pool) -> None:
        self._db_pool = db_pool
        self._channels: dict[str, ChannelPublisher] = {}

    def register_channel(self, name: str, publisher: ChannelPublisher) -> None:
        self._channels[name] = publisher

    async def sweep(self) -> int:
        async with self._db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT id, channel, payload FROM fills_outbox "
                "WHERE status = 'pending' AND created_at < NOW() - INTERVAL '5 seconds' "
                "ORDER BY created_at LIMIT 100"
            )
            sent = 0
            for row in rows:
                publisher = self._channels.get(row["channel"])
                if publisher is None:
                    continue
                try:
                    await publisher(row["payload"])
                    await conn.execute(
                        "UPDATE fills_outbox SET status='sent', sent_at=NOW() WHERE id=$1",
                        row["id"],
                    )
                    sent += 1
                except Exception:
                    logger.warning("Outbox publish failed for %s", row["id"], exc_info=True)
            return sent
```

```python
# main.py lifespan — register channels
outbox = OutboxPublisher(db_pool)
outbox.register_channel("redis:orders:fill", lambda p: oms_redis.publish("orders:fill", p))
outbox.register_channel("kafka:order-events", lambda p: kafka.send("order-events", p))
outbox.register_channel("event:OrderFilledEvent", lambda p: event_pub.publish(p))
```

### SOLID

- **SRP (improved):** FillTracker does persistence. OutboxPublisher handles delivery.
- **OCP:** Channel registry — new channels added via `register_channel()`, not if/elif.
- **DIP:** OutboxPublisher depends on `ChannelPublisher` protocol, not concrete Redis/Kafka.

### Risk: Low (happy path unchanged, outbox is additive)

---

## P0-1: Redis Streams Migration for Order Path

**Gap:** `orders:new` uses Redis pub/sub — fire-and-forget. If OMS not subscribed at publish time, order permanently lost.

**Fix:** Separate `StreamOrderSubscriber` and `StreamTransport` classes (LSP/DIP). Feature-flagged via `ORDER_STREAM_MODE`.

### Files

- Create: `services/backend/src/oms/adapters/stream_order_subscriber.py`
- Create: `services/strategy-engine/src/communication/order_transport.py`
- Modify: `services/strategy-engine/src/communication/order_publisher.py`
- Modify: `services/strategy-engine/src/config.py`
- Modify: `services/backend/src/main.py`
- Test: `services/backend/tests/test_stream_subscriber.py` (new)
- Test: `services/strategy-engine/tests/test_stream_publisher.py` (new)

### Design (Context7-verified Redis Streams API)

**Transport abstraction (DIP):**
```python
# order_transport.py
class OrderTransport(Protocol):
    async def send(self, payload: bytes) -> bool: ...

class PubSubTransport:
    def __init__(self, redis: Redis, channel: str = "orders:new") -> None:
        self._redis = redis
        self._channel = channel

    async def send(self, payload: bytes) -> bool:
        return await self._redis.publish(self._channel, payload) > 0

class StreamTransport:
    def __init__(self, redis: Redis, stream: str = "orders:stream",
                 maxlen: int = 10_000) -> None:
        self._redis = redis
        self._stream = stream
        self._maxlen = maxlen

    async def send(self, payload: bytes) -> bool:
        await self._redis.xadd(
            self._stream,
            {"payload": payload},
            maxlen=self._maxlen,
            approximate=True,    # MAXLEN ~ (Context7: more efficient)
        )
        return True
```

**Stream subscriber (LSP — implements same OrderSubscriber ABC):**
```python
# stream_order_subscriber.py
class StreamOrderSubscriber(OrderSubscriber):
    def __init__(self, redis: Redis, stream: str = "orders:stream",
                 group: str = "oms-group", consumer: str = "oms-1") -> None:
        self._redis = redis
        self._stream = stream
        self._group = group
        self._consumer = consumer
        self._running = False

    async def start(self, callback) -> None:
        # 1. Create consumer group (idempotent)
        try:
            await self._redis.xgroup_create(
                name=self._stream, groupname=self._group,
                id="0", mkstream=True,
            )
        except ResponseError:
            pass  # Already exists

        self._running = True

        # 2. Recover pending messages (ID=0, Context7-verified pattern)
        pending = await self._redis.xreadgroup(
            groupname=self._group, consumername=self._consumer,
            streams={self._stream: "0"}, count=100,
        )
        for _, messages in pending:
            for msg_id, data in messages:
                await self._process_and_ack(msg_id, data, callback)

        # 3. Read new messages (ID=">")
        while self._running:
            result = await self._redis.xreadgroup(
                groupname=self._group, consumername=self._consumer,
                streams={self._stream: ">"}, count=10, block=1000,
            )
            if not result:
                continue
            for _, messages in result:
                for msg_id, data in messages:
                    await self._process_and_ack(msg_id, data, callback)

    async def _process_and_ack(self, msg_id, data, callback) -> None:
        try:
            order = self._parse_order(orjson.loads(data[b"payload"]))
            await callback(order)
            await self._redis.xack(self._stream, self._group, msg_id)
        except Exception:
            logger.exception("Failed to process stream message %s", msg_id)
            # NOT acked — redelivered via pending recovery on next start

    async def stop(self) -> None:
        self._running = False
```

**Factory selection:**
```python
# main.py — select subscriber based on config
if config.order_stream_mode == "streams":
    order_subscriber = StreamOrderSubscriber(oms_redis)
else:
    order_subscriber = RedisOrderSubscriber(oms_redis)
```

### SOLID

- **LSP:** Both `RedisOrderSubscriber` and `StreamOrderSubscriber` implement `OrderSubscriber` ABC — substitutable.
- **OCP:** New transport = new class, zero changes to existing.
- **DIP:** `OrderPublisher` depends on `OrderTransport` protocol.

### Risk: Medium (feature-flagged, default=pubsub, revertible)

---

## P0-4: Active DailyLossGuard

**Gap:** Guard returns `OrderAck.rejected()` but doesn't trigger kill switch or cancel open orders. During engine downtime, OMS has no active circuit-breaking.

**Fix:** Callback pattern (SRP) — guard reports breach, gateway decides action.

### Files

- Modify: `services/backend/src/oms/guards/daily_loss_guard.py`
- Modify: `services/backend/src/oms/gateway.py`
- Test: `services/backend/tests/test_daily_loss_guard.py` (extend)

### Design

```python
# daily_loss_guard.py — guard stays pure (SRP)
OnBreachCallback = Callable[[float, float], Awaitable[None]]

class DailyLossGuard:
    def __init__(self, daily_loss_limit: float = 50_000.0,
                 on_breach: OnBreachCallback | None = None) -> None:
        self._limit = daily_loss_limit
        self._on_breach = on_breach
        self._breach_fired = False

    async def check(self, request, redis_manager):
        try:
            engine_redis = await redis_manager.get(2)
            raw = await engine_redis.get("engine:daily_pnl")
            if raw is None:
                return None  # Fail-open
            daily_pnl = float(raw)
            if daily_pnl < -self._limit:
                if not self._breach_fired and self._on_breach is not None:
                    await self._on_breach(daily_pnl, self._limit)
                    self._breach_fired = True
                return OrderAckFactory.rejected(
                    request,
                    f"Daily loss {daily_pnl:.0f} exceeds OMS limit {-self._limit:.0f}",
                )
        except Exception:
            logger.warning("Daily loss guard check failed", exc_info=True)
            return None
        return None
```

```python
# gateway.py — action logic where it belongs
async def _handle_daily_loss_breach(self, pnl: float, limit: float) -> None:
    self._kill_switch.activate_kill_switch(
        source="oms:daily_loss_guard",
        reason=f"Daily loss {pnl:.0f} exceeds limit {-limit:.0f}",
    )
    asyncio.create_task(self.cancel_all_orders())

# In __init__ or configure:
self._daily_loss_guard = DailyLossGuard(
    daily_loss_limit=config.daily_loss_limit,
    on_breach=self._handle_daily_loss_breach,
)
```

### SOLID

- **SRP (fixed):** Guard checks. Gateway acts.
- **DIP:** Guard depends on callback protocol, not concrete KillSwitch/Gateway.
- **Testability:** Guard tests = assert callback called with correct args. No kill switch mocking needed.

### Risk: Medium (triggers kill switch — `_breach_fired` flag prevents repeated activation)

---

## Summary

| # | Item | Lines | Tests | Risk | Verified By |
|---|------|-------|-------|------|-------------|
| 1 | P0-3: Fees in PnL | ~15 | ~4 | Zero | N/A (pure math) |
| 2 | P0-5: ML persistence | ~80 | ~4 | Low | N/A (Redis GET/SET) |
| 3 | P0-2: Outbox pattern | ~120 | ~4 | Low | Context7: asyncpg transactions |
| 4 | P0-1: Redis Streams | ~150 | ~6 | Medium | Context7: redis-py Streams API |
| 5 | P0-4: Active guard | ~70 | ~4 | Medium | N/A (application logic) |
| **Total** | | **~435** | **~22** | | |

## Non-Goals

- `TransactionCostModel` wiring into live path (P3-6 — fee estimation before fill)
- Multi-consumer Streams (single OMS instance, `XAUTOCLAIM` not needed yet)
- `engine:daily_pnl` staleness check (P2-5 — separate design)
- `orders:ack` Streams migration (low frequency, loss recoverable)
