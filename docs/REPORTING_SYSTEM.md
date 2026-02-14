# Reporting System - Financial Standards & Reports

## Overview

Comprehensive reporting system following **Indian financial standards** and **SEBI regulations** for trading systems. Includes daily summaries, trade reports, P&L statements, and compliance reports.

## Financial Standards Compliance

### 1. SEBI Regulations
- **Trade Reporting**: All trades must be reported
- **P&L Calculation**: Accurate profit/loss calculation
- **Tax Compliance**: Tax reporting (STT, stamp duty, etc.)
- **Audit Trail**: Complete audit trail for all transactions

### 2. Accounting Standards (Ind AS)
- **Realized P&L**: Only closed trades
- **Unrealized P&L**: Open positions
- **Cost Basis**: FIFO/LIFO methods
- **Commission & Charges**: Proper allocation

### 3. Tax Compliance
- **STT (Securities Transaction Tax)**: 0.025% on delivery, 0.1% on intraday
- **Stamp Duty**: State-wise rates
- **Brokerage**: As per broker
- **GST**: 18% on brokerage
- **Capital Gains**: Short-term vs Long-term

## Report Types

### 1. Day End Summary Report

**Purpose**: Complete summary of trading day

**Sections:**
- Trading Summary
- Order Statistics
- Position Summary
- P&L Summary
- Broker Performance
- Error Summary

**Format**: PDF, Excel, JSON

**Generated**: Automatically at end of trading day (3:30 PM IST)

### 2. Trade Summary Report

**Purpose**: Detailed trade-by-trade analysis

**Sections:**
- Trade List (all trades)
- Trade Statistics
- Win/Loss Analysis
- Best/Worst Trades
- Trade Duration Analysis

**Format**: PDF, Excel, CSV

**Generated**: On-demand or scheduled

### 3. P&L Summary Report

**Purpose**: Profit & Loss statement

**Sections:**
- Realized P&L
- Unrealized P&L
- Total P&L
- P&L by Instrument
- P&L by Strategy
- P&L by Broker
- Tax Summary

**Format**: PDF, Excel

**Generated**: Daily, Weekly, Monthly

### 4. Performance Report

**Purpose**: Strategy and system performance

**Sections:**
- Performance Metrics (Sharpe, Sortino, etc.)
- Equity Curve
- Drawdown Analysis
- Win Rate Analysis
- Risk Metrics

**Format**: PDF with charts

**Generated**: Weekly, Monthly

### 5. Compliance Report

**Purpose**: Regulatory compliance

**Sections:**
- Trade Reporting
- Position Limits
- Risk Limits
- Audit Trail
- Error Logs

**Format**: PDF

**Generated**: Monthly, Quarterly

## Report Structure

### Day End Summary Report

```json
{
  "report_date": "2024-01-15",
  "trading_summary": {
    "total_trades": 45,
    "winning_trades": 28,
    "losing_trades": 17,
    "win_rate": 62.22,
    "total_orders": 67,
    "filled_orders": 45,
    "rejected_orders": 2,
    "pending_orders": 20
  },
  "order_statistics": {
    "total_orders": 67,
    "market_orders": 40,
    "limit_orders": 27,
    "avg_execution_time_ms": 45.2,
    "avg_slippage": 0.05
  },
  "position_summary": {
    "open_positions": 3,
    "closed_positions": 42,
    "total_exposure": 150000.0,
    "margin_used": 75000.0
  },
  "pnl_summary": {
    "realized_pnl": 12500.0,
    "unrealized_pnl": 2500.0,
    "total_pnl": 15000.0,
    "realized_pnl_percent": 12.5,
    "total_pnl_percent": 15.0,
    "commission": 450.0,
    "stt": 125.0,
    "stamp_duty": 50.0,
    "gst": 81.0,
    "net_pnl": 13794.0
  },
  "broker_performance": {
    "zerodha": {
      "orders": 35,
      "avg_latency_ms": 42.0,
      "success_rate": 98.5
    },
    "fyers": {
      "orders": 32,
      "avg_latency_ms": 48.0,
      "success_rate": 97.0
    }
  },
  "error_summary": {
    "total_errors": 5,
    "order_timeouts": 2,
    "connection_errors": 2,
    "validation_errors": 1
  }
}
```

### Trade Summary Report

```json
{
  "period": {
    "start": "2024-01-15",
    "end": "2024-01-15"
  },
  "trade_statistics": {
    "total_trades": 45,
    "winning_trades": 28,
    "losing_trades": 17,
    "win_rate": 62.22,
    "profit_factor": 1.85,
    "avg_win": 1250.0,
    "avg_loss": -675.0,
    "largest_win": 5000.0,
    "largest_loss": -2000.0,
    "avg_trade_duration_minutes": 45
  },
  "trades": [
    {
      "trade_id": "TRD_20240115_001",
      "instrument": "NSE:NIFTY 50",
      "side": "BUY",
      "entry_time": "2024-01-15T09:30:00",
      "exit_time": "2024-01-15T10:15:00",
      "entry_price": 19500.0,
      "exit_price": 19600.0,
      "quantity": 50,
      "pnl": 5000.0,
      "pnl_percent": 5.13,
      "duration_minutes": 45,
      "exit_reason": "TARGET"
    }
  ],
  "best_trades": [...],
  "worst_trades": [...]
}
```

### P&L Summary Report

```json
{
  "period": {
    "start": "2024-01-15",
    "end": "2024-01-15"
  },
  "realized_pnl": {
    "total": 12500.0,
    "by_instrument": {
      "NSE:NIFTY 50": 8000.0,
      "NSE:BANKNIFTY": 4500.0
    },
    "by_strategy": {
      "EMA Crossover": 10000.0,
      "Momentum": 2500.0
    },
    "by_broker": {
      "zerodha": 7000.0,
      "fyers": 5500.0
    }
  },
  "unrealized_pnl": {
    "total": 2500.0,
    "open_positions": 3,
    "by_instrument": {...}
  },
  "charges": {
    "commission": 450.0,
    "stt": 125.0,
    "stamp_duty": 50.0,
    "gst": 81.0,
    "total_charges": 706.0
  },
  "net_pnl": {
    "realized": 11794.0,
    "unrealized": 2500.0,
    "total": 14294.0
  },
  "tax_summary": {
    "short_term_capital_gains": 12500.0,
    "long_term_capital_gains": 0.0,
    "taxable_amount": 12500.0
  }
}
```

## Report Generation System

### Architecture

```
Report Request
    ↓
Report Generator
    ├─→ Data Aggregator
    ├─→ Calculator (P&L, Metrics)
    ├─→ Formatter (PDF/Excel/JSON)
    └─→ Scheduler (Auto-generation)
```

### Components

1. **Data Aggregator**: Collects data from database
2. **P&L Calculator**: Calculates profit/loss with charges
3. **Metrics Calculator**: Calculates performance metrics
4. **Formatter**: Formats reports (PDF, Excel, JSON)
5. **Scheduler**: Auto-generates reports

## Implementation

### Report Generator

```python
class ReportGenerator:
    """Generate various reports"""
    
    async def generate_day_end_summary(self, date: datetime) -> DayEndSummary:
        """Generate day end summary"""
        pass
    
    async def generate_trade_summary(self, start: datetime, end: datetime) -> TradeSummary:
        """Generate trade summary"""
        pass
    
    async def generate_pnl_summary(self, start: datetime, end: datetime) -> PnLSummary:
        """Generate P&L summary"""
        pass
    
    async def generate_performance_report(self, period: str) -> PerformanceReport:
        """Generate performance report"""
        pass
```

### P&L Calculator

```python
class PnLCalculator:
    """Calculate P&L with charges"""
    
    def calculate_realized_pnl(self, trades: List[Trade]) -> float:
        """Calculate realized P&L"""
        pass
    
    def calculate_charges(self, trades: List[Trade]) -> Dict:
        """Calculate charges (STT, stamp duty, etc.)"""
        pass
    
    def calculate_net_pnl(self, gross_pnl: float, charges: Dict) -> float:
        """Calculate net P&L"""
        pass
```

## Financial Standards Implementation

### 1. P&L Calculation Standards

**Realized P&L:**
- Only closed trades
- FIFO method for cost basis
- Include all charges

**Unrealized P&L:**
- Mark-to-market for open positions
- Based on last traded price

### 2. Charge Calculation

**STT (Securities Transaction Tax):**
- Delivery: 0.025% of turnover
- Intraday: 0.1% of turnover

**Stamp Duty:**
- State-wise rates
- Typically 0.003% of turnover

**Brokerage:**
- As per broker
- Usually 0.03% to 0.05%

**GST:**
- 18% on brokerage

### 3. Tax Reporting

**Short-term Capital Gains:**
- Holding < 1 year
- Taxed as per income tax slab

**Long-term Capital Gains:**
- Holding >= 1 year
- 10% tax (if > ₹1L exemption)

## Report Formats

### PDF Reports
- Professional formatting
- Charts and graphs
- Branded templates
- Print-ready

### Excel Reports
- Detailed data
- Formulas for calculations
- Pivot tables
- Charts

### JSON Reports
- API consumption
- Programmatic access
- Integration with other systems

## Scheduled Reports

### Daily Reports
- Day End Summary (3:30 PM IST)
- Trade Summary
- P&L Summary

### Weekly Reports
- Performance Report
- Strategy Performance

### Monthly Reports
- Comprehensive P&L
- Compliance Report
- Tax Summary

## API Endpoints

```
GET /api/v1/reports/day-end/{date}
GET /api/v1/reports/trades?start={start}&end={end}
GET /api/v1/reports/pnl?start={start}&end={end}
GET /api/v1/reports/performance?period={period}
GET /api/v1/reports/compliance?period={period}
POST /api/v1/reports/generate
GET /api/v1/reports/download/{report_id}
```

## Report Storage

- Store reports in database
- Archive to S3 (AWS)
- Retention: 7 years (compliance)
- Indexed for quick retrieval

## Conclusion

Comprehensive reporting system with:
- ✅ Day End Summary
- ✅ Trade Summary
- ✅ P&L Summary
- ✅ Performance Reports
- ✅ Compliance Reports
- ✅ Financial Standards Compliance
- ✅ SEBI Regulations Compliance
- ✅ Tax Reporting
