> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Broker Integration Guide

## Overview

Chetak's broker integration is split into two distinct concerns:

1. **Feed Adapters** (Pod 4: feed-processor) - Real-time market data ingestion
2. **Execution Adapters** (Pod 5: backend/OMS) - Order placement and management

This separation allows independent scaling, failover, and optimization of data ingestion vs order execution.

## Supported Brokers

Currently integrated (4 brokers):
- **Fyers** (v3 API) - OAuth2 flow
- **Zerodha** (KiteConnect) - Request token flow
- **Upstox** (v2 SDK) - OAuth2 flow
- **Shoonya/Finvasia** (NorenApi) - Session-based with TOTP

Planned: Dhan, Groww, ICICI Direct, Nuvama, Angel One, Alice Blue, FlatTrade, IIFL, Rmoney

---

## 1. Feed Adapters (Tick Data Ingestion)

**Location**: `services/feed-processor/src/broker_adapters/`

Feed adapters connect to broker WebSocket APIs, normalize tick data, and push it into a unified queue for consumption by the strategy engine.

### Architecture

```
Broker SDK (Thread)      →  Thread-to-Async Bridge  →  Unified Tick Queue  →  Strategy Engine
   ├─ fyers_adapter.py
   ├─ zerodha_adapter.py
   ├─ upstox_adapter.py
   └─ shoonya_adapter.py
```

### BrokerAdapterBase ABC

All feed adapters implement `BrokerAdapterBase`:

```python
from broker_adapters.base import BrokerAdapterBase, NormalizedTick

class BrokerAdapterBase(ABC):
    """Interface for broker WebSocket adapters."""

    @abstractmethod
    def connect(self, credentials: dict) -> None:
        """Start the broker WebSocket connection (runs in SDK thread)."""

    @abstractmethod
    def subscribe(self, symbols: list[str]) -> None:
        """Subscribe to symbols on an already-connected WebSocket."""

    @abstractmethod
    def disconnect(self) -> None:
        """Gracefully disconnect the broker WebSocket."""

    @abstractmethod
    def normalize(self, raw: dict) -> NormalizedTick:
        """Translate broker-specific tick payload to NormalizedTick."""

    def get_health(self) -> BrokerHealth:
        """Return health metrics for monitoring."""
```

### Key Features

- **Thread-Safe Bridge**: Broker SDKs run in OS threads (synchronous), ticks are safely pushed to asyncio via `call_soon_threadsafe`
- **Auto-Reconnection**: Exponential backoff (1s → 60s) with configurable max attempts (default: 20)
- **Health Monitoring**: Per-broker metrics (ticks received, errors, last tick timestamp)
- **Backpressure Handling**: Dropped ticks tracked when queue is full

### BrokerConnectionManager

**Location**: `services/feed-processor/src/broker_adapters/connection_manager.py`

Orchestrates all broker adapters:

```python
from broker_adapters.connection_manager import BrokerConnectionManager

mgr = BrokerConnectionManager(config, loop)
await mgr.start()  # Connects all enabled brokers
await mgr.subscribe(["NSE:RELIANCE-EQ", "NSE:INFY-EQ"])
tick = await mgr.get_tick()  # Blocks until next tick from any broker
await mgr.stop()  # Graceful shutdown
```

Features:
- Single unified tick queue for all brokers
- Round-robin symbol distribution (or custom routing)
- Per-broker health tracking
- Environment-based enablement (`FEED_FYERS_ENABLED`, `FEED_ZERODHA_ENABLED`, etc.)

### Configuration

Environment variables (feed-processor):

```bash
# Fyers
FEED_FYERS_ENABLED=true
FYERS_CLIENT_ID=your_client_id
FYERS_ACCESS_TOKEN=your_token

# Zerodha
FEED_ZERODHA_ENABLED=true
ZERODHA_API_KEY=your_api_key
ZERODHA_ACCESS_TOKEN=your_token

# Upstox
FEED_UPSTOX_ENABLED=true
UPSTOX_ACCESS_TOKEN=your_token

# Shoonya
FEED_SHOONYA_ENABLED=true
SHOONYA_USER_ID=your_user_id
SHOONYA_PASSWORD=your_password
SHOONYA_TOTP_SECRET=your_totp_secret
```

---

## 2. Execution Adapters (Order Placement)

**Location**: `services/backend/src/oms/execution/`

Execution adapters translate internal `ManagedOrder` objects into broker-specific API calls and return standardized acknowledgements.

### BrokerExecutionBase ABC

```python
from oms.execution.base import BrokerExecutionBase, BrokerOrderAck, register_execution_adapter

@register_execution_adapter("my_broker")
class MyBrokerExecution(BrokerExecutionBase):
    """Execution adapter for MyBroker."""

    async def initialize(self, credentials: dict[str, str]) -> None:
        """Initialize broker API connection."""

    async def place_order(self, order: ManagedOrder) -> BrokerOrderAck:
        """Place an order and return acknowledgement."""

    async def cancel_order(self, broker_order_id: str) -> bool:
        """Cancel an existing order."""

    async def get_order_status(self, broker_order_id: str) -> str:
        """Get order status: 'open', 'partial', 'filled', 'cancelled', 'rejected'."""

    async def get_positions(self) -> list[BrokerPosition]:
        """Get all open positions from broker."""

    async def get_fills(self, broker_order_id: str) -> list[FillRecord]:
        """Get fill records for a specific order."""

    async def shutdown(self) -> None:
        """Graceful shutdown (optional override)."""
```

### Registry Pattern

Execution adapters register themselves using the decorator:

```python
from oms.execution.base import register_execution_adapter

@register_execution_adapter("fyers")
class FyersExecution(BrokerExecutionBase):
    name = "fyers"
    # ... implementation
```

Access via:
```python
from oms.execution.base import get_execution_adapter, EXECUTION_REGISTRY

adapter_class = get_execution_adapter("fyers")
adapter = adapter_class()
await adapter.initialize(credentials)
```

---

## 3. Broker Selection (Smart Order Routing)

**Location**: `services/backend/src/orchestrator/broker_selector.py`

The `BrokerSelector` intelligently routes orders to the optimal broker based on:

- **Latency** (25%): p50/p99 response times
- **Fill Rate** (20%): Percentage of orders fully filled
- **Slippage** (20%): Average slippage in basis points
- **Error Rate** (20%): Rejection/failure percentage
- **Cost** (10%): Per-broker fee multiplier
- **Margin** (5%): Available margin for the order

### Usage

```python
from orchestrator.broker_selector import BrokerSelector

selector = BrokerSelector()
selector.register("fyers")
selector.register("zerodha")

# Record outcomes (updates EMA metrics)
selector.record_fill("fyers", latency_ms=45, slippage_bps=3.2)
selector.record_error("zerodha", reason="timeout")

# Select best broker
broker = selector.select(
    strategy_id="strategy_123",
    symbol="NSE:RELIANCE-EQ",
    required_margin=50000.0,
)

# Fallback if primary fails
fallback = selector.select_fallback(
    failed_broker="fyers",
    strategy_id="strategy_123",
    symbol="NSE:RELIANCE-EQ",
)
```

### Features

- **Strategy Preferences**: Per-strategy broker preferences
- **Instrument Affinity**: Route F&O to specific brokers, equity to others
- **Cooldown Periods**: Auto-cooldown after consecutive errors (30s → 1m → 2m → 5m)
- **Fallback Routing**: Automatically select next-best broker on failure
- **Real-time Scoring**: Composite score (0-100) recomputed after each order

### Monitoring

```python
scores = selector.get_scores()
# Returns list[BrokerScore] with per-dimension breakdown
# for dashboards and monitoring
```

---

## 4. Credential Management

**Location**: `services/backend/src/core/broker_auth.py`

Chetak provides OAuth/token management for all supported brokers:

### BrokerAuthFlow ABC

Each broker implements a specific auth flow:

```python
from core.broker_auth import get_auth_flow

# Get auth flow for a broker
flow = get_auth_flow("fyers")  # or "zerodha", "upstox", "shoonya"

# Generate authorization URL
auth_url = flow.get_auth_url(credentials, redirect_uri)

# Exchange code for access token
token_set = await flow.exchange_code(code, credentials, redirect_uri)

# Validate token
is_valid = await flow.validate_token(token_set, credentials)

# Refresh token (if supported)
new_token = await flow.refresh_token(token_set, credentials)
```

### Credential Storage

Credentials are stored in the `broker_credentials` table (TimescaleDB) with AES-256-GCM encryption:

```sql
CREATE TABLE IF NOT EXISTS broker_credentials (
    id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    broker VARCHAR(50) NOT NULL,
    credentials JSONB NOT NULL,  -- encrypted
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);
```

**Important**: Never commit plaintext credentials. Use environment variables for development.

---

## 5. Testing

### Unit Tests (Mock Repositories)

**Location**: `services/backend/tests/mock_repos.py`

Use mock repositories for unit testing without real broker connections:

```python
from tests.mock_repos import MockOrderRepository, MockBrokerCredentialRepository

# In tests
order_repo = MockOrderRepository()
await order_repo.save(order)
```

### Integration Tests (Broker Selector)

**Location**: `services/backend/tests/test_broker_selector.py` (16 tests)

Tests cover:
- Broker registration
- Score computation
- Strategy preferences
- Instrument affinity
- Cooldown logic
- Fallback routing
- Margin filtering

### Paper Trading (Simulation Service)

**Location**: `services/simulation/` (Pod 8)

For end-to-end testing without real money:

```python
# Use simulation service instead of real broker adapters
# Provides realistic fills with configurable slippage/latency
```

---

## 6. Adding a New Broker

### Step 1: Implement Feed Adapter

Create `services/feed-processor/src/broker_adapters/newbroker_adapter.py`:

```python
from .base import BrokerAdapterBase, NormalizedTick

class NewBrokerAdapter(BrokerAdapterBase):
    broker_name = "newbroker"

    def connect(self, credentials: dict) -> None:
        # Initialize SDK WebSocket in thread
        pass

    def subscribe(self, symbols: list[str]) -> None:
        # Subscribe to symbols
        pass

    def disconnect(self) -> None:
        # Clean shutdown
        pass

    def normalize(self, raw: dict) -> NormalizedTick:
        # Convert broker format to NormalizedTick
        return NormalizedTick(
            symbol=raw["symbol"],
            ltp=raw["price"],
            volume=raw["volume"],
            timestamp_ms=raw["timestamp"],
        )
```

Update `connection_manager.py` to include the new adapter in `_create_adapter()` method.

### Step 2: Implement Execution Adapter

Create `services/backend/src/oms/execution/newbroker_execution.py`:

```python
from .base import BrokerExecutionBase, BrokerOrderAck, register_execution_adapter

@register_execution_adapter("newbroker")
class NewBrokerExecution(BrokerExecutionBase):
    name = "newbroker"

    async def initialize(self, credentials: dict[str, str]) -> None:
        # Initialize broker API client
        pass

    async def place_order(self, order: ManagedOrder) -> BrokerOrderAck:
        # Place order via broker API
        response = await self.client.place_order(...)
        return BrokerOrderAck(
            broker_order_id=response["order_id"],
            status="accepted",
        )

    async def cancel_order(self, broker_order_id: str) -> bool:
        # Cancel order
        pass

    async def get_order_status(self, broker_order_id: str) -> str:
        # Get order status
        pass

    async def get_positions(self) -> list[BrokerPosition]:
        # Get positions
        pass

    async def get_fills(self, broker_order_id: str) -> list[FillRecord]:
        # Get fills
        pass
```

The `@register_execution_adapter` decorator automatically adds the adapter to `EXECUTION_REGISTRY`.

### Step 3: Implement Auth Flow

Create auth flow in `services/backend/src/core/broker_auth.py`:

```python
class NewBrokerAuthFlow(BrokerAuthFlow):
    name = "newbroker"

    def get_auth_url(self, credentials: dict[str, str], redirect_uri: str) -> str:
        # Generate OAuth URL
        pass

    async def exchange_code(
        self, code: str, credentials: dict[str, str], redirect_uri: str,
    ) -> BrokerTokenSet:
        # Exchange code for token
        pass

# Register in BROKER_AUTH_REGISTRY
BROKER_AUTH_REGISTRY["newbroker"] = NewBrokerAuthFlow()
```

### Step 4: Add Configuration

Add environment variables to `.env.example`:

```bash
# NewBroker
FEED_NEWBROKER_ENABLED=false
NEWBROKER_API_KEY=
NEWBROKER_API_SECRET=
NEWBROKER_ACCESS_TOKEN=
```

### Step 5: Register with BrokerSelector

In orchestrator startup (or deployment):

```python
broker_selector.register("newbroker")
broker_selector.update_score(
    broker="newbroker",
    latency_ms=100.0,
    error_rate=0.0,
    cost_factor=1.0,
)
```

### Step 6: Write Tests

Create tests:
- `services/feed-processor/tests/test_newbroker_adapter.py`
- `services/backend/tests/integration/test_newbroker_execution.py`

---

## 7. Best Practices

### Feed Adapters

1. **Thread Safety**: Always use `call_soon_threadsafe` when bridging from SDK thread to asyncio
2. **Error Handling**: Catch all exceptions in `normalize()` to prevent tick loss
3. **Health Metrics**: Update `_ticks_received`, `_errors`, `_last_tick_at` for monitoring
4. **Reconnection**: Store credentials via `store_credentials()` for auto-reconnect

### Execution Adapters

1. **Idempotency**: Handle duplicate order placement gracefully
2. **Timeout Handling**: Use `httpx.AsyncClient(timeout=...)` for all API calls
3. **Error Normalization**: Map broker-specific error codes to standard statuses
4. **Logging**: Log all order lifecycle events for audit trail

### Credentials

1. **Never Hardcode**: Use environment variables or encrypted DB storage
2. **Rotate Tokens**: Implement token refresh where supported by broker
3. **Audit Access**: Log all credential access attempts
4. **Least Privilege**: Request minimum required API scopes

### Performance

1. **Connection Pooling**: Reuse HTTP clients (don't create per-request)
2. **Rate Limiting**: Respect broker rate limits (use token bucket or leaky bucket)
3. **Batch Operations**: Use bulk APIs where available (e.g., batch order status)
4. **Metrics**: Emit Prometheus metrics for latency, errors, throughput

---

## 8. Troubleshooting

### Feed Adapter Not Receiving Ticks

1. Check `BrokerConnectionManager.get_health()` for connection state
2. Verify credentials are valid (use auth flow to refresh)
3. Check Prometheus metrics: `TICKS_RECEIVED`, `BROKER_CONNECTED`, `BROKER_ERRORS`
4. Review logs for reconnection attempts

### Execution Adapter Errors

1. Validate token using `BrokerAuthFlow.validate_token()`
2. Check broker selector scores: `selector.get_scores()`
3. Verify broker is not in cooldown period
4. Review `OMSGateway` logs for rejection reasons

### Broker Selection Issues

1. Ensure brokers are registered: `selector.brokers`
2. Check required margin vs available margin
3. Verify no strategy preference override
4. Review scoring weights (`ScoringWeights`)

---

## 9. Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Broker Integration                           │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌────────────────────────┐        ┌────────────────────────────┐ │
│  │   Feed Adapters (Pod 4) │        │ Execution Adapters (Pod 5) │ │
│  │  feed-processor/        │        │ backend/src/oms/execution/ │ │
│  ├────────────────────────┤        ├────────────────────────────┤ │
│  │ BrokerAdapterBase (ABC)│        │ BrokerExecutionBase (ABC) │ │
│  │  ├─ connect()          │        │  ├─ initialize()          │ │
│  │  ├─ subscribe()        │        │  ├─ place_order()         │ │
│  │  ├─ normalize()        │        │  ├─ cancel_order()        │ │
│  │  └─ disconnect()       │        │  ├─ get_order_status()    │ │
│  │                        │        │  ├─ get_positions()       │ │
│  │ Implementations:       │        │  └─ get_fills()           │ │
│  │  ├─ fyers_adapter.py   │        │                            │ │
│  │  ├─ zerodha_adapter.py │        │ Implementations:           │ │
│  │  ├─ upstox_adapter.py  │        │  ├─ fyers_execution.py    │ │
│  │  └─ shoonya_adapter.py │        │  ├─ zerodha_execution.py  │ │
│  │                        │        │  ├─ upstox_execution.py   │ │
│  └────────────────────────┘        │  └─ shoonya_execution.py  │ │
│            │                        └────────────────────────────┘ │
│            │                                    │                  │
│            v                                    v                  │
│  ┌────────────────────────┐        ┌────────────────────────────┐ │
│  │ BrokerConnectionManager│        │    BrokerSelector          │ │
│  │  - Unified tick queue  │        │  - Smart order routing     │ │
│  │  - Health tracking     │        │  - Multi-factor scoring    │ │
│  │  - Auto-reconnect      │        │  - Fallback handling       │ │
│  └────────────────────────┘        └────────────────────────────┘ │
│            │                                    │                  │
│            v                                    v                  │
│  ┌────────────────────────┐        ┌────────────────────────────┐ │
│  │   Strategy Engine      │        │      OMSGateway            │ │
│  │   (consumes ticks)     │        │   (places orders)          │ │
│  └────────────────────────┘        └────────────────────────────┘ │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐  │
│  │              Credential Management (Pod 5)                   │  │
│  │              backend/src/core/broker_auth.py                 │  │
│  ├─────────────────────────────────────────────────────────────┤  │
│  │ BrokerAuthFlow (ABC)                                         │  │
│  │  ├─ get_auth_url()     → OAuth URL                           │  │
│  │  ├─ exchange_code()    → Access Token                        │  │
│  │  ├─ validate_token()   → Token Validity                      │  │
│  │  └─ refresh_token()    → Refreshed Token                     │  │
│  │                                                               │  │
│  │ Storage: broker_credentials table (AES-256-GCM encrypted)    │  │
│  └─────────────────────────────────────────────────────────────┘  │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## See Also

- **CLAW Architecture**: `.cursor/rules/claw-architecture.mdc`
- **Strategy Orchestrator**: `docs/design/STRATEGY_ORCHESTRATOR_ARCHITECTURE.md`
- **OMS Design**: `docs/design/OMS_ARCHITECTURE.md`
- **Testing Guide**: `docs/TESTING_GUIDE.md`
- **Configuration**: `docs/CONFIGURATION.md`
