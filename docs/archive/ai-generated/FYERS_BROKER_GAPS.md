> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Fyers Broker Implementation Gaps Analysis

## Date: 2024-12-19

## Current Implementation Status

### ✅ Implemented Methods
- `connect()` - Automated login with token generation
- `disconnect()` - Clean disconnection
- `get_market_data()` / `get_quote()` - Market quotes
- `place_order()` - Order placement
- `cancel_order()` - Order cancellation
- `modify_order()` - Order modification
- `get_order_status()` - Order status retrieval
- `get_positions()` - Position retrieval
- `get_account_balance()` - Account balance
- `get_historical_data()` - Historical candles
- `subscribe_ticks()` - WebSocket tick subscription
- `unsubscribe_ticks()` - WebSocket unsubscribe

### ❌ Missing API Methods from Fyers SDK

Based on Fyers API v3 documentation and working code samples:

1. **`tradebook()`** - Get trade history/executed trades
   - Purpose: Retrieve executed trades
   - Use case: Trade analysis, P&L calculation, reporting

2. **`holdings()`** - Get holdings (delivery positions)
   - Purpose: Get long-term holdings
   - Use case: Portfolio management, tax reporting

3. **`convert_position()`** - Convert position between product types
   - Purpose: Convert MIS to CNC or vice versa
   - Use case: Position management, product type conversion

4. **`minquantity()`** - Get minimum quantity for instruments
   - Purpose: Get lot size/minimum quantity
   - Use case: Order validation, instrument metadata

5. **`get_orders()`** - Get specific order details
   - Purpose: Get detailed order information
   - Use case: Order tracking, debugging

6. **`market_status()`** - Get market status
   - Purpose: Check if market is open/closed
   - Use case: Pre-trade checks, market hours validation

7. **`exit_positions()`** - Exit positions
   - Purpose: Square off positions
   - Use case: Risk management, position closing

8. **`generate_data_token()`** - Generate data token for WebSocket
   - Purpose: Generate token for data WebSocket
   - Use case: WebSocket authentication

9. **`cancel_basket_orders()`** - Cancel multiple orders
   - Purpose: Cancel multiple orders in one call
   - Use case: Bulk order management

10. **`place_basket_orders()`** - Place multiple orders
    - Purpose: Place multiple orders in one call
    - Use case: Bulk order placement, strategy execution

11. **`modify_basket_orders()`** - Modify multiple orders
    - Purpose: Modify multiple orders in one call
    - Use case: Bulk order modification

### ⚠️ Missing Features & Improvements

#### 1. Token Management
- **Token Refresh**: No automatic token refresh mechanism
- **Token Expiration Detection**: Not checking token expiry
- **Token Storage**: Not persisting tokens for reuse

#### 2. Order Features
- **Order Validity**: Only supports "DAY", missing IOC, FOK
- **Stop Loss/Take Profit**: Fields present but not fully utilized
- **Disclosed Quantity**: Not implemented
- **Offline Orders**: Not supported

#### 3. Position Management
- **Position Conversion**: Not implemented
- **Position Exit**: Not implemented
- **Position Square-off**: Not implemented

#### 4. Market Data
- **Market Status**: Not checked before trading
- **Instrument Metadata**: Missing (lot size, min quantity, etc.)
- **Symbol Master**: Not fetched/updated

#### 5. WebSocket Enhancements
- **Reconnection Logic**: Basic implementation, needs improvement
- **Heartbeat/Ping-Pong**: Not implemented
- **Multiple Subscription Types**: Only SymbolUpdate, missing lite mode
- **Order Update WebSocket**: Not implemented (if available)

#### 6. Error Handling
- **Error Message Mapping**: Generic error messages
- **Rate Limiting**: Not handled
- **Retry Logic**: Not implemented for failed requests
- **Circuit Breaker**: Not implemented

#### 7. Reporting & Analytics
- **Trade History**: Not implemented
- **Holdings**: Not implemented
- **P&L Calculation**: Basic, needs enhancement
- **Trade Reports**: Not generated

## Priority Implementation Plan

### High Priority (Critical for Trading)
1. ✅ Token refresh mechanism
2. ✅ Market status checking
3. ✅ Trade history (tradebook)
4. ✅ Position exit/convert
5. ✅ Error handling improvements

### Medium Priority (Important Features)
1. ✅ Basket orders (place/cancel/modify)
2. ✅ Instrument metadata (min quantity)
3. ✅ Holdings retrieval
4. ✅ WebSocket improvements (reconnection, heartbeat)
5. ✅ Order validity options (IOC, FOK)

### Low Priority (Nice to Have)
1. ✅ Offline orders
2. ✅ Data token generation
3. ✅ Advanced error mapping
4. ✅ Rate limiting handling

## Implementation Notes

### API Method Signatures (from working code)

```python
# Tradebook
tradebook_data = fyers.tradebook()

# Holdings
holdings_data = fyers.holdings()

# Convert Position
convert_data = {
    "symbol": "MCX:SILVERMIC20AUGFUT",
    "positionSide": "1",  # 1=Long, -1=Short
    "convertQty": "1",
    "convertFrom": "MARGIN",  # or "INTRADAY"
    "convertTo": "INTRADAY"   # or "MARGIN"
}
fyers.convert_position(convert_data)

# Min Quantity
min_qty_data = fyers.minquantity()

# Get Orders
order_data = fyers.get_orders({'id': '808078094451'})

# Market Status
market_status = fyers.market_status()

# Exit Positions
exit_data = {"id": "MCX:SILVERMIC20AUGFUT-MARGIN"}
fyers.exit_positions(exit_data)

# Basket Orders
basket_orders = [
    {"symbol": "NSE:SBIN-EQ", "qty": 1, "type": 1, "side": 1, ...},
    {"symbol": "NSE:TCS-EQ", "qty": 1, "type": 1, "side": 1, ...}
]
fyers.place_basket_orders(basket_orders)
fyers.cancel_basket_orders([{"id": "order1"}, {"id": "order2"}])
fyers.modify_basket_orders([{"id": "order1", "limitPrice": 190}, ...])
```

## Testing Requirements

1. Test all new API methods with real credentials
2. Test token refresh flow
3. Test basket orders
4. Test position conversion
5. Test market status checks
6. Test error scenarios
7. Test WebSocket reconnection
