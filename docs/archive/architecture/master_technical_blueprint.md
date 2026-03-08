# Master Technical Blueprint: Final Architecture & Implementation Spec

This document provides exact implementation blueprints, code structures, and target files for the agent to execute the remaining Architectural Backlog. It comprehensively integrates the Context 7 HFT designs alongside Options, Resilient MD, OMS Reconciliation, and the Symbol Dictionary.

## 1. Options Trading & Volatility Framework

**Target Architecture:** Decoupled strategy signaling (analyze the index, trade the derivative) with native Black-Scholes Greeks and Real-time IV tracking.

### A. Python Native Greeks Engine (`py_vollib_vectorized`)

- **Target File**: `packages/chetak-analytics-common/src/chetak_analytics_common/options/greeks.py`
- **Implementation**: Use `py_vollib_vectorized` with SIMD via NumPy arrays to perform bulk Greek calculations in <1ms without locking the Python GIL.

  ```python
  import py_vollib.black_scholes_merton.implied_volatility as iv_lib
  import py_lib.black_scholes_merton.greeks.analytical as greeks_lib
  from py_lib.black_scholes_merton import black_scholes_merton
  import numpy as np

  class VectorizedGreeksCalculator:
      @staticmethod
      def calculate_greeks(flag, S, K, t, r, sigma, q=0.0):
          prices = black_scholes_merton(flag, S, K, t, r, sigma, q, return_as='numpy')
          delta = greeks_lib.delta(flag, S, K, t, r, sigma, q, return_as='numpy')
          return {"delta": delta, "price": prices}
  ```

### B. Volatility Surface Generator

- **Target File**: `services/backend/src/risk/iv_surface.py`
- **Implementation**: Use `scipy.interpolate.interp1d` to ingest a TrueData OptionChain snapshot (dictionary of `strike_price -> IV`) and generate a cubic spline, exposing `get_interpolated_iv(moneyness)`.

---

## 2. Resilient Market Data Aggregator

**Target Architecture:** Primary/Secondary WebSocket failover utilizing Redis Pub/Sub heartbeats.

*   **Target File**: `services/feed-processor/src/cluster/ha_coordinator.py`
*   **Implementation**:
    *   Pod A and Pod B both run the Feed Processor.
    *   Pod A acquires a Redis Lock: `SET feed:primary:zerodha POD_A NX EX 5`.
    *   Pod A begins pulling WebSocket data and publishes ticks to Kafka. Pod A runs a background task running `EXPIRE feed:primary:zerodha 5` every 2 seconds (Heartbeat).
    *   Pod B continuously runs `SET feed:primary:zerodha POD_B NX EX 5`. It fails while Pod A is alive.
    *   If Pod A crashes, the lock expires. Pod B acquires the lock, immediately opens its WebSocket adapter, and takes over publishing.

---

## 3. Centralized Symbol Dictionary

**Target Architecture:** Decouple `NSE_EQ|INE002A01018` into a generic `NSE:RELIANCE-EQ` format for all strategies using a zero-latency lock-free dictionary map.

- **Target File**: `services/backend/src/oms/symbols/mapper.py`
- **Implementation**:
  ```python
  class CanonicalSymbolMapper:
      def __init__(self, redis_manager):
          self._redis = redis_manager
          self._local_map = {} # O(1) Dictionary Cache

      async def _hydrate_cache(self):
          # Fetch all mappings from Redis on boot
          self._local_map = new_mapping # Atomic pointer swap (GIL protected)

      async def _listen_for_updates(self):
          # Listen to Redis Pub/Sub "instruments:updated" in the background
          # Hot-swap _local_map on new events
          pass

      def get_broker_symbol(self, canonical: str, broker: str) -> str:
          return self._local_map.get(canonical, {}).get(broker, canonical)
  ```

  - **Gateway Hook**: Update `gateway.py` `submit_order()` and `order_router.py` to translate `request.symbol` via lock-free RAM lookup before pushing to execution adapters.

---

## 4. Multi-Pod OMS Reconciliation Jobs

**Target Architecture:** A daemon that prevents the local PosgreSQL/SQLite OMS states from drifting out of sync with actual Exchange holdings.

*   **Target File**: `services/backend/src/oms/monitoring/reconciliation_worker.py`
*   **Implementation**:
    ```python
    class OMSReconciliationWorker:
        async def _reconcile_broker(self, broker_api, internal_oms):
            actual_positions = await broker_api.get_positions()
            internal_positions = await internal_oms.get_positions()
            
            for symbol, actual_qty in actual_positions.items():
                internal_qty = internal_positions.get(symbol, 0)
                if actual_qty != internal_qty:
                    diff = actual_qty - internal_qty
                    await internal_oms.inject_synthetic_fill(symbol, diff, reason="RECONCILIATION")
                    await self._alert_system("oms:alerts", f"Drift Fixed: {symbol} by {diff}")
    ```

---

## 5. Phase 11: Intraday Position Sync Resiliency

**Target Architecture:** Multi-layered feedback loop avoiding 15-minute API staleness while protecting against WebSocket packet loss.

*   **Implementation**:
    1.  **WebSocket Updates (Tier 1):** Native Broker SDK stream callbacks routed through Redis `orders:updates`.
    2.  **Webhooks (Tier 2):** Push-based POST route `/webhooks/{broker}/orders` bypassing internal WS infrastructure if down.
    3.  **Intraday Rectification Loop (Tier 3):** Background polling every 15m in `DailyOrchestrator._intraday_rectifier_loop` explicitly computing deltas and preventing double counting via Gateway Identity mapping.

---

## 6. Phase 12: Pre-Trade Margin & Greek Portfolio Simulation

**Target Architecture:** Institutional-grade SPAN/Greek simulated limit checks replacing basic cash-based naked checks in the `LocalOMSGateway`.

*   **Target File**: `services/backend/src/oms/risk/margin_simulator.py`
*   **Implementation**:
    *   Maintain an internal Shadow Portfolio tracking `<Symbol, Qty, Price, Delta, Spread Margin>`.
    *   Inject draft order mathematically before UUID generation or Broker IO.
    *   Hook `update_position()` into the `gateway.record_fill` to adjust Greeks seamlessly throughout execution phases.

---

## 7. HFT Rust Core Architecture (Context 7 Correct Code)

> [!WARNING]
> **[CANCELLED]** This architectural branch has been abandoned to maintain code simplicity and leaner hosting costs. We have reverted the HFT Multi-Language Shared Memory requirement and remain pure Python 3.12 via Native Engine. Optimization is being achieved vertically (PyPy, SIMD `numpy`, asyncio bindings) rather than traversing FFI/IPC layers.
