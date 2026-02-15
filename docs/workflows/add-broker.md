# Workflow: Add a New Broker Integration

## Overview
Step-by-step guide to integrate a new stockbroker into Chetak for order execution and market data.

## Prerequisites
- Broker API documentation and SDK
- API credentials (api_key, api_secret)
- Test/sandbox account for development
- Understanding of the broker's order flow and WebSocket API

---

## Step 1: Identify Integration Points

Each broker needs up to 3 adapters:

| Adapter | Purpose | Location |
|---------|---------|----------|
| **Execution Adapter** | Place/cancel/status orders | `services/backend/src/oms/execution/adapters/` |
| **Feed Adapter** | WebSocket market data stream | `services/feed-processor/src/broker_adapters/` |
| **Auth Adapter** | OAuth2/TOTP login flow | `services/backend/src/api/v1/endpoints/brokers.py` |

## Step 2: Create Execution Adapter

```bash
touch services/backend/src/oms/execution/adapters/mybroker.py
```

```python
"""MyBroker execution adapter."""
from __future__ import annotations

import httpx

from oms.execution.base import BrokerExecutionBase, BrokerOrderResult, register_execution_adapter
from oms.models import Order, OrderStatus


@register_execution_adapter("mybroker")
class MyBrokerExecution(BrokerExecutionBase):
    """Order execution via MyBroker API."""

    BROKER_NAME = "mybroker"
    BASE_URL = "https://api.mybroker.com/v1"

    def __init__(self, api_key: str, api_secret: str, access_token: str):
        self._client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10.0,
        )

    async def place_order(self, order: Order) -> BrokerOrderResult:
        payload = self._map_order(order)
        resp = await self._client.post("/orders", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return BrokerOrderResult(
            broker_order_id=data["order_id"],
            status=self._map_status(data["status"]),
            message=data.get("message", ""),
        )

    async def cancel_order(self, broker_order_id: str) -> bool:
        resp = await self._client.delete(f"/orders/{broker_order_id}")
        return resp.status_code == 200

    async def get_order_status(self, broker_order_id: str) -> OrderStatus:
        resp = await self._client.get(f"/orders/{broker_order_id}")
        resp.raise_for_status()
        return self._map_status(resp.json()["status"])

    def _map_order(self, order: Order) -> dict:
        """Map Chetak Order to broker's payload format."""
        return {
            "tradingsymbol": order.symbol,
            "transaction_type": order.side.upper(),
            "quantity": order.quantity,
            "product": "MIS",  # Intraday
            "order_type": order.order_type.upper(),
            "price": order.price if order.order_type == "LIMIT" else 0,
        }

    def _map_status(self, broker_status: str) -> OrderStatus:
        """Map broker status string to Chetak OrderStatus."""
        mapping = {
            "PENDING": OrderStatus.PENDING_NEW,
            "OPEN": OrderStatus.OPEN,
            "COMPLETE": OrderStatus.FILLED,
            "CANCELLED": OrderStatus.CANCELLED,
            "REJECTED": OrderStatus.REJECTED,
        }
        return mapping.get(broker_status, OrderStatus.PENDING_NEW)
```

## Step 3: Create Feed Adapter

```bash
touch services/feed-processor/src/broker_adapters/mybroker_adapter.py
```

```python
"""MyBroker WebSocket feed adapter."""
from __future__ import annotations

import json
import websockets

from models import NormalizedTick


class MyBrokerFeedAdapter:
    """Connect to MyBroker WebSocket and yield normalized ticks."""

    WS_URL = "wss://ws.mybroker.com/stream"

    def __init__(self, access_token: str, symbols: list[str]):
        self._token = access_token
        self._symbols = symbols

    async def connect(self):
        self._ws = await websockets.connect(
            self.WS_URL,
            extra_headers={"Authorization": f"Bearer {self._token}"},
        )
        # Subscribe to symbols
        await self._ws.send(json.dumps({
            "action": "subscribe",
            "symbols": self._symbols,
        }))

    async def stream(self):
        async for message in self._ws:
            data = json.loads(message)
            yield self._normalize(data)

    def _normalize(self, raw: dict) -> NormalizedTick:
        return NormalizedTick(
            symbol=raw["symbol"],
            ltp=float(raw["last_price"]),
            volume=int(raw["volume"]),
            bid=float(raw.get("best_bid", 0)),
            ask=float(raw.get("best_ask", 0)),
            timestamp=raw["exchange_timestamp"],
        )

    async def disconnect(self):
        if self._ws:
            await self._ws.close()
```

## Step 4: Add Broker Auth Endpoint

In `services/backend/src/api/v1/endpoints/brokers.py`, add the login flow:

```python
@router.post("/brokers/mybroker/login")
async def mybroker_login(request: MyBrokerLoginRequest, user=Depends(get_current_user)):
    # 1. Exchange api_key + TOTP for access_token
    # 2. Store encrypted access_token in DB
    # 3. Return success
    ...
```

## Step 5: Add Configuration

In `.env.example`:
```env
# MyBroker
MYBROKER_API_KEY=
MYBROKER_API_SECRET=
```

## Step 6: Add Frontend UI

1. Add broker card in `services/frontend/src/pages/brokers/BrokersPage.tsx`.
2. Add login modal with API key and TOTP fields.
3. Show connection status badge (connected/disconnected).

## Step 7: Test

```bash
# Unit test execution adapter
pytest tests/unit/oms/execution/test_mybroker.py -v

# Integration test with sandbox
pytest tests/integration/brokers/test_mybroker_sandbox.py -v
```

### Test Cases:
- [ ] Place market order -> receive broker_order_id
- [ ] Place limit order -> verify price submitted correctly
- [ ] Cancel open order -> confirm cancellation
- [ ] Get order status -> verify status mapping
- [ ] Handle API errors (rate limit, invalid symbol, insufficient margin)
- [ ] Feed adapter connects and yields normalized ticks
- [ ] Feed adapter reconnects on disconnect

## Step 8: Register in Broker Selector

The `@register_execution_adapter("mybroker")` decorator handles this automatically.
Verify registration:

```python
from oms.execution.base import EXECUTION_REGISTRY
assert "mybroker" in EXECUTION_REGISTRY
```

---

## Checklist
- [ ] Execution adapter created with `@register_execution_adapter`
- [ ] Feed adapter created with normalize -> `NormalizedTick`
- [ ] Auth endpoint for login/token exchange
- [ ] Env variables added to `.env.example`
- [ ] Frontend broker card and login modal
- [ ] Unit tests for order mapping and status mapping
- [ ] Integration test with sandbox API
- [ ] Error handling for rate limits and API failures
- [ ] Documentation updated in `docs/API_REFERENCE.md`
