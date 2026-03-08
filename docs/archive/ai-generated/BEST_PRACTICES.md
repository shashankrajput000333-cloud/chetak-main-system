> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Best Practices & Coding Standards

## Project Organization

### Directory Structure
```
chetak-main-system/
├── packages/                    # Shared libraries (zero infrastructure deps)
│   ├── chetak-models/           # Domain models, dataclasses
│   ├── chetak-strategies/       # Strategy base, indicators, position sizing
│   ├── config-common/           # Pydantic settings
│   ├── chetak-risk-common/      # Shared risk types
│   └── chetak-broker-common/    # Broker abstraction types
├── services/
│   ├── backend/src/             # Pod 5 — REST API, OMS, Auth
│   │   ├── api/v1/endpoints/    # Command layer (API routes)
│   │   ├── oms/                 # Logic layer (OMS gateway, risk, orders)
│   │   ├── repositories/        # Adapter layer (asyncpg DB access)
│   │   ├── core/                # Auth, config, tracing, rate limiting
│   │   ├── orchestrator/        # Strategy lifecycle management
│   │   └── risk/                # Portfolio risk, IV surface
│   ├── strategy-engine/src/     # Pod 6 — Signal generation
│   │   ├── engine.py            # Strategy execution engine
│   │   └── indicators/          # Technical indicators
│   ├── feed-processor/src/      # Pod 4 — Broker WebSocket adapters
│   │   ├── broker_adapters/     # Shoonya, Fyers, Zerodha adapters
│   │   └── connection_manager.py
│   ├── worker/src/              # Pod 7 — Celery tasks, ML training
│   │   ├── tasks/               # Background tasks
│   │   └── notifications/       # Notification channels
│   ├── simulation/src/          # Pod 8 — Backtesting, paper trading, scanner
│   │   ├── backtesting/         # Backtesting engine
│   │   └── scanner/             # Market scanner
│   └── frontend/src/            # Pod 9 — React SPA
│       ├── api/                 # API client, WebSocket
│       ├── components/          # React components
│       └── stores/              # State management
├── infrastructure/
│   ├── docker/                  # Docker Compose, Dockerfiles
│   └── timescaledb/             # init.sql schema
└── docs/                        # Documentation
```

### Module Organization: QCLAW Architecture

**QCLAW** = Quantitative Command-Logic-Adapter-Worker

Every service follows this layering:

```
Q-Command  -> Market Interface (API, gRPC, FIX gateway, compliance checks)
Q-Logic    -> Alpha Generation & Risk (pure functions, NO infrastructure imports)
Q-Adapter  -> Market Connectivity (DB repos, Redis, Kafka, broker SDKs, execution adapters)
Q-Worker   -> Analytics & Compliance (Celery tasks, regulatory reporting, ML training)
```

**Critical Rule**: Q-Logic layer must have ZERO imports from:
- `asyncpg`, `psycopg2`, `sqlalchemy`
- `redis`, `aioredis`
- `aiokafka`, `confluent_kafka`
- `grpc`, `httpx`, `requests`
- Broker SDKs (`NorenRestApiPy`, `fyers_apiv3`, `kiteconnect`)

```python
# ✅ Good - Logic layer (oms/order_validator.py)
from decimal import Decimal
from chetak_models import Order, RiskLimits

def validate_order_value(order: Order, limits: RiskLimits) -> tuple[bool, str]:
    """Pure validation logic - no infrastructure deps."""
    if order.quantity <= 0:
        return False, "Quantity must be positive"

    value = order.price * Decimal(order.quantity)
    if value > limits.max_order_value:
        return False, f"Order value {value} exceeds limit {limits.max_order_value}"

    return True, ""

# ❌ Bad - Logic layer with infrastructure imports
from repositories.postgres import OrderRepository  # WRONG - infrastructure in Logic

async def validate_order(order: Order) -> bool:
    repo = OrderRepository()  # Logic layer should NOT talk to DB directly
    existing = await repo.get_by_id(order.id)
    ...
```

## Coding Practices

### 1. Type Hints & Annotations

**ALWAYS** use type hints on function signatures.

```python
# ✅ Good - Complete type hints
from __future__ import annotations  # Required in every Python file
from decimal import Decimal
from chetak_models import Order, Position

async def calculate_pnl(position: Position, current_price: Decimal) -> Decimal:
    """Calculate P&L for a position."""
    return (current_price - position.avg_price) * Decimal(position.quantity)

# ❌ Bad - No type hints
async def calculate_pnl(position, current_price):
    return (current_price - position.avg_price) * position.quantity
```

### 2. Decimal for Money Calculations

**NEVER** use `float` for prices, quantities, or money. Use `Decimal`.

```python
from decimal import Decimal

# ✅ Good - Decimal
def calculate_order_value(price: Decimal, quantity: int) -> Decimal:
    return price * Decimal(quantity)

# ✅ Good - Decimal from string
slippage_bps = Decimal("0.05")  # 5 basis points
max_loss = Decimal("50000.00")

# ❌ Bad - Float (precision loss)
def calculate_order_value(price: float, quantity: int) -> float:
    return price * quantity  # Precision errors accumulate!
```

### 3. Async-First

All I/O operations must be `async def`.

```python
# ✅ Good - Async I/O
async def place_order(
    order: Order,
    gateway: OMSGateway,
    db: AsyncSession
) -> OrderResponse:
    """Place an order through OMS gateway."""
    response = await gateway.place_order(order)
    await db.execute(insert(OrderTable).values(response.model_dump()))
    await db.commit()
    return response

# ❌ Bad - Blocking I/O
def place_order(order: Order) -> OrderResponse:
    response = requests.post("/api/orders", json=order)  # Blocks event loop!
    return response.json()
```

### 4. Pydantic v2 for Data Models

Use Pydantic for request/response models, configuration, and validation.

```python
from pydantic import BaseModel, Field, field_validator
from decimal import Decimal

class OrderRequest(BaseModel):
    """Order request from API."""
    symbol: str = Field(..., min_length=1, max_length=50)
    quantity: int = Field(..., gt=0, le=100000)
    price: Decimal = Field(..., gt=Decimal("0"))

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        if not v.startswith(("NSE:", "NFO:")):
            raise ValueError("Symbol must start with NSE: or NFO:")
        return v.upper()

# ❌ Bad - Raw dict
def place_order(order: dict) -> dict:
    # No validation, no typing, error-prone
    if order["quantity"] <= 0:  # KeyError risk
        raise ValueError("Invalid quantity")
    ...
```

### 5. Thin API Handlers (< 15 Lines Business Logic)

Delegate to service/logic layer immediately.

```python
# ✅ Good - Thin handler (services/backend/src/api/v1/endpoints/trading.py)
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from api.deps import get_db, get_current_user
from oms.gateway import OMSGateway
from repositories.user import UserRepository

router = APIRouter()

@router.post("/orders", response_model=OrderResponse)
async def create_order(
    request: OrderRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    gateway: OMSGateway = Depends(get_oms_gateway)
):
    """Create a new order (Command layer)."""
    # Validate request (already done by Pydantic)
    # Delegate to Logic layer
    order = Order.from_request(request, user_id=user.id)
    response = await gateway.place_order(order)

    # Save to Adapter layer
    repo = UserRepository(db)
    await repo.save_order(response)

    return response

# ❌ Bad - Fat handler with business logic
@router.post("/orders")
async def create_order(request: dict):
    # 50+ lines of validation, calculations, DB calls...
    # Business logic should NOT be in handlers!
    if request["quantity"] <= 0:
        raise ValueError(...)

    # Calculate margins
    margin = request["price"] * request["quantity"] * 0.2

    # Check limits
    user_funds = await db.fetch_one("SELECT funds FROM users...")

    # ... 40 more lines ...
```

### 6. File Size Limit (Max 300 Lines)

Break large files into smaller modules.

```python
# ✅ Good - Split into focused modules
# services/backend/src/oms/order_validator.py (150 lines)
# services/backend/src/oms/position_tracker.py (180 lines)
# services/backend/src/oms/risk_checks.py (220 lines)

# ❌ Bad - Giant God module
# services/backend/src/oms/everything.py (2000 lines)
```

### 7. Registry Pattern for Extensibility

Use decorators to register strategies, indicators, channels, etc.

```python
# ✅ Good - Registry pattern (packages/chetak-strategies/)
from chetak_strategies import StrategyBase, register_strategy
from chetak_models import Tick, Signal

@register_strategy("mean_reversion")
class MeanReversionStrategy(StrategyBase):
    """Mean reversion strategy."""

    async def on_tick(self, tick: Tick) -> Signal | None:
        # Pure logic - no infrastructure imports
        sma = self.indicators.sma(self.data["close"], period=20)
        if tick.ltp < sma * Decimal("0.98"):
            return Signal(action="BUY", confidence=0.8)
        return None

# ✅ Good - Registry pattern (services/worker/src/notifications/channels/)
from notifications.base import NotificationChannel, register_channel

@register_channel("telegram")
class TelegramChannel(NotificationChannel):
    """Telegram notification channel."""

    async def send(self, message: str, recipient: str) -> bool:
        # Adapter layer - can use httpx, telegram SDK
        ...
```

### 8. Logging (Not Print)

Use `structlog` or stdlib `logging`, never `print()`.

```python
import structlog

logger = structlog.get_logger(__name__)

# ✅ Good - Structured logging
async def place_order(order: Order) -> OrderResponse:
    logger.info(
        "order_placing",
        order_id=order.id,
        symbol=order.symbol,
        quantity=order.quantity,
        price=str(order.price),
        user_id=order.user_id
    )

    try:
        response = await gateway.place_order(order)
        logger.info("order_placed", order_id=response.order_id, status=response.status)
        return response
    except Exception as e:
        logger.error("order_failed", order_id=order.id, error=str(e), exc_info=True)
        raise

# ❌ Bad - Print statements
print(f"Placing order {order.id}")  # Not structured, not filterable
print(f"Order placed: {response}")
```

### 9. Typed Exceptions (Not Bare `except`)

Use specific exception types and custom exceptions.

```python
# ✅ Good - Typed exceptions
from chetak_models.exceptions import InsufficientFundsError, RiskLimitExceededError

async def place_order(order: Order) -> OrderResponse:
    try:
        response = await gateway.place_order(order)
        return response
    except InsufficientFundsError as e:
        logger.warning("insufficient_funds", order_id=order.id, required=e.required)
        raise
    except RiskLimitExceededError as e:
        logger.warning("risk_limit_exceeded", order_id=order.id, limit=e.limit)
        raise
    except ConnectionError as e:
        logger.error("broker_connection_failed", error=str(e))
        # Retry or fallback logic
        raise

# ❌ Bad - Bare except
try:
    response = await gateway.place_order(order)
except Exception as e:  # Too broad
    print(f"Error: {e}")  # Loses context
```

### 10. Redis DB Allocation

Use the correct Redis database for each service.

```python
# services/backend/src/core/config.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    redis_host: str = "localhost"
    redis_port: int = 6379

    # Redis DB allocation
    redis_db_celery: int = 0      # Celery/Worker
    redis_db_feed: int = 1         # Feed processor ticks
    redis_db_sessions: int = 2     # Strategy engine sessions
    redis_db_cache: int = 3        # Cache/Simulation
    redis_db_ml: int = 4           # ML models/training
    redis_db_oms: int = 5          # OMS order book

# services/backend/src/oms/adapters/redis_adapter.py
import redis.asyncio as redis

async def get_oms_redis() -> redis.Redis:
    """Get Redis connection for OMS (DB 5)."""
    return redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db_oms,  # DB 5 for OMS
        decode_responses=True
    )
```

## Performance Optimization

### 1. Vectorized Operations

Use NumPy/Pandas for array operations.

```python
import numpy as np
import pandas as pd

# ✅ Good - Vectorized
def calculate_returns(prices: pd.Series) -> pd.Series:
    """Calculate percentage returns."""
    return prices.pct_change()

# ✅ Good - NumPy
def calculate_bollinger_bands(prices: np.ndarray, period: int = 20) -> tuple[np.ndarray, np.ndarray]:
    """Calculate Bollinger Bands."""
    sma = pd.Series(prices).rolling(period).mean().values
    std = pd.Series(prices).rolling(period).std().values
    upper = sma + (2 * std)
    lower = sma - (2 * std)
    return upper, lower

# ❌ Bad - Loop
def calculate_returns(prices: list[float]) -> list[float]:
    returns = []
    for i in range(1, len(prices)):
        ret = (prices[i] - prices[i-1]) / prices[i-1]
        returns.append(ret)
    return returns  # 100x slower!
```

### 2. Efficient Data Structures

```python
from collections import deque, defaultdict

# ✅ Good - deque for FIFO
recent_orders = deque(maxlen=1000)  # Auto-evicts oldest
recent_orders.append(order)

# ✅ Good - set for membership
active_symbols = {"NSE:NIFTY 50", "NSE:BANKNIFTY"}
if symbol in active_symbols:  # O(1)
    ...

# ✅ Good - defaultdict for counting
order_counts: dict[str, int] = defaultdict(int)
order_counts[symbol] += 1

# ❌ Bad - list for lookups
active_symbols = ["NSE:NIFTY 50", "NSE:BANKNIFTY"]
if symbol in active_symbols:  # O(n)
    ...
```

### 3. Database Optimization

```python
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

# ✅ Good - Batch insert
async def save_orders(orders: list[Order], db: AsyncSession):
    stmt = insert(OrderTable).values([o.model_dump() for o in orders])
    await db.execute(stmt)
    await db.commit()

# ✅ Good - Select specific columns
async def get_order_ids(db: AsyncSession) -> list[str]:
    stmt = select(OrderTable.id, OrderTable.symbol)  # Only needed columns
    result = await db.execute(stmt)
    return [row.id for row in result]

# ❌ Bad - N+1 queries
for order in orders:
    await db.add(order)
    await db.commit()  # Individual commits - slow!

# ❌ Bad - Select *
async def get_order_ids(db: AsyncSession) -> list[str]:
    stmt = select(OrderTable)  # Fetches ALL columns
    result = await db.execute(stmt)
    return [row.id for row in result]
```

### 4. Caching

```python
from functools import lru_cache
import redis.asyncio as redis

# ✅ Good - LRU cache for pure functions
@lru_cache(maxsize=1000)
def calculate_lot_size(symbol: str) -> int:
    """Get lot size for symbol (static data)."""
    lot_sizes = {"NSE:NIFTY 50": 50, "NSE:BANKNIFTY": 15}
    return lot_sizes.get(symbol, 1)

# ✅ Good - Redis cache for async operations
async def get_user_limits(user_id: int, cache: redis.Redis) -> RiskLimits:
    """Get user risk limits with Redis cache."""
    cache_key = f"limits:{user_id}"
    cached = await cache.get(cache_key)
    if cached:
        return RiskLimits.model_validate_json(cached)

    # Fetch from DB
    limits = await db.fetch_limits(user_id)
    await cache.setex(cache_key, 300, limits.model_dump_json())  # 5min TTL
    return limits
```

## Testing

### 1. Unit Tests (Logic Layer)

Test pure functions without infrastructure.

```python
import pytest
from decimal import Decimal
from chetak_models import Order, RiskLimits
from oms.order_validator import validate_order_value

def test_validate_order_value_within_limit():
    """Test order validation when within limit."""
    order = Order(
        symbol="NSE:RELIANCE",
        quantity=10,
        price=Decimal("2500.00")
    )
    limits = RiskLimits(max_order_value=Decimal("50000.00"))

    is_valid, reason = validate_order_value(order, limits)

    assert is_valid is True
    assert reason == ""

def test_validate_order_value_exceeds_limit():
    """Test order validation when exceeds limit."""
    order = Order(
        symbol="NSE:RELIANCE",
        quantity=100,
        price=Decimal("2500.00")  # 250k value
    )
    limits = RiskLimits(max_order_value=Decimal("50000.00"))

    is_valid, reason = validate_order_value(order, limits)

    assert is_valid is False
    assert "exceeds limit" in reason
```

### 2. Integration Tests (Adapter Layer)

Test database, Redis, external APIs with mocks.

```python
import pytest
from unittest.mock import AsyncMock, patch
from sqlalchemy.ext.asyncio import AsyncSession
from repositories.postgres import OrderRepository

@pytest.mark.asyncio
async def test_save_order(db_session: AsyncSession):
    """Test saving order to PostgreSQL."""
    repo = OrderRepository(db_session)
    order = Order(
        symbol="NSE:NIFTY 50",
        quantity=50,
        price=Decimal("21500.00")
    )

    saved = await repo.save(order)

    assert saved.id is not None
    assert saved.symbol == "NSE:NIFTY 50"

@pytest.mark.asyncio
@patch("broker_adapters.shoonya.NorenApi")
async def test_place_order_broker(mock_api):
    """Test placing order via broker adapter."""
    mock_api.place_order.return_value = {"norenordno": "12345"}

    adapter = ShoonyaAdapter(mock_api)
    response = await adapter.place_order(order)

    assert response.order_id == "12345"
    mock_api.place_order.assert_called_once()
```

### 3. Running Tests

```bash
# Backend tests
cd services/backend
pytest tests/ -v

# Specific test file
pytest tests/unit/test_order_validator.py -v

# Integration tests only
pytest tests/integration/ -v

# With coverage
pytest --cov=src --cov-report=html

# Frontend tests
cd services/frontend
npm test

# Watch mode
npm test -- --watch
```

## Code Quality Tools

### 1. Linting (Ruff)

```bash
# Check all services and packages
ruff check services/ packages/

# Auto-fix issues
ruff check --fix services/ packages/

# Specific service
ruff check services/backend/src/
```

### 2. Type Checking (mypy)

```bash
# Type check backend
mypy services/backend/src/

# Strict mode
mypy --strict services/backend/src/

# Type check specific file
mypy services/backend/src/oms/gateway.py
```

### 3. Security Scanning

```bash
# Check for vulnerable dependencies
pip-audit

# Bandit security scan
bandit -r services/backend/src/
```

## Security Best Practices

### 1. Secrets Management

```python
from pydantic_settings import BaseSettings

# ✅ Good - Environment variables
class Settings(BaseSettings):
    shoonya_api_key: str
    shoonya_api_secret: str
    jwt_secret: str
    postgres_password: str

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

settings = Settings()

# ❌ Bad - Hardcoded secrets
API_KEY = "abc123"  # NEVER commit secrets!
```

### 2. Authentication (PyJWT, not python-jose)

```python
from datetime import datetime, timedelta
import jwt
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ✅ Good - Password hashing with bcrypt
def hash_password(password: str) -> str:
    """Hash password using bcrypt."""
    return pwd_context.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    """Verify password against hash."""
    return pwd_context.verify(plain, hashed)

# ✅ Good - JWT with PyJWT (not python-jose)
def create_access_token(user_id: int, expires_delta: timedelta) -> str:
    """Create JWT access token."""
    expire = datetime.utcnow() + expires_delta
    payload = {
        "sub": str(user_id),
        "exp": expire,
        "type": "access"
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")

def decode_access_token(token: str) -> dict:
    """Decode and validate JWT token."""
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
```

### 3. Input Validation (Pydantic)

```python
from pydantic import BaseModel, field_validator
from decimal import Decimal

class OrderRequest(BaseModel):
    """Validated order request."""
    symbol: str
    quantity: int
    price: Decimal

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        # Prevent SQL injection, XSS
        if not v.replace(":", "").replace(" ", "").isalnum():
            raise ValueError("Invalid symbol format")
        return v.upper()

    @field_validator("quantity")
    @classmethod
    def validate_quantity(cls, v: int) -> int:
        if v <= 0 or v > 100000:
            raise ValueError("Quantity must be between 1 and 100000")
        return v
```

### 4. Rate Limiting

```python
from fastapi import APIRouter, Request, HTTPException
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
router = APIRouter()

# ✅ Good - Rate limiting on API endpoints
@router.post("/orders")
@limiter.limit("10/minute")  # 10 orders per minute
async def create_order(request: Request, order: OrderRequest):
    """Create order with rate limiting."""
    ...
```

## Code Review Checklist

Before submitting code:

- [ ] `from __future__ import annotations` in every Python file
- [ ] Type hints on ALL function signatures
- [ ] Decimal used for all money/price calculations (not float)
- [ ] Async/await for all I/O operations
- [ ] Pydantic models for request/response (not raw dict)
- [ ] QCLAW layering followed (Q-Logic has zero infrastructure imports)
- [ ] API handlers < 15 lines business logic
- [ ] Files < 300 lines (split if larger)
- [ ] Logging with structlog/logging (not print)
- [ ] Typed exceptions (not bare `except Exception`)
- [ ] Unit tests for Logic layer
- [ ] Integration tests for Adapter layer
- [ ] Docstrings for public APIs
- [ ] No hardcoded secrets (use environment variables)
- [ ] `ruff check` passes
- [ ] `mypy` passes
- [ ] Tests pass (`pytest` or `npm test`)

## Git Workflow

### Branch Strategy
- `master` - Production ready code (main branch)
- `develop` - Development branch (if used)
- `feature/<name>` - Feature branches
- `fix/<name>` - Bug fix branches
- `hotfix/<name>` - Production hotfix branches

### Commit Messages

Follow conventional commits:

```
feat: add RSI indicator with Wilder's smoothing
fix: correct Decimal usage in position sizing
refactor: split OMSGateway into Local and gRPC implementations
perf: optimize backtesting engine with vectorization
test: add unit tests for order validator
docs: update BEST_PRACTICES with QCLAW examples
chore: upgrade dependencies to latest versions
```

## Resources

- [Python Type Hints](https://docs.python.org/3/library/typing.html)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Pydantic v2 Documentation](https://docs.pydantic.dev/latest/)
- [Python Decimal Module](https://docs.python.org/3/library/decimal.html)
- [Async Python](https://docs.python.org/3/library/asyncio.html)
- [Ruff Linter](https://docs.astral.sh/ruff/)
- [mypy Type Checker](https://mypy.readthedocs.io/)
- [structlog Logging](https://www.structlog.org/)
