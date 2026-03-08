> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Self-Sufficient System Documentation

## Overview

The Chetak platform is designed to operate autonomously with minimal manual intervention. The system maintains market awareness, handles data synchronization, performs self-diagnostics, and adapts to market conditions automatically.

## Implemented Features

### 1. Market Calendar Awareness

**Location**: `packages/chetak-models/src/chetak_models/market_calendar.py`

The `IndianMarketCalendar` class provides comprehensive market hours and holiday management:

**Capabilities**:
- NSE/BSE holiday calendar (2024-2026)
- Trading hours validation (pre-market, normal, post-market)
- Expiry day detection (monthly/weekly options)
- Next/previous trading day calculation

**Usage**:
```python
from chetak_models.market_calendar import IndianMarketCalendar

calendar = IndianMarketCalendar()

# Check if today is a trading day
if calendar.is_trading_day(date.today()):
    print("Markets are open today")

# Check current market hours
if calendar.is_market_hours(datetime.now()):
    print("Market is currently trading")

# Check if expiry day
if calendar.is_expiry_day(date.today()):
    print("Today is weekly options expiry")

# Get next trading day
next_day = calendar.next_trading_day(date.today())
```

**Holiday Data** (2024-2026):
- Republic Day (Jan 26)
- Holi (variable)
- Good Friday (variable)
- Ambedkar Jayanti (Apr 14)
- Maharashtra Day (May 1)
- Independence Day (Aug 15)
- Gandhi Jayanti (Oct 2)
- Diwali (variable)
- Guru Nanak Jayanti (variable)
- Christmas (Dec 25)

**Trading Hours** (IST):
```python
{
    "pre_market": {"start": "09:00", "end": "09:15"},
    "normal": {"start": "09:15", "end": "15:30"},
    "post_market": {"start": "15:40", "end": "16:00"}
}
```

**Expiry Detection**:
- Monthly expiry: Last Thursday of the month
- Weekly expiry: Every Thursday (Nifty, Bank Nifty)

### 2. Instruments Master Table

**Location**: `infrastructure/timescaledb/init.sql`

Centralized instrument metadata storage:

```sql
CREATE TABLE instruments (
    symbol TEXT PRIMARY KEY,
    exchange TEXT NOT NULL,           -- NSE, BSE, MCX
    segment TEXT NOT NULL,             -- EQ, FUT, OPT, CUR
    name TEXT,
    lot_size INTEGER DEFAULT 1,
    tick_size DECIMAL(10, 4),
    circuit_limit_pct DECIMAL(5, 2),
    expiry_date DATE,                  -- For derivatives
    strike_price DECIMAL(20, 4),       -- For options
    option_type TEXT,                  -- CE or PE
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
```

**Fields**:
- `symbol`: Trading symbol (e.g., "NIFTY24FEB19800CE")
- `exchange`: Exchange code
- `segment`: Market segment
- `lot_size`: Contract lot size (1 for equity, 25/50/75 for F&O)
- `tick_size`: Minimum price movement (₹0.05 for equity, ₹0.05 for Nifty)
- `circuit_limit_pct`: Daily price limit (5%, 10%, 20%)
- `expiry_date`: Contract expiry (derivatives only)
- `strike_price`: Strike price (options only)
- `option_type`: CE (Call) or PE (Put)

**Indexes**:
```sql
CREATE INDEX idx_instruments_exchange ON instruments(exchange);
CREATE INDEX idx_instruments_segment ON instruments(segment);
CREATE INDEX idx_instruments_expiry ON instruments(expiry_date);
```

### 3. Automated Sync Tasks (Celery Beat)

**Location**: `services/worker/src/celery_app.py`

Scheduled tasks run automatically without manual intervention:

#### Position Reconciliation (Every 5 minutes during market hours)

**Task**: `sync-positions-5m`
**Schedule**: `*/5 9-16 * * 1-5` (every 5 min, Mon-Fri, 9 AM - 4 PM IST)

```python
@shared_task
async def sync_positions():
    """
    Reconcile positions between broker and local database

    - Fetch positions from all connected brokers
    - Compare with OMS positions table
    - Flag discrepancies for manual review
    - Auto-correct if within tolerance (1 lot)
    """
    # Implementation in order_tasks.py
    ...
```

#### End-of-Day Summary Report (Daily at 15:45 IST)

**Task**: `eod-summary-report`
**Schedule**: `45 15 * * 1-5`

```python
@shared_task
async def generate_eod_report():
    """
    Generate end-of-day summary

    - Daily P&L (realized + unrealized)
    - Strategy-wise performance
    - Top gainers/losers
    - Risk metrics (VAR, max drawdown)
    - Send notification via Telegram
    """
    # Implementation in reporting_tasks.py
    ...
```

#### Historical Data Download (Daily at 16:30 IST)

**Task**: `download-historical-daily`
**Schedule**: `30 16 * * 1-5`

```python
@shared_task
async def download_historical_data_daily():
    """
    Download today's OHLCV data

    - Fetch 1-minute candles from broker
    - Store in TimescaleDB (market_data.ohlcv_1m)
    - Run data quality checks
    - Fill any intraday gaps
    """
    # Implementation in historical_data.py
    ...
```

#### Data Gap Detection and Backfill (Daily at 17:00 IST)

**Task**: `auto-gap-backfill-daily`
**Schedule**: `0 17 * * 1-5`

```python
@shared_task
async def detect_and_backfill_gaps():
    """
    Detect and auto-fill data gaps

    - Query TimescaleDB for missing candles
    - Cross-reference with market calendar
    - Download missing data from broker
    - Log gaps to postgres.data_gaps table
    """
    # Implementation in historical_data.py
    ...
```

**Gap Detection Logic**:
```python
# Pseudo-code
gaps = []
for symbol in active_symbols:
    expected_candles = calendar.trading_minutes(start_date, end_date)
    actual_candles = db.count_candles(symbol, start_date, end_date)

    if actual_candles < expected_candles:
        missing = expected_candles - actual_candles
        gaps.append({
            "symbol": symbol,
            "missing_candles": missing,
            "date_range": (start_date, end_date)
        })

# Auto-backfill if < 100 candles missing
for gap in gaps:
    if gap["missing_candles"] < 100:
        await download_historical_data(gap["symbol"], ...)
```

#### Corporate Actions Adjustment (Weekly, Sunday 04:00 IST)

**Task**: `apply-corp-actions-weekly`
**Schedule**: `0 4 * * 0`

```python
@shared_task
async def apply_corporate_actions_weekly():
    """
    Apply splits/dividends to historical data

    - Fetch corporate actions from NSE
    - Calculate adjustment ratios
    - Update OHLCV prices retroactively
    - Mark adjusted candles in database
    """
    # Implementation in historical_data.py
    ...
```

**Adjustment Calculation**:
```python
# Stock split (1:2)
adjustment_ratio = 0.5
adjusted_price = original_price * adjustment_ratio

# Dividend (₹10 per share)
ex_dividend_date = datetime(2024, 2, 15)
if candle.time < ex_dividend_date:
    adjusted_price = candle.close - dividend_amount
```

### 4. ML Model Training Pipeline

**Location**: `services/worker/src/ml/model_trainer.py`

Automated model training and retraining:

**Features**:
- XGBoost regression for price prediction
- LightGBM for classification (buy/sell/hold)
- Feature engineering (technical indicators, volume profiles)
- Walk-forward optimization
- Model versioning and A/B testing

**Training Schedule**:
- Weekly retraining (Sunday 02:00 IST)
- Triggered retraining on performance degradation

```python
@shared_task
async def train_ml_models():
    """
    Train ML models on latest data

    - Fetch last 365 days of OHLCV + tick data
    - Engineer features (RSI, MACD, volume, OI)
    - Train XGBoost/LightGBM models
    - Validate on out-of-sample data
    - Deploy if performance > threshold
    """
    # Implementation in model_trainer.py
    ...
```

### 5. Config Hot Reload

**Location**: `services/strategy-engine/src/engine.py`

Strategy configuration updates without restart:

**Mechanism**: Redis pub/sub

```python
class StrategyEngine:
    async def start_config_listener(self):
        """
        Listen for config updates via Redis pub/sub

        Channel: strategy-config-updates
        """
        pubsub = redis_client.pubsub()
        await pubsub.subscribe("strategy-config-updates")

        async for message in pubsub.listen():
            config = json.loads(message["data"])
            await self.reload_strategy(config["strategy_id"])
```

**Publishing Config Updates**:
```python
# From backend API
await redis_client.publish(
    "strategy-config-updates",
    json.dumps({
        "strategy_id": "mean_reversion_nifty",
        "params": {"entry_threshold": 2.5}
    })
)
```

### 6. Code Quality Automation

**Linting**: `ruff check services/ packages/`
**Type Checking**: `mypy services/backend/src/`
**Testing**: `pytest`, `vitest`

**Pre-commit Hooks** (`.pre-commit-config.yaml`):
- Ruff auto-formatting
- Mypy type checking
- Import sorting (isort)
- Trailing whitespace removal

**CI/CD Integration**: See `docs/CI_CD_PIPELINE.md`

## System Autonomy Features

### 1. Automatic Failover

**Feed Processor**: Switches to backup broker on connection loss (see `MARKET_DATA_SYNC.md`)

**OMS**: Multi-broker order routing with automatic retry

### 2. Self-Healing

**Strategy Engine**:
- Restarts failed strategies (max 3 retries)
- Logs errors to database for debugging
- Notifies via Telegram on repeated failures

**Feed Processor**:
- Auto-reconnects on WebSocket drop
- Exponential backoff (1s, 2s, 4s, 8s, max 60s)

### 3. Resource Monitoring

**Celery Worker**:
- Task queue length monitoring
- Worker autoscaling (min 2, max 10 workers)
- Memory leak detection (restart after 1000 tasks)

**Redis**:
- Memory usage alerts (> 80%)
- Eviction policy: `volatile-lru` (evict least recently used keys with TTL)

**TimescaleDB**:
- Automatic chunk compression (after 7 days)
- Retention policy: 2 years for 1-minute candles

### 4. Notification System

**Channels**: Telegram, Email, In-App
**Location**: `services/worker/src/notifications/channels/builtin_channels.py`

**Automated Notifications**:
- Daily EOD report (15:45 IST)
- Position reconciliation failures
- Data gap detection
- ML model performance degradation
- Strategy stop-loss hits
- Circuit breaker triggers

**Telegram Bot**: `services/telegram-bot/`

### 5. Data Integrity Checks

**Tick Validation** (Feed Processor):
- Price must be > 0
- Price within circuit limits (±5%/10%/20%)
- Timestamp within 5 seconds of current time
- Volume >= 0

**OHLCV Validation** (Historical Data Tasks):
- High >= Low
- Open/Close within High/Low range
- Volume >= 0
- No future timestamps

## Not Implemented (Future Enhancements)

The following features from the old documentation are NOT currently implemented:

- ❌ `InstrumentUpdater` class (manual instrument updates required)
- ❌ `LibraryTracker` class (manual dependency management)
- ❌ `project_tracker` module (no automated file tracking)
- ❌ `StandardsChecker` class (linting is manual or CI-based)
- ❌ `/api/v1/system/*` endpoints (no system management API)

These may be added in future versions based on operational requirements.

## Configuration Files

### Celery Beat Schedule

**Location**: `services/worker/src/celery_app.py`

```python
app.conf.beat_schedule = {
    "sync-positions-5m": {
        "task": "tasks.order_tasks.sync_positions",
        "schedule": crontab(minute="*/5", hour="9-16", day_of_week="1-5"),
    },
    "eod-summary-report": {
        "task": "tasks.reporting_tasks.generate_eod_report",
        "schedule": crontab(hour=15, minute=45, day_of_week="1-5"),
    },
    "download-historical-daily": {
        "task": "tasks.historical_data.download_historical_data_daily",
        "schedule": crontab(hour=16, minute=30, day_of_week="1-5"),
    },
    "auto-gap-backfill-daily": {
        "task": "tasks.historical_data.detect_and_backfill_gaps",
        "schedule": crontab(hour=17, minute=0, day_of_week="1-5"),
    },
    "apply-corp-actions-weekly": {
        "task": "tasks.historical_data.apply_corporate_actions_weekly",
        "schedule": crontab(hour=4, minute=0, day_of_week=0),
    },
}
```

### Market Calendar

**Location**: `packages/chetak-models/src/chetak_models/market_calendar.py`

Holidays are hardcoded for 2024-2026. For years beyond, manual update required.

## Benefits of Self-Sufficiency

### 1. Reduced Manual Intervention
- No need to manually download historical data
- No need to manually reconcile positions
- No need to manually apply corporate actions
- No need to restart services for config changes

### 2. Reliability
- Automatic failover prevents single point of failure
- Position reconciliation catches broker API bugs
- Data gap detection ensures backtest accuracy

### 3. Maintainability
- Celery Beat schedule is version-controlled
- Market calendar is code-based (no external API dependencies)
- Automated testing catches regressions

### 4. Market Awareness
- Knows when markets are closed (prevents failed API calls)
- Validates trading hours (prevents off-market orders)
- Detects expiry days (for options strategies)

## Monitoring Dashboard

**Recommended Metrics**:
- Celery task success rate (> 99%)
- Data gap count per day (< 5)
- Position reconciliation discrepancies (< 2 per week)
- ML model accuracy (> 55% for classification)

**Alerting Thresholds**:
- Critical: Position discrepancy > 5 lots
- Warning: Data gap > 100 candles
- Info: Config reload successful

## Future Enhancements

### Planned
1. **Auto-scaling**: Scale workers based on task queue length
2. **Anomaly Detection**: ML-based detection of price anomalies
3. **Strategy Auto-tuning**: Genetic algorithm for parameter optimization
4. **Smart Order Routing**: Route to broker with best price/liquidity

### Under Consideration
1. **Binance Integration**: Crypto market data and trading
2. **Multi-asset Support**: Commodities (MCX), currencies (CDS)
3. **Advanced Risk**: Real-time VAR calculation
4. **Cloud Deployment**: Kubernetes auto-scaling

## Conclusion

The Chetak platform achieves self-sufficiency through:

- ✅ Automated market calendar (NSE holidays 2024-2026)
- ✅ Automated position reconciliation (every 5 min)
- ✅ Automated historical data download (daily 16:30 IST)
- ✅ Automated data gap detection and backfill (daily 17:00 IST)
- ✅ Automated corporate actions adjustment (weekly)
- ✅ Automated EOD reporting (daily 15:45 IST)
- ✅ Automated ML model training (weekly)
- ✅ Config hot reload (no service restart)
- ✅ Automatic broker failover
- ✅ Self-healing strategies

**Result**: The system operates autonomously during market hours, requiring manual intervention only for exceptional events (broker API outages, schema migrations, new strategy deployment).
