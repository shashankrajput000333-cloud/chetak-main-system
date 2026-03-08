# Broker API Documentation

This directory contains downloaded and curated API documentation for all integrated brokers.

## Directory Structure

```
broker-documentation/
├── zerodha/          # Zerodha KiteConnect API v4
├── fyers/            # Fyers API v3
├── shoonya/          # Shoonya/Finvasia Noren API
└── upstox/           # Upstox API v2/v3
```

## Documentation Sources

### Zerodha KiteConnect
- **API Documentation**: https://kite.trade/docs/connect/v4/
- **SDK GitHub**: https://github.com/zerodha/kiteconnect
- **SDK Version**: 5.0.1
- **API Version**: v4

### Fyers
- **API Documentation**: https://myapi.fyers.in/docsv3/
- **SDK GitHub**: https://github.com/FyersDev/fyers-api-py
- **SDK Version**: 3.1.7
- **API Version**: v3

### Shoonya/Finvasia
- **API Documentation**: https://api.shoonya.com/
- **SDK GitHub**: https://github.com/ShonnyAIO/ShonnyAIO
- **API Version**: v1 (Noren API)

### Upstox
- **API Documentation**: https://upstox.com/developer/api-documentation
- **SDK GitHub**: https://github.com/upstox/upstox-python-sdk
- **SDK Version**: 2.11.0
- **API Version**: v2/v3 (default: 2.0)

## How to Use

1. Each broker directory contains:
   - `SUMMARY.md` - Overview and key information
   - `ENDPOINTS.md` - API endpoints reference
   - `AUTHENTICATION.md` - Authentication flow details
   - `EXAMPLES.md` - Code examples and snippets
   - `CHANGELOG.md` - Version changes and updates

2. Refer to these docs when:
   - Implementing new broker features
   - Debugging integration issues
   - Updating to new API versions
   - Understanding API behavior

## Last Updated

Documentation last synced: 2024-12-19
