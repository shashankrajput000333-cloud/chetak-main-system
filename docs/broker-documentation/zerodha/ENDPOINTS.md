# Zerodha KiteConnect API v4 - Endpoints Reference

> **Last Updated**: 2026-01-18 | **SDK Version**: 5.0.1 | **API Version**: v4
> **Source**: Downloaded from GitHub MCP and codebase analysis

## Base URL
- **API Root**: `https://api.kite.trade`
- **Login URL**: `https://kite.zerodha.com/connect/login`
- **Header Version**: `3`

## Authentication Endpoints

### Session Management
- `login_url()` - Get login URL for user authentication
- `generate_session(request_token, api_secret)` - Exchange request token for access token
- `set_access_token(access_token)` - Set access token for API calls
- `invalidate_access_token(access_token)` - Invalidate current session
- `renew_access_token(refresh_token, api_secret)` - Renew expired refresh token
- `invalidate_refresh_token(refresh_token)` - Invalidate refresh token

## User & Account Endpoints

- `profile()` - Get user profile details
- `margins()` - Get account balance and cash margin details
- `margins(segment)` - Get margin by segment (equity, commodity)

## Order Management Endpoints

### Order Operations
- `place_order(variety, exchange, tradingsymbol, transaction_type, quantity, product, order_type, price=None, validity=None, validity_ttl=None, disclosed_quantity=None, trigger_price=None, iceberg_legs=None, iceberg_quantity=None, auction_number=None, tag=None)` - Place order
- `modify_order(variety, order_id, parent_order_id=None, quantity=None, price=None, order_type=None, trigger_price=None, validity=None, disclosed_quantity=None)` - Modify order
- `cancel_order(variety, order_id, parent_order_id=None)` - Cancel order
- `exit_order(variety, order_id, parent_order_id=None)` - Exit a CO order

### Order Information
- `orders()` - List all orders
- `order_history(order_id)` - Get history of individual order
- `trades()` - Get all trades executed
- `order_trades(order_id)` - Get trades for specific order

### Order Constants
- **Varieties**: `VARIETY_REGULAR`, `VARIETY_CO`, `VARIETY_AMO`, `VARIETY_ICEBERG`, `VARIETY_AUCTION`
- **Order Types**: `ORDER_TYPE_MARKET`, `ORDER_TYPE_LIMIT`, `ORDER_TYPE_SLM`, `ORDER_TYPE_SL`
- **Products**: `PRODUCT_MIS`, `PRODUCT_CNC`, `PRODUCT_NRML`, `PRODUCT_CO`
- **Transaction Types**: `TRANSACTION_TYPE_BUY`, `TRANSACTION_TYPE_SELL`
- **Validity**: `VALIDITY_DAY`, `VALIDITY_IOC`, `VALIDITY_TTL`

## Portfolio Endpoints

- `positions()` - Get all open positions
- `holdings()` - Get equity holdings
- `get_auction_instruments()` - Get instruments available for auction
- `convert_position(exchange, tradingsymbol, transaction_type, position_type, quantity, old_product, new_product)` - Convert position product type

## Market Data Endpoints

- `instruments(exchange=None)` - Get instruments list (all or by exchange)
- `quote(*instruments)` - Get quote for instrument(s) (format: `exchange:tradingsymbol`)
- `ohlc(*instruments)` - Get OHLC and market depth
- `ltp(*instruments)` - Get Last Traded Price
- `historical_data(instrument_token, from_date, to_date, interval, continuous=False, oi=False)` - Get historical candle data
- `trigger_range(transaction_type, *instruments)` - Get buy/sell trigger range for Cover Orders

### Exchange Constants
- `EXCHANGE_NSE`, `EXCHANGE_BSE`, `EXCHANGE_NFO`, `EXCHANGE_CDS`, `EXCHANGE_BFO`, `EXCHANGE_MCX`, `EXCHANGE_BCD`

## Mutual Fund Endpoints

- `mf_orders(order_id=None)` - List MF orders or get specific order
- `mf_sips(sip_id=None)` - List SIPs or get specific SIP
- `place_mf_order(tradingsymbol, transaction_type, quantity=None, amount=None, tag=None)` - Place MF order
- `cancel_mf_order(order_id)` - Cancel MF order
- `place_mf_sip(tradingsymbol, amount, instalments, frequency, initial_amount=None, instalment_day=None, tag=None)` - Place SIP
- `modify_mf_sip(sip_id, amount=None, status=None, instalments=None, frequency=None, instalment_day=None)` - Modify SIP
- `cancel_mf_sip(sip_id)` - Cancel SIP
- `mf_holdings()` - Get MF holdings
- `mf_instruments()` - Get MF instruments

## GTT (Good-Till-Triggered) Endpoints

- `get_gtts()` - List all GTTs
- `get_gtt(trigger_id)` - Get GTT details
- `place_gtt(trigger_type, tradingsymbol, exchange, trigger_values, last_price, orders)` - Place GTT
- `modify_gtt(trigger_id, trigger_type, tradingsymbol, exchange, trigger_values, last_price, orders)` - Modify GTT
- `delete_gtt(trigger_id)` - Delete GTT

### GTT Constants
- **Types**: `GTT_TYPE_OCO`, `GTT_TYPE_SINGLE`
- **Status**: `GTT_STATUS_ACTIVE`, `GTT_STATUS_TRIGGERED`, `GTT_STATUS_DISABLED`, `GTT_STATUS_EXPIRED`, `GTT_STATUS_CANCELLED`, `GTT_STATUS_REJECTED`, `GTT_STATUS_DELETED`

## Margin & Charges Endpoints

- `order_margins(params)` - Calculate margins for order list
- `basket_order_margins(params, consider_positions=True, mode=None)` - Calculate total margins for basket orders
- `get_virtual_contract_note(params)` - Calculate detailed charges order-wise

## WebSocket (KiteTicker)

### Connection
- `KiteTicker(api_key, access_token)` - Initialize WebSocket client
- `connect()` - Connect to WebSocket
- `stop()` - Stop WebSocket connection

### Subscription
- `subscribe(instrument_tokens)` - Subscribe to instruments
- `set_mode(instrument_tokens, mode)` - Set subscription mode
- `unsubscribe(instrument_tokens)` - Unsubscribe from instruments

### Callbacks
- `on_ticks(ws, ticks)` - Callback for tick updates
- `on_connect(ws, response)` - Callback on successful connect
- `on_close(ws, code, reason)` - Callback on disconnect
- `on_error(ws, code, reason)` - Callback on error
- `on_order_update(ws, data)` - Callback for order updates

### Modes
- `MODE_LTP` - Last Traded Price only
- `MODE_QUOTE` - Quote (bid/ask)
- `MODE_FULL` - Complete market depth

## API Routes (Internal)

The SDK uses these internal routes (from `_routes` dict):
- `/session/token` - Token management
- `/user/profile` - User profile
- `/user/margins` - Margins
- `/orders` - Orders
- `/trades` - Trades
- `/portfolio/positions` - Positions
- `/portfolio/holdings` - Holdings
- `/quote` - Market quotes
- `/instruments` - Instruments
- `/instruments/historical/{instrument_token}/{interval}` - Historical data
- `/gtt/triggers` - GTT management

## Complete Documentation

- **Python Client Docs**: https://kite.trade/docs/pykiteconnect/v4
- **HTTP API Docs**: https://kite.trade/docs/connect/v3
- **GitHub Repository**: https://github.com/zerodha/pykiteconnect
