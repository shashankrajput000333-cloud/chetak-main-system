# Best Practices & Coding Standards

## Project Organization

### Directory Structure
```
advance-trading-app-cursor/
├── backend/                 # Backend application
│   ├── app/
│   │   ├── api/            # API endpoints
│   │   ├── brokers/        # Broker implementations
│   │   ├── core/           # Core modules (monitoring, retry, protection)
│   │   ├── strategies/     # Trading strategies
│   │   ├── backtesting/    # Backtesting engine
│   │   ├── data/           # Data management
│   │   └── models/         # Database models
│   ├── tests/              # Unit and integration tests
│   └── requirements.txt
├── frontend/                # Frontend application
├── scripts/                 # Utility scripts
├── docs/                    # Documentation
└── docker/                 # Docker configurations
```

### Module Organization
- **Single Responsibility**: Each module has one clear purpose
- **Separation of Concerns**: Business logic separate from infrastructure
- **Dependency Injection**: Use dependency injection for testability
- **Interface Segregation**: Small, focused interfaces

## Coding Practices

### Performance Optimization

#### 1. Use Async/Await
```python
# ✅ Good - Async
async def place_order(order: OrderRequest) -> OrderResponse:
    result = await broker.place_order(order)
    return result

# ❌ Bad - Blocking
def place_order(order: OrderRequest) -> OrderResponse:
    result = broker.place_order(order)  # Blocks
    return result
```

#### 2. Vectorized Operations
```python
# ✅ Good - Vectorized
import numpy as np
returns = np.diff(prices) / prices[:-1]

# ❌ Bad - Loop
returns = []
for i in range(1, len(prices)):
    returns.append((prices[i] - prices[i-1]) / prices[i-1])
```

#### 3. Efficient Data Structures
```python
# ✅ Good - Use deque for fast append/pop
from collections import deque
recent_orders = deque(maxlen=1000)

# ✅ Good - Use sets for membership testing
instruments = set(['NSE:NIFTY 50', 'NSE:BANKNIFTY'])

# ❌ Bad - List for frequent lookups
instruments = ['NSE:NIFTY 50', 'NSE:BANKNIFTY']  # O(n) lookup
```

#### 4. Database Optimization
```python
# ✅ Good - Batch operations
await session.execute(
    insert(Order).values([order1, order2, order3])
)

# ❌ Bad - Individual inserts
for order in orders:
    await session.add(order)
```

#### 5. Caching
```python
# ✅ Good - Cache expensive operations
from functools import lru_cache

@lru_cache(maxsize=1000)
def get_instrument_token(instrument: str) -> str:
    # Expensive lookup
    return token
```

### Error Handling

#### 1. Retry Mechanisms
```python
from app.core.retry_handler import retry_with_backoff, ORDER_RETRY_CONFIG

@retry_with_backoff(ORDER_RETRY_CONFIG)
async def place_order_safe(order: OrderRequest) -> OrderResponse:
    return await broker.place_order(order)
```

#### 2. Circuit Breaker
```python
from app.core.retry_handler import CircuitBreaker

circuit_breaker = CircuitBreaker(
    failure_threshold=5,
    recovery_timeout=60.0
)

result = await circuit_breaker.call_async(broker.place_order, order)
```

#### 3. Fallback Handling
```python
from app.core.retry_handler import FallbackHandler

fallback = FallbackHandler(fallback_brokers=['fyers', 'upstox'])
result = await fallback.execute_with_fallback(
    place_order_func,
    'zerodha',
    order
)
```

### Order Protection

#### 1. Pre-Order Checks
```python
from app.core.order_protection import order_protection

# Check before placing order
allowed, reason = order_protection.check_order_allowed(
    order_value=order.quantity * order.price,
    instrument=order.instrument,
    side=order.side
)

if not allowed:
    raise ValueError(f"Order not allowed: {reason}")
```

#### 2. Loss Prevention
```python
# Automatic stop on loss
config = OrderProtectionConfig(
    max_daily_loss=50000.0,
    auto_stop_on_loss=True,
    loss_threshold_percent=5.0
)
```

### Code Quality

#### 1. Type Hints
```python
# ✅ Good - Type hints
def calculate_pnl(position: Position, current_price: float) -> float:
    return (current_price - position.avg_price) * position.quantity

# ❌ Bad - No type hints
def calculate_pnl(position, current_price):
    return (current_price - position.avg_price) * position.quantity
```

#### 2. Docstrings
```python
# ✅ Good - Clear docstrings
def place_order(order: OrderRequest) -> OrderResponse:
    """
    Place an order on the broker.
    
    Args:
        order: Order request with instrument, side, quantity, etc.
        
    Returns:
        Order response with order_id and status
        
    Raises:
        ValueError: If order validation fails
        ConnectionError: If broker connection fails
    """
    ...
```

#### 3. Constants
```python
# ✅ Good - Use constants
MAX_ORDER_VALUE = 1000000.0
DEFAULT_COMMISSION = 0.1

# ❌ Bad - Magic numbers
if order_value > 1000000.0:  # What is this number?
    ...
```

#### 4. Logging
```python
# ✅ Good - Structured logging
from app.core.monitoring import monitor

monitor.log(
    level=LogLevel.INFO,
    event="order_placed",
    order_id=order_id,
    broker="zerodha",
    instrument=instrument
)

# ❌ Bad - Print statements
print(f"Order placed: {order_id}")  # Not structured, hard to parse
```

### Testing

#### 1. Unit Tests
```python
import pytest
from app.brokers.zerodha import ZerodhaBroker

@pytest.mark.asyncio
async def test_place_order():
    broker = ZerodhaBroker(config)
    await broker.connect()
    
    order = OrderRequest(...)
    response = await broker.place_order(order)
    
    assert response.status == OrderStatus.OPEN
    assert response.order_id is not None
```

#### 2. Integration Tests
```python
@pytest.mark.integration
async def test_order_flow():
    # Test complete order flow
    ...
```

#### 3. Mock External Dependencies
```python
from unittest.mock import AsyncMock, patch

@patch('app.brokers.zerodha.KiteConnect')
async def test_broker_connection(mock_kite):
    mock_kite.return_value.profile.return_value = {"user_id": "test"}
    ...
```

## Data Management

### Historical Data Organization
```python
# Use HistoricalDataManager
from app.data.historical_data_manager import HistoricalDataManager, DataFormat

data_manager = HistoricalDataManager(
    data_dir="data/historical",
    format=DataFormat.PARQUET,  # Fast, compressed
    compression=True
)

# Save data
data_manager.save_data(df, "NSE:NIFTY 50", "1min", datetime.now())

# Load data
data = data_manager.load_data(
    "NSE:NIFTY 50",
    "1min",
    start_date,
    end_date
)
```

### Data Cleaning
```python
# Always clean data before use
cleaned_data = data_manager.clean_data(raw_data)
```

## Security Best Practices

### 1. Secrets Management
```python
# ✅ Good - Environment variables
import os
api_key = os.getenv("ZERODHA_API_KEY")

# ❌ Bad - Hardcoded secrets
api_key = "your-secret-key"  # Never do this!
```

### 2. Input Validation
```python
from pydantic import BaseModel, validator

class OrderRequest(BaseModel):
    quantity: int
    
    @validator('quantity')
    def validate_quantity(cls, v):
        if v <= 0:
            raise ValueError('Quantity must be positive')
        if v > 10000:
            raise ValueError('Quantity exceeds maximum')
        return v
```

### 3. Rate Limiting
```python
# Built into order protection
order_protection.config.max_orders_per_minute = 10
```

## Performance Monitoring

### 1. Track Metrics
```python
from app.core.monitoring import monitor

# Automatically tracked in broker implementations
# Access metrics:
stats = monitor.get_system_stats()
print(f"Avg Latency: {stats['avg_execution_latency_ms']}ms")
```

### 2. Network Monitoring
```python
from app.core.network_monitor import network_monitor

# Continuous monitoring
stats = network_monitor.get_network_stats("zerodha")
if stats.connection_quality == "poor":
    # Switch to fallback broker
    ...
```

## Deployment Best Practices

### 1. Environment Configuration
```python
# Use environment-specific configs
if os.getenv("ENVIRONMENT") == "production":
    config = ProductionConfig()
else:
    config = DevelopmentConfig()
```

### 2. Health Checks
```python
# Implement health check endpoints
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "database": await check_database(),
        "redis": await check_redis()
    }
```

### 3. Graceful Shutdown
```python
@app.on_event("shutdown")
async def shutdown_event():
    # Close connections
    await broker.disconnect()
    network_monitor.stop_monitoring()
```

## Code Review Checklist

- [ ] Type hints on all functions
- [ ] Docstrings for public APIs
- [ ] Error handling with retries
- [ ] Order protection checks
- [ ] Logging for important events
- [ ] Unit tests for new code
- [ ] Performance considerations
- [ ] Security review
- [ ] No hardcoded secrets
- [ ] Follows project structure

## Git Workflow

### Branch Strategy
- `main` - Production ready code
- `develop` - Development branch
- `feature/*` - Feature branches
- `hotfix/*` - Hotfix branches

### Commit Messages
```
feat: Add Zerodha broker v5 support
fix: Fix order retry mechanism
docs: Update API documentation
perf: Optimize backtesting engine
test: Add unit tests for order protection
```

## Resources

- [Python Type Hints](https://docs.python.org/3/library/typing.html)
- [FastAPI Best Practices](https://fastapi.tiangolo.com/tutorial/)
- [Async Python](https://docs.python.org/3/library/asyncio.html)
- [Pandas Performance](https://pandas.pydata.org/docs/user_guide/enhancingperf.html)
