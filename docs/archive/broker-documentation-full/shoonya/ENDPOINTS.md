# Shoonya/Finvasia Noren API - Endpoints Reference

> **Note**: This is a placeholder. Download complete endpoint documentation from https://api.shoonya.com/

## Base URLs

- **REST API**: `https://api.shoonya.com/NorenWClientTP/`
- **WebSocket**: `wss://api.shoonya.com/NorenWSTP/`
- **EOD Data**: `https://api.shoonya.com/chartapi/getdata/`

## Authentication Endpoints

- `/QuickAuth` - Quick authentication
- `/Login` - Login with credentials
- `/Logout` - Logout

## Order Management Endpoints

- `/PlaceOrder` - Place order
- `/ModifyOrder` - Modify order
- `/CancelOrder` - Cancel order
- `/OrderBook` - Get order book
- `/TradeBook` - Get trade book
- `/OrderHistory` - Get order history

## Market Data Endpoints

- `/GetQuotes` - Get quotes
- `/GetMarketData` - Get market data
- `/GetMarketDepth` - Get market depth
- `/GetTimePriceSeries` - Get time series data
- `/GetOptionChain` - Get option chain
- `/SearchScrip` - Search for instruments

## Portfolio Endpoints

- `/GetHoldings` - Get holdings
- `/GetPositions` - Get positions
- `/GetLimits` - Get limits
- `/GetFunds` - Get funds

## Historical Data Endpoints

- `/chartapi/getdata/` - Get EOD chart data
- Historical OHLCV data

## WebSocket Endpoints

- `wss://api.shoonya.com/NorenWSTP/` - Real-time data
- Subscribe to market data
- Order updates
- Trade updates
- Position updates

## Complete Documentation

Download full endpoint documentation from: https://api.shoonya.com/
