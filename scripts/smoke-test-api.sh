#!/usr/bin/env bash
# ===========================================================================
# Chetak API Smoke Test
# ===========================================================================
# Curls all GET endpoints and asserts HTTP 200.
# Run after `docker compose up -d` and `bootstrap.sh`.
#
# Usage:
#   bash scripts/smoke-test-api.sh [--password <admin_pw>]
#
# Exits 0 if all pass, 1 if any fail.
# ===========================================================================
set -euo pipefail

BASE_URL="${CHETAK_API_URL:-http://localhost:8000}"
PASSWORD="${1:-admin123}"

# Strip --password flag if present
if [[ "$PASSWORD" == "--password" ]]; then
    PASSWORD="${2:-admin123}"
fi

echo "=== Chetak API Smoke Test ==="
echo "Base URL: $BASE_URL"
echo ""

# ── Get auth token ────────────────────────────────────────────────────────
LOGIN_RESP=$(curl -s -X POST "$BASE_URL/api/v1/auth/login" \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"admin\",\"password\":\"$PASSWORD\"}" 2>/dev/null) || true

TOKEN=$(echo "$LOGIN_RESP" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])" 2>/dev/null) || TOKEN=""

if [[ -z "$TOKEN" ]]; then
    # Try python (Windows Git Bash may not have python3)
    TOKEN=$(echo "$LOGIN_RESP" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])" 2>/dev/null) || TOKEN=""
fi

if [[ -z "$TOKEN" ]]; then
    echo "FAIL: Could not obtain auth token (is forge running? is admin user seeded?)"
    echo "Login response: $LOGIN_RESP"
    exit 1
fi
echo "Auth token obtained."
echo ""

# ── Endpoint list ─────────────────────────────────────────────────────────
# Format: "LABEL|URL"
# Unauthenticated endpoints first, then authenticated.
ENDPOINTS=(
    # Health (no auth)
    "GET /health|$BASE_URL/health"
    "GET /healthz|$BASE_URL/healthz"
    "GET /ready|$BASE_URL/ready"

    # Auth
    "GET /auth/me|$BASE_URL/api/v1/auth/me"
    "GET /auth/csrf|$BASE_URL/api/v1/auth/csrf"

    # Strategies
    "GET /strategies/|$BASE_URL/api/v1/strategies/"

    # Brokers
    "GET /brokers/|$BASE_URL/api/v1/brokers/"

    # Trading
    "GET /trading/orders|$BASE_URL/api/v1/trading/orders"
    "GET /trading/positions|$BASE_URL/api/v1/trading/positions"
    "GET /trading/live-pnl|$BASE_URL/api/v1/trading/live-pnl"

    # Risk
    "GET /risk/kill-switch/status|$BASE_URL/api/v1/risk/kill-switch/status"
    "GET /risk/var|$BASE_URL/api/v1/risk/var"
    "GET /risk/concentration|$BASE_URL/api/v1/risk/concentration"
    "GET /risk/correlations|$BASE_URL/api/v1/risk/correlations"

    # Analytics
    "GET /analytics/by-strategy|$BASE_URL/api/v1/analytics/by-strategy"
    "GET /analytics/monthly|$BASE_URL/api/v1/analytics/monthly"
    "GET /analytics/attribution|$BASE_URL/api/v1/analytics/attribution"

    # Reports
    "GET /reports/pnl|$BASE_URL/api/v1/reports/pnl"
    "GET /reports/margin|$BASE_URL/api/v1/reports/margin"
    "GET /reports/tax-summary|$BASE_URL/api/v1/reports/tax-summary"
    "GET /reports/trades/export|$BASE_URL/api/v1/reports/trades/export"

    # Journal & Audit
    "GET /journal/|$BASE_URL/api/v1/journal/"
    "GET /audit-log/|$BASE_URL/api/v1/audit-log/"

    # Backtest & Walk-Forward
    "GET /backtest/list|$BASE_URL/api/v1/backtest/list"
    "GET /walk-forward/|$BASE_URL/api/v1/walk-forward/"

    # Instruments
    "GET /instruments/search?q=N|$BASE_URL/api/v1/instruments/search?q=N"

    # Dashboard
    "GET /dashboard/summary|$BASE_URL/api/v1/dashboard/summary"

    # Admin
    "GET /admin/kill-switch|$BASE_URL/api/v1/admin/kill-switch"

    # Market Data
    "GET /market-data/status|$BASE_URL/api/v1/market-data/status"

    # Orchestrator & Debug
    "GET /orchestrator/status|$BASE_URL/api/v1/orchestrator/status"
    "GET /debug/pool-stats|$BASE_URL/api/v1/debug/pool-stats"
)

# ── Run tests ─────────────────────────────────────────────────────────────
PASS=0
FAIL=0
FAILURES=()

for entry in "${ENDPOINTS[@]}"; do
    label="${entry%%|*}"
    url="${entry#*|}"
    code=$(curl -s -o /dev/null -w "%{http_code}" "$url" \
        -H "Authorization: Bearer $TOKEN" 2>/dev/null || echo "000")

    if [[ "$code" == "200" ]]; then
        PASS=$((PASS + 1))
        echo "  PASS  $label"
    else
        FAIL=$((FAIL + 1))
        FAILURES+=("$label -> HTTP $code")
        echo "  FAIL  $label -> HTTP $code"
    fi
done

# ── Summary ───────────────────────────────────────────────────────────────
TOTAL=${#ENDPOINTS[@]}
echo ""
echo "=== Results: $PASS/$TOTAL passed, $FAIL failed ==="

if [[ $FAIL -gt 0 ]]; then
    echo ""
    echo "Failures:"
    for f in "${FAILURES[@]}"; do
        echo "  - $f"
    done
    exit 1
fi

echo "All endpoints healthy."
exit 0
