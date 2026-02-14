# Broker Integration Guide

## Overview

Unified broker abstraction layer supporting 12+ Indian brokers with easy integration and version management.

## Supported Brokers

- **Zerodha** (KiteConnect) ✅
- **Fyers** (Fyers API v3) ✅
- **Shoonya/Finvasia** (NorenApi) ✅
- **Upstox** (Upstox SDK) ✅
- Dhan, Groww, ICICI Direct, Nuvama, Angel One, Alice Blue, FlatTrade, IIFL, Rmoney (planned)

## Architecture

### BaseBroker Interface

All brokers implement the `BaseBroker` interface:

```python
from app.brokers.base import BaseBroker

class MyBroker(BaseBroker):
    async def login(self) -> bool:
        # Broker-specific login logic
        pass
    
    async def place_order(self, order: Order) -> OrderResponse:
        # Broker-specific order placement
        pass
    
    # ... other required methods
```

### Broker Factory

Use `BrokerFactory` to create broker instances:

```python
from app.brokers.factory import broker_factory

broker = broker_factory.create_broker("zerodha")
await broker.login()
```

## Implementation Steps

### 1. Create Broker Class

```python
# backend/app/brokers/my_broker.py
from app.brokers.base import BaseBroker

class MyBroker(BaseBroker):
    def __init__(self, config: dict):
        super().__init__(config)
        # Initialize broker-specific client
    
    async def login(self) -> bool:
        # Implement login logic
        return True
    
    async def place_order(self, order: Order) -> OrderResponse:
        # Implement order placement
        pass
```

### 2. Register Broker

```python
# backend/app/brokers/factory.py
from app.brokers.my_broker import MyBroker

BROKER_REGISTRY = {
    "my_broker": MyBroker,
    # ... other brokers
}
```

### 3. Add Configuration

```yaml
# backend/config/config.yaml
brokers:
  my_broker:
    enabled: true
    api_key: "your_key"
    api_secret: "your_secret"
```

## Version Management

Broker APIs can be versioned:

```python
from app.brokers.version_manager import BrokerVersionManager

manager = BrokerVersionManager()
broker = manager.get_broker("zerodha", version="v2.0")
```

## Testing

Use `MockBroker` for testing:

```python
from app.brokers.mock_broker import MockBroker

broker = MockBroker()
quote = await broker.get_quote("NSE:RELIANCE")
```

## Best Practices

1. **Error Handling**: Proper exception handling
2. **Retry Logic**: Use retry decorator for API calls
3. **Rate Limiting**: Respect broker rate limits
4. **Connection Pooling**: Reuse connections
5. **Logging**: Comprehensive logging

## Common Patterns

### Order Normalization

Convert broker-specific order format to standard format:

```python
def normalize_order(self, broker_order: dict) -> Order:
    return Order(
        instrument=broker_order["symbol"],
        side=OrderSide(broker_order["transaction_type"]),
        quantity=broker_order["quantity"],
        # ...
    )
```

### Quote Normalization

Convert broker quote to standard `Quote` format:

```python
def normalize_quote(self, broker_quote: dict) -> Quote:
    return Quote(
        instrument=broker_quote["symbol"],
        last_price=broker_quote["ltp"],
        # ...
    )
```

---

See `backend/app/brokers/` for implementation examples.
