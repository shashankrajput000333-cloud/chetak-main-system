# Chetak Trading Platform — Design Pattern Analysis

> **Date**: 2026-02-16
> **Scope**: Full codebase (backend, strategy-engine, feed-processor, worker, simulation, frontend, shared packages)
> **Methodology**: Static analysis of source files, cross-referencing QCLAW architecture intent

---

## Table of Contents

1. [Current Patterns Identified](#1-current-patterns-identified)
2. [Anti-Patterns & Code Smells](#2-anti-patterns--code-smells)
3. [Recommended Pattern Improvements](#3-recommended-pattern-improvements)
4. [Refactoring Recipes](#4-refactoring-recipes)
5. [Trade-off Summary](#5-trade-off-summary)
6. [SOLID Compliance Scorecard](#6-solid-compliance-scorecard)

---

## 1. Current Patterns Identified

### 1.1 Registry Pattern (Open/Closed Principle) ★★★★★

**Where**: Strategy, Execution Adapter, Risk Check, Indicator, Notification Channel registries

The codebase makes excellent use of decorator-based registries to add new capabilities without modifying core code. This is the backbone of the extensibility model.

| Registry | File | Decorator |
|----------|------|-----------|
| Strategies | `packages/chetak-strategies/src/chetak_strategies/registry.py` | `@register_strategy("name")` |
| Execution Adapters | `services/backend/src/oms/execution/base.py` | `@register_execution_adapter("name")` |
| Risk Checks | `services/backend/src/oms/risk/registry.py` | `@register_risk_check` |
| Indicators | `packages/chetak-strategies/src/chetak_strategies/indicators/registry.py` | (indicator registry) |
| Notification Channels | `services/worker/src/notifications/registry.py` | `@register_channel("name")` |

**Assessment**: Well-implemented. Each registry validates that the registered class extends the correct ABC, warns on overwrites, and provides a `get_*` lookup with informative `KeyError` messages. Adheres strongly to OCP.

---

### 1.2 Abstract Base Class / Template Method Pattern ★★★★★

**Where**: Every extension point

The ABC hierarchy is clean and consistent:

| ABC | File | Key Abstract Methods |
|-----|------|---------------------|
| `OMSGateway` | `services/backend/src/oms/gateway_abc.py` | `submit_order`, `cancel_order`, `record_fill`, `get_order`, `get_open_orders` |
| `BrokerExecutionBase` | `services/backend/src/oms/execution/base.py` | `initialize`, `place_order`, `cancel_order`, `get_order_status`, `get_positions`, `get_fills` |
| `BaseStrategy` | `packages/chetak-strategies/src/chetak_strategies/base.py` | `on_start`, `on_tick`, `on_stop` |
| `RiskCheck` | `services/backend/src/oms/risk/registry.py` | `check(order, context)` |
| `BaseProjection` | `packages/chetak-projections/src/chetak_projections/base.py` | `handle_event(event)` |

`BaseStrategy` also uses **Template Method**: `on_signal`, `on_fill`, `on_exit_signal`, `on_eod` all have default implementations that subclasses optionally override. This allows strategies to be as simple or complex as needed.

**Assessment**: Clean ISP compliance. Each ABC defines a narrow, focused interface. The `BrokerExecutionBase` with its lifecycle (`initialize → place/cancel → shutdown`) is particularly well-designed.

---

### 1.3 State Machine Pattern ★★★★☆

**Where**: `services/backend/src/oms/order_lifecycle.py`

```
NEW → SUBMITTED → PARTIAL → FILLED
                ↘ CANCELLED
       ↘ REJECTED
```

The `_VALID_TRANSITIONS` dict defines allowed state transitions. The `transition()` method validates, persists to DB, publishes to Kafka, and notifies via Redis pub/sub.

**Assessment**: Solid foundation but has room for improvement (see Anti-pattern 2.3 below).

---

### 1.4 Circuit Breaker Pattern ★★★★★

**Where**: `packages/chetak-broker-common/src/chetak_broker_common/circuit_breaker.py`

Classic three-state circuit breaker (CLOSED → OPEN → HALF_OPEN → CLOSED) with configurable thresholds. Cleanly separated from business logic.

**Assessment**: Textbook implementation. The time-based automatic OPEN→HALF_OPEN transition in the `state` property is elegant.

---

### 1.5 Repository Pattern (DIP) ★★★★☆

**Where**: `services/backend/src/repositories/`

ABCs in `base.py` define repository interfaces (`OrderRepository`, `StrategyRepository`, etc.). Concrete implementations in `postgres.py` (`PgOrderRepository`, etc.) use `asyncpg`.

The FastAPI `Depends()` system in `services/backend/src/api/deps.py` wires concrete repos at request time:

```python
def get_order_repo(request: Request) -> PgOrderRepository:
    return PgOrderRepository(_pool(request))
```

**Assessment**: Good DIP adherence — logic-layer code depends on ABCs, not `asyncpg`. However, `deps.py` directly imports `Pg*` concrete classes (see Anti-pattern 2.1).

---

### 1.6 Event Sourcing + CQRS ★★★★☆

**Where**: `packages/chetak-events/`, `packages/chetak-projections/`

- **Writes** go to Kafka (`chetak-events` topic) via `EventPublisher`
- **Reads** come from Redis/TimescaleDB projections via `BaseProjection` subclasses
- Event serialization uses `orjson` + `lz4` compression for low latency

**Assessment**: Architecture is sound. The `EventPublisher` correctly implements retry with exponential backoff and async context manager protocol. Projection base class is minimal but sufficient.

---

### 1.7 Strategy Pattern (Behavioral) ★★★★★

**Where**: Smart order routing in `services/backend/src/oms/order_router.py`

`OrderRouter._select_broker()` implements a weighted scoring algorithm across error rate (40%), latency (30%), cost (15%), and capacity (15%). This is a Strategy pattern applied to broker selection.

**Assessment**: Elegant. The `BrokerHealth.score` property encapsulates the ranking logic and is trivially testable.

---

### 1.8 Facade Pattern ★★★★☆

**Where**: `LocalOMSGateway` in `services/backend/src/oms/gateway.py`

The gateway orchestrates `OrderRouter`, `OrderLifecycle`, `FillTracker`, `AlgoRegistryValidator`, `KillSwitch`, and `ReconciliationEngine` behind a single `OMSGateway` interface. External callers only see `submit_order`, `cancel_order`, `record_fill`.

**Assessment**: Good encapsulation. The `configure()` method for wiring dependencies is pragmatic.

---

### 1.9 Observer / Pub-Sub Pattern ★★★★☆

**Where**: Multiple layers

- **Kafka**: `EventPublisher` broadcasts order/position events
- **Redis pub/sub**: `OrderLifecycle` publishes state changes to `orders:state` channel
- **WebSocket**: Frontend `useWebSocket` hook subscribes to real-time updates
- **gRPC streaming**: Feed processor streams ticks to strategy engine

**Assessment**: Multi-transport pub/sub is well-suited for an HFT platform. Each transport serves a different latency/durability trade-off.

---

### 1.10 Chain of Responsibility ★★★★★

**Where**: `RiskPipeline` in `services/backend/src/oms/risk/registry.py`

Risk checks execute in cost-ascending order (cheapest first). The pipeline short-circuits on the first rejection for maximum efficiency. Each `RiskCheck` is independent and composable.

**Assessment**: Textbook CoR with smart optimization (cost-based ordering + fail-fast). The `fail_fast` parameter adds flexibility for audit scenarios.

---

### 1.11 Adapter Pattern ★★★★☆

**Where**: Broker execution adapters (Zerodha, Fyers, Shoonya, Upstox)

Each adapter translates the internal `ManagedOrder` into broker-specific API calls and returns a standardized `BrokerOrderAck`. The uniform interface enables hot-swapping brokers.

**Assessment**: Clean adapter implementation. Each broker adapter is isolated in its own file.

---

### 1.12 Frontend Patterns

| Pattern | Implementation | File |
|---------|---------------|------|
| **State Management (Zustand)** | Lightweight stores per domain | `services/frontend/src/stores/*.ts` |
| **Interceptor Chain** | Auth token injection + CSRF + auto-refresh | `services/frontend/src/api/client.ts` |
| **Token Refresh Queue** | Mutex-like pattern to prevent concurrent refresh | `services/frontend/src/api/client.ts:31-71` |

**Assessment**: The API client's token refresh with queuing is a sophisticated pattern that prevents race conditions during concurrent 401 responses.

---

## 2. Anti-Patterns & Code Smells

### 2.1 Dependency Injection Leak in `deps.py` (Severity: Medium)

**File**: `services/backend/src/api/deps.py`

```python
from ..repositories.postgres import (
    PgOrderRepository, PgStrategyRepository, ...
)

def get_order_repo(request: Request) -> PgOrderRepository:
    return PgOrderRepository(_pool(request))
```

**Problem**: The dependency injection layer directly imports and returns *concrete* PostgreSQL implementations. This violates DIP — the Command layer (endpoints) now transitively depends on `asyncpg`. The return type annotation is `PgOrderRepository` instead of `OrderRepository`.

**Impact**: Swapping PostgreSQL for another database requires modifying `deps.py` + every endpoint's type annotations. Testing requires mocking the concrete class rather than the interface.

---

### 2.2 Inline Import of `time` and `business_metrics` in Hot Path (Severity: Medium)

**File**: `services/backend/src/oms/gateway.py:164,193,301-304`

```python
async def submit_order(self, request: OrderRequest) -> OrderAck:
    ...
    import time as _time                              # line 164
    ...
    from .business_metrics import record_waterfall_phase  # line 193
```

**Problem**: Module-level imports deferred to function body in a latency-critical hot path (`submit_order` is called on every order). While Python caches imported modules, the `import` statement still has per-call overhead for the module lookup. More importantly, it signals unclear dependency boundaries.

**Impact**: Marginal latency penalty. More significantly, it hides dependencies — `time` and `business_metrics` are real dependencies but don't appear at module level.

---

### 2.3 State Machine Without Transition Guards (Severity: Medium)

**File**: `services/backend/src/oms/order_lifecycle.py`

The state machine validates transitions via a simple dict lookup but mixes concerns:

```python
async def transition(self, order_id, from_state, to_state, ...):
    # 1. Validate transition
    # 2. Write to DB
    # 3. Update order status
    # 4. Publish to Kafka
    # 5. Publish to Redis
```

**Problems**:
1. **SRP violation**: One method handles validation, persistence, event publishing, and notification — four distinct responsibilities
2. **No transition guards/actions**: There's no hook to run side-effects on specific transitions (e.g., "on PARTIAL→FILLED, compute final P&L")
3. **Caller must know current state**: `gateway.py` calls `transition(order_id, OrderState.NEW, OrderState.SUBMITTED)` — the caller must track `from_state`, which is error-prone and duplicates state tracking
4. **Silent failure on infrastructure errors**: DB/Kafka/Redis errors are caught and logged but the transition returns `True`, making it appear successful even if persistence failed

---

### 2.4 God Method: `submit_order` (Severity: Medium)

**File**: `services/backend/src/oms/gateway.py:112-231`

`submit_order` is ~120 lines and handles:
1. Kill switch check
2. SEBI algo_id validation
3. Idempotency guard
4. Order creation + waterfall timestamp tracking
5. Broker routing with retry
6. Lifecycle transitions
7. OrderAck construction (duplicated in 4 places)

**Problem**: Violates SRP. Each concern is a candidate for extraction. The method creates `OrderAck` objects in 4 separate code paths with slightly different field combinations, risking inconsistency.

---

### 2.5 Repetitive `_to_record` Boilerplate in Repositories (Severity: Low-Medium)

**File**: `services/backend/src/repositories/postgres.py`

Every repository has a nearly identical `_to_record` static method that manually maps `asyncpg.Record` fields to dataclass fields with `json.loads` for JSON columns:

```python
config=json.loads(row["config"]) if isinstance(row.get("config"), str) else (row.get("config") or {})
```

This pattern is repeated ~50 times across 13 repository classes. The JSON deserialization guard `isinstance(..., str)` is duplicated in every field.

**Problem**: DRY violation. A single change to the JSON handling pattern requires updating dozens of locations.

---

### 2.6 Private Member Access Across Class Boundary (Severity: Medium)

**File**: `services/backend/src/oms/gateway.py:375`

```python
adapter = self._router._adapters.get(broker_name)
```

**Problem**: `LocalOMSGateway.run_reconciliation()` reaches into `OrderRouter._adapters` (private dict). This breaks encapsulation and creates tight coupling. If `OrderRouter` renames or restructures `_adapters`, the gateway breaks.

---

### 2.7 `Any`-Typed Dependencies in `OrderLifecycle` (Severity: Medium)

**File**: `services/backend/src/oms/order_lifecycle.py:47-49`

```python
self._db_pool: Any | None = None
self._kafka: Any | None = None
self._redis: Any | None = None
```

**Problem**: Infrastructure dependencies are typed as `Any`, bypassing type checking entirely. This defeats the purpose of the type system and makes it impossible to verify correct usage without runtime testing.

---

### 2.8 Anemic Zustand Stores (Severity: Low)

**File**: `services/frontend/src/stores/tradingStore.ts`

```typescript
export const useTradingStore = create<TradingState>((set) => ({
  orders: [],
  positions: [],
  setOrders: (orders: Order[]) => set({ orders }),
  setPositions: (positions: Position[]) => set({ positions }),
}));
```

**Problem**: The store is a pure getter/setter with no business logic. It's essentially a global variable with extra steps. There are no computed values, no validation, no derived state. Stores like these provide no benefit over React Query's cache.

---

### 2.9 Pool Resolution via Module-Level Attribute Access (Severity: Medium)

**File**: `services/backend/src/api/deps.py:32-39`

```python
def _pool(request: Request):
    from .. import main as main_module
    pool_db = getattr(main_module, "db", None)
    if pool_db is None or pool_db._pool is None:
        raise _SERVICE_UNAVAILABLE
    return pool_db.pool
```

**Problem**: This uses `getattr` on the `main` module to find a database singleton. This creates an invisible coupling to a specific module-level variable name, bypasses type checking, and accesses `pool_db._pool` (private attribute). If the app's startup order changes, this silently breaks.

---

### 2.10 Duplicated Retry Logic (Severity: Low-Medium)

Exponential backoff retry is independently implemented in at least 3 locations:

| File | Method |
|------|--------|
| `services/backend/src/oms/gateway.py:430-460` | `_route_with_retry` |
| `services/backend/src/oms/order_router.py:149-232` | `route_order` |
| `packages/chetak-events/src/chetak_events/publisher.py:112-149` | `publish` |

Each has slightly different parameters (`max_retries`, `base_delay`, `max_delay`) and different exception handling. There's no shared retry utility.

---

## 3. Recommended Pattern Improvements

### 3.1 Introduce a Generic Registry Base Class

**Pattern**: Generic Abstract Factory + Registry

**Current state**: Five separate registries with nearly identical registration, lookup, and validation logic.

**Recommendation**: Extract a generic `Registry[T]` class:

```python
# packages/chetak-common/src/chetak_common/registry.py
from __future__ import annotations
from typing import TypeVar, Generic
import logging

T = TypeVar("T")
logger = logging.getLogger(__name__)

class Registry(Generic[T]):
    """Generic decorator-based registry for extension points."""

    def __init__(self, name: str, base_class: type[T]) -> None:
        self._name = name
        self._base_class = base_class
        self._entries: dict[str, type[T]] = {}

    def register(self, key: str):
        """Decorator to register an implementation."""
        def decorator(cls: type[T]) -> type[T]:
            if not issubclass(cls, self._base_class):
                raise TypeError(
                    f"{cls.__name__} must extend {self._base_class.__name__}"
                )
            if key in self._entries:
                logger.warning(
                    "%s: overwriting '%s' (%s -> %s)",
                    self._name, key,
                    self._entries[key].__name__, cls.__name__,
                )
            self._entries[key] = cls
            return cls
        return decorator

    def get(self, key: str) -> type[T]:
        if key not in self._entries:
            available = ", ".join(sorted(self._entries)) or "(none)"
            raise KeyError(f"{self._name} '{key}' not found. Available: {available}")
        return self._entries[key]

    def list_all(self) -> dict[str, type[T]]:
        return dict(self._entries)
```

**Usage**:
```python
strategy_registry = Registry("Strategy", BaseStrategy)
register_strategy = strategy_registry.register
get_strategy = strategy_registry.get
```

**Trade-offs**:
- (+) Eliminates ~100 lines of duplicated registry code
- (+) Consistent behavior across all extension points
- (+) Easy to add features (e.g., freeze after startup) in one place
- (-) Slight indirection; developers must understand the generic pattern
- (-) Migration cost across 5+ files

---

### 3.2 State Machine as a First-Class Object

**Pattern**: State Pattern with transition actions

**Recommendation**: Refactor `OrderLifecycle` into a proper state machine with declarative transitions, guards, and actions:

```python
# services/backend/src/oms/state_machine.py
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable, Awaitable, Any

@dataclass(frozen=True)
class Transition:
    from_state: OrderState
    to_state: OrderState
    guard: Callable[[str, dict[str, Any]], bool] | None = None
    action: Callable[[str, OrderState, OrderState], Awaitable[None]] | None = None

class OrderStateMachine:
    """Declarative state machine with guards and actions."""

    def __init__(self, transitions: list[Transition]) -> None:
        self._transitions: dict[tuple[OrderState, OrderState], Transition] = {
            (t.from_state, t.to_state): t for t in transitions
        }
        self._order_states: dict[str, OrderState] = {}

    def current_state(self, order_id: str) -> OrderState:
        return self._order_states.get(order_id, OrderState.NEW)

    async def transition(
        self, order_id: str, to_state: OrderState, context: dict[str, Any] | None = None,
    ) -> bool:
        from_state = self.current_state(order_id)
        key = (from_state, to_state)
        t = self._transitions.get(key)
        if t is None:
            return False
        if t.guard and not t.guard(order_id, context or {}):
            return False
        self._order_states[order_id] = to_state
        if t.action:
            await t.action(order_id, from_state, to_state)
        return True
```

**Trade-offs**:
- (+) Caller no longer needs to know `from_state` — machine tracks it
- (+) Transition-specific side-effects via `action` callbacks
- (+) Guards prevent invalid transitions with business logic
- (+) Declarative: transitions are data, not code
- (-) More upfront complexity
- (-) Need to manage state persistence for the machine itself

---

### 3.3 Extract `OrderAck` Factory

**Pattern**: Factory Method

**Current**: `OrderAck` is constructed in 4+ places in `gateway.py` with different field combinations.

**Recommendation**:

```python
class OrderAckFactory:
    @staticmethod
    def accepted(order_id: str, request: OrderRequest) -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=request.idempotency_key,
            status="accepted",
        )

    @staticmethod
    def rejected(request: OrderRequest, reason: str, order_id: str = "") -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status="rejected",
            reason=reason,
        )
```

**Trade-offs**:
- (+) Eliminates `OrderAck` construction duplication
- (+) Consistent field assignment across all code paths
- (+) Single place to add new fields (e.g., `timestamp`)
- (-) Minor indirection

---

### 3.4 Shared Retry Decorator/Utility

**Pattern**: Decorator / Higher-Order Function

**Recommendation**: Extract a shared async retry utility:

```python
# packages/chetak-common/src/chetak_common/retry.py
from __future__ import annotations
import asyncio
import logging
from typing import TypeVar, Callable, Awaitable

T = TypeVar("T")
logger = logging.getLogger(__name__)

async def async_retry(
    fn: Callable[..., Awaitable[T]],
    *args,
    max_retries: int = 3,
    base_delay: float = 0.1,
    max_delay: float = 2.0,
    retryable: tuple[type[Exception], ...] = (ConnectionError, OSError, asyncio.TimeoutError),
    **kwargs,
) -> T:
    """Execute an async function with exponential backoff retry."""
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return await fn(*args, **kwargs)
        except retryable as exc:
            last_exc = exc
            if attempt < max_retries:
                delay = min(base_delay * (2 ** attempt), max_delay)
                logger.warning(
                    "Retry %d/%d for %s: %s (backoff %.3fs)",
                    attempt + 1, max_retries, fn.__name__, exc, delay,
                )
                await asyncio.sleep(delay)
    raise last_exc  # type: ignore[misc]
```

**Trade-offs**:
- (+) Eliminates 3 independent retry implementations
- (+) Consistent retry semantics across the platform
- (+) Easily testable in isolation
- (-) Less fine-grained control per call site (mitigated by parameters)

---

### 3.5 Record Mapper Abstraction for Repositories

**Pattern**: Data Mapper

**Recommendation**: Eliminate the repetitive `_to_record` + JSON deserialization boilerplate:

```python
# services/backend/src/repositories/mapper.py
from __future__ import annotations
import json
from typing import Any, TypeVar, get_type_hints
from dataclasses import fields

T = TypeVar("T")

def _safe_json_load(value: Any, default: Any = None) -> Any:
    """Safely deserialize a JSON column value."""
    if isinstance(value, str):
        return json.loads(value)
    return value if value is not None else (default if default is not None else {})

def map_record(row: Any, record_cls: type[T], *, json_fields: frozenset[str] = frozenset()) -> T:
    """Map an asyncpg Row to a dataclass, auto-handling JSON columns."""
    kwargs = {}
    for f in fields(record_cls):
        value = row.get(f.name, None)
        if f.name in json_fields:
            value = _safe_json_load(value)
        if value is None and f.default is not ...:
            continue
        kwargs[f.name] = value
    return record_cls(**kwargs)
```

**Trade-offs**:
- (+) Eliminates ~200 lines of repetitive mapping code
- (+) JSON handling is consistent and tested in one place
- (+) Adding a new field to a record only requires updating the dataclass
- (-) Slightly "magical" — explicit field-by-field mapping is more obvious
- (-) May need escape hatches for complex column transformations

---

### 3.6 Fix DI Layer to Return ABCs

**Pattern**: Dependency Inversion Principle (strict)

**Recommendation**: Refactor `deps.py` to return interface types:

```python
# services/backend/src/api/deps.py
from ..repositories.base import OrderRepository, StrategyRepository

def get_order_repo(request: Request) -> OrderRepository:
    from ..repositories.postgres import PgOrderRepository
    return PgOrderRepository(_pool(request))
```

Better yet, use FastAPI's `app.state` to store a factory:

```python
# In app startup:
app.state.repo_factory = PostgresRepoFactory(pool)

# In deps.py:
def get_order_repo(request: Request) -> OrderRepository:
    return request.app.state.repo_factory.order_repo()
```

**Trade-offs**:
- (+) Endpoints depend only on ABCs — true DIP
- (+) Swapping storage backends requires only changing the factory
- (+) Eliminates the `getattr(main_module, "db")` hack
- (-) One more abstraction layer
- (-) Requires factory interface definition

---

### 3.7 Decompose `submit_order` with Pipeline Pattern

**Pattern**: Pipeline / Middleware Chain

**Recommendation**: Break `submit_order` into discrete, testable stages:

```python
class OrderSubmissionPipeline:
    """Processes an order through sequential validation stages."""

    def __init__(self, stages: list[OrderStage]) -> None:
        self._stages = stages

    async def execute(self, request: OrderRequest) -> OrderAck:
        context = OrderContext(request=request)
        for stage in self._stages:
            result = await stage.process(context)
            if result is not None:  # Stage short-circuited
                return result
        return context.build_ack()

# Stages:
# 1. KillSwitchStage
# 2. AlgoValidationStage
# 3. IdempotencyStage
# 4. OrderCreationStage
# 5. BrokerRoutingStage
```

**Trade-offs**:
- (+) Each stage is independently testable
- (+) Easy to add/remove/reorder stages
- (+) Clear SRP per stage
- (-) More files/classes to manage
- (-) Pipeline overhead for what is currently a single method

---

### 3.8 Expose Public API on `OrderRouter` for Adapter Access

**Pattern**: Encapsulation fix (Law of Demeter)

**Recommendation**: Add a public method to `OrderRouter` instead of accessing `_adapters`:

```python
# In OrderRouter:
async def get_broker_positions(self, broker_name: str) -> list[BrokerPosition]:
    adapter = self._adapters.get(broker_name)
    if not adapter:
        return []
    return await adapter.get_positions()

async def get_broker_order_status(self, broker_name: str, broker_order_id: str) -> str | None:
    adapter = self._adapters.get(broker_name)
    if not adapter:
        return None
    return await adapter.get_order_status(broker_order_id)
```

**Trade-offs**:
- (+) Eliminates private member access across class boundary
- (+) `OrderRouter` controls its own encapsulation
- (+) Error handling centralized in router
- (-) Router API surface grows (mitigated by keeping methods focused)

---

## 4. Refactoring Recipes

### Recipe A: Extract Kill Switch Guard (Quick Win)

**Before** (`gateway.py:119-129`):
```python
allowed, ks_reason = self._kill_switch.check_order_allowed()
if not allowed:
    return OrderAck(
        order_id="",
        strategy_id=request.strategy_id,
        symbol=request.symbol,
        idempotency_key=getattr(request, "idempotency_key", "") or "",
        status="rejected",
        reason=ks_reason,
    )
```

**After**:
```python
if ack := self._check_kill_switch(request):
    return ack

# New private method:
def _check_kill_switch(self, request: OrderRequest) -> OrderAck | None:
    allowed, reason = self._kill_switch.check_order_allowed()
    if not allowed:
        return OrderAckFactory.rejected(request, reason)
    return None
```

---

### Recipe B: Type the `OrderLifecycle` Dependencies

**Before** (`order_lifecycle.py:47-49`):
```python
self._db_pool: Any | None = None
self._kafka: Any | None = None
self._redis: Any | None = None
```

**After**:
```python
from typing import Protocol

class EventBus(Protocol):
    async def publish(self, topic: str, event: dict, *, key: str = "") -> None: ...

class PubSubChannel(Protocol):
    async def publish(self, channel: str, message: bytes) -> None: ...

class DBPool(Protocol):
    def acquire(self) -> ...: ...

# In OrderLifecycle:
self._db_pool: DBPool | None = None
self._kafka: EventBus | None = None
self._redis: PubSubChannel | None = None
```

---

### Recipe C: Consolidate JSON Column Handling

**Before** (repeated ~50x in `postgres.py`):
```python
config=json.loads(row["config"]) if isinstance(row.get("config"), str) else (row.get("config") or {})
```

**After** (utility function):
```python
from .mapper import json_col

# In _to_record:
config=json_col(row, "config", default={})
```

Where `json_col` is:
```python
def json_col(row: Any, key: str, default: Any = None) -> Any:
    val = row.get(key)
    if isinstance(val, str):
        return json.loads(val)
    return val if val is not None else (default if default is not None else {})
```

---

## 5. Trade-off Summary

| Recommendation | Effort | Risk | Impact | Priority |
|---------------|--------|------|--------|----------|
| 3.6 Fix DI to return ABCs | Low | Low | High (DIP compliance) | **P0** |
| 3.8 Public API on OrderRouter | Low | Low | Medium (encapsulation) | **P0** |
| Recipe C: JSON column utility | Low | Low | Medium (DRY) | **P1** |
| Recipe A: Extract guards in submit_order | Low | Low | Medium (SRP) | **P1** |
| Recipe B: Type lifecycle deps | Low | Low | Medium (type safety) | **P1** |
| 3.3 OrderAck Factory | Low | Low | Medium (consistency) | **P1** |
| 3.4 Shared retry utility | Medium | Low | Medium (DRY) | **P2** |
| 3.1 Generic Registry base | Medium | Low | Medium (DRY) | **P2** |
| 3.7 Order submission pipeline | High | Medium | High (testability) | **P2** |
| 3.2 State machine refactor | High | Medium | High (correctness) | **P3** |
| 3.5 Record mapper abstraction | Medium | Medium | Medium (DRY) | **P3** |

---

## 6. SOLID Compliance Scorecard

| Principle | Score | Evidence |
|-----------|-------|----------|
| **S** — Single Responsibility | ★★★☆☆ | `submit_order` does too much; `OrderLifecycle.transition` mixes 4 concerns; Repositories are clean |
| **O** — Open/Closed | ★★★★★ | Excellent registry pattern across all extension points; new brokers/strategies/risk checks require zero core changes |
| **L** — Liskov Substitution | ★★★★☆ | ABCs define clear contracts; `BaseStrategy` subclasses are properly substitutable; `OMSGateway` has two implementations (Local, gRPC) |
| **I** — Interface Segregation | ★★★★★ | Narrow, focused ABCs; `BrokerExecutionBase` has exactly the right surface; Risk checks have a single `check()` method |
| **D** — Dependency Inversion | ★★★☆☆ | Good at the architecture level (QCLAW layering); weaker at the wiring level (`deps.py` returns concrete types, `Any`-typed dependencies, module-level `getattr` hacks) |

### Overall Architecture Grade: **B+**

**Strengths**: The QCLAW architecture is well-executed. Extension points via registries are exemplary. The separation between Logic and Adapter layers is genuine (not just organizational). Event sourcing + CQRS is properly implemented.

**Growth Areas**: DIP compliance in the wiring/DI layer, SRP in the OMS hot path, DRY in repository boilerplate, and type safety in lifecycle infrastructure dependencies.
