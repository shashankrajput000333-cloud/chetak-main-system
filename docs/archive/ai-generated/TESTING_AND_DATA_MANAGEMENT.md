> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🧪 Testing & Historical Data Management

**Date**: 2024-12-19  
**Status**: ✅ **Implemented**

---

## 📋 Overview

Comprehensive business flow testing with mock data, UI-backend integration testing, and historical data storage in database for backtesting.

---

## ✅ Implemented Features

### 1. Historical Data Storage in Database

#### Database Model
- ✅ Created `HistoricalData` model (`backend/app/models/historical_data.py`)
- ✅ Stores OHLCV data with timestamps
- ✅ Indexed for fast queries
- ✅ Unique constraint on (instrument, interval, timestamp)

#### Service Layer
- ✅ `HistoricalDataService` (`backend/app/services/historical_data_service.py`)
- ✅ Download from broker and store in DB
- ✅ Retrieve data for backtesting
- ✅ Check available data
- ✅ Delete data (admin only)

#### API Endpoints
- ✅ `POST /api/v1/historical-data/download` - Download and store data
- ✅ `GET /api/v1/historical-data/retrieve` - Retrieve data
- ✅ `GET /api/v1/historical-data/available` - List available data
- ✅ `DELETE /api/v1/historical-data/delete` - Delete data

### 2. Backtesting Integration

#### Updated Backtest Engine
- ✅ Backtest endpoint now uses database first
- ✅ Falls back to file system if DB is empty
- ✅ Error message guides users to download data first

### 3. Comprehensive Testing

#### Business Flow Tests
- ✅ `test_complete_trading_flow` - Order → Fill → Position → Trade
- ✅ `test_historical_data_download_and_storage` - Download and store data
- ✅ `test_backtesting_with_stored_data` - Backtest using DB data
- ✅ `test_order_to_trade_completion_flow` - Complete order lifecycle
- ✅ `test_historical_data_availability_check` - Data availability

#### UI-Backend Integration Tests
- ✅ `test_historical_data_download_api` - API endpoint test
- ✅ `test_historical_data_retrieve_api` - Data retrieval test
- ✅ `test_backtest_with_database_data` - Backtest API test
- ✅ `test_trading_flow_api` - Trading API flow test
- ✅ `test_available_data_api` - Available data API test

---

## 🗄️ Database Schema

### HistoricalData Table

```sql
CREATE TABLE historical_data (
    id SERIAL PRIMARY KEY,
    instrument VARCHAR(100) NOT NULL,
    interval VARCHAR(20) NOT NULL,
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    open FLOAT NOT NULL,
    high FLOAT NOT NULL,
    low FLOAT NOT NULL,
    close FLOAT NOT NULL,
    volume INTEGER NOT NULL DEFAULT 0,
    source VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE (instrument, interval, timestamp)
);

CREATE INDEX idx_instrument_interval_timestamp 
ON historical_data (instrument, interval, timestamp);
```

---

## 📊 Usage Examples

### Download Historical Data

```python
from app.services.historical_data_service import HistoricalDataService
from datetime import datetime, timedelta

service = HistoricalDataService(db_session)

result = await service.download_and_store(
    instrument="NSE:SBIN-EQ",
    interval="5min",
    start_date=datetime.now() - timedelta(days=30),
    end_date=datetime.now(),
    broker="fyers",
    overwrite=False
)
```

### Retrieve Data for Backtesting

```python
df = await service.get_data(
    instrument="NSE:SBIN-EQ",
    interval="5min",
    start_date=start_date,
    end_date=end_date
)
```

### Check Available Data

```python
available = await service.get_available_data(
    instrument="NSE:SBIN-EQ",
    interval="5min"
)
```

---

## 🧪 Running Tests

### Business Flow Tests

```bash
pytest backend/tests/integration/test_business_flows.py -v
```

### UI-Backend Integration Tests

```bash
pytest backend/tests/integration/test_ui_backend_integration.py -v
```

### All Integration Tests

```bash
pytest backend/tests/integration/ -v
```

---

## 🔄 Workflow

### 1. Download Historical Data

```bash
# Via API
POST /api/v1/historical-data/download
{
    "instrument": "NSE:SBIN-EQ",
    "interval": "5min",
    "start_date": "2024-11-19T00:00:00",
    "end_date": "2024-12-19T00:00:00",
    "broker": "fyers"
}
```

### 2. Check Available Data

```bash
GET /api/v1/historical-data/available?instrument=NSE:SBIN-EQ&interval=5min
```

### 3. Run Backtest

```bash
POST /api/v1/backtest/run
{
    "strategy_id": 1,
    "instrument": "NSE:SBIN-EQ",
    "interval": "5min",
    "start_date": "2024-11-19T00:00:00",
    "end_date": "2024-12-19T00:00:00"
}
```

---

## 📝 Migration

Run migration to create historical_data table:

```bash
cd backend
alembic upgrade head
```

---

## ✅ Testing Status

- ✅ Business flow tests implemented
- ✅ UI-backend integration tests implemented
- ✅ Historical data storage working
- ✅ Backtesting uses database data
- ✅ Mock data integration complete

---

**Status**: ✅ **Complete - Ready for Testing**
