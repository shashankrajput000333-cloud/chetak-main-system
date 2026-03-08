> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Messaging System (Celery + Redis)

## Overview

The system uses **Celery + Redis** for async task processing, providing **10-100x performance improvement** over synchronous processing.

## Why Messaging System?

### Performance Benefits
- **10-100x faster API responses** - API returns immediately, work happens in background
- **Parallel processing** - Multiple workers process tasks simultaneously
- **Better throughput** - Handle more requests without blocking
- **No timeouts** - Long-running tasks don't block API

### Scalability Benefits
- **Horizontal scaling** - Add more workers as needed
- **Load distribution** - Tasks distributed across workers
- **Resource optimization** - Separate workers for different task types
- **Auto-scaling** - Scale workers based on queue depth

### Reliability Benefits
- **Task persistence** - Tasks survive crashes
- **Automatic retries** - Failed tasks retry automatically
- **Dead letter queue** - Failed tasks don't block system
- **Fault isolation** - Worker failures don't affect API

## Architecture

```
Client → API → Redis Queue → Immediate Response (5-10ms)
                    ↓
              Celery Worker → Broker API → Update Database → WebSocket Notification
```

## Implementation

### Celery Application

**Location**: `services/worker/src/celery_app.py`

**Configuration:**
- Broker: Redis DB 0 (`redis://redis:6379/0`)
- Backend: Redis DB 0 (`redis://redis:6379/0`)
- Serializer: JSON
- Timezone: Asia/Kolkata
- Task acks: Late (for reliability)

## Task Queues

Tasks are routed to specialized queues:

| Queue | Purpose | Priority | Workers |
|-------|---------|----------|---------|
| `orders` | Order execution, reconciliation | High | Dedicated |
| `data` | Market data, OHLCV aggregation | High | Parallel |
| `ml` | Model training, predictions | Medium | GPU workers |
| `notifications` | Telegram, email alerts | Low | Shared |
| `maintenance` | Cleanup, compression | Low | Shared |

## Celery Beat Schedule

Scheduled tasks from `services/worker/src/celery_app.py`:

### High-Frequency Tasks
- **reconcile-orders-5m**: Order reconciliation every 5 minutes (queue: `orders`)
- **aggregate-ohlcv-1m**: OHLCV 1m aggregation every minute (queue: `data`)
- **aggregate-ohlcv-5m**: OHLCV 5m aggregation every 5 minutes (queue: `data`)
- **sync-positions-5m**: Position sync with broker every 5 minutes (queue: `orders`)
- **health-check-2m**: Health checks every 2 minutes (queue: `maintenance`)

### Daily Tasks
- **eod-settlement-daily**: EOD settlement at 15:35 IST (queue: `orders`)
- **eod-summary-report**: EOD summary report at 15:45 IST (queue: `notifications`)
- **trigger-compression-daily**: TimescaleDB compression at 16:00 IST (queue: `maintenance`)
- **auto-gap-backfill-daily**: Auto gap detection/fill at 16:00 IST (queue: `data`)
- **download-historical-daily**: Download historical data at 16:30 IST (queue: `data`)
- **detect-data-gaps-daily**: Gap detection at 17:00 IST (queue: `data`)
- **cleanup-old-data-daily**: Old data cleanup at 03:00 IST (queue: `data`)

### Weekly Tasks
- **retention-cleanup-weekly**: Retention cleanup Sunday 02:00 IST (queue: `maintenance`)
- **apply-corp-actions-weekly**: Corporate actions Sunday 04:00 IST (queue: `data`)

## Task Routing

Task routing is configured in `celery_app.py`:

```python
task_routes = {
    "worker.reconcile_orders": {"queue": "orders"},
    "worker.eod_settlement": {"queue": "orders"},
    "worker.sync_positions": {"queue": "orders"},

    "worker.aggregate_ohlcv": {"queue": "data"},
    "worker.cleanup_old_data": {"queue": "data"},
    "worker.download_historical_data": {"queue": "data"},
    "worker.detect_data_gaps": {"queue": "data"},
    "worker.apply_corporate_actions": {"queue": "data"},
    "worker.run_walk_forward": {"queue": "data"},

    "worker.train_model": {"queue": "ml"},

    "worker.trigger_compression": {"queue": "maintenance"},
    "worker.retention_cleanup": {"queue": "maintenance"},
    "worker.health_check": {"queue": "maintenance"},

    "worker.send_telegram": {"queue": "notifications"},
    "worker.send_email": {"queue": "notifications"},
    "worker.alert_risk_breach": {"queue": "notifications"},
    "worker.notify_fill": {"queue": "notifications"},
    "worker.notify_signal": {"queue": "notifications"},
    "worker.send_eod_summary": {"queue": "notifications"},
}
```

## Usage Examples

### Order Execution

**Before (Synchronous)**:
```python
@router.post("/orders")
async def create_order(...):
    # Blocks until broker responds (200-500ms)
    result = await broker.place_order(...)
    return result
```

**After (Async with Celery)**:
```python
@router.post("/orders")
async def create_order(...):
    # Create order record
    order = await create_order_record(...)

    # Queue execution (returns immediately)
    execute_order_task.delay(order.id, "zerodha")

    return {"order_id": order.id, "status": "PENDING"}  # 5-10ms
```

### Backtesting

**Before (Synchronous)**:
```python
@router.post("/backtest/run")
async def run_backtest(...):
    # Blocks API for minutes
    result = await engine.run_backtest(...)
    return result
```

**After (Async with Celery)**:
```python
@router.post("/backtest/run")
async def run_backtest(...):
    # Create backtest record
    backtest_id = str(uuid.uuid4())

    # Queue execution
    run_backtest_task.delay(backtest_id, config)

    return {"backtest_id": backtest_id, "status": "RUNNING"}  # Immediate
```

### Model Training

```python
# Queue ML training task
from tasks.ml_tasks import train_model

task = train_model.delay(
    strategy_id="momentum_v1",
    training_data=data,
    hyperparams=params
)

# Returns immediately, training happens in background on GPU worker
return {"task_id": task.id, "status": "QUEUED"}
```

## Setup

### Docker Compose
```bash
docker-compose up -d
# Starts: Redis, Celery worker, Celery beat, Flower
```

### Manual Setup
```bash
# Start Redis
redis-server

# Start Celery worker (all queues)
cd services/worker
celery -A src.celery_app worker --loglevel=info --concurrency=4

# Start Celery worker (specific queue)
celery -A src.celery_app worker --loglevel=info -Q orders

# Start Celery beat (scheduled tasks)
celery -A src.celery_app beat --loglevel=info

# Start Flower (monitoring UI)
celery -A src.celery_app flower --port=5555
```

## Monitoring

### Flower UI
Access at `http://localhost:5555`:
- View active tasks
- Monitor workers
- Track task history
- View task details
- Queue depth monitoring
- Task success/failure rates

### Task Status
```python
from tasks.order_tasks import execute_order_task

# Queue task
task = execute_order_task.delay(order_id, "zerodha")

# Check status
task.status  # PENDING, STARTED, SUCCESS, FAILURE
task.result  # Task result (when completed)
task.traceback  # Error traceback (if failed)
```

### Prometheus Metrics
Workers expose metrics on port 9100:
- `celery_task_queue_length{queue}`: Queue depth
- `celery_task_total{queue, status}`: Task counts
- `celery_task_duration_seconds{queue}`: Task duration
- `celery_worker_active_tasks`: Active tasks per worker

## Performance Improvements

| Operation | Before | After | Improvement |
|-----------|--------|-------|-------------|
| Order Placement | 200-500ms | 5-10ms | 20-50x faster |
| Backtesting | Blocks API | Immediate | No timeouts |
| Report Generation | Blocks API | Immediate | No blocking |
| Model Training | Impossible | Background | Enables ML |
| Max Concurrent Requests | ~100 | 1000+ | 10x capacity |

## Scaling

### Add More Workers
```bash
# Start additional worker for high-priority queue
celery -A src.celery_app worker --loglevel=info --concurrency=8 -Q orders

# Start worker for ML queue (with GPU)
celery -A src.celery_app worker --loglevel=info --concurrency=2 -Q ml

# Start worker for data processing
celery -A src.celery_app worker --loglevel=info --concurrency=4 -Q data
```

### Auto-Scaling
For production, use:
- **AWS ECS** - Auto-scale workers based on queue depth
- **Kubernetes** - Horizontal pod autoscaling (HPA)
- **Docker Swarm** - Service scaling

### Queue Depth Monitoring
```python
from celery import current_app

# Get queue depth
queue_length = current_app.control.inspect().active_scheduled()

# Scale workers if queue depth > threshold
if queue_length['orders'] > 100:
    scale_workers('orders', target=8)
```

## Best Practices

1. **Idempotent Tasks** - Tasks should be safe to retry
2. **Error Handling** - Proper exception handling in tasks
3. **Task Timeouts** - Set appropriate timeouts
4. **Monitoring** - Monitor queue depth and worker health
5. **Retry Logic** - Configure retry with exponential backoff
6. **Task Routing** - Use queues to prioritize critical tasks
7. **Worker Specialization** - Dedicate workers to specific queues

## Error Handling

### Retry Configuration
```python
@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def execute_order_task(self, order_id: str, broker: str):
    try:
        # Execute order
        pass
    except BrokerConnectionError as exc:
        # Retry on connection errors
        raise self.retry(exc=exc, countdown=60)
    except OrderRejectedError:
        # Don't retry on rejection
        raise
```

## Troubleshooting

### Workers Not Processing Tasks
1. Check Redis connection: `redis-cli -h redis ping`
2. Verify worker is running: `celery -A src.celery_app status`
3. Check queue name matches task routing
4. Review worker logs: `docker logs worker`

### Tasks Failing
1. Check task logs in Flower UI
2. Review error messages and tracebacks
3. Verify dependencies (database, Redis, brokers)
4. Check task timeout settings

### High Queue Depth
1. Add more workers for specific queue
2. Optimize task processing (reduce I/O, improve algorithms)
3. Check for stuck tasks: `celery -A src.celery_app inspect active`
4. Review task performance in Flower

### Redis Memory Issues
1. Check Redis memory usage: `redis-cli info memory`
2. Configure Redis maxmemory: `maxmemory 2gb`
3. Set eviction policy: `maxmemory-policy allkeys-lru`
4. Use separate Redis instances for broker and backend

## Redis DB Allocation

| DB | Purpose |
|----|---------|
| 0 | Celery broker and backend |
| 1 | Feed/Ticks |
| 2 | Sessions/Engine |
| 3 | Cache/Sim |
| 4 | ML |
| 5 | OMS |

**Note**: Celery uses DB 0 for both broker and backend.

---

**The messaging system is essential for production-ready trading systems!**
