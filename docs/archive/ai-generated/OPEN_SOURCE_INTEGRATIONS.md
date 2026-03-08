> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Open-Source Trading Libraries & Components Integration Guide

## Date: 2024-12-19

## Overview

This document lists recommended open-source libraries, frameworks, and components that can be integrated into the trading system to avoid building from scratch and leverage proven, production-ready solutions.

---

## 🎯 Integration Strategy

### Build vs Buy Decision Matrix

| Component | Build | Buy/Integrate | Rationale |
|-----------|-------|---------------|-----------|
| **Broker APIs** | ✅ | ❌ | Broker-specific, must build |
| **WebSocket Management** | ✅ | ❌ | Custom logic needed |
| **Technical Indicators** | ❌ | ✅ | TA-Lib, pandas-ta |
| **Charting Library** | ❌ | ✅ | TradingView Lightweight Charts |
| **Backtesting Engine** | ⚠️ | ✅ | QuantConnect LEAN, Backtrader |
| **Order Book** | ⚠️ | ✅ | Use proven libraries |
| **Risk Management** | ✅ | ⚠️ | Custom rules needed |
| **Monitoring** | ❌ | ✅ | Prometheus, Grafana, Loki |

---

## 📚 Recommended Open-Source Libraries

### 1. Technical Analysis & Indicators

#### TA-Lib (Technical Analysis Library)
- **Language**: C library with Python bindings
- **License**: BSD
- **GitHub**: https://github.com/TA-Lib/ta-lib
- **Purpose**: 150+ technical indicators
- **Integration**: 
  ```python
  # Already in requirements.txt
  # pip install TA-Lib
  import talib
  rsi = talib.RSI(close_prices)
  macd, signal, hist = talib.MACD(close_prices)
  ```
- **Status**: ✅ Recommended
- **Pros**: Fast (C implementation), comprehensive, industry standard
- **Cons**: Requires C library installation

#### pandas-ta
- **Language**: Python
- **License**: MIT
- **GitHub**: https://github.com/twopirllc/pandas-ta
- **Purpose**: 130+ indicators, pandas-native
- **Integration**:
  ```python
  import pandas_ta as ta
  df.ta.rsi()
  df.ta.macd()
  ```
- **Status**: ✅ Recommended (Alternative to TA-Lib)
- **Pros**: Pure Python, easy to use, pandas integration
- **Cons**: Slower than TA-Lib

#### Tulip Indicators
- **Language**: C with Python bindings
- **License**: LGPL
- **GitHub**: https://github.com/TulipCharts/tulipindicators
- **Purpose**: 100+ indicators
- **Status**: ⚠️ Consider if TA-Lib unavailable

---

### 2. Charting & Visualization

#### TradingView Lightweight Charts
- **Language**: TypeScript/JavaScript
- **License**: Apache 2.0
- **Website**: https://www.tradingview.com/lightweight-charts/
- **Purpose**: High-performance financial charts
- **Integration**: ✅ Already integrated
- **Status**: ✅ In Use
- **Pros**: Fast, feature-rich, mobile-friendly
- **Cons**: None significant

#### Recharts
- **Language**: React/TypeScript
- **License**: MIT
- **GitHub**: https://github.com/recharts/recharts
- **Purpose**: React charting library
- **Integration**: ✅ Already in package.json
- **Status**: ✅ In Use (for metrics dashboards)

#### Plotly.js
- **Language**: JavaScript
- **License**: MIT
- **Website**: https://plotly.com/javascript/
- **Purpose**: Interactive charts
- **Status**: ⚠️ Consider for advanced analytics

---

### 3. Backtesting Engines

#### QuantConnect LEAN
- **Language**: C# (with Python support)
- **License**: Apache 2.0
- **GitHub**: https://github.com/QuantConnect/Lean
- **Purpose**: Full algorithmic trading engine
- **Features**:
  - Backtesting engine
  - Live trading
  - Data management
  - Strategy framework
- **Integration Strategy**:
  ```python
  # Use LEAN's data structures and backtesting logic
  # Integrate via API or direct library import
  from QuantConnect import *
  ```
- **Status**: ✅ Highly Recommended
- **Pros**: Production-ready, comprehensive, well-maintained
- **Cons**: C# primary language, Python support limited

#### Backtrader
- **Language**: Python
- **License**: GPL v3
- **GitHub**: https://github.com/mementum/backtrader
- **Purpose**: Python backtesting framework
- **Integration**:
  ```python
  import backtrader as bt
  class MyStrategy(bt.Strategy):
      def next(self):
          # Strategy logic
          pass
  ```
- **Status**: ✅ Recommended
- **Pros**: Pure Python, easy to use, flexible
- **Cons**: GPL license (copyleft)

#### Zipline
- **Language**: Python
- **License**: Apache 2.0
- **GitHub**: https://github.com/quantopian/zipline
- **Purpose**: Algorithmic trading library
- **Status**: ⚠️ Consider (less active development)

#### Barter-rs
- **Language**: Rust
- **License**: MIT
- **GitHub**: https://github.com/barter-rs/barter-rs
- **Purpose**: High-performance trading framework
- **Status**: ⚠️ Consider for latency-critical paths
- **Pros**: Extremely fast, modern design
- **Cons**: Rust learning curve

---

### 4. Order Book & Market Data

#### Orderbook
- **Language**: Python
- **License**: MIT
- **GitHub**: https://github.com/dyn4mik/OrderBook
- **Purpose**: Order book data structure
- **Integration**:
  ```python
  from orderbook import OrderBook
  ob = OrderBook()
  ob.process(order)
  ```
- **Status**: ✅ Recommended

#### PyLimitBook
- **Language**: Python
- **License**: MIT
- **GitHub**: https://github.com/dyn4mik/PyLimitBook
- **Purpose**: Limit order book implementation
- **Status**: ✅ Recommended

---

### 5. Data Processing & Analysis

#### pandas
- **Language**: Python
- **License**: BSD
- **Status**: ✅ Already in use
- **Purpose**: Data manipulation and analysis

#### NumPy
- **Language**: Python (C backend)
- **License**: BSD
- **Status**: ✅ Already in use
- **Purpose**: Numerical computing

#### Polars
- **Language**: Rust (Python bindings)
- **License**: MIT
- **GitHub**: https://github.com/pola-rs/polars
- **Purpose**: Fast DataFrame library
- **Status**: ⚠️ Consider for performance-critical operations
- **Pros**: Much faster than pandas
- **Cons**: Less mature ecosystem

---

### 6. Machine Learning & AI

#### scikit-learn
- **Language**: Python
- **License**: BSD
- **Status**: ✅ Already in use
- **Purpose**: Machine learning algorithms

#### TensorFlow
- **Language**: Python
- **License**: Apache 2.0
- **Status**: ✅ Already in use
- **Purpose**: Deep learning

#### PyTorch
- **Language**: Python
- **License**: BSD
- **Status**: ✅ Already in use
- **Purpose**: Deep learning

---

### 7. Monitoring & Observability

#### Prometheus
- **Language**: Go
- **License**: Apache 2.0
- **Status**: ✅ Already integrated
- **Purpose**: Metrics collection

#### Grafana
- **Language**: Go/TypeScript
- **License**: Apache 2.0
- **Status**: ✅ Already integrated
- **Purpose**: Visualization and dashboards

#### Loki
- **Language**: Go
- **License**: Apache 2.0
- **Status**: ✅ Already integrated
- **Purpose**: Log aggregation

#### OpenTelemetry
- **Language**: Multi-language
- **License**: Apache 2.0
- **GitHub**: https://github.com/open-telemetry
- **Purpose**: Distributed tracing
- **Status**: ⚠️ Recommended for future
- **Integration**:
  ```python
  from opentelemetry import trace
  tracer = trace.get_tracer(__name__)
  ```

#### Jaeger
- **Language**: Go
- **License**: Apache 2.0
- **Purpose**: Distributed tracing backend
- **Status**: ⚠️ Recommended with OpenTelemetry

---

### 8. Message Queue & Event Streaming

#### Redis Streams
- **Language**: C (Python client)
- **License**: BSD
- **Status**: ✅ Already in use
- **Purpose**: Event streaming, pub/sub

#### Apache Kafka
- **Language**: Scala/Java
- **License**: Apache 2.0
- **Purpose**: Distributed event streaming
- **Status**: ⚠️ Consider for high-throughput scenarios
- **Pros**: High throughput, distributed, durable
- **Cons**: More complex than Redis

#### RabbitMQ
- **Language**: Erlang
- **License**: MPL 2.0
- **Purpose**: Message broker
- **Status**: ⚠️ Consider if Redis insufficient

---

### 9. UI Components & Frameworks

#### Material-UI (MUI)
- **Language**: React/TypeScript
- **License**: MIT
- **Status**: ✅ Already in use
- **Purpose**: UI component library

#### Ant Design
- **Language**: React/TypeScript
- **License**: MIT
- **Purpose**: Enterprise UI components
- **Status**: ⚠️ Consider for advanced tables/forms

#### React Query (TanStack Query)
- **Language**: React/TypeScript
- **License**: MIT
- **Status**: ✅ Already in use
- **Purpose**: Server state management

#### Zustand
- **Language**: React/TypeScript
- **License**: MIT
- **Status**: ✅ Already in use
- **Purpose**: Client state management

---

### 10. Testing Frameworks

#### pytest
- **Language**: Python
- **License**: MIT
- **Status**: ✅ Already in use
- **Purpose**: Unit and integration testing

#### pytest-asyncio
- **Language**: Python
- **License**: Apache 2.0
- **Status**: ✅ Already in use
- **Purpose**: Async testing support

#### Jest
- **Language**: JavaScript/TypeScript
- **License**: MIT
- **Status**: ⚠️ Recommended for frontend
- **Purpose**: Frontend unit testing

#### Playwright
- **Language**: Multi-language
- **License**: Apache 2.0
- **Status**: ⚠️ Recommended for E2E testing
- **Purpose**: End-to-end browser testing

---

### 11. Data Storage & Databases

#### PostgreSQL
- **Language**: C
- **License**: PostgreSQL License
- **Status**: ✅ Already in use
- **Purpose**: Primary database

#### Redis
- **Language**: C
- **License**: BSD
- **Status**: ✅ Already in use
- **Purpose**: Cache and message queue

#### TimescaleDB
- **Language**: PostgreSQL extension
- **License**: Apache 2.0
- **Purpose**: Time-series data
- **Status**: ⚠️ Consider for market data storage
- **Pros**: Optimized for time-series, PostgreSQL-compatible
- **Cons**: Additional setup required

---

### 12. Security & Authentication

#### python-jose
- **Language**: Python
- **License**: MIT
- **Status**: ✅ Already in use
- **Purpose**: JWT token handling

#### passlib
- **Language**: Python
- **License**: BSD
- **Status**: ✅ Already in use
- **Purpose**: Password hashing

---

## 🔧 Integration Priority

### High Priority (Immediate)
1. ✅ **TradingView Lightweight Charts** - Already integrated
2. ✅ **TA-Lib / pandas-ta** - Add to requirements
3. ✅ **Prometheus/Grafana/Loki** - Already integrated
4. ⚠️ **Backtrader** - Integrate for backtesting
5. ⚠️ **Orderbook library** - For order book management

### Medium Priority (Next Sprint)
1. ⚠️ **OpenTelemetry** - Add distributed tracing
2. ⚠️ **TimescaleDB** - For time-series data
3. ⚠️ **Jest** - Frontend testing
4. ⚠️ **Playwright** - E2E testing

### Low Priority (Future)
1. ⚠️ **QuantConnect LEAN** - Full trading engine
2. ⚠️ **Apache Kafka** - High-throughput streaming
3. ⚠️ **Barter-rs** - Rust performance optimization

---

## 📦 Installation & Setup

### Backend Dependencies

```bash
# Technical Analysis
pip install TA-Lib  # Requires C library: brew install ta-lib (macOS) or apt-get install ta-lib (Linux)
pip install pandas-ta  # Pure Python alternative

# Backtesting
pip install backtrader

# Order Book
pip install orderbook

# Distributed Tracing (Future)
pip install opentelemetry-api opentelemetry-sdk opentelemetry-instrumentation-fastapi
```

### Frontend Dependencies

```bash
# Testing
npm install --save-dev jest @testing-library/react @testing-library/jest-dom

# E2E Testing
npm install --save-dev @playwright/test

# Advanced UI Components (Optional)
npm install antd
```

---

## 🎯 Integration Examples

### Example 1: TA-Lib Integration

```python
# backend/app/indicators/technical_indicators.py
import talib
import numpy as np
from typing import List

def calculate_rsi(prices: List[float], period: int = 14) -> List[float]:
    """Calculate RSI using TA-Lib"""
    np_prices = np.array(prices, dtype=np.float64)
    rsi = talib.RSI(np_prices, timeperiod=period)
    return rsi.tolist()

def calculate_macd(prices: List[float]) -> dict:
    """Calculate MACD using TA-Lib"""
    np_prices = np.array(prices, dtype=np.float64)
    macd, signal, hist = talib.MACD(np_prices)
    return {
        'macd': macd.tolist(),
        'signal': signal.tolist(),
        'histogram': hist.tolist()
    }
```

### Example 2: Backtrader Integration

```python
# backend/app/backtesting/backtrader_engine.py
import backtrader as bt
from app.models import Strategy

class StrategyAdapter(bt.Strategy):
    def __init__(self, strategy_config):
        self.strategy_config = strategy_config
        # Initialize indicators
        self.rsi = bt.indicators.RSI(self.data.close)
        
    def next(self):
        # Strategy logic
        if self.rsi < 30:
            self.buy()
        elif self.rsi > 70:
            self.sell()

def run_backtest(data, strategy_config):
    cerebro = bt.Cerebro()
    cerebro.adddata(data)
    cerebro.addstrategy(StrategyAdapter, strategy_config)
    cerebro.run()
    return cerebro.broker.getvalue()
```

### Example 3: Order Book Integration

```python
# backend/app/market_data/orderbook.py
from orderbook import OrderBook

class MarketOrderBook:
    def __init__(self, instrument: str):
        self.instrument = instrument
        self.orderbook = OrderBook()
        
    def update(self, order_data: dict):
        """Update order book with new order"""
        self.orderbook.process(order_data)
        
    def get_best_bid(self) -> float:
        """Get best bid price"""
        return self.orderbook.get_best_bid()
        
    def get_best_ask(self) -> float:
        """Get best ask price"""
        return self.orderbook.get_best_ask()
```

---

## 📊 Comparison Matrix

| Library | Performance | Ease of Use | Maintenance | License | Recommendation |
|---------|------------|-------------|-------------|---------|----------------|
| **TA-Lib** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐⭐ | BSD | ✅ Highly Recommended |
| **pandas-ta** | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | MIT | ✅ Good Alternative |
| **Backtrader** | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | GPL | ✅ Recommended |
| **QuantConnect LEAN** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | Apache | ⚠️ Consider |
| **TradingView Charts** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | Apache | ✅ Already Integrated |

---

## 🚀 Next Steps

1. **Immediate Actions**:
   - [ ] Add TA-Lib to requirements.txt
   - [ ] Integrate Backtrader for backtesting
   - [ ] Add Orderbook library for order book management
   - [ ] Set up Jest for frontend testing

2. **Short-term**:
   - [ ] Integrate OpenTelemetry for distributed tracing
   - [ ] Evaluate TimescaleDB for time-series data
   - [ ] Set up Playwright for E2E testing

3. **Long-term**:
   - [ ] Evaluate QuantConnect LEAN integration
   - [ ] Consider Apache Kafka for high-throughput scenarios
   - [ ] Explore Barter-rs for performance-critical paths

---

## 📚 Resources

- [TA-Lib Documentation](https://ta-lib.org/)
- [Backtrader Documentation](https://www.backtrader.com/)
- [QuantConnect LEAN](https://www.quantconnect.com/lean)
- [TradingView Lightweight Charts](https://www.tradingview.com/lightweight-charts/)
- [OpenTelemetry](https://opentelemetry.io/)

---

## ✅ Summary

**Recommended Immediate Integrations:**
1. ✅ TA-Lib / pandas-ta (Technical Indicators)
2. ✅ Backtrader (Backtesting)
3. ✅ Orderbook library (Order Book Management)
4. ✅ Jest (Frontend Testing)

**Already Integrated:**
- ✅ TradingView Lightweight Charts
- ✅ Prometheus/Grafana/Loki
- ✅ Material-UI
- ✅ React Query
- ✅ Zustand

**Future Considerations:**
- ⚠️ QuantConnect LEAN
- ⚠️ OpenTelemetry
- ⚠️ TimescaleDB
- ⚠️ Apache Kafka
