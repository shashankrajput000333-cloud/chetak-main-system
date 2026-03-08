> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Frontend Component Documentation

**Last Updated:** 2026-01-24

This document provides detailed documentation for all frontend React components in the Chetak HFT Algo trading platform.

---

## Component Architecture

```
frontend/src/components/
├── common/              # Shared utility components
├── layout/              # App layout and navigation
├── dashboard/           # Dashboard widgets
├── trading/             # Trading interface components
├── charts/              # Charting components
├── backtest/            # Backtest visualization
├── hybrid-bot/          # Bot management components
├── monitoring/          # System monitoring
├── orderbook/           # Order book display
└── orders/              # Order management
```

---

## Common Components

### BrokerStatusIndicator
**Path:** `components/common/BrokerStatusIndicator.tsx`

Real-time broker connection status indicator with popup details.

**Features:**
- Shows connected broker count in header (e.g., "1/4 connected")
- Clickable popup with detailed broker status
- Blinking/pulsing animation for connected brokers
- Auto-refresh every 30 seconds
- Uses auth store for API authentication

**Props:** None (self-contained)

**Usage:**
```tsx
import BrokerStatusIndicator from '@/components/common/BrokerStatusIndicator';

<BrokerStatusIndicator />
```

---

### ErrorBoundary
**Path:** `components/common/ErrorBoundary.tsx`

Error boundary wrapper for graceful error handling.

**Props:**
| Prop | Type | Description |
|------|------|-------------|
| `children` | ReactNode | Components to wrap |
| `fallback` | ReactNode | Optional fallback UI |

**Usage:**
```tsx
<ErrorBoundary fallback={<div>Something went wrong</div>}>
  <MyComponent />
</ErrorBoundary>
```

---

### LoadingSkeleton
**Path:** `components/common/LoadingSkeleton.tsx`

Animated loading placeholder for async content.

**Props:**
| Prop | Type | Default | Description |
|------|------|---------|-------------|
| `width` | string/number | '100%' | Skeleton width |
| `height` | string/number | '20px' | Skeleton height |
| `variant` | 'text'/'rect'/'circle' | 'rect' | Shape variant |
| `animation` | 'pulse'/'wave' | 'pulse' | Animation type |

---

### MockDataToggle
**Path:** `components/common/MockDataToggle.tsx`

Development toggle for switching between real and mock data.

**Features:**
- Persists preference to localStorage
- Shows current data source
- Only visible in development mode

---

## Layout Components

### Layout
**Path:** `components/layout/Layout.tsx`

Main application layout with sidebar navigation.

**Features:**
- Permanent drawer with navigation menu
- App bar with header content
- Route-based active menu highlighting
- Responsive design

**Menu Items:**
- 🏠 Home
- 🤖 My Bots
- 📚 Marketplace
- 📊 Backtest
- 💾 Data Mgmt
- ⚙️ Settings

---

### Header
**Path:** `components/layout/Header.tsx`

Application header with status indicators.

**Features:**
- System health status chip (LIVE/PARTIAL/OFFLINE)
- BrokerStatusIndicator integration
- Notification badge
- User menu with avatar
- Auto-refresh health check (15 seconds)

**Animations:**
- Pulsing animation for online status
- Color-coded status chips (green/amber/red)

---

## Dashboard Components

### HFTDashboard
**Path:** `components/dashboard/HFTDashboard.tsx`

Main high-frequency trading dashboard.

**Features:**
- Grid-based widget layout
- Real-time data updates
- Customizable widget arrangement

---

### MarketDataPanel
**Path:** `components/dashboard/MarketDataPanel.tsx`

Real-time market data display panel.

**Features:**
- Live price updates via WebSocket
- Change indicators (up/down arrows)
- Volume display
- Multiple instrument support

---

### OrderBookVisualization
**Path:** `components/dashboard/OrderBookVisualization.tsx`

Visual order book with depth chart.

**Props:**
| Prop | Type | Default | Description |
|------|------|---------|-------------|
| `instrument` | string | - | Symbol to display |
| `depth` | number | 10 | Number of price levels |

**Features:**
- Bid/ask visualization
- Depth chart
- Real-time updates
- Color-coded price levels

---

### OrderManagement
**Path:** `components/dashboard/OrderManagement.tsx`

Order placement and management interface.

**Features:**
- Order entry form
- Pending orders table
- Order modification
- Cancel functionality

---

### PNLPanel
**Path:** `components/dashboard/PNLPanel.tsx`

Profit & Loss tracking panel.

**Features:**
- Realized P&L
- Unrealized P&L
- Total P&L
- Day P&L
- Color-coded values

---

### RiskManagementPanel
**Path:** `components/dashboard/RiskManagementPanel.tsx`

Risk metrics and limit monitoring.

**Features:**
- Current risk exposure
- Daily loss limit tracking
- Position limits
- Warning indicators

---

### TerminalLogs
**Path:** `components/dashboard/TerminalLogs.tsx`

Real-time log streaming terminal.

**Features:**
- WebSocket-based log streaming
- Log level filtering
- Search functionality
- Auto-scroll with toggle
- Copy to clipboard

---

## Trading Components

### AdvancedOrderPanel
**Path:** `components/trading/AdvancedOrderPanel.tsx`

Advanced order entry form.

**Props:**
| Prop | Type | Description |
|------|------|-------------|
| `instrument` | string | Selected instrument |
| `currentPrice` | number | Current market price |
| `showQuickOrder` | boolean | Show quick order buttons |
| `showTemplates` | boolean | Show order templates |
| `onOrderPlace` | function | Order callback |

**Features:**
- Market/Limit/Stop orders
- Bracket orders
- Order templates
- Quick order buttons
- Position sizing calculator

---

### MarketWatch
**Path:** `components/trading/MarketWatch.tsx`

Watchlist with live prices.

**Features:**
- Multiple watchlists
- Add/remove instruments
- Real-time price updates
- Sorting and filtering
- Quick order from watchlist

---

### MarketDepth
**Path:** `components/trading/MarketDepth.tsx`

Level 2 market depth display.

**Props:**
| Prop | Type | Default | Description |
|------|------|---------|-------------|
| `instrument` | string | - | Symbol |
| `depth` | number | 20 | Price levels |

**Features:**
- Bid/ask columns
- Quantity at each level
- Total bid/ask volume
- Spread display

---

### TimeAndSales
**Path:** `components/trading/TimeAndSales.tsx`

Tick-by-tick trade data.

**Features:**
- Recent trades list
- Time, price, quantity
- Trade direction indicator
- Auto-scroll

---

## Chart Components

### AdvancedTradingChart
**Path:** `components/charts/AdvancedTradingChart.tsx`

TradingView-style professional chart.

**Props:**
| Prop | Type | Default | Description |
|------|------|---------|-------------|
| `instrument` | string | - | Symbol to chart |
| `height` | number | 400 | Chart height |

**Features:**
- Candlestick chart
- Multiple timeframes
- Technical indicators
- Drawing tools
- Real-time updates
- Lightweight Charts library

---

## Backtest Components

### EquityCurveChart
**Path:** `components/backtest/EquityCurveChart.tsx`

Backtest equity curve visualization.

**Props:**
| Prop | Type | Description |
|------|------|-------------|
| `data` | EquityPoint[] | Equity curve data |
| `showPercentage` | boolean | Toggle % vs absolute |

**Features:**
- Canvas-based rendering
- Value/percentage toggle
- Summary statistics
- Max drawdown highlighting

---

### PerformanceMetrics
**Path:** `components/backtest/PerformanceMetrics.tsx`

Backtest performance statistics.

**Props:**
| Prop | Type | Description |
|------|------|-------------|
| `metrics` | BacktestMetrics | Performance data |

**Metrics Displayed:**
- Total P&L
- Win Rate
- Sharpe Ratio
- Max Drawdown
- Profit Factor
- Average Trade

---

### TradeList
**Path:** `components/backtest/TradeList.tsx`

Historical trade table.

**Features:**
- Sortable columns
- Filter by profit/loss
- Search by instrument
- Pagination
- Export functionality
- Trade summary stats

---

## Bot Management Components

### BotCard
**Path:** `components/hybrid-bot/bots/BotCard.tsx`

Bot summary card for dashboard.

**Props:**
| Prop | Type | Description |
|------|------|-------------|
| `bot` | Bot | Bot data |
| `onStart` | function | Start callback |
| `onStop` | function | Stop callback |
| `onEdit` | function | Edit callback |

**Features:**
- Status indicator
- P&L display
- Quick actions
- Performance sparkline

---

### BotCreationWizard
**Path:** `components/hybrid-bot/bots/BotCreationWizard.tsx`

Step-by-step bot creation.

**Steps:**
1. Strategy selection
2. Configuration
3. Capital allocation
4. Risk parameters
5. Review & create

---

### BotPerformanceChart
**Path:** `components/hybrid-bot/bots/BotPerformanceChart.tsx`

Bot performance visualization.

**Features:**
- Equity curve
- Trade markers
- Drawdown chart
- Period comparison

---

### StrategyCard
**Path:** `components/hybrid-bot/marketplace/StrategyCard.tsx`

Strategy marketplace item.

**Props:**
| Prop | Type | Description |
|------|------|-------------|
| `strategy` | Strategy | Strategy data |
| `onDeploy` | function | Deploy callback |

**Features:**
- Strategy description
- Performance metrics
- Risk rating
- Deploy button

---

## Monitoring Components

### MetricsDashboard
**Path:** `components/monitoring/MetricsDashboard.tsx`

Prometheus metrics display.

**Features:**
- Real-time metrics
- Charts for key metrics
- Alert indicators
- Refresh control

---

### Terminal
**Path:** `components/monitoring/Terminal.tsx`

System terminal emulator.

**Features:**
- Command input
- Output display
- Command history
- Tab completion

---

## State Management (Zustand)

### authStore
**Path:** `stores/authStore.ts`

Authentication state management.

```typescript
interface AuthState {
  user: User | null;
  token: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  setUser: (user: User) => void;
  setTokens: (token: string, refreshToken: string) => void;
  logout: () => void;
}
```

---

## Hooks

### useWebSocket
**Path:** `hooks/useWebSocket.ts`

WebSocket connection management.

```typescript
const { data, isConnected, error, send } = useWebSocket(url, options);
```

---

### useTradingShortcuts
**Path:** `hooks/useTradingShortcuts.ts`

Keyboard shortcuts for trading.

**Default Shortcuts:**
- `Ctrl+R` - Refresh
- `Ctrl+/` - Focus search
- `Ctrl+B` - Buy
- `Ctrl+S` - Sell

---

### useWindowSize
**Path:** `hooks/useWindowSize.ts`

Responsive window size tracking.

```typescript
const { width, height } = useWindowSize();
```

---

## Styling

### Theme
**Path:** `theme.ts`

Material-UI theme customization.

**Colors:**
- Primary: Green (#00ff00)
- Background: Dark (#0a0a0a)
- Paper: Dark gray (#1a1a1a)
- Text: White (#ffffff)

### Animations

Custom keyframe animations:
- `pulse` - Pulsing effect for status indicators
- `blink` - Blinking effect with box-shadow
- `spin` - Spinning animation for loading

---

## Best Practices

### Component Guidelines
1. Use TypeScript for all components
2. Implement error boundaries for critical components
3. Use Suspense with lazy loading for pages
4. Memoize expensive computations
5. Clean up subscriptions in useEffect

### Performance
1. Use React.memo for expensive renders
2. Virtualize long lists
3. Debounce user inputs
4. Throttle WebSocket updates

### Accessibility
1. Use semantic HTML elements
2. Include ARIA labels
3. Support keyboard navigation
4. Test with screen readers

---

## Adding New Components

1. Create component file in appropriate directory
2. Define TypeScript interfaces for props
3. Implement error handling
4. Add to parent component/page
5. Document in this file
6. Add unit tests

**Template:**
```tsx
import React from 'react';
import { Box } from '@mui/material';

interface MyComponentProps {
  // Define props
}

export default function MyComponent({ ...props }: MyComponentProps) {
  return (
    <Box>
      {/* Component content */}
    </Box>
  );
}
```
