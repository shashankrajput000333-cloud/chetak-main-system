# TDD - Order Management System (OMS)

| Field           | Value                                      |
| --------------- | ------------------------------------------ |
| Tech Lead       | @shashank-rajput                           |
| Product Manager | N/A (infrastructure component)             |
| Team            | Backend Engineering                        |
| Epic/Ticket     | Pod 5 -- Backend API + OMS                 |
| Design Doc      | [OMS_ARCHITECTURE.md](../design/OMS_ARCHITECTURE.md), [DOMAIN_ANALYSIS.md](../design/DOMAIN_ANALYSIS.md) |
| Status          | Draft                                      |
| Created         | 2026-02-10                                 |
| Last Updated    | 2026-02-10                                 |

---

## Context

The Chetak Trading Platform is an algorithmic trading system for Indian equities (NSE/BSE) operating within a 10-pod Kubernetes architecture. The platform supports 4 brokers (Fyers, Zerodha, Upstox, Shoonya), up to 5,000 symbols, and 20 concurrent strategies per engine instance.

**Background**: The OMS is a critical subsystem within Pod 5 (Backend API) responsible for the entire order lifecycle -- from receiving order requests from the Strategy Engine (Pod 6) to routing them to broker APIs, tracking fills, computing slippage, and publishing order book state back to the engine for ML feature computation.

**Domain**: Algorithmic trading infrastructure. The OMS sits at the intersection of strategy execution (Pod 6), broker connectivity (external APIs), and market data (Pod 4), making it one of the most integration-heavy modules in the system.

**Stakeholders**:
- **Strategy Engine (Pod 6)**: Submits orders, consumes fills and book state
- **Frontend (Pod 9)**: Displays order status, portfolio, and P&L
- **Risk System (Pod 6)**: Relies on OMS Layer 3 checks as the last defence before broker submission
- **Audit/Compliance**: Requires immutable order event logs via Kafka
- **Operations**: Needs observability into order flow, slippage, and broker health

---

## Problem Statement & Motivation

### Problems We're Solving

- **Problem 1: No unified order lifecycle management**
  - Impact: Without a central OMS, each strategy would need to track its own orders, leading to duplicate fills, position drift, and no cross-strategy risk enforcement.

- **Problem 2: Tight coupling prevents future scaling**
  - Impact: A monolithic order handler embedded in the API layer cannot be extracted to a separate pod when order volume exceeds 100 orders/sec. The OMS must be separable from day one (Design Principle P5).

- **Problem 3: No smart order routing**
  - Impact: Without broker scoring and routing logic, all orders go to a single broker regardless of latency, cost, or capacity. This wastes money on fees and increases fill times.

- **Problem 4: No order book state for ML features**
  - Impact: The Strategy Engine's ML inference module needs bid/ask volume, spread, and order imbalance data from the OMS. Without a book state publisher, these features return NaN, degrading model accuracy.

### Why Now?

- The OMS is on the critical implementation path: Pod 6 (Strategy Engine) cannot place real orders without it
- The separable architecture (OMSGateway interface) must be designed before any code is written, as retrofitting abstraction layers is 3-5x more expensive
- Broker integrations (Fyers, Zerodha) are already partially built in the legacy codebase and need migration to the new architecture

### Impact of NOT Solving

- **Business**: Cannot execute live trades. The platform remains simulation-only.
- **Technical**: Strategy Engine accumulates technical debt by implementing ad-hoc order tracking per strategy. Position drift between Engine and brokers becomes undetectable.
- **Users**: No order visibility, no fill tracking, no slippage monitoring. Zero operational confidence.

---

## Scope

### In Scope (V1 -- MVP)

- OMSGateway abstract interface with `LocalOMSGateway` (in-process) implementation
- PyLimitBook-inspired order book data structures (integer prices, SortedDict + DLL)
- Order lifecycle state machine (NEW → SUBMITTED → ACCEPTED → PARTIAL → FILLED/CANCELLED/REJECTED)
- Smart order routing with weighted broker scoring (latency, cost, reliability, capacity)
- Fill tracking with deduplication, average price computation, and slippage calculation
- Layer 3 risk checks (rate limiting, capital check, broker health, market hours, order value cap)
- Advanced order types: Bracket, Cover, GTT
- Book state publisher to Redis (bid/ask volume, spread, imbalance) for Pod 6 ML features
- Redis pub/sub communication (orders:new, orders:ack, orders:fill on DB 5)
- Kafka audit publisher (order.events topic for Pod 7 persistence)
- Prometheus metrics (20+ counters, histograms, gauges)
- Health and readiness endpoints

### Out of Scope (V1)

- `GrpcOMSGateway` implementation (future Pod 5b extraction)
- Iceberg order execution (deferred to V2)
- TWAP order execution (deferred to V2)
- Multi-leg option order support
- Broker-side order book aggregation (we track OMS-managed orders only)
- FIX protocol support
- DMA (Direct Market Access) bypass

### Future Considerations (V2+)

- Pod extraction via `OMS_MODE=remote` with gRPC (when >100 orders/sec)
- Iceberg and TWAP advanced execution algorithms
- Cross-broker arbitrage routing
- Historical order analytics dashboard
- Order replay for debugging

---

## Technical Solution

### Architecture Overview

The OMS is a **separable module** within Pod 5, accessed exclusively through the `OMSGateway` interface. This enables future extraction to a standalone pod without changing any calling code.

**Key Components**:

| Component | Responsibility |
|-----------|---------------|
| `OMSGateway` (ABC) | Single entry point; abstracts local vs remote |
| `LocalOMSGateway` | In-process adapter; delegates to `OMSCore` |
| `OMSCore` | Wires all OMS components together |
| `BookManager` | Manages per-symbol order books (`SymbolBook`) |
| `PriceLevelTree` | SortedDict-based price level management (O(log N) lookup) |
| `OrderList` | Doubly-linked list per price level (O(1) FIFO operations) |
| `OrderLifecycleManager` | State machine for order transitions |
| `OrderRouter` | Weighted broker selection and routing |
| `FillTracker` | Fill deduplication, average price, slippage |
| `RiskLayer3` | Rate limiter, capital check, broker health, market hours |
| `AdvancedOrderEngine` | Bracket, Cover, GTT parent/child management |
| `SlippageMonitor` | Per-fill slippage computation and alerts |
| `BookPublisher` | Publishes book state to Redis for Pod 6 |
| `RedisOrderSubscriber` | Listens for orders from Pod 6 via Redis pub/sub |

**Architecture Diagram**:

```mermaid
graph TD
    subgraph "Pod 6: Strategy Engine"
        SE[Strategy Engine] -->|Redis pub/sub<br>orders:new| RS
    end

    subgraph "Pod 5: Backend API + OMS"
        RS[RedisOrderSubscriber] --> GW[OMSGateway]
        API[REST API] --> GW
        GW --> CORE[OMSCore]
        CORE --> RL3[RiskLayer3]
        RL3 -->|pass| OLC[OrderLifecycleManager]
        RL3 -->|reject| RS2[Redis orders:ack]
        OLC --> BM[BookManager]
        OLC --> OR[OrderRouter]
        OR -->|select broker| BA[Broker Adapters]
        BA -->|submit| EXT((Broker APIs))
        EXT -->|fill callback| FT[FillTracker]
        FT --> SM[SlippageMonitor]
        FT -->|update book| BM
        FT -->|publish fill| RS3[Redis orders:fill]
        BM --> BP[BookPublisher]
        BP -->|oms:book:symbol| REDIS[(Redis DB 5)]
        CORE --> AOE[AdvancedOrderEngine]
        AOE -->|child orders| OLC
        OLC -->|events| KP[Kafka Producer]
        KP --> KAFKA[(Kafka order.events)]
    end

    subgraph "Pod 7: Workers"
        KAFKA --> HW[Historical Writer]
    end

    RS3 -->|fills| SE
    RS2 -->|ack/reject| SE
```

### Data Flow

1. **Order Submission**: Pod 6 publishes `OrderRequest` to Redis `orders:new` (DB 5)
2. **Ingestion**: `RedisOrderSubscriber` deserializes and calls `OMSGateway.place_order()`
3. **Risk Check**: `RiskLayer3` validates rate limit, capital, broker health, market hours, order value
4. **Book Entry**: `OrderLifecycleManager` transitions to SUBMITTED, adds to `BookManager`
5. **Routing**: `OrderRouter` selects broker via weighted scoring, submits to broker API
6. **Acknowledgement**: Broker returns ACK/REJECT, published to `orders:ack` channel
7. **Fill**: Broker sends fill callback, `FillTracker` deduplicates, computes avg price + slippage
8. **Book Update**: `BookManager` removes/reduces filled order from book
9. **Publish**: Fill published to `orders:fill` (Pod 6), book state to `oms:book:{symbol}` (ML features)
10. **Audit**: All events published to Kafka `order.events` for Pod 7 persistence

### APIs & Endpoints

| Endpoint | Method | Description | Auth |
|----------|--------|-------------|------|
| `/api/v1/orders` | GET | List orders with filters (strategy, symbol, status) | JWT |
| `/api/v1/orders/{order_id}` | GET | Get order details + fills | JWT |
| `/api/v1/orders` | POST | Place order (manual, from frontend) | JWT + PIN |
| `/api/v1/orders/{order_id}/cancel` | POST | Cancel pending order | JWT |
| `/api/v1/orders/bulk-cancel` | POST | Cancel all orders for strategy | JWT + PIN |
| `/api/v1/positions` | GET | Get current positions per strategy | JWT |
| `/api/v1/oms/health` | GET | OMS health status | None |
| `/api/v1/oms/metrics` | GET | Prometheus metrics | None |

### Database Changes

**Modified Tables** (already defined in IMPLEMENTATION_BLUEPRINT.md):

- `orders` -- Expanded with OMS paisa columns (`price_paisa`, `trigger_price_paisa`, etc.), status states, parent_order_id for bracket/cover
- `fills` -- New table for immutable fill records with deduplication key
- `positions` -- New table for Engine position snapshots

**Indexes**:
- `orders(strategy_id, created_at DESC)` -- Strategy order history
- `orders(symbol, created_at DESC)` -- Symbol order history
- `orders(status) WHERE status NOT IN ('filled','cancelled','rejected')` -- Active orders (partial index)
- `fills(order_id)` -- Fills by order
- `fills(strategy_id, timestamp DESC)` -- Strategy fill history

**Data Model: Integer Prices (Paisa)**:

All prices stored as `BIGINT` in paisa units (1 paisa = ₹0.01). This eliminates floating-point arithmetic in the order book, following the PyLimitBook pattern. Conversion: `₹2456.75 = 245675 paisa`.

---

## Alternatives Considered

| Option | Pros | Cons | Why Not Chosen |
|--------|------|------|----------------|
| **Option A: Separable OMSGateway (Chosen)** | + Future pod extraction via config toggle<br>+ Clean interface boundary<br>+ In-process fast path (no network latency) | - Slight abstraction overhead<br>- Must maintain gateway interface | **Chosen** -- Design Principle P5 requires splittability. 1-2% overhead is acceptable for architectural flexibility. |
| Option B: Direct OMS in API layer | + Simpler (no gateway abstraction)<br>+ Slightly less code | - Cannot extract without major refactor<br>- Tight coupling to API lifecycle<br>- Violates P5 | Retrofit cost is 3-5x higher than building the interface upfront. |
| Option C: Standalone OMS pod from day 1 | + Already isolated<br>+ Independent scaling | - Adds network latency (gRPC round-trip ~1ms)<br>- Extra pod management overhead<br>- Over-engineering for current volume (<100 orders/sec) | Premature optimization. Current volume doesn't justify the operational complexity. Extract when needed. |
| Option D: Use existing open-source OMS (e.g., OpenAlgo) | + Ready-made<br>+ Community support | - Not designed for Indian multi-broker<br>- No PyLimitBook-style data structures<br>- Heavy customization needed | Would require more customization than building purpose-built. No open-source OMS supports 4 Indian brokers natively. |

**Decision Criteria**:
1. Separation of concerns / future extractability (weight: 40%)
2. Latency impact on order path (weight: 30%)
3. Implementation complexity (weight: 20%)
4. Operational overhead (weight: 10%)

**Why Option A Won**: Highest score on extractability (the primary design requirement) with negligible latency impact since the gateway is in-process. The abstraction boundary also makes unit testing significantly easier.

---

## Risks

| Risk | Impact | Probability | Mitigation |
|------|--------|-------------|------------|
| **Broker API downtime** | High -- orders cannot be submitted | Medium | Circuit breaker per broker. OrderRouter falls back to next-highest-scored broker. Dead letter queue for failed orders. |
| **Fill deduplication failure** | High -- double-counted positions, incorrect P&L | Low | FillTracker uses `fill_id` as deduplication key. Idempotent processing. Reconciliation every 30 minutes against OMS and Engine. |
| **Position drift between Engine and OMS** | High -- Engine trades on stale position data | Medium | Bidirectional reconciliation (Section 13.4 of OMS_ARCHITECTURE.md). OMS is authoritative. Engine corrects to match OMS. |
| **Redis DB 5 outage** | High -- order channel breaks, no fills published | Low | Retry with exponential backoff. Kafka audit log provides secondary recovery path. Circuit breaker on Redis operations. |
| **Integer overflow on paisa prices** | Medium -- corrupted order prices | Very Low | BIGINT supports up to ₹92 trillion (9.2 * 10^16 paisa). Validation check on input: reject if price > ₹10,00,000. |
| **Market hours drift (NTP)** | Medium -- orders rejected outside hours | Low | Use NTP-synced server time. 5-minute buffer before/after market hours. Configurable override for testing. |
| **Advanced order (bracket) child orphan** | Medium -- stop-loss leg not placed after entry fills | Medium | Transactional child order creation: if child fails, cancel parent. Periodic orphan scan every 60 seconds. |
| **Scope creep (Iceberg/TWAP in V1)** | Medium -- delays core delivery | High | Strict scope: Iceberg and TWAP explicitly deferred to V2. Code review gate on scope additions. |

---

## Implementation Plan

| Phase | Task | Description | Estimate |
|-------|------|-------------|----------|
| **Phase 1: Core Models** | `models.py` | ManagedOrder, FillRecord, enums, paisa utilities | 1d |
| | `config.py` | OMSConfig, environment variable parsing | 0.5d |
| | `gateway.py` | OMSGateway ABC + LocalOMSGateway | 0.5d |
| **Phase 2: Order Book** | `order_book.py` | PriceLevelTree, OrderList (DLL), SymbolBook, BookManager | 2d |
| | `order_lifecycle.py` | State machine, transition validation | 1d |
| **Phase 3: Routing & Risk** | `order_router.py` | Weighted broker scoring, spread-aware routing | 1.5d |
| | `risk_layer3.py` | Rate limiter, capital check, broker health, market hours | 1.5d |
| **Phase 4: Fill & Slippage** | `fill_tracker.py` | Fill processing, dedup, avg price, slippage | 1d |
| | `slippage_monitor.py` | Per-fill tracking, threshold alerts | 0.5d |
| **Phase 5: Communication** | `redis_subscriber.py` | Subscribe to orders:new, parse OrderRequest | 1d |
| | `book_publisher.py` | Publish book state to Redis oms:book:{symbol} | 0.5d |
| | Kafka publisher | Publish to order.events topic | 0.5d |
| **Phase 6: Advanced Orders** | `advanced_orders.py` | BracketOrderMgr, CoverOrderMgr, GTTMonitor | 2d |
| **Phase 7: Integration** | `__init__.py` (OMSCore) | Wire all components, startup/shutdown lifecycle | 1d |
| | API endpoints | REST controllers for order CRUD | 1d |
| **Phase 8: Observability** | `metrics.py` | 20+ Prometheus metrics | 0.5d |
| | `health.py` | Health/ready endpoints | 0.5d |
| **Phase 9: Testing** | Unit tests | test_order_book, test_lifecycle, test_risk_layer3, test_fill_tracker | 3d |
| | Integration tests | test_oms_core (full flow), test_redis_communication | 2d |

**Total Estimate**: ~21 days (4 weeks)

**Dependencies**:
- Broker adapter interfaces (Fyers, Zerodha) must be defined before Phase 3
- Redis DB 5 must be configured before Phase 5
- Kafka order.events topic must exist before Phase 5
- Pod 6 OrderRequest schema must be finalized before Phase 5

**Critical Path**: Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5 → Phase 7

---

## Security Considerations

### Authentication & Authorization

- **Frontend → OMS (via API)**: JWT authentication required. PIN re-authentication for order placement and bulk cancellation.
- **Pod 6 → OMS (via Redis)**: Internal channel, secured by Redis `requirepass`. No user-level auth (machine-to-machine trust within cluster).
- **OMS → Broker APIs**: OAuth2 tokens per broker, stored encrypted in TimescaleDB `broker_credentials` table (AES-256-GCM). Tokens refreshed every 30 minutes by Pod 7 Celery task.

### Data Protection

- **Broker credentials**: Encrypted at rest (AES-256-GCM), decryption key in HashiCorp Vault (prod) or K8s Secret (dev). Never logged.
- **Order data**: Not PII, but contains financial activity. Retained in TimescaleDB for 90 days (audit), then compressed.
- **Redis channels**: Password-protected. No public exposure. Network policy restricts access to Pods 5 and 6 only.

### Risk Controls (Layer 3)

| Check | Enforcement | Default Limit |
|-------|-------------|---------------|
| Rate limiting | Token bucket per strategy | 10 orders/sec |
| Capital check | Order value < available capital | Per-strategy capital allocation |
| Broker health | Circuit breaker score > 0.5 | Auto-fallback to healthy broker |
| Market hours | Reject outside 09:15-15:30 IST | 5-min buffer configurable |
| Max order value | Single order cap | ₹5,00,000 |
| Max position size | Per-symbol quantity limit | Configurable per strategy |

### Audit Trail

Every order event (create, submit, ack, fill, cancel, reject) is published to Kafka `order.events` topic. Pod 7 Historical Writer persists to TimescaleDB `audit_log` table. Immutable, append-only. Retained for 90 days minimum.

---

## Testing Strategy

| Test Type | Scope | Coverage Target | Approach |
|-----------|-------|-----------------|----------|
| **Unit Tests** | Order book, lifecycle, risk checks, fill tracker | >85% | pytest with mock broker adapters |
| **Integration Tests** | Full OMS flow (order → route → fill → publish) | Critical paths | pytest + Redis testcontainer + mock Kafka |
| **Property-Based Tests** | Order book invariants (sorted, no duplicates) | Data structure correctness | Hypothesis library |
| **Performance Tests** | Order throughput, book operations | 1000 orders/sec sustained | locust + custom benchmarks |

### Test Scenarios

**Unit Tests**:
- Order book: insert, cancel, partial fill, full fill maintain sorted order
- Price level tree: O(log N) insert/lookup verified with large N
- Order list (DLL): O(1) append/remove, FIFO ordering maintained
- Lifecycle: valid transitions succeed, invalid transitions raise error
- Risk Layer 3: rate limit exceeded → reject, insufficient capital → reject
- Fill tracker: duplicate fill_id → ignored, avg price computed correctly
- Paisa conversion: round-trip accuracy for all price formats

**Integration Tests**:
- End-to-end: Redis orders:new → OMS → mock broker → fill → Redis orders:fill
- Bracket order: entry fills → stop-loss and target child orders created
- Broker failover: primary broker circuit-breaks → order routed to secondary
- Reconciliation: Engine position vs OMS fills → discrepancy detected and corrected

**Performance Tests**:
- Target: 1,000 order insertions/sec into order book
- Target: Book state publish latency < 5ms
- Target: End-to-end order-to-ack < 10ms (excluding broker round-trip)

---

## Monitoring & Observability

### Metrics to Track

| Metric | Type | Alert Threshold | Dashboard |
|--------|------|-----------------|-----------|
| `oms_orders_total{side,type,status}` | counter | N/A (informational) | Grafana: OMS Overview |
| `oms_order_latency_seconds{phase}` | histogram | p99 > 10ms (excl. broker) | Grafana: OMS Latency |
| `oms_fills_total{broker}` | counter | N/A | Grafana: Fill Activity |
| `oms_slippage_paisa{symbol}` | histogram | p95 > 50 paisa | Alert: Excessive Slippage |
| `oms_risk_rejections_total{reason}` | counter | > 50 in 5 min | Alert: Risk Rejection Spike |
| `oms_broker_health_score{broker}` | gauge | < 0.5 for any broker | Alert: Broker Degraded |
| `oms_book_depth{symbol,side}` | gauge | N/A | Grafana: Book Depth |
| `oms_book_publish_latency_seconds` | histogram | p99 > 50ms | Alert: Book Publish Slow |
| `oms_pending_orders` | gauge | > 500 | Alert: Order Backlog |
| `oms_redis_publish_errors_total` | counter | > 0 for 2 min | Alert: Redis Publish Failing |

### Structured Logging

All OMS operations use structured JSON logging:

```json
{
  "level": "info",
  "timestamp": "2026-02-10T10:15:30.123Z",
  "service": "oms",
  "message": "Order filled",
  "context": {
    "order_id": "ORD-20260210-001",
    "strategy_id": "ema_cross_1",
    "symbol": "RELIANCE",
    "side": "buy",
    "quantity": 10,
    "fill_price_paisa": 245675,
    "slippage_paisa": 25,
    "broker": "fyers",
    "duration_ms": 45
  }
}
```

**What NOT to Log**: Broker API keys, OAuth tokens, user passwords.

### Alerts

| Alert | Severity | Channel | Action |
|-------|----------|---------|--------|
| Broker health < 0.5 | P2 (High) | Telegram + Grafana | Investigate broker, check API status page |
| Risk rejection spike (>50 in 5 min) | P2 (High) | Telegram | Check if strategy is misbehaving or limits too tight |
| Slippage > 50 paisa (p95) | P2 (High) | Telegram | Review broker latency, check market conditions |
| Redis publish errors | P1 (Critical) | Telegram | Check Redis health, Pod 6 will lose fill updates |
| OMS health endpoint down | P1 (Critical) | Telegram | K8s will restart pod. Check logs for crash reason. |

---

## Rollback Plan

### Deployment Strategy

- **Feature Flag**: `OMS_ENABLED=true` in Pod 5 environment
- **Phased Rollout**:
  - Phase 1: Paper trading only (OMS routes to mock broker) -- 3 days
  - Phase 2: Single broker (Fyers), single strategy -- 3 days
  - Phase 3: All brokers, limited strategies (5) -- 3 days
  - Phase 4: Full production (all strategies)

### Rollback Triggers

| Trigger | Action |
|---------|--------|
| Fill deduplication failure detected | **Immediate**: Halt all strategies via Kill Switch, investigate |
| Position drift > 1% between Engine and OMS | **Immediate**: Halt affected strategy, manual reconciliation |
| Error rate > 5% on order submissions | **Rollback**: Set `OMS_ENABLED=false`, route orders directly to broker adapters (bypass OMS) |
| Redis DB 5 unreachable for > 2 minutes | **Degrade**: Switch to direct broker submission, log orders for later reconciliation |
| Broker API integration failure > 50% | **Failover**: Route to healthy broker. If all brokers fail, halt trading via Kill Switch. |

### Rollback Steps

**1. Immediate Rollback (< 2 minutes)**:
- Set `OMS_ENABLED=false` in Pod 5 config
- Pod 5 bypasses OMS, routes orders directly to broker adapters
- Strategy Engine continues operating (orders still flow, just without OMS tracking)

**2. Data Reconciliation** (post-rollback):
- Compare broker order history with OMS `orders` table
- Identify any fills missed during OMS downtime
- Manually reconcile positions
- Generate incident report

**3. Communication**:
- Notify via Telegram bot (automated alert)
- Log incident in audit_log table
- Schedule post-mortem within 24 hours

### Post-Rollback

- Root cause analysis within 24 hours
- Fix validated with full test suite + regression test for the specific failure
- Re-deploy following same phased rollout strategy
- Extended monitoring period (7 days) after re-deployment

---

## Success Metrics

### Technical Metrics

| Metric | Baseline | Target | Measurement |
|--------|----------|--------|-------------|
| Order placement latency (OMS internal) | N/A (new) | <5ms (p99) | Prometheus `oms_order_latency_seconds` |
| Cancel/modify lookup | N/A | O(1), <1ms | Prometheus histogram |
| Best bid/ask query | N/A | O(1), <0.1ms | Benchmark tests |
| Fill deduplication accuracy | N/A | 100% (zero duplicates) | Integration tests + monitoring |
| Book state publish latency | N/A | <5ms per snapshot | Prometheus `oms_book_publish_duration_ms` |
| Max concurrent orders | N/A | 10,000 without degradation | Load test |
| OMS uptime | N/A | 99.95% during market hours | Kubernetes liveness probe |
| Test coverage | 0% | >85% unit, 100% critical paths | pytest-cov |

### Business Metrics

| Metric | Baseline | Target | Measurement |
|--------|----------|--------|-------------|
| Order routing savings | Single broker | >5% fee reduction via smart routing | Post-launch cost analysis |
| Slippage reduction | Unmeasured | <10 bps average | `oms_slippage_paisa` histogram |
| Position accuracy | No reconciliation | Zero drift after reconciliation cycle | Reconciliation audit logs |
| Broker failover time | Manual | <2 seconds (automated) | Circuit breaker metrics |
| Risk rejection false-positive rate | N/A | <1% | Risk rejection + manual review |

### V1 Launch Criteria

Before moving to production (Phase 4 of rollout), all of the following must be true:

- [ ] All 9 implementation phases complete with passing tests
- [ ] Unit test coverage >85%
- [ ] Zero fill deduplication errors in 3 consecutive paper trading days
- [ ] End-to-end latency <10ms (excluding broker) under 100 orders/sec load
- [ ] Successfully processed 10,000+ paper trades across all 4 brokers
- [ ] Reconciliation engine catches and corrects 100% of injected position drifts
- [ ] All P1/P2 alerts validated with synthetic failure injection

---

## Glossary & Domain Terms

### Trading Terms

| Term | Description |
|------|-------------|
| **Paisa** | Smallest unit of Indian currency (1 paisa = ₹0.01). All OMS prices are stored as integer paisa to eliminate floating-point errors. |
| **Slippage** | Difference between expected price and actual fill price. Measured in paisa or basis points (bps). |
| **Bracket Order** | Three-legged order: entry + stop-loss + target. Child orders are created automatically when entry fills. |
| **Cover Order** | Two-legged order: entry + mandatory stop-loss. Compulsory stop-loss for intraday MIS orders. |
| **GTT (Good Till Triggered)** | Conditional order that activates when a price threshold is breached. Can persist across days. |
| **Iceberg Order** | Large order split into smaller visible slices to reduce market impact (V2). |
| **TWAP** | Time-Weighted Average Price execution: spreads a large order over time intervals (V2). |
| **Fill** | Confirmation from broker that an order (or part of it) has been executed at a specific price and quantity. |
| **Circuit Breaker** | Pattern that prevents cascading failures by temporarily stopping requests to a degraded broker. |
| **MIS** | Margin Intraday Square-off. Intraday product type; positions auto-squared off before market close. |
| **CNC** | Cash and Carry. Delivery-based product type for equity; positions held overnight. |
| **NRML** | Normal product type for F&O positions; held until expiry or manual exit. |

### System Terms

| Term | Description |
|------|-------------|
| **OMSGateway** | Abstract interface through which all consumers access OMS. Enables future pod extraction (P5). |
| **LocalOMSGateway** | In-process implementation of OMSGateway. Used when `OMS_MODE=local`. |
| **GrpcOMSGateway** | Network implementation of OMSGateway (V2). Used when `OMS_MODE=remote`. |
| **OMSCore** | Central coordinator that wires all OMS components together. |
| **PriceLevelTree** | SortedDict-based data structure mapping price (paisa) → OrderList. O(log N) insert/lookup. |
| **OrderList** | Doubly-linked list of orders at a single price level. O(1) FIFO append/remove. |
| **SymbolBook** | Per-symbol order book containing bid-side and ask-side PriceLevelTrees. |
| **BookManager** | Manages all SymbolBooks. Provides book state snapshots for ML features. |
| **Layer 3 Risk** | OMS-level risk checks (rate limiting, capital, broker health). Layers 1-2 are in Pod 6 (Engine). |
| **Design Principle P5** | Every co-located service must be splittable into its own pod via environment variable toggle. |
| **Redis DB 5** | Dedicated Redis database for OMS order channels, acknowledgements, fills, and book snapshots. |

### Acronyms

| Acronym | Full Form |
|---------|-----------|
| **OMS** | Order Management System |
| **DLL** | Doubly-Linked List |
| **ABC** | Abstract Base Class |
| **gRPC** | Google Remote Procedure Call |
| **bps** | Basis Points (1 bps = 0.01%) |
| **IST** | Indian Standard Time (UTC+05:30) |
| **NSE** | National Stock Exchange of India |
| **BSE** | Bombay Stock Exchange |
| **P&L** | Profit and Loss |
| **SL** | Stop-Loss |
| **SL-M** | Stop-Loss Market |

---

## Dependencies

### Internal Dependencies

| Dependency | Pod | Owner | Status | Risk | Notes |
|------------|-----|-------|--------|------|-------|
| TimescaleDB (orders, fills, positions tables) | Pod 1 | Infrastructure | DDL defined in IMPLEMENTATION_BLUEPRINT.md | Low | Schema ready; init.sql must include OMS tables |
| Redis 7.2+ (DB 5) | Pod 2 | Infrastructure | Config defined | Low | Dedicated DB for OMS; no sharing with Celery (DB 0) or ticks (DB 1) |
| Kafka (order.events topic) | Pod 3 | Infrastructure | Topic defined | Low | 6 partitions, LZ4 compression, 7-day retention |
| Broker Adapters (BaseBroker ABC) | Pod 5 | Backend | Partially ported from legacy | Medium | 4 broker implementations needed; legacy code exists for Fyers and Zerodha |
| Strategy Engine OrderRequest schema | Pod 6 | Engine Team | Defined in STRATEGY_ENGINE_ARCHITECTURE.md | Low | Binary struct format (40 bytes) already specified |
| Historical Writer (Kafka consumer) | Pod 7 | Worker Team | Architecture defined in WORKER_ARCHITECTURE.md | Low | Consumes order.events topic for persistence |
| Protobuf definitions (oms_service.proto) | Shared | Proto | Defined in OMS_ARCHITECTURE.md Section 14 | Low | Required for future GrpcOMSGateway |

### External Dependencies

| Dependency | Type | Owner | Status | Risk | Notes |
|------------|------|-------|--------|------|-------|
| Fyers API v3 | Broker API | Fyers Inc. | Production-ready | Medium | OAuth2 auth, WebSocket for order updates |
| Zerodha Kite Connect API v3 | Broker API | Zerodha | Production-ready | Medium | API key + access token, Postback URL for fills |
| Upstox API v2 | Broker API | Upstox | Production-ready | Medium | OAuth2, WebSocket for order updates |
| Shoonya API (Finvasia) | Broker API | Finvasia | Production-ready | Medium | Token-based auth, limited documentation |
| `sortedcontainers` (Python) | Library | Open source | Stable (v2.4+) | Very Low | SortedDict for PriceLevelTree |
| `orjson` (Python) | Library | Open source | Stable (v3.9+) | Very Low | Fast JSON serialization for Redis pub/sub |
| `asyncpg` (Python) | Library | Open source | Stable (v0.29+) | Very Low | Async PostgreSQL driver for TimescaleDB |
| `aiokafka` (Python) | Library | Open source | Stable (v0.10+) | Low | Async Kafka producer for audit events |
| `redis[hiredis]` (Python) | Library | Open source | Stable (v5.0+) | Very Low | Async Redis client with hiredis C parser |

### Blockers

| Blocker | Impact | ETA | Mitigation |
|---------|--------|-----|------------|
| Broker adapter interface standardization | Cannot start Phase 3 (routing) | Week 1 | Define BaseBroker ABC first; mock remaining brokers |
| Upstox/Shoonya API credentials for testing | Cannot integration-test all 4 brokers | TBD | Test with Fyers + Zerodha first; mock others |
| Redis DB 5 provisioning in dev environment | Cannot start Phase 5 (communication) | Week 1 | Use local Redis with DB 5 for development |

---

## Performance Requirements

### Latency Targets

| Operation | Requirement | Measurement | Notes |
|-----------|-------------|-------------|-------|
| Order placement (OMS internal) | <5ms (p99) | Prometheus histogram | Excludes broker round-trip |
| Order cancel/modify lookup | <1ms (p99) | Prometheus histogram | O(1) via `order_map` dict |
| Best bid/ask query | <0.1ms (p99) | Benchmark test | Cached, invalidated on mutation |
| Fill processing (dedup + slippage) | <2ms (p99) | Prometheus histogram | Single fill event |
| Book state publish (per symbol) | <5ms (p99) | Prometheus histogram | Serialize + Redis SET |
| Risk Layer 3 check | <1ms (p99) | Prometheus histogram | All 6 checks combined |
| End-to-end (order → ack, excl. broker) | <10ms (p99) | Prometheus histogram | Risk + lifecycle + routing |

### Throughput Targets

| Metric | Requirement | Load Test Profile |
|--------|-------------|-------------------|
| Order insertions/sec (book) | 1,000 sustained | locust: 1000 VUs, 60s ramp, 300s sustain |
| Fill processing/sec | 500 sustained | Synthetic fill events from mock brokers |
| Book state publishes/sec | 100 symbols/sec | 100 active symbols, 1s publish interval |
| Concurrent managed orders | 10,000 | Insert 10K orders, verify no degradation |
| Redis pub/sub messages/sec | 2,000 (orders + fills + acks) | Peak trading scenario |

### Memory Budget

| Component | Allocation | Notes |
|-----------|-----------|-------|
| Pod 5 total | 2 GB | Shared with Backend API + Orchestrator |
| OMS estimated share | ~600 MB | ~30% of Pod 5 memory |
| Order map (10K orders) | ~50 MB | Dict of order_id → ManagedOrder |
| Book state (5K symbols) | ~200 MB | SortedDict + DLL per symbol (worst case) |
| Fill dedup set | ~20 MB | 86,400 TTL fill_ids in Redis |
| Redis connection pool | ~10 MB | 10 async connections |

### Scalability

| Volume | Architecture | Action |
|--------|-------------|--------|
| <100 orders/sec | `OMS_MODE=local` (in-process, Pod 5) | Default. No changes needed. |
| 100-500 orders/sec | `OMS_MODE=remote` (Pod 5b, gRPC) | Extract OMS to separate pod. Dedicated 2 GB RAM, 1.0 CPU. |
| >500 orders/sec | Multiple OMS instances | Symbol-based sharding. Each OMS instance handles a subset of symbols. Requires custom routing layer. |

### Load Testing Plan

- **Baseline**: 100 orders/sec for 10 minutes (1,000 concurrent orders in book)
- **Peak**: 500 orders/sec for 5 minutes (5,000 concurrent orders in book)
- **Spike**: 1,000 orders/sec for 1 minute (stress test)
- **Endurance**: 50 orders/sec for 6.5 hours (full market day simulation)
- **Tool**: locust (Python-native, integrates with existing test infrastructure)
- **Pass criteria**: p99 < 10ms (excl. broker), error rate < 0.1%, zero fill duplicates

---

## Migration Plan

### Overview

The OMS is an **entirely new component** -- there is no existing OMS in the legacy codebase. However, several related modules in the legacy system must be ported and refactored:

### Legacy Code Assessment

| Legacy File | What It Does | Migration Action |
|-------------|-------------|------------------|
| `backend/app/api/v1/endpoints/trading.py` | Direct broker order calls | **Rewrite**: Replace with OMS API endpoints; route through OMSGateway |
| `backend/app/api/v1/endpoints/order_management.py` | Basic order CRUD | **Replace**: OMS provides richer order management |
| `backend/app/api/v1/endpoints/advanced_orders.py` | Basic bracket/cover | **Replace**: OMS AdvancedOrderEngine handles all advanced types |
| `backend/app/brokers/base.py` | BaseBroker ABC | **Port + Extend**: Add fill callback interface, health scoring |
| `backend/app/brokers/fyers.py` | Fyers broker adapter | **Port + Adapt**: Wrap with OMS-compatible interface |
| `backend/app/brokers/zerodha.py` | Zerodha broker adapter | **Port + Adapt**: Wrap with OMS-compatible interface |
| `backend/app/brokers/upstox.py` | Upstox broker adapter | **Port + Adapt**: Wrap with OMS-compatible interface |
| `backend/app/brokers/shoonya.py` | Shoonya broker adapter | **Port + Adapt**: Wrap with OMS-compatible interface |
| `backend/app/core/order_protection.py` | Basic risk checks | **Replace**: OMS RiskLayer3 provides comprehensive checks |
| `backend/app/core/orderbook_updater.py` | Simple book updates | **Replace**: OMS BookManager + BookPublisher |

### Migration Strategy

**Type**: Phased migration with parallel operation period

| Phase | Description | Duration | Users Affected | Rollback |
|-------|-------------|----------|----------------|----------|
| 1. Build | Implement OMS as new module under `services/backend/app/oms/` | 3 weeks | 0% | N/A |
| 2. Shadow | OMS runs alongside legacy code; receives orders but does not submit to brokers | 1 week | 0% (log-only) | Disable OMS module |
| 3. Paper Trading | OMS submits to mock broker; compare results with legacy | 1 week | 0% (paper only) | Switch to legacy endpoints |
| 4. Single Broker | OMS handles Fyers only; legacy handles other brokers | 1 week | Fyers users | Route Fyers back to legacy |
| 5. Full Migration | OMS handles all brokers; legacy endpoints deprecated | 1 week | All users | Feature flag `OMS_ENABLED=false` |
| 6. Cleanup | Remove legacy order endpoints and order_protection module | 1 week | 0% | Git revert |

### Backward Compatibility

- Legacy REST endpoints (`/api/v1/trading/*`) remain active during Phase 4-5
- Frontend receives same response schema (adapter layer translates OMS responses to legacy format)
- Legacy endpoints return `Deprecated` header after Phase 5
- Legacy endpoints removed entirely in Phase 6

### Data Migration

- **No historical data migration needed**: OMS starts fresh. Historical orders remain in legacy tables.
- **Schema addition**: New `orders`, `fills`, `positions` tables created via Alembic migration
- **Indexes**: Created during schema migration; no backfill needed for new tables

---

## Roadmap / Timeline

| Phase | Deliverables | Duration | Target Date | Status |
|-------|-------------|----------|-------------|--------|
| **Phase 1: Core Models** | ManagedOrder, FillRecord, paisa utilities, OMSConfig, OMSGateway ABC + LocalOMSGateway | 2 days | Week 1 | Pending |
| **Phase 2: Order Book** | PriceLevelTree, OrderList (DLL), SymbolBook, BookManager, OrderLifecycleManager state machine | 3 days | Week 1-2 | Pending |
| **Phase 3: Routing & Risk** | OrderRouter (weighted scoring), RiskLayer3 (rate limit, capital, broker health, market hours, value cap, position size) | 3 days | Week 2 | Pending |
| **Phase 4: Fill & Slippage** | FillTracker (dedup, avg price), SlippageMonitor (per-fill tracking, alerts) | 1.5 days | Week 2 | Pending |
| **Phase 5: Communication** | RedisOrderSubscriber, BookPublisher, Kafka audit publisher | 2 days | Week 3 | Pending |
| **Phase 6: Advanced Orders** | BracketOrderMgr, CoverOrderMgr, GTTMonitor | 2 days | Week 3 | Pending |
| **Phase 7: Integration** | OMSCore wiring, startup/shutdown lifecycle, REST API endpoints (order CRUD) | 2 days | Week 3-4 | Pending |
| **Phase 8: Observability** | 20+ Prometheus metrics, health/ready endpoints, Grafana dashboard JSON | 1 day | Week 4 | Pending |
| **Phase 9: Testing** | Unit tests (85%+ coverage), integration tests (full flow), property-based tests (Hypothesis), performance benchmarks | 5 days | Week 4-5 | Pending |
| **Phase 10: Shadow Deploy** | Deploy in shadow mode alongside legacy; validate with paper trading | 1 week | Week 5-6 | Pending |
| **Phase 11: Production Rollout** | Single broker → all brokers phased rollout per rollback plan | 2 weeks | Week 6-8 | Pending |

**Total Duration**: ~8 weeks (including shadow + rollout)

### Milestones

| Milestone | Target | Criteria |
|-----------|--------|----------|
| M1: Core complete | End of Week 2 | Phases 1-4 done. Order book + lifecycle + risk + fills work in isolation. |
| M2: Integrated OMS | End of Week 4 | Phases 5-8 done. OMS receives orders via Redis, routes to mock broker, publishes fills and book state. Full observability. |
| M3: Test-ready | End of Week 5 | Phase 9 done. >85% unit coverage, all integration tests green, performance benchmarks pass. |
| M4: Shadow validated | End of Week 6 | Phase 10 done. OMS shadow-processed 10,000+ paper trades with zero fill duplicates. |
| M5: Production live | End of Week 8 | Phase 11 done. OMS handling 100% of live trades across all configured brokers. |

### Critical Path

```
Phase 1 (Models) → Phase 2 (Book) → Phase 3 (Routing+Risk) → Phase 4 (Fills)
     → Phase 5 (Communication) → Phase 7 (Integration) → Phase 9 (Testing)
         → Phase 10 (Shadow) → Phase 11 (Production)

Parallel track: Phase 6 (Advanced Orders) can run alongside Phases 4-5
Parallel track: Phase 8 (Observability) can run alongside Phase 7
```

---

## Open Questions

| # | Question | Context | Owner | Status | Decision Date |
|---|----------|---------|-------|--------|---------------|
| 1 | Broker adapter interface finalization | Need standardized `BaseBroker` interface across all 4 brokers for order submission, cancel, modify, and fill callbacks. Legacy has partial implementations. | @shashank-rajput | In Discussion | TBD |
| 2 | GTT order persistence across pod restarts | GTT orders are long-lived (days). Need to persist in TimescaleDB and restore on OMS restart. What is the recovery strategy for partially triggered GTTs? | @shashank-rajput | Open | TBD |
| 3 | Slippage alert threshold: per-symbol or global? | Different symbols have different typical spreads (e.g., RELIANCE ~5 paisa, penny stocks ~50 paisa). Should thresholds be per-symbol, per-segment, or global? | @shashank-rajput | Open | TBD |
| 4 | Paper trading OMS integration | Should Pod 8 (Simulation) use a separate OMS instance with mock broker, or share the live OMS with a `MockBrokerAdapter`? Sharing reduces code but risks test contamination. | @shashank-rajput | Open | TBD |
| 5 | Partial fill fee attribution | When an order is partially filled across multiple fills, how should brokerage fees be attributed? Pro-rata per fill, or lump sum on final fill? | @shashank-rajput | Open | TBD |
| 6 | OMS memory pressure under 5K symbols | BookManager allocates SortedDict + DLL per symbol. If all 5,000 symbols have active orders, ~200 MB. Need to validate this doesn't cause Pod 5 OOM when shared with Backend API (2 GB total). | @shashank-rajput | Open | TBD |
| 7 | Kafka vs Redis for fill notifications | Currently fills are published via Redis pub/sub (fast, ephemeral) AND Kafka (durable). Is Redis pub/sub sufficient for Pod 6, or should Engine consume from Kafka for durability? | @shashank-rajput | Open | TBD |

---

## Approval & Sign-off

| Role | Name | Status | Date | Comments |
|------|------|--------|------|----------|
| Tech Lead / System Architect | @shashank-rajput | Draft | 2026-02-10 | Initial TDD created from OMS_ARCHITECTURE.md |
| Backend Engineering | -- | Pending | -- | Review after Phase 1 implementation begins |
| Security Review | -- | Not Started | -- | Required before Phase 11 (production rollout) |
| Operations / SRE | -- | Not Started | -- | Required for monitoring and rollback plan validation |

### Approval Criteria

- [ ] All mandatory sections reviewed and complete
- [ ] Open questions #1 and #6 resolved (blockers for Phase 3 and production)
- [ ] Security section reviewed (broker credential handling, audit trail)
- [ ] Performance requirements validated with benchmark results
- [ ] Rollback plan tested with synthetic failure injection
- [ ] Monitoring dashboards and alerts configured in Grafana

### Next Steps After Approval

1. Create tracking tickets for each implementation phase
2. Set up development environment (Redis DB 5, Kafka order.events topic)
3. Begin Phase 1 implementation (core models + config + gateway)
4. Schedule weekly TDD review sync during implementation
5. Schedule M2 demo (integrated OMS with mock broker)

---

## Document Completeness Summary

| Category | Sections | Status |
|----------|----------|--------|
| **Mandatory (7/7)** | Header, Context, Problem Statement, Scope, Technical Solution, Risks, Implementation Plan | All present |
| **Critical (4/4)** | Security, Testing, Monitoring & Observability, Rollback Plan | All present |
| **Suggested (9/9)** | Success Metrics, Glossary, Alternatives Considered, Dependencies, Performance Requirements, Migration Plan, Open Questions, Roadmap/Timeline, Approval & Sign-off | All present |
| **Total** | **20/20 sections** | **Complete** |
