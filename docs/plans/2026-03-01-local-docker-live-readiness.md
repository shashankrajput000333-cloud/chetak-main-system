# Local Docker Live Trading Readiness — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make Chetak operationally ready for forward-testing on local Docker — verify full stack, add monitoring gaps, create operational tooling, then provide a daily runbook for paper-mode forward testing.

**Architecture:** Operational hardening across scripts, monitoring, and Docker config. No core service code changes — the M3 hardening plan already wired all runtime features. This plan adds the operational shell around the runtime.

**Tech Stack:** Bash scripts, Grafana JSON (v10.3), Docker Compose profiles, PromQL queries against 136 existing Prometheus metrics

---

## Pre-Flight: Verify Current State

Before starting, confirm the stack boots clean:

```bash
# Build images + boot + verify (7-stage pipeline)
bash scripts/docker-verify.sh --password admin123

# Expected: All 7 stages PASS
# If not: fix blockers before proceeding
```

No code changes. Move on to Task 1.

---

## Task 1: Forward-Test Grafana Dashboard Enhancements

**Files:**
- Modify: `monitoring/grafana/provisioning/dashboards/json/chetak-paper-trading.json`

**Context:** The existing paper-trading dashboard has 25 panels covering system health, tick pipeline, orders, P&L, and errors. For multi-day forward testing, we need a few additional panels: cumulative PnL trend over time, broker connection health, OTR compliance ratio, and ML drift status. These use metrics that already exist but aren't charted.

### Step 1: Read the existing dashboard

Read: `monitoring/grafana/provisioning/dashboards/json/chetak-paper-trading.json`
Purpose: Understand the current panel IDs, grid positions, and structure to add panels without conflicts.

### Step 2: Add new panels to the dashboard

Add these panels to the JSON. Insert a new row section **"Forward Test Monitor"** after the existing "Drops & Errors" row. Use panel IDs starting from 200 to avoid conflicts with existing IDs (1-100 range).

**New Row: "Forward Test Monitor"** — gridPos y after last existing panel.

**Panel 200: Broker Connection Status** (stat, 4 wide)
```json
{
  "datasource": { "type": "prometheus", "uid": "Prometheus" },
  "fieldConfig": {
    "defaults": {
      "mappings": [
        { "options": { "0": { "color": "red", "text": "DOWN" }, "1": { "color": "green", "text": "UP" } }, "type": "value" }
      ],
      "thresholds": { "mode": "absolute", "steps": [{ "color": "red", "value": null }, { "color": "green", "value": 1 }] }
    }
  },
  "gridPos": { "h": 4, "w": 4, "x": 0, "y": 41 },
  "id": 200,
  "options": { "colorMode": "background", "graphMode": "none", "justifyMode": "center", "reduceOptions": { "calcs": ["lastNotNull"] }, "textMode": "auto" },
  "targets": [{ "expr": "feed_broker_connected{broker=\"fyers\"}", "legendFormat": "Fyers", "refId": "A" }],
  "title": "Fyers Connected",
  "type": "stat"
}
```

**Panel 201: OTR Compliance Ratio** (timeseries, 8 wide)
```json
{
  "datasource": { "type": "prometheus", "uid": "Prometheus" },
  "fieldConfig": { "defaults": { "unit": "short", "thresholds": { "mode": "absolute", "steps": [{ "color": "green", "value": null }, { "color": "yellow", "value": 40 }, { "color": "red", "value": 50 }] } } },
  "gridPos": { "h": 6, "w": 8, "x": 4, "y": 41 },
  "id": 201,
  "targets": [{ "expr": "chetak_compliance_otr_ratio", "legendFormat": "{{algo_id}}", "refId": "A" }],
  "title": "OTR Ratio by Algo (SEBI < 50)",
  "type": "timeseries"
}
```

**Panel 202: ML Feature Drift (PSI)** (timeseries, 8 wide)
```json
{
  "datasource": { "type": "prometheus", "uid": "Prometheus" },
  "fieldConfig": { "defaults": { "unit": "short", "thresholds": { "mode": "absolute", "steps": [{ "color": "green", "value": null }, { "color": "yellow", "value": 0.1 }, { "color": "red", "value": 0.25 }] } } },
  "gridPos": { "h": 6, "w": 8, "x": 12, "y": 41 },
  "id": 202,
  "targets": [{ "expr": "engine_ml_feature_drift_psi", "legendFormat": "{{feature}}", "refId": "A" }],
  "title": "ML Feature Drift (PSI)",
  "type": "timeseries"
}
```

**Panel 203: Daily Orders Summary** (stat, 4 wide)
```json
{
  "datasource": { "type": "prometheus", "uid": "Prometheus" },
  "fieldConfig": { "defaults": { "unit": "short" } },
  "gridPos": { "h": 4, "w": 4, "x": 20, "y": 41 },
  "id": 203,
  "options": { "colorMode": "value", "graphMode": "area", "reduceOptions": { "calcs": ["lastNotNull"] } },
  "targets": [{ "expr": "oms_daily_orders_count", "legendFormat": "Orders", "refId": "A" }],
  "title": "Today's Orders",
  "type": "stat"
}
```

**Panel 204: Fill Quality Score** (timeseries, 12 wide)
```json
{
  "datasource": { "type": "prometheus", "uid": "Prometheus" },
  "fieldConfig": { "defaults": { "unit": "short", "min": 0, "max": 100 } },
  "gridPos": { "h": 6, "w": 12, "x": 0, "y": 47 },
  "id": 204,
  "targets": [{ "expr": "oms_fill_quality_score", "legendFormat": "{{broker}} / {{symbol}}", "refId": "A" }],
  "title": "Fill Quality Score (0-100)",
  "type": "timeseries"
}
```

**Panel 205: Cumulative Signals vs Orders vs Fills** (timeseries, 12 wide)
```json
{
  "datasource": { "type": "prometheus", "uid": "Prometheus" },
  "fieldConfig": { "defaults": { "unit": "short" } },
  "gridPos": { "h": 6, "w": 12, "x": 12, "y": 47 },
  "id": 205,
  "targets": [
    { "expr": "sum(engine_signals_generated_total)", "legendFormat": "Signals (cumulative)", "refId": "A" },
    { "expr": "sum(engine_orders_published_total)", "legendFormat": "Orders (cumulative)", "refId": "B" },
    { "expr": "sum(engine_fills_received_total)", "legendFormat": "Fills (cumulative)", "refId": "C" }
  ],
  "title": "Signal → Order → Fill Pipeline (Cumulative)",
  "type": "timeseries"
}
```

### Step 3: Verify dashboard loads

Run:
```bash
# Restart Grafana to pick up changes
docker compose -f infrastructure/docker/docker-compose.yml restart mirror
# Wait for healthy
sleep 10
curl -s http://localhost:3001/api/health | python -c "import sys,json; d=json.load(sys.stdin); print(d.get('database','?'))"
```
Expected: `ok`

### Step 4: Commit

```bash
git add monitoring/grafana/provisioning/dashboards/json/chetak-paper-trading.json
git commit -m "feat(monitoring): add forward-test panels to paper-trading dashboard

Add 6 panels: Fyers connection, OTR compliance ratio, ML drift PSI,
daily orders count, fill quality score, signal→order→fill pipeline.
All use existing Prometheus metrics — no code changes needed.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 2: Pre-Live Readiness Check Script

**Files:**
- Create: `scripts/pre-live-check.sh`

**Context:** Before starting a forward-test session (or going live), the operator needs an automated checklist: are all containers healthy? Is Fyers connected? Are strategies loaded? Is the kill switch off? Is the daily loss limit configured? This script answers all those questions in 10 seconds.

### Step 1: Write the script

```bash
#!/usr/bin/env bash
# ===========================================================================
# Chetak Pre-Live Readiness Check
# ===========================================================================
# Verifies all subsystems are ready for forward-testing or live trading.
# Run after `docker compose up -d` and `bootstrap.sh`.
#
# Usage:
#   bash scripts/pre-live-check.sh
#
# Exits 0 if all checks pass, 1 if any critical check fails.
# ===========================================================================
set -euo pipefail

PASS=0
FAIL=0
WARN=0

pass() { echo "  ✓ $1"; ((PASS++)); }
fail() { echo "  ✗ $1"; ((FAIL++)); }
warn() { echo "  ! $1"; ((WARN++)); }

echo "=== Chetak Pre-Live Readiness Check ==="
echo ""

# ── 1. Container Health ──────────────────────────────────────────────
echo "1. Container Health"

CORE_CONTAINERS=(chetak-vault chetak-pulse chetak-herald chetak-forge chetak-brain chetak-scout chetak-rider chetak-visor)
for c in "${CORE_CONTAINERS[@]}"; do
  health=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}running{{end}}' "$c" 2>/dev/null || echo "missing")
  running=$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null || echo "false")
  if [[ "$health" == "healthy" || ("$health" == "running" && "$running" == "true") ]]; then
    pass "$c ($health)"
  else
    fail "$c ($health)"
  fi
done

# Optional containers (warn if missing, not fail)
OPTIONAL_CONTAINERS=(chetak-guru chetak-scribe chetak-sentinel chetak-arena)
for c in "${OPTIONAL_CONTAINERS[@]}"; do
  running=$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null || echo "false")
  if [[ "$running" == "true" ]]; then
    pass "$c (running)"
  else
    warn "$c (not running — optional)"
  fi
done
echo ""

# ── 2. Service Health Endpoints ──────────────────────────────────────
echo "2. Service Health Endpoints"

check_endpoint() {
  local name=$1 url=$2
  status=$(curl -s -o /dev/null -w "%{http_code}" "$url" 2>/dev/null || echo "000")
  if [[ "$status" == "200" ]]; then
    pass "$name → HTTP $status"
  else
    fail "$name → HTTP $status"
  fi
}

check_endpoint "Forge /health"  "http://localhost:8000/health"
check_endpoint "Brain /health"  "http://localhost:8002/health"
check_endpoint "Scout /health"  "http://localhost:8001/health"
check_endpoint "Visor (nginx)"  "http://localhost:3000"
echo ""

# ── 3. Engine Status ────────────────────────────────────────────────
echo "3. Engine Status"

ENGINE_STATUS=$(curl -s "http://localhost:8002/status" 2>/dev/null || echo "{}")

active=$(echo "$ENGINE_STATUS" | python -c "import sys,json; d=json.load(sys.stdin); print(d.get('active_strategies',0))" 2>/dev/null || echo "0")
if [[ "$active" -gt 0 ]]; then
  pass "Active strategies: $active"
else
  warn "Active strategies: 0 (strategies not loaded yet — may need market hours)"
fi

kill_switch=$(echo "$ENGINE_STATUS" | python -c "import sys,json; d=json.load(sys.stdin); print(d.get('kill_switch','unknown'))" 2>/dev/null || echo "unknown")
if [[ "$kill_switch" == "inactive" || "$kill_switch" == "false" ]]; then
  pass "Kill switch: inactive"
elif [[ "$kill_switch" == "active" || "$kill_switch" == "true" ]]; then
  fail "Kill switch: ACTIVE — engine is halted!"
else
  warn "Kill switch: $kill_switch (could not determine)"
fi
echo ""

# ── 4. Feed Processor Status ────────────────────────────────────────
echo "4. Feed Processor Status"

FEED_STATUS=$(curl -s "http://localhost:8001/status" 2>/dev/null || echo "{}")

broker_connected=$(echo "$FEED_STATUS" | python -c "
import sys,json
d=json.load(sys.stdin)
brokers = d.get('brokers', {})
connected = [b for b,v in brokers.items() if v.get('connected', False)]
print(','.join(connected) if connected else 'none')
" 2>/dev/null || echo "unknown")

if [[ "$broker_connected" != "none" && "$broker_connected" != "unknown" ]]; then
  pass "Broker connected: $broker_connected"
else
  warn "No broker connected (check .env credentials + market hours)"
fi
echo ""

# ── 5. Redis Keys ───────────────────────────────────────────────────
echo "5. Redis Health Keys"

check_redis_key() {
  local name=$1 db=$2 key=$3
  val=$(docker exec chetak-pulse redis-cli -n "$db" GET "$key" 2>/dev/null || echo "")
  if [[ -n "$val" && "$val" != "(nil)" ]]; then
    pass "$name = $val"
  else
    warn "$name = (not set — may populate during market hours)"
  fi
}

check_redis_key "OMS Heartbeat"    5 "oms:heartbeat"
check_redis_key "Engine Daily PnL" 2 "engine:daily_pnl"

# Check Fyers token in IdentityService
fyers_token=$(docker exec chetak-pulse redis-cli -n 2 GET "identity:session:fyers" 2>/dev/null || echo "")
if [[ -n "$fyers_token" && "$fyers_token" != "(nil)" ]]; then
  pass "Fyers token cached in Redis"
else
  warn "Fyers token not in Redis (auto-login may not have run yet)"
fi
echo ""

# ── 6. Database Sanity ──────────────────────────────────────────────
echo "6. Database"

strat_count=$(docker exec chetak-vault psql -U chetak -d trading_db -t -c "SELECT count(*) FROM strategies WHERE is_active = TRUE;" 2>/dev/null | tr -d ' ')
if [[ "$strat_count" -gt 0 ]]; then
  pass "Active strategies in DB: $strat_count"
else
  fail "No active strategies in DB (run bootstrap.sh)"
fi

instrument_count=$(docker exec chetak-vault psql -U chetak -d trading_db -t -c "SELECT count(*) FROM instruments;" 2>/dev/null | tr -d ' ')
if [[ "$instrument_count" -gt 0 ]]; then
  pass "Instruments in DB: $instrument_count"
else
  fail "No instruments in DB (run bootstrap.sh)"
fi
echo ""

# ── 7. Paper Mode Check ────────────────────────────────────────────
echo "7. Paper Mode"

paper_mode=$(docker exec chetak-brain printenv ENGINE_PAPER_MODE 2>/dev/null || echo "unknown")
if [[ "$paper_mode" == "true" ]]; then
  pass "ENGINE_PAPER_MODE=true (safe for forward testing)"
elif [[ "$paper_mode" == "false" ]]; then
  warn "ENGINE_PAPER_MODE=false — LIVE MODE: real orders will be sent to broker!"
else
  warn "Could not determine ENGINE_PAPER_MODE ($paper_mode)"
fi

loss_limit=$(docker exec chetak-brain printenv ENGINE_DAILY_LOSS_LIMIT 2>/dev/null || echo "unknown")
if [[ "$loss_limit" != "unknown" && "$loss_limit" -gt 0 ]] 2>/dev/null; then
  pass "Daily loss limit: ₹$loss_limit"
else
  warn "Daily loss limit: $loss_limit (verify ENGINE_DAILY_LOSS_LIMIT)"
fi
echo ""

# ── Summary ─────────────────────────────────────────────────────────
echo "=== Summary ==="
echo "  Passed:   $PASS"
echo "  Warnings: $WARN"
echo "  Failed:   $FAIL"
echo ""

if [[ $FAIL -gt 0 ]]; then
  echo "RESULT: NOT READY — fix $FAIL failed checks before proceeding"
  exit 1
else
  if [[ $WARN -gt 0 ]]; then
    echo "RESULT: READY (with $WARN warnings — review above)"
  else
    echo "RESULT: ALL CLEAR — ready for forward testing"
  fi
  exit 0
fi
```

### Step 2: Make executable and test

Run:
```bash
chmod +x scripts/pre-live-check.sh
bash scripts/pre-live-check.sh
```
Expected: Pass/warn/fail summary with actionable messages.

### Step 3: Commit

```bash
git add scripts/pre-live-check.sh
git commit -m "feat(scripts): add pre-live readiness check for forward testing

7-section automated checklist: container health, service endpoints,
engine status, feed processor, Redis keys, database sanity, paper
mode verification. Exits 0 if ready, 1 if critical failures.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 3: Strategy Deployment Helper Script

**Files:**
- Create: `scripts/deploy-strategy.sh`

**Context:** After backtesting a strategy in arena, the operator needs to deploy it to the live engine. Currently this requires manual SQL or API calls. This script wraps the forge API to create/update strategies with safe defaults.

### Step 1: Write the script

```bash
#!/usr/bin/env bash
# ===========================================================================
# Chetak Strategy Deployment Helper
# ===========================================================================
# Deploy a strategy to the engine via forge API.
# Creates the strategy (or updates if exists) with safe defaults.
#
# Usage:
#   bash scripts/deploy-strategy.sh --type ema_crossover --symbols "NSE:RELIANCE,NSE:TCS" --budget 50000
#   bash scripts/deploy-strategy.sh --type momentum_intraday --symbols "NSE:NIFTY50" --budget 25000 --activate
#   bash scripts/deploy-strategy.sh --list                # List current strategies
#   bash scripts/deploy-strategy.sh --enable <strategy_id>
#   bash scripts/deploy-strategy.sh --disable <strategy_id>
#
# Requires: forge running, admin user seeded (bootstrap.sh)
# ===========================================================================
set -euo pipefail

BASE_URL="${CHETAK_API_URL:-http://localhost:8000}"
PASSWORD="${CHETAK_ADMIN_PASSWORD:-admin123}"

# ── Parse arguments ──────────────────────────────────────────────────
ACTION=""
STRATEGY_TYPE=""
SYMBOLS=""
BUDGET="50000"
ACTIVATE=false
STRATEGY_ID=""
EXTRA_PARAMS="{}"

while [[ $# -gt 0 ]]; do
  case $1 in
    --type)     STRATEGY_TYPE="$2"; ACTION="create"; shift 2 ;;
    --symbols)  SYMBOLS="$2"; shift 2 ;;
    --budget)   BUDGET="$2"; shift 2 ;;
    --activate) ACTIVATE=true; shift ;;
    --list)     ACTION="list"; shift ;;
    --enable)   ACTION="enable"; STRATEGY_ID="$2"; shift 2 ;;
    --disable)  ACTION="disable"; STRATEGY_ID="$2"; shift 2 ;;
    --params)   EXTRA_PARAMS="$2"; shift 2 ;;
    --password) PASSWORD="$2"; shift 2 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

if [[ -z "$ACTION" ]]; then
  echo "Usage: deploy-strategy.sh --type <type> --symbols <sym1,sym2> [--budget N] [--activate]"
  echo "       deploy-strategy.sh --list"
  echo "       deploy-strategy.sh --enable <strategy_id>"
  echo "       deploy-strategy.sh --disable <strategy_id>"
  echo ""
  echo "Available strategy types:"
  echo "  ema_crossover, momentum_intraday, mean_reversion, vwap_reversion,"
  echo "  macd_momentum, supertrend_follow, stochastic_scalper, ml_signal,"
  echo "  bollinger_breakout, rsi_mean_reversion, multi_timeframe_trend"
  exit 0
fi

# ── Auth ─────────────────────────────────────────────────────────────
get_token() {
  local resp
  resp=$(curl -s -X POST "$BASE_URL/api/v1/auth/login" \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"admin\",\"password\":\"$PASSWORD\"}" 2>/dev/null)
  echo "$resp" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])" 2>/dev/null || echo ""
}

TOKEN=$(get_token)
if [[ -z "$TOKEN" ]]; then
  echo "ERROR: Could not authenticate. Is forge running? Run bootstrap.sh first."
  exit 1
fi
AUTH="Authorization: Bearer $TOKEN"

# ── List ─────────────────────────────────────────────────────────────
if [[ "$ACTION" == "list" ]]; then
  echo "=== Current Strategies ==="
  curl -s -H "$AUTH" "$BASE_URL/api/v1/strategies" 2>/dev/null | \
    python -c "
import sys,json
data = json.load(sys.stdin)
strategies = data if isinstance(data, list) else data.get('items', data.get('strategies', []))
if not strategies:
    print('  (none)')
else:
    for s in strategies:
        sid = s.get('strategy_id', s.get('id', '?'))
        stype = s.get('strategy_type', s.get('type', '?'))
        name = s.get('name', '?')
        active = s.get('is_active', s.get('enabled', False))
        status = 'ACTIVE' if active else 'disabled'
        print(f'  {sid:<25} {stype:<20} {name:<20} [{status}]')
" 2>/dev/null || echo "  (could not parse response)"
  exit 0
fi

# ── Enable / Disable ────────────────────────────────────────────────
if [[ "$ACTION" == "enable" ]]; then
  resp=$(curl -s -o /dev/null -w "%{http_code}" -X POST \
    -H "$AUTH" "$BASE_URL/api/v1/strategies/$STRATEGY_ID/enable" 2>/dev/null)
  if [[ "$resp" == "200" ]]; then
    echo "Strategy $STRATEGY_ID ENABLED"
  else
    echo "Failed to enable $STRATEGY_ID (HTTP $resp)"
    exit 1
  fi
  exit 0
fi

if [[ "$ACTION" == "disable" ]]; then
  resp=$(curl -s -o /dev/null -w "%{http_code}" -X POST \
    -H "$AUTH" "$BASE_URL/api/v1/strategies/$STRATEGY_ID/disable" 2>/dev/null)
  if [[ "$resp" == "200" ]]; then
    echo "Strategy $STRATEGY_ID DISABLED"
  else
    echo "Failed to disable $STRATEGY_ID (HTTP $resp)"
    exit 1
  fi
  exit 0
fi

# ── Create ───────────────────────────────────────────────────────────
if [[ "$ACTION" == "create" ]]; then
  if [[ -z "$STRATEGY_TYPE" ]]; then
    echo "ERROR: --type is required"
    exit 1
  fi
  if [[ -z "$SYMBOLS" ]]; then
    echo "ERROR: --symbols is required (comma-separated, e.g., NSE:RELIANCE,NSE:TCS)"
    exit 1
  fi

  # Generate strategy_id from type + timestamp
  TIMESTAMP=$(date +%s | tail -c 5)
  STRATEGY_ID="${STRATEGY_TYPE}-${TIMESTAMP}"

  # Convert comma-separated symbols to JSON array
  SYMBOLS_JSON=$(echo "$SYMBOLS" | python -c "
import sys
syms = sys.stdin.read().strip().split(',')
import json
print(json.dumps(syms))
" 2>/dev/null)

  # Compute safe max_position_size (risk_budget / 10)
  MAX_POS=$((BUDGET / 10))

  # Build parameters JSON
  PARAMS=$(python -c "
import json, sys
base = {
    'symbols': $SYMBOLS_JSON,
    'risk_budget': $BUDGET,
    'max_position_size': $MAX_POS
}
extra = json.loads('$EXTRA_PARAMS')
base.update(extra)
print(json.dumps(base))
" 2>/dev/null)

  ACTIVE_FLAG="false"
  if [[ "$ACTIVATE" == "true" ]]; then
    ACTIVE_FLAG="true"
  fi

  # Friendly name from type
  FRIENDLY_NAME=$(echo "$STRATEGY_TYPE" | sed 's/_/ /g' | sed 's/\b\(.\)/\u\1/g')

  PAYLOAD=$(python -c "
import json
d = {
    'strategy_id': '$STRATEGY_ID',
    'strategy_type': '$STRATEGY_TYPE',
    'name': '$FRIENDLY_NAME',
    'parameters': $PARAMS,
    'is_active': $ACTIVE_FLAG
}
print(json.dumps(d))
" 2>/dev/null)

  echo "Deploying strategy:"
  echo "  ID:     $STRATEGY_ID"
  echo "  Type:   $STRATEGY_TYPE"
  echo "  Name:   $FRIENDLY_NAME"
  echo "  Symbols: $SYMBOLS"
  echo "  Budget: ₹$BUDGET"
  echo "  MaxPos: ₹$MAX_POS"
  echo "  Active: $ACTIVATE"
  echo ""

  resp=$(curl -s -w "\n%{http_code}" -X POST \
    -H "$AUTH" -H "Content-Type: application/json" \
    -d "$PAYLOAD" \
    "$BASE_URL/api/v1/strategies" 2>/dev/null)

  http_code=$(echo "$resp" | tail -1)
  body=$(echo "$resp" | head -n -1)

  if [[ "$http_code" == "200" || "$http_code" == "201" ]]; then
    echo "SUCCESS: Strategy $STRATEGY_ID deployed"
    if [[ "$ACTIVATE" == "false" ]]; then
      echo ""
      echo "Strategy is DISABLED by default. To activate:"
      echo "  bash scripts/deploy-strategy.sh --enable $STRATEGY_ID"
    fi
  else
    echo "FAILED: HTTP $http_code"
    echo "$body"
    exit 1
  fi
fi
```

### Step 2: Make executable and test

Run:
```bash
chmod +x scripts/deploy-strategy.sh

# List current strategies
bash scripts/deploy-strategy.sh --list

# Deploy a test strategy (disabled by default)
bash scripts/deploy-strategy.sh --type ema_crossover --symbols "NSE:RELIANCE" --budget 25000
```
Expected: Strategy listed / deployed via forge API.

### Step 3: Commit

```bash
git add scripts/deploy-strategy.sh
git commit -m "feat(scripts): add strategy deployment helper for forward testing

CLI to deploy/list/enable/disable strategies via forge API. Safe
defaults: max_position_size = budget/10, is_active=false unless
--activate flag. Wraps POST/enable/disable strategy endpoints.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 4: Docker Compose Live-Trading Override

**Files:**
- Create: `infrastructure/docker/docker-compose.live.yml`

**Context:** Default docker-compose.yml has `ENGINE_PAPER_MODE: "true"`. For live trading, the operator needs to override this to `false`. Rather than editing the main file (risky — might forget to revert), we create a compose override file that the operator explicitly opts into.

### Step 1: Write the override file

```yaml
# infrastructure/docker/docker-compose.live.yml
# ===========================================================================
# Live Trading Override
# ===========================================================================
# Use this ONLY when you are ready to send real orders to the broker.
# Default docker-compose.yml uses paper mode (ENGINE_PAPER_MODE=true).
#
# Usage:
#   docker compose -f infrastructure/docker/docker-compose.yml \
#                  -f infrastructure/docker/docker-compose.live.yml up -d
#
# WARNING: This will send REAL orders with REAL money. Verify:
#   1. Broker credentials in .env are correct
#   2. Daily loss limit is set (ENGINE_DAILY_LOSS_LIMIT)
#   3. Kill switch is accessible (Telegram /kill or API)
#   4. Forward test passed for 2+ days in paper mode
# ===========================================================================

services:
  brain:
    environment:
      ENGINE_PAPER_MODE: "false"
```

### Step 2: Verify it works with dry-run

Run:
```bash
docker compose -f infrastructure/docker/docker-compose.yml \
               -f infrastructure/docker/docker-compose.live.yml config 2>/dev/null | grep -A1 ENGINE_PAPER_MODE
```
Expected: `ENGINE_PAPER_MODE: "false"`

### Step 3: Commit

```bash
git add infrastructure/docker/docker-compose.live.yml
git commit -m "feat(docker): add live-trading compose override file

docker-compose.live.yml overrides ENGINE_PAPER_MODE to false.
Operator must explicitly opt in with -f flag. Default remains
paper mode for safety.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Task 5: Forward-Test Runbook

**Files:**
- Create: `docs/plans/forward-test-runbook.md`

**Context:** Daily operational guide for running paper-mode forward tests on local Docker. Covers pre-market, market hours, and post-market verification steps.

### Step 1: Write the runbook

```markdown
# Forward-Test Daily Runbook

> Daily operational checklist for paper-mode forward testing on local Docker.
> Run through each section at the indicated IST time.

## Pre-Market (08:30 - 09:15 IST)

### 1. Start the stack (if not already running)

```bash
# Boot all containers
docker compose -f infrastructure/docker/docker-compose.yml up -d

# Wait for health (30s usually enough)
sleep 30
```

### 2. Run readiness check

```bash
bash scripts/pre-live-check.sh
```

**Expected:** All core checks pass. Warnings about Redis keys and broker connection are normal before market open — they populate during market hours.

### 3. Verify strategies

```bash
bash scripts/deploy-strategy.sh --list
```

Confirm the strategies you want to test are ACTIVE. To enable a disabled strategy:
```bash
bash scripts/deploy-strategy.sh --enable <strategy_id>
```

### 4. Check Fyers auto-login

Scout auto-logs into Fyers at startup. Verify:
```bash
docker logs chetak-scout --tail 20 2>&1 | grep -i "login\|token\|fyers"
```

**Expected:** "Fyers login successful" or "Token stored for fyers"

If login failed, check `.env` has correct `FYERS_CLIENT_ID`, `FYERS_SECRET_KEY`, `FYERS_FY_ID`, `FYERS_TOTP_KEY`, `FYERS_PIN`.

## Market Open (09:15 IST)

### 5. Verify tick flow (09:16 — 1 minute after open)

```bash
# Check scout is receiving ticks
curl -s http://localhost:8001/status | python -c "
import sys,json
d = json.load(sys.stdin)
for b,v in d.get('brokers',{}).items():
    print(f'{b}: connected={v.get(\"connected\")}, ticks={v.get(\"tick_count\",0)}')
"
```

**Expected:** `fyers: connected=True, ticks=<increasing number>`

### 6. Verify engine is evaluating

```bash
curl -s http://localhost:8002/status | python -c "
import sys,json
d = json.load(sys.stdin)
print(f'Active strategies: {d.get(\"active_strategies\",0)}')
print(f'Kill switch: {d.get(\"kill_switch\",\"?\")}}')
ks = d.get('portfolio', {})
print(f'Total PnL: {ks.get(\"total_pnl\", 0):.2f}')
"
```

**Expected:** Active strategies > 0, kill switch inactive

### 7. Open monitoring

- **Grafana:** http://localhost:3001 (admin / change-me-local or your GRAFANA_ADMIN_PASSWORD)
  - Dashboard: Chetak > Chetak Paper Trading
- **Frontend:** http://localhost:3000 (admin / your bootstrap password)
  - Pages: Dashboard, Positions, Trade Journal
- **Prometheus:** http://localhost:9090 (direct metric queries)

## During Market Hours (09:15 - 15:30 IST)

### 8. Periodic checks (every 1-2 hours)

```bash
# Quick health check
bash scripts/pre-live-check.sh

# Check for risk events
docker logs chetak-brain --since 1h 2>&1 | grep -i "risk\|halt\|kill\|breach" | tail -10

# Check Telegram (if messenger is running)
# Bot should send alerts on risk events
```

### 9. Watch for alerts

Monitor Grafana alerts panel or Telegram for:
- Kill switch activation
- Daily loss limit breach (>₹50K)
- Broker disconnection
- Tick queue backlog (>100)
- No ticks received (>60s gap)

## Post-Market (15:30 - 16:00 IST)

### 10. Verify EOD squareoff

```bash
# Check engine EOD phase completed
docker logs chetak-brain --since 30m 2>&1 | grep -i "eod\|squareoff\|post_market" | tail 10
```

**Expected:** "EOD phase completed", "squareoff published N close orders", "post_market phase completed"

### 11. Review daily performance

```bash
# Dashboard summary via API
curl -s -H "Authorization: Bearer $(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')" \
  http://localhost:8000/api/v1/dashboard/summary | python -m json.tool
```

### 12. Check data pipeline

```bash
# Verify ticks persisted to DB
docker exec chetak-vault psql -U chetak -d trading_db -c \
  "SELECT count(*), min(timestamp), max(timestamp) FROM market_data.historical_ticks WHERE timestamp >= NOW() - INTERVAL '1 day';"

# Verify OHLCV aggregation ran
docker exec chetak-vault psql -U chetak -d trading_db -c \
  "SELECT count(*) as candles_1m FROM market_data.ohlcv_1m WHERE timestamp >= NOW() - INTERVAL '1 day';"
```

### 13. Save daily notes

Record in a file or spreadsheet:
- Total signals generated
- Total orders (paper fills)
- Daily P&L
- Any risk events or anomalies
- System issues (reconnects, errors, etc.)

## Transition to Live (After 2+ Successful Forward-Test Days)

### Pre-conditions
- [ ] 2+ consecutive days of paper forward testing with no system errors
- [ ] No unexpected kill switch activations
- [ ] Strategy P&L matches backtest expectations (direction, not magnitude)
- [ ] Fyers auto-login reliable (no manual token refresh needed)
- [ ] Daily loss limit triggers tested (verify guard chain works)

### Go live

```bash
# Use the live override file
docker compose -f infrastructure/docker/docker-compose.yml \
               -f infrastructure/docker/docker-compose.live.yml up -d brain

# Verify paper mode is OFF
docker exec chetak-brain printenv ENGINE_PAPER_MODE
# Expected: false

# Run readiness check
bash scripts/pre-live-check.sh
# Warning about "LIVE MODE" is expected and correct

# Start with ONE strategy, ONE symbol, smallest position size
bash scripts/deploy-strategy.sh --disable-all  # disable everything first
bash scripts/deploy-strategy.sh --enable ema-crossover-1  # enable just one
```

### First live order monitoring

Watch the first order round-trip:
```bash
# Watch OMS logs for order submission + fill
docker logs -f chetak-forge 2>&1 | grep -i "order\|fill\|reject"

# Watch engine logs for signal + order publish
docker logs -f chetak-brain 2>&1 | grep -i "signal\|publish\|fill"
```

### Emergency stop

```bash
# Via API
curl -X POST http://localhost:8000/api/v1/risk/kill-switch/activate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"reason":"emergency","pin":"0000"}'

# Via Telegram
# Send /kill to the Telegram bot

# Via Docker (nuclear option)
docker stop chetak-brain
```
```

### Step 2: Commit

```bash
git add docs/plans/forward-test-runbook.md
git commit -m "docs: add forward-test daily runbook for local Docker

Pre-market, market hours, post-market checklists for paper-mode
forward testing. Includes live transition steps and emergency stop.

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

---

## Final Verification

### Step 1: Lint scripts

```bash
# Check bash scripts with shellcheck (if available)
shellcheck scripts/pre-live-check.sh scripts/deploy-strategy.sh 2>/dev/null || echo "shellcheck not available — skip"
```

### Step 2: Run the full verification

```bash
# Build + boot + verify
bash scripts/docker-verify.sh --password admin123

# Pre-live readiness check
bash scripts/pre-live-check.sh

# List strategies
bash scripts/deploy-strategy.sh --list
```

### Step 3: Verify Grafana dashboard loads

```bash
# Restart Grafana to pick up new panels
docker compose -f infrastructure/docker/docker-compose.yml restart mirror
sleep 15

# Check dashboard exists
curl -s http://localhost:3001/api/search?query=Paper 2>/dev/null | python -c "
import sys,json
for d in json.load(sys.stdin):
    print(f'{d[\"title\"]} (uid={d.get(\"uid\",\"?\")})')
" 2>/dev/null || echo "Grafana not reachable (monitoring-full profile needed)"
```

### Step 4: Run CI to verify nothing broke

Run: `bash scripts/ci-local.sh`
Expected: All green (no service code changed — only scripts, docs, and JSON)

---

## Summary

| Task | What | Files | Type |
|------|------|-------|------|
| 1 | Forward-test dashboard panels | 1 modified | Grafana JSON |
| 2 | Pre-live readiness script | 1 new | Bash script |
| 3 | Strategy deployment helper | 1 new | Bash script |
| 4 | Live-trading compose override | 1 new | Docker YAML |
| 5 | Forward-test runbook | 1 new | Markdown |
| **Total** | | **5 files** | **0 code changes** |

**Key insight:** No service code changes needed — M3 hardening already wired all runtime features. This plan adds the operational shell: monitoring, verification scripts, deployment tooling, and documentation.

**After this plan:** Boot Docker, run `pre-live-check.sh`, wait for market open (09:15 IST), verify tick flow, monitor Grafana dashboard, review daily performance. After 2+ successful days, use `docker-compose.live.yml` to go live with one strategy.
