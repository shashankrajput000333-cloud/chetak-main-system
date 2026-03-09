# Frontend V2 Phase 2: Strategy Manager + Risk Monitor + Analytics + Journal

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build the Strategy Manager (list + detail with trade chart), Risk Monitor (kill switch + VaR + OTR), Analytics (P&L attribution + monthly heatmap), and Journal pages for the autonomous trading command center.

**Architecture:** Feature-module pattern — each page lives in `src/features/<name>/` with local components. Pages consume existing Zustand stores + TanStack Query for server data. Strategy trade chart uses TradingView Lightweight Charts v5. All grids use the existing BaseGrid (AG Grid) wrapper. Pages are lazy-loaded via the existing tab system in app-shell.tsx.

**Tech Stack:** React 19, TypeScript 5.7, TradingView Lightweight Charts 5, Recharts 2.15, AG Grid 32, Zustand 5, TanStack Query 5, Vitest 3 + RTL 16, MSW 2.

**Base Path:** `services/frontend-v2/src/`

---

## Prerequisites

Before starting, verify Phase 1 is healthy:
```bash
cd services/frontend-v2
npm run type-check   # 0 errors
npm test             # 37 tests pass
npm run build        # clean build
```

---

## Task 1: Extend Types to Match Backend API

**Files:**
- Modify: `src/types/strategy.ts`
- Modify: `src/types/risk.ts`
- Modify: `src/types/api.ts`
- Create: `src/types/journal.ts`
- Create: `src/types/analytics.ts`

**Step 1: Update strategy types**

The existing `Strategy` interface is close but the backend returns slightly different field names. Update to match:

```typescript
// src/types/strategy.ts — REPLACE entire file
export interface Strategy {
  id: string;
  strategy_id: string;
  name: string;
  type: string;
  strategy_type: string;
  symbols: string[];
  parameters: Record<string, unknown>;
  params: Record<string, unknown>;
  enabled: boolean;
  is_active: boolean;
  max_position_size: number;
  risk_budget: number;
  created_at: number;
  updated_at: number;
}

export interface StrategyMetrics {
  strategy_id: string;
  total_pnl: number;
  win_rate: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  active_positions: number;
  sharpe_ratio?: number;
  max_drawdown?: number;
  avg_holding_time?: number;
  avg_pnl?: number;
}

export interface StrategyStatus {
  strategy_id: string;
  status: "running" | "paused" | "error" | "stopped";
  message?: string;
  today_pnl?: number;
  today_trades?: number;
}

export interface StrategyCreate {
  name: string;
  strategy_type: string;
  symbols: string[];
  params?: Record<string, unknown>;
  risk_budget?: number;
  max_position_size?: number;
}

export interface StrategyUpdate {
  name?: string;
  params?: Record<string, unknown>;
  risk_budget?: number;
  enabled?: boolean;
}

export interface StrategyVersion {
  version: number;
  parameters: Record<string, unknown>;
  change_reason: string;
  created_at: string;
}
```

**Step 2: Update risk types**

```typescript
// src/types/risk.ts — REPLACE entire file
export interface KillSwitchState {
  triggered: boolean;
  reason: string;
  triggered_at: string | null;
  triggered_by: string | null;
}

export interface KillSwitchStatus {
  is_active: boolean;
  state: string;
  triggered_by: string;
  triggered_at_ms: number;
  reason: string;
  history: KillSwitchEvent[];
}

export interface KillSwitchEvent {
  state: string;
  triggered_by: string;
  reason: string;
  timestamp_ms: number;
  cancelled_orders: number;
}

export interface RiskMetrics {
  daily_pnl: number;
  daily_loss_limit: number;
  otr_current: number;
  otr_limit: number;
  max_drawdown: number;
  var_95: number;
  positions_count: number;
  total_exposure: number;
}

export interface VaRResponse {
  var_95: number;
  var_99: number;
  cvar_95: number;
  cvar_99: number;
  portfolio_value: number;
  method: string;
}

export interface ConcentrationResponse {
  hhi: number;
  is_concentrated: boolean;
  entries: ConcentrationEntry[];
}

export interface ConcentrationEntry {
  symbol: string;
  sector: string;
  weight_pct: number;
  value: number;
}

export interface CorrelationResponse {
  pairs: CorrelationPair[];
  high_correlation_count: number;
}

export interface CorrelationPair {
  symbol_a: string;
  symbol_b: string;
  correlation: number;
}
```

**Step 3: Create analytics types**

```typescript
// src/types/analytics.ts — NEW file
export interface AttributionResponse {
  total_pnl: number;
  total_trades: number;
  win_rate: number;
  sharpe_ratio: number;
  by_strategy: StrategyAttribution[];
  by_symbol: SymbolAttribution[];
}

export interface StrategyAttribution {
  strategy_id: string;
  pnl: number;
  trade_count: number;
  win_rate: number;
}

export interface SymbolAttribution {
  symbol: string;
  pnl: number;
  trade_count: number;
}

export interface MonthlyPnLResponse {
  entries: MonthlyEntry[];
  best_month_pnl: number;
  worst_month_pnl: number;
}

export interface MonthlyEntry {
  year: number;
  month: number;
  pnl: number;
  return_pct: number;
  trade_count: number;
}

export interface ByStrategyResponse {
  strategies: ByStrategyEntry[];
}

export interface ByStrategyEntry {
  strategy_id: string;
  total_pnl: number;
  trade_count: number;
  win_rate: number;
  sharpe: number;
  max_drawdown_pct: number;
}

export interface PerformanceData {
  dates: string[];
  equity_curve: number[];
  daily_returns: number[];
  drawdown: number[];
}
```

**Step 4: Create journal types**

```typescript
// src/types/journal.ts — NEW file
export interface JournalEntry {
  id: number;
  user_id: number;
  order_id: string | null;
  strategy_id: string | null;
  title: string;
  body: string;
  tags: string[];
  sentiment: "bullish" | "bearish" | "neutral";
  created_at: string;
  updated_at: string;
}

export interface JournalEntryCreate {
  title: string;
  body?: string;
  order_id?: string | null;
  strategy_id?: string | null;
  tags?: string[];
  sentiment?: "bullish" | "bearish" | "neutral";
}

export interface JournalEntryUpdate {
  title?: string;
  body?: string;
  tags?: string[];
  sentiment?: "bullish" | "bearish" | "neutral";
}
```

**Step 5: Update api.ts DashboardSummary to match backend**

The existing `DashboardSummary` in `src/types/api.ts` needs field alignment with backend response. Update the interface fields to match what `/dashboard/summary` actually returns:

```typescript
// In src/types/api.ts, update DashboardSummary to:
export interface DashboardSummary {
  total_strategies: number;
  active_strategies: number;
  total_orders_today: number;
  open_orders: number;
  filled_orders: number;
  total_positions: number;
  total_realized_pnl: number;
  total_pnl: number;        // alias for compat
  equity: number;
  margin_used: number;
  margin_available: number;
  kill_switch_active: boolean;
  kill_switch_reason: string;
  market_session: string;
  timestamp_ms: number;
}
```

**Step 6: Run type-check**

```bash
npm run type-check
```
Expected: 0 errors (these are type-only files with no imports that would break)

**Step 7: Commit**

```bash
git add services/frontend-v2/src/types/
git commit -m "feat(frontend-v2): extend types for Phase 2 — strategy, risk, analytics, journal"
```

---

## Task 2: Extend API Endpoints

**Files:**
- Modify: `src/api/endpoints/strategies.ts`
- Modify: `src/api/endpoints/risk.ts`
- Modify: `src/api/endpoints/analytics.ts`
- Create: `src/api/endpoints/journal.ts`

**Step 1: Update strategies API with create/update types**

```typescript
// src/api/endpoints/strategies.ts — add imports + new methods
import { apiClient } from "../client";
import type { Strategy, StrategyMetrics, StrategyCreate, StrategyUpdate, StrategyVersion } from "@/types/strategy";
import type { ApiResponse } from "@/types/api";

export const strategiesApi = {
  list: () => apiClient.get<ApiResponse<Strategy[]>>("/strategies"),
  get: (id: string) => apiClient.get<ApiResponse<Strategy>>(`/strategies/${id}`),
  create: (data: StrategyCreate) => apiClient.post<ApiResponse<Strategy>>("/strategies", data),
  update: (id: string, data: StrategyUpdate) => apiClient.patch<ApiResponse<Strategy>>(`/strategies/${id}`, data),
  enable: (id: string) => apiClient.post<ApiResponse<Strategy>>(`/strategies/${id}/enable`),
  disable: (id: string) => apiClient.post<ApiResponse<Strategy>>(`/strategies/${id}/disable`),
  metrics: (id: string) => apiClient.get<ApiResponse<StrategyMetrics>>(`/strategies/${id}/metrics`),
  versions: (id: string) => apiClient.get<ApiResponse<StrategyVersion[]>>(`/strategies/${id}/versions`),
  delete: (id: string) => apiClient.delete(`/strategies/${id}`),
};
```

**Step 2: Extend risk API with VaR, concentration, correlations**

```typescript
// src/api/endpoints/risk.ts — replace entire file
import { apiClient } from "../client";
import type { ApiResponse } from "@/types/api";
import type {
  KillSwitchStatus,
  RiskMetrics,
  VaRResponse,
  ConcentrationResponse,
  CorrelationResponse,
} from "@/types/risk";

export const riskApi = {
  getKillSwitch: () => apiClient.get<ApiResponse<KillSwitchStatus>>("/risk/kill-switch/status"),
  activateKillSwitch: (reason: string, pin: string) =>
    apiClient.post<ApiResponse<KillSwitchStatus>>("/risk/kill-switch/activate", { reason, pin }),
  resetKillSwitch: (pin: string) =>
    apiClient.post<ApiResponse<KillSwitchStatus>>("/risk/kill-switch/deactivate", { pin }),
  getRiskMetrics: () => apiClient.get<ApiResponse<RiskMetrics>>("/risk/metrics"),
  getVaR: (lookbackDays = 252) =>
    apiClient.get<ApiResponse<VaRResponse>>("/risk/var", { params: { lookback_days: lookbackDays } }),
  getConcentration: () => apiClient.get<ApiResponse<ConcentrationResponse>>("/risk/concentration"),
  getCorrelations: () => apiClient.get<ApiResponse<CorrelationResponse>>("/risk/correlations"),
  haltStrategy: (id: string, reason: string, pin: string) =>
    apiClient.post(`/risk/strategies/${id}/halt`, { reason, pin }),
  resumeStrategy: (id: string, pin: string) =>
    apiClient.post(`/risk/strategies/${id}/resume`, { pin }),
};
```

**Step 3: Update analytics API with proper response types**

```typescript
// src/api/endpoints/analytics.ts — replace entire file
import { apiClient } from "../client";
import type { ApiResponse } from "@/types/api";
import type {
  AttributionResponse,
  MonthlyPnLResponse,
  ByStrategyResponse,
  PerformanceData,
} from "@/types/analytics";

export const analyticsApi = {
  getAttribution: (startDate?: string, endDate?: string) =>
    apiClient.get<ApiResponse<AttributionResponse>>("/analytics/attribution", {
      params: { start_date: startDate, end_date: endDate },
    }),
  getMonthlyPnL: () => apiClient.get<ApiResponse<MonthlyPnLResponse>>("/analytics/monthly"),
  getByStrategy: () => apiClient.get<ApiResponse<ByStrategyResponse>>("/analytics/by-strategy"),
  getPerformance: (period?: string) =>
    apiClient.get<ApiResponse<PerformanceData>>("/analytics/performance", {
      params: { period },
    }),
};
```

**Step 4: Create journal API**

```typescript
// src/api/endpoints/journal.ts — NEW file
import { apiClient } from "../client";
import type { ApiResponse } from "@/types/api";
import type { JournalEntry, JournalEntryCreate, JournalEntryUpdate } from "@/types/journal";

export const journalApi = {
  list: (params?: { strategy_id?: string; tag?: string; limit?: number }) =>
    apiClient.get<ApiResponse<JournalEntry[]>>("/journal", { params }),
  get: (id: number) => apiClient.get<ApiResponse<JournalEntry>>(`/journal/${id}`),
  create: (data: JournalEntryCreate) => apiClient.post<ApiResponse<JournalEntry>>("/journal", data),
  update: (id: number, data: JournalEntryUpdate) =>
    apiClient.patch<ApiResponse<JournalEntry>>(`/journal/${id}`, data),
  delete: (id: number) => apiClient.delete(`/journal/${id}`),
};
```

**Step 5: Run type-check**

```bash
npm run type-check
```
Expected: 0 errors

**Step 6: Commit**

```bash
git add services/frontend-v2/src/api/endpoints/ services/frontend-v2/src/types/
git commit -m "feat(frontend-v2): extend API layer for strategies, risk, analytics, journal"
```

---

## Task 3: Strategy List Page

**Files:**
- Create: `src/features/strategies/strategies-page.tsx`
- Create: `src/features/strategies/components/strategy-card.tsx`

**Step 1: Create strategy card component**

A compact card for each strategy showing key metrics and status. Used in a responsive grid layout.

```typescript
// src/features/strategies/components/strategy-card.tsx
// Props: strategy: Strategy, metrics?: StrategyMetrics, status?: StrategyStatus
// Features:
//   - Status dot (running=green, paused=yellow, error=red, stopped=gray)
//   - Strategy name + type badge
//   - Symbols list (truncated)
//   - Metrics row: Total P&L, Win Rate, Total Trades
//   - Today's P&L from StrategyStatus (if available via WS)
//   - Enable/Disable toggle (Switch component from shadcn)
//   - Click handler → opens StrategyDetail tab
// Uses: formatPnL, formatPercent, formatCompact from @/lib/formatters
// Uses: Badge, Card, Switch from @/components/ui/
```

Key implementation details:
- Enable/disable uses `strategiesApi.enable()`/`strategiesApi.disable()` with optimistic update
- Invalidate TanStack Query cache on toggle: `queryClient.invalidateQueries({ queryKey: ["strategies"] })`
- Status comes from `useTradingStore.strategyStatuses` Map (populated via WebSocket)
- Click card → `openStrategy(strategy.id, strategy.name)` from `useTab()` hook

**Step 2: Create strategies list page**

```typescript
// src/features/strategies/strategies-page.tsx
// Default export: StrategiesPage
// Layout:
//   - Header: "Strategies" + Create Strategy button
//   - Summary bar: total strategies, active count, total P&L across all
//   - Responsive grid (3 cols desktop, 2 tablet, 1 mobile) of StrategyCards
//   - Empty state if no strategies
// Data:
//   - useQuery("strategies", strategiesApi.list) → Strategy[]
//   - useQuery("strategies-metrics", parallel fetch all metrics) — optional, can be lazy
//   - strategyStatuses from useTradingStore (WebSocket updates)
// Interactions:
//   - Click card → openStrategy tab
//   - Toggle switch → enable/disable
//   - Create button → opens dialog (Task 7)
```

Key implementation:
- Fetch strategy list with `useQuery({ queryKey: ["strategies"], queryFn: () => strategiesApi.list().then(r => r.data.data) })`
- Metrics fetched per-strategy only when visible (or batch with `Promise.all`)
- Skeleton loading state using existing `LoadingSkeleton`
- Search/filter bar: text search on name/type/symbols

**Step 3: Run type-check**

```bash
npm run type-check
```

**Step 4: Commit**

```bash
git add services/frontend-v2/src/features/strategies/
git commit -m "feat(frontend-v2): strategy list page with strategy cards"
```

---

## Task 4: Strategy Detail Page

**Files:**
- Create: `src/features/strategies/strategy-detail-page.tsx`
- Create: `src/features/strategies/components/strategy-info-panel.tsx`
- Create: `src/features/strategies/components/strategy-metrics-panel.tsx`

**Step 1: Create strategy info panel**

```typescript
// src/features/strategies/components/strategy-info-panel.tsx
// Props: strategy: Strategy
// Shows:
//   - Strategy name, type badge, enabled badge
//   - Symbols list (each clickable to set linkedSymbol)
//   - Parameters table (key-value from strategy.parameters)
//   - Max position size, risk budget
//   - Created/updated timestamps
//   - Edit button → opens StrategyForm dialog (Task 7)
//   - Enable/Disable toggle
//   - Halt/Resume buttons (with PIN confirmation via EmergencyClose-style dialog)
```

**Step 2: Create strategy metrics panel**

```typescript
// src/features/strategies/components/strategy-metrics-panel.tsx
// Props: strategyId: string
// Fetches: useQuery(["strategy-metrics", id], strategiesApi.metrics)
// Shows 6 metric cards in 2x3 grid:
//   - Total P&L (formatPnL, colored)
//   - Win Rate (formatPercent, progress bar)
//   - Total Trades
//   - Winning / Losing trades
//   - Active Positions
//   - Sharpe Ratio (if available)
```

**Step 3: Create strategy detail page**

```typescript
// src/features/strategies/strategy-detail-page.tsx
// Props: params: { strategyId: string; strategyName?: string }
// Layout (top to bottom):
//   - Header: strategy name + status dot + back-to-list button
//   - Two columns (60/40 split):
//     Left: Strategy Trade Chart (Task 5) — candlesticks + entry/exit markers
//     Right: StrategyInfoPanel + StrategyMetricsPanel (stacked)
//   - Below: Tabbed section (shadcn Tabs):
//     - "Orders" tab: OrdersGrid filtered by strategy_id
//     - "Signals" tab: SignalsGrid filtered by strategy_id
//     - "Versions" tab: Version history table
// Data:
//   - useQuery(["strategy", id], strategiesApi.get)
//   - Orders/signals filtered from useTradingStore by strategy_id
//   - Candles from useQuery(["candles", symbol, timeframe], marketDataApi.getCandles)
```

Key details:
- Page receives `params.strategyId` from the tab system
- The "Back to Strategies" button: `openTab(TabType.Strategies)`
- Chart symbol comes from `strategy.symbols[0]` (primary traded symbol)
- Strategy detail tabs use `strategy-detail:{strategyId}` as tab ID (already supported by `makeTabId`)

**Step 4: Run type-check**

```bash
npm run type-check
```

**Step 5: Commit**

```bash
git add services/frontend-v2/src/features/strategies/
git commit -m "feat(frontend-v2): strategy detail page with info and metrics panels"
```

---

## Task 5: Strategy Trade Chart (TradingView Lightweight Charts)

**Files:**
- Create: `src/components/charts/strategy-trade-chart.tsx`
- Create: `src/components/charts/chart-toolbar.tsx`

**Step 1: Create chart toolbar**

```typescript
// src/components/charts/chart-toolbar.tsx
// Props: timeframe, onTimeframeChange, symbol
// Renders: Row of timeframe buttons: 1m, 5m, 15m, 1h, 1D
// Active button highlighted with primary color
// Symbol display on the left
// Uses: Button from shadcn, cn() for active state
```

**Step 2: Create strategy trade chart**

This is the core visualization — a TradingView Lightweight Charts candlestick chart with trade entry/exit markers overlaid.

```typescript
// src/components/charts/strategy-trade-chart.tsx
// Props:
//   symbol: string            — e.g. "NSE:RELIANCE"
//   orders: Order[]           — filtered to this strategy
//   timeframe?: string        — default "5m"
//   height?: number           — default 400
//
// Implementation:
//   1. Container div with ref
//   2. createChart() on mount with dark theme colors from CSS vars
//   3. CandlestickSeries for price data
//   4. Markers for entry/exit:
//      - BUY filled orders → green arrowUp marker at fill time/price
//      - SELL filled orders → red arrowDown marker at fill time/price
//      - Marker text shows P&L if available
//   5. VolumeSeries as histogram (bottom, 20% height)
//   6. ChartToolbar for timeframe selection
//   7. Fetch candles: useQuery(["candles", symbol, timeframe])
//   8. Live tick overlay: useMarketData([symbol]) → update last candle
//   9. Cleanup: chart.remove() on unmount
//
// Chart theme (matches design tokens):
//   - background: var(--color-background) → '#0a0a0f'
//   - textColor: var(--color-text-secondary) → '#8b8fa3'
//   - gridLines: var(--color-surface-3) → '#222233'
//   - upColor: var(--color-profit) → '#00c853'
//   - downColor: var(--color-loss) → '#ff1744'
//   - crosshair: var(--color-text-muted) → '#4a4f6a'
//
// Marker creation from orders:
//   const markers = orders
//     .filter(o => o.status === "filled" && o.avg_fill_price > 0)
//     .map(o => ({
//       time: Math.floor(new Date(o.created_at).getTime() / 1000),
//       position: o.side === "BUY" ? "belowBar" : "aboveBar",
//       color: o.side === "BUY" ? "#00c853" : "#ff1744",
//       shape: o.side === "BUY" ? "arrowUp" : "arrowDown",
//       text: `${o.side} ${o.quantity}`,
//     }))
//     .sort((a, b) => a.time - b.time);
//   candleSeries.setMarkers(markers);
```

**Important**: TradingView Lightweight Charts v5 API:
- `createChart(container, options)` — creates chart instance
- `chart.addSeries(CandlestickSeries, options)` — v5 uses `addSeries` with series type
- `series.setData(candles)` — set initial candle data
- `series.setMarkers(markers)` — overlay trade markers
- `chart.timeScale().fitContent()` — auto-fit visible range
- `chart.remove()` — cleanup on unmount

Candle data must be in `{ time: number (unix seconds), open, high, low, close }` format.
The existing `Candle` type in `src/types/market.ts` already has this shape.

**Step 3: Run type-check**

```bash
npm run type-check
```

**Step 4: Commit**

```bash
git add services/frontend-v2/src/components/charts/
git commit -m "feat(frontend-v2): strategy trade chart with LW Charts + entry/exit markers"
```

---

## Task 6: Strategy Form Dialog

**Files:**
- Create: `src/features/strategies/components/strategy-form.tsx`

**Step 1: Create strategy form dialog**

```typescript
// src/features/strategies/components/strategy-form.tsx
// Props:
//   strategy?: Strategy           — if editing, prefills
//   open: boolean
//   onOpenChange: (open: boolean) => void
//
// Features:
//   - Dialog from shadcn with form inside
//   - Fields:
//     - Name (Input)
//     - Strategy Type (read-only if editing)
//     - Symbols (comma-separated Input, split on submit)
//     - Risk Budget (Input type="number")
//     - Max Position Size (Input type="number")
//     - Parameters (JSON textarea for advanced params)
//   - Create mode: calls strategiesApi.create()
//   - Edit mode: calls strategiesApi.update()
//   - On success: invalidate queries, close dialog, show toast
//   - Validation: name required, symbols required, risk_budget > 0
//   - Uses Dialog, Input, Label, Button from shadcn
//   - Uses toast from sonner
```

Implementation uses plain React state (no form library needed for 5 fields):
```typescript
const [name, setName] = useState(strategy?.name ?? "");
const [symbols, setSymbols] = useState(strategy?.symbols.join(", ") ?? "");
// etc.
```

**Step 2: Run type-check**

```bash
npm run type-check
```

**Step 3: Commit**

```bash
git add services/frontend-v2/src/features/strategies/components/strategy-form.tsx
git commit -m "feat(frontend-v2): strategy create/edit form dialog"
```

---

## Task 7: Risk Page — Kill Switch + Daily Loss

**Files:**
- Create: `src/features/risk/risk-page.tsx`
- Create: `src/features/risk/components/kill-switch-panel.tsx`
- Create: `src/features/risk/components/daily-loss-panel.tsx`
- Create: `src/features/risk/components/otr-gauge.tsx`

**Step 1: Create kill switch panel**

```typescript
// src/features/risk/components/kill-switch-panel.tsx
// Fetches: useQuery(["kill-switch"], riskApi.getKillSwitch)
// Shows:
//   - Large status indicator (green=safe, red=triggered)
//   - Kill switch state text
//   - Activate button (red, destructive) with PIN dialog
//   - Reset button (green, only shown when active) with PIN dialog
//   - History table: last 10 events (timestamp, triggered_by, reason, cancelled_orders)
// PIN verification: Uses existing EmergencyClose-style dialog pattern
//   - User types 4-digit PIN
//   - Calls riskApi.activateKillSwitch(reason, pin) or riskApi.resetKillSwitch(pin)
//   - On success: invalidate query, show toast
```

**Step 2: Create daily loss panel**

```typescript
// src/features/risk/components/daily-loss-panel.tsx
// Props: riskMetrics: RiskMetrics (from parent query)
// Shows:
//   - Daily P&L value (formatPnL, large text, colored)
//   - Daily loss limit (formatINR)
//   - Progress bar: |daily_pnl| / daily_loss_limit (green→yellow→red gradient)
//   - Warning threshold indicator at 80%
//   - Text: "₹X remaining before daily loss limit"
// Uses: Card from shadcn, Recharts BarChart for visual progress
```

**Step 3: Create OTR gauge**

```typescript
// src/features/risk/components/otr-gauge.tsx
// Props: riskMetrics: RiskMetrics
// Shows:
//   - OTR current value (large number)
//   - OTR limit (SEBI_OTR_LIMIT = 50 from constants)
//   - Circular/arc gauge or progress bar showing otr_current / otr_limit
//   - Color: green (<30), yellow (30-40), red (>40)
//   - Label: "Orders per second"
// Uses: Recharts RadialBarChart for gauge visualization
```

**Step 4: Create risk page layout**

```typescript
// src/features/risk/risk-page.tsx
// Default export: RiskPage
// Fetches:
//   - useQuery(["risk-metrics"], riskApi.getRiskMetrics, { refetchInterval: 5000 })
//   - Kill switch status (in KillSwitchPanel)
//   - VaR (in VaR section)
//   - Concentration + Correlations (in respective panels)
// Layout:
//   - Header: "Risk Monitor" + last updated timestamp
//   - Top row (3 cols): KillSwitchPanel | DailyLossPanel | OTRGauge
//   - Middle row (2 cols): VaR Display | Position Concentration
//   - Bottom row: Correlation Matrix
// Each section is a Card with CardHeader + CardContent
```

**Step 5: Run type-check**

```bash
npm run type-check
```

**Step 6: Commit**

```bash
git add services/frontend-v2/src/features/risk/
git commit -m "feat(frontend-v2): risk page with kill switch, daily loss, OTR gauge"
```

---

## Task 8: Risk Page — VaR + Concentration + Correlations

**Files:**
- Create: `src/features/risk/components/var-display.tsx`
- Create: `src/features/risk/components/concentration-chart.tsx`
- Create: `src/features/risk/components/correlation-table.tsx`

**Step 1: Create VaR display**

```typescript
// src/features/risk/components/var-display.tsx
// Fetches: useQuery(["var"], riskApi.getVaR)
// Shows:
//   - VaR 95% and 99% values (formatINR)
//   - CVaR (Expected Shortfall) 95% and 99%
//   - Portfolio value
//   - Method label
//   - 4-card grid layout within a Card
// Each value is a labeled stat with appropriate coloring (larger loss = more red)
```

**Step 2: Create concentration chart**

```typescript
// src/features/risk/components/concentration-chart.tsx
// Fetches: useQuery(["concentration"], riskApi.getConcentration)
// Shows:
//   - Recharts PieChart / donut of position weights
//   - HHI score with concentrated/diversified badge
//   - Table of entries: symbol, sector, weight%, value
//   - Warning badge if is_concentrated = true
// Uses: Recharts PieChart with Cell colors from design tokens
```

**Step 3: Create correlation table**

```typescript
// src/features/risk/components/correlation-table.tsx
// Fetches: useQuery(["correlations"], riskApi.getCorrelations)
// Shows:
//   - Table of correlation pairs: symbol_a, symbol_b, correlation
//   - Correlation value colored: >0.7 red, 0.3-0.7 yellow, <0.3 green
//   - High correlation count badge at top
//   - Sorted by absolute correlation descending
// Uses: Simple HTML table or BaseGrid
```

**Step 4: Run type-check + verify risk page renders**

```bash
npm run type-check
```

**Step 5: Commit**

```bash
git add services/frontend-v2/src/features/risk/components/
git commit -m "feat(frontend-v2): risk page VaR, concentration, correlation panels"
```

---

## Task 9: Analytics Page

**Files:**
- Create: `src/features/analytics/analytics-page.tsx`
- Create: `src/features/analytics/components/attribution-chart.tsx`
- Create: `src/features/analytics/components/monthly-heatmap.tsx`
- Create: `src/features/analytics/components/strategy-performance-table.tsx`

**Step 1: Create P&L attribution chart**

```typescript
// src/features/analytics/components/attribution-chart.tsx
// Props: data: AttributionResponse
// Shows:
//   - Summary stats: total P&L, total trades, win rate, sharpe
//   - Two Recharts BarCharts side by side:
//     Left: "By Strategy" — horizontal bars, P&L per strategy (colored green/red)
//     Right: "By Symbol" — horizontal bars, P&L per symbol
//   - Uses: Recharts BarChart, XAxis, YAxis, Tooltip, Bar, Cell
//   - Bar color: positive = --color-profit, negative = --color-loss
```

**Step 2: Create monthly P&L heatmap**

```typescript
// src/features/analytics/components/monthly-heatmap.tsx
// Props: data: MonthlyPnLResponse
// Shows:
//   - Grid: columns = months (Jan-Dec), rows = years
//   - Each cell shows P&L value colored by intensity (green for profit, red for loss)
//   - Cell color interpolated: darker green = higher profit, darker red = deeper loss
//   - Best/worst month highlighted
//   - Hover tooltip shows return_pct and trade_count
// Implementation:
//   - Group entries by year
//   - Render as CSS Grid (12 columns + year label)
//   - Cell background: hsl interpolation based on P&L magnitude
```

**Step 3: Create strategy performance table**

```typescript
// src/features/analytics/components/strategy-performance-table.tsx
// Props: data: ByStrategyResponse
// Shows:
//   - AG Grid with columns: strategy_id, total_pnl (PnlCell), trade_count,
//     win_rate (%), sharpe, max_drawdown_pct (%)
//   - Sorted by total_pnl descending
//   - Click row → openStrategy(strategy_id)
// Uses: BaseGrid, PnlCell renderer
```

**Step 4: Create analytics page**

```typescript
// src/features/analytics/analytics-page.tsx
// Default export: AnalyticsPage
// Fetches:
//   - useQuery(["attribution"], analyticsApi.getAttribution)
//   - useQuery(["monthly-pnl"], analyticsApi.getMonthlyPnL)
//   - useQuery(["by-strategy"], analyticsApi.getByStrategy)
// Layout:
//   - Header: "Analytics" + date range selector (optional, start/end inputs)
//   - Section 1: AttributionChart (full width)
//   - Section 2: Two columns — MonthlyHeatmap | StrategyPerformanceTable
// Loading: Skeleton states for each section
// Empty: EmptyState if no data
```

**Step 5: Run type-check**

```bash
npm run type-check
```

**Step 6: Commit**

```bash
git add services/frontend-v2/src/features/analytics/
git commit -m "feat(frontend-v2): analytics page with attribution, monthly heatmap, strategy performance"
```

---

## Task 10: Journal Page

**Files:**
- Create: `src/features/journal/journal-page.tsx`
- Create: `src/features/journal/components/journal-entry-card.tsx`
- Create: `src/features/journal/components/journal-form.tsx`

**Step 1: Create journal entry card**

```typescript
// src/features/journal/components/journal-entry-card.tsx
// Props: entry: JournalEntry, onEdit: (entry) => void, onDelete: (id) => void
// Shows:
//   - Title (bold)
//   - Body (truncated to 3 lines, expand on click)
//   - Sentiment badge: bullish (green), bearish (red), neutral (gray)
//   - Tags as small badges
//   - Strategy ID link (if present, clickable → openStrategy)
//   - Order ID (if present)
//   - Timestamps: created, updated
//   - Actions: Edit button, Delete button (with confirmation)
// Uses: Card, Badge, Button from shadcn
```

**Step 2: Create journal form dialog**

```typescript
// src/features/journal/components/journal-form.tsx
// Props:
//   entry?: JournalEntry       — if editing
//   open: boolean
//   onOpenChange: (open) => void
// Fields:
//   - Title (Input, required)
//   - Body (textarea, optional)
//   - Sentiment (3 radio buttons: bullish/bearish/neutral)
//   - Tags (comma-separated Input)
//   - Strategy ID (optional Input)
//   - Order ID (optional Input)
// Create: journalApi.create()
// Update: journalApi.update(entry.id, data)
// On success: invalidate queries, close, toast
```

**Step 3: Create journal page**

```typescript
// src/features/journal/journal-page.tsx
// Default export: JournalPage
// Fetches: useQuery(["journal"], journalApi.list)
// Layout:
//   - Header: "Trade Journal" + "New Entry" button
//   - Filter bar: strategy filter dropdown, tag filter, search
//   - List of JournalEntryCards (reverse chronological)
//   - Empty state if no entries
//   - JournalForm dialog (controlled by local state)
// Interactions:
//   - New Entry → opens JournalForm in create mode
//   - Edit → opens JournalForm in edit mode
//   - Delete → confirmation dialog → journalApi.delete()
```

**Step 4: Run type-check**

```bash
npm run type-check
```

**Step 5: Commit**

```bash
git add services/frontend-v2/src/features/journal/
git commit -m "feat(frontend-v2): journal page with entry cards, create/edit form"
```

---

## Task 11: Wire Pages into App Shell

**Files:**
- Modify: `src/components/shell/app-shell.tsx`

**Step 1: Add lazy imports and update PAGE_MAP**

In `app-shell.tsx`, add lazy imports for all new pages and map them in PAGE_MAP:

```typescript
// Add these lazy imports alongside existing ones:
const StrategiesPage = lazy(() => import("@/features/strategies/strategies-page"));
const StrategyDetailPage = lazy(() => import("@/features/strategies/strategy-detail-page"));
const RiskPage = lazy(() => import("@/features/risk/risk-page"));
const AnalyticsPage = lazy(() => import("@/features/analytics/analytics-page"));
const JournalPage = lazy(() => import("@/features/journal/journal-page"));

// Update PAGE_MAP to include new entries:
// TabType.Strategies → StrategiesPage
// TabType.StrategyDetail → StrategyDetailPage (receives params)
// TabType.Risk → RiskPage
// TabType.Analytics → AnalyticsPage
// TabType.Journal → JournalPage
```

**Important**: The StrategyDetail page needs `params` passed to it. The existing tab rendering pattern in app-shell.tsx already passes `params` to page components when they accept a `params` prop. Verify the pattern:

```tsx
{tabs.map((tab) => {
  const PageComponent = PAGE_MAP[tab.type] ?? PlaceholderPage;
  return (
    <div key={tab.id} style={{ display: tab.id === activeTabId ? "block" : "none" }}>
      <Suspense fallback={<LoadingSkeleton />}>
        <PageComponent params={tab.params} />
      </Suspense>
    </div>
  );
})}
```

**Step 2: Verify keyboard shortcuts still work**

Ctrl+1-5 should switch tabs, Ctrl+W should close. The existing code handles this generically by tab position, so no changes needed.

**Step 3: Run type-check + verify app boots**

```bash
npm run type-check
npm run build
```

**Step 4: Commit**

```bash
git add services/frontend-v2/src/components/shell/app-shell.tsx
git commit -m "feat(frontend-v2): wire Phase 2 pages into app shell tab system"
```

---

## Task 12: MSW Handlers + Tests

**Files:**
- Create: `src/test/mocks/handlers/strategies.ts`
- Create: `src/test/mocks/handlers/risk.ts`
- Create: `src/test/mocks/handlers/analytics.ts`
- Create: `src/test/mocks/handlers/journal.ts`
- Modify: `src/test/mocks/server.ts` — add new handlers
- Create: `src/test/mocks/data/risk.ts`
- Create: `src/test/mocks/data/journal.ts`
- Create: `src/features/strategies/strategies-page.test.tsx`
- Create: `src/features/risk/risk-page.test.tsx`
- Create: `src/features/analytics/analytics-page.test.tsx`
- Create: `src/features/journal/journal-page.test.tsx`

**Step 1: Create MSW mock data**

```typescript
// src/test/mocks/data/risk.ts
export const mockRiskMetrics = {
  daily_pnl: -1250.50,
  daily_loss_limit: 50000,
  otr_current: 12,
  otr_limit: 50,
  max_drawdown: 3.2,
  var_95: 15000,
  positions_count: 3,
  total_exposure: 45000,
};

export const mockKillSwitchStatus = {
  is_active: false,
  state: "inactive",
  triggered_by: "",
  triggered_at_ms: 0,
  reason: "",
  history: [],
};
```

```typescript
// src/test/mocks/data/journal.ts
export const mockJournalEntries = [
  {
    id: 1,
    user_id: 1,
    order_id: "ord-001",
    strategy_id: "ema_crossover",
    title: "Good entry on RELIANCE",
    body: "EMA crossover confirmed with volume",
    tags: ["ema", "volume"],
    sentiment: "bullish",
    created_at: "2026-03-09T10:00:00Z",
    updated_at: "2026-03-09T10:00:00Z",
  },
];
```

**Step 2: Create MSW handlers**

```typescript
// src/test/mocks/handlers/strategies.ts
// GET /api/v1/strategies → returns mockStrategies (from existing data/strategies.ts)
// GET /api/v1/strategies/:id → returns single strategy
// GET /api/v1/strategies/:id/metrics → returns mockMetrics
// POST /api/v1/strategies/:id/enable → returns strategy with enabled:true
// POST /api/v1/strategies/:id/disable → returns strategy with enabled:false

// src/test/mocks/handlers/risk.ts
// GET /api/v1/risk/metrics → returns mockRiskMetrics
// GET /api/v1/risk/kill-switch/status → returns mockKillSwitchStatus
// GET /api/v1/risk/var → returns mock VaR data
// GET /api/v1/risk/concentration → returns mock concentration data

// src/test/mocks/handlers/analytics.ts
// GET /api/v1/analytics/attribution → returns mock attribution
// GET /api/v1/analytics/monthly → returns mock monthly data
// GET /api/v1/analytics/by-strategy → returns mock by-strategy data

// src/test/mocks/handlers/journal.ts
// GET /api/v1/journal → returns mockJournalEntries
// POST /api/v1/journal → returns new entry
```

**Step 3: Update MSW server to include new handlers**

```typescript
// src/test/mocks/server.ts — add new handler arrays
import { strategiesHandlers } from "./handlers/strategies";
import { riskHandlers } from "./handlers/risk";
import { analyticsHandlers } from "./handlers/analytics";
import { journalHandlers } from "./handlers/journal";

export const server = setupServer(
  ...authHandlers,
  ...dashboardHandlers,
  ...strategiesHandlers,
  ...riskHandlers,
  ...analyticsHandlers,
  ...journalHandlers,
);
```

**Step 4: Write page tests**

```typescript
// src/features/strategies/strategies-page.test.tsx
describe("StrategiesPage", () => {
  it("renders strategy cards from API", async () => {
    render(<StrategiesPage />, { wrapper: TestProviders });
    expect(await screen.findByText("ema_crossover")).toBeInTheDocument();
    // Verifies: API called, data rendered, no errors
  });

  it("shows empty state when no strategies", async () => {
    server.use(http.get("*/strategies", () => HttpResponse.json({ data: [] })));
    render(<StrategiesPage />, { wrapper: TestProviders });
    expect(await screen.findByText(/no strategies/i)).toBeInTheDocument();
  });
});

// src/features/risk/risk-page.test.tsx
describe("RiskPage", () => {
  it("renders risk metrics", async () => {
    render(<RiskPage />, { wrapper: TestProviders });
    expect(await screen.findByText(/daily p&l/i)).toBeInTheDocument();
    // Verifies risk data is displayed
  });

  it("renders kill switch status", async () => {
    render(<RiskPage />, { wrapper: TestProviders });
    expect(await screen.findByText(/kill switch/i)).toBeInTheDocument();
  });
});

// src/features/analytics/analytics-page.test.tsx
describe("AnalyticsPage", () => {
  it("renders attribution section", async () => {
    render(<AnalyticsPage />, { wrapper: TestProviders });
    expect(await screen.findByText(/attribution/i)).toBeInTheDocument();
  });
});

// src/features/journal/journal-page.test.tsx
describe("JournalPage", () => {
  it("renders journal entries", async () => {
    render(<JournalPage />, { wrapper: TestProviders });
    expect(await screen.findByText("Good entry on RELIANCE")).toBeInTheDocument();
  });

  it("shows new entry button", async () => {
    render(<JournalPage />, { wrapper: TestProviders });
    expect(await screen.findByText(/new entry/i)).toBeInTheDocument();
  });
});
```

**Step 5: Run all tests**

```bash
npm test
```
Expected: All Phase 1 tests (37) + Phase 2 tests (~10-12) pass.

**Step 6: Run full verification**

```bash
npm run type-check   # 0 errors
npm test             # All pass
npm run build        # Clean build
```

**Step 7: Commit**

```bash
git add services/frontend-v2/src/test/ services/frontend-v2/src/features/
git commit -m "feat(frontend-v2): Phase 2 MSW handlers + page tests"
```

---

## Task 13: Final Type-Check + Build Verification

**Step 1: Full type-check**

```bash
cd services/frontend-v2
npm run type-check
```
Expected: 0 errors

**Step 2: Full test suite**

```bash
npm test
```
Expected: ~47-50 tests pass (37 Phase 1 + 10-12 Phase 2)

**Step 3: Production build**

```bash
npm run build
```
Expected: Clean build. New chunks for strategy-detail (includes LW Charts), risk-page, analytics-page, journal-page.

**Step 4: Visual verification**

```bash
npm run dev
```
Open http://localhost:5174 and verify:
- Dashboard tab still works
- Click "Strategies" tab → shows strategy cards (or empty state if no API)
- Click "Risk" tab → shows risk panels (or loading skeletons)
- Click "Analytics" tab → shows analytics sections
- Click "Journal" tab → shows journal entries
- Command palette (Ctrl+K) can navigate to all new pages

**Step 5: Final commit**

```bash
git add -A services/frontend-v2/
git commit -m "feat(frontend-v2): Phase 2 complete — strategies, risk, analytics, journal"
```

---

## Verification Checklist

| Check | Command | Expected |
|-------|---------|----------|
| TypeScript | `npm run type-check` | 0 errors |
| Tests | `npm test` | ~47-50 pass |
| Build | `npm run build` | Clean, no warnings |
| Strategies page | Manual | Cards render, enable/disable works |
| Strategy detail | Manual | Chart renders, markers visible, grids populated |
| Risk page | Manual | Kill switch, daily loss, OTR, VaR panels render |
| Analytics page | Manual | Attribution bars, heatmap, performance table render |
| Journal page | Manual | Entries list, create/edit form works |
| Tab navigation | Manual | All new pages accessible via tab bar + and Ctrl+K |

---

## File Summary

### New files (Phase 2):
| File | Purpose |
|------|---------|
| `src/types/analytics.ts` | Attribution, monthly P&L, performance types |
| `src/types/journal.ts` | Journal entry types |
| `src/api/endpoints/journal.ts` | Journal CRUD API |
| `src/features/strategies/strategies-page.tsx` | Strategy list with cards |
| `src/features/strategies/strategy-detail-page.tsx` | Strategy detail (chart + info + metrics) |
| `src/features/strategies/components/strategy-card.tsx` | Strategy card component |
| `src/features/strategies/components/strategy-info-panel.tsx` | Strategy info display |
| `src/features/strategies/components/strategy-metrics-panel.tsx` | Strategy metrics display |
| `src/features/strategies/components/strategy-form.tsx` | Create/edit dialog |
| `src/components/charts/strategy-trade-chart.tsx` | LW Charts candlestick + markers |
| `src/components/charts/chart-toolbar.tsx` | Timeframe selector |
| `src/features/risk/risk-page.tsx` | Risk monitor layout |
| `src/features/risk/components/kill-switch-panel.tsx` | Kill switch control |
| `src/features/risk/components/daily-loss-panel.tsx` | Daily loss progress |
| `src/features/risk/components/otr-gauge.tsx` | OTR gauge |
| `src/features/risk/components/var-display.tsx` | VaR values |
| `src/features/risk/components/concentration-chart.tsx` | Position concentration pie |
| `src/features/risk/components/correlation-table.tsx` | Correlation pairs |
| `src/features/analytics/analytics-page.tsx` | Analytics dashboard |
| `src/features/analytics/components/attribution-chart.tsx` | P&L attribution bars |
| `src/features/analytics/components/monthly-heatmap.tsx` | Monthly P&L grid |
| `src/features/analytics/components/strategy-performance-table.tsx` | Strategy metrics grid |
| `src/features/journal/journal-page.tsx` | Trade journal list |
| `src/features/journal/components/journal-entry-card.tsx` | Journal entry display |
| `src/features/journal/components/journal-form.tsx` | Create/edit dialog |
| `src/test/mocks/handlers/strategies.ts` | MSW strategy handlers |
| `src/test/mocks/handlers/risk.ts` | MSW risk handlers |
| `src/test/mocks/handlers/analytics.ts` | MSW analytics handlers |
| `src/test/mocks/handlers/journal.ts` | MSW journal handlers |
| `src/test/mocks/data/risk.ts` | Mock risk data |
| `src/test/mocks/data/journal.ts` | Mock journal data |
| `src/features/strategies/strategies-page.test.tsx` | Strategies page tests |
| `src/features/risk/risk-page.test.tsx` | Risk page tests |
| `src/features/analytics/analytics-page.test.tsx` | Analytics page tests |
| `src/features/journal/journal-page.test.tsx` | Journal page tests |

### Modified files:
| File | Change |
|------|--------|
| `src/types/strategy.ts` | Extended with StrategyCreate, StrategyUpdate, StrategyVersion |
| `src/types/risk.ts` | Added VaR, Concentration, Correlation types |
| `src/types/api.ts` | Updated DashboardSummary fields |
| `src/api/endpoints/strategies.ts` | Added versions, delete methods |
| `src/api/endpoints/risk.ts` | Added VaR, concentration, correlations |
| `src/api/endpoints/analytics.ts` | Updated return types |
| `src/components/shell/app-shell.tsx` | Added lazy imports + PAGE_MAP entries |
| `src/test/mocks/server.ts` | Added new handler arrays |
