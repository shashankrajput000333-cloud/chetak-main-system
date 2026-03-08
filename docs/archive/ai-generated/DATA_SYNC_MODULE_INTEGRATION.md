> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Data Sync Component - Module Integration & Data Pipeline

## Executive Summary

The **Data Sync Component** is part of the **Market Data Feed Module** and serves as the **central data ingestion and distribution hub** for the entire Chetak HFT Algo trading system.

**Position in System**: Middleware between Broker APIs and all consuming modules (Strategies, Backtesting, Frontend, Analytics)

---

## 1. System Architecture Context

### High-Level Module Organization

```mermaid
graph TB
    subgraph "External Layer"
        A1[Fyers API]
        A2[Zerodha API]
        A3[Upstox API]
        A4[Shoonya API]
    end
    
    subgraph "Market Data Feed Module ⭐ YOU ARE HERE"
        B1[Broker Integrations]
        B2[Data Sync Component]
        B3[Market Data Sync Service]
        B4[Historical Data Service]
        B5[Incremental Sync Service]
    end
    
    subgraph "Data Storage Layer"
        C1[TimescaleDB - Historical]
        C2[PostgreSQL - Metadata]
        C3[Redis - Cache & Tasks]
    end
    
    subgraph "Consumer Modules"
        D1[Strategy Execution Engine]
        D2[Backtesting Module]
        D3[Frontend Dashboards]
        D4[Analytics & Reporting]
        D5[Bot Management]
    end
    
    A1 --> B1
    A2 --> B1
    A3 --> B1
    A4 --> B1
    
    B1 --> B2
    B2 --> B3
    B2 --> B4
    B2 --> B5
    
    B3 --> C3
    B4 --> C1
    B4 --> C2
    B5 --> C1
    
    C1 --> D1
    C1 --> D2
    C3 --> D3
    C1 --> D4
    C1 --> D5
```

---

## 2. Market Data Feed Module - Detailed Architecture

### Module Components

| Component | File | Purpose | Data Direction |
|-----------|------|---------|----------------|
| **Broker Integration** | `app/brokers/` | Connect to broker APIs | External → Internal |
| **Market Data Sync** | `market_data_sync.py` | Real-time quotes & ticks | Broker → Redis Cache |
| **Incremental Sync** | `incremental_sync_service.py` | Scheduled intraday sync | Broker → TimescaleDB |
| **Historical Data** | `historical_data_service.py` | Bulk download & storage | Broker → TimescaleDB |
| **Data Management API** | `api/v1/endpoints/data_management.py` | HTTP endpoints for downloads | User → Celery → DB |
| **Tick Processor** | `tick_processor.py` | Process real-time ticks | WebSocket → Consumers |
| **WebSocket Handler** | `websocket_handler_service.py` | Stream data to frontend | DB/Cache → Frontend |

### Data Flow Architecture

```
┌───────────────────────────────────────────────────────────────────────────┐
│                         MARKET DATA FEED MODULE                            │
├───────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│  ┌────────────────┐                                                       │
│  │ Broker APIs    │ ◄────── Fyers, Zerodha, Upstox, Shoonya              │
│  └───────┬────────┘                                                       │
│          │                                                                 │
│          ├──────► [Real-Time Path] ──────┐                               │
│          │        • WebSocket ticks       │                               │
│          │        • Quote requests        │                               │
│          │        • Order book updates    │                               │
│          │                                │                               │
│          └──────► [Batch Path] ───────────┤                              │
│                   • Historical downloads   │                               │
│                   • Incremental sync       │                               │
│                   • Gap filling            │                               │
│                                            │                               │
│  ┌─────────────────────────────────────────▼──────────────┐              │
│  │            DATA SYNC COMPONENT (ORCHESTRATOR)           │              │
│  ├──────────────────────────────────────────────────────────┤             │
│  │                                                           │             │
│  │  • Market Data Sync    ──► Redis Cache (5s TTL)         │             │
│  │  • Incremental Sync    ──► TimescaleDB (every 5 min)    │             │
│  │  • Historical Service  ──► TimescaleDB (bulk)           │             │
│  │  • Data Quality        ──► Validation & Deduplication   │             │
│  │                                                           │             │
│  └─────────────┬─────────────────────────────────────────┬─┘             │
│                │                                         │                 │
└────────────────┼─────────────────────────────────────────┼─────────────────┘
                 │                                         │
         ┌───────▼────────┐                       ┌────────▼──────┐
         │ TimescaleDB     │                       │ Redis Cache   │
         │ (Historical)    │                       │ (Real-Time)   │
         └───────┬────────┘                       └────────┬──────┘
                 │                                         │
     ┌───────────┴─────────────────────────────────────────┴───────────┐
     │                                                                   │
┌────▼────────┐  ┌────▼────────┐  ┌────▼────────┐  ┌────▼────────┐
│ Strategies  │  │ Backtesting │  │  Frontend   │  │ Analytics   │
│  Execution  │  │   Engine    │  │  Dashboard  │  │  Reports    │
└─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘
```

---

## 3. Data Sources (Upstream)

### What Feeds INTO the Data Sync Component

#### Source 1: Broker REST APIs (Historical Data)

**Brokers**: Fyers, Zerodha, Upstox, Shoonya

**Data Types**:
```python
{
    "symbol": "NSE:RELIANCE-EQ",
    "timestamp": "2026-01-27T09:15:00+05:30",
    "open": 2450.50,
    "high": 2455.75,
    "low": 2448.20,
    "close": 2453.10,
    "volume": 125000
}
```

**Intervals Supported**:
- 1 minute (intraday)
- 5 minutes (short-term strategies)
- 15 minutes (swing trading)
- 1 hour, 1 day (long-term analysis)

**API Limits**:
- Fyers: 365 days per request
- Rate limit: ~60 requests/second

**Entry Point**: `historical_data_service.py::fetch_data()`

---

#### Source 2: Broker WebSocket Feeds (Real-Time)

**Protocol**: WebSocket persistent connections

**Data Types**:
1. **Tick Data** (Level 1)
   ```json
   {
       "symbol": "NSE:NIFTY50-INDEX",
       "ltp": 21450.30,
       "ltq": 75,
       "ltt": "2026-01-27T09:15:23+05:30",
       "volume": 8523400,
       "change": +125.50
   }
   ```

2. **Order Book** (Level 2/3)
   ```json
   {
       "symbol": "NSE:RELIANCE-EQ",
       "bids": [
           {"price": 2453.00, "qty": 500, "orders": 12},
           {"price": 2452.95, "qty": 750, "orders": 18}
       ],
       "asks": [
           {"price": 2453.10, "qty": 300, "orders": 8},
           {"price": 2453.15, "qty": 600, "orders": 15}
       ]
   }
   ```

**Entry Point**: `tick_consumer.py::on_message()`

---

#### Source 3: User-Initiated Downloads

**Source**: Frontend "Data Management" page

**Workflow**:
```
User clicks "Download Nifty 50 - 3 months"
    ↓
Frontend: POST /api/v1/data-management/bulk-download
    ↓
API validates request (max 200 instruments)
    ↓
Task created in Redis (PENDING)
    ↓
Celery task queued: download_historical_data_bulk.delay()
    ↓
Celery worker executes download
    ↓
Data sync component stores in TimescaleDB
```

**Entry Point**: `data_management.py::bulk_download_historical_data()`

---

#### Source 4: Scheduled Sync Jobs

**Trigger**: Celery Beat (cron-like scheduler)

**Schedule**:
```python
# Celery Beat config
{
    'incremental-sync-intraday': {
        'task': 'app.tasks.sync_intraday',
        'schedule': crontab(minute='*/5', hour='9-15'),  # Every 5 min during market
    },
    'incremental-sync-post-market': {
        'task': 'app.tasks.sync_post_market',
        'schedule': crontab(hour=15, minute=45),  # 3:45 PM daily
    },
    'gap-detection': {
        'task': 'app.tasks.fill_gaps',
        'schedule': crontab(hour=16, minute=0),  # 4:00 PM daily
    }
}
```

**Entry Point**: `incremental_sync_service.py::sync_intraday()`

---

## 4. Data Consumers (Downstream)

### What RECEIVES Data FROM the Data Sync Component

#### Consumer 1: Strategy Execution Engine

**Location**: `app/strategies/` (17 strategy files)

**Data Access**:
```python
# Real-time data (from Redis cache)
from app.services.market_data_sync import MarketDataSync
sync = MarketDataSync(db)
quote = await sync.fetch_market_data("NSE:RELIANCE-EQ")

# Historical data (from TimescaleDB)
from app.services.historical_data_service import HistoricalDataService
service = HistoricalDataService(db)
df = await service.get_data(
    instrument="NSE:RELIANCE-EQ",
    interval="5min",
    start_date="2026-01-20",
    end_date="2026-01-27"
)
```

**Usage**:
- Technical indicator calculation (RSI, MACD, Bollinger Bands)
- Signal generation (buy/sell decisions)
- Entry/exit price determination

**Example Strategy**: `chartink_920_momentum.py`
```python
async def calculate_indicators(self, df):
    # Uses historical data from TimescaleDB
    df['rsi'] = ta.RSI(df['close'], timeperiod=14)
    df['ema_9'] = ta.EMA(df['close'], timeperiod=9)
    return df

async def generate_signals(self):
    # Fetches latest data from data sync component
    data = await self.data_service.get_latest_candles(
        symbol=self.instrument,
        interval="5min",
        count=100
    )
```

---

#### Consumer 2: Backtesting Engine

**Location**: `app/api/v1/endpoints/backtest.py`

**Data Requirements**:
- Large historical datasets (1+ years)
- Tick-level precision for accurate fills
- Multiple timeframes simultaneously

**Workflow**:
```
User requests backtest (2023-01-01 to 2023-12-31)
    ↓
Backtest engine queries TimescaleDB
    ↓
Fetches 365 days of 1-min candles (~100K records)
    ↓
Simulates strategy execution tick-by-tick
    ↓
Returns performance metrics, equity curve, trades
```

**Query Pattern**:
```sql
-- Optimized TimescaleDB query
SELECT timestamp, open, high, low, close, volume
FROM historical_data
WHERE symbol = 'NSE:RELIANCE-EQ'
  AND interval = '1min'
  AND timestamp BETWEEN '2023-01-01' AND '2023-12-31'
ORDER BY timestamp ASC;
-- Returns ~100,000 rows in <500ms (TimescaleDB hypertable)
```

---

#### Consumer 3: Frontend Dashboards

**Components Using Market Data**:

1. **Market Data Panel** (`MarketDataPanel.tsx`)
   ```typescript
   // WebSocket subscription for real-time quotes
   useEffect(() => {
       const ws = new WebSocket('ws://localhost:8000/ws/market-data');
       ws.onmessage = (event) => {
           const quote = JSON.parse(event.data);
           updateQuote(quote);  // Updates UI in real-time
       };
   }, []);
   ```

2. **Advanced Trading Chart** (`AdvancedTradingChart.tsx`)
   ```typescript
   // Fetches historical candles for chart
   const fetchChartData = async () => {
       const response = await fetch(
           `/api/v1/historical-data/${symbol}?interval=5min&days=7`
       );
       const data = await response.json();
       renderChart(data);  // TradingView chart
   };
   ```

3. **Market Watch** (`MarketWatch.tsx`)
   ```typescript
   // Real-time watchlist updates
   const watchlist = ['NSE:RELIANCE-EQ', 'NSE:TCS-EQ', 'NSE:INFY-EQ'];
   watchlist.forEach(symbol => {
       subscribeToLiveQuote(symbol);  // Redis cache
   });
   ```

**Data Flow**:
```
Data Sync Component (Redis Cache)
    ↓ WebSocket
WebSocket Handler Service
    ↓ ws://
Frontend Dashboard
```

---

#### Consumer 4: Analytics & Reporting Module

**Reports Generated**:
1. **Daily Performance Report**
   - Queries: All trades for the day
   - Data source: TimescaleDB historical_data + orders table
   
2. **Strategy Comparison Report**
   - Compares multiple strategies on same data
   - Data source: Backtesting results stored in TimescaleDB

3. **Market Statistics**
   - Volume analysis, volatility metrics
   - Data source: Aggregated historical data

**Example Query**:
```sql
-- Daily volume analysis
SELECT 
    symbol,
    DATE(timestamp) as date,
    SUM(volume) as total_volume,
    COUNT(*) as candles,
    AVG(high - low) as avg_range
FROM historical_data
WHERE interval = '1min'
  AND timestamp >= CURRENT_DATE - INTERVAL '30 days'
GROUP BY symbol, DATE(timestamp)
ORDER BY date DESC, total_volume DESC;
```

---

#### Consumer 5: Bot Management Module

**Location**: `app/services/bot_service.py`

**Data Usage**:
```python
class TradingBot:
    async def execute_strategy(self):
        # 1. Fetch real-time data
        quote = await market_data_sync.fetch_market_data(self.symbol)
        
        # 2. Fetch historical context
        history = await historical_service.get_data(
            instrument=self.symbol,
            interval="5min",
            period="1d"
        )
        
        # 3. Run strategy logic
        signal = await self.strategy.generate_signal(history, quote)
        
        # 4. Execute order if signal generated
        if signal:
            await order_service.place_order(...)
```

**Bots Consume**:
- Real-time quotes (via Market Data Sync)
- Historical candles (via Historical Data Service)
- Technical indicators calculated on historical data

---

## 5. Complete Data Pipeline Flow

### End-to-End Journey: From Broker API to Strategy Execution

```mermaid
sequenceDiagram
    autonumber
    
    participant Broker as Fyers API
    participant Integration as Broker Integration
    participant DataSync as Data Sync Component
    participant Redis as Redis Cache
    participant DB as TimescaleDB
    participant Strategy as Trading Strategy
    participant Order as Order Execution
    
    Note over Broker,Order: REAL-TIME PATH (Latency: <50ms)
    
    Broker->>Integration: WebSocket tick (NSE:RELIANCE @ 2453.10)
    Integration->>DataSync: process_tick()
    DataSync->>Redis: SET market:NSE:RELIANCE (TTL=5s)
    DataSync->>Strategy: notify_price_update()
    Strategy->>Redis: GET market:NSE:RELIANCE
    Strategy->>Strategy: calculate_signal()
    Strategy->>Order: place_order(BUY, qty=100)
    Order->>Broker: POST /api/v3/orders
    
    Note over Broker,Order: HISTORICAL PATH (Latency: minutes)
    
    Note over DataSync: Every 5 minutes during market hours
    DataSync->>Integration: fetch_historical(last 15 min)
    Integration->>Broker: GET /historical-data (09:00-09:14)
    Broker-->>Integration: OHLCV candles (15 records)
    Integration-->>DataSync: candles[]
    DataSync->>DB: UPSERT INTO historical_data
    
    Note over Strategy: Strategy needs historical data
    Strategy->>DB: SELECT * FROM historical_data (last 100 candles)
    DB-->>Strategy: DataFrame (100 rows)
    Strategy->>Strategy: calculate_RSI(df)
    Strategy->>Strategy: generate_signal()
```

**Timeline Breakdown**:
- **T+0ms**: Tick arrives from broker WebSocket
- **T+5ms**: Stored in Redis cache
- **T+10ms**: Strategy reads from cache
- **T+30ms**: Signal generated
- **T+50ms**: Order placed with broker

---

## 6. Module Dependencies

### Import Graph

```mermaid
graph LR
    A[data_management.py API] --> B[historical_data_service.py]
    A --> C[incremental_sync_service.py]
    A --> D[RedisTaskManager]
    
    B --> E[Broker Integration]
    C --> E
    C --> B
    
    F[market_data_sync.py] --> E
    F --> G[Redis Cache]
    
    H[Strategy Execution] --> B
    H --> F
    
    I[Backtesting] --> B
    
    J[Frontend] --> K[WebSocket Handler]
    K --> G
    K --> B
```

### Critical Dependencies

| Module | Depends On | Provides To |
|--------|------------|-------------|
| **Data Sync Component** | Broker APIs, Redis, TimescaleDB | Strategies, Backtesting, Frontend |
| **Historical Data Service** | Broker APIs, TimescaleDB | All consumers |
| **Market Data Sync** | Broker APIs, Redis | Strategies, Frontend |
| **Incremental Sync** | Historical Data Service, Broker APIs | TimescaleDB (automated) |

---

## 7. Data Storage Architecture

### TimescaleDB Hypertables

```sql
-- Primary historical data table
CREATE TABLE historical_data (
    id SERIAL,
    symbol VARCHAR(50),
    interval VARCHAR(10),
    timestamp TIMESTAMPTZ NOT NULL,
    open NUMERIC(12,2),
    high NUMERIC(12,2),
    low NUMERIC(12,2),
    close NUMERIC(12,2),
    volume BIGINT,
    PRIMARY KEY (symbol, interval, timestamp)
);

-- Convert to TimescaleDB hypertable (time-series optimized)
SELECT create_hypertable('historical_data', 'timestamp');

-- Retention policy: Keep 2 years, drop older
SELECT add_retention_policy('historical_data', INTERVAL '2 years');

-- Compression policy: Compress data older than 7 days
SELECT add_compression_policy('historical_data', INTERVAL '7 days');
```

**Performance Benefits**:
- Query 1M rows in <500ms (vs 5+ seconds in PostgreSQL)
- Automatic partitioning by time
- ~95% compression on historical data

### Redis Cache Schema

```
# Real-time quotes (5-second TTL)
market:NSE:RELIANCE-EQ -> {ltp: 2453.10, volume: 8523400, ...}

# Task state (24-hour TTL)
download_task:uuid-1234 -> {status: "in_progress", progress: 50%, ...}

# Broker connection pool
broker:fyers:connection -> <connection_object>

# WebSocket subscriptions
ws:subscriptions:client-123 -> ["NSE:RELIANCE-EQ", "NSE:TCS-EQ"]
```

---

## 8. Performance Characteristics

### Latency Budget

| Path | Target | Actual | Notes |
|------|--------|--------|-------|
| **WebSocket tick → Redis** | <5ms | ~3ms | Direct write |
| **Redis → Frontend** | <10ms | ~8ms | WebSocket push |
| **Historical query (1 day)** | <100ms | ~50ms | TimescaleDB index |
| **Historical query (1 year)** | <1s | ~800ms | Compressed chunks |
| **Bulk download (50 stocks)** | <5min | ~4min | Parallel fetch |

### Throughput

| Operation | Capacity | Current Usage |
|-----------|----------|---------------|
| **Real-time ticks/sec** | 10,000+ | ~500 (50 symbols @ 10 tps) |
| **Historical writes/sec** | 5,000+ | ~200 (during sync) |
| **WebSocket connections** | 1,000+ | ~50 (concurrent users) |
| **Bulk downloads (concurrent)** | 10 | 3 (rate limited) |

---

## 9. Critical Integration Points

### Integration Point 1: Broker APIs → Data Sync

**File**: `app/brokers/fyers_broker.py`

```python
class FyersBroker:
    async def get_quotes(self, symbols: List[str]):
        """Fetch real-time quotes"""
        response = await self.client.quotes(symbols)
        # Returns to market_data_sync.py
        return response
    
    async def get_historical_data(self, symbol, interval, start, end):
        """Fetch historical candles"""
        response = await self.client.history(
            symbol=symbol,
            resolution=interval,
            date_format=1,
            range_from=start,
            range_to=end
        )
        # Returns to historical_data_service.py
        return response
```

---

### Integration Point 2: Data Sync → TimescaleDB

**File**: `historical_data_service.py`

```python
async def store_data(self, instrument, interval, data: pd.DataFrame):
    """Store historical data with idempotency"""
    
    # Convert DataFrame to records
    records = []
    for _, row in data.iterrows():
        records.append({
            'symbol': instrument,
            'interval': interval,
            'timestamp': row['timestamp'],
            'open': row['open'],
            'high': row['high'],
            'low': row['low'],
            'close': row['close'],
            'volume': row['volume']
        })
    
    # Upsert (idempotent)
    stmt = insert(HistoricalData).values(records)
    stmt = stmt.on_conflict_do_update(
        index_elements=['symbol', 'interval', 'timestamp'],
        set_={'open': stmt.excluded.open, 'high': stmt.excluded.high, ...}
    )
    
    await self.db.execute(stmt)
    await self.db.commit()
```

---

### Integration Point 3: Data Sync → Redis Cache

**File**: `market_data_sync.py`

```python
async def fetch_market_data(self, instrument):
    """Fetch quote with caching"""
    
    # Check cache first
    cache_key = f"market:{instrument}"
    cached = await redis_client.get(cache_key)
    
    if cached:
        return json.loads(cached)
    
    # Fetch from broker
    broker = await broker_pool.get_broker("fyers")
    data = await broker.get_quote(instrument)
    
    # Validate
    if self._validate_data(data):
        # Cache for 5 seconds
        await redis_client.setex(
            cache_key,
            5,  # TTL
            json.dumps(data)
        )
        return data
```

---

### Integration Point 4: Data Sync → Frontend (WebSocket)

**File**: `websocket_handler_service.py`

```python
class WebSocketHandler:
    active_connections: List[WebSocket] = []
    
    async def broadcast_market_data(self, symbol, quote):
        """Push real-time data to connected clients"""
        message = {
            "type": "quote_update",
            "symbol": symbol,
            "data": quote,
            "timestamp": datetime.now().isoformat()
        }
        
        # Broadcast to all subscribed clients
        for connection in self.active_connections:
            if symbol in connection.subscriptions:
                await connection.send_json(message)
```

**Frontend Subscription**:
```typescript
// App connects via WebSocket
const ws = new WebSocket('ws://localhost:8000/ws/market-data');

// Subscribe to symbols
ws.send(JSON.stringify({
    action: 'subscribe',
    symbols: ['NSE:RELIANCE-EQ', 'NSE:TCS-EQ']
}));

// Receive real-time updates
ws.onmessage = (event) => {
    const update = JSON.parse(event.data);
    // Update UI with latest quote
};
```

---

## 10. Summary: Data Sync Component Role

### Core Responsibilities

1. **Data Ingestion**
   - Fetch historical data from broker APIs
   - Subscribe to real-time WebSocket feeds
   - Process user-initiated bulk downloads

2. **Data Transformation**
   - Validate OHLCV data (prices, volumes, timestamps)
   - Detect and remove duplicates
   - Fill gaps in historical data

3. **Data Storage**
   - Write to TimescaleDB (compressed time-series)
   - Cache in Redis (5-second TTL for real-time)
   - Manage task state (Redis 24-hour TTL)

4. **Data Distribution**
   - Serve strategies (historical + real-time)
   - Power backtesting (bulk historical queries)
   - Stream to frontend (WebSocket push)
   - Generate analytics reports

### Position in Data Pipeline

```
Broker APIs → [Data Sync Component] → Storage → Consumers

INPUTS:                    PROCESSING:                    OUTPUTS:
• Fyers API           →    • Validation                →  • Strategies
• Zerodha API         →    • Deduplication            →  • Backtesting
• Upstox API          →    • Gap Detection            →  • Frontend UI
• Shoonya API         →    • Caching                  →  • Analytics
• User Downloads      →    • Rate Limiting            →  • Reports
```

### Critical Metrics

| Metric | Value | Impact If Failed |
|--------|-------|------------------|
| **Uptime** | 99.9% | Strategies can't execute |
| **Data Freshness** | <5s | Stale signals, bad trades |
| **Data Completeness** | 100% | Backtest inaccuracy |
| **Query Latency** | <100ms | Strategy execution delay |

---

**The Data Sync Component is the BACKBONE of the entire trading system** - without it, strategies have no data, backtests can't run, and dashboards go dark! 🚀
