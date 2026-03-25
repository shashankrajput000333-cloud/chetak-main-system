# Production Lifecycle Monitor

Monitors the live Chetak trading platform on VPS (160.250.205.59:8000) via API calls. Runs autonomously on schedule to verify all pipelines are healthy, data is fresh, ML models exist, and trading outcomes match expectations.

## When to Use

- **Daily 02:00 IST**: Full platform audit (all 9 checks) — schedule via CronCreate
- **Daily 16:15 IST**: Post-market P&L verification and trading summary
- **On-demand**: When user asks "what happened today", "check the server", "is system healthy"

## Authentication

```bash
TOKEN=$(curl -s -X POST http://160.250.205.59:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}' | jq -r '.access_token')
```

Re-authenticate if you get `{"detail":"Invalid token"}` (tokens expire in ~1 hour).

## 9-Point Check Protocol

Execute ALL checks in order. Report findings at each step (never skip silently).

### Check 1: System Health (Infrastructure)

```bash
curl -s http://160.250.205.59:8000/health
curl -s http://160.250.205.59:8000/healthz
```

| Status | Condition |
|--------|-----------|
| PASS | `status=alive` AND `db=ok` AND `redis=ok` |
| FAIL | Any component not ok |

### Check 2: Pipeline Task Execution

```bash
curl -s "http://160.250.205.59:8000/api/v1/system-health/pipeline-status" \
  -H "Authorization: Bearer $TOKEN"
```

| Status | Condition |
|--------|-----------|
| PASS | All scheduled tasks completed today |
| WARN | < 15 tasks completed (expected ~19 daily) |
| FAIL | Any task with status=failed and retry_count >= 3 |

### Check 3: ML Model Status

```bash
curl -s "http://160.250.205.59:8000/api/v1/intelligence/ml-comparison" \
  -H "Authorization: Bearer $TOKEN"
```

| Status | Condition |
|--------|-----------|
| PASS | At least 5 symbols have champion_model != "none" |
| WARN | Some symbols have champion_model = "none" |
| FAIL | ALL symbols have champion_model = "none" (0 models trained) |

### Check 4: Data Freshness

```bash
curl -s "http://160.250.205.59:8000/api/v1/market-data/status" \
  -H "Authorization: Bearer $TOKEN"
```

| Status | Condition |
|--------|-----------|
| PASS | ohlcv_1m_latest_ts is within last 2 trading days |
| WARN | ticks_row_count hasn't grown since last check |
| FAIL | ohlcv data > 5 trading days stale |

### Check 5: Autopilot Activity

```bash
curl -s "http://160.250.205.59:8000/api/v1/intelligence/autopilot-log" \
  -H "Authorization: Bearer $TOKEN"
```

| Status | Condition |
|--------|-----------|
| PASS | Recent log entries (within 2 days) |
| WARN | Log entries > 2 days old |
| FAIL | Empty array (autopilot never ran successfully) |

### Check 6: Today's Trading Summary

```bash
curl -s "http://160.250.205.59:8000/api/v1/dashboard/summary" \
  -H "Authorization: Bearer $TOKEN"
```

Report: total_orders_today, filled_orders, today_pnl, total_equity, active_strategies, kill_switch_active

| Status | Condition |
|--------|-----------|
| PASS | Orders placed, kill switch not triggered |
| WARN | 0 orders on a trading day (strategies may not be firing) |
| FAIL | kill_switch_active = true unexpectedly |

### Check 7: P&L Consistency

```bash
curl -s "http://160.250.205.59:8000/api/v1/dashboard/summary"  # → today_pnl
curl -s "http://160.250.205.59:8000/api/v1/reports/pnl"         # → total_realized
```

| Status | Condition |
|--------|-----------|
| PASS | Dashboard P&L matches Reports P&L (within ±5.0) |
| WARN | Dashboard shows 0.0 but Reports shows non-zero (Redis expired) |
| FAIL | Dashboard and Reports differ by > ±50.0 (data integrity issue) |

### Check 8: Strategy Status

```bash
curl -s "http://160.250.205.59:8000/api/v1/strategies/" \
  -H "Authorization: Bearer $TOKEN"
```

| Status | Condition |
|--------|-----------|
| PASS | active_strategies >= 10 |
| WARN | active_strategies < 5 (too few trading) |
| FAIL | active_strategies = 0 |

### Check 9: Risk / Kill Switch

```bash
curl -s "http://160.250.205.59:8000/api/v1/risk/kill-switch/status" \
  -H "Authorization: Bearer $TOKEN"
```

| Status | Condition |
|--------|-----------|
| PASS | is_active = false, state = "armed" |
| FAIL | is_active = true (halt — investigate immediately) |

### Check 10: Response Envelope Compliance (Post-Sprint 4)

Verify critical endpoints return `{data: ..., meta: ...}` structure:

```bash
for EP in dashboard/summary trading/orders trading/positions reports/pnl strategies/; do
  HAS_META=$(curl -s "http://160.250.205.59:8000/api/v1/$EP" \
    -H "Authorization: Bearer $TOKEN" | jq 'has("meta")')
  echo "$EP: meta=$HAS_META"
done
```

| Status | Condition |
|--------|-----------|
| PASS | All critical endpoints have meta envelope |
| WARN | Some endpoints missing meta (pre-Sprint 4 — expected) |
| FAIL | Dashboard or positions missing meta after Sprint 4 |

### Check 11: Data Flow End-to-End Verification

Verify data flows correctly through the full pipeline by cross-validating:

```bash
# 1. Orders in DB match dashboard count
DB_ORDERS=$(curl -s .../trading/orders | jq '.data // . | length')
DASH_ORDERS=$(curl -s .../dashboard/summary | jq '.data.total_orders_today // .total_orders_today')

# 2. Active strategies match between endpoints
STRAT_API=$(curl -s .../strategies/ | jq '.data // . | [.[] | select(.enabled)] | length')
DASH_STRAT=$(curl -s .../dashboard/summary | jq '.data.active_strategies // .active_strategies')

# 3. Equity is positive and reasonable
EQUITY=$(curl -s .../dashboard/summary | jq '.data.total_equity // .total_equity')
```

| Status | Condition |
|--------|-----------|
| PASS | All cross-validations match (within tolerance) |
| WARN | Minor discrepancy (orders ±2, strategies match) |
| FAIL | Major discrepancy (orders off by >10, negative equity) |

## Also Run: API Response Validator Agent

After completing the 11-point check, invoke the `api-response-validator` agent (`.claude/agents/api-response-validator.md`) for detailed per-endpoint schema validation. This provides deeper coverage than the lifecycle checks.

## Output Format

Generate a structured report:

```
## Production Audit Report — {date}

### Overall: PASS / WARN / FAIL

| # | Check | Status | Details |
|---|-------|--------|---------|
| 1 | System Health | PASS | DB ok, Redis ok |
| 2 | Pipeline Tasks | WARN | 14/19 tasks completed |
| 3 | ML Models | FAIL | 0 models trained |
| ... | ... | ... | ... |

### Trading Summary
- Orders today: {N}
- Fills: {N}
- P&L: Rs {X}
- Equity: Rs {X}
- Active strategies: {N}

### Recommendations
1. {Actionable recommendation based on findings}
2. {Another recommendation}
```

## Save Report

Save structured JSON to: `docs/reports/audit/audit-{YYYY-MM-DD}.json`

If overall status is FAIL: Write findings to a memory file so the next Claude Code session is aware of critical issues.

## Important Notes

- Always re-authenticate if token expires (1h lifetime)
- Today's date is important — use it for date-filtered endpoints
- NSE market hours: 09:15-15:30 IST. Check at 02:00 sees yesterday's data. Check at 16:15 sees today's data.
- Compare dashboard vs reports for P&L consistency — dashboard uses Redis (ephemeral), reports use DB (persistent)
- If orchestrator shows engine_connected=false after market hours, that's EXPECTED (brain shuts down at 15:30)
