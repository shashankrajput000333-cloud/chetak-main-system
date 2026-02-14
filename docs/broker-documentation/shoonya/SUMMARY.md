# Shoonya/Finvasia Noren API - Summary

## Overview

Shoonya is a trading platform by Finvasia that provides Noren APIs allowing developers to automate trades, fetch market/data feeds, view order/trade books, and build custom trading solutions.

## Key Information

- **SDK Package**: `NorenRestApiPy` (latest)
- **API Version**: v1 (Noren API)
- **API Documentation**: https://api.shoonya.com/
- **GitHub**: https://github.com/ShonnyAIO/ShonnyAIO
- **FAQ**: https://faq.shoonya.com/api/

## Main Features

### Order Management
- Place orders (MARKET, LIMIT, SL, SL-M)
- Modify orders
- Cancel orders
- Order history
- Trade history

### Market Data
- **Quotes**: Real-time and snapshot quotes
- **Depth/Ticks**: Market depth and tick data
- **Symbol Info**: Instrument details
- **Symbol Search**: Search for scrips
- **Option Chains**: Options data
- **Historical Data**: EOD (End of Day) chart data

### Real-Time Feeds (WebSocket)
- Market data updates
- Order updates
- Trade updates
- Position updates
- Real-time tick streaming

### Portfolio Management
- Holdings
- Positions
- Funds
- Margin information

## API Endpoints

### REST Endpoints
- **Base URL**: `https://api.shoonya.com/NorenWClientTP/`
- Authentication endpoints
- Order endpoints
- Market data endpoints
- Portfolio endpoints

### WebSocket Endpoints
- **WebSocket URL**: `wss://api.shoonya.com/NorenWSTP/`
- Real-time market data
- Order/trade updates
- Position updates

### Historical Data
- **EOD Data URL**: `https://api.shoonya.com/chartapi/getdata/`
- End-of-day chart data
- Historical OHLCV

## SDK Support

Shoonya provides official SDKs/wrappers in multiple languages:

- **Python**: `NorenRestApiPy`
- **.NET**: Official .NET SDK
- **Java**: Java SDK available
- **Node.js**: Node.js SDK available

## Getting Started

### Prerequisites
1. **Active Trading Account**: Need an active Finvasia trading account
2. **API Credentials**: Generate API authentication keys from account
3. **Documentation**: Access language-specific documentation

### Setup Steps
1. Create Finvasia trading account
2. Generate API keys from account settings
3. Install SDK for your language (e.g., `pip install NorenRestApiPy`)
4. Configure credentials
5. Start integrating

## Authentication

- API key-based authentication
- Session management
- Token refresh mechanism
- Secure credential storage required

## Benefits

- **Full Trading Automation**: Complete control over trading
- **Custom Platform Building**: Build your own trading platform
- **Zero Brokerage**: Free API access (check current terms)
- **Real-Time Data**: WebSocket support for live data
- **Comprehensive APIs**: All trading operations supported

## Use Cases

- Automated trading strategies
- Custom trading tools
- Real-time market monitoring
- Portfolio management systems
- Algorithmic trading platforms

## Rate Limits

- Check official documentation for current rate limits
- Different limits for REST vs WebSocket
- Account-based limits may apply

## Error Handling

- Structured error responses
- Error codes and messages
- Retry logic for transient errors

## Documentation Resources

- **Python Guide**: Official Python PDF guide available
- **Online Docs**: Complete documentation on website
- **FAQ Section**: Comprehensive FAQ for common questions
- **GitHub Examples**: Code examples in SDK repositories

## Important Notes

- Terms and conditions may change
- Always verify current fee structure
- API access requires active trading account
- Check for API updates and changes

## Related Files

- Implementation: `backend/app/brokers/shoonya.py`
- Version Manager: `backend/app/brokers/version_manager.py`
