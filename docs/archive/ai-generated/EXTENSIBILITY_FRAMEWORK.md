> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Extensibility Framework

## Overview

The Chetak Trading Platform uses **registry decorators** for extensibility, following the **Open/Closed Principle**: open for extension, closed for modification. This approach enables adding new capabilities without editing core system code.

**Key Design:**
- **QCLAW Architecture**: All extensions follow Quantitative Command-Logic-Adapter-Worker layering
- **Registry Pattern**: Decorators register new implementations at module import time
- **Type Safety**: All extension points use ABCs with strict type checking
- **No Plugin System**: No dynamic loading, hot reload, or plugin lifecycle. Extensions are standard Python modules imported at startup.

## Extension Points

The platform provides 7 primary extension points:

| Extension Point | Location | Use Case |
|----------------|----------|----------|
| **Strategy** | `packages/chetak-strategies/` | Trading algorithms |
| **Indicator** | `packages/chetak-strategies/src/chetak_strategies/indicators/` | Technical indicators |
| **Execution Adapter** | `services/backend/src/oms/execution/` | Broker order routing |
| **Advanced Order** | `services/backend/src/oms/advanced_orders.py` | Complex order types |
| **Notification Channel** | `services/worker/src/notifications/` | Alert delivery |
| **Feed Adapter** | `services/feed-processor/src/broker_adapters/` | Market data ingestion |
| **Risk Check** | `services/backend/src/oms/risk/` | Pre-trade validation |

---

## 1. Strategy Registration

**Purpose**: Add new trading algorithms.

**Location**: `packages/chetak-strategies/src/chetak_strategies/builtin/`

**Example**:
```python
from __future__ import annotations

from chetak_strategies import BaseStrategy, register_strategy
from chetak_strategies.base import Signal

@register_strategy("my_strategy")
class MyStrategy(BaseStrategy):
    """Custom trading strategy using RSI and volume."""

    def __init__(self, config: dict):
        super().__init__(config)
        self.rsi_period = config.get("rsi_period", 14)
        self.rsi_overbought = config.get("rsi_overbought", 70)
        self.rsi_oversold = config.get("rsi_oversold", 30)

    async def on_tick(self, tick) -> Signal | None:
        """Pure business logic. NO infrastructure imports allowed."""
        # Access indicator values from IndicatorEngine
        rsi = self.indicators.get("rsi", self.rsi_period)
        if rsi is None:
            return None

        if rsi < self.rsi_oversold:
            return Signal(action="BUY", quantity=1, reason="RSI oversold")
        elif rsi > self.rsi_overbought:
            return Signal(action="SELL", quantity=1, reason="RSI overbought")

        return None

    async def on_order_update(self, order_id: str, status: str) -> None:
        """Handle order status changes."""
        self.logger.info(f"Order {order_id} status: {status}")
```

**Registry Access**:
```python
from chetak_strategies import get_strategy, list_strategies

# Get strategy class
StrategyClass = get_strategy("my_strategy")

# List all registered strategies
all_strategies = list_strategies()  # Returns: ["my_strategy", "momentum", ...]
```

**Files**:
- Create: `packages/chetak-strategies/src/chetak_strategies/builtin/my_strategy.py`
- The `__init__.py` auto-imports all `.py` files in `builtin/` directory
- Tests: `packages/chetak-strategies/tests/test_my_strategy.py`

---

## 2. Indicator Registration

**Purpose**: Add technical indicators for use in strategies.

**Location**: `packages/chetak-strategies/src/chetak_strategies/indicators/builtin/`

**Example**:
```python
from __future__ import annotations

import numpy as np
from chetak_strategies.indicators.registry import BaseIndicator, register_indicator

@register_indicator("vwap")
class VWAPIndicator(BaseIndicator):
    """Volume-Weighted Average Price indicator."""

    def compute(self, prices: np.ndarray, volumes: np.ndarray, **params) -> np.ndarray:
        """
        Compute VWAP from price and volume arrays.

        Args:
            prices: Close prices
            volumes: Trade volumes
            **params: Additional parameters (unused for VWAP)

        Returns:
            VWAP values as numpy array
        """
        if len(prices) != len(volumes):
            raise ValueError("Price and volume arrays must have same length")

        cumulative_tp_volume = np.cumsum(prices * volumes)
        cumulative_volume = np.cumsum(volumes)

        # Avoid division by zero
        vwap = np.divide(
            cumulative_tp_volume,
            cumulative_volume,
            out=np.zeros_like(cumulative_tp_volume),
            where=cumulative_volume != 0
        )
        return vwap
```

**Registry Access**:
```python
from chetak_strategies.indicators import get_indicator, list_indicators

# Get indicator class
IndicatorClass = get_indicator("vwap")

# Compute indicator
indicator = IndicatorClass()
result = indicator.compute(prices=price_array, volumes=volume_array)

# List all registered indicators
all_indicators = list_indicators()  # Returns: ["vwap", "rsi", "ema", ...]
```

**Files**:
- Create: `packages/chetak-strategies/src/chetak_strategies/indicators/builtin/vwap.py`
- The `__init__.py` auto-imports all `.py` files in `builtin/` directory
- Tests: `packages/chetak-strategies/tests/indicators/test_vwap.py`

---

## 3. Execution Adapter Registration

**Purpose**: Add broker order routing adapters.

**Location**: `services/backend/src/oms/execution/adapters/`

**Example**:
```python
from __future__ import annotations

import logging
from typing import Any

from oms.execution.base import (
    BrokerExecutionBase,
    BrokerOrderAck,
    BrokerPosition,
    register_execution_adapter,
)
from oms.models import FillRecord, ManagedOrder

logger = logging.getLogger(__name__)

@register_execution_adapter("my_broker")
class MyBrokerExecution(BrokerExecutionBase):
    """Execution adapter for MyBroker API."""

    name = "my_broker"

    def __init__(self):
        self._session = None
        self._credentials = {}

    async def initialize(self, credentials: dict[str, str]) -> None:
        """Initialize broker connection with API credentials."""
        self._credentials = credentials
        # Initialize HTTP session, WebSocket, etc.
        logger.info("MyBroker adapter initialized")

    async def place_order(self, order: ManagedOrder) -> BrokerOrderAck:
        """Place order with broker and return acknowledgement."""
        # Translate ManagedOrder to broker API format
        broker_request = {
            "symbol": order.symbol,
            "quantity": order.quantity,
            "side": "BUY" if order.quantity > 0 else "SELL",
            "type": order.order_type,
            "price": order.price,
        }

        # Call broker API
        response = await self._call_broker_api("/orders", broker_request)

        return BrokerOrderAck(
            broker_order_id=response["order_id"],
            status="accepted" if response["status"] == "ok" else "rejected",
            message=response.get("message", ""),
            raw=response,
        )

    async def cancel_order(self, broker_order_id: str) -> bool:
        """Cancel existing order."""
        response = await self._call_broker_api(f"/orders/{broker_order_id}/cancel", {})
        return response.get("status") == "cancelled"

    async def get_order_status(self, broker_order_id: str) -> str:
        """Get current order status."""
        response = await self._call_broker_api(f"/orders/{broker_order_id}", {})
        return response["status"]  # 'open', 'partial', 'filled', 'cancelled', 'rejected'

    async def get_positions(self) -> list[BrokerPosition]:
        """Get all open positions."""
        response = await self._call_broker_api("/positions", {})
        return [
            BrokerPosition(
                symbol=pos["symbol"],
                quantity=pos["quantity"],
                avg_price=pos["avg_price"],
                pnl=pos.get("pnl", 0.0),
                broker_data=pos,
            )
            for pos in response.get("positions", [])
        ]

    async def get_fills(self, broker_order_id: str) -> list[FillRecord]:
        """Get fill records for specific order."""
        response = await self._call_broker_api(f"/orders/{broker_order_id}/fills", {})
        return [
            FillRecord(
                order_id=broker_order_id,
                fill_price=fill["price"],
                fill_qty=fill["quantity"],
                fill_time=fill["timestamp"],
                exchange=fill.get("exchange", "NSE"),
            )
            for fill in response.get("fills", [])
        ]

    async def shutdown(self) -> None:
        """Gracefully shutdown broker connection."""
        if self._session:
            await self._session.close()
        logger.info("MyBroker adapter shut down")

    async def _call_broker_api(self, endpoint: str, data: dict[str, Any]) -> dict:
        """Internal helper to call broker REST API."""
        # Implementation details...
        return {}
```

**Registry Access**:
```python
from oms.execution.base import get_execution_adapter

# Get adapter class
AdapterClass = get_execution_adapter("my_broker")

# Instantiate and use
adapter = AdapterClass()
await adapter.initialize(credentials={"api_key": "...", "secret": "..."})
ack = await adapter.place_order(order)
```

**Files**:
- Create: `services/backend/src/oms/execution/adapters/my_broker_adapter.py`
- Import in: `services/backend/src/oms/execution/adapters/__init__.py` (add `from . import my_broker_adapter`)
- Tests: `services/backend/tests/unit/oms/execution/test_my_broker_adapter.py`

---

## 4. Advanced Order Type Registration

**Purpose**: Add complex multi-leg order types (bracket, cover, iceberg, etc.).

**Location**: `services/backend/src/oms/advanced_orders.py`

**Example**:
```python
from __future__ import annotations

from oms.advanced_orders import (
    AdvancedOrderHandlerBase,
    AdvancedOrderRequest,
    AdvancedOrderState,
    register_advanced_order_handler,
)

@register_advanced_order_handler("my_order_type")
class MyOrderTypeHandler(AdvancedOrderHandlerBase):
    """Custom advanced order type handler."""

    async def submit(self, request: AdvancedOrderRequest) -> AdvancedOrderState:
        """Submit the advanced order and return initial state."""
        # Decompose into individual legs
        main_order = self._create_leg(
            symbol=request.symbol,
            quantity=request.quantity,
            price=request.price,
        )

        state = AdvancedOrderState(
            order_id=request.order_id,
            order_type="my_order_type",
            legs=[main_order],
            status="submitted",
        )

        # Submit main order via OMS
        await self._oms.place_order(main_order)

        return state

    async def on_fill(self, state: AdvancedOrderState, leg_id: str) -> AdvancedOrderState:
        """Handle fill event for a leg."""
        # Update state based on which leg filled
        # Potentially submit dependent legs
        return state

    async def cancel(self, state: AdvancedOrderState) -> AdvancedOrderState:
        """Cancel all active legs."""
        for leg in state.legs:
            if leg.status in ["submitted", "open"]:
                await self._oms.cancel_order(leg.order_id)

        state.status = "cancelled"
        return state
```

**Registry Access**:
```python
from oms.advanced_orders import ADVANCED_ORDER_REGISTRY

# Get handler class
HandlerClass = ADVANCED_ORDER_REGISTRY["my_order_type"]

# Instantiate and use
handler = HandlerClass(oms=oms_gateway)
state = await handler.submit(request)
```

**Files**:
- Edit: `services/backend/src/oms/advanced_orders.py` (add new class at bottom)
- Tests: `services/backend/tests/unit/oms/test_my_order_type.py`

---

## 5. Notification Channel Registration

**Purpose**: Add new alert delivery channels (WhatsApp, Slack, SMS, etc.).

**Location**: `services/worker/src/notifications/channels/`

**Example**:
```python
from __future__ import annotations

import logging
from typing import Any

from notifications.registry import NotificationChannel, register_channel

logger = logging.getLogger(__name__)

@register_channel("whatsapp")
class WhatsAppChannel(NotificationChannel):
    """WhatsApp notification channel via Twilio API."""

    name = "whatsapp"

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self._twilio_account = self.config.get("twilio_account_sid")
        self._twilio_token = self.config.get("twilio_auth_token")
        self._from_number = self.config.get("from_number")

    async def send(
        self,
        message: str,
        recipients: list[str],
        **kwargs: Any,
    ) -> bool:
        """
        Send WhatsApp message to recipients.

        Args:
            message: Message text
            recipients: List of phone numbers in E.164 format
            **kwargs: Additional parameters (e.g., media_url)

        Returns:
            True if all messages sent successfully
        """
        from twilio.rest import Client

        client = Client(self._twilio_account, self._twilio_token)
        success_count = 0

        for recipient in recipients:
            try:
                msg = client.messages.create(
                    from_=f"whatsapp:{self._from_number}",
                    to=f"whatsapp:{recipient}",
                    body=message,
                )
                logger.info(f"WhatsApp sent to {recipient}, SID: {msg.sid}")
                success_count += 1
            except Exception as e:
                logger.error(f"WhatsApp send failed to {recipient}: {e}")

        return success_count == len(recipients)

    async def validate_config(self) -> bool:
        """Validate channel configuration."""
        required = ["twilio_account_sid", "twilio_auth_token", "from_number"]
        return all(self.config.get(key) for key in required)
```

**Registry Access**:
```python
from notifications.registry import get_channel

# Get channel class
ChannelClass = get_channel("whatsapp")

# Instantiate and use
channel = ChannelClass(config={"twilio_account_sid": "...", ...})
success = await channel.send("Alert!", ["+1234567890"])
```

**Files**:
- Create: `services/worker/src/notifications/channels/whatsapp_channel.py`
- Import in: `services/worker/src/notifications/channels/__init__.py` (add `from . import whatsapp_channel`)
- Tests: `services/worker/tests/notifications/test_whatsapp_channel.py`

---

## 6. Feed Adapter Registration

**Purpose**: Add market data feed from new broker or data provider.

**Location**: `services/feed-processor/src/broker_adapters/`

**Example**:
```python
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from broker_adapters.base import BrokerAdapterBase, NormalizedTick

logger = logging.getLogger(__name__)

class MyBrokerFeedAdapter(BrokerAdapterBase):
    """Market data adapter for MyBroker WebSocket feed."""

    def __init__(self, config: dict):
        super().__init__(config)
        self._ws = None
        self._subscribed_symbols = set()

    async def connect(self) -> None:
        """Establish WebSocket connection to broker feed."""
        api_key = self.config["api_key"]
        # Connect to broker WebSocket
        logger.info("MyBroker feed adapter connected")

    async def disconnect(self) -> None:
        """Close WebSocket connection."""
        if self._ws:
            await self._ws.close()
        logger.info("MyBroker feed adapter disconnected")

    async def subscribe(self, symbols: list[str]) -> None:
        """Subscribe to market data for symbols."""
        for symbol in symbols:
            # Send subscription message to broker
            self._subscribed_symbols.add(symbol)
        logger.info(f"Subscribed to {len(symbols)} symbols")

    async def unsubscribe(self, symbols: list[str]) -> None:
        """Unsubscribe from symbols."""
        for symbol in symbols:
            # Send unsubscribe message
            self._subscribed_symbols.discard(symbol)

    async def on_tick(self, raw_data: dict) -> NormalizedTick:
        """
        Transform broker-specific tick to normalized format.

        Args:
            raw_data: Raw tick data from broker WebSocket

        Returns:
            Normalized tick for internal processing
        """
        return NormalizedTick(
            symbol=raw_data["sym"],
            ltp=float(raw_data["ltp"]),
            volume=int(raw_data["vol"]),
            timestamp=datetime.fromisoformat(raw_data["ts"]),
            bid=float(raw_data.get("bid", 0.0)),
            ask=float(raw_data.get("ask", 0.0)),
            oi=int(raw_data.get("oi", 0)),
            exchange=raw_data.get("exch", "NSE"),
        )

    async def run(self) -> None:
        """Main event loop to receive and process ticks."""
        while True:
            raw_tick = await self._receive_tick()
            normalized = await self.on_tick(raw_tick)
            await self.publish_tick(normalized)

    async def _receive_tick(self) -> dict:
        """Receive raw tick from WebSocket."""
        # WebSocket receive logic
        return {}
```

**Usage**:
```python
# Feed adapters are instantiated by connection_manager.py
from broker_adapters.my_broker_adapter import MyBrokerFeedAdapter

adapter = MyBrokerFeedAdapter(config={"api_key": "..."})
await adapter.connect()
await adapter.subscribe(["NIFTY", "BANKNIFTY"])
await adapter.run()  # Runs in background asyncio task
```

**Files**:
- Create: `services/feed-processor/src/broker_adapters/my_broker_adapter.py`
- Import in: `services/feed-processor/src/broker_adapters/__init__.py`
- Config: Add broker settings to `services/feed-processor/config/brokers.yml`
- Tests: `services/feed-processor/tests/test_my_broker_adapter.py`

---

## 7. Risk Check Registration

**Purpose**: Add custom pre-trade risk validation rules.

**Location**: `services/backend/src/oms/risk/`

**Example**:
```python
from __future__ import annotations

import logging
from oms.risk.base import RiskCheck, RiskResult, RiskContext

logger = logging.getLogger(__name__)

class MaxDrawdownCheck(RiskCheck):
    """Reject orders if portfolio drawdown exceeds threshold."""

    def __init__(self, max_drawdown_pct: float = 5.0):
        self.max_drawdown_pct = max_drawdown_pct

    async def check(self, order, context: RiskContext) -> RiskResult:
        """
        Validate order against drawdown limit.

        Args:
            order: Order to validate
            context: Risk context with portfolio, positions, etc.

        Returns:
            RiskResult indicating pass/fail
        """
        current_drawdown = context.portfolio.current_drawdown_pct

        if current_drawdown > self.max_drawdown_pct:
            return RiskResult(
                passed=False,
                reason=f"Drawdown {current_drawdown:.2f}% exceeds limit {self.max_drawdown_pct:.2f}%",
                severity="critical",
            )

        return RiskResult(passed=True)
```

**Usage**:
```python
# Risk checks are added to RiskPipeline manually
from oms.risk.pipeline import RiskPipeline

pipeline = RiskPipeline()
pipeline.add_check(MaxDrawdownCheck(max_drawdown_pct=5.0))
pipeline.add_check(PositionLimitCheck())
pipeline.add_check(MarginCheck())

# Validate order
result = await pipeline.validate(order, context)
if not result.passed:
    logger.error(f"Risk check failed: {result.reason}")
```

**Files**:
- Create: `services/backend/src/oms/risk/max_drawdown_check.py`
- Add to pipeline in: `services/backend/src/oms/risk/pipeline.py`
- Tests: `services/backend/tests/unit/oms/risk/test_max_drawdown_check.py`

---

## QCLAW Architecture Compliance

All extensions MUST follow QCLAW layering:

| Layer | Allowed Imports | Prohibited Imports |
|-------|----------------|-------------------|
| **Command** | Logic, Pydantic models | asyncpg, redis, aiokafka |
| **Logic** | Pure Python, numpy, pandas | asyncpg, redis, aiokafka, httpx, grpc |
| **Adapter** | Logic, infrastructure libs | Business logic from other adapters |
| **Worker** | Logic, Adapters | Direct DB/Redis without adapter |

**Example Violation**:
```python
# WRONG: Logic layer importing Redis
from redis.asyncio import Redis  # PROHIBITED in Logic layer

class MyStrategy(BaseStrategy):
    async def on_tick(self, tick):
        redis_client = Redis()  # VIOLATION
        await redis_client.set("key", "value")
```

**Correct Pattern**:
```python
# CORRECT: Adapter layer handles Redis
class MyStrategyAdapter:
    def __init__(self, redis_client: Redis):
        self._redis = redis_client

    async def save_state(self, state: dict):
        await self._redis.set("strategy_state", json.dumps(state))

# Logic layer stays pure
class MyStrategy(BaseStrategy):
    async def on_tick(self, tick):
        # Pure business logic, no infrastructure
        return Signal(action="BUY", quantity=1)
```

---

## Testing Extensions

### Unit Tests (Logic Layer)

Test pure business logic without infrastructure:

```python
import pytest
from my_strategy import MyStrategy

def test_strategy_generates_buy_signal():
    strategy = MyStrategy(config={"rsi_period": 14})

    # Mock tick data
    tick = {"symbol": "NIFTY", "ltp": 19500}

    # Test logic
    signal = await strategy.on_tick(tick)

    assert signal.action == "BUY"
    assert signal.quantity == 1
```

### Integration Tests (Adapter Layer)

Test with real infrastructure (use Docker test containers):

```python
import pytest
from testcontainers.redis import RedisContainer

@pytest.fixture
async def redis_client():
    with RedisContainer() as redis:
        client = Redis(host=redis.get_container_host_ip(), port=redis.get_exposed_port(6379))
        yield client
        await client.close()

async def test_execution_adapter_places_order(redis_client):
    adapter = MyBrokerExecution()
    await adapter.initialize(credentials={"api_key": "test"})

    order = ManagedOrder(symbol="NIFTY", quantity=1, price=19500)
    ack = await adapter.place_order(order)

    assert ack.status == "accepted"
    assert ack.broker_order_id is not None
```

### Contract Tests

Ensure extensions conform to ABCs:

```python
import pytest
from oms.execution.base import BrokerExecutionBase

def test_adapter_implements_interface():
    """Verify MyBrokerExecution implements all required methods."""
    required_methods = [
        "initialize",
        "place_order",
        "cancel_order",
        "get_order_status",
        "get_positions",
        "get_fills",
    ]

    for method_name in required_methods:
        assert hasattr(MyBrokerExecution, method_name)
        assert callable(getattr(MyBrokerExecution, method_name))
```

---

## Common Patterns

### Extension File Structure

```
services/backend/src/oms/execution/adapters/
├── __init__.py          # Import all adapter modules
├── base.py              # ABC + registry (don't edit)
├── fyers_adapter.py     # Built-in adapter
├── zerodha_adapter.py   # Built-in adapter
└── my_broker_adapter.py # Your extension
```

### Registration Anti-Patterns

**DON'T** manually edit registry dictionaries:
```python
# WRONG
from oms.execution.base import EXECUTION_REGISTRY
EXECUTION_REGISTRY["my_broker"] = MyBrokerExecution  # Manual registration
```

**DO** use decorators:
```python
# CORRECT
@register_execution_adapter("my_broker")
class MyBrokerExecution(BrokerExecutionBase):
    ...
```

### Configuration

Extensions should accept configuration via `__init__`:

```python
class MyStrategy(BaseStrategy):
    def __init__(self, config: dict):
        super().__init__(config)
        self.param1 = config.get("param1", default_value)
        self.param2 = config.get("param2", default_value)
```

Pass configuration when instantiating:

```python
config = {"param1": 100, "param2": "value"}
strategy = MyStrategy(config)
```

---

## Documentation Requirements

When adding an extension, update:

1. **This file** (`EXTENSIBILITY_FRAMEWORK.md`) - Add example if introducing new extension point
2. **CHANGELOG.md** - Document new capability
3. **Service README** - Update list of available strategies/adapters/channels
4. **Test coverage** - Minimum 80% for new extensions

---

## Contributing

See [CONTRIBUTING.md](../CONTRIBUTING.md) for:
- Code style guidelines (ruff, mypy, type hints)
- Pull request process
- Review criteria
- Deployment workflow

---

## Summary

| Extension Point | Decorator | Base Class | Registry |
|----------------|-----------|------------|----------|
| Strategy | `@register_strategy("name")` | `BaseStrategy` | `STRATEGY_REGISTRY` |
| Indicator | `@register_indicator("name")` | `BaseIndicator` | `INDICATOR_REGISTRY` |
| Execution Adapter | `@register_execution_adapter("name")` | `BrokerExecutionBase` | `EXECUTION_REGISTRY` |
| Advanced Order | `@register_advanced_order_handler("type")` | `AdvancedOrderHandlerBase` | `ADVANCED_ORDER_REGISTRY` |
| Notification Channel | `@register_channel("name")` | `NotificationChannel` | `CHANNEL_REGISTRY` |
| Feed Adapter | (Direct subclass) | `BrokerAdapterBase` | (Manual instantiation) |
| Risk Check | (Direct subclass) | `RiskCheck` | (Manual addition to pipeline) |

**Result**: Add new capabilities by writing a single class file. No core system edits required.
