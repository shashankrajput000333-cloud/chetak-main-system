> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Paper Trading

## Overview

Risk-free strategy testing with simulated order execution, virtual portfolio management, and realistic market simulation.

**Implementation Location**: Simulation Pod 8 (`services/simulation/`)

## Features

- **Virtual Portfolio**: Simulated capital and positions
- **Realistic Execution**: Slippage and latency simulation
- **P&L Tracking**: Real-time P&L calculation
- **Strategy Integration**: Works with all strategies (shared via `packages/chetak-strategies/`)
- **Portfolio Reset**: Easy portfolio reset for testing

## Architecture

### Service Information
- **Pod**: 8 (Simulation Service)
- **Port**: 8003
- **Location**: `services/simulation/`
- **Main Engine**: `services/simulation/src/backtesting/paper_trading.py`

### Shared Strategy Logic
Paper trading uses the same strategy implementations as live trading:
- **Location**: `packages/chetak-strategies/`
- **Benefit**: Strategy code is identical between paper and live
- **Testing**: Strategies tested in paper before live deployment

## Usage

### Enable Paper Trading

Set `is_paper_trading=True` when creating a strategy:

```python
POST /api/v1/strategies
{
    "name": "My Strategy",
    "is_paper_trading": true,
    "initial_capital": 100000.0,
    # ... other fields
}
```

### Check Portfolio

Get current paper trading portfolio state:

```python
GET /api/v1/paper-trading/portfolio
```

Response:
```json
{
    "cash": 95000.0,
    "equity": 105000.0,
    "total_value": 200000.0,
    "positions": [
        {
            "instrument": "NSE:NIFTY 50",
            "quantity": 50,
            "avg_price": 19500.0,
            "current_price": 19550.0,
            "unrealized_pnl": 2500.0
        }
    ],
    "realized_pnl": 5000.0,
    "unrealized_pnl": 2500.0
}
```

### Reset Portfolio

Reset paper trading portfolio to initial state:

```python
POST /api/v1/paper-trading/reset
{
    "initial_capital": 100000.0
}
```

## Paper Trading Engine

**Location**: `services/simulation/src/backtesting/paper_trading.py`

The `PaperTradingEngine` simulates:

### 1. Order Execution
- **Market Orders**: Immediate execution at current price + slippage
- **Limit Orders**: Execute when price crosses limit
- **Stop Orders**: Trigger when price crosses stop level

### 2. Slippage Simulation
- **Volatility-Based**: Slippage increases with volatility
- **Random Component**: Realistic execution variance
- **Configurable**: Adjust slippage parameters

### 3. Latency Simulation
- **Execution Delay**: Simulate broker latency (20-100ms)
- **Order Confirmation**: Delayed order acknowledgment
- **Market Data Lag**: Simulate data feed delays

### 4. Commission & Charges
- **Brokerage**: Configurable per broker model
- **STT**: Securities Transaction Tax (Indian markets)
- **Stamp Duty**: State-wise rates
- **GST**: 18% on brokerage

### 5. Market Impact
- **Large Orders**: Price movement on large orders
- **Order Size**: Impact proportional to order size
- **Liquidity**: Based on instrument liquidity

## Integration

Paper trading integrates seamlessly with the platform:

### Strategy Execution
- Strategies work identically in paper and live mode
- Strategy code location: `packages/chetak-strategies/`
- No code changes needed to switch modes

### Order Management
- Orders executed via `PaperTradingSimulator` instead of broker API
- Same order validation and risk checks apply
- Orders stored in database like live orders

### Position Tracking
- Positions tracked in virtual portfolio
- Real-time P&L calculation
- Same position reconciliation logic

### P&L Calculation
- Calculated using same logic as live trading
- Includes all charges (commission, STT, stamp duty, GST)
- Decimal precision for financial accuracy

## API Endpoints

All endpoints served from Simulation Pod on port 8003:

```python
# Create paper trading session
POST /api/v1/paper-trading/sessions
{
    "strategy_id": "momentum_v1",
    "initial_capital": 100000.0,
    "slippage_bps": 5,  # 5 basis points
    "commission_per_order": 20.0
}

# Get portfolio
GET /api/v1/paper-trading/portfolio/{session_id}

# Get trade history
GET /api/v1/paper-trading/trades/{session_id}?limit=100

# Reset portfolio
POST /api/v1/paper-trading/reset/{session_id}

# Get performance metrics
GET /api/v1/paper-trading/performance/{session_id}
```

## Test Coverage

**Status**: 25 simulation tests passing

Test locations:
- `services/simulation/tests/unit/`
- `services/simulation/tests/integration/`

Test coverage includes:
- Order execution (market, limit, stop)
- Slippage calculation
- Commission calculation
- P&L calculation
- Position tracking
- Portfolio management

## Configuration

### Paper Trading Settings

```python
# services/simulation/src/config.py
PAPER_TRADING_INITIAL_CAPITAL = 100000.0
PAPER_TRADING_SLIPPAGE_BPS = 5  # 5 basis points
PAPER_TRADING_COMMISSION_PER_ORDER = 20.0
PAPER_TRADING_LATENCY_MS_MIN = 20
PAPER_TRADING_LATENCY_MS_MAX = 100
```

### Slippage Model

```python
# Slippage calculation
slippage_bps = base_slippage + (volatility_multiplier * current_volatility)
slippage_amount = price * (slippage_bps / 10000)
execution_price = price + slippage_amount  # for buy
execution_price = price - slippage_amount  # for sell
```

## Best Practices

### 1. Test Strategies First
- Always test strategies in paper trading before live
- Run for at least 1 week in paper mode
- Verify performance metrics match expectations

### 2. Realistic Settings
- Use realistic slippage (5-10 bps for liquid stocks)
- Include all charges (commission, STT, taxes)
- Set initial capital same as live trading

### 3. Compare with Backtest
- Run backtest and paper trading in parallel
- Compare results to validate strategy
- Paper trading should be slightly worse (due to slippage/latency)

### 4. Monitor Performance
- Track win rate, profit factor, Sharpe ratio
- Review trade-by-trade execution
- Analyze slippage impact

## Advantages

### Risk-Free Testing
- No real money at risk
- Test strategies before live deployment
- Experiment with parameters

### Realistic Simulation
- Slippage and latency
- Commission and charges
- Market impact

### Strategy Validation
- Verify strategy logic
- Test edge cases
- Measure performance

### Educational
- Learn trading platform
- Understand order execution
- Practice risk management

## Limitations

### Not Perfect Simulation
- Cannot simulate all market conditions
- Liquidity assumptions may differ
- Fill rates may be optimistic

### Historical Data
- Uses historical/simulated data
- Cannot predict future behavior
- Past performance doesn't guarantee future results

### No Emotional Aspect
- No real money pressure
- May not reflect live trading psychology
- Different behavior under stress

## Transition to Live Trading

### Checklist Before Going Live
1. ✅ Strategy tested in paper for 1+ weeks
2. ✅ Positive results (win rate > 50%, profit factor > 1.5)
3. ✅ Risk checks verified (position limits, stop losses)
4. ✅ Commission and slippage accounted for
5. ✅ Max drawdown acceptable
6. ✅ Strategy parameters finalized
7. ✅ Monitoring and alerts configured

### Start Small
- Use small position sizes initially
- Monitor closely for first few days
- Compare live vs paper performance
- Scale up gradually

## Monitoring

### Real-Time Monitoring
- Track orders and fills
- Monitor P&L
- Check position sizes
- Review execution quality

### Performance Reports
- Daily summary reports
- Trade-by-trade analysis
- P&L attribution
- Slippage analysis

### Alerts
- Large losses
- Unusual slippage
- Failed orders
- Position limit breaches

## Implementation Details

**Path Structure:**
```
services/simulation/
├── src/
│   ├── backtesting/
│   │   ├── engine.py              # Main backtest engine
│   │   ├── paper_trading.py       # Paper trading simulator
│   │   └── metrics.py             # Performance metrics
│   ├── api/
│   │   └── endpoints/
│   │       └── paper_trading.py   # API endpoints
│   └── config.py                  # Configuration
├── tests/
│   ├── unit/                      # 15 unit tests
│   └── integration/               # 10 integration tests
└── requirements.txt
```

## Conclusion

Paper trading provides:
- ✅ Risk-free strategy testing
- ✅ Realistic execution simulation
- ✅ Same strategy code as live trading
- ✅ Performance validation
- ✅ Confidence before live deployment
- ✅ 25 tests passing

**Recommendation**: Always test strategies in paper trading before going live!
