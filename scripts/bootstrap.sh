#!/usr/bin/env bash
# =============================================================================
# scripts/bootstrap.sh -- First-run setup for Chetak Trading Platform
# =============================================================================
# Idempotent: safe to re-run. Skips data that already exists.
#
# Prerequisites: Docker stack running (docker compose up -d)
# Usage: bash scripts/bootstrap.sh [--password <admin_pw>] [--skip-market-data] [--days N]
#
# Steps performed:
#   1. Check Docker prerequisites (vault, pulse, forge containers)
#   2. Set admin password (bcrypt hash via forge container)
#   3. Seed 19 strategies into DB
#   4. Seed Nifty 200 instruments into DB (202 from JSON)
#   5. Seed synthetic market data (30 days OHLCV)
#   6. Seed Redis symbol-broker mappings (Nifty 200)
#   7. Verify everything
# =============================================================================

set -euo pipefail

# ── Colors & helpers ─────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

info()  { echo -e "${CYAN}[INFO]${NC}  $*"; }
ok()    { echo -e "${GREEN}[ OK ]${NC}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
fail()  { echo -e "${RED}[FAIL]${NC}  $*"; exit 1; }
step()  { echo -e "\n${BOLD}── Step $1: $2${NC}"; }

# ── Argument parsing ─────────────────────────────────────────────
PASSWORD=""
SKIP_MARKET_DATA=false
REAL_DATA=false
DAYS=30
HIST_DAYS=730

while [[ $# -gt 0 ]]; do
  case "$1" in
    --password)
      PASSWORD="$2"; shift 2 ;;
    --skip-market-data)
      SKIP_MARKET_DATA=true; shift ;;
    --days)
      DAYS="$2"; shift 2 ;;
    --real-data)
      REAL_DATA=true; shift ;;
    --hist-days)
      HIST_DAYS="$2"; shift 2 ;;
    -h|--help)
      echo "Usage: bash scripts/bootstrap.sh [OPTIONS]"
      echo ""
      echo "First-run setup: admin password, strategies, instruments, market data, Redis."
      echo "Idempotent -- safe to re-run."
      echo ""
      echo "Options:"
      echo "  --password <pw>      Admin password (or set CHETAK_ADMIN_PASSWORD env var)"
      echo "  --skip-market-data   Skip synthetic OHLCV data generation"
      echo "  --real-data          Download real OHLCV data from Yahoo Finance"
      echo "  --hist-days N        Days of real historical data to download (default: 730)"
      echo "  --days N             Trading days of synthetic market data to generate (default: 30)"
      echo "  -h, --help           Show this help"
      exit 0
      ;;
    *) fail "Unknown option: $1. Use --help for usage." ;;
  esac
done

# Resolve password: CLI flag > env var > interactive prompt
if [[ -z "$PASSWORD" ]]; then
  PASSWORD="${CHETAK_ADMIN_PASSWORD:-}"
fi
if [[ -z "$PASSWORD" ]]; then
  read -rsp "Enter admin password: " PASSWORD
  echo
  [[ -z "$PASSWORD" ]] && fail "Password cannot be empty"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── DB helper ────────────────────────────────────────────────────
DB_CONTAINER="chetak-vault"
DB_USER="chetak"
DB_NAME="trading_db"

psql_exec() {
  docker exec "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -tAc "$1"
}

psql_batch() {
  docker exec "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -c "$1"
}

# =================================================================
# Step 1: Prerequisites
# =================================================================
step 1 "Checking prerequisites"

docker info > /dev/null 2>&1 || fail "Docker is not running"
ok "Docker is running"

for container in chetak-vault chetak-pulse chetak-forge; do
  info "Waiting for $container..."
  for i in $(seq 1 30); do
    health=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$container" 2>/dev/null || echo "missing")
    running=$(docker inspect -f '{{.State.Running}}' "$container" 2>/dev/null || echo "false")

    if [[ "$health" == "healthy" ]]; then
      ok "$container is healthy"
      break
    elif [[ "$health" == "none" && "$running" == "true" ]]; then
      ok "$container is running (no healthcheck)"
      break
    fi

    if [[ "$i" -eq 30 ]]; then
      fail "$container not ready after 30s (health=$health, running=$running)"
    fi
    sleep 1
  done
done

# =================================================================
# Step 2: Set admin password
# =================================================================
step 2 "Setting admin password"

# Generate bcrypt hash inside forge container (same bcrypt version as backend)
# Password is piped via stdin to avoid shell escaping issues
HASH=$(echo -n "$PASSWORD" | docker exec -i chetak-forge python3 -c "
import bcrypt, sys
pw = sys.stdin.buffer.read()
print(bcrypt.hashpw(pw, bcrypt.gensalt()).decode())
")

if [[ -z "$HASH" || ${#HASH} -lt 50 ]]; then
  fail "Failed to generate bcrypt hash (got: '$HASH')"
fi

psql_exec "UPDATE users SET hashed_password = '${HASH}', is_admin = TRUE WHERE username = 'admin';"
ok "Admin password set (user: admin)"

# =================================================================
# Step 3: Seed strategies
# =================================================================
step 3 "Seeding strategies (19 types)"

psql_batch "
INSERT INTO strategies (strategy_id, strategy_type, name, parameters, is_active) VALUES
  ('ema-crossover-1',       'ema_crossover',      'EMA Crossover',
    '{\"symbols\":[\"NSE:RELIANCE\",\"NSE:HDFCBANK\"],\"fast\":9,\"slow\":21,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('momentum-intraday-1',   'momentum_intraday',  'Momentum Intraday',
    '{\"symbols\":[\"NSE:NIFTY50\",\"NSE:NIFTYBANK\"],\"lookback\":20,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('mean-reversion-1',      'mean_reversion',     'Mean Reversion',
    '{\"symbols\":[\"NSE:TCS\",\"NSE:INFY\"],\"window\":20,\"z_threshold\":2.0,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('ml-signal-1',           'ml_signal',          'ML Signal',
    '{\"symbols\":[\"NSE:RELIANCE\"],\"model_name\":\"default\",\"risk_budget\":5000,\"max_position_size\":5}',
    FALSE),
  ('vwap-reversion-1',      'vwap_reversion',     'VWAP Reversion',
    '{\"symbols\":[\"NSE:SBIN\",\"NSE:ICICIBANK\"],\"deviation_pct\":1.5,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('macd-momentum-1',       'macd_momentum',      'MACD Momentum',
    '{\"symbols\":[\"NSE:HDFCBANK\",\"NSE:TCS\"],\"fast\":12,\"slow\":26,\"signal\":9,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('supertrend-follow-1',   'supertrend_follow',  'Supertrend Follow',
    '{\"symbols\":[\"NSE:NIFTY50\"],\"period\":10,\"multiplier\":3.0,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('stochastic-scalper-1',  'stochastic_scalper', 'Stochastic Scalper',
    '{\"symbols\":[\"NSE:NIFTYBANK\"],\"k_period\":14,\"d_period\":3,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('bollinger-breakout-1',  'bollinger_breakout', 'Bollinger Breakout',
    '{\"symbols\":[\"NSE:RELIANCE\",\"NSE:TCS\"],\"period\":20,\"std_dev\":2.0,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('rsi-adx-trend-1',      'rsi_adx_trend',      'RSI ADX Trend',
    '{\"symbols\":[\"NSE:HDFCBANK\",\"NSE:INFY\"],\"rsi_period\":14,\"adx_period\":14,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('vwap-momentum-1',      'vwap_momentum',       'VWAP Momentum',
    '{\"symbols\":[\"NSE:SBIN\",\"NSE:RELIANCE\"],\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('orb-1',                 'opening_range_breakout', 'Opening Range Breakout',
    '{\"symbols\":[\"NSE:RELIANCE\",\"NSE:HDFCBANK\",\"NSE:TCS\"],\"range_minutes\":15,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('volume-breakout-1',    'volume_breakout',     'Volume Breakout',
    '{\"symbols\":[\"NSE:RELIANCE\",\"NSE:TCS\"],\"lookback\":20,\"volume_ratio\":2.0,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('gap-and-go-1',         'gap_and_go',          'Gap and Go',
    '{\"symbols\":[\"NSE:RELIANCE\",\"NSE:HDFCBANK\"],\"min_gap_pct\":1.0,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('pivot-bounce-1',       'pivot_bounce',        'Pivot Bounce',
    '{\"symbols\":[\"NSE:SBIN\",\"NSE:ICICIBANK\"],\"proximity_pct\":0.3,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('mtf-confluence-1',     'mtf_confluence',      'MTF Confluence',
    '{\"symbols\":[\"NSE:RELIANCE\",\"NSE:TCS\"],\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('obv-divergence-1',     'obv_divergence',      'OBV Divergence',
    '{\"symbols\":[\"NSE:HDFCBANK\",\"NSE:INFY\"],\"lookback\":20,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('chartink-momentum-1',  'chartink_momentum',   'Chartink Momentum',
    '{\"symbols\":[\"NSE:RELIANCE\",\"NSE:TCS\",\"NSE:HDFCBANK\"],\"volume_threshold\":1.5,\"risk_budget\":5000,\"max_position_size\":5}',
    TRUE),
  ('pair-trading-1',       'pair_trading',        'Pair Trading',
    '{\"symbols\":[\"NSE:HDFCBANK\",\"NSE:ICICIBANK\",\"NSE:TCS\",\"NSE:INFY\",\"NSE:SBIN\",\"NSE:KOTAKBANK\",\"NSE:WIPRO\",\"NSE:HCLTECH\"],\"pairs\":[[\"NSE:HDFCBANK\",\"NSE:ICICIBANK\"],[\"NSE:SBIN\",\"NSE:KOTAKBANK\"],[\"NSE:TCS\",\"NSE:INFY\"],[\"NSE:WIPRO\",\"NSE:HCLTECH\"]],\"z_entry\":2.0,\"z_stop\":3.0,\"lookback\":20,\"risk_budget\":5000,\"max_position_size\":5}',
    FALSE)
ON CONFLICT (strategy_id) DO NOTHING;
"

ACTIVE=$(psql_exec "SELECT count(*) FROM strategies WHERE is_active = TRUE;")
TOTAL=$(psql_exec "SELECT count(*) FROM strategies;")
ok "Strategies: $ACTIVE active / $TOTAL total"

# =================================================================
# Step 4: Seed instruments
# =================================================================
step 4 "Seeding instruments (Nifty 200)"

SYMBOLS_FILE="$SCRIPT_DIR/nifty200_symbols.json"
if [[ ! -f "$SYMBOLS_FILE" ]]; then
  fail "Missing $SYMBOLS_FILE — run from repo root"
fi

# Build SQL VALUES from JSON using Python (jq may not be installed)
VALUES_SQL=$(python3 -c "
import json, sys
data = json.load(sys.stdin)
rows = []
for item in data.get('indices', []) + data.get('equities', []):
    s = item['symbol'].replace(\"'\", \"''\")
    e = item['exchange']
    seg = item['segment']
    lot = item['lot_size']
    tick = item['tick_size']
    sec = item.get('sector', 'Other').replace(\"'\", \"''\")
    rows.append(f\"('{s}','{e}','{seg}',{lot},'{tick}','{sec}')\")
print(',\n  '.join(rows))
" < "$SYMBOLS_FILE")

# instruments unique constraint includes nullable columns (expiry_date, strike_price,
# option_type) which are NULL for equities. PostgreSQL treats NULLs as distinct in
# UNIQUE constraints, so ON CONFLICT won't match. Use WHERE NOT EXISTS instead.
psql_batch "
INSERT INTO instruments (symbol, exchange, segment, lot_size, tick_size, sector)
SELECT v.symbol, v.exchange, v.segment, v.lot_size, v.tick_size::numeric, v.sector
FROM (VALUES
  $VALUES_SQL
) AS v(symbol, exchange, segment, lot_size, tick_size, sector)
WHERE NOT EXISTS (
  SELECT 1 FROM instruments i
  WHERE i.symbol = v.symbol AND i.exchange = v.exchange AND i.segment = v.segment
);
"

INST_COUNT=$(psql_exec "SELECT count(*) FROM instruments;")
ok "Instruments in DB: $INST_COUNT"

# =================================================================
# Step 5: Seed market data
# =================================================================
if [[ "$SKIP_MARKET_DATA" == "true" ]]; then
  step 5 "Skipping market data (--skip-market-data)"
else
  step 5 "Seeding market data ($DAYS trading days)"

  EXISTING=$(psql_exec "SELECT count(*) FROM market_data.ohlcv_1m;" 2>/dev/null || echo "0")
  if [[ "$EXISTING" -gt 0 ]]; then
    info "Found $EXISTING existing rows in ohlcv_1m (will upsert)"
  fi

  if python3 -c "import psycopg2" 2>/dev/null; then
    python3 "$SCRIPT_DIR/seed_market_data.py" --days "$DAYS" --host localhost --port 5432
    ok "Market data seeded"
  else
    warn "psycopg2-binary not installed on host"
    warn "Install it and re-run, or run manually:"
    warn "  pip install psycopg2-binary"
    warn "  python3 scripts/seed_market_data.py --days $DAYS"
  fi
fi

# =================================================================
# Step 5b: Real historical data (optional)
# =================================================================
if [[ "$SKIP_MARKET_DATA" != "true" && "$REAL_DATA" == "true" ]]; then
  step "5b" "Downloading ${HIST_DAYS} days real OHLCV data from Yahoo Finance..."

  if python3 -c "import psycopg2; import yfinance" 2>/dev/null; then
    python3 "$SCRIPT_DIR/seed_real_ohlcv.py" \
      --days "$HIST_DAYS" \
      --host "${POSTGRES_HOST:-localhost}" \
      --port "${POSTGRES_PORT:-5432}" \
      --db "${POSTGRES_DB:-trading_db}" \
      --user "${POSTGRES_USER:-chetak}" \
      --password "${POSTGRES_PASSWORD:-$PASSWORD}" \
      && ok "Real OHLCV data loaded" \
      || warn "Some symbols failed (check output above)"
  else
    warn "psycopg2-binary and/or yfinance not installed on host"
    warn "Install them and re-run, or run manually:"
    warn "  pip install psycopg2-binary yfinance"
    warn "  python3 scripts/seed_real_ohlcv.py --days $HIST_DAYS"
  fi
fi

# =================================================================
# Step 5c: ML cold-start training (optional, after real data)
# =================================================================
if [[ "$SKIP_MARKET_DATA" != "true" && "$REAL_DATA" == "true" ]]; then
  step "5c" "Training ML models on historical data (~30-60 min)..."

  if python3 -c "import asyncpg; import redis; import numpy; import pandas" 2>/dev/null; then
    python3 "$SCRIPT_DIR/seed_ml_models.py" \
      --db-url "postgresql://${POSTGRES_USER:-chetak}:${POSTGRES_PASSWORD:-$PASSWORD}@${POSTGRES_HOST:-localhost}:${POSTGRES_PORT:-5432}/${POSTGRES_DB:-trading_db}" \
      --redis-url "redis://${REDIS_HOST:-localhost}:${REDIS_PORT:-6379}" \
      && ok "ML models trained" \
      || warn "ML training had issues (check output above)"
  else
    warn "ML dependencies not installed on host (asyncpg, redis, numpy, pandas)"
    warn "Install them and run manually:"
    warn "  pip install asyncpg redis numpy pandas hmmlearn lightgbm xgboost orjson"
    warn "  python3 scripts/seed_ml_models.py --db-url postgresql://chetak:pw@localhost:5432/trading_db --redis-url redis://localhost:6379"
  fi
fi

# =================================================================
# Step 6: Seed Redis
# =================================================================
step 6 "Seeding Redis (symbol-broker mappings)"

REDIS_CONTAINER="chetak-pulse"

if command -v redis-cli &> /dev/null; then
  bash "$SCRIPT_DIR/seed-data.sh"
  ok "Redis data seeded (via host redis-cli)"
else
  info "redis-cli not on host, using docker exec"

  # Symbol-broker mappings from Nifty 200 JSON (Redis DB 2)
  python3 -c "
import json, sys
data = json.load(sys.stdin)
for item in data.get('indices', []) + data.get('equities', []):
    sym = item['symbol']
    # Indices use fyers as primary, equities use zerodha
    if item['segment'] == 'IDX':
        print(f'HSET symbol:{sym} primary fyers secondary zerodha')
    else:
        print(f'HSET symbol:{sym} primary zerodha secondary fyers')
" < "$SYMBOLS_FILE" | while IFS= read -r cmd; do
    docker exec "$REDIS_CONTAINER" redis-cli -n 2 $cmd > /dev/null
  done

  # Strategy configs
  docker exec "$REDIS_CONTAINER" redis-cli -n 2 HSET strategy:ema-crossover \
    name "EMA Crossover" type ema_crossover symbols "NSE:RELIANCE,NSE:HDFCBANK" \
    params '{"fast":9,"slow":21}' status stopped > /dev/null
  docker exec "$REDIS_CONTAINER" redis-cli -n 2 HSET strategy:momentum \
    name "Momentum Intraday" type momentum_intraday symbols "NSE:NIFTY50,NSE:NIFTYBANK" \
    params '{"lookback":20}' status stopped > /dev/null

  ok "Redis data seeded (via docker exec)"
fi

# =================================================================
# Step 7: Verification
# =================================================================
step 7 "Verifying setup"

ADMIN_OK=$(psql_exec "SELECT count(*) FROM users WHERE username = 'admin' AND hashed_password IS NOT NULL AND is_admin = TRUE;")
ACTIVE_STRATEGIES=$(psql_exec "SELECT count(*) FROM strategies WHERE is_active = TRUE;")
TOTAL_STRATEGIES=$(psql_exec "SELECT count(*) FROM strategies;")
TOTAL_INSTRUMENTS=$(psql_exec "SELECT count(*) FROM instruments;")

if [[ "$SKIP_MARKET_DATA" != "true" ]]; then
  OHLCV_ROWS=$(psql_exec "SELECT count(*) FROM market_data.ohlcv_1m;" 2>/dev/null || echo "0")
else
  OHLCV_ROWS="(skipped)"
fi

REDIS_SYMBOLS=$(docker exec "$REDIS_CONTAINER" redis-cli -n 2 KEYS 'symbol:*' 2>/dev/null | wc -l | tr -d ' ')

echo ""
echo -e "${BOLD}  Resource                        Value${NC}"
echo "  ──────────────────────────────────────"

if [[ "$ADMIN_OK" == "1" ]]; then
  printf "  %-32s ${GREEN}%s${NC}\n" "Admin user (password set)" "YES"
else
  printf "  %-32s ${RED}%s${NC}\n" "Admin user (password set)" "NO"
fi
printf "  %-32s %s\n" "Strategies (active / total)" "$ACTIVE_STRATEGIES / $TOTAL_STRATEGIES"
printf "  %-32s %s\n" "Instruments"                 "$TOTAL_INSTRUMENTS"
printf "  %-32s %s\n" "Market data rows (ohlcv_1m)" "$OHLCV_ROWS"
printf "  %-32s %s\n" "Redis symbol mappings"        "$REDIS_SYMBOLS"

# =================================================================
# Next steps
# =================================================================
echo ""
echo -e "${BOLD}── Next Steps${NC}"
echo ""
echo "  1. Open http://localhost:3000 and log in as  admin / <your-password>"
echo "  2. Configure broker credentials in .env (FYERS_APP_ID, FYERS_SECRET_KEY, etc.)"
echo "  3. Start paper trading:  POST /api/v1/paper-trading/start"
echo "  4. Open Grafana:         http://localhost:3001  (admin / admin)"
echo ""
ok "Bootstrap complete!"
