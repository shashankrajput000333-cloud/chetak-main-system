# Monitoring & Performance Dashboard Documentation

## Overview

The system includes comprehensive monitoring, performance tracking, and real-time dashboards for:
- Order execution latency tracking
- Network monitoring
- Broker API version management
- Real-time terminal/logging
- Performance metrics

## Features

### 1. Real-Time Performance Monitoring

#### Order Execution Metrics
- **Fill Latency**: Time from order placement to fill (milliseconds)
- **Execution Latency**: Total execution time including network
- **Slippage Tracking**: Price difference between expected and filled
- **Success Rate**: Percentage of successful vs failed orders

#### Metrics Tracked
```python
{
    "order_id": "12345",
    "broker": "zerodha",
    "instrument": "NSE:NIFTY 50",
    "fill_latency_ms": 45.2,
    "execution_latency_ms": 48.5,
    "slippage": 0.05,
    "status": "FILLED"
}
```

### 2. Network Monitoring

#### Broker Connection Health
- **Average Latency**: Mean response time to broker API
- **Min/Max Latency**: Best and worst case scenarios
- **Packet Loss**: Percentage of failed requests
- **Jitter**: Variation in latency
- **Connection Quality**: Excellent/Good/Fair/Poor
- **Uptime**: Percentage of successful health checks

#### Network Stats Example
```python
{
    "broker": "zerodha",
    "avg_latency_ms": 35.5,
    "min_latency_ms": 28.2,
    "max_latency_ms": 125.3,
    "packet_loss_percent": 0.5,
    "jitter_ms": 12.3,
    "connection_quality": "excellent",
    "uptime_percent": 99.8
}
```

### 3. Broker Version Management

#### Easy API Updates
The system supports multiple API versions per broker and easy switching:

```python
# Get available versions
GET /api/v1/brokers/zerodha/versions

# Update to new version
POST /api/v1/brokers/zerodha/update-version
{
    "new_version": "zerodha_v5",
    "config": {...}
}
```

#### Version Registry
- Automatic version detection
- Package version checking
- Changelog tracking
- Seamless version switching

### 4. Real-Time Terminal/Logging

#### WebSocket Endpoints

**Terminal Stream** (`/ws/terminal`):
- Real-time logs
- Order execution updates
- System events
- Performance metrics

**Metrics Stream** (`/ws/metrics`):
- System statistics
- Broker latencies
- Order throughput
- Connection status

#### Log Levels
- DEBUG: Detailed debugging information
- INFO: General information
- WARNING: Warning messages
- ERROR: Error conditions
- CRITICAL: Critical failures

### 5. Performance Dashboard API

#### Endpoints

**System Metrics**
```
GET /api/v1/monitoring/metrics/system
```
Returns:
- Orders per minute
- Average execution latency
- Success rate
- Active positions
- Broker latencies

**Order Metrics**
```
GET /api/v1/monitoring/metrics/orders?limit=100
```
Returns recent order execution details

**Broker Metrics**
```
GET /api/v1/monitoring/metrics/brokers
```
Returns network stats and connection quality for all brokers

**Logs**
```
GET /api/v1/monitoring/logs?limit=100&level=INFO
```
Returns recent system logs

## Usage Examples

### Python Client

```python
import asyncio
from app.core.monitoring import monitor

# Log order placement
monitor.log_order_placed(
    order_id="12345",
    broker="zerodha",
    instrument="NSE:NIFTY 50",
    side="BUY",
    quantity=50,
    order_type="MARKET"
)

# Log order fill
monitor.log_order_filled(
    order_id="12345",
    filled_price=19500.5,
    network_latency_ms=35.2
)

# Get system stats
stats = monitor.get_system_stats()
print(f"Avg Latency: {stats['avg_execution_latency_ms']}ms")
```

### WebSocket Client (JavaScript)

```javascript
// Terminal stream
const terminalWs = new WebSocket('ws://localhost:8000/api/v1/monitoring/ws/terminal');

terminalWs.onmessage = (event) => {
    const data = JSON.parse(event.data);
    
    switch(data.type) {
        case 'new_logs':
            console.log('New logs:', data.data);
            break;
        case 'new_orders':
            console.log('New orders:', data.data);
            break;
        case 'system_stats':
            updateDashboard(data.data);
            break;
    }
};

// Metrics stream
const metricsWs = new WebSocket('ws://localhost:8000/api/v1/monitoring/ws/metrics');

metricsWs.onmessage = (event) => {
    const metrics = JSON.parse(event.data);
    updateCharts(metrics.data);
};
```

## Prometheus Integration

All metrics are exposed via Prometheus:

- `orders_total`: Total orders by broker, status, side
- `order_execution_latency_seconds`: Order execution latency histogram
- `order_fill_time_seconds`: Time to fill orders
- `network_latency_seconds`: Network latency to brokers
- `active_positions`: Number of active positions
- `system_throughput_seconds`: System throughput

Access Prometheus metrics at: `/metrics`

## Dashboard Features

### Real-Time Metrics
- Order execution speed (milliseconds)
- Fill rate and success percentage
- Network latency per broker
- System throughput

### Visualizations
- Latency charts (line graphs)
- Order status pie charts
- Network quality indicators
- Performance trends

### Alerts
- High latency warnings (>100ms)
- Failed order alerts
- Network connectivity issues
- Broker API errors

## Best Practices

1. **Monitor Continuously**: Keep network monitoring active
2. **Set Alerts**: Configure thresholds for latency and failures
3. **Track Trends**: Monitor metrics over time for patterns
4. **Version Management**: Keep broker APIs updated
5. **Log Analysis**: Review logs regularly for issues

## Configuration

### Monitoring Settings

```python
# app/core/config.py
MONITORING_ENABLED = True
METRICS_RETENTION_HOURS = 24
LOG_RETENTION_HOURS = 48
NETWORK_CHECK_INTERVAL_SECONDS = 10
```

### Network Monitoring

```python
# Start network monitoring
from app.core.network_monitor import network_monitor

# Start continuous monitoring (every 10 seconds)
asyncio.create_task(network_monitor.start_monitoring(interval_seconds=10))
```

## Troubleshooting

### High Latency
- Check network connectivity
- Verify broker API status
- Review system load
- Check for rate limiting

### Missing Metrics
- Ensure monitoring is enabled
- Check Prometheus endpoint
- Verify WebSocket connections
- Review log levels

### Version Update Issues
- Verify new version exists
- Check broker configuration
- Review changelog
- Test in paper trading first
