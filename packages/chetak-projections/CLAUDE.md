# chetak-projections — Claude Code Context

> Auto-loaded when working in `packages/chetak-projections/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
cd packages/chetak-projections && pytest tests/ -v   # 15 tests expected
ruff check src/ tests/
```

## Purpose

CQRS read-side projections. Q-Worker layer. Consumes events from Kafka `trading.events.*` topics and updates read-optimized views in Redis (real-time) and TimescaleDB (historical). Deployed as `worker-projection` (scribe) container.

**Status**: READY — fully wired, activate by starting the scribe container.

**To activate**: (1) Ensure forge EventPublisher is emitting to `trading.events.*` topics (already active). (2) Start scribe container: `docker compose -f infrastructure/docker/docker-compose.yml up -d scribe`. (3) Verify consumer group `scribe-projections` is consuming via `kafka-consumer-groups --bootstrap-server herald:9092 --describe --group scribe-projections`. Note: `auto_offset_reset="earliest"` (`consumer.py:78`) means first start replays ALL historical Kafka events — expect a one-time catch-up burst.

## Projection Types

| Projection | Source Topic | Storage | Key Pattern |
|-----------|-------------|---------|-------------|
| `PositionView` | `trading.events.positions` | Redis | `positions:{user_id}`, `position_details:{user_id}:{symbol}` |
| `OrderBookView` | `trading.events.orders` | Redis | `open_orders:{user_id}`, `order_details:{order_id}` |
| `PnLView` | `trading.events.positions` | TimescaleDB | `historical_pnl` table (hypertable) |

## Key Patterns

- **Idempotency**: Each projection marks processed events in Redis (`projection:processed:{name}:{event_id}` with TTL). Duplicate events are safely skipped.
- **Event rehydration**: `EVENT_TYPE_REGISTRY` lookup with legacy field-based fallback for backward compat.
- **DLQ**: Failed messages route to `trading.events.dlq` after 3 retries.
- **Batched commits**: Kafka offsets committed every 50 messages.
- **Pipelined Redis**: All projections use `redis.pipeline()` for atomic multi-command updates.
- **Manual commit**: `enable_auto_commit=False` prevents message loss.

## EventConsumer

Orchestrates Kafka consumption + projection dispatch:

```python
consumer = EventConsumer(
    bootstrap_servers="herald:9092",
    group_id="scribe-projections",
    topics=["trading.events.orders", "trading.events.positions"],
    projections=[position_view, order_book_view, pnl_view],
)
await consumer.start()
```

## Dependencies

- `chetak-events>=1.0.0` — Event type registry
- `redis[hiredis]>=5.0.0`, `aiokafka>=0.10.0`, `sqlalchemy>=2.0.0`, `asyncpg>=0.29.0`

## Gotchas

- **Scribe depends on forge-init**: Docker `worker-projection` has `forge-init: condition: service_completed_successfully`. Do not remove.
- **historical_pnl table**: Must exist in `init.sql` (added 2026-02-23). TimescaleDB hypertable with `time` column.
- **order_state_log table**: Also required in `init.sql` for state transition audit trail.
- **Activation blocker**: Needs EventPublisher actively emitting events (currently active in forge) AND scribe container consuming (currently paused).
- **Redis pipelines transactional**: All projection write pipelines use `pipeline(transaction=True)` for atomicity. Read-only pipelines (e.g., `get_open_orders` bulk fetch) use `transaction=False`. Do not mix.
- **DLQ does NOT commit offset**: When a message exhausts retries and routes to DLQ, its Kafka offset is NOT committed. This ensures Kafka redelivers the message on consumer restart, giving projections a chance to heal. Prevents permanent blind spots in read-side state.
