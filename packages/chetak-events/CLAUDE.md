# chetak-events — Claude Code Context

> Auto-loaded when working in `packages/chetak-events/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
cd packages/chetak-events && pytest tests/ -v   # 7 tests expected
ruff check src/ tests/
```

## Purpose

Event sourcing schemas + Kafka publishing utilities. Q-Adapter layer. Defines the canonical event types for order, position, signal, and risk domains. Source of truth for event structure consumed by CQRS projections (scribe).

## Event Hierarchy

```
BaseEvent (abstract)
├── OrderEvent
│   ├── OrderPlacedEvent       (algo_id, side, qty, price, order_type)
│   ├── OrderFilledEvent       (fill_qty, fill_price, is_partial, remaining_qty)
│   ├── OrderCancelledEvent    (reason, cancelled_by)
│   └── OrderRejectedEvent     (rejection_reason, rejected_by)
├── PositionEvent
│   ├── PositionUpdatedEvent   (side, qty, avg_price, unrealized_pnl)
│   └── PositionClosedEvent    (realized_pnl, exit_price, holding_period_ms)
├── SignalEvent                (provisioned, not yet emitted)
└── RiskEvent                  (provisioned, not yet emitted)
```

## Kafka Topic Routing

`BaseEvent.get_topic()` routes dynamically by class name:

| Topic | Event Types |
|-------|------------|
| `trading.events.orders` | Order* events |
| `trading.events.positions` | Position* events |
| `trading.events.signals` | Signal* (provisioned) |
| `trading.events.risk` | Risk* (provisioned) |

## EventPublisher

Two modes:
- **Shared** (production): `EventPublisher(kafka_manager=mgr)` — uses `publish()` (durable, with Kafka-internal retries), graceful failure logging
- **Standalone** (tests): `EventPublisher(bootstrap_servers="...")` — creates own `AIOKafkaProducer`, 3 retries with exponential backoff

## Gotchas

- **Auto-population**: Pass `event_id=""` and `timestamp=0` — `BaseEvent.__post_init__` fills UUID + epoch ms. This is intentional.
- **EVENT_TYPE_REGISTRY**: Auto-populated via `__init_subclass__`. Never manually add entries.
- **Durable publish in production**: Shared manager mode uses `publish()` (durable, Kafka acks + retries). Changed from `fire_and_forget()` to prevent SEBI audit trail gaps (C-10 audit fix). Callers still wrapped in try/except for graceful degradation.
- **Timestamp precision**: Milliseconds since epoch (`int`), not seconds.
- **No event versioning**: Adding fields is safe (optional in dataclass). Removing/renaming breaks deserialization.
- **Protobuf provisioned but NOT compiled**: `proto/` dir has 4 `.proto` files, no generated stubs. JSON path is active.
- **Partition key**: Defaults to `event_id`. Cross-order ordering not guaranteed.
- **TYPE_CHECKING import**: `KafkaProducerManager` imported only under `TYPE_CHECKING` to avoid circular deps.

## Where Events Are Published (forge)

| Location | Event | Trigger |
|----------|-------|---------|
| `gateway.py` | `OrderPlacedEvent` | After all guards pass |
| `fill_tracker.py` | `OrderFilledEvent` | On each fill notification |
| `order_lifecycle.py` | `OrderCancelledEvent`, `OrderRejectedEvent` | On state transition |

**CQRS Status**: Write side (EventPublisher) is ACTIVE. Read side (scribe projection consumer) is READY — activate via `docker compose up -d scribe`.
