> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Monitoring & Performance Dashboard Documentation

## Overview

The system includes comprehensive monitoring, performance tracking, and real-time dashboards using:
- **Prometheus** - Metrics collection and storage
- **Grafana** - Visualization and dashboards
- **Loki** - Log aggregation
- **Promtail** - Log shipping
- **OpenTelemetry** - Distributed tracing

## Infrastructure

### Monitoring Stack
- **Prometheus**: Port 9090 - Metrics storage and querying
- **Grafana**: Port 3001 - Dashboards and visualization
- **Loki**: Port 3100 - Log aggregation
- **AlertManager**: Port 9094 - Alert routing and notifications
- **Promtail**: Ships logs to Loki

### Service Endpoints
All services expose:
- `GET /health` - Liveness check
- `GET /ready` - Readiness check
- `GET /metrics` - Prometheus metrics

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

### 3. Distributed Tracing

OpenTelemetry tracing is implemented in:
- **Location**: `services/backend/src/core/tracing.py`
- **Trace Propagation**: Across all microservices
- **Span Types**: HTTP requests, database queries, broker calls
- **Trace ID**: Propagated through all service calls

### 4. Real-Time Logging

#### Log Aggregation
- **Promtail**: Collects logs from all services
- **Loki**: Stores and indexes logs
- **Grafana**: Log viewer and search

#### Log Levels
- DEBUG: Detailed debugging information
- INFO: General information
- WARNING: Warning messages
- ERROR: Error conditions
- CRITICAL: Critical failures

### 5. Prometheus Metrics

All metrics are exposed via Prometheus at `/metrics` endpoint:

#### Order Metrics
- `orders_total{broker, status, side}`: Total orders by broker, status, side
- `order_execution_latency_seconds`: Order execution latency histogram
- `order_fill_time_seconds`: Time to fill orders
- `order_slippage`: Order slippage histogram

#### Network Metrics
- `network_latency_seconds{broker}`: Network latency to brokers
- `broker_connection_status{broker}`: Broker connection status (1=up, 0=down)
- `broker_uptime_percent{broker}`: Broker uptime percentage

#### System Metrics
- `active_positions`: Number of active positions
- `system_throughput_seconds`: System throughput
- `websocket_connections`: Active WebSocket connections
- `celery_task_queue_length{queue}`: Celery queue depth

#### QCLAW v2.0 Metrics (Event Sourcing + SEBI)
- `events_published_total{topic, event_type}`: Total events published to Kafka
- `event_publish_latency_seconds{topic}`: Event publish latency histogram
- `projection_lag_seconds{projection}`: CQRS projection consumer lag
- `projection_events_processed_total{projection}`: Events processed by projections
- `sebi_otr_ratio{algo_id}`: Current Order-to-Trade ratio per algorithm
- `sebi_otr_violations_total{algo_id}`: OTR threshold violations count
- `algo_id_coverage_percent`: Percentage of orders with valid `algo_id`

#### Application Metrics
- `http_requests_total{method, endpoint, status}`: HTTP request count
- `http_request_duration_seconds{method, endpoint}`: HTTP request duration
- `database_query_duration_seconds{operation}`: Database query duration

## Configuration

### Monitoring Settings

Configuration is located in `services/backend/src/core/config.py`:

```python
# Monitoring Configuration
PROMETHEUS_ENABLED = True
METRICS_RETENTION_HOURS = 24
LOG_RETENTION_HOURS = 48
NETWORK_CHECK_INTERVAL_SECONDS = 10
TRACING_ENABLED = True
TRACING_SAMPLE_RATE = 0.1  # 10% sampling
```

### OpenTelemetry Setup

Tracing configuration in `services/backend/src/core/tracing.py`:
- OTLP exporter for trace data
- Jaeger-compatible format
- Automatic instrumentation for FastAPI, asyncpg, Redis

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

## Usage Examples

### Python Client

```python
from prometheus_client import Counter, Histogram

# Define metrics
order_counter = Counter(
    'orders_total',
    'Total orders',
    ['broker', 'status', 'side']
)

execution_latency = Histogram(
    'order_execution_latency_seconds',
    'Order execution latency',
    ['broker']
)

# Record metrics
order_counter.labels(broker='zerodha', status='FILLED', side='BUY').inc()
execution_latency.labels(broker='zerodha').observe(0.045)
```

### Querying Prometheus

```promql
# Average execution latency per broker
avg(rate(order_execution_latency_seconds_sum[5m])) by (broker)

# Order success rate
sum(rate(orders_total{status="FILLED"}[5m]))
/
sum(rate(orders_total[5m]))

# 95th percentile latency
histogram_quantile(0.95, order_execution_latency_seconds_bucket)
```

### Grafana Dashboards

Access Grafana at `http://localhost:3001`:
1. **System Overview**: High-level metrics
2. **Order Execution**: Order latency, success rates
3. **Broker Performance**: Network latency, uptime
4. **Application Performance**: HTTP requests, database queries
5. **Logs**: Centralized log viewer

## Alert Configuration

### AlertManager Configuration

Alerts are configured in Prometheus rules:

```yaml
groups:
  - name: trading_alerts
    rules:
      - alert: HighOrderLatency
        expr: histogram_quantile(0.95, order_execution_latency_seconds_bucket) > 0.1
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High order execution latency"

      - alert: BrokerConnectionDown
        expr: broker_connection_status == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "Broker {{ $labels.broker }} connection down"

      - alert: HighCeleryQueueDepth
        expr: celery_task_queue_length > 100
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High Celery queue depth in {{ $labels.queue }}"
```

## Best Practices

1. **Monitor Continuously**: Keep network monitoring active
2. **Set Alerts**: Configure thresholds for latency and failures
3. **Track Trends**: Monitor metrics over time for patterns
4. **Review Logs**: Regularly review logs for issues
5. **Dashboard Review**: Check dashboards daily
6. **Alert Tuning**: Adjust alert thresholds to reduce noise

## Troubleshooting

### High Latency
- Check network connectivity
- Verify broker API status
- Review system load
- Check for rate limiting
- Review Prometheus graphs for patterns

### Missing Metrics
- Ensure monitoring is enabled
- Check Prometheus endpoint (`/metrics`)
- Verify Prometheus scrape config
- Review service logs

### Logs Not Appearing
- Check Promtail is running
- Verify Loki connection
- Review log file paths in Promtail config
- Check Grafana data source configuration

### Alerts Not Firing
- Verify AlertManager is running
- Check Prometheus alert rules
- Review AlertManager configuration
- Test alert routing

## Architecture

```
Services → Prometheus (/metrics endpoint) → Grafana Dashboards
Services → Promtail → Loki → Grafana Log Viewer
Services → OpenTelemetry → Jaeger → Trace Viewer
AlertManager → Notifications (Email, Slack, Telegram)
```

## Performance Targets

- **Metrics Collection**: < 1ms overhead
- **Prometheus Scrape**: Every 15 seconds
- **Alert Evaluation**: Every 1 minute
- **Dashboard Refresh**: Real-time (auto-refresh)
- **Log Ingestion**: < 100ms delay

## Future Enhancements

- ⏳ Custom Grafana dashboards per strategy
- ⏳ ML-based anomaly detection
- ⏳ Automated alert correlation
- ⏳ Long-term metrics retention (AWS Timestream)
- ⏳ Advanced tracing with Jaeger UI
