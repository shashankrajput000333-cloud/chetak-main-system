#!/usr/bin/env bash
# ===========================================================================
# Chetak Strategy Deployment Helper
# ===========================================================================
# Deploy, list, enable, or disable strategies via the forge API.
# Creates strategies with safe defaults (inactive, capped position size).
#
# Usage:
#   bash scripts/deploy-strategy.sh --list
#   bash scripts/deploy-strategy.sh --type ema_crossover --symbols "NSE:RELIANCE,NSE:TCS" --budget 50000
#   bash scripts/deploy-strategy.sh --type momentum_intraday --symbols "NSE:NIFTY50" --budget 25000 --activate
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

show_usage() {
  echo "Chetak Strategy Deployment Helper"
  echo ""
  echo "Usage:"
  echo "  deploy-strategy.sh --list                                    List all strategies"
  echo "  deploy-strategy.sh --type <type> --symbols <s1,s2> [opts]    Deploy new strategy"
  echo "  deploy-strategy.sh --enable <strategy_id>                    Enable a strategy"
  echo "  deploy-strategy.sh --disable <strategy_id>                   Disable a strategy"
  echo ""
  echo "Deploy options:"
  echo "  --budget N           Risk budget in INR (default: 50000)"
  echo "  --activate           Enable strategy immediately (default: disabled)"
  echo "  --params '{...}'     Extra strategy-specific params as JSON"
  echo "  --password <pw>      Admin password (default: admin123)"
  echo ""
  echo "Available strategy types:"
  echo "  ema_crossover, momentum_intraday, mean_reversion, vwap_reversion,"
  echo "  macd_momentum, supertrend_follow, stochastic_scalper, ml_signal,"
  echo "  bollinger_breakout, rsi_mean_reversion, multi_timeframe_trend"
}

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
    --help|-h)  show_usage; exit 0 ;;
    *) echo "Unknown option: $1"; show_usage; exit 1 ;;
  esac
done

if [[ -z "$ACTION" ]]; then
  show_usage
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
    print(f'  {\"ID\":<25} {\"TYPE\":<22} {\"NAME\":<22} STATUS')
    print(f'  {\"-\"*25} {\"-\"*22} {\"-\"*22} ------')
    for s in strategies:
        sid = s.get('strategy_id', s.get('id', '?'))
        stype = s.get('strategy_type', s.get('type', '?'))
        name = s.get('name', '?')
        active = s.get('is_active', s.get('enabled', False))
        status = 'ACTIVE' if active else 'disabled'
        print(f'  {sid:<25} {stype:<22} {name:<22} [{status}]')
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

  # Generate strategy_id from type + short timestamp
  TIMESTAMP=$(date +%s | tail -c 6)
  STRATEGY_ID="${STRATEGY_TYPE}-${TIMESTAMP}"

  # Build the full payload via Python (handles JSON correctly)
  ACTIVE_FLAG="false"
  if [[ "$ACTIVATE" == "true" ]]; then
    ACTIVE_FLAG="true"
  fi

  PAYLOAD=$(python -c "
import json, sys

symbols = '$SYMBOLS'.split(',')
budget = int('$BUDGET')
max_pos = budget // 10

params = {
    'symbols': symbols,
    'risk_budget': budget,
    'max_position_size': max_pos
}

extra = json.loads('$EXTRA_PARAMS')
params.update(extra)

# Friendly name from type
name = '$STRATEGY_TYPE'.replace('_', ' ').title()

d = {
    'strategy_id': '$STRATEGY_ID',
    'strategy_type': '$STRATEGY_TYPE',
    'name': name,
    'parameters': params,
    'is_active': $ACTIVE_FLAG
}
print(json.dumps(d))
" 2>/dev/null)

  if [[ -z "$PAYLOAD" ]]; then
    echo "ERROR: Failed to build request payload"
    exit 1
  fi

  MAX_POS=$((BUDGET / 10))

  echo "Deploying strategy:"
  echo "  ID:      $STRATEGY_ID"
  echo "  Type:    $STRATEGY_TYPE"
  echo "  Symbols: $SYMBOLS"
  echo "  Budget:  Rs.$BUDGET"
  echo "  MaxPos:  Rs.$MAX_POS"
  echo "  Active:  $ACTIVATE"
  echo ""

  resp=$(curl -s -w "\n%{http_code}" -X POST \
    -H "$AUTH" -H "Content-Type: application/json" \
    -d "$PAYLOAD" \
    "$BASE_URL/api/v1/strategies" 2>/dev/null)

  http_code=$(echo "$resp" | tail -1)
  body=$(echo "$resp" | sed '$d')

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
