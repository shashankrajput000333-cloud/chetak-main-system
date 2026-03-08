> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# HFT Performance Optimization Guide

## Python Optimization for HFT

### Current Target: < 50ms Order Execution

Our system uses Python for most components, optimized for HFT performance.

## Optimization Strategies

### 1. Async/Await Everywhere

**Why:**
- Non-blocking I/O
- Concurrent operations
- Better resource utilization

**Implementation:**
```python
# ✅ Good: Async
async def place_order(order):
    async with broker_session:
        return await broker.place_order(order)

# ❌ Bad: Blocking
def place_order(order):
    return broker.place_order(order)  # Blocks
```

### 2. NumPy Vectorization

**Why:**
- 10-100x faster than loops
- Uses SIMD instructions
- Optimized C code under the hood

**Example:**
```python
# ❌ Slow: Python loop
result = []
for price in prices:
    result.append(price * 1.1)

# ✅ Fast: NumPy vectorization
result = np.array(prices) * 1.1
```

### 3. Connection Pooling

**Why:**
- Reuse connections
- Avoid connection overhead
- Better performance

**Implementation:**
```python
# Connection pool
from aiohttp import ClientSession

async with ClientSession() as session:
    # Reuse session for multiple requests
    await session.get(url1)
    await session.get(url2)
```

### 4. Caching Strategy

**Why:**
- Avoid redundant calculations
- Reduce database queries
- Faster response times

**Implementation:**
```python
from functools import lru_cache

@lru_cache(maxsize=1000)
def calculate_indicator(data_hash):
    # Cached calculation
    return result
```

### 5. Batch Operations

**Why:**
- Reduce round trips
- Better throughput
- Lower latency per operation

**Example:**
```python
# ❌ Slow: Individual queries
for order in orders:
    await db.execute(order)

# ✅ Fast: Batch
await db.execute_many(orders)
```

### 6. Pre-compiled Queries

**Why:**
- Avoid query parsing overhead
- Faster execution
- Better database performance

### 7. Memory Optimization

**Why:**
- Reduce GC pressure
- Lower memory usage
- Better cache locality

**Techniques:**
- Use generators for large datasets
- Avoid unnecessary copies
- Use views instead of copies

### 8. Profiling and Optimization

**Tools:**
- `cProfile`: Python profiler
- `line_profiler`: Line-by-line profiling
- `memory_profiler`: Memory profiling
- `py-spy`: Sampling profiler

**Process:**
1. Profile to find bottlenecks
2. Optimize hot paths
3. Measure improvement
4. Repeat

## When to Use C++/Rust

### Indicators You Need C++/Rust

1. **Order Execution > 1ms**
   - Current: Python can do < 50ms ✅
   - Need: < 1ms → Use C++/Rust

2. **Market Data > 50,000 ticks/sec**
   - Current: Python handles < 10,000/sec ✅
   - Need: > 50,000/sec → Use C++/Rust

3. **Microsecond Arbitrage**
   - Current: Python good for millisecond strategies ✅
   - Need: Microsecond → Use C++/Rust

4. **Co-location Required**
   - Current: Python works remotely ✅
   - Need: Co-location → Use C++/Rust

## Python Optimization Checklist

### Code Level
- [ ] Use async/await for I/O
- [ ] Vectorize with NumPy
- [ ] Cache expensive calculations
- [ ] Batch database operations
- [ ] Use generators for large data
- [ ] Avoid unnecessary allocations

### Architecture Level
- [ ] Connection pooling
- [ ] Pre-compiled queries
- [ ] Efficient data structures
- [ ] Minimize serialization
- [ ] Use shared memory where possible

### Infrastructure Level
- [ ] Co-locate with broker APIs
- [ ] Use fast network (low latency)
- [ ] Optimize database queries
- [ ] Use Redis for caching
- [ ] Monitor and profile

## Performance Targets

### Current (Python)
- Order Execution: < 50ms ✅
- API Response: < 100ms ✅
- Backtesting: 1000x real-time ✅
- Market Data: < 10ms ✅

### Optimized (Python + Cython)
- Order Execution: < 10ms ✅
- API Response: < 50ms ✅
- Calculations: 2-5x faster ✅

### Ultra-Low Latency (C++/Rust)
- Order Execution: < 1ms ✅
- Market Data: < 100μs ✅
- Order Matching: < 50μs ✅

## Measurement

### Latency Measurement

```python
import time

start = time.perf_counter()
result = await execute_order(order)
latency_ms = (time.perf_counter() - start) * 1000

# Log latency
logger.info(f"Order latency: {latency_ms:.2f}ms")
```

### Throughput Measurement

```python
import asyncio

async def measure_throughput():
    start = time.perf_counter()
    tasks = [process_tick(tick) for tick in ticks]
    await asyncio.gather(*tasks)
    elapsed = time.perf_counter() - start
    throughput = len(ticks) / elapsed
    print(f"Throughput: {throughput:.0f} ticks/sec")
```

## Conclusion

**For Our System:**
- Python is sufficient for < 50ms targets ✅
- Can optimize with Cython/Numba if needed ✅
- Add C++/Rust only if < 1ms required ✅

**Optimization Priority:**
1. Async/await (biggest impact)
2. NumPy vectorization
3. Connection pooling
4. Caching
5. Cython/Numba (if needed)
6. C++/Rust (last resort)
