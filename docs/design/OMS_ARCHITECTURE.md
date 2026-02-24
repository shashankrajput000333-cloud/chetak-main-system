# Chetak Order Management System -- Detailed Architecture Document

> **Implementation Status (2026-02-16):** OMS is implemented in Pod 5 (Backend). Modules: gateway, models, redis_subscriber, book_publisher, slippage_monitor, risk_layer3, health, metrics. 10 OMS-specific tests + 15 endpoint unit tests + 13 integration tests passing. **Hardened (Wave 1):** fill_tracker wrapped in atomic transaction with row-level locking; idempotency_key deduplication active in gateway; SQL injection prevented via column allowlists.

> **Version 2.0 (QCLAW)** | Pod 5 (co-located, separable) | Event-Sourced Order Lifecycle | 2026-02-16

> [!IMPORTANT]
> **Current Architecture (Feb 2026)**:
> - **Write Path**: Strategy Engine publishes orders via Redis pub/sub (`orders:new`). OMS (`LocalOMSGateway`) processes them and writes directly to TimescaleDB.
> - **Algo ID Enforcement**: Every `OrderRequest` MUST include a valid `algo_id`. Orders without `algo_id` are rejected.
> - **OTR Monitoring**: The `worker-compliance` service monitors Order-to-Trade Ratio per algo_id. Alert threshold: OTR > 50.
> - **Position Reads**: Redis snapshots (from `PositionReporter`) for real-time, TimescaleDB for historical.
>
> **Future Architecture (Not Yet Integrated)**:
> The `chetak-events` and `chetak-projections` packages are built and tested but NOT YET wired into the live order path. When integrated: `OMSGateway.place_order()` will publish events to Kafka, and reads will use CQRS projections maintained by `worker-projection`.

---

## Document Control

| Version | Date       | Author           | Changes |
|---------|------------|------------------|---------|
| 1.0     | 2026-02-10 | System Architect | Initial specification: PyLimitBook-inspired data structures, OMSGateway dual-mode interface, order lifecycle, smart routing, advanced orders, fill tracking, Layer 3 risk, gRPC proto, book state publisher, separation guide |
| 1.1     | 2026-02-16 | System Architect | Technical spec enrichment: Database DDL, Error Handling Matrix, Concurrency Model, Security Considerations, Latency Budget, Prometheus metrics table |

**Companion Documents:**
- `SYSTEM_ARCHITECTURE.md` -- 10-pod topology, OMS overview (Section 9), Pod 5 module boundaries (Section 14.5)
- `STRATEGY_ENGINE_ARCHITECTURE.md` -- Pod 6 order publishing, OrderFlowFeatures
- `STRATEGY_ORCHESTRATOR_ARCHITECTURE.md` -- Broker selection, strategy deployment
- `MARKET_DATA_FEED_ARCHITECTURE.md` -- Tick normalization, broker adapters
- `DOMAIN_ANALYSIS.md` -- DDD bounded contexts, OrderMapper rationale (Issue M2), shared packages
- `IMPLEMENTATION_BLUEPRINT.md` -- File-by-file module layout, shared packages directory

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Design Principles](#2-design-principles)
3. [High-Level Design (HLD)](#3-high-level-design-hld)
4. [OMSGateway Interface (Separability Layer)](#4-omsgateway-interface-separability-layer)
5. [Core Data Models](#5-core-data-models)
6. [Order Book Data Structures (PyLimitBook-Inspired)](#6-order-book-data-structures-pylimitbook-inspired)
7. [Order Lifecycle State Machine](#7-order-lifecycle-state-machine)
8. [Smart Order Routing](#8-smart-order-routing)
9. [Advanced Order Engine](#9-advanced-order-engine)
10. [Fill Tracking & Slippage](#10-fill-tracking--slippage)
11. [Layer 3 Risk Checks](#11-layer-3-risk-checks)
12. [Book State Publisher](#12-book-state-publisher)
13. [Communication Layer](#13-communication-layer)
14. [gRPC Proto Definition (Future Split)](#14-grpc-proto-definition-future-split)
15. [Configuration Reference](#15-configuration-reference)
16. [Prometheus Metrics](#16-prometheus-metrics)
17. [Health & Observability](#17-health--observability)
18. [Module Layout](#18-module-layout)
19. [Sequence Diagrams](#19-sequence-diagrams)
20. [Pod Extraction Guide](#20-pod-extraction-guide)
21. [Implementation Checklist](#21-implementation-checklist)
22. [Appendix: Decision Log](#22-appendix-decision-log)
23. [Database Schema DDL](#23-database-schema-ddl)
24. [Error Handling Matrix](#24-error-handling-matrix)
25. [Concurrency & Threading Model](#25-concurrency--threading-model)
26. [Security Considerations](#26-security-considerations)
27. [Latency Budget](#27-latency-budget)

---

## 1. Executive Summary

The Order Management System (OMS) is the order routing, lifecycle tracking, and fill management component of the Chetak Trading Platform. It currently runs **co-located inside Pod 5** (Backend API + Strategy Orchestrator + OMS) but is designed from day one as a **separable module** that can be extracted into its own pod via a single environment variable toggle -- enforcing Design Principle P5.

### Key Numbers

| Metric | Target | Notes |
|--------|--------|-------|
| Order placement latency (OMS internal) | <5ms | Routing decision + broker API call excluded |
| OMS -> Broker API latency | 50-200ms | Network to broker, varies by broker |
| Cancel/modify lookup | O(1) | Via `order_map` dict |
| Best bid/ask query | O(1) | Cached, invalidated on mutation |
| Max concurrent managed orders | 10,000 | Across all strategies and symbols |
| Max symbols tracked in book | 5,000 | Aligned with Pod 4 capacity |
| Advanced order types | 7 | Market, Limit, Bracket, Cover, GTT, Iceberg, TWAP |
| Supported brokers | 4 | Fyers, Zerodha, Upstox, Shoonya |

### Design Goals

1. **Separable by configuration** -- `OMS_MODE=local` (in-process) or `OMS_MODE=remote` (gRPC to separate pod). Zero code changes.
2. **O(1) order operations** -- PyLimitBook-inspired data structures for cancel, modify, and status lookup.
3. **Decimal arithmetic** -- All prices use `Decimal` type throughout the order path (`OrderRequest.price`, `OrderFill.fill_price`, `Position.avg_entry_price`). DB storage converts to integer paisa for the `fills.fill_price_paisa` column only.
4. **Book state for ML** -- Publish bid/ask volume, spread, and imbalance to Redis for Pod 6 `OrderFlowFeatures`.
5. **Broker-agnostic** -- `BaseBroker` ABC abstracts all 4 broker APIs behind a uniform interface.
6. **Layer 3 risk** -- Rate limiting, capital checks, and broker health checks before every broker call.

---

## 2. Design Principles

**P1: OMSGateway is the only entry point**
All consumers (FastAPI routes, Orchestrator, webhooks, Redis subscriber) call OMS through the `OMSGateway` abstract interface. No direct access to OMS internals.

**P2: Decimal prices throughout**
Prices are `Decimal` in all core models (`OrderRequest`, `OrderFill`, `Position`). Only the DB `fills` table stores `fill_price_paisa` as integer for historical queries. This preserves exact precision across the entire order path while allowing efficient DB indexing.

**P3: Order state is authoritative in-memory, persisted asynchronously**
The OMS `order_map` is the source of truth for order state. TimescaleDB writes happen asynchronously (fire-and-forget) and serve as audit trail and recovery source.

**P4: Broker adapters travel with OMS**
When OMS splits into its own pod, the `brokers/` directory goes with it. The Backend API communicates with brokers exclusively through `OMSGateway`.

**P5: Redis pub/sub is the Engine interface**
Pod 6 (Strategy Engine) communicates with OMS via Redis channels (`orders:new`, `orders:ack`, `orders:fill`). This is already network-transparent and requires zero changes when OMS splits.

**P6: Observable by default**
Every order placement, cancellation, fill, rejection, and routing decision emits Prometheus metrics and structured logs.

---

## 3. High-Level Design (HLD)

### 3.1 System Context

```
                    ┌─────────────────────────────────────────────────────┐
                    │                   OMS Module                        │
  Pod 6 (Engine)    │                                                     │
  ┌───────────┐     │  Redis       ┌──────────────┐                      │
  │ OrderPub  │──pub│──sub───────> │ RedisOrderSub│                      │
  │ orders:new│     │              └──────┬───────┘                      │
  └───────────┘     │                     │                              │
                    │                     ▼                              │
  Pod 5 (API)       │  ┌──────────────────────────────┐                  │
  ┌───────────┐     │  │        OMSGateway             │                  │
  │ FastAPI   │─────│─>│  (ABC: local or gRPC)         │                  │
  │ /orders/* │     │  └──────────────┬───────────────┘                  │
  └───────────┘     │                 │                                  │
                    │                 ▼                                  │
  Orchestrator      │  ┌──────────────────────────────┐                  │
  ┌───────────┐     │  │        OMS Core               │                  │
  │ BrokerSel │─────│─>│  ├─ OrderRouter               │                  │
  └───────────┘     │  │  ├─ OrderLifecycle            │                  │
                    │  │  ├─ OrderBook (per symbol)    │                  │
  Webhooks          │  │  ├─ AdvancedOrderEngine       │                  │
  ┌───────────┐     │  │  ├─ FillTracker               │                  │
  │ /webhooks │─────│─>│  ├─ SlippageMonitor           │                  │
  └───────────┘     │  │  └─ RiskLayer3                │                  │
                    │  └──────────────┬───────────────┘                  │
                    │                 │                                  │
                    │                 ▼                                  │
                    │  ┌──────────────────────────────┐                  │
                    │  │      Broker Adapters          │                  │
                    │  │  Fyers │ Zerodha │ Upstox │   │                  │
                    │  │  Shoonya │ MockBroker         │                  │
                    │  └──────────────┬───────────────┘                  │
                    │                 │                                  │
                    │                 ▼                                  │
                    │  ┌──────────────────────────────┐                  │
                    │  │    External Broker APIs       │                  │
                    │  └──────────────────────────────┘                  │
                    │                                                     │
                    │  Outputs:                                           │
                    │  ├─ Redis pub/sub: orders:ack, orders:fill → Pod 6 │
                    │  ├─ Redis SET: oms:book:* → Pod 6 OrderFlowFeatures│
                    │  ├─ Kafka: order.events → Pod 7 (audit)            │
                    │  └─ Prometheus: /metrics                            │
                    └─────────────────────────────────────────────────────┘
```

### 3.2 Technology Stack

| Area | Technology | Version | Purpose |
|------|-----------|---------|---------|
| Language | Python 3.12+ | 3.12+ | Async-first with type hints |
| Price Tree | sortedcontainers | 2.4+ | `SortedDict` for price-level tree (pure Python, faster than bintrees) |
| Validation | Pydantic v2 | 2.5+ | Config, request/response validation |
| IPC (Engine) | Redis pub/sub | redis-py 5.0+ | Orders from Pod 6, fills/acks back |
| IPC (API) | In-process / gRPC | grpcio 1.60+ | Local call or network call (dual-mode) |
| JSON | orjson | 3.9+ | Fast order/fill serialisation |
| DB (async) | asyncpg | 0.29+ | Order persistence, audit trail |
| Broker SDKs | fyers-apiv3, kiteconnect, upstox-python-sdk, NorenRestApiPy | Latest | Broker API calls |
| Metrics | prometheus_client | Latest | Counters, histograms, gauges |

---

## 4. OMSGateway Interface (Separability Layer)

### 4.1 Abstract Interface

**File:** `oms/gateway.py`

```python
from abc import ABC, abstractmethod
from typing import Optional

class OMSGateway(ABC):
    """Single entry point for all OMS operations.
    Two implementations: LocalOMSGateway (in-process) and GrpcOMSGateway (remote).
    Toggled via OMS_MODE environment variable."""

    # ── Order Operations ────────────────────────────────
    @abstractmethod
    async def place_order(self, request: PlaceOrderRequest) -> PlaceOrderResponse: ...

    @abstractmethod
    async def cancel_order(self, order_id: str) -> CancelOrderResponse: ...

    @abstractmethod
    async def modify_order(self, order_id: str, modifications: ModifyOrderRequest) -> ModifyOrderResponse: ...

    # ── Advanced Orders ─────────────────────────────────
    @abstractmethod
    async def place_bracket_order(self, request: BracketOrderRequest) -> BracketOrderResponse: ...

    @abstractmethod
    async def place_cover_order(self, request: CoverOrderRequest) -> CoverOrderResponse: ...

    @abstractmethod
    async def place_gtt_order(self, request: GTTOrderRequest) -> GTTOrderResponse: ...

    @abstractmethod
    async def place_iceberg_order(self, request: IcebergOrderRequest) -> IcebergOrderResponse: ...

    @abstractmethod
    async def place_twap_order(self, request: TWAPOrderRequest) -> TWAPOrderResponse: ...

    # ── Query Operations ────────────────────────────────
    @abstractmethod
    async def get_order(self, order_id: str) -> OrderDetail: ...

    @abstractmethod
    async def get_orders(self, filters: OrderFilters) -> list[OrderSummary]: ...

    @abstractmethod
    async def get_positions(self) -> list[PositionSummary]: ...

    @abstractmethod
    async def get_book_state(self, symbol: str) -> BookSnapshot: ...

    # ── Position Management ─────────────────────────────
    @abstractmethod
    async def square_off(self, symbol: str, strategy_id: Optional[str] = None) -> SquareOffResponse: ...

    @abstractmethod
    async def square_off_all(self) -> SquareOffResponse: ...

    # ── Health ──────────────────────────────────────────
    @abstractmethod
    async def health_check(self) -> OMSHealthStatus: ...
```

### 4.2 LocalOMSGateway (In-Process Mode)

```python
class LocalOMSGateway(OMSGateway):
    """Direct in-process calls to OMS core. Zero network overhead.
    Used when OMS_MODE=local (default, co-located in Pod 5)."""

    def __init__(self, oms_core: OMSCore):
        self._core = oms_core

    async def place_order(self, request: PlaceOrderRequest) -> PlaceOrderResponse:
        return await self._core.place_order(request)

    async def cancel_order(self, order_id: str) -> CancelOrderResponse:
        return await self._core.cancel_order(order_id)

    # ... direct delegation for all methods
```

### 4.3 GrpcOMSGateway (Remote Mode)

```python
class GrpcOMSGateway(OMSGateway):
    """gRPC client stub for remote OMS pod.
    Used when OMS_MODE=remote (future: OMS extracted to Pod 5b)."""

    def __init__(self, address: str):
        self._channel = grpc.aio.insecure_channel(address)
        self._stub = OMSServiceStub(self._channel)

    async def place_order(self, request: PlaceOrderRequest) -> PlaceOrderResponse:
        proto_request = to_proto(request)
        proto_response = await self._stub.PlaceOrder(proto_request)
        return from_proto(proto_response)

    # ... gRPC delegation for all methods
```

### 4.4 Factory

```python
def create_oms_gateway(config: OMSConfig, oms_core: OMSCore | None = None) -> OMSGateway:
    """Factory: create the appropriate gateway based on OMS_MODE."""
    if config.oms_mode == "local":
        assert oms_core is not None, "OMSCore required for local mode"
        return LocalOMSGateway(oms_core)
    elif config.oms_mode == "remote":
        return GrpcOMSGateway(config.oms_grpc_address)
    else:
        raise ValueError(f"Unknown OMS_MODE: {config.oms_mode}")
```

**Key design:** The `OMSGateway` is injected into FastAPI via dependency injection (`app.state.oms_gateway`). All API routes, the Orchestrator, and webhook handlers consume this single dependency. When `OMS_MODE` changes, only the factory output changes -- no code changes anywhere.

---

## 5. Core Data Models

**File:** `oms/models.py`

### 5.1 Price Representation

```python
PRICE_MULTIPLIER = 100  # 1 unit = ₹0.01 (paisa)

def to_paisa(price: float) -> int:
    """Convert float price to integer paisa. ₹2456.75 → 245675"""
    return round(price * PRICE_MULTIPLIER)

def from_paisa(paisa: int) -> float:
    """Convert integer paisa back to float. 245675 → ₹2456.75"""
    return paisa / PRICE_MULTIPLIER
```

**Why integer prices?** (Adopted from PyLimitBook `tick.py` `convert_price()`)
- Eliminates `2456.75 != 2456.7500000001` float comparison bugs
- Integer comparison is 3-5x faster than float comparison
- NSE tick size is ₹0.05 → 5 paisa units (always integer)
- All internal OMS operations use paisa; conversion happens only at API boundary

### 5.2 Order Models

```python
class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"

class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    SL = "SL"
    SL_M = "SL_M"

class ProductType(str, Enum):
    MIS = "MIS"       # Intraday
    CNC = "CNC"       # Delivery
    NRML = "NRML"     # Normal (F&O)

class OrderStatus(str, Enum):
    NEW = "new"                     # Created, not yet submitted
    SUBMITTED = "submitted"         # Sent to broker
    ACCEPTED = "accepted"           # Broker accepted
    PARTIALLY_FILLED = "partial"    # Some fills received
    FILLED = "filled"               # Fully filled
    CANCELLED = "cancelled"         # User/system cancelled
    REJECTED = "rejected"           # Broker rejected
    EXPIRED = "expired"             # GTT/time expiry
    ERROR = "error"                 # Internal error

@dataclass(slots=True)
class ManagedOrder:
    """Internal OMS representation of an order.
    Mutable -- state changes as order progresses through lifecycle."""

    order_id: str                   # OMS-generated unique ID
    strategy_id: str                # originating strategy
    symbol: str                     # e.g. "NSE:RELIANCE-EQ"
    side: OrderSide
    order_type: OrderType
    product_type: ProductType
    quantity: int                   # requested quantity
    price_paisa: int                # price in paisa (integer!)
    trigger_price_paisa: int = 0    # SL trigger price (paisa)
    stop_loss_paisa: int = 0        # attached SL (paisa)
    target_paisa: int = 0           # attached target (paisa)
    broker_id: str = ""             # assigned broker
    broker_order_id: str = ""       # broker's order ID after submission
    idempotency_key: str = ""       # deduplication key
    status: OrderStatus = OrderStatus.NEW
    filled_quantity: int = 0        # cumulative filled qty
    avg_fill_price_paisa: int = 0   # weighted avg fill price (paisa)
    fees_paisa: int = 0             # cumulative fees (paisa)
    created_at: int = 0             # epoch ms
    updated_at: int = 0             # epoch ms
    parent_order_id: str = ""       # for bracket/cover child orders
    tag: str = ""                   # user-defined tracking tag

    # ── DLL pointers (for OrderList at price level) ────
    next_order: 'ManagedOrder | None' = None
    prev_order: 'ManagedOrder | None' = None
    _order_list: 'OrderList | None' = None

    @property
    def remaining_quantity(self) -> int:
        return self.quantity - self.filled_quantity

    @property
    def is_terminal(self) -> bool:
        return self.status in (OrderStatus.FILLED, OrderStatus.CANCELLED,
                               OrderStatus.REJECTED, OrderStatus.EXPIRED,
                               OrderStatus.ERROR)
```

### 5.3 Fill Model

```python
@dataclass(slots=True, frozen=True)
class FillRecord:
    """Immutable fill record from broker."""

    fill_id: str
    order_id: str
    strategy_id: str
    symbol: str
    side: OrderSide
    quantity: int
    fill_price_paisa: int           # fill price in paisa
    fees_paisa: int
    timestamp: int                  # exchange epoch ms
    broker_id: str
    slippage_paisa: int = 0         # computed: fill - expected price
```

---

## 6. Order Book Data Structures (PyLimitBook-Inspired)

> [!CAUTION]
> **NOT IMPLEMENTED (2026-02-17):** The PriceLevelTree, OrderList, SymbolBook, and BookManager classes described in this section are **planned data structures that have not been built**. The file `oms/order_book.py` does not exist. Current order tracking uses `redis_book_publisher.py` for Redis hash snapshots. See [`docs/TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md) for actual OMS module structure.

**File:** `oms/order_book.py`

Adopted from PyLimitBook's 4-layer architecture (`Book` → `Tree` → `OrderList` → `Order`), adapted for OMS order tracking (not exchange matching).

### 6.1 Architecture

```
SymbolBook (one per symbol)
├── bids: PriceLevelTree              # sorted descending (best bid = max)
│   ├── price_tree: SortedDict        # price_paisa -> OrderList
│   ├── price_map: dict               # price_paisa -> OrderList (O(1))
│   ├── order_map: dict               # order_id -> ManagedOrder (O(1))
│   ├── best_price: int | None        # cached, invalidated on mutation
│   └── total_volume: int             # sum of all order quantities
│
├── asks: PriceLevelTree              # sorted ascending (best ask = min)
│   └── ... (same structure)
│
└── recent_fills: deque(maxlen=200)   # most recent fills for this symbol
```

### 6.2 PriceLevelTree

```python
from sortedcontainers import SortedDict

class PriceLevelTree:
    """Red-Black Tree of price levels, each containing a FIFO OrderList.
    Adopted from PyLimitBook tree.py with sortedcontainers instead of bintrees."""

    def __init__(self, reverse: bool = False):
        self.price_tree: SortedDict = SortedDict()
        self.price_map: dict[int, OrderList] = {}          # price_paisa -> OrderList
        self.order_map: dict[str, ManagedOrder] = {}       # order_id -> ManagedOrder
        self.total_volume: int = 0
        self._best_price: int | None = None
        self._reverse = reverse  # True for bids (max=best), False for asks (min=best)

    @property
    def best_price(self) -> int | None:
        """O(1) cached best price. Invalidated on insert/remove."""
        if self._best_price is not None:
            return self._best_price
        if len(self.price_tree) == 0:
            return None
        self._best_price = self.price_tree.keys()[-1 if self._reverse else 0]
        return self._best_price

    def insert_order(self, order: ManagedOrder) -> None:
        """Insert order into the tree. O(log n) for new price, O(1) for existing."""
        price = order.price_paisa
        if price not in self.price_map:
            order_list = OrderList(price)
            self.price_tree[price] = order_list
            self.price_map[price] = order_list
        self.price_map[price].append_order(order)
        self.order_map[order.order_id] = order
        self.total_volume += order.quantity
        self._best_price = None  # invalidate cache

    def remove_order(self, order_id: str) -> ManagedOrder | None:
        """Remove order by ID. O(1) lookup + O(1) DLL removal."""
        order = self.order_map.get(order_id)
        if order is None:
            return None
        self.total_volume -= order.remaining_quantity
        order._order_list.remove_order(order)
        if len(order._order_list) == 0:
            del self.price_tree[order.price_paisa]
            del self.price_map[order.price_paisa]
        del self.order_map[order_id]
        self._best_price = None  # invalidate cache
        return order

    def update_order(self, order_id: str, new_qty: int, new_price_paisa: int) -> None:
        """Update order quantity or price. Price change = remove + re-insert."""
        order = self.order_map.get(order_id)
        if order is None:
            return
        if new_price_paisa != order.price_paisa:
            self.remove_order(order_id)
            order.quantity = new_qty
            order.price_paisa = new_price_paisa
            self.insert_order(order)
        else:
            old_qty = order.quantity
            if new_qty > old_qty:
                # Quantity increase loses time priority (PyLimitBook rule)
                order._order_list.move_to_tail(order)
            self.total_volume += new_qty - old_qty
            order.quantity = new_qty

    def order_exists(self, order_id: str) -> bool:
        return order_id in self.order_map

    def get_order(self, order_id: str) -> ManagedOrder | None:
        return self.order_map.get(order_id)

    def __len__(self) -> int:
        return len(self.order_map)
```

### 6.3 OrderList (Doubly-Linked List per Price Level)

```python
class OrderList:
    """FIFO doubly-linked list of orders at a single price level.
    Adopted from PyLimitBook orderList.py."""

    def __init__(self, price_paisa: int):
        self.price_paisa = price_paisa
        self.head_order: ManagedOrder | None = None
        self.tail_order: ManagedOrder | None = None
        self.length: int = 0
        self.volume: int = 0  # total quantity at this price

    def append_order(self, order: ManagedOrder) -> None:
        """Add order to tail (FIFO). O(1)."""
        order._order_list = self
        order.next_order = None
        order.prev_order = self.tail_order
        if self.tail_order is not None:
            self.tail_order.next_order = order
        else:
            self.head_order = order
        self.tail_order = order
        self.length += 1
        self.volume += order.quantity

    def remove_order(self, order: ManagedOrder) -> None:
        """Remove order from list. O(1) with DLL pointers."""
        self.volume -= order.remaining_quantity
        self.length -= 1
        nxt = order.next_order
        prv = order.prev_order
        if nxt is not None and prv is not None:
            nxt.prev_order = prv
            prv.next_order = nxt
        elif nxt is not None:
            nxt.prev_order = None
            self.head_order = nxt
        elif prv is not None:
            prv.next_order = None
            self.tail_order = prv
        else:
            self.head_order = None
            self.tail_order = None
        order.next_order = None
        order.prev_order = None
        order._order_list = None

    def move_to_tail(self, order: ManagedOrder) -> None:
        """Move order to tail (loses time priority). Used on qty increase.
        Adopted from PyLimitBook orderList.py move_tail()."""
        if order == self.tail_order:
            return
        self.remove_order(order)
        self.append_order(order)

    def __len__(self) -> int:
        return self.length
```

### 6.4 SymbolBook

```python
class SymbolBook:
    """Order book for a single symbol. Tracks pending OMS orders and
    provides bid/ask volume, spread, and imbalance for OrderFlowFeatures.
    Adopted from PyLimitBook book.py + researchBook.py."""

    def __init__(self, symbol: str):
        self.symbol = symbol
        self.bids = PriceLevelTree(reverse=True)    # best bid = max price
        self.asks = PriceLevelTree(reverse=False)    # best ask = min price
        self.recent_fills: deque[FillRecord] = deque(maxlen=200)
        self._last_update_ts: int = 0

    def add_order(self, order: ManagedOrder) -> None:
        tree = self.bids if order.side == OrderSide.BUY else self.asks
        tree.insert_order(order)
        self._last_update_ts = order.created_at

    def remove_order(self, order_id: str) -> ManagedOrder | None:
        order = self.bids.remove_order(order_id)
        if order is None:
            order = self.asks.remove_order(order_id)
        return order

    def record_fill(self, fill: FillRecord) -> None:
        self.recent_fills.appendleft(fill)

    # ── Properties (cached, adopted from ResearchBook) ──

    @property
    def best_bid(self) -> int | None:
        return self.bids.best_price

    @property
    def best_ask(self) -> int | None:
        return self.asks.best_price

    @property
    def spread_paisa(self) -> int:
        if self.best_ask is not None and self.best_bid is not None:
            s = self.best_ask - self.best_bid
            return s if s > 0 else 0
        return 0

    @property
    def midpoint_paisa(self) -> int | None:
        if self.spread_paisa > 0:
            return self.best_bid + (self.spread_paisa // 2)
        return self.best_bid or self.best_ask

    @property
    def bid_volume(self) -> int:
        return self.bids.total_volume

    @property
    def ask_volume(self) -> int:
        return self.asks.total_volume

    @property
    def bid_ask_imbalance(self) -> float:
        """(bid_vol - ask_vol) / (bid_vol + ask_vol). Range: -1 to +1."""
        total = self.bid_volume + self.ask_volume
        if total == 0:
            return 0.0
        return (self.bid_volume - self.ask_volume) / total

    def snapshot(self) -> dict:
        """Snapshot for book_publisher to Redis."""
        return {
            "symbol": self.symbol,
            "best_bid": self.best_bid,
            "best_ask": self.best_ask,
            "spread_paisa": self.spread_paisa,
            "midpoint_paisa": self.midpoint_paisa,
            "bid_volume": self.bid_volume,
            "ask_volume": self.ask_volume,
            "bid_ask_imbalance": round(self.bid_ask_imbalance, 4),
            "bid_levels": len(self.bids.price_map),
            "ask_levels": len(self.asks.price_map),
            "timestamp": self._last_update_ts,
        }
```

### 6.5 BookManager

```python
class BookManager:
    """Manages SymbolBook instances for all symbols."""

    def __init__(self):
        self._books: dict[str, SymbolBook] = {}

    def get_or_create(self, symbol: str) -> SymbolBook:
        if symbol not in self._books:
            self._books[symbol] = SymbolBook(symbol)
        return self._books[symbol]

    def get_book(self, symbol: str) -> SymbolBook | None:
        return self._books.get(symbol)

    def all_snapshots(self) -> list[dict]:
        return [book.snapshot() for book in self._books.values()]
```

---

## 7. Order Lifecycle State Machine

**File:** `oms/order_lifecycle.py`

```
                            ┌─────────┐
                            │   NEW   │
                            └────┬────┘
                                 │ submit_to_broker()
                                 ▼
                       ┌─────────────────┐
              ┌────────│   SUBMITTED     │────────┐
              │        └────────┬────────┘        │
              │                 │                  │
         broker_reject()   broker_accept()    timeout()
              │                 │                  │
              ▼                 ▼                  ▼
        ┌──────────┐   ┌──────────────┐   ┌──────────┐
        │ REJECTED │   │  ACCEPTED    │   │  ERROR   │
        └──────────┘   └──────┬───────┘   └──────────┘
                              │
                    ┌─────────┴──────────┐
                    │                    │
              partial_fill()        full_fill()
                    │                    │
                    ▼                    ▼
           ┌──────────────┐      ┌──────────┐
           │   PARTIAL    │──────│  FILLED  │
           └──────┬───────┘      └──────────┘
                  │
            user_cancel()
                  │
                  ▼
           ┌──────────────┐
           │  CANCELLED   │
           └──────────────┘
```

**Valid transitions:**

| From | To | Trigger | Action |
|------|----|---------|--------|
| NEW | SUBMITTED | `submit_to_broker()` | Call broker API, record broker_order_id |
| NEW | ERROR | Internal error | Log, alert |
| SUBMITTED | ACCEPTED | Broker ack | Update status, start fill monitoring |
| SUBMITTED | REJECTED | Broker rejection | Remove from book, publish ack |
| SUBMITTED | ERROR | Timeout (30s) | Log, retry or cancel |
| ACCEPTED | PARTIAL | Partial fill | Update filled_qty, avg_price |
| ACCEPTED | FILLED | Full fill | Remove from book, publish fill |
| ACCEPTED | CANCELLED | User/system cancel | Call broker cancel, remove from book |
| PARTIAL | PARTIAL | Additional fill | Update filled_qty, avg_price |
| PARTIAL | FILLED | Final fill | Remove from book, publish fill |
| PARTIAL | CANCELLED | User/system cancel | Call broker cancel for remaining qty |

**Terminal states:** FILLED, CANCELLED, REJECTED, EXPIRED, ERROR

**On every transition:**
1. Update `ManagedOrder.status` and `updated_at`
2. Emit `oms_order_state_transitions_total{from, to}` Prometheus counter
3. Write structured log entry
4. Persist to TimescaleDB (async, fire-and-forget)
5. If terminal, remove from `order_map` and book

---

## 8. Smart Order Routing

**File:** `oms/order_router.py`

### 8.1 Routing Algorithm

```python
class OrderRouter:
    """Selects the best broker and routes orders. Uses midpoint price
    from SymbolBook for price deviation checks (more accurate than LTP)."""

    async def route_order(self, order: ManagedOrder) -> BrokerRouteResult:
        # 1. Layer 3 risk checks (rate limit, capital, broker health)
        risk_result = await self._risk_layer3.check(order)
        if not risk_result.approved:
            return BrokerRouteResult(success=False, reason=risk_result.reason)

        # 2. Determine broker (strategy preference > optimal selection)
        if order.broker_id:
            broker = self._broker_factory.get(order.broker_id)
        else:
            broker = self._select_optimal_broker(order)

        # 3. Price reasonability check using book midpoint
        book = self._book_manager.get_book(order.symbol)
        if book and book.midpoint_paisa:
            deviation = abs(order.price_paisa - book.midpoint_paisa) / book.midpoint_paisa
            if deviation > self._config.max_price_deviation:
                return BrokerRouteResult(success=False, reason="price_deviation_exceeded")

        # 4. Use spread to decide order type adjustment
        if book and book.spread_paisa <= 5:  # tight spread (≤₹0.05)
            pass  # MARKET order is safe
        elif book and book.spread_paisa > 50:  # wide spread (>₹0.50)
            if order.order_type == OrderType.MARKET:
                log.warning(f"Wide spread ({book.spread_paisa} paisa), MARKET order risky")

        # 5. Submit to broker
        response = await broker.place_order(to_broker_request(order))
        order.broker_order_id = response.order_id
        order.broker_id = broker.broker_name
        order.status = OrderStatus.SUBMITTED
        return BrokerRouteResult(success=True, broker_order_id=response.order_id)
```

### 8.2 Broker Selection Scoring

```python
def _select_optimal_broker(self, order: ManagedOrder) -> BaseBroker:
    """Weighted scoring across all connected brokers.
    Aligned with STRATEGY_ORCHESTRATOR_ARCHITECTURE.md BrokerSelector."""

    scores: dict[str, float] = {}
    for broker_name, broker in self._broker_factory.all_brokers():
        if not broker.is_connected:
            continue
        metrics = self._broker_metrics.get(broker_name)
        score = (
            self._weights.latency * (1.0 / max(metrics.avg_latency_ms, 1))
            + self._weights.cost * (1.0 / max(metrics.cost_per_order, 1))
            + self._weights.reliability * metrics.uptime_pct
            + self._weights.capacity * metrics.available_capacity_pct
        )
        scores[broker_name] = score

    best_broker_name = max(scores, key=scores.get)
    return self._broker_factory.get(best_broker_name)
```

---

## 9. Advanced Order Engine

**File:** `oms/advanced_orders.py`

### 9.1 Bracket Order

A bracket order creates 3 linked orders: Entry + Stop Loss + Target.

```python
class BracketOrderManager:
    """Manages 3-leg bracket orders.
    Parent (entry) → child SL + child Target.
    When one child fills, cancel the other."""

    async def create(self, request: BracketOrderRequest) -> str:
        # 1. Create parent entry order
        parent = ManagedOrder(
            order_id=generate_order_id(),
            side=request.side,
            price_paisa=to_paisa(request.entry_price),
            ...
        )

        # 2. Create SL child (activated after parent fills)
        sl_child = ManagedOrder(
            order_id=generate_order_id(),
            side=opposite_side(request.side),
            order_type=OrderType.SL,
            trigger_price_paisa=to_paisa(request.stop_loss),
            parent_order_id=parent.order_id,
            ...
        )

        # 3. Create target child (activated after parent fills)
        target_child = ManagedOrder(
            order_id=generate_order_id(),
            side=opposite_side(request.side),
            order_type=OrderType.LIMIT,
            price_paisa=to_paisa(request.target),
            parent_order_id=parent.order_id,
            ...
        )

        # 4. Register linkage
        self._bracket_map[parent.order_id] = (sl_child.order_id, target_child.order_id)

        # 5. Submit parent immediately; children submitted on parent fill
        await self._router.route_order(parent)
        return parent.order_id

    async def on_parent_fill(self, parent_id: str) -> None:
        sl_id, target_id = self._bracket_map[parent_id]
        await self._router.route_order(self._orders[sl_id])
        await self._router.route_order(self._orders[target_id])

    async def on_child_fill(self, child_id: str) -> None:
        # Cancel the sibling
        sibling_id = self._get_sibling(child_id)
        await self._core.cancel_order(sibling_id)
```

### 9.2 Order Types Summary

| Type | Legs | OMS Behavior |
|------|------|-------------|
| **Bracket** | 3 (entry + SL + target) | Submit entry; on fill, submit both children; on either child fill, cancel sibling |
| **Cover** | 2 (entry + SL) | Submit entry; on fill, submit SL child |
| **GTT** | 1 (conditional) | Monitor trigger price from ticks; when triggered, submit as market/limit |
| **Iceberg** | N (sliced) | Split large order into configurable chunk sizes; submit one-at-a-time; next chunk on prior fill |
| **TWAP** | N (time-sliced) | Divide total qty by time window; submit equal slices at regular intervals |

---

## 10. Fill Tracking & Slippage

**File:** `oms/fill_tracker.py`

### 10.1 Fill Processing

```python
class FillTracker:
    """Records fills, computes average price, and tracks slippage."""

    async def process_fill(self, fill: FillRecord) -> None:
        # 1. Deduplicate
        if fill.fill_id in self._processed_fills:
            return
        self._processed_fills.add(fill.fill_id)

        # 2. Update managed order
        order = self._order_map.get(fill.order_id)
        if order is None:
            log.warning(f"Fill for unknown order: {fill.order_id}")
            return

        old_filled = order.filled_quantity
        order.filled_quantity += fill.quantity
        order.avg_fill_price_paisa = (
            (old_filled * order.avg_fill_price_paisa + fill.quantity * fill.fill_price_paisa)
            // max(order.filled_quantity, 1)
        )
        order.fees_paisa += fill.fees_paisa

        # 3. Compute slippage
        expected_price = order.price_paisa if order.order_type == OrderType.LIMIT else self._get_midpoint(order.symbol)
        slippage = fill.fill_price_paisa - expected_price if order.side == OrderSide.BUY else expected_price - fill.fill_price_paisa
        fill_with_slippage = FillRecord(**{**fill.__dict__, 'slippage_paisa': slippage})

        # 4. Update book
        book = self._book_manager.get_or_create(order.symbol)
        book.record_fill(fill_with_slippage)

        # 5. State transition
        if order.filled_quantity >= order.quantity:
            order.status = OrderStatus.FILLED
            self._book_manager.get_or_create(order.symbol).remove_order(order.order_id)
        else:
            order.status = OrderStatus.PARTIALLY_FILLED

        # 6. Publish fill to Pod 6 (Engine)
        await self._redis.publish("orders:fill", orjson.dumps(fill_to_dict(fill_with_slippage)))

        # 7. Publish ack to Pod 6
        await self._redis.publish("orders:ack", orjson.dumps({
            "order_id": order.order_id,
            "strategy_id": order.strategy_id,
            "status": "partial_fill" if order.status == OrderStatus.PARTIALLY_FILLED else "filled",
        }))

        # 8. Kafka audit
        await self._kafka.produce("order.events", orjson.dumps(fill_to_dict(fill_with_slippage)))

        # 9. Metrics
        OMS_FILLS_TOTAL.labels(broker=fill.broker_id, side=fill.side.value).inc()
        OMS_SLIPPAGE_PAISA.labels(broker=fill.broker_id).observe(slippage)
```

### 10.2 Slippage Monitor

**File:** `oms/slippage_monitor.py`

```python
class SlippageMonitor:
    """Per-order slippage tracking with alerts."""

    def check_fill(self, fill: FillRecord, order: ManagedOrder) -> None:
        slippage_bps = (fill.slippage_paisa / max(order.price_paisa, 1)) * 10000

        if slippage_bps > self._config.slippage_alert_threshold_bps:  # default: 50 bps
            self._alert_router.send(
                level="warning",
                message=f"High slippage: {slippage_bps:.1f} bps on {order.symbol} "
                        f"({order.broker_id}), fill={from_paisa(fill.fill_price_paisa)}, "
                        f"expected={from_paisa(order.price_paisa)}"
            )
            OMS_SLIPPAGE_ALERTS_TOTAL.labels(broker=order.broker_id).inc()
```

---

## 11. Layer 3 Risk Checks

**File:** `oms/risk_layer3.py`

Layer 3 risk operates at the OMS level, complementing Pod 6's Layer 1 (pre-trade) and Layer 2 (real-time) checks. These are the last line of defense before broker API calls.

| # | Check | Default Limit | Logic |
|---|-------|---------------|-------|
| 1 | Rate Limiter | 20 orders/sec (global, from `risk_policies`) | Sliding window; reject if exceeded |
| 2 | Per-Broker Rate | 5 orders/sec per broker (from `risk_policies`) | Per-broker sliding window |
| 3 | Capital Check | Available capital > order value | Query Redis position snapshot |
| 4 | Broker Health | Circuit breaker CLOSED | Reject if broker circuit breaker is OPEN |
| 5 | Market Hours | 09:15-15:30 IST (from `risk_policies`) | Reject orders outside market hours (configurable) |
| 6 | Order Value Sanity | ₹50,00,000 (₹50L) -- absolute safety ceiling | Hard-coded max; normal limit is ₹500K from `risk_policies.max_order_value_inr` |

> **Note:** Checks 1, 2, 5, and 6 (normal limit) are loaded from `risk_policies` via `chetak-risk-common.PolicyLoader` every 60s. The ₹50L absolute ceiling is a hard-coded safety net that cannot be overridden by configuration.

```python
class RiskLayer3:
    """OMS-level risk checks. These run AFTER Pod 6 pre-trade checks,
    providing a second layer of validation with OMS-specific context."""

    async def check(self, order: ManagedOrder) -> RiskCheckResult:
        # Check 1: Global rate limit
        if self._global_rate_limiter.is_exceeded():
            return RiskCheckResult(approved=False, reason="global_rate_limit")

        # Check 2: Per-broker rate limit
        if self._broker_rate_limiters[order.broker_id].is_exceeded():
            return RiskCheckResult(approved=False, reason="broker_rate_limit")

        # Check 3: Capital check
        order_value = order.quantity * order.price_paisa
        if order_value > self._available_capital_paisa:
            return RiskCheckResult(approved=False, reason="insufficient_capital")

        # Check 4: Broker health
        if self._circuit_breakers[order.broker_id].state == "open":
            return RiskCheckResult(approved=False, reason="broker_unhealthy")

        # Check 5: Market hours
        if self._config.enforce_market_hours and not self._is_market_open():
            return RiskCheckResult(approved=False, reason="market_closed")

        # Check 6: Order value sanity
        if order_value > self._config.max_absolute_order_value_paisa:
            return RiskCheckResult(approved=False, reason="order_value_exceeds_max")

        return RiskCheckResult(approved=True)
```

---

## 12. Book State Publisher

**File:** `oms/book_publisher.py`

**Purpose:** Publish OMS book state (bid/ask volume, spread, imbalance) to Redis for consumption by Pod 6 `OrderFlowFeatures` (Strategy Engine Section 10.2).

```python
class BookPublisher:
    """Periodic publisher of OMS book snapshots to Redis.
    Pod 6 consumes these for OrderFlowFeatures computation."""

    def __init__(self, book_manager: BookManager, redis: Redis, interval_sec: float = 1.0):
        self._book_manager = book_manager
        self._redis = redis
        self._interval = interval_sec

    async def run(self) -> None:
        """Background task: publish book snapshots every interval."""
        while True:
            snapshots = self._book_manager.all_snapshots()
            if snapshots:
                # Write individual symbol books
                pipe = self._redis.pipeline()
                for snap in snapshots:
                    key = f"oms:book:{snap['symbol']}"
                    pipe.set(key, orjson.dumps(snap), ex=10)  # 10s TTL
                # Write aggregated summary
                pipe.set("oms:book:summary", orjson.dumps({
                    "total_symbols": len(snapshots),
                    "total_bid_volume": sum(s["bid_volume"] for s in snapshots),
                    "total_ask_volume": sum(s["ask_volume"] for s in snapshots),
                    "timestamp": max(s["timestamp"] for s in snapshots),
                }), ex=10)
                await pipe.execute()
            await asyncio.sleep(self._interval)
```

**Redis key schema:**
- `oms:book:{symbol}` → JSON with best_bid, best_ask, spread, volumes, imbalance (10s TTL)
- `oms:book:summary` → aggregated book state (10s TTL)

**Consumer:** Pod 6 `FeatureComputer` reads `oms:book:{symbol}` for `bid_ask_imbalance`, `spread_pct`, and `trade_flow_ratio` features (when `ENGINE_ORDERFLOW_FEATURES_ENABLED=true`).

---

## 13. Communication Layer

### 13.1 OrderMapper (Anti-Corruption Layer)

**Purpose:** Explicit translation between Pod 6's `OrderRequest` (immutable, pre-risk) and OMS's `ManagedOrder` (mutable, post-risk). This is the anti-corruption layer at the bounded context boundary (see `DOMAIN_ANALYSIS.md` Issue M2).

```python
class OrderMapper:
    """Translates Pod 6 OrderRequest → OMS PlaceOrderRequest.

    This is the ONLY place where cross-context translation happens.
    If fields are added to OrderRequest (chetak-models), they must be
    mapped here. If unmapped, they are logged and ignored (fail-safe).

    Source schema: chetak_models.order.OrderRequest
    Target schema: oms.models.PlaceOrderRequest
    """

    @staticmethod
    def from_engine(data: dict) -> PlaceOrderRequest:
        """Convert Engine's OrderRequest dict to OMS PlaceOrderRequest."""
        return PlaceOrderRequest(
            order_id=data["order_id"],
            strategy_id=data["strategy_id"],
            symbol=data["symbol"],
            side=OrderSide(data["side"]),
            order_type=OrderType(data["order_type"]),
            quantity=data["quantity"],
            price_paisa=int(data.get("price", 0) * 100),  # Convert INR → paisa
            trigger_price_paisa=int(data.get("trigger_price", 0) * 100),
            product_type=ProductType(data.get("product_type", "MIS")),
            tag=data.get("tag"),
            idempotency_key=data.get("idempotency_key", data["order_id"]),
        )
```

### 13.2 Redis Order Subscriber

**Purpose:** Listen on `orders:new` channel for orders from Pod 6 (Strategy Engine).

```python
class RedisOrderSubscriber:
    """Subscribes to orders:new Redis channel. Deserializes OrderRequest
    from Pod 6 and routes through OMSCore via OrderMapper."""

    async def run(self) -> None:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe("orders:new")
        async for message in pubsub.listen():
            if message["type"] == "message":
                data = orjson.loads(message["data"])
                order_request = OrderMapper.from_engine(data)  # Anti-corruption layer
                await self._oms_core.place_order(order_request)
```

### 13.2 Fill Publisher

Publishes to `orders:fill` and `orders:ack` Redis channels (see Section 10.1).

### 13.3 Kafka Audit Publisher

Publishes to `order.events` Kafka topic for Pod 7 historical persistence.

### 13.4 Position Reconciliation Support

The OMS exposes fill data for cross-component reconciliation with Pod 6 (Engine):

- Pod 6 queries `OMSGateway.get_orders(strategy_id, symbol, status=["filled","partial"])` every 30 minutes
- OMS returns cumulative filled quantities per order
- Engine compares sum of OMS fills against its `PositionManager` net quantity
- Discrepancies are corrected by Engine (OMS is authoritative, receives fills directly from brokers)
- See `STRATEGY_ENGINE_ARCHITECTURE.md` Section 8.4 for reconciliation logic and thresholds

---

## 14. gRPC Proto Definition (Future Split)

**File:** `proto/oms/v1/oms_service.proto`

This proto is defined now but only used when `OMS_MODE=remote`. The `GrpcOMSGateway` uses these stubs.

```protobuf
syntax = "proto3";
package oms.v1;

service OMSService {
  // Order operations
  rpc PlaceOrder(PlaceOrderRequest) returns (PlaceOrderResponse);
  rpc CancelOrder(CancelOrderRequest) returns (CancelOrderResponse);
  rpc ModifyOrder(ModifyOrderRequest) returns (ModifyOrderResponse);

  // Advanced orders
  rpc PlaceBracketOrder(BracketOrderRequest) returns (BracketOrderResponse);
  rpc PlaceCoverOrder(CoverOrderRequest) returns (CoverOrderResponse);
  rpc PlaceGTTOrder(GTTOrderRequest) returns (GTTOrderResponse);
  rpc PlaceIcebergOrder(IcebergOrderRequest) returns (IcebergOrderResponse);
  rpc PlaceTWAPOrder(TWAPOrderRequest) returns (TWAPOrderResponse);

  // Queries
  rpc GetOrder(GetOrderRequest) returns (OrderDetail);
  rpc GetOrders(GetOrdersRequest) returns (OrderList);
  rpc GetPositions(Empty) returns (PositionList);
  rpc GetBookState(GetBookStateRequest) returns (BookSnapshot);

  // Position management
  rpc SquareOff(SquareOffRequest) returns (SquareOffResponse);
  rpc SquareOffAll(Empty) returns (SquareOffResponse);

  // Health
  rpc HealthCheck(Empty) returns (OMSHealthStatus);
}

message PlaceOrderRequest {
  string strategy_id = 1;
  string symbol = 2;
  string side = 3;              // "buy" or "sell"
  string order_type = 4;        // "MARKET", "LIMIT", "SL", "SL_M"
  string product_type = 5;      // "MIS", "CNC", "NRML"
  int32 quantity = 6;
  int64 price_paisa = 7;        // integer paisa
  int64 trigger_price_paisa = 8;
  string broker_id = 9;         // optional broker preference
  string idempotency_key = 10;
  string tag = 11;
}

message PlaceOrderResponse {
  bool success = 1;
  string order_id = 2;
  string error_message = 3;
}

message BracketOrderRequest {
  string strategy_id = 1;
  string symbol = 2;
  string side = 3;
  int32 quantity = 4;
  int64 entry_price_paisa = 5;
  int64 stop_loss_paisa = 6;
  int64 target_paisa = 7;
  string broker_id = 8;
}

message BracketOrderResponse {
  bool success = 1;
  string parent_order_id = 2;
  string sl_order_id = 3;
  string target_order_id = 4;
  string error_message = 5;
}

message CancelOrderRequest {
  string order_id = 1;
}

message CancelOrderResponse {
  bool success = 1;
  string error_message = 2;
}

message GetBookStateRequest {
  string symbol = 1;
}

message BookSnapshot {
  string symbol = 1;
  int64 best_bid_paisa = 2;
  int64 best_ask_paisa = 3;
  int64 spread_paisa = 4;
  int64 midpoint_paisa = 5;
  int64 bid_volume = 6;
  int64 ask_volume = 7;
  double bid_ask_imbalance = 8;
  int32 bid_levels = 9;
  int32 ask_levels = 10;
}

message Empty {}

// Additional messages for Modify, GTT, Cover, Iceberg, TWAP, Positions,
// SquareOff, Health follow the same pattern...
```

**gRPC port:** `:50062` (configurable via `OMS_GRPC_PORT`)

---

## 15. Configuration Reference

**File:** `oms/config.py`

```python
class OMSConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OMS_")
```

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `OMS_MODE` | str | `local` | `local` = in-process, `remote` = gRPC to separate pod |
| `OMS_GRPC_ADDRESS` | str | `oms:50062` | gRPC address when OMS_MODE=remote |
| `OMS_GRPC_PORT` | int | `50062` | gRPC server port (when running as separate pod) |
| `OMS_REDIS_URL` | str | `redis://redis:6379/5` | Redis connection for OMS pub/sub and order state (DB 5, dedicated) |
| `OMS_DATABASE_URL` | str | `postgresql://...` | TimescaleDB for order persistence |
| `OMS_GLOBAL_RATE_LIMIT` | int | `20` | Max orders/second (global) |
| `OMS_BROKER_RATE_LIMIT` | int | `5` | Max orders/second (per broker) |
| `OMS_MAX_ORDER_VALUE_PAISA` | int | `5000000000` | Max ₹50L absolute order value safety |
| `OMS_ENFORCE_MARKET_HOURS` | bool | `true` | Reject orders outside 09:15-15:30 IST |
| `OMS_SLIPPAGE_ALERT_BPS` | int | `50` | Slippage alert threshold (basis points) |
| `OMS_BOOK_PUBLISH_INTERVAL` | float | `1.0` | Book snapshot publish interval (seconds) |
| `OMS_MAX_MANAGED_ORDERS` | int | `10000` | Max concurrent orders in memory |
| `OMS_FILL_DEDUP_TTL` | int | `86400` | Fill dedup set TTL (seconds) |
| `OMS_ROUTING_WEIGHT_LATENCY` | float | `0.3` | Broker selection: latency weight |
| `OMS_ROUTING_WEIGHT_COST` | float | `0.2` | Broker selection: cost weight |
| `OMS_ROUTING_WEIGHT_RELIABILITY` | float | `0.35` | Broker selection: reliability weight |
| `OMS_ROUTING_WEIGHT_CAPACITY` | float | `0.15` | Broker selection: capacity weight |
| `OMS_MAX_PRICE_DEVIATION` | float | `0.05` | Max price deviation from midpoint (5%) |

---

## 16. Prometheus Metrics

### 16.1 Actual Metrics (from `oms/metrics.py`)

| Metric Name | Type | Labels | Buckets | Description |
|-------------|------|--------|---------|-------------|
| `oms_orders_received_total` | Counter | `strategy_id` | -- | Orders received from strategies |
| `oms_orders_submitted_total` | Counter | `broker` | -- | Orders submitted to broker API |
| `oms_orders_filled_total` | Counter | `strategy_id` | -- | Orders fully filled |
| `oms_orders_rejected_total` | Counter | `reason` | -- | Orders rejected by risk checks |
| `oms_fill_latency_seconds` | Histogram | -- | default | Time from submission to fill |
| `oms_slippage_bps` | Histogram | -- | 1, 5, 10, 25, 50, 100, 500 | Fill slippage in basis points |
| `oms_open_orders` | Gauge | `symbol` | -- | Current open orders per symbol |

### 16.2 Planned Metrics (Design Targets)

| Metric Name | Type | Labels | Description |
|-------------|------|--------|-------------|
| `oms_orders_placed_total` | Counter | `broker`, `side`, `order_type`, `strategy_id` | Detailed order placement tracking |
| `oms_orders_cancelled_total` | Counter | `broker`, `strategy_id`, `reason` | Cancellation tracking |
| `oms_order_state_transitions_total` | Counter | `from_state`, `to_state` | Lifecycle state machine transitions |
| `oms_risk_rejections_total` | Counter | `check_name` | Layer 3 risk check rejections |
| `oms_rate_limit_hits_total` | Counter | `scope` | Global or per-broker rate limit hits |
| `oms_book_symbols_tracked` | Gauge | -- | Number of symbols with book state |
| `oms_book_publish_duration_ms` | Histogram | -- | Time to publish all snapshots to Redis |
| `oms_broker_selection_total` | Counter | `broker` | Broker selection frequency |
| `oms_broker_latency_ms` | Histogram | `broker` | Broker API call latency |
| `oms_bracket_orders_active` | Gauge | -- | Active bracket orders |
| `oms_gtt_orders_active` | Gauge | -- | Active GTT orders |
| `oms_iceberg_orders_active` | Gauge | -- | Active iceberg orders |
| `oms_twap_orders_active` | Gauge | -- | Active TWAP orders |

---

## 17. Health & Observability

### 17.1 Health Endpoints

When OMS runs as a separate pod, it exposes its own health server on `:8004`:

| Endpoint | Purpose |
|----------|---------|
| `GET /health` | Liveness: OMS process alive |
| `GET /ready` | Readiness: Redis connected, at least 1 broker connected |
| `GET /metrics` | Prometheus metrics |
| `GET /status` | Active orders, book state summary, broker health |

When co-located in Pod 5, these are mounted under the Backend FastAPI app as `/oms/health`, `/oms/ready`, `/oms/status`.

### 17.2 Structured Logging

All OMS logs use structured JSON format:

```json
{
  "ts": "2026-02-10T10:15:30.123Z",
  "level": "info",
  "module": "oms.order_router",
  "event": "order_routed",
  "order_id": "ORD-12345",
  "strategy_id": "ema_1",
  "symbol": "NSE:RELIANCE-EQ",
  "broker": "fyers",
  "latency_ms": 3.2
}
```

---

## 18. Module Layout

```
services/backend/app/oms/                    # Order Management System (separable module)
├── __init__.py                              # OMSCore class (wires all components)
├── gateway.py                               # OMSGateway ABC + LocalOMSGateway + GrpcOMSGateway
├── config.py                                # OMSConfig (Pydantic Settings, env prefix OMS_)
├── models.py                                # ManagedOrder, FillRecord, OrderSide, OrderStatus, etc.
├── order_book.py                            # PriceLevelTree, OrderList, SymbolBook, BookManager
├── order_lifecycle.py                       # OrderLifecycleManager (state machine, transitions)
├── order_router.py                          # OrderRouter (broker selection, routing, price checks)
├── fill_tracker.py                          # FillTracker (fill processing, avg price, dedup)
├── advanced_orders.py                       # BracketOrderManager, CoverOrderManager, GTTMonitor,
│                                            #   IcebergExecutor, TWAPExecutor
├── risk_layer3.py                           # RiskLayer3 (rate limiter, capital, broker health, market hours)
├── slippage_monitor.py                      # SlippageMonitor (per-fill tracking, alerts)
├── book_publisher.py                        # BookPublisher (Redis SET of book snapshots for Pod 6)
├── redis_subscriber.py                      # RedisOrderSubscriber (orders:new from Pod 6)
├── metrics.py                               # All OMS Prometheus metric definitions
├── health.py                                # Health endpoints (when running as separate pod)
│
└── tests/
    ├── __init__.py
    ├── conftest.py                          # Fixtures: MockBroker, sample orders, fills
    ├── test_order_book.py                   # PriceLevelTree, OrderList, SymbolBook tests
    ├── test_order_lifecycle.py              # State machine transition tests
    ├── test_order_router.py                 # Routing, broker selection, price check tests
    ├── test_fill_tracker.py                 # Fill processing, dedup, slippage tests
    ├── test_advanced_orders.py              # Bracket, cover, GTT, iceberg, TWAP tests
    ├── test_risk_layer3.py                  # Rate limit, capital, broker health tests
    └── test_integration.py                  # End-to-end: place → route → fill → publish
```

**Proto file:** `proto/oms/v1/oms_service.proto`

---

## 19. Sequence Diagrams

### 19.1 Order Placement (Happy Path)

```
Pod 6 (Engine)     Redis      OMS RedisSubscriber    OMS Core         OrderRouter     Broker API
     │               │              │                    │                  │              │
     │──PUBLISH──>   │              │                    │                  │              │
     │  orders:new   │              │                    │                  │              │
     │  {OrderReq}   │──message──>  │                    │                  │              │
     │               │              │──place_order()──>  │                  │              │
     │               │              │                    │──risk_check()──> │              │
     │               │              │                    │  approved        │              │
     │               │              │                    │──route_order()──>│              │
     │               │              │                    │                  │──place()──>  │
     │               │              │                    │                  │              │
     │               │              │                    │                  │ <──ack───── │
     │               │              │                    │ <──submitted──── │              │
     │               │              │                    │                  │              │
     │               │ <──PUBLISH── │                    │                  │              │
     │ <──message──  │  orders:ack  │                    │                  │              │
     │  {accepted}   │              │                    │                  │              │
     │               │              │                    │                  │              │
     │               │              │                    │                  │ <──fill────  │
     │               │              │                    │ <──process_fill──│              │
     │               │              │                    │  update order    │              │
     │               │              │                    │  compute slippage│              │
     │               │ <──PUBLISH── │                    │                  │              │
     │ <──message──  │  orders:fill │                    │                  │              │
     │  {FillRecord} │              │                    │                  │              │
```

### 19.2 Bracket Order Flow

```
FastAPI         OMSGateway      OMS Core         BracketMgr       OrderRouter      Broker
  │                │               │                 │                 │              │
  │──bracket()──>  │               │                 │                 │              │
  │                │──bracket()──> │                 │                 │              │
  │                │               │──create()──────>│                 │              │
  │                │               │                 │──route(entry)──>│──place()──>  │
  │                │               │                 │                 │ <──ack─────  │
  │ <──parent_id── │               │                 │                 │              │
  │                │               │                 │                 │              │
  │                │               │    (entry fills) │                 │ <──fill────  │
  │                │               │                 │<─on_parent_fill │              │
  │                │               │                 │──route(SL)────> │──place()──>  │
  │                │               │                 │──route(target)─>│──place()──>  │
  │                │               │                 │                 │              │
  │                │               │    (target fills)│                 │ <──fill────  │
  │                │               │                 │<─on_child_fill  │              │
  │                │               │                 │──cancel(SL)───> │──cancel()──> │
```

---

## 20. Pod Extraction Guide

### 20.1 When to Split (Trigger Criteria)

| Criterion | Threshold | How to Measure |
|-----------|-----------|----------------|
| Order throughput | >100 orders/second sustained | `rate(oms_orders_placed_total[5m])` |
| CPU attribution | >60% Pod 5 CPU from OMS | `py-spy` profiling or cgroup metrics |
| Broker latency | Need dedicated monitoring resources | `oms_broker_latency_ms` p99 > 500ms |
| Independent scaling | Multiple OMS instances needed | Broker affinity routing |

### 20.2 Extraction Steps

**Step 1:** Set `OMS_MODE=remote` in Pod 5 environment.

**Step 2:** Deploy OMS as a new container using the same image with entrypoint override:

```yaml
# docker-compose.yml addition
oms:
  image: chetak/backend:dev
  command: ["python", "-m", "app.oms.main"]
  environment:
    OMS_MODE: standalone
    OMS_GRPC_PORT: 50062
    OMS_REDIS_URL: redis://redis:6379/5
    OMS_DATABASE_URL: postgresql://user:pass@timescaledb:5432/trading_db
  ports:
    - "50062:50062"
    - "8004:8004"
  depends_on:
    - redis
    - timescaledb
```

**Step 3:** Update Pod 5 environment:

```yaml
backend:
  environment:
    OMS_MODE: remote
    OMS_GRPC_ADDRESS: oms:50062
```

**Step 4:** Verify:
- Pod 5 API routes still work (using `GrpcOMSGateway`)
- Pod 6 Redis pub/sub unchanged (still `orders:new/ack/fill`)
- Prometheus metrics scraped from new OMS pod `:8004/metrics`

**Zero code changes required.** Only configuration and deployment changes.

### 20.3 11-Pod Constraint

When OMS is extracted, it replaces one of the current 11 pods or requires a topology redesign. Suggested approach: merge Backend API + Orchestrator (Pod 5) with Workers (Pod 7) to free a pod slot for OMS.

---

## 21. Implementation Checklist

### Phase 1: Core OMS Module (v1.0)

- [ ] `OMSGateway` ABC + `LocalOMSGateway` + factory
- [ ] `OMSConfig` with all `OMS_*` env vars
- [ ] `ManagedOrder`, `FillRecord`, enums, integer price utilities
- [ ] `PriceLevelTree`, `OrderList`, `SymbolBook`, `BookManager`
- [ ] `OrderLifecycleManager` state machine
- [ ] `OrderRouter` with broker selection scoring
- [ ] `FillTracker` with dedup, avg price, slippage
- [ ] `RiskLayer3` (6 checks)
- [ ] `RedisOrderSubscriber` (orders:new from Pod 6)
- [ ] Fill/ack publisher (orders:fill, orders:ack to Pod 6)
- [ ] `BookPublisher` (Redis SET for Pod 6 OrderFlowFeatures)
- [ ] Prometheus metrics (20+ metrics)
- [ ] Unit tests for all components
- [ ] Integration test (place → route → fill → publish)

### Phase 2: Advanced Orders (v1.1)

- [ ] `BracketOrderManager`
- [ ] `CoverOrderManager`
- [ ] `GTTMonitor`
- [ ] `IcebergExecutor`
- [ ] `TWAPExecutor`
- [ ] `SlippageMonitor` with alerts

### Phase 3: Separability (v1.2)

- [ ] `GrpcOMSGateway` client
- [ ] `oms_service.proto` generation
- [ ] OMS gRPC server (`oms/main.py`)
- [ ] Health endpoints (`/health`, `/ready`, `/metrics`, `/status`)
- [ ] Docker Compose entry for standalone OMS
- [ ] End-to-end test: Pod 5 (remote) → OMS pod → Broker

---

## 22. Appendix: Decision Log

| # | Decision | Alternatives | Rationale |
|---|----------|-------------|-----------|
| 1 | `sortedcontainers.SortedDict` for price tree | `bintrees.FastRBTree` (PyLimitBook), `dict` | Pure Python, no C dependency, 3x faster than bintrees in practice for our scale. Easy Docker builds. |
| 2 | Integer prices (paisa) | Float prices | Eliminates float comparison bugs. NSE tick size (₹0.05) maps to integer 5. Adopted from PyLimitBook `convert_price()`. |
| 3 | `OMSGateway` abstract interface | Direct coupling | Design Principle P5 mandates separability. Gateway pattern allows local→remote toggle with zero code changes. |
| 4 | DLL per price level (FIFO) | List/array per price level | O(1) insert/remove at any position. Time priority maintained. Adopted from PyLimitBook `OrderList`. |
| 5 | Cached best bid/ask | Recompute on every query | O(1) read for the common case. Invalidated only on mutation (insert/remove). Adopted from PyLimitBook `ResearchBook`. |
| 6 | OMS owns broker adapters | Brokers stay in Backend | When OMS splits, it must be able to call brokers directly. Brokers are OMS's downstream, not Backend's. |
| 7 | Redis pub/sub for Pod 6 | gRPC bidirectional | Already established in Strategy Engine Architecture. Network-transparent; works same whether OMS is co-located or separate. |
| 8 | Layer 3 risk in OMS | All risk in Pod 6 | Rate limiting and capital checks require OMS context (global order rate, capital state). Pod 6 handles pre-trade checks (strategy context). |
| 9 | Book state via Redis SET | gRPC stream to Pod 6 | Pod 6 polls book state asynchronously (not on tick path). Redis SET with TTL is simpler and decoupled. |
| 10 | Proto defined upfront | Define when splitting | Proto serves as API contract documentation now. Enables early testing of `GrpcOMSGateway` without actual split. |

---

*End of OMS Architecture Document*

*Version 1.1 | Created 2026-02-10 | Updated 2026-02-16 | Total: 27 sections*

---

## 23. Database Schema DDL

OMS reads/writes the following tables. DDL from `infrastructure/timescaledb/init.sql`.

### 23.1 orders

```sql
CREATE TABLE IF NOT EXISTS orders (
    id                    SERIAL PRIMARY KEY,
    order_id              VARCHAR(100) UNIQUE NOT NULL,
    strategy_id           VARCHAR(100) REFERENCES strategies(strategy_id) ON DELETE SET NULL,
    symbol                VARCHAR(50) NOT NULL,
    side                  VARCHAR(10) NOT NULL,           -- 'buy' or 'sell'
    order_type            VARCHAR(20) NOT NULL,           -- 'MARKET','LIMIT','SL','SL_M'
    product_type          VARCHAR(10) DEFAULT 'MIS',      -- 'MIS','CNC','NRML'
    quantity              INTEGER NOT NULL,
    price_paisa           BIGINT,                         -- integer paisa (₹2456.75 = 245675)
    trigger_price_paisa   BIGINT DEFAULT 0,
    stop_loss_paisa       BIGINT DEFAULT 0,
    target_paisa          BIGINT DEFAULT 0,
    status                VARCHAR(20) DEFAULT 'new',      -- new,submitted,accepted,partial,filled,cancelled,rejected,expired,error
    broker                VARCHAR(50),
    broker_order_id       VARCHAR(100),
    idempotency_key       VARCHAR(100),
    parent_order_id       VARCHAR(100),                   -- bracket/cover child orders
    tag                   VARCHAR(100),
    filled_quantity       INTEGER DEFAULT 0,
    avg_fill_price_paisa  BIGINT DEFAULT 0,
    fees_paisa            BIGINT DEFAULT 0,
    algo_id               VARCHAR(100),                   -- SEBI compliance (added via migration)
    created_at            TIMESTAMPTZ DEFAULT NOW(),
    updated_at            TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_orders_strategy
    ON orders (strategy_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_symbol
    ON orders (symbol, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status
    ON orders (status) WHERE status NOT IN ('filled', 'cancelled', 'rejected');
CREATE INDEX IF NOT EXISTS idx_orders_broker_broker_order_id
    ON orders(broker, broker_order_id);
CREATE INDEX IF NOT EXISTS idx_orders_algo_id
    ON orders(algo_id);

-- Foreign key to algo_registry (SEBI compliance)
ALTER TABLE orders ADD CONSTRAINT fk_orders_algo_id
    FOREIGN KEY (algo_id) REFERENCES algo_registry(algo_id);
```

### 23.2 fills

```sql
CREATE TABLE IF NOT EXISTS fills (
    id               SERIAL PRIMARY KEY,
    fill_id          VARCHAR(100) UNIQUE NOT NULL,
    order_id         VARCHAR(100) NOT NULL REFERENCES orders(order_id) ON DELETE RESTRICT,
    strategy_id      VARCHAR(100) REFERENCES strategies(strategy_id) ON DELETE SET NULL,
    symbol           VARCHAR(50) NOT NULL,
    side             VARCHAR(10) NOT NULL,
    quantity         INTEGER NOT NULL,
    fill_price_paisa BIGINT NOT NULL,
    fees_paisa       BIGINT DEFAULT 0,
    slippage_paisa   BIGINT DEFAULT 0,
    broker           VARCHAR(50),
    timestamp        TIMESTAMPTZ NOT NULL,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fills_order
    ON fills (order_id);
CREATE INDEX IF NOT EXISTS idx_fills_strategy
    ON fills (strategy_id, timestamp DESC);
```

### 23.3 positions

```sql
CREATE TABLE IF NOT EXISTS positions (
    id                    SERIAL PRIMARY KEY,
    strategy_id           VARCHAR(100) NOT NULL REFERENCES strategies(strategy_id) ON DELETE CASCADE,
    symbol                VARCHAR(50) NOT NULL,
    side                  VARCHAR(10) NOT NULL,
    current_qty           INTEGER DEFAULT 0,
    avg_entry_price_paisa BIGINT DEFAULT 0,
    realized_pnl          DOUBLE PRECISION DEFAULT 0,
    unrealized_pnl        DOUBLE PRECISION DEFAULT 0,
    created_at            TIMESTAMPTZ DEFAULT NOW(),
    updated_at            TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (strategy_id, symbol)
);
```

### 23.4 risk_policies

```sql
CREATE TABLE IF NOT EXISTS risk_policies (
    id                          SERIAL PRIMARY KEY,
    scope                       VARCHAR(20) NOT NULL DEFAULT 'global',  -- 'global','strategy','symbol'
    scope_id                    VARCHAR(100),                           -- strategy_id or symbol
    -- Layer 1-2 (Pod 6 Engine)
    max_position_size           INTEGER DEFAULT 1000,
    max_drawdown_pct            DOUBLE PRECISION DEFAULT 5.0,
    max_loss_per_trade          DOUBLE PRECISION DEFAULT 5000,
    daily_loss_limit            DOUBLE PRECISION DEFAULT 25000,
    max_price_deviation_pct     DOUBLE PRECISION DEFAULT 5.0,
    max_exposure_inr            DOUBLE PRECISION DEFAULT 2000000,
    duplicate_order_window_ms   INTEGER DEFAULT 1000,
    -- Layer 3 (Pod 5 OMS)
    rate_limit_per_sec          INTEGER DEFAULT 10,
    global_rate_limit_per_sec   INTEGER DEFAULT 20,
    per_broker_rate_limit_per_sec INTEGER DEFAULT 5,
    max_order_value_inr         DOUBLE PRECISION DEFAULT 500000,
    max_concurrent_orders       INTEGER DEFAULT 100,
    -- Market hours
    enforce_market_hours        BOOLEAN DEFAULT TRUE,
    market_open_time            TIME DEFAULT '09:15:00',
    market_close_time           TIME DEFAULT '15:30:00',
    market_hours_buffer_min     INTEGER DEFAULT 5,
    -- Kill switch
    kill_switch_enabled         BOOLEAN DEFAULT TRUE,
    -- Metadata
    is_active                   BOOLEAN DEFAULT TRUE,
    updated_by                  INTEGER REFERENCES users(id),
    created_at                  TIMESTAMPTZ DEFAULT NOW(),
    updated_at                  TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_risk_policies_scope
    ON risk_policies (scope, scope_id) WHERE is_active = TRUE;
```

### 23.5 algo_registry (SEBI Compliance)

```sql
CREATE TABLE IF NOT EXISTS algo_registry (
    algo_id              VARCHAR(100) PRIMARY KEY,
    strategy_name        VARCHAR(200) NOT NULL,
    version              VARCHAR(50) NOT NULL,
    description          TEXT,
    approval_status      VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    exchange_approval_ref VARCHAR(100),
    approved_at          TIMESTAMPTZ,
    approved_by          VARCHAR(100),
    max_order_value      NUMERIC(20, 2),
    max_open_positions   INTEGER,
    created_at           TIMESTAMPTZ DEFAULT NOW(),
    updated_at           TIMESTAMPTZ DEFAULT NOW(),
    created_by           VARCHAR(100)
);

CREATE INDEX IF NOT EXISTS idx_algo_registry_status ON algo_registry(approval_status);
```

---

## 24. Error Handling Matrix

| Stage | Error | Detection | Recovery | Impact |
|-------|-------|-----------|----------|--------|
| **Order Validation** | Missing algo_id | `PlaceOrderRequest` validation | Reject with `ComplianceError`; return 400 | Order not placed; strategy must retry with algo_id |
| **Order Validation** | Invalid symbol/qty/price | Pydantic validation in `PlaceOrderRequest` | Reject with validation error details | Order not placed |
| **Order Validation** | Duplicate idempotency_key | `idempotency_key` check in gateway | Return existing order response (idempotent) | No duplicate submission |
| **Risk Layer 3 -- Rate Limit** | Global rate >20/sec | Sliding window counter in `RiskLayer3.check()` | Reject with `reason="global_rate_limit"` | Order rejected; strategy should back off |
| **Risk Layer 3 -- Broker Rate** | Per-broker rate >5/sec | Per-broker sliding window | Reject with `reason="broker_rate_limit"` | Order rejected; may route to different broker on retry |
| **Risk Layer 3 -- Capital** | Insufficient available capital | `order_value > available_capital_paisa` | Reject with `reason="insufficient_capital"` | Order rejected |
| **Risk Layer 3 -- Broker Health** | Circuit breaker OPEN | `circuit_breakers[broker_id].state` | Reject with `reason="broker_unhealthy"` | Order rejected; try alternate broker |
| **Risk Layer 3 -- Market Hours** | Order outside 09:15-15:30 IST | `_is_market_open()` check | Reject with `reason="market_closed"` | Order rejected (configurable override) |
| **Risk Layer 3 -- Order Value** | Order value >₹50L absolute ceiling | Hard-coded safety check | Reject with `reason="order_value_exceeds_max"` | Hard stop; cannot be overridden by config |
| **Smart Routing** | Price deviation >5% from midpoint | `abs(order_price - midpoint) / midpoint` | Reject with `reason="price_deviation_exceeded"` | Order rejected; protects against fat-finger errors |
| **Broker Submission** | Broker API timeout | `httpx.TimeoutError` or SDK exception | Order status set to ERROR; alert logged | Order not placed; strategy decides retry |
| **Broker Submission** | Broker API rejection | Broker returns error response | Status → REJECTED; publish `orders:ack` with rejection | Strategy receives rejection and may modify/retry |
| **Fill Processing** | Duplicate fill_id | `fill.fill_id in _processed_fills` | Silently skip (idempotent dedup) | No impact |
| **Fill Processing** | Fill for unknown order_id | `order not in order_map` | Log warning, skip processing | Fill orphaned (rare edge case) |
| **Fill Processing** | DB write failure (audit) | asyncpg connection error | Fire-and-forget; fill already processed in-memory | Audit trail gap; Kafka retains event |
| **Book Publisher** | Redis connection lost | `redis.ConnectionError` in pipeline | Log error, retry next interval (1s) | Pod 6 OrderFlowFeatures stale for 1-10s |
| **Redis Subscriber** | `orders:new` connection lost | Redis pubsub reconnect | Automatic reconnect; missed messages lost | Orders during disconnect not received by OMS |

---

## 25. Concurrency & Threading Model

### 25.1 Process Architecture

```
OMS runs inside Pod 5 (Backend) as part of the FastAPI async application:

┌────────────────────────────────────────────────────────────────────┐
│ Pod 5: Backend (single process, asyncio event loop via uvicorn)    │
│                                                                    │
│  Main Thread (asyncio event loop):                                 │
│  ├── FastAPI request handlers (order placement, queries)           │
│  ├── OMSGateway.place_order() → OMS Core → OrderRouter → Broker   │
│  ├── RedisOrderSubscriber.run() (background task)                  │
│  │   └── pubsub.listen() on "orders:new" channel                  │
│  ├── BookPublisher.run() (background task)                         │
│  │   └── asyncio.sleep(1.0) → publish snapshots to Redis          │
│  └── GTTMonitor.run() (background task, if enabled)                │
│      └── monitors tick stream, triggers GTT orders                 │
│                                                                    │
│  All I/O is async (asyncpg, aioredis, httpx.AsyncClient)          │
│  No thread pool needed -- single-threaded async model              │
└────────────────────────────────────────────────────────────────────┘
```

### 25.2 Concurrency Hazards

| Hazard | Location | Mitigation |
|--------|----------|------------|
| Concurrent order placement (API + Redis subscriber) | `OMSCore.place_order()` | Single asyncio event loop guarantees serial execution of coroutines; no locks needed |
| Fill processing race with cancel | `FillTracker.process_fill()` vs `cancel_order()` | Both run on same event loop; `order_map` access is serial within async context |
| Book snapshot read during mutation | `BookPublisher.run()` reads while `PriceLevelTree` mutates | Single-threaded: `all_snapshots()` runs atomically between awaits |
| Position update race between fills | Multiple fills for same order arriving rapidly | Cumulative `filled_quantity` update is atomic per-fill within `process_fill()` |
| Redis pub/sub message ordering | `orders:ack` and `orders:fill` published separately | Both published in sequence within `process_fill()`; Pod 6 may receive slightly out of order |

### 25.3 Connection Pools

| Resource | Pool Config | Lifecycle | Notes |
|----------|-------------|-----------|-------|
| asyncpg (order persistence) | Shared pool from Backend app | App startup → shutdown | Fire-and-forget writes for audit trail |
| aioredis (OMS pub/sub, DB 5) | Shared from `OMS_REDIS_URL` | App startup → shutdown | Used by RedisOrderSubscriber + BookPublisher + FillTracker |
| Broker SDK connections | Per-broker, persistent | Created on broker login, refreshed by Pod 7 token tasks | Stateful WebSocket for some brokers (Fyers) |

---

## 26. Security Considerations

### 26.1 Risk Analysis

| Asset | Threat | Control | Residual Risk |
|-------|--------|---------|---------------|
| Order parameters (price, qty) | Fat-finger / manipulation | Layer 3 risk checks: price deviation <5%, max value ₹50L, rate limiting | Low -- multi-layer defense |
| Algo ID compliance | Unregistered algo trading | `ComplianceError` if `algo_id` missing or not in `algo_registry` | Low -- enforced at gateway |
| Broker API credentials | Token leakage | Stored encrypted in `broker_credentials` table (AES-256-GCM); loaded at runtime | Medium -- tokens in memory during trading |
| Order state in-memory | State corruption on crash | Kafka event log is source of truth; Redis projections for fast reads; DB for recovery | Low -- event sourcing provides replay |
| Redis pub/sub channels | Message injection | Redis bound to Docker network; no external access | Medium -- no auth by default |
| Fill dedup set | Memory exhaustion | `_processed_fills` set bounded by TTL (86400s); old entries pruned | Low |
| gRPC channel (future remote mode) | Man-in-the-middle | `grpc.aio.insecure_channel` in dev; TLS required for production | High in production if not configured |

### 26.2 Input Validation at OMS Boundary

| Input | Validation | Reject Condition |
|-------|------------|-----------------|
| `PlaceOrderRequest.algo_id` | Must exist in `algo_registry` with `approval_status='APPROVED'` | Missing or unapproved |
| `PlaceOrderRequest.quantity` | Must be > 0, <= `max_position_size` from `risk_policies` | Zero, negative, or exceeds limit |
| `PlaceOrderRequest.price_paisa` | Must be > 0 for LIMIT orders; deviation < `max_price_deviation` from midpoint | Zero or excessive deviation |
| `PlaceOrderRequest.idempotency_key` | Checked against recent orders (dedup) | Duplicate within TTL window |
| `OrderSide`, `OrderType`, `ProductType` | Enum validation (Pydantic) | Invalid enum value |
| `symbol` | String validation; must match instrument master | Invalid format |

---

## 27. Latency Budget

### 27.1 Order Placement Lifecycle (p95 / p99 targets)

| Stage | p95 | p99 | Notes |
|-------|-----|-----|-------|
| API request parsing + validation | <2ms | <5ms | Pydantic validation of `PlaceOrderRequest` |
| Risk Layer 3 checks (6 checks) | <1ms | <2ms | In-memory sliding windows + Redis position lookup |
| Order book insertion | <0.1ms | <0.5ms | O(log n) for new price, O(1) for existing |
| Broker selection scoring | <1ms | <2ms | Weighted scoring across 2-4 brokers |
| Broker API call (network) | 50ms | 200ms | Dominant factor; varies by broker |
| Fill processing (on fill callback) | <2ms | <5ms | Update order, compute slippage, update book |
| Redis publish (ack + fill) | <1ms | <3ms | Two PUBLISH commands to Pod 6 |
| Kafka audit publish | <5ms | <10ms | Async fire-and-forget to `order.events` |
| **Total OMS internal (excl. broker)** | **<5ms** | **<15ms** | Meets <5ms target from Section 1 |
| **Total end-to-end (incl. broker)** | **<60ms** | **<220ms** | Dominated by broker network latency |

### 27.2 Book State Publishing

| Operation | p95 | p99 | Notes |
|-----------|-----|-----|-------|
| `all_snapshots()` generation | <1ms | <3ms | Iterate all SymbolBook instances |
| Redis pipeline (SET per symbol) | <5ms | <15ms | Pipeline of N SET commands + summary |
| Total publish cycle | <6ms | <18ms | Every 1.0 second (configurable) |
