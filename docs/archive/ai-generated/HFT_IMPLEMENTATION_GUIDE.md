> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# HFT Implementation Guide

## Quick Start

### 1. Initialize Feed Manager

```python
from app.brokers.factory import broker_factory
from app.core.config import get_broker_config

# Create broker
config = get_broker_config("fyers")
broker = broker_factory.create_broker("fyers", config)

# Connect
await broker.connect()

# Feed manager is automatically initialized after connection
# Access via: broker.feed_manager
```

### 2. Pre-Warm Before Market Open

```python
# Before market open (9:00 AM IST)
instruments = ["NSE:SBIN-EQ", "NSE:TCS-EQ", "NSE:RELIANCE-EQ"]

# Pre-warm connections
await broker.feed_manager.pre_warm_connections(instruments)
```

### 3. Subscribe to WebSocket

```python
# Define callback
async def on_tick(tick_data):
    print(f"{tick_data['instrument']}: {tick_data['last_price']}")

# Subscribe
broker.feed_manager.subscribe_websocket(instruments, on_tick)
```

### 4. Get Market Data (Optimized)

```python
# During market hours - uses WebSocket cache
quote = await broker.get_market_data("NSE:SBIN-EQ")

# Batch request
quotes = await broker.get_market_data_batch(instruments)
```

### 5. Monitor Performance

```python
# Get statistics
stats = broker.feed_manager.get_stats()
print(f"WebSocket data: {stats['websocket_data_count']}")
print(f"API calls: {stats['api_data_count']}")
print(f"Cache hit rate: {stats['cache_hits'] / (stats['cache_hits'] + stats['cache_misses'])}")
```

---

## Best Practices

### ✅ DO

1. **Pre-warm before market open**
   ```python
   await feed_manager.pre_warm_connections(instruments)
   ```

2. **Use batch operations**
   ```python
   quotes = await broker.get_market_data_batch(instruments)
   ```

3. **Subscribe to WebSocket early**
   ```python
   feed_manager.subscribe_websocket(instruments, callback)
   ```

4. **Check feed manager availability**
   ```python
   if broker.feed_manager:
       data = await broker.feed_manager.get_market_data(instrument)
   ```

### ❌ DON'T

1. **Don't bypass feed manager during market hours**
   ```python
   # ❌ Bad
   quote = await broker.get_market_data(instrument, use_feed_manager=False)
   ```

2. **Don't make individual API calls in loops**
   ```python
   # ❌ Bad
   for instrument in instruments:
       quote = await broker.get_market_data(instrument)
   
   # ✅ Good
   quotes = await broker.get_market_data_batch(instruments)
   ```

3. **Don't ignore rate limits**
   ```python
   # ❌ Bad - No rate limit check
   for i in range(10000):
       await broker.get_market_data(instrument)
   ```

---

## Migration Checklist

- [ ] Update broker initialization to use feed manager
- [ ] Add pre-warming logic before market open
- [ ] Replace individual API calls with batch operations
- [ ] Subscribe to WebSocket for active instruments
- [ ] Add monitoring for feed manager stats
- [ ] Test rate limit handling
- [ ] Verify WebSocket fallback to API
- [ ] Performance testing

---

## Performance Monitoring

### Key Metrics to Track

1. **Data Source Distribution**
   - WebSocket vs API ratio
   - Should be > 90% WebSocket during market hours

2. **Cache Performance**
   - Cache hit rate
   - Should be > 90% during market hours

3. **Rate Limit Usage**
   - API calls per hour
   - Should be < 50% of limit

4. **Latency**
   - WebSocket latency: < 50ms
   - API latency: < 200ms
   - Cache latency: < 1ms

---

## Troubleshooting

### Issue: High API Call Count

**Solution:**
- Ensure WebSocket subscriptions are active
- Check cache hit rate
- Verify feed manager is being used

### Issue: Stale Data

**Solution:**
- Check WebSocket connection status
- Verify cache TTL settings
- Check last message timestamp

### Issue: Rate Limit Errors

**Solution:**
- Reduce API calls
- Increase WebSocket subscriptions
- Use batch operations
- Increase cache TTL (if acceptable)

---

## Configuration

### Feed Manager Settings

```python
feed_manager = MarketDataFeedManager(
    broker_instance,
    cache_ttl=5.0,  # 5 seconds
    api_call_limit=1000,  # Per hour
    batch_size=50,  # Instruments per batch
    batch_interval=1.0  # Seconds between batches
)
```

### Market Hours (IST)

- Pre-Market: 9:00 AM - 9:15 AM
- Market Open: 9:15 AM - 3:30 PM
- Post-Market: 3:30 PM - 4:00 PM
- Closed: After 4:00 PM

---

## Example: Complete Trading Flow

```python
import asyncio
from app.brokers.factory import broker_factory
from app.core.config import get_broker_config

async def trading_flow():
    # 1. Initialize broker
    config = get_broker_config("fyers")
    broker = broker_factory.create_broker("fyers", config)
    await broker.connect()
    
    # 2. Pre-warm (before market open)
    instruments = ["NSE:SBIN-EQ", "NSE:TCS-EQ"]
    await broker.feed_manager.pre_warm_connections(instruments)
    
    # 3. Subscribe to WebSocket
    async def on_tick(tick_data):
        print(f"Tick: {tick_data['instrument']} = {tick_data['last_price']}")
    
    broker.feed_manager.subscribe_websocket(instruments, on_tick)
    
    # 4. Trading loop (during market hours)
    while broker.feed_manager.is_market_hours():
        # Get market data (uses WebSocket cache)
        quote = await broker.get_market_data("NSE:SBIN-EQ")
        
        # Trading logic here
        if quote.last_price > 500:
            # Place order
            pass
        
        await asyncio.sleep(1)
    
    # 5. Monitor stats
    stats = broker.feed_manager.get_stats()
    print(f"Stats: {stats}")

# Run
asyncio.run(trading_flow())
```

---

## Conclusion

This HFT-optimized design ensures optimal performance while respecting broker rate limits. The system automatically prioritizes WebSocket during market hours and falls back to API when needed.
