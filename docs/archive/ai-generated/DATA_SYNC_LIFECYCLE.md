> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Data Sync Component - Lifecycle & Usage Flows

## Component Lifecycle Overview

The data sync system has three primary components with distinct lifecycles:

1. **Incremental Sync Service** - Long-running background process
2. **Market Data Sync Service** - Per-request instantiation
3. **Data Management API** - HTTP endpoint handlers

---

## 1. Incremental Sync Service Lifecycle

### Initialization (Application Startup)

```mermaid
sequenceDiagram
    participant App as FastAPI App
    participant Service as IncrementalSyncService
    participant Broker as Broker Pool
    participant DB as Database
    
    App->>Service: Create instance (DI)
    Service->>DB: Initialize DB session
    App->>Broker: set_broker(fyers)
    Service->>Broker: Store broker reference
    App->>Service: start_auto_sync()
    Service->>Service: Create asyncio task
    Note over Service: Auto-sync loop starts
```

**Code Flow**:
```python
# 1. App startup (main.py)
@app.on_event("startup")
async def startup_event():
    # Initialize broker pool
    await broker_pool.initialize()
    
    # Start incremental sync
    async with get_db() as db:
        sync_service = IncrementalSyncService(db)
        broker = await broker_pool.get_broker("fyers")
        sync_service.set_broker(broker)
        await sync_service.start_auto_sync()

# 2. Service initialization
class IncrementalSyncService:
    def __init__(self, db_session):
        self.db = db_session
        self._broker = None
        self._last_sync = None
        self._sync_task = None
        self._is_running = False
```

### Runtime - Market Hours (9:15 AM - 3:30 PM IST)

```mermaid
graph TD
    A[Auto Sync Loop] --> B{is_market_hours?}
    B -->|Yes| C[sync_intraday]
    C --> D[Get hot symbols]
    D --> E[Fetch last 15 min of 1-min candles]
    E --> F[Store in TimescaleDB]
    F --> G[Sleep 5 minutes]
    G --> A
    
    B -->|No| H[Sleep 1 hour]
    H --> A
```

**Detailed Flow**:
```python
# Auto sync loop
async def _auto_sync_loop(self):
    while self._is_running:
        if self.is_market_hours():
            # INTRADAY MODE
            await self.sync_intraday()
            # Syncs: Last 15 min of 1-min candles
            # Symbols: 7 hot symbols (NIFTY50, BANKNIFTY, top 5 stocks)
            # Frequency: Every 5 minutes
            await asyncio.sleep(300)  # 5 min
        else:
            # POST-MARKET MODE
            if now.time() > MARKET_CLOSE:
                await self.sync_post_market()
                # Full day sync for all symbols
            await asyncio.sleep(3600)  # 1 hour
```

**Timeline (IST)**:
```
09:15 AM → Market opens → Switch to intraday mode
09:15 AM → First intraday sync (fetch 09:00-09:14 data)
09:20 AM → Second intraday sync (fetch 09:05-09:19 data)
09:25 AM → Third intraday sync...
...
03:30 PM → Market closes
03:40 PM → Post-market sync starts (full day sync)
04:00 PM → Post-market sync completes
04:00 PM → Gap detection runs
05:00 PM → Sleep until next check
```

### Shutdown (Application Shutdown)

```mermaid
sequenceDiagram
    participant App as FastAPI App
    participant Service as IncrementalSyncService
    participant Task as Asyncio Task
    participant Broker as Broker
    
    App->>Service: stop_auto_sync()
    Service->>Service: _is_running = False
    Service->>Task: task.cancel()
    Task-->>Service: CancelledError
    Service->>Broker: disconnect()
    Service->>App: Cleanup complete
```

**Code Flow**:
```python
@app.on_event("shutdown")
async def shutdown_event():
    # Stop sync service
    await sync_service.stop_auto_sync()
    
    # Close broker pool
    await broker_pool.close_all()

async def stop_auto_sync(self):
    self._is_running = False
    if self._sync_task:
        self._sync_task.cancel()
        await self._sync_task
```

---

## 2. Market Data Sync Service Lifecycle

### Per-Request Lifecycle (Short-Lived)

```mermaid
sequenceDiagram
    participant Client as Frontend
    participant API as FastAPI Endpoint
    participant Sync as MarketDataSync
    participant Pool as Broker Pool
    participant Broker as Fyers API
    participant Cache as Redis Cache
    
    Client->>API: GET /api/v1/market-data/quote/NSE:RELIANCE-EQ
    API->>Sync: Create MarketDataSync(db)
    Sync->>Cache: Check cache
    Cache-->>Sync: Cache miss or stale
    Sync->>Pool: get_broker("fyers")
    Pool-->>Sync: Reuse existing connection
    Sync->>Broker: get_quote("NSE:RELIANCE-EQ")
    Broker-->>Sync: Quote data
    Sync->>Sync: _validate_data()
    Sync->>Cache: Update cache
    Sync->>API: Return quote
    API->>Client: JSON response
    Note over Sync: Instance destroyed (GC)
```

**Code Flow**:
```python
# 1. API endpoint
@router.get("/quote/{symbol}")
async def get_quote(
    symbol: str,
    db: AsyncSession = Depends(get_db)
):
    # New instance per request
    sync_service = MarketDataSync(db)
    
    # Set broker priority
    sync_service.set_broker_priority(
        primary=["fyers"],
        backup=["zerodha", "upstox"]
    )
    
    # Fetch with automatic failover
    quote = await sync_service.fetch_market_data(symbol)
    
    if not quote:
        raise HTTPException(404, "Quote not found")
    
    return quote
    # sync_service destroyed here (end of request)
```

### Multi-Instrument Sync Flow

```mermaid
graph TD
    A[sync_multiple_instruments] --> B[Create async tasks]
    B --> C1[fetch_market_data symbol1]
    B --> C2[fetch_market_data symbol2]
    B --> C3[fetch_market_data symbol3]
    
    C1 --> D1{Primary broker OK?}
    D1 -->|Yes| E1[Return data]
    D1 -->|No| F1[Try backup broker]
    F1 --> E1
    
    C2 --> D2{Primary broker OK?}
    D2 -->|Yes| E2[Return data]
    D2 -->|No| F2[Try backup broker]
    F2 --> E2
    
    C3 --> D3{Primary broker OK?}
    D3 -->|Yes| E3[Return data]
    D3 -->|No| F3[Try backup broker]
    F3 --> E3
    
    E1 --> G[asyncio.gather]
    E2 --> G
    E3 --> G
    G --> H[Return dict of quotes]
```

**Performance**:
- **Sequential**: 3 symbols × 100ms = 300ms
- **Concurrent**: max(100ms, 100ms, 100ms) = ~100ms 🚀

---

## 3. Data Management API - Bulk Download Flow

### Complete Lifecycle (Long-Running Task)

```mermaid
sequenceDiagram
    participant User as Frontend User
    participant API as Data Management API
    participant Redis as Redis Task Store
    participant Celery as Celery Worker
    participant Broker as Fyers API
    participant DB as TimescaleDB
    
    User->>API: POST /bulk-download
    API->>API: Validate request (max 200 instruments)
    API->>Redis: Create task (pending)
    API->>Celery: Queue download_bulk.delay()
    API-->>User: {"task_id": "uuid", "status": "queued"}
    
    Note over User: User polls for progress
    User->>API: GET /download-status/{task_id}
    API->>Redis: Get task state
    Redis-->>API: {status: "in_progress", progress: 25%}
    API-->>User: Progress update
    
    Note over Celery: Background processing
    Celery->>Redis: Update status = "in_progress"
    
    loop For each instrument
        Celery->>Broker: Fetch historical data
        Broker-->>Celery: OHLCV data
        Celery->>DB: Upsert data (idempotent)
        Celery->>Redis: Increment progress
    end
    
    Celery->>Redis: Update status = "completed"
    
    User->>API: GET /download-status/{task_id}
    API->>Redis: Get final status
    Redis-->>API: {status: "completed", records: 50000}
    API-->>User: Download complete!
```

### State Transitions

```mermaid
stateDiagram-v2
    [*] --> PENDING: Task created
    PENDING --> IN_PROGRESS: Celery picks up
    IN_PROGRESS --> COMPLETED: All successful
    IN_PROGRESS --> PARTIAL: Some failures
    IN_PROGRESS --> FAILED: All failures
    IN_PROGRESS --> CANCELLED: User cancels
    
    COMPLETED --> [*]: TTL expires (24h)
    PARTIAL --> [*]: TTL expires (24h)
    FAILED --> [*]: TTL expires (24h)
    CANCELLED --> [*]: TTL expires (24h)
```

### Redis State Schema

```json
{
  "download_task:550e8400-e29b-41d4-a716-446655440000": {
    "status": "in_progress",
    "total_instruments": 50,
    "completed_instruments": 25,
    "failed_instruments": ["NSE:INVALID-EQ"],
    "results": {
      "NSE:RELIANCE-EQ": {"success": true, "records": 1000},
      "NSE:TCS-EQ": {"success": true, "records": 1000}
    },
    "created_at": "2026-01-27T17:00:00",
    "interval": "5min",
    "period": "3m",
    "broker": "fyers"
  }
}
```

**TTL**: 86400 seconds (24 hours) - Auto-deleted after

---

## 4. Component Integration Flow

### Full System Flow: User Downloads Nifty 50 Data

```mermaid
graph TD
    A[User clicks 'Download Nifty 50 - 3 months'] --> B[Frontend calls API]
    B --> C{Check rate limit}
    C -->|OK| D[Validate request max 200 instruments]
    C -->|Exceeded| E[Return 429 Too Many Requests]
    
    D --> F[Generate task_id UUID]
    F --> G[Store task in Redis pending]
    G --> H[Queue Celery task]
    H --> I[Return task_id to user]
    
    I --> J[Frontend starts polling /download-status]
    
    H --> K[Celery worker picks up task]
    K --> L{Check broker pool}
    L --> M[Get/create Fyers connection]
    
    M --> N[Loop 50 instruments]
    N --> O[Chunk into 365-day segments]
    O --> P[Fetch historical data]
    
    P --> Q{Idempotency check}
    Q -->|Data exists| R[Skip instrument]
    Q -->|New data| S[Upsert to TimescaleDB]
    
    S --> T[Update Redis progress]
    T --> U{More instruments?}
    U -->|Yes| N
    U -->|No| V[Mark status = completed]
    
    J --> W[Display progress bar]
    W --> X{Status?}
    X -->|completed| Y[Show success message]
    X -->|in_progress| J
```

### Error Handling Flow

```mermaid
graph TD
    A[download_bulk task] --> B{Try fetch data}
    B -->|Success| C[Store in DB]
    B -->|Network error| D{Retry attempt 1}
    
    D -->|Success| C
    D -->|Fail| E{Retry attempt 2}
    
    E -->|Success| C
    E -->|Fail| F{Retry attempt 3}
    
    F -->|Success| C
    F -->|Fail| G{Circuit breaker}
    
    G -->|Open| H[Skip instrument, mark failed]
    G -->|Closed| I[Log error, continue]
    
    C --> J{More instruments?}
    H --> J
    I --> J
    
    J -->|Yes| A
    J -->|No| K{Any failures?}
    
    K -->|No| L[Status = COMPLETED]
    K -->|Some| M[Status = PARTIAL]
    K -->|All| N[Status = FAILED]
```

**Retry Strategy**:
- Attempt 1: Immediate
- Attempt 2: Wait 2 seconds
- Attempt 3: Wait 4 seconds
- After 3 failures: Mark instrument as failed, continue

---

## 5. Usage Examples

### Example 1: Scheduled Intraday Sync (Automatic)

**What happens**: Every 5 minutes during market hours

```python
# Automatic - no user action needed
# Timeline:
# 09:15 AM: Market opens
# 09:20 AM: First sync (fetches 09:00-09:19 data for hot symbols)
# 09:25 AM: Second sync (fetches 09:05-09:24 data)
# ...continues every 5 minutes...
```

**User Experience**: 
- ✅ Latest 1-min data available for strategies
- ✅ Minimal latency impact (completes in <30s)
- ✅ Continues even if some symbols fail

### Example 2: Manual Bulk Download

**User Journey**:
```
1. User opens Data Management page
2. Selects "Nifty 50" preset
3. Chooses "3 months" period
4. Clicks "Download"
   
   Frontend:
   → POST /api/v1/data-management/bulk-download
   → Receives task_id
   
5. Progress bar appears
   
   Frontend (polling every 2s):
   → GET /api/v1/download-status/{task_id}
   → Updates progress: "25/50 instruments (50%)"
   
6. After 5 minutes: "Download complete! 50,000 records"
```

**Backend Processing**:
```
Celery Worker:
├─ 00:00 → Task starts
├─ 00:10 → 10/50 instruments (20%)
├─ 01:30 → 25/50 instruments (50%)
├─ 03:00 → 40/50 instruments (80%)
├─ 04:45 → 50/50 instruments (100%)
└─ 05:00 → Complete, stored 50,000 candles
```

### Example 3: Real-Time Market Data (Per-Request)

**User clicks on stock in watchlist**:

```
1. Frontend needs quote for "NSE:RELIANCE-EQ"
   
2. Request: GET /api/v1/market-data/quote/NSE:RELIANCE-EQ
   
3. MarketDataSync:
   ├─ Check Redis cache (1ms)
   ├─ Cache hit? Return cached (total: 1ms) ✅
   └─ Cache miss/stale:
      ├─ Get broker from pool (reuse connection) (5ms)
      ├─ Fetch from Fyers API (50ms)
      ├─ Validate data (1ms)
      ├─ Update cache (2ms)
      └─ Return quote (total: 58ms) ✅

4. If Fyers fails:
   ├─ Circuit breaker open? → Fail fast (1ms)
   └─ Circuit breaker closed:
      ├─ Try backup broker (Zerodha) (50ms)
      └─ Return quote or 404
```

**Performance**:
- Cache hit: ~1ms
- Cache miss (first request): ~50-100ms
- Cache miss (subsequent): ~50-100ms (connection pooled)
- Failover add: +50ms per broker

### Example 4: Gap Detection & Filling (Post-Market)

**Automatic after market close**:

```
3:40 PM - Post-market sync starts:
├─ Sync today's data for all symbols
├─ Check for gaps in last 30 days
├─ Find missing days: [2026-01-20, 2026-01-21]
├─ Fill gap: 2026-01-20
│  ├─ Fetch 1-min data for 50 symbols
│  └─ Store ~8000 candles
├─ Fill gap: 2026-01-21
│  ├─ Fetch 1-min data for 50 symbols
│  └─ Store ~8000 candles
└─ Complete: 2 gaps filled, 16,000 records
```

**User Benefit**: Historical data stays complete without manual intervention

---

## 6. Component Interactions

### Dependency Graph

```mermaid
graph TD
    A[FastAPI App] --> B[Data Management API]
    A --> C[Market Data Endpoints]
    
    B --> D[RedisTaskManager]
    B --> E[Celery Tasks]
    
    C --> F[MarketDataSync]
    
    E --> G[IncrementalSyncService]
    E --> D
    E --> H[BrokerPool]
    
    F --> H
    G --> H
    
    H --> I[Fyers/Zerodha/Upstox]
    
    D --> J[Redis]
    E --> K[Celery Queue Redis]
    
    G --> L[TimescaleDB]
    E --> L
```

### Data Flow Layers

```
┌─────────────────────────────────────────────┐
│         Presentation Layer                   │
│  (Frontend React + API Endpoints)           │
└────────────────┬────────────────────────────┘
                 │
┌────────────────▼────────────────────────────┐
│         Service Layer                        │
│  MarketDataSync │ IncrementalSyncService    │
└────────────────┬────────────────────────────┘
                 │
┌────────────────▼────────────────────────────┐
│         Integration Layer                    │
│  BrokerPool │ RedisTaskManager │ Celery     │
└────────────────┬────────────────────────────┘
                 │
┌────────────────▼────────────────────────────┐
│         Infrastructure Layer                 │
│  Fyers API │ Redis │ TimescaleDB │ Celery Q│
└─────────────────────────────────────────────┘
```

---

## 7. Key Takeaways

### Component Responsibilities

| Component | Lifecycle | Purpose | State Storage |
|-----------|-----------|---------|---------------|
| **IncrementalSyncService** | Long-lived (app lifetime) | Auto-sync during market hours | In-memory + TimescaleDB |
| **MarketDataSync** | Per-request | Real-time quotes with failover | Redis cache |
| **Data Management API** | Per-request | Trigger bulk downloads | Redis (task state) |
| **Celery Task** | Per-job | Execute bulk downloads | Redis progress |
| **BrokerPool** | Long-lived (app lifetime) | Reuse broker connections | In-memory pool |
| **RedisTaskManager** | Stateless | Manage task state in Redis | Redis (persistent) |

### Performance Characteristics

| Operation | Latency | Throughput | Durability |
|-----------|---------|------------|------------|
| **Real-time quote (cached)** | 1-5ms | 1000+ RPS | No (cache) |
| **Real-time quote (fresh)** | 50-100ms | 100 RPS | No |
| **Intraday sync** | 30s | N/A | Yes (DB) |
| **Bulk download (50 stocks)** | 5 min | N/A | Yes (DB + Redis) |
| **Gap fill (1 day)** | 2 min | N/A | Yes (DB) |

### Critical Timings

- **Market open**: 9:15 AM IST → Switch to intraday mode
- **First sync**: 9:20 AM IST → Fetch 9:00-9:19 data
- **Sync frequency**: Every 5 minutes during market hours
- **Market close**: 3:30 PM IST → Switch to post-market mode
- **Post-market sync**: 3:40 PM IST → Full day sync
- **Gap detection**: 4:00 PM IST → Fill missing days
- **Idle period**: 5:00 PM - 9:00 AM next day → Hourly checks

---

This lifecycle documentation provides a complete understanding of how each component works in practice! 🚀
