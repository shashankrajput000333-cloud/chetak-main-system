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

pass() { echo "  [PASS] $1"; ((PASS++)) || true; }
fail() { echo "  [FAIL] $1"; ((FAIL++)) || true; }
warn() { echo "  [WARN] $1"; ((WARN++)) || true; }

echo "=== Chetak Pre-Live Readiness Check ==="
echo ""

# ── 1. Container Health ──────────────────────────────────────────────
echo "1. Container Health"

CORE_CONTAINERS=(chetak-vault chetak-pulse chetak-herald chetak-forge chetak-brain chetak-scout chetak-rider chetak-visor)
for c in "${CORE_CONTAINERS[@]}"; do
  health=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}running{{end}}' "$c" 2>/dev/null || echo "missing")
  running=$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null || echo "false")
  if [[ "$health" == "healthy" ]]; then
    pass "$c (healthy)"
  elif [[ "$health" == "running" && "$running" == "true" ]]; then
    pass "$c (running, no healthcheck)"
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
  local status
  status=$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 "$url" 2>/dev/null || echo "000")
  if [[ "$status" == "200" ]]; then
    pass "$name -> HTTP $status"
  else
    fail "$name -> HTTP $status"
  fi
}

check_endpoint "Forge /health"  "http://localhost:8000/health"
check_endpoint "Brain /health"  "http://localhost:8002/health"
check_endpoint "Scout /health"  "http://localhost:8001/health"
check_endpoint "Visor (nginx)"  "http://localhost:3000"
echo ""

# ── 3. Engine Status ────────────────────────────────────────────────
echo "3. Engine Status"

ENGINE_STATUS=$(curl -s --max-time 5 "http://localhost:8002/status" 2>/dev/null || echo "{}")

active=$(echo "$ENGINE_STATUS" | python -c "import sys,json; d=json.load(sys.stdin); print(d.get('active_strategies',0))" 2>/dev/null || echo "0")
if [[ "$active" -gt 0 ]]; then
  pass "Active strategies: $active"
else
  warn "Active strategies: 0 (may need market hours for strategy loading)"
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

FEED_STATUS=$(curl -s --max-time 5 "http://localhost:8001/status" 2>/dev/null || echo "{}")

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
  local val
  val=$(docker exec chetak-pulse redis-cli -n "$db" GET "$key" 2>/dev/null || echo "")
  if [[ -n "$val" && "$val" != "(nil)" ]]; then
    pass "$name = $val"
  else
    warn "$name = (not set — populates during market hours)"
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

strat_count=$(docker exec chetak-vault psql -U chetak -d trading_db -t -c "SELECT count(*) FROM strategies WHERE is_active = TRUE;" 2>/dev/null | tr -d ' \n\r')
if [[ -n "$strat_count" && "$strat_count" -gt 0 ]] 2>/dev/null; then
  pass "Active strategies in DB: $strat_count"
else
  fail "No active strategies in DB (run bootstrap.sh)"
fi

instrument_count=$(docker exec chetak-vault psql -U chetak -d trading_db -t -c "SELECT count(*) FROM instruments;" 2>/dev/null | tr -d ' \n\r')
if [[ -n "$instrument_count" && "$instrument_count" -gt 0 ]] 2>/dev/null; then
  pass "Instruments in DB: $instrument_count"
else
  fail "No instruments in DB (run bootstrap.sh)"
fi
echo ""

# ── 7. Paper Mode Check ────────────────────────────────────────────
echo "7. Trading Mode"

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
  pass "Daily loss limit: Rs.$loss_limit"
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
