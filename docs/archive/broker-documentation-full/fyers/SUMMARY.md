# Fyers API v3 - Summary

## Overview

Fyers API v3 is designed for algorithmic trading, enabling users to place orders, manage portfolios, fetch market data, and access real-time feeds without needing full brokerage infrastructure.

## Key Information

- **SDK Package**: `fyers-apiv3==3.1.7`
- **API Version**: v3
- **Documentation URL**: https://myapi.fyers.in/docsv3/
- **Dashboard**: https://myapi.fyers.in/dashboard/
- **GitHub**: https://github.com/FyersDev/fyers-api-py

## Main Features & Improvements Over V2

### Enhanced WebSockets
- Richer data from order, trade, and position streams
- Real-time updates for all trading activities
- Improved message formats

### Lite Mode
- Faster updates for Last Traded Price (LTP)
- Optimized for high-frequency data needs
- Reduced bandwidth usage

### Depth Updates
- Real-time bid/ask depth
- Order book updates
- Market depth streaming

### Backward Compatibility
- Some structures maintained from v2
- WebSocket message formats updated (may require code changes)
- REST API largely compatible

## API Modules

### User / Account APIs
- Profile information
- Funds and balance
- Holdings
- Account details

### Transaction APIs
- Order book
- Trade book
- Positions
- Order history

### Order Placement & Modifications
- **Single Orders**: Place individual orders
- **Basket Orders**: Multiple orders in one request
- **Multileg Orders**: Complex order strategies
- Modify orders
- Cancel orders
- Convert positions

### Market Data
- **Historical Data**: OHLCV candles
- **Live Quotes**: Real-time prices
- **Depth**: Bid/ask and order book
- **Option Chains**: Options data
- **Symbol Search**: Find instruments

### WebSocket Modules

#### Data Socket
- Tick updates
- Symbol updates
- Market depth
- Real-time quotes

#### Order Socket
- Order updates
- Position updates
- Trade updates
- Price alerts

## Authentication Workflow

1. **Create App**: Register app in Fyers dashboard
   - Get `client_id` (App ID)
   - Get `secret_key`
   - Set `redirect_uri`

2. **Enable 2FA**: Enable TOTP (Time-based One-Time Password) for your Fyers account
   - Required for automated token generation

3. **Generate Auth Code**: 
   - Visit authorization URL
   - User authorizes access
   - Receive authorization code

4. **Exchange for Access Token**:
   - Use auth code with token endpoint
   - Get `access_token`
   - Token has expiration (refresh as needed)

5. **Use Access Token**:
   - Include in API requests
   - Use for WebSocket authentication

## SDK Features

- **Official Python Client**: `fyers-apiv3`
- **Synchronous & Asynchronous**: Supports both modes
- **Comprehensive Coverage**: All major endpoint categories
- **Easy Installation**: Via pip

## Code Examples & Resources

- **GitHub Repository**: Sample code repository available
- **Postman Collection**: Available in GitHub repo
- **Documentation**: Complete API reference online

## Endpoints Overview

### REST Endpoints
- `/profile` - User profile
- `/funds` - Account funds
- `/holdings` - Portfolio holdings
- `/orders` - Order management
- `/trades` - Trade history
- `/positions` - Current positions
- `/market-quote` - Market quotes
- `/history` - Historical data
- `/market-depth` - Order book depth

### WebSocket Endpoints
- Data WebSocket: Real-time market data
- Order WebSocket: Order/trade/position updates

## Rate Limits

- Check official documentation for current rate limits
- Different limits for different endpoint types
- WebSocket connections have separate limits

## Error Handling

- Structured error responses
- Error codes and messages
- Retry logic recommended for transient errors

## Migration from V2

- Review WebSocket message format changes
- Update authentication flow if needed
- Test all endpoints thoroughly
- Check breaking changes documentation

## Related Files

- Implementation: `backend/app/brokers/fyers.py`
- Authentication: `backend/app/brokers/fyers_auth.py`
- WebSocket: `backend/app/brokers/fyers_websocket.py`
- Version Manager: `backend/app/brokers/version_manager.py`
