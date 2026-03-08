> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🎨 UI Refactoring Plan - Unified Dashboard with Full Backend Integration

**Status**: Planning  
**Priority**: Critical  
**Target**: Single unified dashboard integrating all 25+ backend features

---

## 📊 Current State Analysis

### Backend Features (25+ API Modules)
✅ **Available Backend APIs:**
1. Authentication (`/auth`) - PIN login, JWT tokens
2. Bot Management (`/bots`) - CRUD, start/stop, performance
3. Strategy Marketplace (`/marketplace`) - Browse, deploy strategies
4. Trading (`/trading`) - Order placement, positions
5. Backtesting (`/backtest`) - Run backtests, view results
6. Market Data (`/market-data`) - Real-time ticks, WebSocket
7. Charts (`/charts`) - OHLCV, indicators, live data
8. Orders (`/orders`) - Order management, cancellation
9. Monitoring (`/monitoring`) - Metrics, health checks
10. Brokers (`/brokers`) - Connection management
11. AI Signals (`/ai-signals`) - ML-based signals
12. Data Management (`/data-management`) - Historical data setup
13. Scanner (`/scanner`) - Stock scanning
14. Reports (`/reports`) - Analytics, P&L reports
15. Notifications (`/notifications`) - Alerts, Telegram
16. Indicators (`/indicators`) - Technical indicators
17. Orderbook (`/orderbook`) - Market depth
18. Paper Trading (`/paper-trading`) - Simulation mode
19. Historical Data (`/historical-data`) - Data management
20. System (`/system`) - System status
21. Users (`/users`) - User management
22. Protection (`/protection`) - Risk management
23. AI Assistant (`/ai`) - AI chat
24. Logs (`/logs`) - Logging & analysis
25. Orchestrator (`/orchestrator`) - System orchestration

### Frontend Current State
- ✅ 20+ pages exist but may not be fully integrated
- ✅ Components exist but scattered
- ❌ No unified dashboard integrating all features
- ❌ Inconsistent API integration
- ❌ Complex navigation structure

---

## 🎯 Proposed Solution: Unified Trading Dashboard

### Core Principle
**One Dashboard, All Features** - Single page that intelligently shows/hides features based on context and user needs.

### Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    UNIFIED DASHBOARD                        │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐ │
│  │  Header  │  │  Sidebar  │  │   Main    │  │  Footer  │ │
│  │          │  │  (Nav)    │  │  Content  │  │          │ │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘ │
└─────────────────────────────────────────────────────────────┘
```

### Dashboard Layout Structure

#### 1. **Header** (Top Bar)
- **Left**: Logo, App Name
- **Center**: Quick Actions (New Bot, Place Order, Run Backtest)
- **Right**: User Menu, Settings, Notifications Badge, Broker Status

#### 2. **Sidebar** (Collapsible Navigation)
```
📊 Dashboard (Home)
🤖 My Bots
📚 Marketplace
📈 Trading
  ├─ Quick Order
  ├─ Orders
  ├─ Positions
  └─ Charts
📊 Analytics
  ├─ Portfolio
  ├─ Reports
  └─ Backtest
🔍 Tools
  ├─ Scanner
  ├─ AI Signals
  └─ Data Management
⚙️ Settings
```

#### 3. **Main Content Area** (Tabbed Interface)
- **Default View**: Dashboard with widgets
- **Feature Views**: Full-page when needed
- **Modal Overlays**: Quick actions (order placement, bot creation)

#### 4. **Footer** (Status Bar)
- System status, Connection status, Last update time

---

## 🏗️ Component Structure

### Core Components

#### 1. **UnifiedDashboard.tsx** (Main Container)
```typescript
// Single entry point that manages:
// - Layout state
// - Feature visibility
// - WebSocket connections
// - Data synchronization
```

#### 2. **DashboardWidgets.tsx** (Widget System)
```typescript
// Modular widgets that can be shown/hidden:
// - Bot Status Cards
// - Market Watch
// - Quick Order Panel
// - Portfolio Summary
// - Recent Trades
// - System Status
```

#### 3. **FeaturePanels.tsx** (Feature Containers)
```typescript
// Full-feature panels:
// - BotManagementPanel
// - TradingPanel
// - AnalyticsPanel
// - ToolsPanel
```

#### 4. **UnifiedAPI.tsx** (API Integration Layer)
```typescript
// Single API service that:
// - Wraps all backend endpoints
// - Handles errors consistently
// - Provides loading states
// - Caches responses
```

---

## 📋 Feature Integration Map

### Priority 1: Critical Features (Must Work)

| Feature | Backend API | UI Component | Status |
|---------|------------|--------------|--------|
| Bot Management | `/bots` | `BotManagementPanel` | ✅ Exists |
| Quick Orders | `/orders/orders` | `QuickOrderPanel` | ✅ Exists |
| Market Data | `/market-data` | `MarketWatch` | ✅ Exists |
| Charts | `/charts` | `TradingChart` | ✅ Exists |
| Portfolio | `/bots/{id}/performance` | `PortfolioAnalytics` | ✅ Exists |

### Priority 2: Important Features (Should Work)

| Feature | Backend API | UI Component | Status |
|---------|------------|--------------|--------|
| Strategy Marketplace | `/marketplace` | `StrategyMarketplace` | ✅ Exists |
| Backtesting | `/backtest` | `BacktestPage` | ✅ Exists |
| AI Signals | `/ai-signals` | `AISignalsPage` | ✅ Exists |
| Data Management | `/data-management` | `DataManagementPage` | ✅ Exists |
| Scanner | `/scanner` | `ScannerPage` | ✅ Exists |

### Priority 3: Supporting Features (Nice to Have)

| Feature | Backend API | UI Component | Status |
|---------|------------|--------------|--------|
| Reports | `/reports` | `ReportsPage` | ✅ Exists |
| Monitoring | `/monitoring` | `MonitoringPage` | ✅ Exists |
| Orderbook | `/orderbook` | `OrderBook` | ✅ Exists |
| Paper Trading | `/paper-trading` | `PaperTradingPage` | ✅ Exists |

---

## 🎨 Default System Behavior

### On Application Start

1. **Authentication Check**
   - If not authenticated → Show Login Page
   - If authenticated → Load Dashboard

2. **Dashboard Initialization**
   ```
   ┌─────────────────────────────────────┐
   │ 1. Check broker connection status   │
   │ 2. Load user's active bots          │
   │ 3. Connect WebSocket streams        │
   │ 4. Load default widgets            │
   │ 5. Fetch market data (if available) │
   │ 6. Display dashboard                │
   └─────────────────────────────────────┘
   ```

3. **Default Widgets** (Shown on first load)
   - Bot Status Summary (Top row)
   - Market Watch (Left column)
   - Quick Order Panel (Right column)
   - Portfolio Summary (Bottom row)

4. **WebSocket Connections** (Auto-connect)
   - Bot updates: `ws://api/bots/ws/{bot_id}`
   - Market data: `ws://api/market-data/ws/ticks`
   - Order updates: `ws://api/orders/stream`

5. **Default Settings**
   ```typescript
   {
     theme: 'dark',
     defaultBroker: 'fyers',
     defaultTimeframe: '5min',
     autoRefresh: true,
     refreshInterval: 1000, // 1 second
     showMockData: false, // Production mode
     maxBotsDisplay: 10,
     defaultOrderSize: 1,
     riskManagement: {
       maxDailyLoss: 50000,
       maxPositionSize: 1000000,
       maxOpenPositions: 10
     }
   }
   ```

### User Interactions

1. **Create Bot**
   - Click "New Bot" → Opens wizard
   - Select strategy from marketplace
   - Configure parameters
   - Deploy → Bot appears in dashboard

2. **Place Order**
   - Click "Quick Order" → Panel opens
   - Select symbol, quantity, type
   - Submit → Order placed, confirmation shown

3. **View Bot Details**
   - Click bot card → Opens detail view
   - Shows performance, trades, logs
   - Can start/stop/pause from here

4. **Run Backtest**
   - Navigate to Analytics → Backtest
   - Select strategy, date range
   - Run → Results displayed

---

## 🚀 Implementation Plan

### Phase 1: Core Dashboard (4-6 hours)

**Goal**: Create unified dashboard container with basic widgets

**Tasks**:
1. ✅ Create `UnifiedDashboard.tsx` component
2. ✅ Create `DashboardWidgets.tsx` system
3. ✅ Integrate existing `QuickOrderPanel`
4. ✅ Integrate existing `BotManagementView`
5. ✅ Create `MarketWatchWidget` (simplified)
6. ✅ Create `PortfolioSummaryWidget`
7. ✅ Set up WebSocket connections
8. ✅ Add error boundaries

**Files to Create**:
- `frontend/src/components/dashboard/UnifiedDashboard.tsx`
- `frontend/src/components/dashboard/DashboardWidgets.tsx`
- `frontend/src/components/dashboard/MarketWatchWidget.tsx`
- `frontend/src/components/dashboard/PortfolioSummaryWidget.tsx`

**Files to Modify**:
- `frontend/src/App.tsx` - Update routes
- `frontend/src/components/layout/Layout.tsx` - Update navigation

### Phase 2: API Integration Layer (3-4 hours)

**Goal**: Create unified API service wrapping all endpoints

**Tasks**:
1. ✅ Create `UnifiedAPIService.ts`
2. ✅ Map all backend endpoints
3. ✅ Add error handling
4. ✅ Add loading states
5. ✅ Add response caching
6. ✅ Add retry logic

**Files to Create**:
- `frontend/src/services/UnifiedAPIService.ts`
- `frontend/src/services/api/types.ts` - Type definitions

**Files to Modify**:
- `frontend/src/api/endpoints.ts` - Consolidate

### Phase 3: Feature Integration (6-8 hours)

**Goal**: Integrate all Priority 1 & 2 features

**Tasks**:
1. ✅ Integrate Bot Management
2. ✅ Integrate Trading features
3. ✅ Integrate Analytics
4. ✅ Integrate Tools (Scanner, AI Signals)
5. ✅ Integrate Data Management
6. ✅ Test all integrations

**Files to Modify**:
- All existing page components
- Update to use UnifiedAPIService
- Add proper error handling

### Phase 4: Testing & Polish (3-4 hours)

**Goal**: Ensure everything works end-to-end

**Tasks**:
1. ✅ End-to-end testing
2. ✅ Error scenario testing
3. ✅ Performance optimization
4. ✅ UI polish
5. ✅ Documentation

---

## 🧪 Testing Plan

### Unit Tests
- Test all API service methods
- Test component rendering
- Test WebSocket connections

### Integration Tests
- Test bot creation flow
- Test order placement flow
- Test backtest execution
- Test data synchronization

### E2E Tests
- Full user journey: Login → Create Bot → Place Order → View Results
- WebSocket reconnection scenarios
- Error recovery scenarios

---

## 📦 Build & Run Plan

### Development Mode

```bash
# 1. Start Backend Services
.\start-docker.ps1 -Minimal
# Or: docker-compose up -d postgres redis backend celery-worker

# 2. Start Frontend
cd frontend
npm install
npm run dev

# 3. Access
# Frontend: http://localhost:5173
# Backend: http://localhost:8000
# API Docs: http://localhost:8000/docs
```

### Production Build

```bash
# 1. Build Backend
.\build-docker.ps1 -Prod -Version "1.6.0"

# 2. Build Frontend
cd frontend
npm run build

# 3. Start Production
.\start-docker.ps1 -Prod
```

### Testing

```bash
# Backend Tests
cd backend
pytest tests/ -v

# Frontend Tests
cd frontend
npm test

# E2E Tests
npm run test:e2e
```

---

## ✅ Success Criteria

1. ✅ All Priority 1 features work end-to-end
2. ✅ WebSocket connections stable
3. ✅ Error handling works properly
4. ✅ UI is responsive and fast
5. ✅ All backend APIs are accessible from UI
6. ✅ Default behavior works as specified
7. ✅ System can handle real market data feed

---

## 📝 Next Steps

1. **Review this plan** - Confirm approach
2. **Start Phase 1** - Create unified dashboard
3. **Iterate** - Build, test, refine
4. **Deploy** - Test with real broker API

---

**Ready to start implementation?** Let me know and I'll begin with Phase 1!
