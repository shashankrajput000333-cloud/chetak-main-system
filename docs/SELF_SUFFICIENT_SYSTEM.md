# Self-Sufficient System Documentation

## Overview

The trading system is designed to be **self-sufficient** with automatic updates, market awareness, and maintenance capabilities.

## Features

### 1. Market Calendar Awareness
- **Automatic Holiday Detection**: Fetches NSE/BSE holidays automatically
- **Trading Hours Validation**: Knows when markets are open/closed
- **Crypto Market Support**: 24/7 crypto market awareness
- **Daily Updates**: Automatically updates calendar daily

**Usage:**
```python
from app.services.market_calendar import market_calendar

# Check if market is open
is_open = market_calendar.is_market_open(date.today(), "NSE")

# Check trading hours
is_trading = market_calendar.is_trading_hours(datetime.now(), "NSE")
```

### 2. Instrument Updates
- **Multi-Exchange Support**: NSE, BSE, Binance, Exness
- **Automatic Updates**: Daily instrument list updates
- **Version Tracking**: Tracks update timestamps
- **Error Handling**: Graceful failure handling

**Usage:**
```python
from app.services.instrument_updater import InstrumentUpdater

updater = InstrumentUpdater(db)
await updater.update_all_instruments()
```

### 3. Market Data Synchronization
- **Multiple Brokers**: Primary and backup brokers
- **Automatic Failover**: Switches to backup on failure
- **Data Validation**: Ensures data authenticity
- **Consistency Checks**: Compares data across brokers

**Usage:**
```python
from app.services.market_data_sync import MarketDataSync

sync = MarketDataSync(db)
sync.set_broker_priority(
    primary=["zerodha", "fyers"],
    backup=["shoonya", "upstox"]
)

data = await sync.fetch_market_data("NSE:NIFTY 50")
```

### 4. Library Tracking
- **Version Monitoring**: Tracks library versions
- **Update Detection**: Identifies available updates
- **Security Scanning**: Checks for vulnerabilities
- **Weekly Reports**: Automated weekly checks

**Usage:**
```python
from app.core.library_tracker import LibraryTracker

tracker = LibraryTracker("requirements.txt")
report = tracker.generate_report()
```

### 5. Project File Tracking
- **File Inventory**: Tracks all project files
- **Purpose Documentation**: Documents file purposes
- **Unused File Detection**: Identifies unused files
- **Structure Reports**: Generates project structure

**Usage:**
```python
from app.core.project_tracker import project_tracker

# Track a file
project_tracker.track_file(
    "app/services/new_service.py",
    purpose="New service for feature X",
    category="service"
)

# Generate report
report = project_tracker.generate_report()
```

### 6. Standards Checking
- **Code Quality**: PEP 8 compliance
- **Type Hints**: Validates type annotations
- **Docstrings**: Checks documentation
- **Naming Conventions**: Validates naming

**Usage:**
```python
from app.core.standards_checker import StandardsChecker

checker = StandardsChecker(".")
report = checker.check_project()
```

## Scheduled Tasks

### Daily Tasks (2 AM IST)
1. **Market Calendar Update**: Fetches latest holidays
2. **Instrument Update**: Updates instrument lists

### Weekly Tasks (Monday 3 AM IST)
1. **Library Check**: Checks for updates and vulnerabilities

## API Endpoints

### System Management
- `GET /api/v1/system/market-calendar/status` - Market calendar status
- `POST /api/v1/system/market-calendar/update` - Update calendar
- `POST /api/v1/system/instruments/update` - Update instruments
- `GET /api/v1/system/instruments/status` - Instrument status
- `GET /api/v1/system/libraries/report` - Library report
- `GET /api/v1/system/project/report` - Project report
- `GET /api/v1/system/standards/report` - Standards report

## Benefits

### 1. Reduced Manual Intervention
- No need to manually update holidays
- No need to manually update instruments
- No need to manually check library versions

### 2. Reliability
- Automatic failover to backup brokers
- Data validation ensures authenticity
- Error handling prevents crashes

### 3. Maintainability
- File tracking prevents orphaned files
- Standards checking ensures code quality
- Library tracking prevents security issues

### 4. Market Awareness
- Knows when markets are closed
- Validates trading hours
- Supports multiple markets (NSE, BSE, Crypto)

## Configuration

### Market Calendar
```python
# Trading hours (IST)
nse_trading_hours = {
    "pre_market": {"start": "09:00", "end": "09:15"},
    "normal": {"start": "09:15", "end": "15:30"},
    "post_market": {"start": "15:40", "end": "16:00"}
}
```

### Broker Priority
```python
sync_service.set_broker_priority(
    primary=["zerodha", "fyers"],
    backup=["shoonya", "upstox"]
)
```

## Future Enhancements

### Planned Features
1. **Binance Integration**: Full Binance API integration
2. **Exness Integration**: Full Exness API integration
3. **More Exchanges**: Support for more crypto exchanges
4. **Advanced Analytics**: Market data analytics
5. **Alert System**: Automated alerts for updates

## Conclusion

The system is designed to be **self-sufficient** with:
- ✅ Automatic market calendar updates
- ✅ Automatic instrument updates
- ✅ Automatic library tracking
- ✅ Automatic data synchronization
- ✅ Automatic failover and backup
- ✅ Automatic standards checking
- ✅ Automatic file tracking

**Result**: Minimal manual intervention required, maximum reliability and maintainability!
