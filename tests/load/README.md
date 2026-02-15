# Chetak Trading Platform - Load Testing

Load testing infrastructure using Locust and k6 for comprehensive performance testing.

## Quick Start

### Prerequisites

```bash
# Install Python dependencies
cd tests/load
pip install -r requirements.txt
```

### Running Locust Tests

#### Web UI Mode (Development)

```bash
# Start with default settings
locust -f locustfile.py --host=http://localhost:8000

# Open http://localhost:8089 in browser
```

#### Headless Mode (CI/CD)

```bash
# Smoke test: 10 users, 30 seconds
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 10 -r 2 -t 30s

# Load test: 100 users, 5 minutes
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 100 -r 10 -t 5m

# Stress test: 500 users, 10 minutes
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 500 -r 50 -t 10m
```

#### Running Specific User Types

```bash
# API users only
locust -f locustfile.py ApiUser --host=http://localhost:8000 --headless -u 50 -r 5 -t 2m

# OMS users only (high-frequency orders)
locust -f locustfile.py OMSUser --host=http://localhost:8000 --headless -u 20 -r 5 -t 2m

# WebSocket users only
locust -f locustfile.py WebSocketUser --host=http://localhost:8000 --headless -u 100 -r 10 -t 5m
```

## User Types

### ApiUser (weight: 3)

Simulates typical HTTP API usage:
- Authentication (login, token refresh)
- Strategy listing and retrieval
- Broker status checks
- Orchestrator status polling
- Read-only trading operations (list orders/positions)

**Think time:** 1-3 seconds between requests

### WebSocketUser (weight: 2)

Simulates WebSocket connections:
- Connection establishment
- Symbol subscriptions
- Heartbeat/ping-pong
- Message receiving

**Think time:** 0.5-2 seconds between operations

### OMSUser (weight: 1)

Simulates high-frequency trading:
- Rapid order placement
- Order cancellation
- Position queries
- Burst order operations

**Think time:** 0.1-0.5 seconds (intentionally fast)

## Test Scenarios

### Smoke Test

Quick validation that the system is working:

```bash
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 10 -r 2 -t 30s
```

**Expected:** All requests should succeed, response times < 500ms

### Load Test

Normal expected load:

```bash
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 100 -r 10 -t 5m --csv=results/load
```

**Expected:**
- 99th percentile < 1 second
- Error rate < 0.1%
- CPU < 80%, Memory < 80%

### Stress Test

Find breaking point:

```bash
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 500 -r 50 -t 10m --csv=results/stress
```

**Observe:** At what load does the system start degrading?

### Spike Test

Sudden traffic spike:

```bash
# Start with 50 users, then spike to 300
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 300 -r 100 -t 2m
```

### Endurance Test

Long-running stability test:

```bash
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 50 -r 5 -t 1h --csv=results/endurance
```

**Observe:** Memory leaks, connection exhaustion, gradual degradation

## Performance Targets

| Metric | Target |
|--------|--------|
| API Response Time (p50) | < 100ms |
| API Response Time (p95) | < 500ms |
| API Response Time (p99) | < 1000ms |
| WebSocket Latency | < 50ms |
| Order Throughput | > 1000 orders/sec |
| Error Rate | < 0.1% |
| WebSocket Connections | > 1000 concurrent |

## Output and Reports

### CSV Reports

```bash
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 100 -r 10 -t 5m \
    --csv=results/$(date +%Y%m%d_%H%M%S)
```

Generates:
- `*_stats.csv` - Request statistics
- `*_stats_history.csv` - Time-series data
- `*_failures.csv` - Failure details
- `*_exceptions.csv` - Exception traces

### HTML Report

```bash
locust -f locustfile.py --host=http://localhost:8000 \
    --headless -u 100 -r 10 -t 5m \
    --html=results/report.html
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `LOCUST_HOST` | `http://localhost:8000` | Base URL for API |
| `LOCUST_USERS` | 10 | Number of users |
| `LOCUST_SPAWN_RATE` | 2 | Users spawned per second |

## CI Integration

```yaml
# GitHub Actions example
load-test:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4
    - name: Start services
      run: docker-compose up -d
    - name: Run load tests
      run: |
        pip install -r tests/load/requirements.txt
        locust -f tests/load/locustfile.py \
          --host=http://localhost:8000 \
          --headless -u 50 -r 5 -t 2m \
          --csv=results/ci \
          --exit-code-on-error 1
    - name: Upload results
      uses: actions/upload-artifact@v4
      with:
        name: load-test-results
        path: results/
```

## Troubleshooting

### Connection Refused

Ensure the backend is running:
```bash
curl http://localhost:8000/health
```

### Authentication Failures

Check credentials in user files or set environment variables.

### High Error Rates

1. Check backend logs: `docker-compose logs backend`
2. Monitor resources: `docker stats`
3. Review database connections

### Memory Issues

For large tests, increase Locust worker memory:
```bash
locust -f locustfile.py --master --expect-workers=4
locust -f locustfile.py --worker --master-host=localhost
```
