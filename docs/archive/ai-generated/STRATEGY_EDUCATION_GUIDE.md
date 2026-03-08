> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 📚 Strategy Education Guide

**Inspired by**: [ATJ Algo Trading Edu](https://github.com/atj-khactu/atj-algotrading-edu)  
**Date**: 2024-12-19

---

## 🎯 Purpose

This guide helps you understand, create, and optimize trading strategies using our platform. Learn from educational examples and build your own strategies.

---

## 📖 Table of Contents

1. [Understanding Strategies](#understanding-strategies)
2. [Available Strategy Examples](#available-strategy-examples)
3. [Creating Your Own Strategy](#creating-your-own-strategy)
4. [Backtesting Strategies](#backtesting-strategies)
5. [Paper Trading](#paper-trading)
6. [Best Practices](#best-practices)

---

## 🧠 Understanding Strategies

### What is a Trading Strategy?

A trading strategy is a set of rules that determine:
- **When to enter** a trade (BUY signal)
- **When to exit** a trade (SELL signal)
- **How much** to trade (position sizing)
- **Risk management** (stop loss, target)

### Strategy Components

1. **Indicators**: Technical indicators (RSI, MACD, Moving Averages, etc.)
2. **Entry Rules**: Conditions that trigger a BUY signal
3. **Exit Rules**: Conditions that trigger a SELL signal
4. **Risk Parameters**: Stop loss, target, position size

---

## 📊 Available Strategy Examples

### 1. Moving Average Crossover

**Location**: `backend/app/strategies/examples/ma_crossover.py`

**How It Works**:
- Uses two moving averages: Fast (10 periods) and Slow (30 periods)
- **BUY Signal**: When fast MA crosses above slow MA
- **SELL Signal**: When fast MA crosses below slow MA

**Best For**: Trending markets

**Example Configuration**:
```json
{
  "name": "MA Crossover",
  "instrument": "NSE:SBIN-EQ",
  "interval": "5min",
  "fast_period": 10,
  "slow_period": 30,
  "stop_loss_percent": 2.0,
  "target_percent": 4.0,
  "quantity": 10
}
```

### 2. RSI Divergence

**Location**: `backend/app/strategies/examples/rsi_divergence.py`

**How It Works**:
- Uses RSI (Relative Strength Index) to identify momentum
- Looks for divergence patterns (price vs RSI)
- **BUY Signal**: Bullish divergence (price down, RSI up)
- **SELL Signal**: Bearish divergence (price up, RSI down)

**Best For**: Reversal identification

### 3. Bollinger Bands

**Location**: `backend/app/strategies/examples/bollinger_bands.py`

**How It Works**:
- Uses Bollinger Bands (moving average ± standard deviation)
- **BUY Signal**: Price touches lower band (oversold)
- **SELL Signal**: Price touches upper band (overbought)

**Best For**: Range-bound markets

### 4. EMA Crossover

**Location**: `backend/app/strategies/examples/ema_crossover.py`

**How It Works**:
- Similar to MA Crossover but uses Exponential Moving Averages
- Gives more weight to recent prices
- **BUY Signal**: Fast EMA crosses above Slow EMA
- **SELL Signal**: Fast EMA crosses below Slow EMA

**Best For**: Trending markets with faster response

---

## 🛠️ Creating Your Own Strategy

### Step 1: Copy the Template

```bash
cp backend/app/strategies/templates/base_template.py \
   backend/app/strategies/examples/my_strategy.py
```

### Step 2: Implement Your Strategy

```python
from app.strategies.base import BaseStrategy, Signal
from app.indicators.technical_indicators import indicators
import pandas as pd
from datetime import datetime

class MyStrategy(BaseStrategy):
    def calculate_indicators(self, data: pd.DataFrame):
        """Calculate your indicators"""
        rsi = indicators.rsi(data['close'], timeperiod=14)
        sma_20 = data['close'].rolling(window=20).mean()
        
        return {
            "rsi": rsi,
            "sma_20": sma_20
        }
    
    def generate_signals(self, data: pd.DataFrame, indicators: Dict):
        """Generate your signals"""
        signals = []
        
        # Your logic here
        if indicators['rsi'].iloc[-1] < 30:
            signals.append(Signal(
                timestamp=datetime.now(),
                instrument=self.instrument,
                side="BUY",
                strength=0.8,
                price=data['close'].iloc[-1],
                stop_loss=data['close'].iloc[-1] * 0.98,
                target=data['close'].iloc[-1] * 1.04,
                reason="RSI oversold"
            ))
        
        return signals
```

### Step 3: Register Your Strategy

Add to `backend/app/strategies/__init__.py`:
```python
from app.strategies.examples.my_strategy import MyStrategy

__all__ = [
    # ... existing strategies
    "MyStrategy",
]
```

### Step 4: Test Your Strategy

```python
# Backtest
from app.backtesting.engine import BacktestEngine

engine = BacktestEngine(initial_capital=100000, commission=0.001)
results = engine.run_backtest(data, my_strategy_function)
```

---

## 📈 Backtesting Strategies

### Why Backtest?

- Test strategy on historical data
- Understand performance before risking real money
- Optimize parameters
- Identify weaknesses

### How to Backtest

1. **Via API**:
```bash
POST /api/v1/backtest/run
{
  "strategy_id": 1,
  "instrument": "NSE:SBIN-EQ",
  "start_date": "2024-01-01",
  "end_date": "2024-01-31",
  "initial_capital": 100000
}
```

2. **Via UI**:
- Navigate to Backtest page
- Select strategy
- Configure parameters
- Run backtest
- View results

### Backtest Metrics

- **Total Return**: Overall profit/loss percentage
- **Win Rate**: Percentage of winning trades
- **Sharpe Ratio**: Risk-adjusted return
- **Max Drawdown**: Maximum peak-to-trough decline
- **Average Profit**: Average profit per trade

---

## 🎮 Paper Trading

### What is Paper Trading?

Paper trading lets you test strategies with virtual money:
- No real risk
- Real market conditions
- Real-time execution simulation
- Learn without losing money

### How to Enable Paper Trading

1. **Create Strategy**:
```json
{
  "name": "My Strategy",
  "is_paper_trading": true,
  "initial_capital": 100000
}
```

2. **Start Strategy**: Strategy will use paper trading engine automatically

3. **Monitor**: Check paper trading dashboard for results

---

## ✅ Best Practices

### 1. Risk Management
- ✅ Always use stop loss
- ✅ Don't risk more than 2% per trade
- ✅ Use position sizing
- ✅ Set daily loss limits

### 2. Strategy Development
- ✅ Start simple (MA Crossover)
- ✅ Test thoroughly before going live
- ✅ Backtest on multiple timeframes
- ✅ Paper trade before real money

### 3. Performance Monitoring
- ✅ Track win rate
- ✅ Monitor drawdown
- ✅ Review losing trades
- ✅ Adjust parameters based on results

### 4. Market Conditions
- ✅ Different strategies work in different markets
- ✅ Trending markets: MA/EMA Crossover
- ✅ Range-bound markets: Bollinger Bands
- ✅ Volatile markets: RSI Divergence

---

## 📚 Learning Resources

### Internal Documentation
- `backend/app/strategies/examples/README.md` - Strategy examples
- `backend/app/strategies/templates/base_template.py` - Strategy template
- `docs/OPEN_SOURCE_INTEGRATIONS.md` - Technical indicators guide

### External Resources
- [ATJ Algo Trading Edu](https://github.com/atj-khactu/atj-algotrading-edu) - Educational repository
- [TA-Lib Documentation](https://ta-lib.org/) - Technical indicators
- [Backtrader Documentation](https://www.backtrader.com/) - Backtesting framework

---

## 🚀 Quick Start

1. **Explore Examples**: Check `backend/app/strategies/examples/`
2. **Copy Template**: Use `backend/app/strategies/templates/base_template.py`
3. **Implement Logic**: Add your indicator calculations and signal generation
4. **Backtest**: Test on historical data
5. **Paper Trade**: Test with virtual money
6. **Go Live**: Start with small position sizes

---

## ⚠️ Disclaimer

These strategies are for **educational purposes only**. Trading involves risk. Always:
- Test thoroughly before using real money
- Start with small position sizes
- Use proper risk management
- Monitor performance regularly

---

**Status**: ✅ **Educational Guide Created**

Start learning and building your trading strategies!
