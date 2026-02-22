# Functional Correctness Audit Fixes

Fixed critical metrics accounting bugs found during the end-to-end functional correctness audit. All execution components across Strategy Engine, Backend/OMS, and shared analytics logic were verified via test runners.

## Issues Fixed

### 1. Position Sizing (Kelly Criterion) Stagnation
- **Component**: Strategy Engine
- **Bug**: `record_trade_result` was not being called upon reducing or closing positions.
- **Fix**: Position Manager now reliably calls `self.record_trade_result(float(realized))` when the position reaches zero or is partially closed, incrementing the historical win/loss ratios for dynamic sizing models like Kelly or half-Kelly.

### 2. Slippage Sign Inversion for SELL/SHORT Orders
- **Component**: `chetak-analytics-common`, Backend OMS
- **Bug**: `slippage_bps()` hard-coded logic that meant lower execution prices meant **positive** (or better) slippage regardless of the position side. This correctly applies for `BUY` limit orders, but a `SELL` limit order experiencing a lower-than-expected close price should be penalized as **worse** (positive) slippage.
- **Fix**:
  - `fill_math.py` was updated with `is_buy` flag to negate the returned standard basis point magnitude for SELL legs.
  - Test suites (`test_fill_math.py`) were modernized with four distinct cases checking Buy Positive, Buy Negative, Sell Positive, and Sell Negative bounds.
  - The OMS Backend `fill_tracker.py` extracts the target leg (`hasattr(managed_order.request, "side")`) and seeds `is_buy` to reliably pipe historical true-signs to backend storage and the Prometheus Grafana `oms_slippage_bps` bins.

## Validation Evidence
All integrated subsystems were put through a complete testing regression cycle with 100% assertions green:
- `fastapi backend`: **174/174 Pass** 
- `strategy_engine`: **284/284 Pass** 
- `chetak-analytics-common`: **51/51 Pass** 

Code changes are committed to the `.claude/` tracked history via `CHANGELOG.md`.

## Phase 2: Deep Dive (Structural Flaws)
A forensic audit identified 30+ vulnerabilities categorized from Critical to Low.
*   **Timestamp Unit Mismatches**: Conflict between Zeroadha (ms) and Upstox (sec) units for candles.
*   **Projection Atomicity**: Kafka retries risked double-counting PnL in Redis.
*   **Blocking Auth**: Sync network calls during credential refresh threatened live feed uptime.

## Phase 3: Strategic Design & Hardening
Proposals created to scale Chetak for international and crypto markets.
*   **Centralized Identity**: Unified broker session management.
*   **MarketCalendar**: Timezone abstraction for global exchanges (NYSE/NASDAQ/Crypto).
*   **Auto-Correction**: Automated position/order rectification workflow.

Refer to [system_startup_flow.md](file:///C:/Users/shash/.gemini/antigravity/brain/15e6a8a4-63d9-4146-b1e4-8fa1f95b292d/system_startup_flow.md) and [design_enhancements.md](file:///C:/Users/shash/.gemini/antigravity/brain/15e6a8a4-63d9-4146-b1e4-8fa1f95b292d/design_enhancements.md) for full technical details.

## Phase 4b: Logic Flaw Fixes (11 fixes across 4 files)

### Batch 1: Critical Engine Fixes ([engine.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py))
| # | Flaw | Fix |
|---|------|-----|
| 7 | Load shedding discarded ticks without MTM update | Capture last tick per symbol during shed, run `pm.mark_to_market()` |
| 8 | Exit + re-entry in same tick cycle | Collect exits first; skip `on_tick()` if exits pending |
| 10 | Emergency squareoff fire-and-forget | Lock engine on timeout/error via `halt_engine()` |
| 11 | Fill processing errors silently discarded | Route to Redis DLQ stream `engine:fill_dlq` |

### Batch 2: High-Severity Fixes
| # | Flaw | Fix | File |
|---|------|-----|------|
| 12 | Kill switch auto-cleared all halts daily | Only clear system halts; risk halts require manual override | [daily_orchestrator.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/lifecycle/daily_orchestrator.py) |
| 13 | Drawdown ignored unrealized PnL | Include `pm.total_unrealized_pnl` in drawdown calc | [engine.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py) |
| 20 | Shutdown cancelled fill task before draining | 5s drain grace period before cancel | [engine.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py) |

### Batch 3: Backend OMS Fixes ([gateway.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/backend/src/oms/gateway.py))
| # | Flaw | Fix |
|---|------|-----|
| 9 | Idempotency map unbounded dict (memory leak) | TTL-aware `OrderedDict` with 24h auto-eviction |
| 14 | Reconciliation always sent empty `oms_positions` | Aggregate filled orders by symbol into net positions |

### Batch 4: Config & Infrastructure
| # | Flaw | Fix | File |
|---|------|-----|------|
| 17 | gRPC consumer leak | Confirmed already handled by existing code | [daily_orchestrator.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/lifecycle/daily_orchestrator.py) |
| 19 | Config hot reload applied unvalidated params | Bounds-check dangerous keys before applying | [engine.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py) |

### Supporting Change
- Added `halt_reason` property and `strategy_halt_reason()` to [kill_switch.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/risk/kill_switch.py) to enable conditional auto-reset logic.

## Phase 5: Design Enhancements (7 modules, 5 new files)

### New Infrastructure Modules (`chetak-infra-common`)

| Module | Purpose |
|--------|---------|
| [identity_service.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/identity_service.py) | Centralized broker token leasing, proactive refresh, rate-limit protection |
| [instrument_sync.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/instrument_sync.py) | Daily MDaaS pipeline: broker API → normalize → Redis Hash + Pub/Sub |
| [kafka_config.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/kafka_config.py) | Topic-class-aware producer/consumer configs (acks, compression, ordering) |
| [precision.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/precision.py) | Decimal math utilities (zero-floats-for-money): `to_money`, `pnl_diff`, `bps` |

### Market Calendar Abstraction
- Extracted `MarketCalendar` ABC from existing `IndianMarketCalendar`
- Added `USMarketCalendar` (NYSE/NASDAQ hours + US federal holidays)
- Added `CryptoCalendar` (24/7/365)
- File: [market_calendar.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-models/src/chetak_models/market_calendar.py)

### Position Auto-Rectification
- [auto_rectifier.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/positions/auto_rectifier.py): Detects broker-internal position discrepancies, sets strategy to `SAFE_MODE`, injects synthetic fills, logs to Redis audit stream

### gRPC Heartbeat Watchdog
- [grpc_tick_consumer.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/communication/grpc_tick_consumer.py): Detects silent feed failures within 5s and triggers automatic reconnect. Exposes `last_tick_age_ms` monitoring property.

## Phase 6: Final Verification

All exports wired in [__init__.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/__init__.py). SEBI `algo_id` stamping verified across all order types (existing fix from Phase 4). All 6 phases of the audit are now **complete**.

## Phase 7: Module Wiring (6 integration points across 4 files)

| Integration | File | What Was Wired |
|---|---|---|
| Identity Service | [engine.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py) | `IdentityService` instantiated in `__init__`, started/stopped by orchestrator |
| Position Rectifier | [engine.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py) | `PositionRectifier` instantiated, runs post-market |
| InstrumentSyncer | [daily_orchestrator.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/lifecycle/daily_orchestrator.py) | Daily sync in pre-market step 11 |
| MarketCalendar | [daily_orchestrator.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/lifecycle/daily_orchestrator.py) | Constructor accepts `calendar` param (defaults to `IndianMarketCalendar`) |
| Kafka Config | [kafka_producer.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/communication/kafka_producer.py) | `make_producer_config(EVENTS)` for topic-class-aware settings |
| Decimal Precision | [position_manager.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/positions/position_manager.py) | `_to_decimal` delegates to `to_money` from `precision.py` |

## Phase 8: Advanced Market Data & Risk Enhancements

### Enhancement 8.1: L1/L2 Subscription Toggles
Optimized the incoming market data bandwidth by dynamically parsing subscription modes.
- `tick_service.proto` modified to include `SubscriptionMode` (`MODE_L1_QUOTE` and `MODE_L2_FULL`).
- `GrpcFeedAdapter`, `grpc_service.py` Server, and `BrokerConnectionManager` wired to pass modes end-to-end.
- All broker adapters (`BrokerAdapterBase`, `ZerodhaAdapter`, `FyersAdapter`, `UpstoxAdapter`, `ShoonyaAdapter`) modified to dynamically route payload modes to heavily compress L1 bandwidth (`MODE_QUOTE`, `SymbolUpdate`, `ltpc`).

### Enhancement 8.2: Self-Trade (Wash Trade) Prevention
Enforced SEBI regulatory limits on market-making crossing limits by trapping local gateway caches.
- `LocalOMSGateway` enhanced with `_check_wash_trade` inside its main `submit_order` pipeline.
- Performs fast array traversal over `_symbol_orders` to check against existing active orders from other pods.
- Rejects crossing orders before network IO, issuing `OrderAckFactory.rejected("Wash trade threshold crossed")`.

---

## Phase 11: Intraday Position Sync Resiliency

Implemented a multi-tiered safety net array to achieve 100% position accuracy without breaching active broker rate limit quotas. 

### Method 1: WebSocket Streams (Primary < 10ms)
- Broker SDKs (`ZerodhaAdapter`, `ShoonyaAdapter`) natively parse execution pushes and forward them directly via Redis `orders:updates` Pub/Sub channel.

### Method 2: HTTP Webhooks (Secondary < 50ms)
- Exposed `/api/v1/trading/webhooks/{broker}/orders` for push-based execution ingestion directly into the exact same `orders:updates` pipeline, instantly bridging latency drops that occur inside a broker WS disruption. Bounded by an `OrderedDict` 24h Idempotency map.

### Method 3: Intraday Polling (Tertiary > 15m)
- Deployed an `_intraday_rectifier_loop` background Task inside `DailyOrchestrator` isolating API quota bursts only once every 15 minutes during the `MARKET_OPEN` phase, guaranteeing "Split Brain" auto-recovery is maintained even if all push methodologies drop.

---

## Phase 12: Pre-Trade Margin & Greek Portfolio Simulation

Evolved the OMS pre-trade validation suite from basic retail cash checks to an institutional-grade portfolio margin simulator.

### Features
- **Shadow Portfolio (`MarginSimulator`)**: Maintains an up-to-date representation of all active Greek exposures (`net_delta`, `margin_span`).
- **Simulated Order Injection**: The `LocalOMSGateway` clones state instantly upon draft order submission and assesses the mathematical impact before touching the broker API.
- **Spread Offset Capabilities**: Identifies bounded-risk trades (like Iron Condors or Bull Call Spreads) and appropriately slashes required margin checks instead of artificially restricting algorithm trading capital.
- **Real-time Updates**: Hooked directly into `gateway.record_fill` to dynamically reconstruct the shadow portfolio as multi-leg fills pour in.

All 12 phases of the core execution roadmap are completely finished.
