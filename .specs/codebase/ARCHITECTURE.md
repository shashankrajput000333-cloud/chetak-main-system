# Architecture

**Pattern:** Microservices (15 containers) with Event Sourcing + CQRS, governed by QCLAW layering

## High-Level Structure

```
┌─────────────────────────────────────────────────────────────────┐
│  visor (React SPA)  ←→  forge (FastAPI OMS/API)                │
│         :3000               :8000                               │
├─────────────────────────────────────────────────────────────────┤
│  scout (Feed Processor)  ──gRPC──→  brain (Strategy Engine)    │
│    :50051 :8001                        :8002                    │
├─────────────────────────────────────────────────────────────────┤
│  rider (Celery)  guru (ML)  scribe (Projections)  sentinel     │
│    :9100           :9100       :9101             :9102          │
├─────────────────────────────────────────────────────────────────┤
│  vault (TimescaleDB)   pulse (Redis)   herald (Kafka)          │
│    :5432                 :6379           :9092                   │
├─────────────────────────────────────────────────────────────────┤
│  watchtower (Prometheus)  mirror (Grafana)  tracer (Tempo)     │
│    :9090                    :3001             :4317              │
└─────────────────────────────────────────────────────────────────┘
```

## QCLAW Architecture Pattern

Every service follows **QCLAW** (Quantitative Command-Logic-Adapter-Worker):

| Layer | Responsibility | Import Rules |
|-------|---------------|--------------|
| **Q-Command** | API endpoints, gRPC handlers | May import Logic + Adapter |
| **Q-Logic** | Alpha generation, risk checks, pure math | ZERO infra imports (no redis, kafka, asyncpg, grpc) |
| **Q-Adapter** | Redis, DB, Kafka, broker SDK wrappers | Implements ABCs defined by Logic |
| **Q-Worker** | Celery tasks, Kafka consumers, projections | May import Adapter |

**Enforcement:** Pre-commit hook blocks infra imports in Logic layer files.

## Identified Patterns

### Guard Chain (OMS)
**Location:** `services/backend/src/oms/gateway.py`
**Purpose:** Sequential validation of every order submission
**Implementation:** Each guard is a private method returning `OrderAck | None`. First non-None rejection wins.
**Chain:** kill_switch → algo_id → idempotency → risk_layer3 → risk_pipeline → quantity → wash_trade → broker_rate_limit → margin_simulator → routing

### Registry Pattern (Extensibility)
**Location:** `packages/chetak-config-common/src/chetak_config_common/registry.py`
**Purpose:** Plugin-style registration of strategies, indicators, brokers, risk checks
**Implementation:** Generic `Registry[T]` class with `@register_*` decorators
**Example:** `@register_strategy("ema_crossover")` in `packages/chetak-strategies/`

### DDD Service Decomposition (Engine)
**Location:** `services/strategy-engine/src/services/`
**Purpose:** engine.py is a thin facade (~480 lines) delegating to 5 focused services
**Services:** TickEvaluationService, SignalService, FillProcessingService, StrategyLifecycleService, PositionRecoveryService

### Event Sourcing (Write Path)
**Location:** `services/backend/src/oms/` (gateway, fill_tracker, order_lifecycle)
**Purpose:** Source of truth is Kafka. DB is a projection.
**Implementation:** `EventPublisher` publishes to `trading.events.*` topics. Fire-and-forget via `asyncio.create_task()`.

### Factory Method (OrderAck)
**Location:** `services/backend/src/oms/models.py`
**Purpose:** Consistent order acknowledgement creation
**Implementation:** `OrderAckFactory.accepted()`, `.rejected()`, `.cancelled()`, `.duplicate()`

## Data Flow

### Order Flow
```
Strategy.on_tick() → Signal → SignalService.handle_signal()
  → ML penalty + regime sizing + correlation penalty + algo_id stamp
  → OrderPublisher → Redis `orders:new`
  → RedisOrderSubscriber (forge) → LocalOMSGateway.submit_order()
    → 10-step guard chain → OrderRouter → BrokerAdapter
  → OrderLifecycle state machine → Redis `orders:ack`
  → Broker fill → `orders:updates` → FillTracker → Redis `orders:fill`
  → OrderPublisher._process_fill() → PositionManager.on_fill()
```

### Tick Flow
```
Broker WebSocket → BrokerAdapter.on_tick() → NormalizedTick → tick_queue
  → Processor → TieredDispatcher:
    → gRPC StreamTicks (brain), Kafka `market-data.ticks`, Redis DB 1
  → GrpcTickConsumer (brain) → TickEvaluationService:
    → Load shedding → SharedIndicators → RegimeDetector → CorrelationMonitor
    → ML safety (drift/anomaly) → Per-strategy eval → Signals
```

### Daily Lifecycle
```
DailyOrchestrator (IST hours):
  PRE_MARKET(08:30) → reset counters, DB reload, warmup
  PRE_OPEN(09:00) → position recovery, tick subscription
  MARKET_OPEN(09:15) → activate strategies
  EOD(15:30) → record PnL, squareoff, flush journals
  POST_MARKET(16:00) → deactivate, position snapshot v2
  OVERNIGHT(16:30) → summary, cleanup
```

## Code Organization

**Approach:** Service-based with shared packages (monorepo)

**Module boundaries:**
- 7 deployable services in `services/`
- 11 shared packages in `packages/` (installed via deps-base Docker image)
- Shared packages NEVER in service `requirements.txt` (pre-installed in `/install` prefix)
- Each service has its own `Dockerfile`, `requirements/`, `tests/`, `src/`
