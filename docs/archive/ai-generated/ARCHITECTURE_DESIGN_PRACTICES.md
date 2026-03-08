> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Architecture Design Best Practices

## Design Principles

### 1. Microservices Architecture
- **Separation of Concerns**: Each service has a single responsibility
- **Independent Deployment**: Services can be deployed independently
- **Scalability**: Scale individual services based on load
- **Technology Diversity**: Use best tool for each service
- **Service Discovery**: Dynamic service resolution (Docker DNS, Kubernetes DNS)
- **Health Checks**: All services expose health endpoints for monitoring

### 2. Domain-Driven Design (DDD)
- **Bounded Contexts**: Clear boundaries between domains
  - Trading Domain: Orders, Positions, Strategies
  - Market Data Domain: Quotes, Historical Data
  - Risk Domain: Protection, Limits, Monitoring
  - Authentication Domain: Users, Sessions, Tokens
- **Ubiquitous Language**: Consistent terminology across codebase
- **Aggregates**: Order, Position, Strategy as aggregates

### 3. Clean Architecture Layers

```
┌─────────────────────────────────────┐
│     Presentation Layer (API)        │
│  FastAPI endpoints, WebSockets      │
└──────────────┬──────────────────────┘
               │
┌──────────────▼──────────────────────┐
│     Application Layer (Services)     │
│  Business logic, Use cases          │
└──────────────┬──────────────────────┘
               │
┌──────────────▼──────────────────────┐
│     Domain Layer (Core)              │
│  Entities, Value Objects, Interfaces │
└──────────────┬──────────────────────┘
               │
┌──────────────▼──────────────────────┐
│     Infrastructure Layer             │
│  Brokers, Database, External APIs    │
└─────────────────────────────────────┘
```

### 3a. QCLAW Architecture

**QCLAW (Quantitative Command-Logic-Adapter-Worker)** is our implementation of Clean Architecture for quantitative trading systems:

```
Q-Command  → Market Interface (API, gRPC, FIX gateway, compliance)
Q-Logic    → Alpha Generation & Risk (pure functions, event sourcing)
Q-Adapter  → Market Connectivity (brokers, databases, event store)
Q-Worker   → Analytics & Compliance (async tasks, regulatory reporting)
```

**Critical Rule**: Q-Logic layer has ZERO infrastructure imports.

**Enhancements**:
- Event Sourcing (Kafka event store, complete audit trail)
- CQRS (optimized read/write separation)
- SEBI Compliance (algo ID tagging, OTR monitoring)
- Low Latency (< 2ms tick-to-trade target)

```
Command  → API endpoints, gRPC handlers
           Parse input, delegate to Logic, format response
           Keep handlers thin (< 15 lines of business logic)

Logic    → Business rules, pure functions
           ZERO infrastructure imports (no asyncpg, redis, aiokafka, grpc, httpx)
           All core domain logic lives here
           Examples: oms/*.py, risk/*.py, *engine.py

Adapter  → DB repos, Redis, Kafka, broker SDKs
           Translate between Logic layer and external systems
           Examples: repositories/*.py, broker_adapters/*.py

Worker   → Celery tasks, background loops
           Orchestrate long-running operations
           Examples: tasks/*.py, background jobs
```

**Critical Rule**: Logic layer must have ZERO imports from infrastructure packages.

### 4. SOLID Principles

#### Single Responsibility Principle
- Each class/module has one reason to change
- `BaseBroker`: Only broker communication
- `OrderProtection`: Only order validation
- `BacktestEngine`: Only backtesting logic

#### Open/Closed Principle
- Open for extension, closed for modification
- Broker abstraction allows adding new brokers without changing existing code
- Strategy pattern allows new strategies without modifying engine

#### Liskov Substitution Principle
- All broker implementations are substitutable
- Any broker can replace another without breaking functionality

#### Interface Segregation Principle
- Small, focused interfaces
- `BaseBroker` interface is minimal and focused
- Separate interfaces for different concerns

#### Dependency Inversion Principle
- Depend on abstractions, not concretions
- Depend on `BaseBroker`, not `ZerodhaBroker`
- Dependency injection for testability

### 5. Design Patterns Used

#### Adapter Pattern
- Broker adapters convert broker-specific APIs to unified interface
- Each broker (Zerodha, Fyers, etc.) is an adapter

#### Strategy Pattern
- Trading strategies are pluggable
- Backtesting engine accepts any strategy function
- Easy to add new strategies

#### Registry Pattern
- **Extension mechanism**: Add new capabilities without modifying core code
- **Decorator-based registration**: `@register_strategy("name")`, `@register_indicator("name")`, `@register_execution_adapter("name")`, `@register_channel("name")`
- **Centralized discovery**: All registered components discoverable at runtime
- **No manual factory editing**: Registries auto-populate on import

#### Observer Pattern
- WebSocket streams for real-time updates
- Monitoring system observes order executions
- Event-driven architecture

#### Circuit Breaker Pattern
- Prevents cascading failures
- Automatic recovery after timeout
- Protects system from broker failures

#### Retry Pattern
- Exponential backoff retry
- Configurable retry strategies
- Prevents transient failures

### 6. Event-Driven Architecture

```
Order Placed Event
    ↓
Order Protection Check
    ↓
Broker Execution
    ↓
Order Filled Event
    ↓
Position Update
    ↓
P&L Calculation
    ↓
Monitoring Update
```

### 7. CQRS (Command Query Responsibility Segregation)

**Note**: CQRS is NOT currently implemented. The system uses standard REST CRUD patterns. CQRS is a future consideration for read/write optimization.

**Commands (Write)** - Future:
- Place Order
- Cancel Order
- Update Strategy

**Queries (Read)** - Future:
- Get Positions
- Get Orders
- Get Performance Metrics

### 8. API Design Best Practices

#### RESTful Principles
- Resource-based URLs
- HTTP verbs (GET, POST, PUT, DELETE)
- Status codes (200, 201, 400, 404, 500)
- JSON responses

#### Versioning
- URL versioning: `/api/v1/`
- Backward compatibility
- Deprecation strategy

#### Pagination
- Limit and offset for large datasets
- Cursor-based pagination for real-time data

#### Filtering & Sorting
- Query parameters for filtering
- Standardized sort syntax

### 9. Database Design

#### Normalization
- 3NF normalization
- Separate tables for different entities
- Foreign key relationships

#### Indexing Strategy
- Index on frequently queried columns
- Composite indexes for common queries
- Time-based indexes for time-series data

#### Partitioning
- Partition historical data by date
- Partition by instrument for large datasets

### 10. Caching Strategy

#### Multi-Level Caching
1. **L1 Cache**: In-memory (Redis)
   - Recent orders
   - Active positions
   - Market quotes

2. **L2 Cache**: Application cache
   - Strategy parameters
   - Instrument metadata

3. **L3 Cache**: Database query cache
   - Historical data
   - Static reference data

#### Cache Invalidation
- Time-based expiration
- Event-based invalidation
- Manual invalidation for critical updates

### 11. Error Handling Strategy

#### Error Hierarchy
```
BaseException
├── SystemError (unrecoverable)
├── BusinessError (recoverable)
│   ├── ValidationError
│   ├── OrderError
│   └── BrokerError
└── TransientError (retryable)
```

#### Error Response Format
```json
{
  "error": {
    "code": "ORDER_REJECTED",
    "message": "Order value exceeds limit",
    "details": {...},
    "timestamp": "2024-01-15T10:30:00Z"
  }
}
```

### 12. Security Architecture

#### Defense in Depth
1. **Network Layer**: Firewall, VPN
2. **Application Layer**: Authentication, Authorization
3. **Data Layer**: Encryption at rest
4. **Transport Layer**: TLS/SSL

#### Authentication & Authorization
- JWT tokens for stateless auth
- Role-Based Access Control (RBAC)
- API key management
- OAuth2 for broker connections

#### Data Protection
- Encryption for sensitive data
- Secrets management (AWS Secrets Manager)
- Audit logging for all operations

### 13. Scalability Patterns

#### Horizontal Scaling
- Stateless API servers
- Load balancing
- Database read replicas
- Redis cluster

#### Vertical Scaling
- Optimize for single-server performance
- Efficient algorithms
- Memory optimization

#### Async Processing
- Background tasks for heavy operations
- Message queues for async operations
- WebSocket for real-time updates

### 14. Monitoring & Observability

#### Three Pillars
1. **Metrics**: Prometheus metrics
2. **Logs**: Structured logging
3. **Traces**: Distributed tracing

#### Health Checks
- Liveness probe: Is service running?
- Readiness probe: Is service ready?
- Startup probe: Is service starting?

### 15. Testing Strategy

#### Test Pyramid
```
        /\
       /  \     E2E Tests (Few)
      /____\
     /      \   Integration Tests (Some)
    /________\
   /          \ Unit Tests (Many)
  /____________\
```

#### Test Types
- **Unit Tests**: Fast, isolated
- **Integration Tests**: Test interactions
- **E2E Tests**: Full system tests
- **Performance Tests**: Load, stress testing

## Indian Market Specific Customizations

### 1. Broker Integration
- Support for Indian brokers (Zerodha, Fyers, Upstox, Shoonya)
- 4 broker adapters implemented in `services/feed-processor/src/broker_adapters/`
- NSE/BSE exchange support
- Indian market timings (9:15 AM - 3:30 PM IST)
- Expiry date handling for F&O

### 2. Instrument Handling
- `IndianMarketCalendar` implementation at `packages/chetak-models/src/chetak_models/market_calendar.py`
- `instruments` table in TimescaleDB with NSE/BSE symbols
- F&O contract naming conventions
- Index spot prices
- Option strike selection (ATM, ITM, OTM)

### 3. Regulatory Compliance
- SEBI regulations
- Margin requirements
- Position limits
- Reporting requirements

### 4. Market Data
- Indian market data formats
- Tick-by-tick data handling
- Historical data from Indian exchanges
- Real-time feeds from Indian brokers

### 5. Trading Rules
- Indian market order types
- Product types (MIS, CNC, NRML)
- Validity (DAY, IOC, FOK)
- Settlement cycles

## Learning from Experimentation Repos

### Inspiration Sources

These open-source projects inspired our design but were adapted for Indian markets:

#### Freqtrade
- **Inspiration**: Strategy framework, backtesting engine, event-driven architecture

#### Jesse
- **Inspiration**: Clean strategy interface, performance metrics

#### Hummingbot
- **Inspiration**: Market making strategies, order book handling

#### Backtrader
- **Inspiration**: Backtesting framework design

**Note**: These are reference inspirations only. All implementations are custom-built for Chetak's Indian market requirements.

## Architecture Decision Records (ADRs)

ADRs are stored in `docs/adr/` directory.

### ADR-001: QCLAW Architecture
**Decision**: QCLAW (Quantitative Command-Logic-Adapter-Worker) layering
**Rationale**: Clear separation of concerns, testability, maintainability
**File**: `docs/adr/ADR-001-claw-architecture.md`

### ADR-002: Registry Pattern
**Decision**: Registry pattern for extensibility
**Rationale**: Add strategies, indicators, brokers without modifying core
**File**: `docs/adr/ADR-002-registry-pattern.md`

### ADR-003: PostgreSQL vs MongoDB (Reference)
**Decision**: PostgreSQL
**Rationale**: ACID compliance, relational data, proven reliability
**Status**: File does not exist yet

### ADR-004: Redis vs Memcached (Reference)
**Decision**: Redis
**Rationale**: Rich data structures, pub/sub, persistence
**Status**: File does not exist yet

### ADR-005: Broker Abstraction Layer (Reference)
**Decision**: Adapter pattern with unified interface
**Rationale**: Easy to add brokers, maintainable, testable
**Status**: File does not exist yet

## Performance Targets

- **API Response**: < 100ms (p95)
- **Order Execution**: < 50ms (HFT mode)
- **Backtesting**: 1000x real-time
- **Database Queries**: < 10ms
- **WebSocket Latency**: < 10ms

## Future Architecture Considerations

1. **Event Sourcing**: For audit trail
2. **CQRS**: Separate read/write models
3. **GraphQL**: Flexible API queries
4. **Service Mesh**: Istio for microservices
5. **Kubernetes**: Container orchestration

## Current Implementation Status

### Implemented
- ✅ Microservices architecture (9 pods/services)
- ✅ QCLAW layering
- ✅ Registry pattern
- ✅ gRPC inter-service communication (feed-processor ↔ strategy-engine)
- ✅ Prometheus + Grafana monitoring
- ✅ OpenTelemetry tracing
- ✅ Indian market calendar and instruments

### Planned
- ⏳ CQRS implementation
- ⏳ Event Sourcing
- ⏳ GraphQL API
- ⏳ Kubernetes orchestration
- ⏳ Service Mesh (Istio)
