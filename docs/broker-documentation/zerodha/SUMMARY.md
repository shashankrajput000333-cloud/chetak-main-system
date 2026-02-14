# Zerodha KiteConnect API v4 - Summary

## Overview

Zerodha KiteConnect is a Python library for connecting to Zerodha's trading platform. The current implementation uses KiteConnect SDK v5.0.1 with API v4.

## Key Information

- **SDK Package**: `kiteconnect==5.0.1`
- **API Version**: v4
- **Documentation URL**: https://kite.trade/docs/connect/v4/
- **GitHub**: https://github.com/zerodha/kiteconnect

## Main Features

### Authentication & Session
- `generate_session(request_token, api_secret)` - Exchange request_token for access_token
- `invalidate_access_token()` - Invalidate current session
- OAuth 2.0 flow for authentication

### User & Account Data
- Fetch user profile
- Retrieve margin details (overall and by segment)
- Account information and limits

### Orders & Trades
- **Order Management**:
  - `orders()` - List all orders
  - `order_history(order_id)` - Get order history
  - `trades()` - Get trade history
  - `order_trades(order_id)` - Get trades for specific order
  - Place, modify, cancel orders
  - Support for various order types (MARKET, LIMIT, SL, SL-M)

- **Mutual Funds**:
  - Place/cancel/modify MF orders
  - SIP management

### Market Data & Instruments
- **Instruments**:
  - `instruments(exchange)` - Get instruments list
  - Support for all exchanges (NSE, BSE, NFO, CDS, MCX, BCD)

- **Historical Data**:
  - `historical(instrument_token, from_date, to_date, interval, continuous, oi)`
  - Supports various intervals (minute, day, etc.)
  - Open interest (OI) data
  - Continuous futures contracts

### WebSocket Streaming
- **KiteTicker** class for real-time data
- **Modes**:
  - LTP (Last Traded Price)
  - QUOTE (bid/ask)
  - FULL (complete market depth)

- **Subscription**:
  - Subscribe to multiple instruments
  - Mode-based subscriptions
  - Tick-by-tick updates

### GTT (Good-Till-Triggered)
- Place GTT orders
- Fetch GTT information
- List all GTTs
- Modify and cancel GTTs

## Breaking Changes in v4

- **Ticker field names** renamed to align with HTTP API naming:
  - "bsecds" → "bcd"
  - Other field name updates for consistency
- Internal refactoring and dependency updates

## Authentication Flow

1. Create app on Zerodha developer portal
2. Get `api_key` and `api_secret`
3. Generate login URL with `api_key` and `redirect_uri`
4. User authorizes and gets `request_token`
5. Exchange `request_token` for `access_token` using `generate_session()`
6. Use `access_token` for all API calls

## Rate Limits

- Standard rate limits apply
- WebSocket connections have separate limits
- Check official documentation for current limits

## Error Handling

- All API calls return structured responses
- Error codes and messages provided
- Network errors and retries handled by SDK

## WebSocket Features

- Real-time tick updates
- Order updates
- Position updates
- Trade updates
- Connection management (auto-reconnect)

## Related Files

- Implementation: `backend/app/brokers/zerodha.py`
- Version Manager: `backend/app/brokers/version_manager.py`
