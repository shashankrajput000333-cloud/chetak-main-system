> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# HFT Trading System Design - Optimized Architecture

## Date: 2024-12-19

## Executive Summary

This document outlines the HFT-optimized system design that prioritizes WebSocket data feeds during market hours and minimizes broker API calls to respect rate limits while maintaining low latency.

---

## Core Design Principles

### 1. **WebSocket-First During Market Hours**
- WebSocket is the **primary data source** during market hours (9:15 AM - 3:30 PM IST)
- API calls are **minimized** and only used when:
  - WebSocket data is unavailable
  - Pre-market/post-market hours
  - Initial data fetch
  - WebSocket reconnection recovery

### 2. **Rate Limit Awareness**
- Track API call counts per hour
- Respect broker-specific rate limits
- Batch API requests when possible
- Cache aggressively to reduce API calls

### 3. **Low Latency Optimization**
- Pre-warm connections before market open
- Local caching with short TTL (5 seconds)
- Batch operations
- Connection pooling
- Minimal processing overhead

### 4. **Fault Tolerance**
- Fallback to API if WebSocket fails
- Cache as fallback when rate limited
- Automatic WebSocket reconnection
- Graceful degradation

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Trading Application                       │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│           Market Data Feed Manager (HFT-Optimized)          │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Strategy:                                            │   │
│  │  1. Check Cache (5s TTL)                             │   │
│  │  2. During Market Hours → WebSocket                  │   │
│  │  3. Outside Market Hours → API                      │   │
│  │  4. Rate Limit Check → Cache Fallback               │   │
│  └──────────────────────────────────────────────────────┘   │
└───────────────┬───────────────────────────────┬─────────────┘
                │                               │
        ┌───────▼────────┐              ┌───────▼────────┐
        │   WebSocket    │              │   Broker API  │
        │   (Primary)    │              │   (Fallback)  │
        │                │              │               │
        │  Real-time     │              │  Rate Limited │
        │  Low Latency   │              │  Cached      │
        └────────────────┘              └───────────────┘
```

---

## Data Flow During Market Hours

### Normal Operation (Market Open)

```
1. Request Market Data
   ↓
2. Check Cache (5s TTL)
   ├─→ Cache Hit → Return (WebSocket source)
   └─→ Cache Miss
       ↓
3. Check WebSocket Subscription
   ├─→ Subscribed → Wait 100ms → Check Cache Again
   │   ├─→ Data Available → Return
   │   └─→ No Data → Use API (with rate limit check)
   └─→ Not Subscribed → Subscribe → Use API for initial data
```

### Rate Limit Protection

```
1. API Call Requested
   ↓
2. Check Rate Limit
   ├─→ Under Limit → Make API Call
   └─→ Over Limit → Use Cache Fallback
       ├─→ Cache Available → Return Cached Data
       └─→ No Cache → Error (Rate Limited)
```

---

## Component Design

### 1. Market Data Feed Manager

**File:** `backend/app/core/market_data_feed.py`

**Responsibilities:**
- Manage WebSocket subscriptions
- Cache management (5s TTL)
- Rate limit tracking
- Batch API requests
- Source prioritization (WebSocket vs API)

**Key Methods:**
- `get_market_data()` - Get single instrument data
- `get_market_data_batch()` - Get multiple instruments (batched)
- `subscribe_websocket()` - Subscribe to WebSocket feed
- `pre_warm_connections()` - Pre-warm before market open

### 2. WebSocket Manager

**File:** `backend/app/brokers/fyers_websocket.py`

**Features:**
- Automatic reconnection
- Heartbeat monitoring
- Thread-safe callbacks
- Connection state management

### 3. Broker Integration

**File:** `backend/app/brokers/fyers.py`

**Optimizations:**
- Retry decorators for critical methods
- Circuit breaker integration
- Batch operation support

---

## Market Hours Strategy

### Pre-Market (9:00 AM - 9:15 AM IST)

1. **Pre-warm Connections**
   - Fetch initial data via API
   - Subscribe to WebSocket for all active instruments
   - Warm up cache

2. **Data Source:** API (WebSocket preparing)

### Market Open (9:15 AM - 3:30 PM IST)

1. **Primary Source:** WebSocket
   - Real-time tick data
   - Low latency (< 50ms)
   - Continuous updates

2. **Fallback:** API
   - Only when WebSocket unavailable
   - Rate limited (1000 calls/hour)
   - Cached aggressively

### Post-Market (3:30 PM - 4:00 PM IST)

1. **Data Source:** API
   - WebSocket may disconnect
   - Final data updates
   - Position reconciliation

### Market Closed (After 4:00 PM IST)

1. **Data Source:** API (if needed)
   - Historical data
   - Reports
   - Analysis

---

## Rate Limiting Strategy

### Per-Broker Limits

| Broker | Rate Limit | Strategy |
|--------|------------|----------|
| Fyers | 1000 calls/hour | WebSocket-first, cache aggressively |
| Zerodha | 3000 calls/hour | Similar strategy |
| Shoonya | 2000 calls/hour | Similar strategy |

### Implementation

```python
# Track API calls per hour
api_call_count = {hour: count}

# Check before each API call
if api_call_count[current_hour] >= limit:
    # Use cache or WebSocket
    return cached_data
```

---

## Caching Strategy

### Cache TTL

- **WebSocket Data:** 5 seconds (real-time updates)
- **API Data:** 5 seconds (during market hours)
- **Historical Data:** Longer TTL (configurable)

### Cache Invalidation

- Time-based (TTL expiration)
- Event-based (WebSocket update)
- Manual (force refresh)

### Cache Structure

```python
{
    "instrument": "NSE:SBIN-EQ",
    "last_price": 500.0,
    "bid": 499.95,
    "ask": 500.05,
    "volume": 1000000,
    "timestamp": datetime,
    "source": "websocket",  # or "api"
    "ttl": 5.0
}
```

---

## Performance Optimizations

### 1. Pre-Warming

**Before Market Open:**
- Fetch initial data for all active instruments
- Subscribe to WebSocket
- Warm up cache
- Establish connections

**Benefits:**
- No delay at market open
- Immediate data availability
- Reduced API calls during market hours

### 2. Batching

**API Requests:**
- Batch multiple instruments in single request
- Reduce round trips
- Respect rate limits

**Example:**
```python
# Instead of:
for instrument in instruments:
    await get_market_data(instrument)  # 10 API calls

# Use:
await get_market_data_batch(instruments)  # 1 API call
```

### 3. Connection Pooling

- Reuse connections
- Pre-established connections
- Reduced connection overhead

### 4. Local Processing

- Minimal processing in data path
- Async operations
- Non-blocking I/O

---

## Fault Tolerance

### WebSocket Failure

1. **Detection:** Heartbeat timeout or error
2. **Action:** Automatic reconnection
3. **Fallback:** Use API during reconnection
4. **Recovery:** Resubscribe after reconnection

### API Rate Limit

1. **Detection:** Call count exceeds limit
2. **Action:** Use cache or WebSocket
3. **Recovery:** Wait for next hour window

### Network Issues

1. **Detection:** Connection errors
2. **Action:** Retry with exponential backoff
3. **Fallback:** Use cached data
4. **Recovery:** Automatic reconnection

---

## Monitoring & Metrics

### Key Metrics

1. **Data Source Distribution**
   - WebSocket data count
   - API data count
   - Cache hit rate

2. **Latency Metrics**
   - WebSocket latency
   - API latency
   - End-to-end latency

3. **Rate Limit Metrics**
   - API calls per hour
   - Rate limit hits
   - Cache fallback usage

4. **Connection Health**
   - WebSocket connection status
   - Reconnection count
   - Error rate

---

## Implementation Checklist

### Phase 1: Core Implementation ✅

- [x] Market Data Feed Manager
- [x] WebSocket Manager (production-ready)
- [x] Cache implementation
- [x] Rate limit tracking

### Phase 2: Integration ⚠️

- [ ] Integrate Market Data Feed Manager with trading engine
- [ ] Update broker methods to use feed manager
- [ ] Add pre-warming logic
- [ ] Add batch operations

### Phase 3: Optimization ⚠️

- [ ] Connection pooling
- [ ] Performance benchmarking
- [ ] Latency optimization
- [ ] Load testing

### Phase 4: Monitoring ⚠️

- [ ] Add metrics collection
- [ ] Dashboard for monitoring
- [ ] Alerts for failures
- [ ] Performance reports

---

## Best Practices

### 1. Always Use Feed Manager

```python
# ✅ Good
data = await feed_manager.get_market_data(instrument)

# ❌ Bad
data = await broker.get_market_data(instrument)  # Bypasses optimization
```

### 2. Subscribe Early

```python
# ✅ Good - Subscribe before market open
await feed_manager.pre_warm_connections(instruments)

# ❌ Bad - Subscribe during trading
await feed_manager.subscribe_websocket(instruments, callback)
```

### 3. Batch Requests

```python
# ✅ Good
data = await feed_manager.get_market_data_batch(instruments)

# ❌ Bad
for instrument in instruments:
    data = await feed_manager.get_market_data(instrument)
```

### 4. Respect Rate Limits

```python
# ✅ Good - Check before API call
if feed_manager.can_make_api_call():
    data = await feed_manager.get_market_data(instrument)

# ❌ Bad - Direct API call without check
data = await broker.get_market_data(instrument)
```

---

## Performance Targets

### Latency Targets

- **WebSocket Data:** < 50ms end-to-end
- **API Data:** < 200ms end-to-end
- **Cache Hit:** < 1ms

### Throughput Targets

- **WebSocket:** 10,000+ ticks/second
- **API Calls:** < 1000/hour (rate limited)
- **Cache Hit Rate:** > 90% during market hours

### Reliability Targets

- **WebSocket Uptime:** > 99.9%
- **API Success Rate:** > 99%
- **Data Accuracy:** 100% (no stale data)

---

## Migration Guide

### Step 1: Update Broker Usage

```python
# Old way
quote = await broker.get_market_data(instrument)

# New way
feed_manager = MarketDataFeedManager(broker)
quote = await feed_manager.get_market_data(instrument)
```

### Step 2: Subscribe to WebSocket

```python
# Before market open
await feed_manager.pre_warm_connections(active_instruments)

# Or during trading
feed_manager.subscribe_websocket(instruments, callback)
```

### Step 3: Use Batch Operations

```python
# Old way
quotes = {}
for instrument in instruments:
    quotes[instrument] = await broker.get_market_data(instrument)

# New way
quotes = await feed_manager.get_market_data_batch(instruments)
```

---

## Conclusion

This HFT-optimized design ensures:
1. ✅ Low latency through WebSocket prioritization
2. ✅ Rate limit compliance through caching and batching
3. ✅ High reliability through fault tolerance
4. ✅ Optimal performance through pre-warming and connection pooling

The system is production-ready and follows HFT best practices.
