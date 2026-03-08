> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# ⚙️ System Default Behavior

**Last Updated**: 2026-01-25  
**Version**: 1.6.0

This document defines the default behavior of the Chetak HFT Algo system when it starts up and during normal operation.

---

## 🚀 Application Startup Sequence

### 1. Backend Startup (Docker Services)

**Order**: Infrastructure → Backend → Workers → Monitoring → Frontend

```
1. PostgreSQL (Database)
   └─ Wait: Health check (pg_isready)
   
2. Redis (Cache & Queue)
   └─ Wait: Health check (redis-cli ping)
   
3. Backend API (FastAPI)
   └─ Wait: Health check (/api/v1/system/health)
   └─ Actions:
      - Load configuration
      - Connect to database
      - Initialize broker connections
      - Start WebSocket servers
   
4. Celery Worker
   └─ Wait: Backend healthy
   └─ Actions:
      - Connect to Redis
      - Register task handlers
   
5. Celery Beat (Scheduler)
   └─ Wait: Worker ready
   └─ Actions:
      - Load scheduled tasks
      - Start cron jobs
   
6. Monitoring (Prometheus, Loki, Grafana)
   └─ Wait: Backend healthy
   
7. Frontend (React)
   └─ Wait: Backend healthy
   └─ Actions:
      - Build static assets
      - Serve on port 5173 (dev) or 3000 (prod)
```

### 2. Frontend Startup Sequence

```
1. Application Load
   └─ Check: Authentication token in localStorage
   
2. If Not Authenticated:
   └─ Show: Login Page
   └─ Default: Username "admin", PIN "1234"
   
3. If Authenticated:
   └─ Load: User profile from /api/v1/auth/me
   └─ Initialize: Dashboard
   └─ Connect: WebSocket streams
   └─ Fetch: Initial data (bots, positions, market data)
```

---

## 🎯 Default Configuration

### Application Defaults

```typescript
{
  // Authentication
  auth: {
    defaultUsername: "admin",
    defaultPin: "1234", // ⚠️ Change in production!
    tokenExpiry: 30, // minutes
    refreshTokenExpiry: 7 // days
  },
  
  // Broker
  broker: {
    default: "fyers", // Options: fyers, zerodha, shoonya, upstox
    autoConnect: true,
    reconnectAttempts: 5,
    reconnectDelay: 1000 // ms
  },
  
  // Trading
  trading: {
    defaultOrderSize: 1,
    defaultOrderType: "MARKET", // MARKET, LIMIT
    defaultProductType: "MIS", // MIS, CNC, NRML
    defaultValidity: "DAY", // DAY, IOC
    maxDailyLoss: 50000.0,
    maxPositionSize: 1000000.0,
    maxOpenPositions: 10
  },
  
  // UI
  ui: {
    theme: "dark", // dark, light
    defaultTimeframe: "5min", // 1min, 5min, 15min, 1h, 1d
    autoRefresh: true,
    refreshInterval: 1000, // ms
    showMockData: false, // Production: false
    maxBotsDisplay: 10,
    defaultChartHeight: 500
  },
  
  // Data
  data: {
    defaultSymbols: [
      "NSE:SBIN-EQ",
      "NSE:RELIANCE-EQ",
      "NSE:HDFCBANK-EQ",
      "NSE:INFY-EQ",
      "NSE:TCS-EQ"
    ],
    maxCandles: 1000,
    cacheTimeout: 60 // seconds
  },
  
  // WebSocket
  websocket: {
    autoConnect: true,
    reconnectOnClose: true,
    heartbeatInterval: 30000, // ms
    maxReconnectAttempts: 10,
    reconnectDelay: 1000 // ms
  },
  
  // Monitoring
  monitoring: {
    enabled: true,
    metricsInterval: 5000, // ms
    logLevel: "INFO" // DEBUG, INFO, WARNING, ERROR
  }
}
```

---

## 📊 Default Dashboard Layout

### On First Load (Authenticated User)

```
┌─────────────────────────────────────────────────────────────┐
│ Header: Logo | Quick Actions | User Menu | Broker Status    │
├─────────────────────────────────────────────────────────────┤
│ Sidebar │ Main Content Area                                 │
│         │                                                   │
│ 📊 Dash │ ┌─────────────┐ ┌─────────────┐                │
│ 🤖 Bots │ │ Bot Status  │ │ Quick Order  │                │
│ 📚 Mkt  │ │   Summary   │ │    Panel     │                │
│ 📈 Trade│ └─────────────┘ └─────────────┘                │
│ 📊 Anal │ ┌─────────────────────────────────┐            │
│ 🔍 Tools│ │      Market Watch Widget         │            │
│ ⚙️ Set  │ └─────────────────────────────────┘            │
│         │ ┌─────────────┐ ┌─────────────┐                │
│         │ │ Portfolio   │ │ Recent Trades│                │
│         │ │  Summary    │ │              │                │
│         │ └─────────────┘ └─────────────┘                │
├─────────────────────────────────────────────────────────────┤
│ Footer: System Status | Connection | Last Update           │
└─────────────────────────────────────────────────────────────┘
```

### Default Widgets (Shown Initially)

1. **Bot Status Summary** (Top Left)
   - Shows: Active bots count, Total P&L, Win rate
   - Updates: Real-time via WebSocket

2. **Quick Order Panel** (Top Right)
   - Shows: Symbol selector, Quantity, Order type buttons
   - Action: Place orders quickly

3. **Market Watch** (Middle)
   - Shows: Default symbols with live prices
   - Updates: Real-time ticks via WebSocket

4. **Portfolio Summary** (Bottom Left)
   - Shows: Total P&L, ROI, Positions count
   - Updates: Every 5 seconds

5. **Recent Trades** (Bottom Right)
   - Shows: Last 10 trades
   - Updates: Real-time via WebSocket

---

## 🔌 WebSocket Connections (Auto-Connect)

### On Dashboard Load

```typescript
// 1. Bot Updates WebSocket
ws://localhost:8000/api/v1/bots/ws/{bot_id}
- Subscribes to: All user's active bots
- Receives: Status changes, P&L updates, trade events

// 2. Market Data WebSocket
ws://localhost:8000/api/v1/market-data/ws/ticks?instrument={symbol}
- Subscribes to: Default symbols
- Receives: Real-time tick data

// 3. Order Updates WebSocket (if available)
ws://localhost:8000/api/v1/orders/stream
- Subscribes to: User's orders
- Receives: Order status updates, fills
```

### Reconnection Behavior

```typescript
{
  onDisconnect: "auto-reconnect",
  reconnectAttempts: 10,
  reconnectDelay: 1000, // Start with 1s, exponential backoff
  maxReconnectDelay: 30000, // Max 30s
  onMaxAttemptsReached: "show-error-notification"
}
```

---

## 🎮 User Interaction Defaults

### Creating a Bot

```
1. Click "New Bot" button
2. Wizard opens:
   Step 1: Select Strategy (from marketplace)
   Step 2: Configure Parameters
   Step 3: Set Capital & Risk Limits
   Step 4: Select Symbols
   Step 5: Review & Deploy
3. Bot created → Appears in dashboard
4. Default status: CREATED (not started)
```

### Placing an Order

```
1. Click "Quick Order" or use panel
2. Select:
   - Symbol (autocomplete)
   - Quantity (default: 1)
   - Order Type (default: MARKET)
   - Product Type (default: MIS)
3. Click Buy/Sell
4. Order placed → Confirmation shown
5. Order appears in Orders table
```

### Running a Backtest

```
1. Navigate to Analytics → Backtest
2. Select:
   - Strategy
   - Date Range (default: Last 30 days)
   - Symbols (default: Nifty 50)
   - Capital (default: 100000)
3. Click "Run Backtest"
4. Progress shown → Results displayed when complete
```

---

## ⚠️ Error Handling Defaults

### API Errors

```typescript
{
  400: "Bad Request - Check your input",
  401: "Unauthorized - Please login again",
  403: "Forbidden - You don't have permission",
  404: "Not Found - Resource doesn't exist",
  500: "Server Error - Please try again",
  network: "Network Error - Check your connection",
  timeout: "Request Timeout - Please try again"
}
```

### WebSocket Errors

```typescript
{
  connectionFailed: "WebSocket connection failed - Retrying...",
  disconnected: "Connection lost - Reconnecting...",
  maxReconnectAttempts: "Connection failed - Please refresh page",
  authenticationFailed: "Authentication failed - Please login again"
}
```

### Broker Errors

```typescript
{
  connectionFailed: "Broker connection failed - Check credentials",
  orderRejected: "Order rejected - Check order details",
  insufficientFunds: "Insufficient funds - Check your balance",
  marketClosed: "Market is closed - Order will be queued"
}
```

---

## 🔄 Auto-Refresh Behavior

### Data Refresh Intervals

```typescript
{
  marketData: 1000, // 1 second (real-time)
  botStatus: 2000, // 2 seconds
  portfolio: 5000, // 5 seconds
  positions: 5000, // 5 seconds
  orders: 3000, // 3 seconds
  charts: 5000, // 5 seconds (if not WebSocket)
  systemStatus: 10000 // 10 seconds
}
```

### When Auto-Refresh is Disabled

- User manually clicks refresh button
- WebSocket connections handle real-time updates
- Background polling stops

---

## 🎨 UI State Defaults

### Theme

- **Default**: Dark theme
- **Stored**: localStorage (`theme`)
- **Options**: `dark`, `light`

### Navigation

- **Default Page**: Dashboard (`/`)
- **Sidebar**: Expanded by default
- **Collapsed**: On mobile (< 768px)

### Widgets

- **Default Layout**: Grid (2 columns desktop, 1 column mobile)
- **Draggable**: Yes (future enhancement)
- **Resizable**: Yes (future enhancement)
- **Collapsible**: Yes

---

## 📝 Logging Defaults

### Frontend Logging

```typescript
{
  level: "INFO", // DEBUG, INFO, WARNING, ERROR
  console: true, // Show in browser console
  remote: false, // Send to backend (production: true)
  maxLogs: 1000 // Keep last 1000 logs in memory
}
```

### Backend Logging

```python
{
  level: "INFO",
  format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
  file: "logs/app.log",
  maxBytes: 10485760, # 10MB
  backupCount: 5
}
```

---

## 🚨 Alerts & Notifications Defaults

### Notification Channels

```typescript
{
  inApp: true, // Show toast notifications
  sound: false, // Play sound (user preference)
  telegram: false, // Send to Telegram (if configured)
  email: false // Send email (if configured)
}
```

### Alert Types

```typescript
{
  orderFilled: { inApp: true, sound: true },
  orderRejected: { inApp: true, sound: true },
  botStarted: { inApp: true },
  botStopped: { inApp: true },
  dailyLossLimit: { inApp: true, telegram: true },
  systemError: { inApp: true, telegram: true, email: true }
}
```

---

## ✅ Validation Defaults

### Order Validation

```typescript
{
  minQuantity: 1,
  maxQuantity: 10000,
  minPrice: 0.05,
  maxPrice: 999999,
  allowedOrderTypes: ["MARKET", "LIMIT", "SL", "SL-M"],
  allowedProductTypes: ["MIS", "CNC", "NRML"]
}
```

### Bot Validation

```typescript
{
  minCapital: 1000,
  maxCapital: 10000000,
  minSymbols: 1,
  maxSymbols: 50,
  requiredFields: ["name", "strategy_id", "capital", "broker"]
}
```

---

## 🔐 Security Defaults

### Authentication

- **PIN Length**: 4 digits (development), 6+ digits (production)
- **Token Expiry**: 30 minutes
- **Refresh Token**: 7 days
- **Session Timeout**: 24 hours of inactivity

### API Security

- **CORS**: Enabled for frontend origin only
- **Rate Limiting**: 100 requests/minute per IP
- **HTTPS**: Required in production
- **API Keys**: Stored encrypted in database

---

## 📈 Performance Defaults

### Frontend

```typescript
{
  lazyLoad: true, // Lazy load routes
  codeSplitting: true, // Split code by route
  cacheAPI: true, // Cache API responses
  cacheTTL: 60, // 60 seconds
  debounceSearch: 300, // ms
  throttleScroll: 100 // ms
}
```

### Backend

```python
{
  database_pool_size: 10,
  database_max_overflow: 20,
  redis_connection_pool: 10,
  celery_workers: 4,
  max_concurrent_tasks: 100
}
```

---

## 🎯 Summary

**Key Default Behaviors:**

1. ✅ **Auto-connect** WebSocket streams on dashboard load
2. ✅ **Auto-refresh** data at configured intervals
3. ✅ **Dark theme** by default
4. ✅ **PIN authentication** (1234 for dev, change in prod)
5. ✅ **Fyers broker** as default
6. ✅ **Real-time updates** via WebSocket (preferred over polling)
7. ✅ **Error recovery** with auto-reconnection
8. ✅ **Mock data** disabled in production

**User Can Override:**

- Theme preference
- Refresh intervals
- Widget visibility
- Notification preferences
- Default broker
- Default symbols

---

**This document should be updated whenever default behaviors change!**
