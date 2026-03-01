# Forward-Test Daily Runbook

> Daily operational checklist for paper-mode forward testing on local Docker.
> Run through each section at the indicated IST time.

## Pre-Market (08:30 - 09:15 IST)

### 1. Start the stack (if not already running)

```bash
# Boot all containers (default = paper mode)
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

---

## Market Open (09:15 IST)

### 5. Verify tick flow (09:16 - 1 minute after open)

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
print(f'Kill switch: {d.get(\"kill_switch\",\"?\")}')
p = d.get('portfolio', {})
print(f'Total PnL: {p.get(\"total_pnl\", 0):.2f}')
"
```

**Expected:** Active strategies > 0, kill switch inactive

### 7. Open monitoring

| Tool | URL | Credentials |
|------|-----|-------------|
| **Frontend** | http://localhost:3000 | admin / your bootstrap password |
| **Grafana** | http://localhost:3001 | admin / change-me-local (or GRAFANA_ADMIN_PASSWORD) |
| **Prometheus** | http://localhost:9090 | (no auth) |

**Grafana dashboard:** Chetak > Chetak Paper Trading

**Frontend pages:** Dashboard, Positions, Trade Journal

---

## During Market Hours (09:15 - 15:30 IST)

### 8. Periodic checks (every 1-2 hours)

```bash
# Quick health check
bash scripts/pre-live-check.sh

# Check for risk events in brain logs
docker logs chetak-brain --since 1h 2>&1 | grep -i "risk\|halt\|kill\|breach" | tail -10

# Check forge for order flow
docker logs chetak-forge --since 1h 2>&1 | grep -i "order\|fill\|reject" | tail -10
```

### 9. Watch for alerts

Monitor Grafana alerts panel or Telegram for:
- Kill switch activation
- Daily loss limit breach (> Rs.50,000)
- Broker disconnection
- Tick queue backlog (> 100)
- No ticks received (> 60s gap)

---

## Post-Market (15:30 - 16:00 IST)

### 10. Verify EOD squareoff

```bash
docker logs chetak-brain --since 30m 2>&1 | grep -i "eod\|squareoff\|post_market" | tail -10
```

**Expected:** "EOD phase completed", "squareoff published N close orders", "post_market phase completed"

### 11. Review daily performance

```bash
# Get auth token + dashboard summary
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}' | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

curl -s -H "Authorization: Bearer $TOKEN" \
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

Record for each day:
- Total signals generated (from Grafana cumulative panel)
- Total orders (paper fills)
- Daily P&L (from dashboard summary)
- Any risk events or anomalies
- System issues (reconnects, errors, etc.)

---

## Transition to Live (After 2+ Successful Forward-Test Days)

### Pre-conditions checklist

- [ ] 2+ consecutive days of paper forward testing with no system errors
- [ ] No unexpected kill switch activations
- [ ] Strategy P&L matches backtest expectations (direction, not magnitude)
- [ ] Fyers auto-login reliable (no manual token refresh needed)
- [ ] Daily loss guard triggers tested (verify guard chain works)
- [ ] Telegram kill switch tested (`/kill` command works)

### Go live

```bash
# Use the live override file (sets ENGINE_PAPER_MODE=false)
docker compose -f infrastructure/docker/docker-compose.yml \
               -f infrastructure/docker/docker-compose.live.yml up -d brain

# Verify paper mode is OFF
docker exec chetak-brain printenv ENGINE_PAPER_MODE
# Expected: false

# Run readiness check (warning about LIVE MODE is expected)
bash scripts/pre-live-check.sh

# Start with ONE strategy, ONE symbol, smallest position size
# Disable all strategies first
for sid in $(bash scripts/deploy-strategy.sh --list 2>/dev/null | grep ACTIVE | awk '{print $1}'); do
  bash scripts/deploy-strategy.sh --disable "$sid"
done

# Enable just one strategy
bash scripts/deploy-strategy.sh --enable ema-crossover-1
```

### First live order monitoring

Watch the first order round-trip:

```bash
# Terminal 1: Watch OMS logs
docker logs -f chetak-forge 2>&1 | grep -i "order\|fill\|reject"

# Terminal 2: Watch engine logs
docker logs -f chetak-brain 2>&1 | grep -i "signal\|publish\|fill"
```

### Emergency stop

```bash
# Option 1: API kill switch (requires auth token)
curl -X POST http://localhost:8000/api/v1/risk/kill-switch/activate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"reason":"emergency","pin":"0000"}'

# Option 2: Telegram (if messenger is running)
# Send: /kill

# Option 3: Docker (nuclear option — stops all trading)
docker stop chetak-brain
```

---

## Troubleshooting

| Symptom | Check | Fix |
|---------|-------|-----|
| No ticks after 09:15 | `curl localhost:8001/status` | Check .env Fyers creds, restart scout |
| Strategies show 0 | `curl localhost:8002/status` | Strategies load at pre-market (09:00), wait or restart brain |
| Fyers login failed | `docker logs chetak-scout` | Verify TOTP key in .env, check Fyers app is active |
| Kill switch active | `curl localhost:8002/status` | Reset via API: POST /risk/kill-switch/deactivate |
| No fills in paper mode | Check `engine_signals_generated_total` in Grafana | Strategies may not find signals in current market conditions |
| DB connection errors | `docker logs chetak-forge` | Check vault container health, restart forge |
| Redis connection errors | `docker logs chetak-brain` | Check pulse container, restart brain |
