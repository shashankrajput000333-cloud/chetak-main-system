> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Mock Data Guide for UI Development & Testing

## Overview

This project includes comprehensive mock data generators for UI development and testing. You can develop and test the UI without needing a backend connection.

---

## 🎯 Quick Start

### Enable Mock Data

**Option 1: URL Parameter** (Easiest)
```
http://localhost:3000?mock=true
```

**Option 2: Environment Variable**
Create `.env` file:
```env
VITE_USE_MOCK_DATA=true
```

**Option 3: Local Storage**
Open browser console and run:
```javascript
localStorage.setItem('useMockData', 'true')
location.reload()
```

**Option 4: Development Mode** (Default)
Mock data is automatically enabled in development mode (`npm run dev`)

### Disable Mock Data

**URL Parameter:**
```
http://localhost:3000?mock=false
```

**Environment Variable:**
```env
VITE_USE_MOCK_DATA=false
```

**Local Storage:**
```javascript
localStorage.setItem('useMockData', 'false')
location.reload()
```

---

## 📊 Mock Data Available

### 1. **Orders** (`mockData.orders(count)`)
- Generates realistic order data
- Includes: PENDING, OPEN, FILLED, CANCELLED, REJECTED statuses
- All order types: MARKET, LIMIT, SL, SL-M
- BUY/SELL sides
- Filled quantities and prices

**Example:**
```typescript
import { mockData } from './utils/mockData'
const orders = mockData.orders(20) // Generate 20 orders
```

### 2. **Positions** (`mockData.positions(count)`)
- Generates position data with P&L
- Unrealized P&L calculations
- Current vs average price
- Multiple instruments

**Example:**
```typescript
const positions = mockData.positions(5) // Generate 5 positions
```

### 3. **Strategies** (`mockData.strategies(count)`)
- Strategy performance data
- P&L, win rate, Sharpe ratio
- Equity curves
- Active/inactive status

**Example:**
```typescript
const strategies = mockData.strategies(6) // Generate 6 strategies
```

### 4. **Market Data** (`mockData.marketData(instrument)`)
- Real-time ticker data
- Price, volume, high, low, open
- Change and change percentage

**Example:**
```typescript
const ticker = mockData.marketData('NSE:SBIN-EQ')
```

### 5. **Order Book** (`mockData.orderBook(instrument, depth)`)
- Bid/ask levels
- Spread calculation
- Best bid/ask prices
- Depth visualization data

**Example:**
```typescript
const orderBook = mockData.orderBook('NSE:SBIN-EQ', 20)
```

### 6. **Portfolio** (`mockData.portfolio()`)
- Portfolio value
- Total P&L
- Daily P&L
- Invested capital
- Available capital

**Example:**
```typescript
const portfolio = mockData.portfolio()
```

### 7. **Broker Status** (`mockData.brokerStatus(broker)`)
- Connection status
- WebSocket status
- Latency
- Rate limits
- Health status

**Example:**
```typescript
const status = mockData.brokerStatus('fyers')
```

### 8. **Terminal Logs** (`mockData.terminalLogs(count)`)
- Realistic trading logs
- Multiple log types (signal, order, fill, etc.)
- Color-coded by level
- Timestamps

**Example:**
```typescript
const logs = mockData.terminalLogs(100) // Generate 100 logs
```

### 9. **Chart Data** (`mockData.chartData(instrument, days, interval)`)
- OHLCV data
- Multiple timeframes
- Realistic price movements

**Example:**
```typescript
const chartData = mockData.chartData('NSE:SBIN-EQ', 30, '5min')
```

---

## 🔌 Mock API Service

The `mockApiService` provides mock API responses that simulate backend behavior:

```typescript
import mockApiService from './services/mockApiService'

// Get mock orders
const orders = await mockApiService.orders.list()

// Get mock strategies
const strategies = await mockApiService.strategies.list()

// Get mock portfolio
const portfolio = await mockApiService.portfolio.get()
```

### Available Mock APIs:
- ✅ `orders` - Order CRUD operations
- ✅ `positions` - Position management
- ✅ `strategies` - Strategy management
- ✅ `marketData` - Market data endpoints
- ✅ `portfolio` - Portfolio data
- ✅ `broker` - Broker status and operations
- ✅ `orderbook` - Order book data
- ✅ `monitoring` - System metrics

---

## 🌐 Mock WebSocket

Mock WebSocket service simulates real-time data updates:

```typescript
import { mockTerminalWS } from './utils/mockWebSocket'

mockTerminalWS.connect()
mockTerminalWS.on('instrument_feed', (data) => {
  console.log('Market data:', data)
})
```

### Mock WebSocket Events:
- `instrument_feed` - Market data updates
- `new_orders` - Order updates
- `order_filled` - Order fills
- `signal_generated` - Trading signals
- `pnl_update` - P&L updates
- `system_metrics` - System metrics

---

## 🎨 Using Mock Data in Components

### Automatic (Recommended)

Components automatically use mock data when `USE_MOCK_DATA` is enabled:

```typescript
import { strategiesApi } from '../api/mockEndpoints' // Automatically uses mock in dev mode

const { data } = useQuery({
  queryKey: ['strategies'],
  queryFn: () => strategiesApi.list().then(res => res.data),
})
```

### Manual

```typescript
import { mockData } from '../utils/mockData'
import { USE_MOCK_DATA } from '../config/mockConfig'

const MyComponent = () => {
  const strategies = USE_MOCK_DATA 
    ? mockData.strategies(5) 
    : await strategiesApi.list()
  
  // Use strategies...
}
```

---

## 🧪 Testing with Mock Data

### Component Testing

```typescript
import { render } from '@testing-library/react'
import { mockData } from '../utils/mockData'
import StrategyPerformance from './StrategyPerformance'

test('displays strategies', () => {
  const strategies = mockData.strategies(3)
  const { getByText } = render(<StrategyPerformance />)
  // Test with mock data...
})
```

### Integration Testing

```typescript
import mockApiService from '../services/mockApiService'

test('order creation', async () => {
  const order = await mockApiService.orders.create({
    instrument: 'NSE:SBIN-EQ',
    side: 'BUY',
    quantity: 10,
    order_type: 'MARKET',
  })
  expect(order.data.status).toBe('PENDING')
})
```

---

## 🎛️ Mock Data Toggle Component

A toggle component is available in the dashboard header to switch between mock and real data:

```typescript
import MockDataToggle from '../components/common/MockDataToggle'

<MockDataToggle />
```

**Features:**
- Shows current mode (MOCK DATA / LIVE API)
- Click to toggle
- Visual indicator (warning/success color)
- Tooltip with instructions

---

## 📝 Mock Data Configuration

Configuration is in `frontend/src/config/mockConfig.ts`:

```typescript
import { USE_MOCK_DATA, setUseMockData } from '../config/mockConfig'

// Check if mock data is enabled
if (USE_MOCK_DATA) {
  console.log('Using mock data')
}

// Toggle mock data
setUseMockData(true) // Enable mock data
setUseMockData(false) // Disable mock data
```

---

## 🔄 Real-time Mock Data Updates

Mock WebSocket automatically emits updates:

- **Terminal logs**: Every 1 second
- **Market data**: Every 2 seconds
- **System metrics**: Every 5 seconds

You can customize intervals in `mockWebSocket.ts`.

---

## 📊 Mock Data Statistics

When mock data is initialized, you'll see:

```
🎭 Mock data mode enabled
✅ Mock data initialized:
   - 50 orders
   - 8 positions
   - 6 strategies
   - Portfolio value: ₹1,234,567
   - 100 terminal logs
```

---

## 🎯 Use Cases

### 1. **UI Development**
Develop UI components without backend:
```bash
npm run dev
# Mock data automatically enabled
```

### 2. **Testing**
Test components with realistic data:
```typescript
const orders = mockData.orders(100)
// Test with 100 orders
```

### 3. **Demos**
Showcase features without backend:
```bash
# Add ?mock=true to URL
http://localhost:3000?mock=true
```

### 4. **Offline Development**
Work without internet connection:
```typescript
// Mock data works offline
const strategies = mockData.strategies(10)
```

---

## 🚀 Quick Examples

### Generate Sample Data

```typescript
import { mockData } from './utils/mockData'

// Generate 20 orders
const orders = mockData.orders(20)

// Generate 5 positions
const positions = mockData.positions(5)

// Generate 6 strategies
const strategies = mockData.strategies(6)

// Generate market data for SBIN
const marketData = mockData.marketData('NSE:SBIN-EQ')

// Generate order book
const orderBook = mockData.orderBook('NSE:SBIN-EQ', 20)

// Generate portfolio
const portfolio = mockData.portfolio()

// Generate terminal logs
const logs = mockData.terminalLogs(100)

// Generate chart data
const chartData = mockData.chartData('NSE:SBIN-EQ', 30, '5min')
```

### Use Mock API

```typescript
import mockApiService from './services/mockApiService'

// Get orders
const { data: orders } = await mockApiService.orders.list({ limit: 10 })

// Get strategies
const { data: strategies } = await mockApiService.strategies.list()

// Get portfolio
const { data: portfolio } = await mockApiService.portfolio.get()

// Create order
const { data: newOrder } = await mockApiService.orders.create({
  instrument: 'NSE:SBIN-EQ',
  side: 'BUY',
  quantity: 10,
  order_type: 'MARKET',
})
```

---

## ✅ Benefits

1. **Faster Development** - No need to wait for backend
2. **Better Testing** - Consistent test data
3. **Offline Work** - Develop without internet
4. **Demos** - Showcase features easily
5. **UI Polish** - Focus on UI without backend concerns

---

## 📚 Files

- `frontend/src/utils/mockData.ts` - Mock data generators
- `frontend/src/services/mockApiService.ts` - Mock API service
- `frontend/src/utils/mockWebSocket.ts` - Mock WebSocket service
- `frontend/src/api/mockEndpoints.ts` - Mock endpoints wrapper
- `frontend/src/config/mockConfig.ts` - Mock configuration
- `frontend/src/components/common/MockDataToggle.tsx` - Toggle component

---

## 🎉 Ready to Use!

Mock data is now integrated and ready to use. Just start the dev server:

```bash
cd frontend
npm run dev
```

Visit: `http://localhost:3000?mock=true`

**All components will automatically use mock data!** 🚀
