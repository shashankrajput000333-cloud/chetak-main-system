# System Initialization Flow & Critical Architecture Analysis

This document traces the complete end-to-end startup sequence of the Chetak Trading Platform from container boot to live market readiness. It also includes an architectural review of the design, functional correctness, and potential runtime flaws specific to a retail algorithmic quant system.

---

## 🏗️ Phase 1: Infrastructure & Orchestration Boot

When the system starts (e.g., `docker compose up`), the orchestration layer brings up foundational dependent services based on the `depends_on` conditions.

1. **State Stores Boot**: 
   - `vault` (PostgreSQL/TimescaleDB) boots for relational state and timeseries data.
   - `pulse` (Redis) boots for fast ephemeral cache, session management, Pub/Sub, and Celery broker.
   - `herald` (Kafka KRaft) boots for immutable event sourcing and high-throughput messaging.

2. **Init Containers**: 
   - Scripts like `forge-init` run Alembic database schema migrations (`alembic upgrade head`) to ensure the Database has the exact tables required before application containers boot.

---

## 🧠 Phase 2: Core Microservices Initialization

### A. Backend & OMS (`forge` / Pod 5 - `services/backend/src/main.py`)
1. **Connectivity**: Establishes AsyncPG connection pools, Redis pools (multiple DBs), and configures Auth/JWT.
2. **OMS Instantiation**: `LocalOMSGateway`, `OrderRouter`, `OrderLifecycle`, and `FillTracker` are created in process memory.
3. **Event Sourcing**: Connects to Kafka via `KafkaProducerManager`. If Kafka is unreachable, it logs a warning and **gracefully degrades** (running without event-sourcing).
4. **Broker Adapters**: Reads `config.json` and initializes 3rd party broker SDKs (Fyers, Zerodha, etc).
5. **WebSocket Bridge**: Readies the ASGI loop to accept frontend client connections.

### B. Feed Processor (`scout` / Pod 4 - `services/feed-processor/src/main.py`)
1. **Processor Engine**: Starts `OptimizedFeedProcessor`.
2. **Broker Login**: Connects to the upstream broker's websocket feed using credentials from environment configurations.
3. **Default Subscriptions**: Automatically subscribes to a hardcoded list of Indian equities and indices (e.g. NIFTY50, RELIANCE).
4. **Broadcasting**: Opens a gRPC Server on port `:50061` and readies Redis PubSub to multiplex the incoming UDP/TCP stream to downstream consumers.

### C. Strategy Engine (`brain` / Pod 6 - `services/strategy-engine/src/main.py`)
1. **Database Direct Connection**: Connects *directly* to TimescaleDB to load registered `StrategyConfig` arrays and `RiskPolicies` (bypassing the backend REST API for startup speed).
2. **Control Plane & Kafka**: Starts its own Kafka Event Producer and gRPC Control Plane Server.
3. **Warmup Manager**: Queries TimescaleDB for the last *N* historical candles for deployed strategies to "warm up" stateful indicators (EMA, Supertrend) to prevent cold-start noise.
4. **Tick Consumer**: Connects as a gRPC client to the Feed Processor.
5. **FSM Orchestrator**: Starts the `DailyOrchestrator` which checks the current wall-clock time and determines the `MarketPhase` (e.g., PRE_MARKET, OPEN, EOD). During `MARKET_OPEN`, it automatically spawns a 15-minute background `_intraday_rectifier_loop` to protect against missing WebSocket status updates.

### D. Asynchronous Workers (`rider`, `guru`, `scribe`, `sentinel`)
1. Celery workers connect to Redis (`redis://pulse/0`).
2. **Rider / Beat Scheduler**: Immediately schedules CRON tasks tied to exact IST times (e.g., EOD summaries at 15:45).
3. **Machine Learning (`guru`)**: Instantiates `CeleryInstrumentor` and readies for remote training requests.
4. **Projections (`scribe`)**: Starts long-polling Kafka topics (`trading.events.orders`) to materialize event-sourced data back into TimescaleDB materialized views.

---

## ⚠️ Critical Flaws & Runtime Risks (Quant / Retail Algo Context)

As a quantitative retail algorithmic platform, a system breakdown during live market hours has direct financial impact. Here is a review of architectural flaws, bugs, and design risks in the current startup configuration.

### 1. The Strategy Engine "Default Strategy" Fallback Flaw
**Bug Location**: `strategy-engine/src/main.py` -> `_load_strategies_from_db` fallback logic.
**Issue**: If the Strategy Engine cannot reach the database upon boot (e.g., short network blip), it catches the exception and executes a fallback block: it auto-deploys a hardcoded `"Default EMA Crossover"` trading Reliance and Nifty. 
**Why it's dangerous**: A quantitative execution engine should **never** fail-open and trade a hardcoded mock strategy with real capital. If config fails to load, the engine should `HALT` and trigger pager alerts.

### 2. Indicator Warmup Data Corruption (Cold Start Skew)
**Bug Location**: `strategy-engine/src/main.py` -> `WarmupManager`.
**Issue**: The warmup queries TimescaleDB. If the feed processor went down yesterday at 14:00, TimescaleDB is missing 90 minutes of data. `WarmupManager` grabs the "last N candles" regardless of time continuity.
**Why it's dangerous**: Moving averages (MACD, RSI, ATR) will stitch yesterday 14:00 directly to today 09:15. This heavy distortion generates massive false "gap-up" derivative signals inside the quant models right at market open, triggering erroneous trades.

### 3. Broker Session Expiry Race Conditions
**Bug Location**: `backend/src/main.py` -> `oms.router.initialize_broker()`.
**Issue**: Retail brokers in India (Upstox, Fyers, Zerodha) invalidate auth tokens every morning or require 2FA/TOTP handshakes. 
**Why it's dangerous**: If containers restart at 10:00 AM, `config.json` may contain stale tokens from yesterday. The OMS initializes successfully in memory, but the moment the actual strategy fires a live order, the broker returns a synchronized `401 Unauthorized` exception. The engine needs a proactive token-liveness probe at boot.

### 4. Feed Processor Double Subscription Collision
**Bug Location**: `feed-processor/src/main.py`
**Issue**: The feed processor binds a hardcoded array of `default_symbols` via `_broker_mgr.subscribe()`. Concurrently, the Strategy Engine boots, dynamically calculates all symbols required by active models, and sends a gRPC subscribe command down to the Feed Processor.
**Why it's dangerous**: For some brokers, sending duplicate subscription arrays can trigger rate limits or reset the upstream multiplexer buffer, potentially dropping critical opening prints (`09:15:00.000` to `09:15:00.500`).

### 5. Silent Kafka Degradation under CQRS 
**Bug Location**: `backend/src/main.py`.
**Issue**: If Kafka is unreachable, `event_publisher` disables itself to allow the OMS API to boot (graceful degradation). 
**Why it's dangerous**: The platform is built on CQRS. The Backend UI and Portfolio queries rely on the `scribe` worker reading Kafka to write to TimescaleDB views. If Kafka is skipped, the OMS will place live trades via the broker, but the UI and Risk managers will see `0` positions because the read-path projection is starved of events. Risk checks will allow massive overleverage because local DB state is blind to the live broker state.

### 6. Strict IST Hardcoding in Distributed Workers
**Bug Location**: `worker/src/celery_app.py`.
**Issue**: Celery schedules are hard-coded to standard NSE market hours (e.g., EOD Settlement at 15:35). 
**Why it's dangerous**: The Indian market frequently schedules special "Muhurat Trading" sessions on Diwali (evening hours), or occasionally extends hours due to exchange glitches. Hardcoded CRON strings will trigger premature un-winding of positions or fail to settle correctly on non-standard days. Schedule triggers should be event-based or driven by the `IndianMarketCalendar` state machine, not raw CRON timers.

---

## 🔬 Deep Audit: Runtime Logic, Design & Functional Correctness

The following flaws were identified through a line-by-line review of all major subsystems: engine tick loop, signal pipeline, fill processing, OMS gateway, position management, risk monitoring, feed processor, and the daily lifecycle orchestrator.

---

### 🔴 CRITICAL (Capital Loss / Data Loss)

### 7. Tick Loop Load Shedding Discards Real Prices
**Bug Location**: [engine.py#L466-L481](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py#L466-L481)
**Issue**: When the tick queue exceeds 100 items, the engine drains it down to 10 by calling `get_nowait()` in a tight loop. These discarded ticks are **not passed** through `mark_to_market()`.
**Why it's dangerous**: If you shed 90 ticks and the price moved ₹50 during that window, all open position MTM values are stale by ₹50. The `RealTimeMonitor` that checks drawdown and exposure on *every tick* is now evaluating risk against a price that's 90 ticks old. In a flash crash, the risk monitor would fail to trip the kill switch because it never sees the drop. This is a **silent risk monitoring bypass**.
**Fix**: Before discarding, run `pm.mark_to_market()` on the last tick per symbol in the shed batch.

### 8. Trailing Stop & Exit Manager Mutation During Iteration
**Bug Location**: [engine.py#L548-L564](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py#L548-L564)
**Issue**: The tick evaluation loop iterates over `pm.open_positions` (a property returning a list) and when a trailing stop or exit manager fires, it calls `_handle_signal()` which eventually publishes an exit order. If the fill comes back fast enough (paper mode = instant), `pm.on_fill()` mutates the position collection. Even though `open_positions` returns a new list, the `_handle_signal` *also* evaluates strategy signals via `on_tick()` which can trigger **additional** entry signals in the same tick cycle.
**Why it's dangerous**: An exit + re-entry in the same tick cycle means the position manager briefly hits `qty=0` then immediately opens a new position, but the performance tracker records the exit as a complete trade. If this happens repeatedly during choppy price action, the system generates phantom PnL records at high frequency, corrupting Sharpe ratio computations used by the adaptive sizer.
**Fix**: Queue exit signals and process them after the main strategy evaluation loop completes, or introduce a one-tick cooldown after a position close.

### 9. OMS Idempotency Map Memory Leak
**Bug Location**: [gateway.py#L65](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/backend/src/oms/gateway.py#L65)
**Issue**: `_idempotency_map` is a plain `dict[str, str]`. The comment says "entries auto-expire after the trading session" but there is **no TTL or eviction logic**. It grows unbounded.
**Why it's dangerous**: Over a live trading day with thousands of orders, this dict accumulates indefinitely. Over weeks without restart, it causes gradual memory pressure on the backend pod. More critically, idempotency keys from yesterday could collide with today's keys if the strategy engine reuses UUID patterns (e.g., deterministic keys based on symbol+timestamp). A legitimate new order would be rejected as "duplicate" because of a stale key from a previous session.
**Fix**: Add daily clearing in the shutdown or pre-market cycle, or use an LRU cache with TTL.

### 10. Emergency Squareoff Is Fire-and-Forget
**Bug Location**: [engine.py#L180-L191](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py#L180-L191)
**Issue**: `_emergency_squareoff()` is called from the kill switch, with a 30-second hard timeout. If the timeout fires, it logs `CRITICAL` and **moves on**. There is no retry, no escalation to a human, no verification that positions are actually flat.
**Why it's dangerous**: If the broker API is slow and the squareoff times out, the system thinks it has squared off but the broker still has open positions. The engine continues with stale position state (qty=0 in memory, qty=N at broker). Overnight carry of unintended positions in leveraged instruments (F&O) can result in massive margin calls.
**Fix**: After timeout, the system must enter a `CRITICAL_UNRESOLVED` state, block all new orders, and fire an immediate alert to the operator.

### 11. Fill Processing Discards Fill On Any Exception
**Bug Location**: [engine.py#L837-L841](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py#L837-L841)
**Issue**: The `_process_fills` loop catches all exceptions and logs "fill discarded". The fill is then lost forever — there is no DLQ (Dead Letter Queue), no retry, no persistence to disk.
**Why it's dangerous**: If a fill comes back from the broker but processing throws (e.g., a `Decimal` conversion error on the price), the engine's position state diverges from reality. The broker executed the trade, charged the account, but the engine doesn't know about it. This creates a phantom open position at the broker with zero tracking locally.
**Fix**: On fill processing error, write the raw fill to a DLQ Redis stream and raise an alert. Never silently discard broker fills.

---

### 🟠 HIGH (Incorrect Computations / Metric Corruption)

### 12. Daily Orchestrator Pre-Market Kill Switch Auto-Reset
**Bug Location**: [daily_orchestrator.py#L180-L184](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/lifecycle/daily_orchestrator.py#L180-L184)
**Issue**: At 06:00 every morning, the orchestrator unconditionally clears the kill switch: `engine.kill_switch.resume_engine()`. There is no check for *why* it was halted.
**Why it's dangerous**: If the kill switch was triggered at 14:55 IST due to a max drawdown breach, the system automatically re-enables trading the next morning without any human acknowledgment. A cascading loss pattern will repeat day after day, with the operator only discovering it after cumulative damage. Kill switch resets for risk-based halts should require **explicit human approval**.
**Fix**: Persist the halt reason. Only auto-clear `system:shutdown` and `eod` halts. Require manual override for risk-based halts (`daily_loss_limit`, `max_drawdown`).

### 13. Drawdown Calculation Ignores Unrealized PnL
**Bug Location**: [engine.py#L666](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py#L666)
**Issue**: The `_handle_signal` code computes drawdown as: `snap.drawdown / snap.peak_pnl * 100`. But `PortfolioState.snapshot()` tracks drawdown from *realized* PnL peaks. This means unrealized losses on open positions don't count toward the drawdown brake in the adaptive sizer.
**Why it's dangerous**: A strategy with a ₹50,000 unrealized loss and ₹10,000 realized profit would show 0% drawdown, causing the adaptive sizer to assign full Kelly-optimal position sizes. The moment those ₹50k unrealized losses crystallize into realized losses, the drawdown jumps from 0% to catastrophic in a single tick.
**Fix**: Use `realized + unrealized` PnL in the drawdown computation fed to the adaptive sizer.

### 14. OMS Reconciliation Has Empty `oms_positions`
**Bug Location**: [gateway.py#L420-L438](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/backend/src/oms/gateway.py#L420-L438)
**Issue**: `run_reconciliation()` builds `oms_positions` as an empty dict `{}` every time. The comment says "Build OMS positions (aggregated from fills)" but the aggregation code was **never implemented**. It passes an empty dict to `ReconciliationEngine.run_full_reconciliation()`.
**Why it's dangerous**: The reconciliation engine compares broker positions against OMS positions. Since OMS always says "I have nothing", every broker position will be flagged as an anomaly. The operator gets thousands of false alerts, trains themselves to ignore reconciliation — and then misses the one real discrepancy that matters.
**Fix**: Aggregate filled orders by symbol into net positions and pass that to the reconciliation engine.

### 15. Position Manager Doesn't Track Per-Symbol Daily PnL
**Bug Location**: [position_manager.py#L120](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/positions/position_manager.py#L120)
**Issue**: `_daily_realized_pnl` is a single running sum for the entire strategy. There is no per-symbol breakdown.
**Why it's dangerous**: If a strategy trades 10 symbols and one symbol hemorrhages money while the other 9 are mildly profitable, the aggregate daily PnL might look acceptable. The `RealTimeMonitor` checks the aggregate against `_daily_loss_limit` but cannot identify and halt the bleeding symbol individually. A concentrated loss in one instrument goes undetected until it overwhelms the aggregate limit.
**Fix**: Track per-symbol daily PnL alongside the aggregate, and add per-symbol circuit breakers in `RealTimeMonitor`.

---

### 🟡 MEDIUM (Design Debt / Operational Risk)

### 16. Feed Processor Price Deviation Rejects Legitimate Gap-Up/Down Opens
**Bug Location**: [processor.py#L194-L204](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/feed-processor/src/processing/processor.py#L194-L204)
**Issue**: The tick validator rejects any tick where the price deviation from the *last seen* price exceeds `_max_price_deviation_pct`. The `_last_prices` dict persists across sessions (set in `_validate_tick` line 207).
**Why it's dangerous**: Indian stocks can gap up/down 5-20% overnight on earnings announcements or global events. If yesterday's close was ₹1000 and today's open is ₹850 (a -15% gap), the first tick of the day gets rejected as "excessive price deviation". The engine doesn't see the open price. All warmup indicators are computing against yesterday's close. Strategies generate signals based on phantom prices.
**Fix**: Clear `_last_prices` at start-of-day (SOD), or disable the deviation check for the first tick of each session per symbol.

### 17. Strategy Engine Post-Market Stops gRPC Consumer and Nullifies It
**Bug Location**: [daily_orchestrator.py#L338-L340](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/lifecycle/daily_orchestrator.py#L338-L340)
**Issue**: At 15:30, `_post_market()` sets `engine._grpc_consumer = None`. The next morning at 09:10, `_pre_open()` checks `if engine._grpc_consumer:` and since it's `None`, creates a brand new `GrpcTickConsumer`. But there is no cleanup of the old gRPC channel resources from the previous day's consumer.
**Why it's dangerous**: Over multiple trading days without a full pod restart, this leaks gRPC channels. Each day adds a new client connection to the Feed Processor's gRPC server. The Feed Processor's gRPC server has a maximum concurrent connection limit (typically 1000). After enough days, new connections are rejected and the Strategy Engine silently receives zero ticks.
**Fix**: The `_pre_open` phase should always properly close the old consumer before creating a new one, or reuse the existing one by calling `update_symbols()`.

### 18. No Holiday Calendar (Markets Closed, System Trades Anyway)
**Bug Location**: `daily_orchestrator.py` — all phase handlers.
**Issue**: The `DailyOrchestrator` runs purely on wall-clock IST time. There is no check for whether today is an NSE/BSE trading holiday.
**Why it's dangerous**: On Holi, Independence Day, or Diwali (non-Muhurat), the orchestrator will activate strategies at 09:15, attempt to subscribe to feed symbols, and report "0 ticks received". If the broker SDK caches the last known price, strategies will evaluate on stale data. In paper mode, this results in phantom simulated trades on non-existent market sessions.
**Fix**: Integrate the `IndianMarketCalendar` and skip all trading phases on holidays.

### 19. Config Hot Reload Has No Validation
**Bug Location**: [engine.py#L897-L931](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py#L897-L931)
**Issue**: The `start_config_listener` subscribes to a Redis PubSub channel. When a config update arrives, it directly calls `strategy.on_config_update(new_params)` and `config.params.update(new_params)` without any validation.
**Why it's dangerous**: A malicious or buggy Redis message can inject arbitrary parameters into live strategies (e.g., `max_position_size: 999999`, negative stop-losses, or zero Kelly fraction). There is no schema validation, no bounds checking, and no audit log of what changed. This is a supply-chain attack vector.
**Fix**: Validate incoming params against the strategy's declared parameter schema before applying. Log before/after diffs. Rate-limit updates.

### 20. Shutdown Order Races: Fills Arrive After Engine Stops Listening
**Bug Location**: [engine.py#L848-L893](file:///C:/Users/shash/Documents/Algo/shashank-active-ago-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py#L848-L893)
**Issue**: During `shutdown()`, the engine cancels the fill task (line 869) *before* undeploying strategies (line 872) and closing the order publisher (line 881). If a fill arrives between the fill task cancellation and the publisher close, it sits in the `fill_queue` forever.
**Why it's dangerous**: The last fills of the day (especially EOD squareoff fills) may arrive during this window. If the EOD exit order was filled at the broker but the fill is never processed locally, the engine's position recovery snapshot still shows an open position. The next morning's `_recover_positions()` restores a phantom position that the broker already closed.
**Fix**: Drain the fill queue to completion before cancelling the fill task. Process all remaining fills, *then* undeploy strategies.

---

## 📋 Summary Table

| # | Flaw | Severity | Component | Effort |
|---|------|----------|-----------|--------|
| 1 | Default Strategy Fallback | 🔴 Critical | Strategy Engine | Low |
| 2 | Warmup Data Skew | 🔴 Critical | Strategy Engine | Medium |
| 3 | Broker Token Staleness | 🟠 High | Backend OMS | Medium |
| 4 | Double Subscription | 🟡 Medium | Feed Processor | Low |
| 5 | Silent Kafka CQRS | 🔴 Critical | Backend OMS | Medium |
| 6 | Hardcoded IST CRON | 🟡 Medium | Worker | Medium |
| 7 | Load Shedding Skips MTM | 🔴 Critical | Strategy Engine | Low |
| 8 | Exit + Re-entry Same Tick | 🔴 Critical | Strategy Engine | Medium |
| 9 | Idempotency Map Leak | 🟡 Medium | Backend OMS | Low |
| 10 | Emergency Squareoff Timeout | 🔴 Critical | Strategy Engine | Medium |
| 11 | Fill Discard Without DLQ | 🔴 Critical | Strategy Engine | Low |
| 12 | Auto Kill Switch Reset | 🟠 High | Daily Orchestrator | Low |
| 13 | Drawdown Ignores Unrealized | 🟠 High | Strategy Engine | Low |
| 14 | Empty OMS Reconciliation | 🟠 High | Backend OMS | Medium |
| 15 | No Per-Symbol PnL | 🟠 High | Position Manager | Medium |
| 16 | Gap-Up/Down Rejection | 🟡 Medium | Feed Processor | Low |
| 17 | gRPC Consumer Leak | 🟡 Medium | Daily Orchestrator | Low |
| 18 | No Holiday Calendar | 🟡 Medium | Daily Orchestrator | Medium |
| 19 | Config Hot Reload No Validation | 🟡 Medium | Strategy Engine | Medium |
| 20 | Shutdown Fill Race | 🟠 High | Strategy Engine | Low |
| 21 | Broker Timestamp Inconsistency | 🔴 Critical | Feed Processor | High |
| 22 | Projection Atomicity Conflict | 🔴 Critical | Projections | High |
| 23 | Zerodha Sequence Breakdown | 🔴 Critical | Feed Processor | Low |
| 24 | Upstox Volume Blind Spot | 🟠 High | Feed Processor | Low |
| 25 | Blocking Auth Refresher | 🟠 High | Feed Processor | Medium |
| 26 | Sizer Numerical Instability | 🟠 High | Strategy Engine | Low |
| 27 | Indicator Cold Start Error | 🟡 Medium | Strategy Engine | Medium |
| 28 | UTC VWAP Reset | 🟡 Medium | Strategy Engine | Low |
| 29 | OBV Volatility / State Loss | 🟡 Medium | Strategy Engine | Low |
| 30 | Slippage Precision Outliers | 🔵 Low | Analytics | Low |

---

## 🔍 Phase 2 Findings (Deep Dive Update)

### 21. Broker Timestamp Inconsistency (Zerodha vs Upstox)
- **Severity**: 🔴 Critical
- **Component**: `feed-processor` (Adapters)
- **Problem**: Zerodha normalizes raw trade time to milliseconds (ms), while Upstox sends epoch seconds (or milliseconds depending on its internal mode). The `IndicatorEngine` expects a single unit for candle building. mixing units results in corrupted OHLCV candles (e.g., 1000 candles created for a single minute if units are mixed).
- **Fix**: Force all adapters to emit strictly milliseconds in `normalize()`. Add a validator in `processor.py` to drop ticks with timestamps > CURRENT_TIME + 24h.

### 22. Projection Atomicity Conflict (Duplicate Increments)
- **Severity**: 🔴 Critical
- **Component**: `projections` (EventConsumer)
- **Problem**: `EventConsumer` updates Redis (Positions) and TimescaleDB (PnL) sequentially. If the worker crashes after Redis update but before DB commit, it re-processes the event on restart. Cumulative `INCR` operations (like PnL) will double-count, leading to permanent state divergence.
- **Fix**: Use Kafka consumer groups with manual offset commits (already present) but make handlers idempotent using **Last-Offset-Processed** checks in Redis.

### 23. Zerodha Sequence Breakdown (Noise Flooding)
- **Severity**: 🔴 Critical
- **Component**: `feed-processor` (ZerodhaAdapter)
- **Problem**: `ZerodhaAdapter` uses the exchange timestamp as a sequence number. The `FeedProcessor` gap detector expects a monotonic counter (1, 2, 3...). Using a timestamp (e.g., 1700...) as a sequence detects a gap of millions of "missing" ticks, saturating Redis and Kafka with false-positive gap alerts.
- **Fix**: Use true monotonic sequences or set `sequence` to 0 for Zerodha to disable gap detection for this broker.

### 24. Upstox Volume Blind Spot
- **Severity**: 🟠 High
- **Component**: `feed-processor` (UpstoxAdapter)
- **Problem**: Upstox sends "LTPC" (LTP Change) messages without a volume field in some modes. The adapter defaults these to `volume = 0`. This corrupts all volume-weighted indicators like VWAP, OBV, and Volume Ratio.
- **Fix**: Maintain a last-known-volume cache in the adapter and only emit volume increments. Ignore volume-less ticks for MTM but allow them for price updates.

### 25. Blocking Auth Refresher (Loop Freeze)
- **Severity**: 🟠 High
- **Component**: `feed-processor` (BaseAdapter)
- **Problem**: The `_credential_refresher` is called directly on the main event loop during reconnection. Most broker SDK login calls (Zerodha/Fyers) are synchronous HTTP requests. This freezes the entire feed processor's tick ingestion for all other brokers during re-auth.
- **Fix**: Run the refresher in a separate threadpool via `asyncio.to_thread` or `run_in_executor`.

### 26. Sizer Numerical Instability
- **Severity**: 🟠 High
- **Component**: `strategy-engine` (PositionManager)
- **Problem**: Kelly and Volatility-adjusted sizers perform division without checking for near-zero prices or zero ATR. This can lead to `ZeroDivisionError` or massive quantity allocations that trigger margin-call liqudations.
- **Fix**: Guard all divisions with `min_price` checks and hard-clamp requested quantity to `max_position_size` as an absolute safety ceiling.

### 27. Indicator Cold Start Error
- **Severity**: 🟡 Medium
- **Component**: `strategy-engine` (IndicatorEngine)
- **Problem**: Indicators like EMA(200) or ADX(14) are calculated on as few as 5 candles. These values are mathematically meaningless until a sufficient history is processed, yet the system allows trade signals to fire immediately.
- **Fix**: Set a `warmup_required` flag on all indicators and block `on_tick` signal generation until the required candle window is saturated.

### 28. UTC VWAP Reset (Morning Data Pollution)
- **Severity**: 🟡 Medium
- **Component**: `strategy-engine` (IndicatorEngine)
- **Problem**: VWAP resets at 00:00 UTC (05:30 IST). Since Indian markets trade 09:15–15:30 IST, the intraday VWAP for overnight strategies resets in the middle of their session, losing all previous volume context.
- **Fix**: Align day-resets to the Indian Market Calendar (09:15 IST).

### 29. OBV Volatility / State Loss
- **Severity**: 🟡 Medium
- **Component**: `strategy-engine` (IndicatorEngine)
- **Problem**: OBV (On Balance Volume) is a cumulative indicator that starts at 0 on every restart. If the engine restarts mid-day, the volume trend is lost.
- **Fix**: Persist indicator states (SymbolState) to Redis alongside position snapshots.

### 30. Slippage Precision Outliers
- **Severity**: 🔵 Low
- **Component**: `analytics` (FillMath)
- **Problem**: For penny stocks (< ₹1), small price differences produce extreme BPS (Basis Points) slippage values that skew the daily performance dashboard.
- **Fix**: Clip slippage reporting to a max of +/- 1000 bps for dashboard safety.

---

## 🏛️ Strategic Recommendations (Chetak Hardening Roadmap)

### 1. **Idempotency Over Everything**
Transition from simple side-effects to **Idempotent Handlers** in both the OMS and Projections. Every order or fill event should carry a unique UUID. Redis should use `SET {UUID} {Result} EX 86400` to ensure that duplicate Kafka messages (common in "at-least-once" delivery) never double-increment PnL or position state.

### 2. **Move Auth to a Sidecar**
Remove login/token logic from the `feed-processor` and `oms`. Use a dedicated **Identity-Service** that handles 2FA/TOTP and token rotation. Other services should simply read the latest active token from an encrypted Redis key. This removes blocking network calls from the tick hot-path.

### 3. **The "Pre-Trade Guard" Layer**
Implement a **Hard-Margin-Gate** that is physically separate from the Strategy Engine. Before an order is even sent to Kafka, it should be checked against a local Redis cache of available margin. This acts as the final "Safety Net" if an ML model goes rogue or a sizer has a numerical overflow.

### 4. **Microsecond Precision Normalization**
Converge the entire system to a single time-unit (Microseconds since Epoch). Broker adapters must handle the conversion at ingestion. This makes backtests (which use ms) and live trading (which needs high res) functionally identical.

### 5. **Hypertable Chunk Optimization**
For the TimescaleDB `historical_pnl` and `fills` tables, explicitly tune the `chunk_time_interval` to 1 day. Currently, the default might be 7 days, which slows down daily reconciliation queries as the DB grows to millions of rows.
