> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Reporting System - Financial Standards & Reports

## Overview

Comprehensive reporting system following **Indian financial standards** and **SEBI regulations** for trading systems. Includes daily summaries, trade reports, P&L statements, and compliance reports.

**Implementation Location**: `services/backend/src/api/v1/endpoints/reporting.py`

## Financial Standards Compliance

### 1. SEBI Regulations
- **Trade Reporting**: All trades must be reported
- **P&L Calculation**: Accurate profit/loss calculation using `Decimal` type
- **Tax Compliance**: Tax reporting (STT, stamp duty, etc.)
- **Audit Trail**: Complete audit trail via append-only `audit_log` table

### 2. Accounting Standards (Ind AS)
- **Realized P&L**: Only closed trades
- **Unrealized P&L**: Open positions marked-to-market
- **Cost Basis**: FIFO method
- **Commission & Charges**: Proper allocation
- **Decimal Precision**: All financial calculations use `Decimal` type (not `float`)

### 3. Tax Compliance
- **STT (Securities Transaction Tax)**: 0.025% on delivery, 0.1% on intraday
- **Stamp Duty**: State-wise rates
- **Brokerage**: As per broker
- **GST**: 18% on brokerage
- **Capital Gains**: Short-term vs Long-term

## Implementation Architecture

### Data Sources
- **Trade Data**: `PgTradeLogRepository`
  - Method: `aggregate_monthly_pnl()` for monthly P&L aggregation
  - Method: `aggregate_by_strategy()` for strategy-wise breakdown
- **Audit Trail**: `audit_log` table (append-only, SEBI-compliant)
- **Position Data**: Real-time positions from OMS
- **Order Data**: Order execution logs

### Calculation Methods
- **All money calculations**: Use `Decimal` type (enforced)
- **P&L aggregation**: Via repository methods
- **Charge calculation**: Includes commission, STT, stamp duty, GST
- **Net P&L**: Gross P&L minus all charges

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
- Realized P&L (using `Decimal`)
- Unrealized P&L (using `Decimal`)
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
- Audit Trail (from `audit_log` table)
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
    "win_rate": "62.22",
    "total_orders": 67,
    "filled_orders": 45,
    "rejected_orders": 2,
    "pending_orders": 20
  },
  "order_statistics": {
    "total_orders": 67,
    "market_orders": 40,
    "limit_orders": 27,
    "avg_execution_time_ms": "45.2",
    "avg_slippage": "0.05"
  },
  "position_summary": {
    "open_positions": 3,
    "closed_positions": 42,
    "total_exposure": "150000.00",
    "margin_used": "75000.00"
  },
  "pnl_summary": {
    "realized_pnl": "12500.00",
    "unrealized_pnl": "2500.00",
    "total_pnl": "15000.00",
    "realized_pnl_percent": "12.50",
    "total_pnl_percent": "15.00",
    "commission": "450.00",
    "stt": "125.00",
    "stamp_duty": "50.00",
    "gst": "81.00",
    "net_pnl": "13794.00"
  },
  "broker_performance": {
    "zerodha": {
      "orders": 35,
      "avg_latency_ms": "42.0",
      "success_rate": "98.50"
    },
    "fyers": {
      "orders": 32,
      "avg_latency_ms": "48.0",
      "success_rate": "97.00"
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

**Note**: All monetary values are `Decimal` type, represented as strings in JSON.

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
    "win_rate": "62.22",
    "profit_factor": "1.85",
    "avg_win": "1250.00",
    "avg_loss": "-675.00",
    "largest_win": "5000.00",
    "largest_loss": "-2000.00",
    "avg_trade_duration_minutes": 45
  },
  "trades": [
    {
      "trade_id": "TRD_20240115_001",
      "instrument": "NSE:NIFTY 50",
      "side": "BUY",
      "entry_time": "2024-01-15T09:30:00",
      "exit_time": "2024-01-15T10:15:00",
      "entry_price": "19500.00",
      "exit_price": "19600.00",
      "quantity": 50,
      "pnl": "5000.00",
      "pnl_percent": "5.13",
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
    "total": "12500.00",
    "by_instrument": {
      "NSE:NIFTY 50": "8000.00",
      "NSE:BANKNIFTY": "4500.00"
    },
    "by_strategy": {
      "EMA Crossover": "10000.00",
      "Momentum": "2500.00"
    },
    "by_broker": {
      "zerodha": "7000.00",
      "fyers": "5500.00"
    }
  },
  "unrealized_pnl": {
    "total": "2500.00",
    "open_positions": 3,
    "by_instrument": {...}
  },
  "charges": {
    "commission": "450.00",
    "stt": "125.00",
    "stamp_duty": "50.00",
    "gst": "81.00",
    "total_charges": "706.00"
  },
  "net_pnl": {
    "realized": "11794.00",
    "unrealized": "2500.00",
    "total": "14294.00"
  },
  "tax_summary": {
    "short_term_capital_gains": "12500.00",
    "long_term_capital_gains": "0.00",
    "taxable_amount": "12500.00"
  }
}
```

**All values are `Decimal` type for financial accuracy.**

## Report Generation System

### Architecture

```
Report Request
    ↓
Report Generator (services/backend/src/api/v1/endpoints/reporting.py)
    ├─→ Data Aggregator (PgTradeLogRepository)
    ├─→ Calculator (P&L, Metrics) - uses Decimal
    ├─→ Formatter (PDF/Excel/JSON)
    └─→ Scheduler (Auto-generation via Celery Beat)
```

### Components

1. **Data Aggregator**: Collects data from `PgTradeLogRepository`
   - `aggregate_monthly_pnl()` - Monthly P&L aggregation
   - `aggregate_by_strategy()` - Strategy-wise breakdown

2. **P&L Calculator**: Calculates profit/loss with charges
   - **Critical**: Uses `Decimal` type for all money calculations
   - Includes commission, STT, stamp duty, GST

3. **Metrics Calculator**: Calculates performance metrics
   - Sharpe ratio, Sortino ratio, max drawdown
   - Win rate, profit factor

4. **Formatter**: Formats reports (PDF, Excel, JSON)
   - PDF: Professional formatting with charts
   - Excel: Detailed data with formulas
   - JSON: API consumption

5. **Scheduler**: Auto-generates reports via Celery Beat
   - Daily EOD summary
   - Weekly performance
   - Monthly compliance

## Financial Standards Implementation

### 1. P&L Calculation Standards

**Realized P&L:**
- Only closed trades
- FIFO method for cost basis
- Include all charges
- **Use `Decimal` type** (enforced)

**Unrealized P&L:**
- Mark-to-market for open positions
- Based on last traded price
- **Use `Decimal` type** (enforced)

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

### 4. Audit Trail

**SEBI-Compliant Audit Log:**
- Location: `audit_log` table in PostgreSQL
- Type: Append-only (no updates/deletes)
- Records: All order placements, modifications, cancellations
- Retention: 7 years (regulatory requirement)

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

Endpoints in `services/backend/src/api/v1/endpoints/reporting.py`:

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
- Archive to S3 (AWS) for long-term storage
- Retention: 7 years (SEBI compliance)
- Indexed for quick retrieval

## Data Integrity

### Decimal Type Enforcement
- **All money calculations**: `Decimal` type
- **No `float` usage**: Financial accuracy guaranteed
- **Repository methods**: Return `Decimal` values
- **JSON serialization**: Decimals converted to strings

### Audit Trail
- **Append-only log**: No modifications allowed
- **Every order action**: Logged with timestamp
- **User attribution**: Who placed/modified/cancelled
- **SEBI compliance**: 7-year retention

## Conclusion

Comprehensive reporting system with:
- ✅ Day End Summary
- ✅ Trade Summary
- ✅ P&L Summary
- ✅ Performance Reports
- ✅ Compliance Reports
- ✅ Financial Standards Compliance (`Decimal` type)
- ✅ SEBI Regulations Compliance (audit trail)
- ✅ Tax Reporting
- ✅ Data aggregation via `PgTradeLogRepository`
- ✅ Append-only `audit_log` table
