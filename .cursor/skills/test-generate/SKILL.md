---
name: test-generate
description: Generates comprehensive test suites for Chetak modules. Creates unit tests for Logic layer (no mocks), integration tests for Adapters, and API tests for Command layer. Use when asked to add tests, improve coverage, or test a specific module.
---

# Test Generation Skill

Generate appropriate tests based on the CLAW layer of the target module.

## When to Use

- User asks to "add tests", "improve coverage", "test this module"
- After implementing new features
- When coverage is below thresholds (80% Logic, 60% Adapter)

## Test Strategy by Layer

### Logic Layer Tests (Unit)

**Location**: `tests/unit/`
**Approach**: Pure pytest, NO infrastructure mocks

```python
# tests/unit/test_order_validator.py
import pytest
from src.oms.validators import validate_order

class TestOrderValidator:
    def test_valid_order_passes(self):
        order = Order(symbol="RELIANCE", qty=10, side="BUY", price=2500.0)
        assert validate_order(order) is True

    def test_negative_quantity_rejected(self):
        order = Order(symbol="RELIANCE", qty=-10, side="BUY", price=2500.0)
        with pytest.raises(ValidationError, match="quantity must be positive"):
            validate_order(order)

    @pytest.mark.parametrize("qty,expected", [
        (1, True),
        (100, True),
        (0, False),
        (-1, False),
    ])
    def test_quantity_boundaries(self, qty, expected):
        order = Order(symbol="RELIANCE", qty=qty, side="BUY", price=2500.0)
        assert validate_order(order) == expected
```

**Key Rules**:
- No `unittest.mock` for databases/Redis
- Test with real data structures
- Use `pytest.mark.parametrize` for edge cases
- Focus on business logic correctness

### Adapter Layer Tests (Integration)

**Location**: `tests/integration/`
**Approach**: Use testcontainers or test database

```python
# tests/integration/test_order_repository.py
import pytest
from testcontainers.postgres import PostgresContainer

@pytest.fixture(scope="module")
def postgres():
    with PostgresContainer("timescale/timescaledb:latest-pg15") as pg:
        yield pg

@pytest.fixture
async def order_repo(postgres):
    pool = await asyncpg.create_pool(postgres.get_connection_url())
    return OrderRepository(pool)

class TestOrderRepository:
    @pytest.mark.asyncio
    async def test_save_and_retrieve(self, order_repo):
        order = Order(...)
        saved = await order_repo.save(order)
        retrieved = await order_repo.get_by_id(saved.id)
        assert retrieved.symbol == order.symbol

    @pytest.mark.asyncio
    async def test_list_by_status(self, order_repo):
        # Create orders with different statuses
        await order_repo.save(Order(status="PENDING"))
        await order_repo.save(Order(status="FILLED"))

        pending = await order_repo.list_by_status("PENDING")
        assert len(pending) == 1
```

**Key Rules**:
- Use testcontainers for real DB testing
- Test actual SQL queries
- Verify data integrity
- Test error conditions (connection failures, etc.)

### Command Layer Tests (API)

**Location**: `tests/api/`
**Approach**: Use FastAPI TestClient with dependency overrides

```python
# tests/api/test_orders_api.py
import pytest
from fastapi.testclient import TestClient
from src.main import app
from src.core.auth import get_current_user

# Mock user for auth
@pytest.fixture
def mock_user():
    return User(id=1, email="test@example.com")

@pytest.fixture
def client(mock_user):
    def override_auth():
        return mock_user
    app.dependency_overrides[get_current_user] = override_auth
    yield TestClient(app)
    app.dependency_overrides.clear()

class TestOrdersAPI:
    def test_create_order_success(self, client):
        response = client.post("/api/v1/orders", json={
            "symbol": "RELIANCE",
            "qty": 10,
            "side": "BUY",
            "order_type": "LIMIT",
            "price": 2500.0
        })
        assert response.status_code == 201
        assert response.json()["symbol"] == "RELIANCE"

    def test_create_order_invalid_quantity(self, client):
        response = client.post("/api/v1/orders", json={
            "symbol": "RELIANCE",
            "qty": -10,
            "side": "BUY"
        })
        assert response.status_code == 400
        assert "quantity" in response.json()["detail"].lower()

    def test_unauthorized_without_token(self):
        client = TestClient(app)  # No auth override
        response = client.get("/api/v1/orders")
        assert response.status_code == 401
```

### Strategy Tests

**Location**: `tests/unit/strategies/`
**Approach**: Test with simulated tick data

```python
# tests/unit/strategies/test_ema_crossover.py
import pytest
from chetak_strategies import get_strategy
from tests.fixtures import make_tick_series

class TestEMACrossoverStrategy:
    @pytest.fixture
    def strategy(self):
        return get_strategy("ema_crossover")({
            "fast_period": 9,
            "slow_period": 21,
            "symbol": "RELIANCE"
        })

    @pytest.mark.asyncio
    async def test_no_signal_insufficient_data(self, strategy):
        # Not enough ticks to compute EMA
        tick = make_tick(ltp=100.0)
        signal = await strategy.on_tick(tick)
        assert signal is None

    @pytest.mark.asyncio
    async def test_buy_signal_on_crossover(self, strategy):
        # Feed ticks that should trigger crossover
        ticks = make_tick_series(prices=[...])
        for tick in ticks[:-1]:
            await strategy.on_tick(tick)
        signal = await strategy.on_tick(ticks[-1])
        assert signal is not None
        assert signal.side == "BUY"

    @pytest.mark.asyncio
    async def test_eod_squareoff(self, strategy):
        # Enter position
        await strategy.on_fill(Fill(side="BUY", qty=10))
        # Trigger EOD
        signals = await strategy.on_eod()
        assert len(signals) == 1
        assert signals[0].side == "SELL"
```

## Test Fixtures

Create reusable fixtures in `tests/conftest.py`:

```python
# tests/conftest.py
import pytest
from datetime import datetime

@pytest.fixture
def make_tick():
    def _make(symbol="RELIANCE", ltp=100.0, volume=1000):
        return Tick(
            symbol=symbol,
            ltp=ltp,
            volume=volume,
            timestamp=datetime.now()
        )
    return _make

@pytest.fixture
def make_order():
    def _make(symbol="RELIANCE", qty=10, side="BUY", **kwargs):
        return Order(
            symbol=symbol,
            qty=qty,
            side=side,
            order_type=kwargs.get("order_type", "MARKET"),
            price=kwargs.get("price"),
            status=kwargs.get("status", "PENDING")
        )
    return _make

@pytest.fixture
def sample_ohlcv_data():
    return [
        {"open": 100, "high": 105, "low": 98, "close": 103, "volume": 10000},
        {"open": 103, "high": 108, "low": 101, "close": 107, "volume": 12000},
        # ... more data
    ]
```

## Output Format

```markdown
# Generated Tests: {module_name}

## Test File: {test_file_path}

## Coverage Target
- Current: {current}%
- Target: {target}%

## Test Cases Generated

### {TestClassName}
1. `test_{name}` - {description}
2. `test_{name}` - {description}

## Fixtures Added
- `{fixture_name}` - {description}

## Run Command
```bash
pytest {test_file_path} -v
```

## Notes
- {any_special_considerations}
```

## Naming Conventions

| Layer | Test File | Test Class |
|-------|-----------|------------|
| Logic | `test_{module}.py` | `Test{ClassName}` |
| Adapter | `test_{module}_repo.py` | `Test{RepoName}Repository` |
| Command | `test_{endpoint}_api.py` | `Test{Endpoint}API` |
| Strategy | `test_{strategy_name}.py` | `Test{StrategyName}Strategy` |

## Anti-Patterns

- **DON'T** mock the Logic layer in Logic tests
- **DON'T** test implementation details, test behavior
- **DON'T** skip async testing with `@pytest.mark.asyncio`
- **DON'T** hardcode database URLs in tests
- **DON'T** leave test data in production tables
