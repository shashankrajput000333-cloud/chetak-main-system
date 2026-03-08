# Fyers API v3 - Endpoints Reference

> **Last Updated**: 2026-01-18 | **SDK Version**: 3.1.7 | **API Version**: v3
> **Source**: Downloaded from GitHub MCP and codebase analysis

## Base URLs
- **API Base**: `https://api-t2.fyers.in/vagator/v2` (Auth)
- **API Base v3**: `https://api-t1.fyers.in/api/v3` (Main API)
- **WebSocket Data**: `wss://socket.fyers.in/data`
- **WebSocket Orders**: `wss://socket.fyers.in/orders`

## Authentication Endpoints

### Automated Login Flow
- `POST /send_login_otp` - Send login OTP
- `POST /verify_otp` - Verify TOTP/OTP
- `POST /verify_pin` - Verify PIN
- `POST /token` - Get access token (v3)
- `POST /validate-authcode` - Exchange auth code for access token
- `POST /validate-refresh-token` - Refresh access token
- `DELETE /logout` - Logout and invalidate token

### Authentication Flow (from codebase)
1. Send login OTP using `fy_id` and TOTP
2. Verify OTP
3. Verify PIN
4. Get access token
5. Use access token for API calls

## User & Account Endpoints

- `GET /profile` - Get user profile
- `GET /funds` - Get account funds and balance
- `GET /holdings` - Get portfolio holdings

## Order Management Endpoints

### Order Operations
- `GET /orders` - Get order book (all orders)
- `GET /orders/{id}` - Get specific order details
- `GET /orders-sync` - Sync orders
- `POST /orders` - Place single order
- `PUT /orders` - Modify order
- `DELETE /orders` - Cancel order

### Advanced Order Types
- `POST /orders-multi` - Place multiple orders
- `POST /orders-basket` - Place basket order
- `POST /orders-multileg` - Place multileg order

### Order Parameters (from implementation)
- `symbol` - Instrument symbol (e.g., "NSE:SBIN-EQ")
- `qty` - Quantity
- `type` - Order type (1=LIMIT, 2=MARKET, 3=SL, 4=SL-M)
- `side` - Side (1=BUY, -1=SELL)
- `productType` - Product type (e.g., "INTRADAY", "CNC")
- `limitPrice` - Limit price (for LIMIT orders)
- `stopPrice` - Stop loss price
- `validity` - Order validity

## Trade & Position Endpoints

- `GET /trades` - Get trade book (all trades)
- `GET /positions` - Get all positions
- `PUT /positions` - Convert position
- `DELETE /positions` - Exit position

## Market Data Endpoints

- `GET /market-quote` - Get market quote for single symbol
- `POST /market-quote` - Get multiple quotes (batch)
- `GET /market-depth` - Get market depth (order book)
- `GET /history` - Get historical OHLCV data
- `GET /option-chain` - Get option chain data

### Market Data Parameters
- `symbol` - Symbol identifier
- `ohlcv_flag` - OHLCV flag (1=include OHLCV)
- `interval` - Time interval for historical data
- `dateRange` - Date range for historical data

## WebSocket Endpoints

### Data WebSocket (`wss://socket.fyers.in/data`)
- Real-time market data streaming
- Subscribe to ticks, depth, quotes
- Lite mode for LTP updates
- Full mode for complete market depth

### Order WebSocket (`wss://socket.fyers.in/orders`)
- Real-time order updates
- Position updates
- Trade updates
- Price alerts

### WebSocket Subscription Format
```python
# Subscribe to symbols
subscribe_data = {
    "symbols": "NSE:SBIN-EQ,NSE:RELIANCE-EQ"
}
```

## SDK Methods (fyers-apiv3)

### Session Model
- `SessionModel(client_id, redirect_uri, response_type, secret_key, grant_type)` - Create session
- `generate_authcode()` - Generate auth code URL
- `set_token(token)` - Set access token

### FyersModel
- `profile()` - Get profile
- `funds()` - Get funds
- `holdings()` - Get holdings
- `quotes(data)` - Get quotes
- `place_order(data)` - Place order
- `modify_order(data)` - Modify order
- `cancel_order(data)` - Cancel order
- `orderbook()` - Get order book
- `tradebook()` - Get trade book
- `positions()` - Get positions
- `history(data)` - Get historical data

## Complete Documentation

- **API Documentation**: https://myapi.fyers.in/docsv3/
- **Dashboard**: https://myapi.fyers.in/dashboard/
- **GitHub Sample Code**: https://github.com/FyersDev/fyers-api-sample-code
- **Python SDK**: `fyers-apiv3==3.1.7`
