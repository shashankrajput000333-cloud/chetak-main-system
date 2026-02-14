# Market Data Sync Documentation

## Overview

The Market Data Sync service ensures reliable, authenticated market data from multiple brokers with automatic failover.

## Features

### 1. Multiple Broker Support
- Primary brokers for main data feed
- Backup brokers for failover
- Automatic broker switching

### 2. Data Validation
- Price validation
- Timestamp validation
- Volume validation
- Consistency checks

### 3. Backup and Redundancy
- Automatic failover to backup brokers
- Data comparison across brokers
- Latency monitoring

## Usage

### Initialize Sync Service
```python
from app.services.market_data_sync import MarketDataSync

sync_service = MarketDataSync(db)
sync_service.set_broker_priority(
    primary=["zerodha", "fyers"],
    backup=["shoonya", "upstox"]
)
```

### Fetch Market Data
```python
# Fetch with automatic backup
data = await sync_service.fetch_market_data("NSE:NIFTY 50")

# Compare across brokers
comparison = await sync_service.compare_broker_data(
    "NSE:NIFTY 50",
    ["zerodha", "fyers", "shoonya"]
)
```

### Continuous Sync
```python
# Start continuous sync
await sync_service.start_continuous_sync(
    instruments=["NSE:NIFTY 50", "NSE:BANKNIFTY"],
    interval_seconds=1
)
```

## Data Validation

### Price Validation
- Price must be > 0
- Price must be within reasonable range
- Price consistency across brokers (< 0.1% difference)

### Timestamp Validation
- Data must be recent (< 5 seconds old)
- Timestamp must be valid

### Volume Validation
- Volume must be >= 0
- Volume consistency checks

## Broker Priority

### Primary Brokers
- Used for normal operations
- Lower latency expected
- Higher reliability

### Backup Brokers
- Used when primary fails
- Automatic failover
- Data comparison

## Monitoring

### Logging
- All data fetches logged
- Failures logged with details
- Latency tracked

### Metrics
- Success rate per broker
- Average latency
- Data freshness

## Best Practices

1. **Multiple Brokers**: Always configure multiple brokers
2. **Regular Updates**: Keep broker credentials updated
3. **Monitor Logs**: Check logs for failures
4. **Validate Data**: Always validate received data
5. **Compare Sources**: Compare data across brokers periodically
