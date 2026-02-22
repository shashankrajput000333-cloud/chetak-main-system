# Phase 5 & 6: Design Enhancements + Final Hardening

Implement the 7 architectural enhancements from `design_enhancements.md` and complete final verification.

---

## Enhancement 1: Centralized Identity & Session Service

### [NEW] [identity_service.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/identity_service.py)

New module providing centralized broker token management:
- `IdentityService` class with `lease_token(broker)`, `refresh_all()`, `get_active_sessions()`
- Token storage in Redis with TTLs (leasing mechanism)
- Proactive refresh 60 min before expiry via background task
- Rate-limit protection: serialized login calls per broker

### [MODIFY] [base.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/feed-processor/src/broker_adapters/base.py)

Update `BrokerAdapterBase._do_reconnect()` to optionally use `IdentityService` instead of local credential refresher.

---

## Enhancement 2: Master Data & Instrument Orchestrator

### [NEW] [instrument_sync.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/instrument_sync.py)

MDaaS pipeline:
- `InstrumentSyncer` with `sync_all()` method (runs daily at 08:30 IST)
- Fetches instrument master from broker APIs, normalizes symbols to canonical format
- Persists to Redis Hash (`instruments:{exchange}:{symbol}`) for O(1) lookup
- Publishes update notifications via Redis Pub/Sub (`instruments:updated`)

---

## Enhancement 3: MarketCalendar Abstraction

### [MODIFY] [market_calendar.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-models/src/chetak_models/market_calendar.py)

Extract `MarketCalendar` ABC from existing `IndianMarketCalendar`, add `USMarketCalendar` and `CryptoCalendar`:

```python
class MarketCalendar(ABC):
    @abstractmethod
    def is_trading_day(self, d: date) -> bool: ...
    @abstractmethod
    def is_market_hours(self, dt: datetime) -> bool: ...
    @abstractmethod
    def get_timezone(self) -> timezone: ...
    @abstractmethod
    def get_session_end(self, dt: datetime) -> datetime: ...
```

### [MODIFY] [daily_orchestrator.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/lifecycle/daily_orchestrator.py)

Use `MarketCalendar` interface instead of hardcoded IST times.

---

## Enhancement 4: Kafka Bus Hardening

### [NEW] [kafka_config.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/kafka_config.py)

Centralized Kafka configuration factory:
- `make_producer_config(topic_class)` — returns `acks=all` for orders, `acks=1` for ticks
- `make_consumer_config(group_id)` — sets `enable.auto.commit=False`, max poll records
- LZ4 compression for tick topics, no compression for order topics
- Idempotent producer enabled by default

---

## Enhancement 5: gRPC Dynamic Subscription

### [MODIFY] [grpc_tick_consumer.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/communication/grpc_tick_consumer.py)

Add `update_subscription()` RPC stub and heartbeat detection:
- Allow symbol add/remove without reconnecting the stream
- Implement `_heartbeat_watchdog()` coroutine that triggers reconnect if no ticks received within 500ms during market hours

---

## Enhancement 6: Decimal Precision Guards

### [NEW] [precision.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/precision.py)

Financial math utilities enforcing Decimal discipline:
- `to_money(val)` — converts float/str to quantized `Decimal("0.01")`
- `safe_divide(num, denom, default)` — division with epsilon/zero guards
- `pnl_diff(entry, exit, qty, side)` — guaranteed Decimal PnL computation

### [MODIFY] [position_manager.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/positions/position_manager.py)

Replace float PnL arithmetic with `precision.pnl_diff()`.

---

## Enhancement 7: Position Auto-Rectification

### [NEW] [auto_rectifier.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/positions/auto_rectifier.py)

Automated discrepancy resolution:
- `PositionRectifier` class with `check_and_correct(strategy_id)` method
- On discrepancy: set strategy to `SAFE_MODE`, query broker trade history, inject synthetic fill, resume
- Full audit trail logged to Redis stream `engine:rectification_log`

---

## Phase 6: Final Verification

### System Hardening Checks
- Verify all `Decimal` usage paths compute correctly
- SEBI `algo_id` stamping passes on all order types
- Kill switch halt/resume lifecycle works end-to-end
- Reconciliation produces non-empty OMS positions

### Walkthrough
- Update `walkthrough.md` with all Phase 5 & 6 changes

---

## Phase 8: Advanced Market Data & Risk Enhancements [COMPLETED]

Based on deep architectural research, executing the following institutional capability gaps:

### Enhancement 8.1: L1/L2 Subscription Toggles [COMPLETED]
Currently, the system requests `MODE_FULL` (L2 Depth) for all subscribed symbols, wasting up to 70% of ingress bandwidth for strategies that only need standard top-of-book/LTP ticks.
**Implementation**:
1. Update `packages/chetak-stubs/.../tick_service.proto` to add a `mode` field (L1 vs L2) to `SubscribeRequest`.
2. Regenerate stubs.
3. Update `services/feed-processor/src/grpc/grpc_service.py` to route modes per symbol.
4. Update **all** broker adapters (`ZerodhaAdapter`, `FyersAdapter`, `UpstoxAdapter`, `ShoonyaAdapter`, and `BrokerAdapterBase`) to route `mode` conditionally into provider-specific syntax (e.g. `MODE_QUOTE`, `SymbolUpdate`, `ltpc`).

### Enhancement 8.2: Self-Trade (Wash Trade) Prevention [COMPLETED]
SEBI prohibits self-matching limit orders across different strategies under the same broker terminal.
**Implementation**:
1. Implemented a fast array traversal check inside the Backend OMS (`LocalOMSGateway`).
2. Instead of standard PreTradeValidator, implemented `_check_wash_trade` guard to loop `_symbol_orders`, finding cross-strategy limit orders that overlap price thresholds.
3. If Strategy A places a Buy Limit at ₹100, and Strategy B places a Sell Limit at ₹100, the second order is instantly internally rejected with `OrderAckFactory.rejected("Wash trade threshold crossed")`.

---

## Phase 9: Options Trading & Volatility Framework

To handle non-linear options derivatives safely, standard equity static limit checks are disabled and replaced by the Black-Scholes volatility surface.
- **`py_vollib_vectorized`**: Integrates SIMD vectorized arrays to calculate Greeks (Delta, Gamma, Theta, Vega) across 100+ option strikes in parallel, dropping computational latency to <1ms.
- **`VolatilitySurface`**: Maintains Implied Volatility skew per underlying stock.
- **`OptionsStrategy`**: Interface for multi-leg strategies.

## Phase 10: Scalability & Reliability Features


1. **Resilient Market Data Aggregator**: Establish a Primary/Secondary WebSocket cluster where Pod B listens to a Redis TTL lock held by Pod A. If Pod A fails, Pod B instantly takes over WebSocket publishing to Kafka.
2. **Centralized Symbol Dictionary**: Create a `CanonicalSymbolMapper` that intercepts OMS orders. Strategies request `NSE:RELIANCE-EQ`. The Mapper dynamically translates to `738561` for Zerodha or `NSE_EQ|INE002A01018` for Upstox via a lock-free O(1) zero-latency dictionary map.
3. **Multi-Pod OMS Reconciliation**: Spin up an `asyncio` background worker that runs every 5 minutes fetching the `broker.positions()`. If the internal OMS database drifts from the reality of the broker terminal, the reconciliation bot injects synthetic fills to auto-correct the state and alerts the Redis DLQ.

---

## Phase 11: Intraday Position Sync Resiliency (Self-Running)

Implement a robust, multi-tiered intraday sync mechanism for positions without hitting API rate limits:

1. **Method 3 (Primary): WebSocket Order Streams**
   - Update Feed Processor `broker_adapters` handling for Zerodha/Fyers/Shoonya/Upstox.
   - Parse order/trade updates that come through the WS stream and push them to a Redis `orders:updates` channel.
   - OMS listens to this channel and triggers `OrderFill` generation.
2. **Method 2 (Secondary Backup): Broker Webhooks/Postbacks**
   - Implement `/webhooks/{broker}/orders` in `services/backend/src/api/v1/endpoints/trading.py`.
   - Brokers push JSON fill confirmations instantly via HTTP POST. OMS verifies and processes these fills to catch anything missed by internal WS.
3. **Method 1 (Tertiary Backup): Intraday Polling Loop**
   - Enhance the `DailyOrchestrator` in the Strategy Engine with an `_intraday_rectifier_loop()`.
   - Runs `await self._rectifier.check_and_correct(...)` every 15 minutes during `MARKET_OPEN` to catch unhandled drifts safely within broker rate limits.

---

## Phase 11: HFT Rust Core Architecture (Context 7 Integration)

> [!WARNING]
> **[CANCELLED]** Objective: Follow the exact hybrid Micro-Kernel Architecture established in earlier System Design sessions to offload the hot path (Tick-to-Trade). This architecture has been cancelled in favor of heavily optimized vertical scaling entirely inside Python using Native SIMD integrations.

---

## Phase 12: Pre-Trade Margin & Greek Portfolio Simulation

Implement a real-time portfolio margin simulation and Greek risk engine to handle complex multi-leg options spreads correctly (e.g., recognizing defined risk in Iron Condors instead of treating them as naked shorts).

**Implementation:**
1. Build `MarginSimulator` in `services/backend/src/oms/risk/margin_simulator.py`.
2. Implement exact Delta, Gamma, Theta, Vega computations using `py_vollib` or simplified mathematical abstractions for Option Pricing.
3. Hook `MarginSimulator` into the `LocalOMSGateway` execution path for pre-trade risk checks.
4. If a draft order breaches the max projected SPAN Margin or the max allowed Portfolio Delta, reject the order instantly.
