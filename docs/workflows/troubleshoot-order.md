# Workflow: Troubleshoot a Failed/Stuck Order

## Overview
Diagnostic guide for investigating orders that failed, got stuck, or show unexpected behavior.

## Prerequisites
- Access to Chetak backend API and database
- Grafana dashboards for metrics
- Familiarity with order lifecycle states

---

## Step 1: Identify the Order

```bash
# Get order details by ID
curl http://localhost:8000/api/v1/trading/orders/{order_id} \
  -H "Authorization: Bearer $TOKEN"
```

Or query the database:
```sql
SELECT o.*, sl.old_status, sl.new_status, sl.reason, sl.created_at as transition_time
FROM orders o
LEFT JOIN order_state_log sl ON o.id = sl.order_id
WHERE o.client_order_id = 'your-order-id'
ORDER BY sl.created_at;
```

## Step 2: Determine the Failure Point

### Order State Diagnostic Matrix

| Current State | Expected Next State | Problem Category |
|---------------|-------------------|------------------|
| `PENDING_NEW` | `VALIDATED` | Risk validation failure |
| `VALIDATED` | `SUBMITTED` | Broker submission failure |
| `SUBMITTED` | `OPEN` | Broker acknowledgment timeout |
| `OPEN` | `FILLED` / `PARTIALLY_FILLED` | Execution issue |
| `OPEN` (stuck for hours) | `CANCELLED` / `FILLED` | Reconciliation gap |
| No record found | `PENDING_NEW` | Order never reached OMS |

## Step 3: Diagnose by Category

### Category A: Risk Validation Failure

**Symptoms**: Order stuck at `PENDING_NEW` or immediately `REJECTED`.

```sql
-- Check rejection reason
SELECT reason FROM order_state_log
WHERE order_id = {id} AND new_status = 'REJECTED';
```

**Common causes**:
| Rejection Reason | Fix |
|------------------|-----|
| `duplicate_order` | Wait 2 seconds between identical orders |
| `max_order_value_exceeded` | Reduce quantity or check value limit |
| `price_deviation_too_high` | Price >5% from LTP; verify price data |
| `daily_loss_limit_reached` | Kill switch activated; review P&L |
| `position_concentration` | >30% portfolio in one symbol |

**Debug**:
```bash
# Check current risk limits
curl http://localhost:8000/api/v1/trading/risk-status \
  -H "Authorization: Bearer $TOKEN"
```

### Category B: Broker Submission Failure

**Symptoms**: Order `VALIDATED` but never `SUBMITTED`.

**Check**:
1. Is the broker session active?
```sql
SELECT broker_name, is_active, access_token_expiry
FROM broker_sessions
WHERE user_id = {user_id} AND broker_name = '{broker}';
```

2. Broker API errors in logs:
```bash
docker logs chetak-backend 2>&1 | grep "order_id={id}"
```

**Common causes**:
| Error | Fix |
|-------|-----|
| `TokenExpired` | Re-authenticate with broker |
| `InsufficientMargin` | Check available margin in broker account |
| `InvalidSymbol` | Symbol delisted or wrong exchange segment |
| `MarketClosed` | Order submitted outside trading hours |
| `RateLimit` | Too many API calls; broker throttling |

### Category C: Broker Acknowledgment Timeout

**Symptoms**: Order `SUBMITTED` but never moves to `OPEN`.

**Check**:
```sql
-- How long has it been submitted?
SELECT created_at, EXTRACT(EPOCH FROM (NOW() - created_at)) as seconds_waiting
FROM order_state_log
WHERE order_id = {id} AND new_status = 'SUBMITTED';
```

If > 30 seconds, check:
1. Broker API status page for outages.
2. Network connectivity from container to broker API.
3. Kafka consumer lag (orders may be queued).

**Recovery**:
```bash
# Force status refresh from broker
curl -X POST http://localhost:8000/api/v1/trading/orders/{order_id}/refresh \
  -H "Authorization: Bearer $TOKEN"
```

### Category D: Execution Issue (Order Open but Not Filling)

**Symptoms**: `OPEN` order not filling during market hours.

**Check**:
1. Is it a LIMIT order far from market price?
```sql
SELECT order_type, price, side FROM orders WHERE id = {id};
-- Compare with current LTP
```

2. Check order book depth (via broker API).
3. Verify circuit limits haven't been hit.

### Category E: Reconciliation Gap

**Symptoms**: Local DB shows different status than broker.

```bash
# Trigger manual reconciliation
curl -X POST http://localhost:8000/api/v1/admin/reconcile \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"order_ids": ["{order_id}"]}'
```

```sql
-- Check reconciliation log
SELECT * FROM reconciliation_log
WHERE order_id = {id}
ORDER BY created_at DESC LIMIT 5;
```

## Step 4: Check Infrastructure Health

```bash
# Service health (standard health endpoints)
curl http://localhost:8000/health     # Backend
curl http://localhost:8002/health     # Strategy Engine
curl http://localhost:8003/health     # Simulation

# Backend readiness probe (lightweight, Kubernetes/LB compatible)
curl http://localhost:8000/healthz

# Database connection pool stats (active, idle, size, free, min/max)
curl http://localhost:8000/api/v1/debug/pool-stats \
  -H "Authorization: Bearer $TOKEN"
# Returns: { "size": 10, "free": 8, "used": 2, "min": 5, "max": 20 }

# Redis connectivity
docker exec chetak-redis redis-cli ping

# Kafka consumer groups
docker exec chetak-kafka kafka-consumer-groups.sh \
  --bootstrap-server localhost:9092 --list

# Database connections (raw PostgreSQL view)
docker exec chetak-timescaledb psql -U chetak -c "SELECT count(*) FROM pg_stat_activity;"
```

**Pool Stats Interpretation:**
| Metric | Healthy Range | Action if Unhealthy |
|--------|-------------|---------------------|
| `free` | > 20% of `size` | Increase `max` pool size or investigate connection leaks |
| `used` | < 80% of `size` | Normal under load; if sustained, scale pool |
| `size` == `max` | Transient OK | If persistent, increase `BACKEND_DB_POOL_MAX` env var |

## Step 5: Check Metrics & Logs

### Grafana Dashboards:
- **OMS Overview**: Order submission rate, rejection rate, fill rate.
- **Broker Health**: API latency, error rate by broker.
- **Risk Dashboard**: Current exposure, daily P&L, kill switch status.

### Log Search:
```bash
# Backend OMS logs
docker logs chetak-backend 2>&1 | grep -E "(ERROR|order_id={id})" | tail -20

# Strategy Engine logs
docker logs chetak-strategy-engine 2>&1 | grep -E "(ERROR|signal)" | tail -20

# Worker reconciliation logs
docker logs chetak-worker 2>&1 | grep "reconcil" | tail -10
```

## Step 6: Resolve

| Issue | Resolution |
|-------|-----------|
| Risk rejection | Adjust risk limits or fix order parameters |
| Broker auth expired | Re-login via frontend broker page |
| Broker API error | Retry after fixing the parameter |
| Stuck/orphan order | Cancel via broker portal directly, reconcile |
| Kill switch active | Review P&L, re-enable via admin endpoint |
| Infrastructure issue | Restart affected service, check resource limits |

## Step 7: Prevent Recurrence

- [ ] Add specific error code to monitoring alerts
- [ ] Update risk check if a new edge case was found
- [ ] Document the failure mode in this runbook
- [ ] Consider adding integration test for the failure scenario

---

## Quick Reference: Emergency Actions

```bash
# Kill switch -- stop all trading immediately
curl -X POST http://localhost:8000/api/v1/trading/kill-switch \
  -H "Authorization: Bearer $TOKEN"

# Cancel all open orders
curl -X POST http://localhost:8000/api/v1/trading/cancel-all \
  -H "Authorization: Bearer $TOKEN"

# Force reconciliation
curl -X POST http://localhost:8000/api/v1/admin/reconcile-all \
  -H "Authorization: Bearer $TOKEN"
```
