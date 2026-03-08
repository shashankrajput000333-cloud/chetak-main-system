# Upstox API - Summary

## Overview

Upstox offers a comprehensive set of RESTful APIs and WebSocket streams for trading, market data, portfolio management, and building algorithmic trading solutions.

## Key Information

- **SDK Package**: `upstox-python-sdk==2.11.0`
- **API Version**: v2/v3 (default: 2.0)
- **Documentation URL**: https://upstox.com/developer/api-documentation
- **GitHub**: https://github.com/upstox/upstox-python-sdk
- **Sandbox Mode**: Available for testing

## Main API Modules

### Authentication & Authorization
- OAuth flows
- Access token management
- Login/logout endpoints
- Token refresh mechanism

### Instruments
- Retrieve symbols and instrument keys
- CSV and JSON formats supported
- Exchange-wise instrument lists
- Option chains

### Orders
- Place orders (MARKET, LIMIT, SL, SL-M)
- Modify orders
- Cancel orders
- **Advanced Types**:
  - Multi-orders
  - Bracket orders
  - Cover orders
- Order history
- Order status

### Market Data
- **Live Quotes**: Real-time prices
- **TBT (Tick-by-Tick)**: Detailed tick data
- **Option Chains**: Options data
- **WebSocket Feeds**: Real-time streaming
- **Market Depth**: Order book data

### Historical Data
- Historical candle data (OHLCV)
- Multiple timeframes
- Expired instruments data
- Historical quotes

### Portfolio & P/L
- Holdings
- Positions
- Profit & Loss
- Charges information
- Margin details

### Charges & Margins
- Brokerage calculations
- Margin requirements
- Segment-wise margins
- Position margins

## SDK Support

Upstox provides official SDKs in multiple languages:

- **Python**: `upstox-python-sdk` (v2.11.0)
  - Supports API v2
  - REST and WebSocket support
  - Comprehensive utilities

- **Node.js/JavaScript**: `upstox-js-sdk`
  - Good for JS/Node.js stacks
  - Full API coverage

- **.NET**: Official .NET SDK
  - Available via NuGet
  - Complete API support

## Authentication & Setup

### Developer Portal
1. Create app via Upstox developer portal
2. Get credentials:
   - Client ID
   - Client Secret
   - Redirect URI

### Authentication Flow
1. Generate authorization URL
2. User authorizes application
3. Receive authorization code
4. Exchange code for access token
5. Use access token for API requests

### Access Tokens
- Used to authenticate API requests
- Some features use HFT (High-Frequency Trading) endpoints
- Token expiration and refresh handling

## Rate Limits & Performance

### Rate Limits
- **Non-order APIs** (quotes, data): ~50 requests/sec
- **Order APIs**: Higher throughput allowed
- Check official docs for current limits

### Performance
- **99.9% Uptime**: High availability
- **Low Latency**: Dedicated endpoints for fast execution
- **HFT Support**: High-frequency trading endpoints available

## WebSocket Features

- Real-time market data streaming
- Order updates
- Position updates
- Trade updates
- Connection management

## Sandbox Mode

- Test integrations without risk
- Simulated trading environment
- Full API functionality available
- No real money involved

## API Version

- **Current Implementation**: Uses API version 2.0 (default)
- **Configurable**: Can be set via `api_version` parameter
- **SDK Version**: 2.11.0
- **Version Support**: v2 and v3 available

## Error Handling

- Structured error responses
- Error codes and messages
- Retry logic recommended
- Network error handling

## Use Cases

- Algorithmic trading
- Market data analysis
- Portfolio management
- Automated trading strategies
- Real-time monitoring
- Backtesting support

## Code Examples

- GitHub repositories contain examples
- SDK documentation includes samples
- Postman collections available
- Language-specific examples

## Migration Notes

- API v2 to v3 migration guide available
- Check breaking changes
- Test thoroughly before production
- Review changelog

## Related Files

- Implementation: `backend/app/brokers/upstox.py`
- Version Manager: `backend/app/brokers/version_manager.py`
- Config: Uses `api_version` parameter (default: "2.0")
