# Technical Brief: Phase 9 & 10 Implementation

This brief is designed to hand off the remaining architectural backlog to an execution agent. It covers **Phase 9 (Options Trading Framework)** and **Phase 10 (Centralized Symbol Dictionary & OMS Reconciliation)**. The *Resilient Market Data Aggregator* is explicitly skipped per user instructions.

## Phase 9: Options Trading & Volatility Framework

**Objective:** Equip the Chetak Strategy Engine with native Black-Scholes Greeks calculation (via `py_vollib`), a Volatility Surface interpolator, and the `UnderlyingMapper` structural pattern to safely execute options.

### 1. `py_vollib` Greeks Engine Setup
*   **Target File**: `packages/chetak-analytics-common/src/chetak_analytics_common/options/greeks.py`
*   **Implementation**:
    *   Create a `GreeksCalculator` class wrapping `py_vollib.black_scholes_merton.implied_volatility` and `py_vollib.black_scholes_merton.greeks.analytical`.
    *   Expose `calculate_greeks(flag: str, S: float, K: float, t: float, r: float, sigma: float, q: float)` returning a dataclass `OptionGreeks(delta, gamma, theta, vega, rho)`.
    *   Implement robust fallback/error handling for Deep OTM options where IV calculation fails to converge.

### 2. Volatility Surface Generator
*   **Target File**: `services/backend/src/risk/iv_surface.py`
*   **Implementation**:
    *   Create a `VolatilitySurface` class that ingests TrueData Option Chain snapshots.
    *   Interpolate IV skew using `scipy.interpolate.interp1d` or cubic splines across the strike chain.
    *   Expose `get_interpolated_iv(days_to_expiry: float, moneyness: float)` to provide real-time IV lookups for pricing theoretical options.

### 3. Strategy Engine Options Structure (`UnderlyingMapper`)
*   **Target File**: `services/strategy-engine/src/core/options_strategy.py`
*   **Implementation**:
    *   Create `OptionsStrategy(StrategyBase)` which receives ticks for `NSE:NIFTY50-INDEX` but generates signals targeting derivative objects.
    *   It must use dependency injection to access the `VolatilitySurface` and `GreeksCalculator`.
    *   When the engine issues `self.submit_order()`, it must call the `OptionSelector` to translate "NIFTY + Bullish" into `NIFTY24APR22000CE`.

## Phase 10: Scalability & Reliability Features

### 1. Centralized Symbol Dictionary (Broker-Agnostic Mapping)
**Objective:** Decouple strategy logic from broker-specific tokens (e.g., `738561` for Zerodha vs `NSE_EQ|INE002A01018` for Upstox).

*   **Target File**: `services/backend/src/oms/symbol_dictionary.py`
*   **Implementation**:
    *   Create `CanonicalSymbolMapper` bridging standard names (e.g., `NSE:RELIANCE-EQ`) to broker tokens.
    *   Load mappings via Redis hash `symbols:mapping:canonical_to_broker` (populated by the `InstrumentSyncer` daily job).
    *   Intercept all outgoing OMS orders: `broker_token = mapper.get_token(order.symbol, broker="upstox")`.
    *   Update Feed Processor gRPC subcriptions to perform reverse-mapping so strategies can subscribe to `NSE:RELIANCE-EQ` and the feed processor translates it to the active broker's token list.

### 2. Multi-Pod OMS Reconciliation Jobs
**Objective:** Ensure the Backend OMS database stays perfectly synced with the Broker API, automatically reversing phantom fills or missing executions.

*   **Target File**: `services/backend/src/oms/monitoring/reconciliation_worker.py`
*   **Implementation**:
    *   Create an `OMSReconciliationWorker` that runs as an `asyncio` background task every 5 minutes.
    *   Pull the active position list from the active Broker API (e.g., Zerodha `kite.positions()`).
    *   Compare against the Backend OMS internal SQLite/Postgres `positions` table.
    *   On mismatch: Dispatch a `ReconciliationAlert` to the Redis stream `oms:alerts` and synthetically generate `OrderFill` events to force the OMS into alignment with the broker's absolute truth. This protects the system from network drift.

---
**Note to Implementation Agent**: 
Prioritize testing for the `py_vollib` numerical stability, as implied volatility equations frequently throw exceptions for deep ITM/OTM strikes nearing zero time-to-expiry. Ensure the `GreeksCalculator` gracefully defaults to 0.0 or last-known values if optimization fails.
