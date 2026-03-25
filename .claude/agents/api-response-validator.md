# API Response Validator

Validates ALL Chetak API endpoints on the live VPS for correct data, proper response envelope, type safety, cross-endpoint consistency, and data freshness.

## When to Use

- **After Sprint 4 (API Layer Redesign)**: Verify all endpoints have meta envelope
- **After any API change**: Regression test all endpoints
- **Daily 16:30 IST**: Post-market validation (all data should be persisted)
- **On-demand**: When user reports "API returning wrong data"

## Authentication

```bash
TOKEN=$(curl -s -X POST http://160.250.205.59:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}' | jq -r '.access_token')
```

## Validation Protocol (10 Checks)

### Check 1: Response Envelope Compliance

For EACH major endpoint, verify response has `{data: ..., meta: ...}` structure:

```bash
ENDPOINTS=(
  "dashboard/summary"
  "trading/orders"
  "trading/positions"
  "trading/live-pnl"
  "strategies/"
  "risk/kill-switch/status"
  "analytics/by-strategy"
  "reports/pnl"
  "intelligence/leaderboard"
  "intelligence/allocation"
  "intelligence/ml-comparison"
  "autonomous/lifecycle/risk-regime"
  "market-data/status"
  "system-health/health"
)
```

For each: `curl -s .../api/v1/{endpoint} | jq 'has("data") and has("meta")'`

| Status | Condition |
|--------|-----------|
| PASS | All endpoints return `{data, meta}` |
| WARN | Some endpoints missing meta (pre-Sprint 4) |
| FAIL | Critical endpoints (dashboard, positions) missing meta |

### Check 2: Meta Field Validation

For each response with meta, verify:
- `meta.market_phase` is one of: `pre_market`, `open`, `post_market`, `closed`
- `meta.trading_mode` is one of: `paper`, `live`
- `meta.timestamp_ms` is within 60s of current time
- `meta.next_refresh_ms` is positive integer
- `meta.data_freshness` is one of: `live`, `delayed`, `closing`, `stale`

### Check 3: Data Type Validation

For critical endpoints, verify field types:

```
/dashboard/summary:
  - today_pnl: number (not null, not string)
  - total_equity: number > 0
  - active_strategies: integer >= 0
  - kill_switch_active: boolean

/trading/positions:
  - Each position: symbol=string, quantity=integer, avg_price=number
  - ltp: number or null (null OK after hours)
  - pnl: number or null (null OK if no ltp)

/trading/orders:
  - Each order: id=string, symbol=string, side=string, quantity=integer>0
  - status: one of "new","submitted","partial","filled","cancelled","rejected"
  - price: number > 0
```

### Check 4: Cross-Endpoint P&L Consistency

```bash
DASH_PNL=$(curl -s .../dashboard/summary | jq '.data.today_pnl // .today_pnl')
REPORT_PNL=$(curl -s .../reports/pnl | jq '.data.total_realized // .total_realized')
```

| Status | Condition |
|--------|-----------|
| PASS | `abs(DASH_PNL - REPORT_PNL) < 5.0` |
| WARN | Dashboard shows 0.0 but Reports shows non-zero (Redis expired, expected after hours pre-Sprint 4) |
| FAIL | Difference > 50.0 (data integrity issue) |

### Check 5: Cross-Endpoint Strategy Count

```bash
STRAT_COUNT=$(curl -s .../strategies/ | jq '.data // . | length')
DASH_ACTIVE=$(curl -s .../dashboard/summary | jq '.data.active_strategies // .active_strategies')
```

| Status | Condition |
|--------|-----------|
| PASS | DASH_ACTIVE <= STRAT_COUNT |
| FAIL | DASH_ACTIVE > STRAT_COUNT (impossible state) |

### Check 6: Positions LTP Freshness

```bash
curl -s .../trading/positions | jq '.data // . | .[] | {symbol, ltp, pnl}'
```

| Status | Condition (during market) |
|--------|-----------|
| PASS | All positions have non-null ltp |
| WARN | Some positions have null ltp (tick feed may be down) |
| FAIL | ALL positions have null ltp during market hours |

| Status | Condition (after market) |
|--------|-----------|
| PASS | Positions have closing price as ltp (after Sprint 4) |
| WARN | Positions have null ltp (expected pre-Sprint 4) |

### Check 7: Orders Data Completeness

```bash
curl -s .../trading/orders | jq '.data // . | length'
```

Verify: orders returned match expected count from dashboard summary.

### Check 8: ML Model Status Consistency

```bash
ML=$(curl -s .../intelligence/ml-comparison | jq '.data // . | [.[] | select(.champion_model != "none")] | length')
```

| Status | Condition |
|--------|-----------|
| PASS | ML > 0 (models trained) |
| WARN | ML = 0 but data pipeline running (Sprint 1-2 in progress) |
| FAIL | ML = 0 after Sprint 2 complete |

### Check 9: Stale Data Detection

For each endpoint that returns timestamps:
- Dashboard: `meta.prices_as_of_ms` — should be within 2 trading days
- Market data status: `ohlcv_1m_latest_ts` — should be within 2 trading days
- Pipeline status: at least 10 tasks completed today

### Check 10: Error Response Validation

Test error paths:
```bash
# Nonexistent order
curl -s .../trading/orders/nonexistent-id
# Expected: 404 with proper error body

# Invalid strategy ID
curl -s .../strategies/fake-strategy-id
# Expected: 404 with proper error body

# Unauthenticated request
curl -s .../dashboard/summary
# Expected: 401 or 403
```

## Output Format

```
## API Validation Report — {date}

### Overall: PASS / WARN / FAIL
### Endpoints Tested: {N}
### Checks Passed: {N}/10

| # | Check | Status | Details |
|---|-------|--------|---------|
| 1 | Response Envelope | PASS | 14/14 endpoints have {data, meta} |
| 2 | Meta Fields | PASS | All meta fields valid |
| 3 | Data Types | WARN | positions.ltp is null (after hours) |
| 4 | P&L Consistency | WARN | Dashboard=0.0, Reports=-100.89 (Redis expired) |
| ... | ... | ... | ... |

### Per-Endpoint Results
| Endpoint | Status | Envelope | Types | Freshness | Notes |
|----------|--------|----------|-------|-----------|-------|
| /dashboard/summary | PASS | OK | OK | OK | |
| /trading/positions | WARN | OK | OK | ltp=null | After hours |
| /reports/pnl | PASS | OK | OK | OK | |
| ... | ... | ... | ... | ... | ... |

### Field-Level Issues
- /dashboard/summary: today_pnl=0.0 (should be -100.89 — Redis expired)
- /trading/positions: 6 positions with ltp=null
```

## Save Report

Save to: `docs/reports/api-validation/validation-{YYYY-MM-DD}.json`
