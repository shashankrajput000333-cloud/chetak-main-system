> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Fyers WebSocket Implementation

## Date: 2026-01-18
## Based on: `default-basic-app/Fyers/` working code

---

## Overview

This document describes the Fyers broker WebSocket implementation, learned from the working codebase and integrated into the trading system.

---

## Key Learnings from Working Code

### 1. WebSocket Setup (`fyers_subscribe_n1.py`)

**Access Token Format:**
```python
# Format: "app_id:access_token"
access_token_websocket = app_id + ":" + access_token
```

**WebSocket Client Initialization:**
```python
from fyers_apiv3.FyersWebsocket import data_ws

fyers = data_ws.FyersDataSocket(
    access_token=access_token_websocket,
    write_to_file=False,
    reconnect=True,
    litemode=False,
    on_connect=onopen,
    on_close=onclose,
    on_error=onerror,
    on_message=onmessage,
    log_path="./"
)
```

**Connection and Subscription:**
```python
fyers.connect()
fyers.subscribe(symbols=instrumentList, data_type="SymbolUpdate")
fyers.keep_running()  # Blocking call - runs in separate thread
```

### 2. Message Structure

**Tick Data Format:**
```python
{
    'symbol': 'NSE:NIFTY50-INDEX',
    'ltp': 19500.0,
    'vol_traded_today': 47898175,
    'last_traded_time': 1721030765,
    'exch_feed_time': 1721030767,
    'bid_size': 250,
    'ask_size': 525,
    'bid_price': 145.75,
    'ask_price': 146.05,
    'last_traded_qty': 25,
    'tot_buy_qty': 270100,
    'tot_sell_qty': 279450,
    'avg_trade_price': 127.19,
    'low_price': 100.05,
    'high_price': 153.5,
    'lower_ckt': 0,
    'upper_ckt': 0,
    'open_price': 128.0,
    'prev_close_price': 102.5,
    'type': 'sf',
    'ch': 43.5,
    'chp': 42.439
}
```

### 3. Login Flow (`auto_login_totp.py`)

**Multi-step OAuth Flow:**
1. Send login OTP
2. Generate TOTP
3. Verify TOTP
4. Verify PIN
5. Get auth code
6. Validate auth code
7. Get access token

**Final Access Token Format:**
```python
access_token = APP_ID + "-" + APP_TYPE + ":" + validate_authcode_result[1]
```

---

## Implementation Details

### WebSocket Integration

**Location:** `backend/app/brokers/fyers.py`

**Key Features:**
- ✅ WebSocket connection management
- ✅ Automatic reconnection
- ✅ Multi-instrument subscription
- ✅ Callback-based tick handling
- ✅ Thread-safe operation
- ✅ Graceful disconnection

**Usage Example:**
```python
# Create broker instance
broker = FyersBroker(config={
    "client_id": "APP_ID-100",
    "access_token": "your_access_token"
})

# Connect
await broker.connect()

# Subscribe to ticks
async def handle_tick(tick_data):
    print(f"Tick: {tick_data['instrument']} = {tick_data['last_price']}")

await broker.subscribe_ticks(
    instruments=["NSE:NIFTY50-INDEX", "NSE:NIFTYBANK-INDEX"],
    callback=handle_tick
)

# Unsubscribe when done
await broker.unsubscribe_ticks(["NSE:NIFTY50-INDEX"])
```

### WebSocket Callbacks

**on_connect:**
- Called when WebSocket connection is established
- Logs connection event

**on_close:**
- Called when WebSocket connection closes
- Updates connection state
- Logs disconnection event

**on_error:**
- Called on WebSocket errors
- Logs error details

**on_message:**
- Called for each tick update
- Routes to registered callbacks per instrument
- Supports both sync and async callbacks

---

## Threading Model

**WebSocket Thread:**
- Runs in separate daemon thread
- Non-blocking for main application
- Handles connection, subscription, and message reception

**Callback Execution:**
- Sync callbacks: Executed directly in WebSocket thread
- Async callbacks: Scheduled via `asyncio.create_task()`

---

## Error Handling

**Connection Errors:**
- Automatic reconnection enabled
- Errors logged to monitoring system
- State tracked for UI display

**Message Processing Errors:**
- Individual message errors don't crash WebSocket
- Errors logged with full context
- Callbacks protected with try-except

---

## Monitoring Integration

**Events Logged:**
- `websocket_connected` - Connection established
- `websocket_disconnected` - Connection closed
- `websocket_error` - Error occurred
- `tick_update` - Tick received (debug level)

**Metrics:**
- Connection status
- Message count
- Error rate
- Latency (if applicable)

---

## Configuration

**Required:**
- `client_id`: Fyers App ID (format: "APP_ID-APP_TYPE")
- `access_token`: Fyers access token

**Optional:**
- `reconnect`: Auto-reconnect (default: True)
- `litemode`: Lite mode (default: False)
- `log_path`: Log file path (default: "")

---

## Testing

**Manual Test:**
```python
import asyncio
from app.brokers.fyers import FyersBroker

async def test_websocket():
    broker = FyersBroker({
        "client_id": "YOUR_APP_ID-100",
        "access_token": "YOUR_ACCESS_TOKEN"
    })
    
    await broker.connect()
    
    tick_count = 0
    def on_tick(data):
        nonlocal tick_count
        tick_count += 1
        print(f"Tick #{tick_count}: {data['instrument']} = {data['last_price']}")
        if tick_count >= 10:
            asyncio.create_task(broker.disconnect())
    
    await broker.subscribe_ticks(
        ["NSE:NIFTY50-INDEX"],
        on_tick
    )
    
    # Keep running
    await asyncio.sleep(60)

asyncio.run(test_websocket())
```

---

## Future Enhancements

1. **TOTP Login Flow:**
   - Implement full OAuth flow with TOTP
   - Auto-refresh access tokens
   - Store credentials securely

2. **WebSocket Pool:**
   - Multiple WebSocket connections for high-frequency trading
   - Load balancing across connections

3. **Message Batching:**
   - Batch multiple tick updates
   - Reduce callback overhead

4. **Reconnection Strategy:**
   - Exponential backoff
   - Max retry limits
   - Health check before reconnect

---

## Notes

- WebSocket runs in blocking mode (`keep_running()`)
- Must run in separate thread to avoid blocking async code
- Access token format differs between REST API and WebSocket
- WebSocket automatically reconnects on connection loss
- Subscription persists across reconnections

---

## References

- Working Code: `default-basic-app/Fyers/fyers_subscribe_n1.py`
- Fyers API Docs: https://myapi.fyers.in/docsv3/
- Implementation: `backend/app/brokers/fyers.py`
