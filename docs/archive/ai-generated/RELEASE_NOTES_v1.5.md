> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Chetak HFT Algo - Release Notes v1.5.0

**Release Date**: January 24, 2026  
**Codename**: Phoenix  
**Status**: Production-Ready (95%)

---

## Overview

Version 1.5.0 brings significant improvements to the Chetak HFT Algo trading system, focusing on real-time capabilities, advanced trading UI, portfolio analytics, and production hardening.

---

## New Features

### Real-time Bot WebSocket

A full WebSocket implementation for real-time bot updates:

- **Endpoint**: `/api/v1/bots/ws`
- **Features**:
  - Subscribe to specific bot or all bots
  - Real-time status changes
  - P&L updates
  - Trade notifications
  - Error alerts

**Usage (Frontend)**:
```typescript
import { useBotRealtime } from './hooks/useBotRealtime';

function BotDashboard() {
  const { connected, lastUpdate, subscribe, unsubscribe } = useBotRealtime({
    botId: 123,
    onUpdate: (bot) => console.log('Bot updated:', bot),
    onStatusChange: (botId, status) => console.log('Status changed:', status),
    onTrade: (botId, trade) => console.log('New trade:', trade),
  });
}
```

### Enhanced Chart Endpoints

Full chart visualization API:

| Endpoint | Description |
|----------|-------------|
| `GET /charts/strategy/{id}` | OHLCV + indicators + trades |
| `GET /charts/backtest/{id}` | Equity curve, drawdown, trades |
| `GET /charts/live/{id}` | Real-time chart data |
| `GET /charts/instruments` | Available instruments |

**Response includes**:
- Candlestick data (OHLCV)
- Technical indicators (SMA, RSI, MACD, Bollinger Bands)
- Trade markers
- Period information

### Advanced Order Forms

#### Quick Order Panel
- Real API integration
- Broker status indicator
- Quantity presets (1, 5, 10, 25, 50, 100)
- Order type: Market/Limit
- Product type: MIS/CNC/NRML
- Emergency stop all with confirmation

#### Bracket Order Form
- Entry + Stop Loss + Target
- Visual risk/reward bar
- R:R ratio calculation
- Risk warnings for poor setups
- Symbol autocomplete

#### Cover Order Form (NEW)
- Entry + Stop Loss orders
- Risk analysis display
- High risk warnings

### Portfolio Analytics

Enhanced analytics dashboard with:

- **Equity Curve Chart** - With benchmark comparison
- **Drawdown Analysis** - Visual drawdown chart
- **Daily P&L** - Bar chart with win/loss coloring
- **Bot Attribution** - Pie chart and table
- **Key Metrics**: Total P&L, ROI, Win Rate, Sharpe Ratio, Max Drawdown
- **Risk Assessment** - Visual health indicators

### Trade Analytics (NEW)

Comprehensive trade analysis:

- Trade distribution by time of day
- Win/Loss distribution pie chart
- Hourly P&L chart
- Best/Worst trade cards
- Metrics: Profit Factor, Expectancy, Avg Win/Loss
- Trade statistics summary

### AlertManager Integration

Production monitoring integration:

- **AlertManager Configuration**:
  - Multiple receivers (critical, warning, trading, bot alerts)
  - Inhibition rules
  - Routing by severity and category
  
- **Webhook Endpoint**: `/api/v1/notifications/alertmanager`
  - Receives AlertManager webhooks
  - Forwards to Telegram
  - Severity-based emoji formatting
  - Structured logging

---

## Improvements

### TypeScript Strict Mode

Enabled strict TypeScript checking:
- `strict: true`
- `noImplicitAny: true`
- `strictNullChecks: true`
- `noUnusedLocals: true`
- `noUnusedParameters: true`
- `noImplicitReturns: true`

### Mobile Responsiveness

New responsive CSS with support for:
- Mobile (< 600px)
- Tablet (600-900px)
- Desktop (900px+)

Features:
- Touch-friendly targets
- Horizontal scroll for tables
- Stacked layouts on small screens
- Safe area insets for notched devices
- Print styles

### Test Coverage

New test suites:
- `QuickOrderPanel.test.tsx` - Order panel tests
- `BracketOrderForm.test.tsx` - Bracket order tests
- `PortfolioAnalytics.test.tsx` - Analytics tests
- `useBotRealtime.test.ts` - WebSocket hook tests
- `test_charts_api.py` - Charts API tests
- `test_alertmanager_webhook.py` - AlertManager tests

---

## API Changes

### New Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| WS | `/api/v1/bots/ws` | Bot WebSocket |
| GET | `/api/v1/charts/strategy/{id}` | Strategy chart |
| GET | `/api/v1/charts/backtest/{id}` | Backtest chart |
| GET | `/api/v1/charts/live/{id}` | Live chart |
| GET | `/api/v1/charts/instruments` | Available instruments |
| POST | `/api/v1/notifications/alertmanager` | AlertManager webhook |

### Enhanced Endpoints

| Endpoint | Changes |
|----------|---------|
| `GET /bots/{id}/logs` | Added level & since filters |

---

## Frontend Changes

### New Components

- `CoverOrderForm.tsx` - Cover order form
- `TradeAnalytics.tsx` - Trade analytics component
- `bot_websocket.py` - Backend WebSocket handler

### Enhanced Components

- `QuickOrderPanel.tsx` - Full API integration
- `BracketOrderForm.tsx` - R:R visualization
- `PortfolioAnalytics.tsx` - Charts & metrics
- `OrderTemplates.tsx` - Fixed imports

### New Files

- `frontend/src/styles/responsive.css` - Mobile styles
- `frontend/src/__tests__/components/QuickOrderPanel.test.tsx`
- `frontend/src/__tests__/components/BracketOrderForm.test.tsx`
- `frontend/src/__tests__/components/PortfolioAnalytics.test.tsx`
- `frontend/src/__tests__/hooks/useBotRealtime.test.ts`

---

## Configuration Changes

### tsconfig.json

```json
{
  "compilerOptions": {
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noImplicitAny": true,
    "strictNullChecks": true,
    "noImplicitReturns": true
  }
}
```

### alertmanager.yml

Enhanced with:
- Multiple receivers
- Trading-specific routing
- Bot alert handling
- Inhibition rules
- Webhook integration

---

## Statistics

| Metric | Value |
|--------|-------|
| Lines Added | ~3,500 |
| New Components | 5 |
| New Tests | 6 files |
| Files Modified | 15+ |

---

## Upgrade Notes

### From v1.4.x

1. **TypeScript**: Run `npm run typecheck` to check for any type errors
2. **Styles**: Import `responsive.css` is automatic via `main.tsx`
3. **AlertManager**: Update `alertmanager.yml` with new configuration
4. **Tests**: Run `npm test` to verify all tests pass

### Breaking Changes

None. All changes are backward compatible.

---

## Known Issues

1. Chart data uses mock generation when no historical data available
2. Trade analytics uses simulated hourly data

---

## Coming in v1.6.0

- TradingView chart integration
- Visual strategy builder
- Advanced order types (GTT, Iceberg, TWAP)
- Enhanced mobile app experience
- Backtesting improvements

---

**Chetak HFT Algo v1.5.0 - Production Ready!** 🏇⚡
