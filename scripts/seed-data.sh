#!/usr/bin/env bash
# Seed test data into TimescaleDB and Redis for development.
# Requires: psql, redis-cli, and running infrastructure services.
#
# Usage: cd main-system && bash scripts/seed-data.sh

set -euo pipefail

DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_USER="${DB_USER:-chetak}"
DB_NAME="${DB_NAME:-trading_db}"
REDIS_HOST="${REDIS_HOST:-localhost}"
REDIS_PORT="${REDIS_PORT:-6379}"

echo "Seeding test data..."

# Seed test symbols into Redis DB 2 (session state)
echo "Seeding symbol-broker mapping to Redis..."
redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" -n 2 <<'REDIS_EOF'
HSET symbol:NSE:NIFTY50 primary fyers secondary zerodha
HSET symbol:NSE:BANKNIFTY primary fyers secondary zerodha
HSET symbol:NSE:RELIANCE primary zerodha secondary fyers
HSET symbol:NSE:HDFCBANK primary zerodha secondary fyers
HSET symbol:NSE:TCS primary zerodha secondary fyers
HSET symbol:NSE:INFY primary zerodha secondary fyers
HSET symbol:NSE:SBIN primary zerodha secondary fyers
HSET symbol:NSE:ICICIBANK primary zerodha secondary fyers
REDIS_EOF

echo "Symbol mapping seeded."

# Seed test strategy configs
echo "Seeding test strategy configs to Redis..."
redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" -n 2 <<'REDIS_EOF'
HSET strategy:ema-crossover name "EMA Crossover" type "ema_crossover" symbols "NSE:RELIANCE,NSE:HDFCBANK" params '{"fast":9,"slow":21}' status "stopped"
HSET strategy:momentum name "Momentum Intraday" type "momentum_intraday" symbols "NSE:NIFTY50,NSE:BANKNIFTY" params '{"lookback":20}' status "stopped"
REDIS_EOF

echo "Strategy configs seeded."
echo "Done. Test data ready for development."
