> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Backend Services Documentation

**Last Updated:** 2026-02-16

> **QCLAW v2.0**: The OMS gateway now publishes order state changes via `EventPublisher` (from `chetak-events`) to Kafka. Position queries read from CQRS projections in Redis DB 5. All `OrderRequest` objects must include `algo_id`. See `docs/design/OMS_ARCHITECTURE.md` v2.0 for full details.

This document provides detailed documentation for all backend services in the Chetak HFT Algo trading platform.

---

## Service Architecture

```
backend/app/
├── api/v1/endpoints/    # REST API endpoints
├── brokers/             # Broker integrations
├── core/                # Core services & utilities
├── models/              # Database models
├── services/            # Business logic services
├── strategies/          # Trading strategies
├── tasks/               # Celery background tasks
├── backtesting/         # Backtest engine
├── paper_trading/       # Paper trading simulation
└── main.py              # FastAPI application
```

---

## API Endpoints

### Authentication (`/api/v1/auth`)

**File:** `api/v1/endpoints/auth.py`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/login-pin` | POST | PIN-based login (Form data: username, pin) |
| `/logout` | POST | User logout, invalidate token |
| `/me` | GET | Get current user profile |

**Authentication Flow:**
1. User submits username + 4-digit PIN
2. Server validates against hashed PIN in database
3. JWT access token + refresh token returned
4. Token stored in localStorage on frontend

---

### Bot Management (`/api/v1/bots`)

**File:** `api/v1/endpoints/bot_management.py`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | List all bots for user |
| `/` | POST | Create new bot |
| `/{bot_id}` | GET | Get bot details |
| `/{bot_id}` | PUT | Update bot configuration |
| `/{bot_id}` | DELETE | Delete bot |
| `/{bot_id}/start` | POST | Start bot execution |
| `/{bot_id}/stop` | POST | Stop bot execution |
| `/{bot_id}/pause` | POST | Pause bot (keep positions) |
| `/{bot_id}/performance` | GET | Get bot performance metrics |
| `/{bot_id}/trades` | GET | Get bot trade history |

**Bot States:**
- `created` - Initial state
- `running` - Actively trading
- `paused` - Paused, positions held
- `stopped` - Stopped, no positions
- `error` - Error state

---

### Strategy Marketplace (`/api/v1/marketplace`)

**File:** `api/v1/endpoints/strategy_marketplace.py`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/strategies` | GET | List all available strategies |
| `/strategies/{id}` | GET | Get strategy details |
| `/strategies/{id}/deploy` | POST | Deploy strategy as new bot |
| `/strategies/{id}/backtest` | POST | Run backtest on strategy |
| `/categories` | GET | Get strategy categories |
| `/featured` | GET | Get featured strategies |

**Strategy Categories:**
- Momentum
- Mean Reversion
- Trend Following
- Scalping
- Swing Trading

---

### Backtesting (`/api/v1/backtest`)

**File:** `api/v1/endpoints/backtest.py`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | POST | Start new backtest (returns task_id) |
| `/{backtest_id}` | GET | Get backtest results |
| `/list` | GET | List all backtests |
| `/cancel/{backtest_id}` | POST | Cancel running backtest |

**Backtest Request Schema:**
```python
class BacktestRequest(BaseModel):
    strategy_name: str
    instruments: List[str]
    start_date: date
    end_date: date
    initial_capital: float = 100000
    interval: str = "5min"
```

**Response includes:**
- Equity curve
- Trade list
- Performance metrics (Sharpe, win rate, max drawdown)
- Position history

---

### Data Management (`/api/v1/data-management`)

**File:** `api/v1/endpoints/data_management.py`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/summary` | GET | Data overview (records, instruments, intervals) |
| `/presets` | GET | Available download presets |
| `/broker-status` | GET | Configured broker connection status |
| `/download-step` | POST | Start preset download via Celery |
| `/download-celery` | POST | Start custom download via Celery |
| `/celery-progress/{task_id}` | GET | Get download progress |
| `/available-instruments` | GET | List instruments in database |
| `/quick-setup` | POST | Quick data setup by preset |

**Download Presets:**
- `nifty50` - Nifty 50 stocks (50 instruments)
- `nifty100` - Nifty 100 stocks (100 instruments)
- `nifty200` - Nifty 200 stocks (200 instruments)
- `nifty_next50` - Nifty Next 50 (50 instruments)
- `midcap100` - Midcap 100 (100 instruments)
- `fno` - F&O stocks (15 major instruments)
- `banknifty` - Bank Nifty constituents (10 instruments)

---

### Trading (`/api/v1/trading`)

**File:** `api/v1/endpoints/trading.py`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/orders` | POST | Place new order |
| `/orders` | GET | List orders |
| `/orders/{order_id}` | GET | Get order status |
| `/orders/{order_id}/cancel` | POST | Cancel order |
| `/orders/{order_id}/modify` | PUT | Modify order |
| `/positions` | GET | Current positions |
| `/positions/{symbol}/close` | POST | Close position |
| `/portfolio` | GET | Portfolio summary |

**Order Types:**
- `MARKET` - Market order
- `LIMIT` - Limit order
- `SL` - Stop loss order
- `SL-M` - Stop loss market order

---

### Market Data (`/api/v1/market-data`)

**File:** `api/v1/endpoints/market_data.py`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/quote/{symbol}` | GET | Real-time quote |
| `/historical` | GET | Historical OHLCV data |
| `/orderbook/{symbol}` | GET | Order book depth |
| `/instruments` | GET | Search instruments |

---

### Brokers (`/api/v1/brokers`)

**File:** `api/v1/endpoints/brokers.py`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | List configured brokers |
| `/{broker}/connect` | POST | Connect to broker |
| `/{broker}/disconnect` | POST | Disconnect broker |
| `/{broker}/status` | GET | Broker connection status |
| `/{broker}/instruments` | GET | Broker instrument list |

---

## Broker Integrations

### Base Broker
**File:** `brokers/base.py`

Abstract base class for all broker implementations.

```python
class BaseBroker(ABC):
    @abstractmethod
    async def connect(self) -> bool
    
    @abstractmethod
    async def disconnect(self) -> bool
    
    @abstractmethod
    async def place_order(self, order: OrderRequest) -> OrderResponse
    
    @abstractmethod
    async def get_positions(self) -> List[Position]
    
    @abstractmethod
    async def get_historical_data(
        self, 
        symbol: str, 
        interval: str, 
        start_date: datetime, 
        end_date: datetime
    ) -> pd.DataFrame
```

---

### Fyers Broker
**File:** `brokers/fyers.py`

Full-featured Fyers integration with auto-login.

**Features:**
- TOTP-based auto-login (no manual intervention)
- Real-time WebSocket streaming
- Historical data download
- Order placement and management
- Position tracking

**Configuration:**
```json
{
  "fyers": {
    "enabled": true,
    "client_id": "YOUR_APP_ID",
    "secret_key": "YOUR_SECRET",
    "fy_id": "YOUR_FY_ID",
    "totp_key": "YOUR_TOTP_SECRET",
    "pin": "YOUR_PIN",
    "redirect_uri": "http://localhost:8000/fyers/callback"
  }
}
```

---

### Fyers Authentication
**File:** `brokers/fyers_auth.py`

Handles Fyers OAuth flow with TOTP.

**Flow:**
1. Generate TOTP from secret
2. Submit login with fy_id + PIN
3. Verify TOTP
4. Get authorization code
5. Exchange for access token
6. Cache token for session

---

### Fyers WebSocket
**File:** `brokers/fyers_websocket.py`

Real-time data streaming.

**Features:**
- Tick data subscription
- Order book updates
- Automatic reconnection
- Prometheus metrics integration

---

### Zerodha Broker
**File:** `brokers/zerodha.py`

Zerodha Kite Connect integration.

**Note:** Requires manual login (no TOTP auto-login)

---

### Upstox Broker
**File:** `brokers/upstox.py`

Upstox API integration.

---

### Shoonya Broker
**File:** `brokers/shoonya.py`

Shoonya (Finvasia) API integration.

---

### Mock Broker
**File:** `brokers/mock_broker.py`

Mock broker for testing.

**Features:**
- Simulated order execution
- Random fill delays
- Configurable slippage
- Test data generation

---

### Broker Factory
**File:** `brokers/factory.py`

Factory pattern for broker instantiation.

```python
broker_factory = BrokerFactory()

# Create broker instance
broker = broker_factory.create_broker(
    broker_type="fyers",
    config=broker_config,
    use_rust_optimization=False
)

# Get existing broker
broker = broker_factory.get_broker("fyers")
```

---

## Core Services

### Configuration
**File:** `core/config.py`

Application configuration management.

```python
settings = Settings()  # Loads from environment

# Access configuration
settings.DATABASE_URL
settings.REDIS_URL
settings.BROKER_CONFIG
```

**Environment Variables:**
- `DATABASE_URL` - PostgreSQL connection string
- `REDIS_URL` - Redis connection string
- `SECRET_KEY` - JWT secret key
- `BROKER_CONFIG_PATH` - Path to broker config JSON

---

### Database
**File:** `core/database.py`

SQLAlchemy async database setup.

```python
from app.core.database import get_db, async_session

# In endpoint
@router.get("/items")
async def get_items(db: AsyncSession = Depends(get_db)):
    ...
```

---

### Authentication
**File:** `core/auth.py`

JWT authentication utilities.

```python
from app.core.auth import create_access_token, get_current_user

# Create token
token = create_access_token(data={"sub": user.email})

# Get current user (dependency)
@router.get("/me")
async def get_me(user: User = Depends(get_current_user)):
    return user
```

---

### Celery Application
**File:** `core/celery_app.py`

Celery configuration and app instance.

```python
from app.core.celery_app import celery_app

# Define task
@celery_app.task
def my_task(arg):
    ...

# Call task
my_task.delay(arg)
```

---

### Monitoring
**File:** `core/monitoring.py`

Prometheus metrics setup.

**Exported Metrics:**
- `http_requests_total` - Total HTTP requests
- `http_request_duration_seconds` - Request latency
- `celery_tasks_total` - Celery task counts
- `websocket_connections` - Active WebSocket connections

---

## Business Services

### Historical Data Service
**File:** `services/historical_data_service.py`

Historical data management with caching.

**Features:**
- Redis caching layer
- Bulk upsert to TimescaleDB
- Chunked downloads (365-day limit)
- Progress tracking
- Automatic broker initialization

```python
service = HistoricalDataService(db, redis_client)

# Download and store data
result = await service.download_and_store(
    symbol="SBIN",
    interval="5min",
    start_date=date(2024, 1, 1),
    end_date=date(2024, 12, 31),
    broker="fyers"
)

# Get data (with caching)
data = await service.get_data(
    symbol="SBIN",
    interval="5min",
    start_date=date(2024, 1, 1),
    end_date=date(2024, 3, 31)
)
```

---

### Bot Service
**File:** `services/bot_service.py`

Bot lifecycle management.

```python
service = BotService(db)

# Create bot
bot = await service.create_bot(
    user_id=1,
    name="My EMA Bot",
    strategy_id=1,
    capital=100000,
    config={...}
)

# Start bot
await service.start_bot(bot.id)

# Stop bot
await service.stop_bot(bot.id)
```

---

### Strategy Marketplace Service
**File:** `services/strategy_marketplace_service.py`

Strategy catalog and deployment.

```python
service = StrategyMarketplaceService(db)

# List strategies
strategies = await service.list_strategies(category="momentum")

# Deploy as bot
bot = await service.deploy_strategy(
    strategy_id=1,
    user_id=1,
    capital=100000
)
```

---

## Trading Strategies

### Base Strategy
**File:** `strategies/base.py`

Abstract base class for strategies.

```python
class BaseStrategy(ABC):
    @abstractmethod
    def generate_signals(self, data: pd.DataFrame) -> List[Signal]:
        """Generate trading signals from market data"""
        pass
    
    @abstractmethod
    def calculate_position_size(self, signal: Signal, capital: float) -> int:
        """Calculate position size based on risk parameters"""
        pass
```

---

### Strategy Engine
**File:** `strategies/strategy_engine.py`

Strategy execution engine.

```python
engine = StrategyEngine()

# Register strategy
engine.register_strategy("ema_crossover", EMACrossoverStrategy)

# Execute strategy
signals = await engine.execute(
    strategy_name="ema_crossover",
    data=market_data,
    params=strategy_params
)
```

---

### Available Strategies

| Strategy | File | Description |
|----------|------|-------------|
| EMA Crossover | `strategies/ema_crossover.py` | Exponential moving average crossover |
| Momentum Intraday | `strategies/momentum_intraday_trailing.py` | Momentum with trailing stop loss |
| Chartink 9:20 | `strategies/chartink_920_momentum.py` | Chartink scanner based |
| Bollinger Bands | `strategies/examples/bollinger_bands.py` | Bollinger band breakout |
| RSI Divergence | `strategies/examples/rsi_divergence.py` | RSI divergence detection |

---

## Celery Tasks

### Order Tasks
**File:** `tasks/order_tasks.py`

```python
@celery_app.task
def execute_order_async(order_data: dict):
    """Execute order via broker API"""
    pass

@celery_app.task
def process_fill(fill_data: dict):
    """Process order fill, update positions"""
    pass
```

---

### Backtest Tasks
**File:** `tasks/backtest_tasks.py`

```python
@celery_app.task
def run_backtest_async(backtest_id: int):
    """Run backtest in background"""
    pass
```

---

### Data Download Tasks
**File:** `tasks/data_download_tasks.py`

```python
@celery_app.task
def download_historical_data_bulk(
    instruments: List[str],
    interval: str,
    start_date: str,
    end_date: str,
    broker: str
):
    """Bulk download historical data"""
    pass

@celery_app.task
def download_historical_data_step(
    preset: str,
    period: str,
    interval: str,
    broker: str
):
    """Download preset data"""
    pass
```

**Progress Tracking:**
- Progress stored in Redis
- Accessible via `/celery-progress/{task_id}`
- Includes: status, completed_instruments, total_instruments, total_records

---

### Report Tasks
**File:** `tasks/report_tasks.py`

```python
@celery_app.task
def generate_day_end_report(user_id: int, date: str):
    """Generate daily trading summary"""
    pass

@celery_app.task
def generate_trade_report(user_id: int, start_date: str, end_date: str):
    """Generate detailed trade analysis"""
    pass
```

---

## Database Models

### User
**File:** `models/user.py`

```python
class User(Base):
    __tablename__ = "users"
    
    id: int
    email: str
    username: str
    hashed_pin: str
    full_name: str
    is_active: bool
    is_superuser: bool
```

---

### Bot
**File:** `models/bot.py`

```python
class Bot(Base):
    __tablename__ = "bots"
    
    id: int
    user_id: int
    name: str
    strategy_id: int
    status: BotStatus
    capital: Decimal
    config: JSON
    created_at: datetime
    updated_at: datetime
```

---

### Historical Data
**File:** `models/historical_data.py`

```python
class HistoricalData(Base):
    __tablename__ = "historical_data"
    
    id: int
    symbol: str
    exchange: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    interval: str
```

---

### Order
**File:** `models/order.py`

```python
class Order(Base):
    __tablename__ = "orders"
    
    id: int
    bot_id: int
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: int
    price: Decimal
    status: OrderStatus
    broker_order_id: str
```

---

## Error Handling

### Standard Error Response
```python
{
    "detail": "Error message",
    "error_code": "ERROR_CODE",
    "timestamp": "2024-01-24T10:30:00Z"
}
```

### Custom Exceptions
```python
from app.core.exceptions import (
    BrokerConnectionError,
    OrderValidationError,
    InsufficientCapitalError,
    StrategyNotFoundError
)
```

---

## Health Checks

### Health Endpoint
**Path:** `/health`

```json
{
    "status": "healthy",  // healthy, degraded, unhealthy
    "checks": {
        "database": {
            "status": "healthy"
        },
        "redis": {
            "status": "healthy"
        }
    }
}
```

**Docker Health Check:**
- Returns 200 if database is healthy (core requirement)
- Redis degraded state does not fail health check

---

## Logging

### Advanced Logger
**File:** `core/advanced_logging.py`

```python
from app.core.advanced_logging import advanced_logger, LogCategory

advanced_logger.log(
    level="INFO",
    category=LogCategory.BROKER,
    event="broker_connected",
    message="Connected to Fyers",
    broker="fyers"
)
```

**Log Categories:**
- `BROKER` - Broker operations
- `ORDER` - Order execution
- `STRATEGY` - Strategy signals
- `DATA` - Data operations
- `SYSTEM` - System events

---

## Best Practices

### API Guidelines
1. Use Pydantic models for request/response validation
2. Return appropriate HTTP status codes
3. Include proper error messages
4. Log all operations
5. Use dependency injection

### Service Guidelines
1. Keep services stateless
2. Use async/await consistently
3. Handle database transactions properly
4. Implement proper error handling
5. Add unit tests

### Task Guidelines
1. Keep tasks idempotent
2. Use proper retry configuration
3. Store progress in Redis
4. Handle task cancellation
5. Log task start/completion

---

## Adding New Services

1. Create service file in `services/`
2. Define service class with async methods
3. Add database dependencies as needed
4. Register in dependency injection
5. Create API endpoints
6. Add Celery tasks if needed
7. Write unit tests
8. Document in this file
