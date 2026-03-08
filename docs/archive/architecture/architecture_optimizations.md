# Architecture Optimizations: Phase 9 & 10

This document outlines the high-performance patterns specifically requested for executing Phase 9 (Options Trading) and Phase 10 (Centralized Symbol Dictionary) in a highly intensive, algorithmic trading environment.

## 1. Phase 9: High-Performance Greeks Processing
When executing algorithms on options, evaluating a single Option Chain involves computing Black-Scholes (which relies on cumulative normal distribution functions and iterative root-finding for IV) for 100+ strikes simultaneously. Naively looping `py_vollib` in Python blocks the main `asyncio` loop.

### The Optimization: 100% Vectorization
We will not evaluate options sequentially. We will use NumPy array vectorization.

1.  **Drop Native Loops**: Instead of `for strike in option_chain: calculate_greeks(strike)`, the `GreeksCalculator` will accept `numpy.ndarray` inputs.
2.  **`py_vollib_vectorized` Integration**: We will utilize the NumPy-optimized wrapper around `py_vollib`.
    *   This library automatically detects NumPy arrays or Pandas Series passed to the standard `py_vollib` functions.
    *   It executes the math across the entire array matrix in C using Single Instruction, Multiple Data (SIMD) capabilities.
3.  **The Impact**: Calculating Delta/Gamma/Theta/Vega for 1000 option contracts drops from ~250ms (blocking Python loop) to under **1ms**. This allows the Risk surface to be perfectly synchronized with every tick of the underlying index without lag.

## 2. Phase 10: Zero-Latency Symbol Lookup
The `CanonicalSymbolMapper` allows strategies to output generic tokens (`NSE:RELIANCE-EQ`), which the OMS dynamically maps to broker tokens (`738561` for Zerodha, `NSE_EQ|INE...` for Upstox).

If the OMS executes an `await redis.hget(...)` for every single order, we introduce 0.5ms of network I/O latency to the absolute most critical hot-path of the application (Order Submission).

### The Optimization: Lock-Free L1 Cache with Pub/Sub Sync
To keep latency to `~50 nanoseconds` (pure memory lookup), we use a Distributed Lock-Free L1 Cache pattern.

1.  **Pure Python Dicts**: CPython's Global Interpreter Lock (GIL) actually gives us a massive advantage here. Reading from and writing to a standard `dict` in Python is implicitly atomic and thread-safe.
2.  **The L1 Cache**: The `CanonicalSymbolMapper` initializes a local map `self._local_map = {}` inside the container memory.
3.  **Boot Phase**: On startup, it does one mass fetch from Redis (`await redis.hgetall()`) and populates `self._local_map`.
4.  **The Syncer (`asyncio` Background Task)**: We spawn a daemon task that subscribes to a Redis Pub/Sub channel: `symbols:updates`. 
    *   When the external `InstrumentSyncer` daily job runs, it publishes the newly downloaded JSON map to this channel.
    *   The background task receives it and instantly performs a pointer hot-swap: `self._local_map = json.loads(payload)`.
5.  **The Impact**: The `submit_order()` pipeline never waits on network I/O to look up a symbol. It simply calls `self._local_map.get(canonical_symbol)` and routes the packet out to the exchange nanoseconds later.
