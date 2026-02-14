# Paper Trading

## Overview

Risk-free strategy testing with simulated order execution, virtual portfolio management, and realistic market simulation.

## Features

- **Virtual Portfolio**: Simulated capital and positions
- **Realistic Execution**: Slippage and latency simulation
- **P&L Tracking**: Real-time P&L calculation
- **Strategy Integration**: Works with all strategies
- **Portfolio Reset**: Easy portfolio reset for testing

## Usage

### Enable Paper Trading

Set `is_paper_trading=True` when creating a strategy:

```python
POST /api/v1/strategies
{
    "name": "My Strategy",
    "is_paper_trading": true,
    # ... other fields
}
```

### Check Portfolio

```python
GET /api/v1/paper-trading/portfolio
```

### Reset Portfolio

```python
POST /api/v1/paper-trading/reset
```

## Paper Trading Engine

The `PaperTradingEngine` simulates:
- **Slippage**: Random slippage based on volatility
- **Latency**: Simulated order execution delay
- **Commission**: Brokerage and charges
- **Market Impact**: Price movement on large orders

## Integration

Paper trading integrates seamlessly:
- Strategies work the same way
- Orders are executed via `PaperTradingSimulator`
- Positions tracked in virtual portfolio
- P&L calculated in real-time

---

See `backend/app/paper_trading/` for implementation details.
