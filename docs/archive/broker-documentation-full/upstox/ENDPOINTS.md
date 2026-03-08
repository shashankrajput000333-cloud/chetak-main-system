# Upstox API - Endpoints Reference

> **Note**: This is a placeholder. Download complete endpoint documentation from https://upstox.com/developer/api-documentation

## Base URL

- **API Base**: `https://api.upstox.com/v2/` (or v3)

## Authentication Endpoints

- `/login/authorization/dialog` - Authorization dialog
- `/login/authorization/token` - Exchange code for token
- `/user/logout` - Logout

## User & Profile Endpoints

- `/user/profile` - Get user profile
- `/user/fund-margin` - Get funds and margin

## Instrument Endpoints

- `/market-quote/quotes` - Get quotes
- `/market-quote/ohlc` - Get OHLC data
- `/market-quote/full-market-quote` - Get full market quote
- `/market-quote/market-depth` - Get market depth
- `/instruments` - Get instruments list
- `/instruments/exchange/{exchange}` - Get instruments by exchange

## Order Management Endpoints

- `/order/place` - Place order
- `/order/modify` - Modify order
- `/order/cancel` - Cancel order
- `/order/history` - Get order history
- `/order/trades` - Get trades
- `/order/get-trades` - Get order trades
- `/order/convert` - Convert order

## Portfolio Endpoints

- `/portfolio/short-term-profit-loss` - Get P&L
- `/portfolio/positions` - Get positions
- `/portfolio/holdings` - Get holdings
- `/portfolio/positions-convert` - Convert position

## Market Data Endpoints

- `/market-quote/historical-candle` - Get historical candles
- `/market-quote/intraday-candle` - Get intraday candles
- `/market-quote/ltp` - Get Last Traded Price
- `/market-quote/ohlc` - Get OHLC

## WebSocket Endpoints

- `wss://api.upstox.com/v2/feed` - Real-time market data feed
- Subscribe to market data
- Order updates
- Position updates

## Complete Documentation

Download full endpoint documentation from: https://upstox.com/developer/api-documentation
