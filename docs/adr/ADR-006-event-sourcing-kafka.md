# ADR-006: Event Sourcing with Kafka

## Status

Accepted

## Date

2026-02-17

## Context

The Chetak OMS (Order Management System) needs:

1. **Complete audit trail**: SEBI regulations require a full, immutable record of every order lifecycle event -- placement, acknowledgement, fill, cancellation, rejection. The audit trail must be tamper-proof and support replay for investigation.

2. **CQRS read/write separation**: The write path (order submission, fills) is latency-critical and must not be blocked by read queries (dashboards, reports, reconciliation). Traditional DB-first writes couple readers and writers through shared table locks.

3. **Event replay**: Ability to rebuild system state from events is essential for disaster recovery, debugging production issues, and backtesting with real order data.

4. **Decoupled consumers**: Multiple downstream systems (projection builder, compliance checker, notification service, analytics) need to react to order events without the OMS knowing about them.

Traditional database-first architecture falls short:

- Writing to PostgreSQL first, then emitting events, creates a dual-write problem (DB succeeds but event publish fails, or vice versa)
- Polling the database for changes is inefficient and introduces latency
- Database triggers for event emission are fragile and hard to test
- Without an event log, replaying history requires complex DB query reconstruction

## Decision

Use **Kafka as the event store** for order lifecycle events, implementing event sourcing with CQRS:

### Write Path (Event Sourcing)

The `chetak-events` package defines event DTOs as Pydantic models:

- `OrderPlacedEvent`: Emitted when an order is submitted to the OMS
- `OrderFilledEvent`: Emitted when a fill is received from the broker
- `OrderCancelledEvent`: Emitted when an order is cancelled
- `OrderRejectedEvent`: Emitted when an order fails validation or broker rejects

`EventPublisher` publishes events fire-and-forget via `KafkaProducerManager` to two Kafka topics:

| Topic | Events | Partition Key |
|-------|--------|--------------|
| `trading.events.orders` | Placed, Filled, Cancelled, Rejected | `order_id` |
| `trading.events.positions` | Position updates from fills | `symbol` |

**Kafka is the source of truth**. The database is a projection (derived view), not the authoritative record.

### Read Path (CQRS Projections)

The `chetak-projections` package provides read models that consume from Kafka topics and maintain materialized views:

- `OrderBookView`: Current state of all orders (open, filled, cancelled)
- `PositionView`: Current positions aggregated from fills
- `PnLView`: Real-time and historical P&L calculations

These projections write to TimescaleDB tables (`order_state_log`, `historical_pnl`) created by Alembic migration 011.

### Event Flow

```
Order Submission
  -> LocalOMSGateway (gateway.py)
    -> EventPublisher.publish(OrderPlacedEvent)  [fire-and-forget to Kafka]
    -> OrderLifecycle.submit_order()              [DB write for immediate state]

Broker Fill
  -> FillTracker (fill_tracker.py)
    -> EventPublisher.publish(OrderFilledEvent)   [fire-and-forget to Kafka]
    -> DB update for position state

Kafka Consumer (projection_worker.py)
  -> EventConsumer subscribes to topics
    -> Routes events to OrderBookView / PositionView / PnLView
    -> Projections write to TimescaleDB
```

## Consequences

### Positive

- **Immutable audit trail**: Kafka log retention provides a tamper-proof record of every order event, satisfying SEBI compliance requirements
- **Event replay**: Can rebuild any projection from scratch by replaying Kafka topics from the beginning
- **Decoupled consumers**: Compliance worker, projection builder, notification service, and analytics can all independently consume from the same topics
- **Write path performance**: Fire-and-forget publishing adds minimal latency (<1ms) to the order submission hot path
- **CQRS optimization**: Read-heavy dashboards query projections (TimescaleDB) without competing with write-path locks
- **Debugging**: Every state change is an explicit, timestamped event that can be inspected

### Negative

- **Eventual consistency**: Projections lag behind the event stream. Dashboards may show stale data for a few hundred milliseconds
- **Complexity**: Two data paths (events + DB) instead of one. Developers must understand which path is authoritative
- **Kafka operational overhead**: Kafka (herald) requires ZooKeeper/KRaft, topic management, retention configuration, and monitoring
- **Fire-and-forget risk**: If Kafka is down, events are lost (no local outbox pattern implemented yet). The DB write still succeeds, creating temporary inconsistency
- **Projection rebuild time**: Replaying millions of events to rebuild projections can take minutes to hours

### Neutral

- The existing DB write path is preserved alongside event publishing. This means the system has dual writes (DB + Kafka) during the transition period, which is pragmatic but not pure event sourcing
- Kafka topic retention is configured independently of TimescaleDB retention policies
- The projection worker (scribe) runs as a separate container with its own Prometheus metrics endpoint on port 9101

## Alternatives Considered

### Alternative 1: PostgreSQL as Event Store

Use a PostgreSQL `events` table with `INSERT`-only writes, and `LISTEN/NOTIFY` for real-time consumption.

**Why rejected**: PostgreSQL `LISTEN/NOTIFY` is not durable -- if a consumer is disconnected, it misses events. Polling an events table is inefficient at high throughput. No built-in consumer groups for load balancing across multiple projection workers. PostgreSQL table growth requires manual partition management for the event log. Kafka provides all of these features natively.

### Alternative 2: RabbitMQ

Use RabbitMQ with durable queues for event distribution.

**Why rejected**: RabbitMQ is a message broker, not an event log. Once a message is consumed and acknowledged, it is deleted from the queue. This makes event replay impossible without a separate archival mechanism. Kafka's log-based architecture retains events for a configurable period, enabling replay at any time.

### Alternative 3: Kafka Streams for Projections

Use Kafka Streams (Java/Kotlin) for building projections with KTable state stores.

**Why rejected**: Kafka Streams requires a JVM runtime, which conflicts with the platform's Python-first architecture. The Python ecosystem (aiokafka, confluent-kafka-python) prefers raw consumer/producer patterns. Adding a JVM service solely for projections increases operational complexity without proportional benefit. The Python-based `EventConsumer` with `chetak-projections` achieves the same result.

## Implementation Notes

- **Write integration**: `EventPublisher` is wired into three OMS modules:
  - `gateway.py` (LocalOMSGateway): publishes `OrderPlacedEvent`
  - `fill_tracker.py` (FillTracker): publishes `OrderFilledEvent`
  - `order_lifecycle.py` (OrderLifecycle): publishes `OrderCancelledEvent`, `OrderRejectedEvent`
- **Publishing mode**: Fire-and-forget via `KafkaProducerManager.fire_and_forget()` for minimal latency on the order path
- **Serialization**: Events are serialized with `orjson` and compressed with `lz4` by the Kafka producer
- **CQRS read side status**: `chetak-projections` is **built and tested** (15 tests passing). `projection_worker.py` runs with metrics on port 9101 and depends on herald-init in docker-compose, but is **not yet consuming from live topics** (consumer subscription needs activation)
- **Migration**: Alembic `011_add_projection_tables.py` creates `order_state_log` and `historical_pnl` tables
- **Future work**: Implement outbox pattern to guarantee event delivery even when Kafka is temporarily unavailable

## Related

- ADR-001: QCLAW architecture (Worker layer handles projections and event consumption)
- ADR-004: TimescaleDB (projection tables are hypertables)
- `packages/chetak-events/src/chetak_events/events.py`: Event DTO definitions
- `packages/chetak-events/src/chetak_events/publisher.py`: EventPublisher implementation
- `packages/chetak-projections/src/chetak_projections/`: Projection read models
- `services/worker/src/projections/projection_worker.py`: Projection consumer worker
- `services/backend/src/oms/gateway.py`: OrderPlacedEvent publishing
- `services/backend/src/oms/lifecycle/fill_tracker.py`: OrderFilledEvent publishing
- `services/backend/src/oms/lifecycle/order_lifecycle.py`: OrderCancelledEvent, OrderRejectedEvent publishing
