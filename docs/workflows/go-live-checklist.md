# Workflow: Go-Live Checklist

## Overview
Complete checklist before deploying Chetak to live trading with real money. Every item must be verified.

## Prerequisites
- All strategies backtested and paper-traded
- Broker accounts set up with API access
- Production infrastructure provisioned
- Monitoring dashboards configured

---

## Phase 1: Infrastructure Verification

### Database
- [ ] TimescaleDB running with sufficient disk space (> 50GB free)
- [x] `init.sql` schema applied and all tables present (verified via 9 Alembic migrations: 001-009)
- [ ] Hypertable compression policies active
- [ ] Retention policies configured (30-day tick, indefinite candles)
- [ ] Database backups automated (daily pg_dump or WAL archiving)
- [x] Connection pool limits set (asyncpg pool with statement caching, command timeout, idle lifetime -- see `core/database.py`)
- [x] Schema constraints enforced: CHECK constraints on orders/strategies/fills/trades, composite indexes, `updated_at` triggers
- [x] Audit log immutability trigger active (`005_audit_log_immutable.py`)

### Redis
- [ ] Redis running with persistence (`appendonly yes`)
- [ ] `maxmemory` set with `allkeys-lru` eviction policy
- [ ] DB allocation verified (0-5, no collisions)
- [ ] Memory usage < 70% of allocated

### Kafka
- [ ] All topics created with correct partitions and retention
- [ ] Consumer groups registered and consuming
- [ ] Dead letter queue (`market-data.dlq`) monitored
- [ ] Disk space sufficient for retention periods

### Network
- [ ] All services can reach each other via Docker network
- [ ] External API endpoints accessible (broker APIs)
- [ ] Firewall rules: only frontend (80/443), backend API (8000), Grafana (3000) exposed
- [ ] SSL/TLS configured for external-facing endpoints

## Phase 2: Security Verification

### Authentication
- [ ] JWT secret key is unique, random, and > 32 characters
- [ ] Refresh token rotation enabled
- [ ] Token expiry: access=15min, refresh=7days
- [ ] CSRF protection active on all state-changing endpoints
- [ ] Rate limiting on auth endpoints (5 per minute)

### Secrets
- [ ] All API keys in environment variables (not in code/compose files)
- [ ] `.env` file excluded from git (`.gitignore`)
- [ ] Broker API credentials encrypted at rest in database
- [ ] No secrets in container logs

### Access Control
- [x] Admin vs trader role separation enforced (`require_roles()` dependency in API endpoints)
- [x] Trading PIN required for order submission (`verify_trading_pin` dependency)
- [ ] IP whitelist enabled (if applicable)
- [x] Audit log recording all sensitive operations (append-only, tamper-resistant via DB trigger)

## Phase 3: Trading Logic Verification

### Strategies
- [ ] Each live strategy backtested with > 1 year of data
- [ ] Walk-forward validation passed (out-of-sample Sharpe > 1.0)
- [ ] Paper traded for > 10 sessions with expected behavior
- [ ] Parameter sensitivity analysis shows robustness
- [ ] Position sizing configured per strategy

### Risk Management
- [ ] Daily loss limit set (absolute ₹ amount)
- [ ] Max drawdown percentage configured
- [ ] Max total exposure limit configured
- [ ] Per-symbol concentration limit set
- [ ] Kill switch tested: triggers correctly, flattens all positions
- [ ] Kill switch recovery tested: manual re-enable works

### Order Execution
- [ ] Broker execution adapter tested with real (small) orders
- [x] Order lifecycle transitions verified (place -> fill -> reconcile) -- 50 integration tests + 15 unit tests
- [x] Cancellation flow works correctly -- tested in `test_trading_endpoints.py`
- [ ] Bracket/cover orders decompose into correct legs
- [ ] EOD square-off fires at 15:15 IST
- [x] Idempotency key deduplication prevents duplicate orders (`oms/gateway.py`)
- [x] Fill tracking uses atomic transactions with row-level locking (`oms/fill_tracker.py`)

### Reconciliation
- [ ] Reconciliation worker running every 5 minutes
- [ ] Mismatch detection and alerting verified
- [ ] Manual reconciliation endpoint tested

## Phase 4: Monitoring & Alerting

### Dashboards (5 pre-built in `monitoring/grafana/dashboards/`)
- [ ] **Chetak Overview** (10 panels) -- service health, system metrics
- [ ] **Order Flow** (12 panels) -- submission/fill/rejection rates, latency
- [ ] **Strategy & Risk** (13 panels) -- signal rates, risk checks, PnL
- [ ] **Feed Pipeline** (11 panels) -- tick throughput, gRPC latency, drops
- [ ] **Workers & Simulation** (12 panels) -- Celery tasks, ML training, compliance

### Alerts
- [ ] Kill switch activation -> Telegram notification
- [ ] Service down -> Telegram + email notification
- [ ] Daily loss limit approaching (80%) -> warning alert
- [ ] Broker API errors > threshold -> alert
- [ ] Order rejection rate > 10% -> alert
- [ ] Database connection pool exhaustion -> alert
- [ ] Redis memory > 80% -> alert
- [ ] Kafka consumer lag > 1000 messages -> alert

### Logging
- [ ] All services logging in JSON format
- [ ] Log levels appropriate (INFO for production, not DEBUG)
- [ ] No sensitive data in logs
- [ ] Log rotation configured (max 1GB per service)

## Phase 5: Operational Readiness

### Documentation
- [x] `docs/TECHNICAL_SPEC.md` up to date (authoritative module reference)
- [x] `docs/TECHNICAL_SPEC.md` covers all modules and endpoints (authoritative reference)
- [x] Troubleshooting runbook accessible (`docs/workflows/troubleshoot-order.md`)
- [ ] Emergency contacts documented
- [x] `docs/design/IMPLEMENTATION_STATUS.md` updated
- [x] `CHANGELOG.md` documents all hardening changes
- [x] Test commands documented in `CLAUDE.md` (Test Count Baseline table)

### Communication
- [ ] Telegram bot configured and tested
- [ ] Email SMTP configured (for critical alerts)
- [ ] Team notified of go-live date

### Rollback Plan
- [ ] Database snapshot taken before go-live
- [ ] Previous Docker images tagged and available
- [ ] Kill switch accessible to multiple team members
- [ ] Broker portal access available for manual intervention
- [ ] Documented procedure to revert to paper trading mode

## Phase 6: Day 1 Live Trading

### Pre-Market (Before 9:00 AM IST)
1. [ ] All Docker containers running and healthy
2. [ ] Database connections active
3. [ ] Redis populated with latest symbol data
4. [ ] Kafka topics ready (check consumer groups)
5. [ ] Broker authentication completed (tokens refreshed)
6. [ ] Strategy engine started with active strategies
7. [ ] Feed processor connected to broker WebSocket
8. [ ] Frontend accessible and showing live data
9. [ ] Kill switch in ready state (not triggered)
10. [ ] Monitoring dashboards open on second screen

### Market Hours (9:15 AM - 3:30 PM IST)
11. [ ] First tick received and displayed on dashboard
12. [ ] Monitor first strategy signal and order submission
13. [ ] Verify first order appears in broker terminal
14. [ ] Confirm fill tracking working (order status updates)
15. [ ] Check P&L updates in real-time on dashboard
16. [ ] Monitor risk dashboard every 30 minutes
17. [ ] Note any unexpected behavior for post-market review

### Post-Market (After 3:30 PM IST)
18. [ ] All intraday positions squared off (verify in broker)
19. [ ] EOD reconciliation completed
20. [ ] Daily P&L report generated
21. [ ] Review any order rejections or mismatches
22. [ ] Document any issues found during the session
23. [ ] Backup day's data

---

## Emergency Procedures

### Immediate Stop
```bash
# Kill switch via API
curl -X POST http://localhost:8000/api/v1/trading/kill-switch \
  -H "Authorization: Bearer $TOKEN"

# Or stop strategy engine container
docker stop chetak-brain
```

### Switch to Paper Mode
```bash
# Update execution mode
docker exec chetak-forge python -c "
# Set all strategies to paper mode
UPDATE strategies SET execution_mode = 'paper' WHERE is_active = true;
"
```

### Full Shutdown
```bash
cd infrastructure/docker
docker compose down
```

---

## Sign-Off

| Role | Name | Date | Signature |
|------|------|------|-----------|
| Developer | | | |
| Risk Manager | | | |
| Operations | | | |
