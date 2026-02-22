---
name: portfolio-analysis
description: Analyze trading portfolio using live TimescaleDB data and backend API
user-invocable: true
---

# Portfolio Analysis Skill

Analyze the Chetak trading portfolio by querying live data from the backend API or directly from TimescaleDB.

## Data Sources

### Option 1: Backend API (preferred when forge is running)

Use `curl` to query the backend at `http://localhost:8000` (or `http://forge:8000` inside Docker):

```bash
# Portfolio summary -- positions, P&L, allocation
curl -s http://localhost:8000/api/v1/analytics/portfolio-summary | python -m json.tool

# Strategy performance reports
curl -s http://localhost:8000/api/v1/reporting/performance | python -m json.tool

# Risk metrics -- VaR, stress test results
curl -s http://localhost:8000/api/v1/analytics/risk-metrics | python -m json.tool

# Current open positions
curl -s http://localhost:8000/api/v1/trading/positions | python -m json.tool

# Market data candles
curl -s "http://localhost:8000/api/v1/market-data/candles?symbol=NSE:RELIANCE-EQ&timeframe=1m" | python -m json.tool

# Compliance status (admin only)
curl -s -X POST "http://localhost:8000/api/v1/audit/compliance-report?period_days=7" | python -m json.tool

# Audit log
curl -s "http://localhost:8000/api/v1/audit/?page=1&page_size=20" | python -m json.tool
```

### Option 2: Direct DB query (when backend is not running)

Use the helper script:

```bash
python scripts/portfolio_query.py summary
python scripts/portfolio_query.py positions
python scripts/portfolio_query.py pnl
python scripts/portfolio_query.py risk
python scripts/portfolio_query.py compliance
```

Or run via Docker:
```bash
docker exec -it chetak-vault psql -U chetak -d trading_db -c "SELECT * FROM positions WHERE current_qty != 0"
```

## Analysis Tasks

When the user invokes `/portfolio-analysis`, perform these steps:

1. **Check data access**: Try the backend API first. If it fails (connection refused), fall back to the DB script
2. **Current positions**: List all open positions with symbol, quantity, entry price, unrealized P&L
3. **P&L summary**: Day P&L, MTD P&L, strategy-level attribution
4. **Risk assessment**: Margin utilization, OTR values, daily loss vs limit
5. **Strategy performance**: Win rate, Sharpe ratio, max drawdown per strategy
6. **Actionable insights**: Based on the data, suggest:
   - Strategies to scale up/down based on performance
   - Symbols with concentration risk
   - Margin headroom for additional positions
   - OTR proximity to SEBI limit (50)

## Key Tables

| Table | Purpose |
|-------|---------|
| `positions` | Current open positions |
| `fills` | All executed fills |
| `orders` | Order history |
| `strategies` | Strategy configurations |
| `audit_log` | Risk events, kill switch |
| `analytics.strategy_performance` | Strategy performance time series |
| `market_data.ohlcv_1m` | Price data |

## Output Format

Present findings in a clear, structured format with:
- Summary metrics at top
- Tables for detailed data
- Charts described textually (sparklines if terminal supports)
- Actionable recommendations at bottom
