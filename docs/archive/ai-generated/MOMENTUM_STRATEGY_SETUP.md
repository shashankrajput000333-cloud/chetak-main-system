> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Momentum Intraday Trailing Strategy

**Date**: 2026-01-18  
**Status**: ✅ **IMPLEMENTED**

## Overview

A momentum-based intraday trading strategy that:
1. Scans Chartink for momentum stocks
2. Filters by volume and fill availability
3. Enters on 5-minute candle confirmation
4. Trails stop loss using 5-minute candles
5. Exits on trailing stop hit or end of day

**Reference**: [Chartink Scanner](https://chartink.com/screener/copy-python-intraday-cash-momentum-stocks-125)

## Strategy Features

### Entry Conditions
- Stock appears in Chartink momentum scanner
- Volume > 1.5x average volume (configurable)
- Price movement > 2% (configurable)
- Fill availability > 80% (configurable)
- 5-minute candle confirmation (price near high, volume increase)

### Exit Conditions
- Trailing stop loss hit (1.5% default, configurable)
- End of day (after 3:15 PM IST)
- Maximum loss limit reached (3% default, configurable)

### Risk Management
- Position sizing based on capital allocation
- Fill availability consideration
- Maximum loss protection
- Trailing stop protection

## Files Created

1. **`backend/app/strategies/momentum_intraday_trailing.py`**
   - Main strategy implementation
   - Scanner integration
   - Signal generation
   - Trailing stop management

2. **`backend/app/api/v1/endpoints/strategies_momentum.py`**
   - API endpoints for:
     - `/strategies/momentum/backtest` - Backtest the strategy
     - `/strategies/momentum/scan` - Scan for opportunities
     - `/strategies/momentum/info` - Get strategy info

3. **`frontend/src/pages/strategies/MomentumStrategyPage.tsx`**
   - Frontend UI for:
     - Strategy configuration
     - Opportunity scanning
     - Backtest execution
     - Results visualization

4. **`tests/browser/momentum_strategy_test.spec.ts`**
   - Browser automation tests using Playwright
   - Tests all UI interactions

## Usage

### Backend API

#### Scan for Opportunities
```bash
GET /api/v1/strategies/momentum/scan?broker=fyers
```

#### Run Backtest
```bash
POST /api/v1/strategies/momentum/backtest
{
  "config": {
    "min_volume_multiplier": 1.5,
    "momentum_threshold": 2.0,
    "trailing_stop_percent": 1.5,
    "max_loss_percent": 3.0,
    "candle_interval": "5min",
    "min_fill_availability": 0.8
  },
  "start_date": "2024-01-01T00:00:00",
  "end_date": "2024-01-31T23:59:59",
  "initial_capital": 100000,
  "broker": "fyers"
}
```

### Frontend

1. Navigate to `/strategies/momentum`
2. Configure strategy parameters
3. Click "Scan Opportunities" to find stocks
4. Configure backtest parameters
5. Click "Run Backtest" to test the strategy
6. View results in the Results tab

## Browser Testing

Run Playwright tests:
```bash
cd frontend
npx playwright test tests/browser/momentum_strategy_test.spec.ts
```

## Configuration Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `min_volume_multiplier` | 1.5 | Minimum volume relative to average |
| `momentum_threshold` | 2.0 | Minimum price movement % |
| `trailing_stop_percent` | 1.5 | Trailing stop loss % |
| `max_loss_percent` | 3.0 | Maximum loss before exit % |
| `candle_interval` | "5min" | Candle interval for analysis |
| `min_fill_availability` | 0.8 | Minimum fill availability (0-1) |

## Next Steps

1. ✅ Strategy implementation complete
2. ✅ API endpoints created
3. ✅ Frontend UI created
4. ✅ Browser tests created
5. ⏳ Test with real Chartink scanner data
6. ⏳ Integrate with live trading
7. ⏳ Add more sophisticated entry/exit logic

---

**Implementation Complete**: 2026-01-18
