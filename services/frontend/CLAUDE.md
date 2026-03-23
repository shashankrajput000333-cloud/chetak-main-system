# Chetak Frontend (visor) v4 — Claude Code Context

> **Service**: Frontend / visor | **Port**: 3000 | **Stack**: Vite 6, React 19, TypeScript 5.x, Tailwind CSS 4, shadcn/ui

## Quick Commands

```bash
cd services/frontend
npm run dev          # Start dev server on :3000
npm test             # Run vitest (801 tests, 86 files)
npm run build        # Production build
npx tsc --noEmit     # Type check only
```

## Docker

```bash
# Build visor image
docker compose -f infrastructure/docker/docker-compose.yml build visor

# Run (requires forge healthy)
docker compose -f infrastructure/docker/docker-compose.yml up -d visor

# Image: chetak/visor:dev — nginx:alpine serving Vite build
# Runtime config injected via docker-entrypoint.sh -> config.js
# Env vars: API_BASE_URL, WS_BASE_URL, ENVIRONMENT, AI_CHAT_ENABLED, DISABLE_AUTH
```

## Architecture

### Core Philosophy: "Observe, Don't Operate"

This is an **autonomous supervision terminal**. The system trades autonomously via 23 strategies, 7 ML models, HMM regime detection, and a 10-guard OMS risk pipeline. The UI exists to:

1. **Monitor** — Watch the autonomous system operate (80% of screen)
2. **Understand** — See WHY every decision was made
3. **Control via AI Chat** — All user commands go through conversational AI (20% of screen)
4. **Emergency Override** — Kill switch + halt buttons always visible

### Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Bundler | Vite | 6.x |
| Framework | React | 19.x |
| Language | TypeScript | 5.x |
| Components | shadcn/ui + Radix | radix-ui 1.4.x |
| Styling | Tailwind CSS | 4.x |
| Server State | TanStack Query | 5.x |
| Client State | Zustand | 5.x |
| Charts - Analytics | Recharts | 2.x |
| Charts - Financial | TradingView Lightweight Charts | 5.x |
| Charts - 3D/Plotly | react-plotly.js + plotly.js-dist-min | 3.x |
| Tables | TanStack Table | 8.x |
| Flow Diagrams | @xyflow/react | 12.x |
| Icons | Lucide React | 0.575+ |
| Animations | motion | 12.x |
| Routing | react-router-dom | 7.x |
| HTTP | Axios | 1.7+ |
| Testing | Vitest + React Testing Library | 3.x / 16.x |

### File Patterns

| Pattern | Description |
|---------|-------------|
| `src/pages/*.tsx` | 14 page components (lazy-loaded) |
| `src/components/layout/*.tsx` | AppShell, Sidebar, TopBar, StatusBar, ChatPanel |
| `src/components/feedback/*.tsx` | ErrorBoundary, PageErrorFallback, LoadingSkeleton |
| `src/components/ui/*.tsx` | shadcn/ui primitives (16 components) |
| `src/components/trading/*.tsx` | PriceFlash |
| `src/components/charts/*.tsx` | ChartWrapper, EquityCurve, CandlestickChart, GaugeChart, HeatmapChart, SparklineChart, RegimeShadedChart |
| `src/components/widgets/dashboard/*.tsx` | 8 dashboard widgets (KPI, equity, positions, orders, strategy health, regime, decisions, system) |
| `src/components/widgets/risk/*.tsx` | 9 risk widgets (VaR, correlation, treemap, daily loss, OTR, margin, sunburst, kill switch, adaptive) |
| `src/components/widgets/analytics/*.tsx` | 9 analytics widgets (returns, drawdown, Q-Q, violin, yearly, waterfall, attribution, Sankey, calendar) |
| `src/components/widgets/ml/*.tsx` | 8 ML widgets (comparison, drift, anomaly, importance, surface, HMM, lifecycle, training DAG) |
| `src/components/widgets/strategies/*.tsx` | 10 strategy widgets (card, radar, funnel, parallel coords, candlestick, regime equity, heatmap, Sharpe, drawdown, scatter, audit) |
| `src/components/widgets/builder/*.tsx` | 4 builder widgets (NL input, visual builder, preview, backtest progress) |
| `src/hooks/use*.ts` | Custom hooks: useWebSocket, useDensity, useChatStream |
| `src/hooks/queries/*.ts` | 14 TanStack Query hooks (dashboard, strategies, trading, risk, system, backtest, journal, brokers, intelligence, instruments, analytics, ML, reports) |
| `src/stores/*.store.ts` | 4 Zustand stores (auth, connection, ui, chat) |
| `src/api/client.ts` | Axios instance with JWT + CSRF interceptors |
| `src/api/ws.ts` | WebSocket client with reconnection |
| `src/widgets/widget-registry.ts` | 38 registered widgets with lazy imports |
| `src/widgets/presets.ts` | 6 workspace presets (trading, analytics, risk, ml, operations, custom) |
| `src/widgets/useLayoutPersist.ts` | Layout persistence via localStorage |
| `src/widgets/WidgetGrid.tsx` | react-grid-layout v2 grid with ErrorBoundary per widget |
| `src/lib/formatters.ts` | formatINR, formatISTTime, formatCompact, formatPnL, etc. |
| `src/lib/constants.ts` | NAV_ITEMS, market session helpers, REGIME_CONFIG |
| `src/lib/utils.ts` | cn() class merger |
| `src/config.ts` | Runtime config from window.__ENV__ |
| `src/design-tokens/*.css` | colors, typography, density, animations |
| `src/router.tsx` | React Router with lazy imports + per-page ErrorBoundary |
| `src/test/setup.ts` | Vitest setup (mocks for matchMedia, ResizeObserver) |
| `src/test/test-utils.tsx` | renderWithProviders (QueryClient + MemoryRouter) |

### 14 Screens (Pages)

| Screen | Path | Widgets | Chart Library | Status |
|--------|------|---------|---------------|--------|
| Dashboard | `/` | 8 (KPI, equity, positions, orders, strategy health, regime, decisions, system) | Recharts, LW Charts | Full |
| Strategies | `/strategies` | 3 views (grid, table, performance) + radar, funnel, parallel coords | Recharts, D3 | Full |
| Strategy Detail | `/strategies/:id` | Candlestick, regime equity, heatmap, Sharpe, drawdown, scatter, audit | LW Charts, Recharts, D3 | Full |
| Risk | `/risk` | 9 (VaR gauge, correlation, treemap, daily loss, OTR, margin, sunburst, kill switch, adaptive) | Recharts, D3 | Full |
| Analytics | `/analytics` | 9 (returns, drawdown, Q-Q, violin, yearly, waterfall, attribution, Sankey, calendar) | Recharts, D3 | Full |
| ML Pipeline | `/ml` | 8 (comparison, drift, anomaly, importance, 3D surface, HMM, lifecycle, DAG) | Recharts, Plotly, D3 | Full |
| Strategy Builder | `/builder` | 4 (NL input, visual builder, preview, backtest) | @xyflow/react | Full |
| Back Office | `/backoffice` | Trade journal, P&L report, tax summary, charges | Recharts | Full |
| Brokers | `/brokers` | Broker cards, token status | -- | Full |
| Settings | `/settings` | System health, risk config, UI preferences | -- | Full |
| Pipeline | `/pipeline` | 5 (DAG, task feed, detail panel, health, history slider) | @xyflow/react | Full |
| Simulation Lab | `/simulation` | 12 (backtest config, equity MC, multi-TF matrix, regime, scatter, waterfall, walk-forward, universe, top performers, DSR, drawdown, calendar) | Recharts, D3 | Full |
| AI Chat | `/chat` | -- | -- | Stub (Chat Panel in sidebar is functional) |
| Activity | `/activity` | -- | -- | Stub |

### Error Handling Architecture

Three layers of error boundaries protect the UI:

1. **AppShell-level** (`AppShell.tsx`): Catches any unhandled error in the Outlet. Safety net.
2. **Per-page** (`router.tsx`): Each route wraps its page in `ErrorBoundary + PageErrorFallback`. One page crash does not affect others.
3. **Per-widget** (`WidgetGrid.tsx`): Each widget in the grid layout has its own ErrorBoundary. One widget crash shows inline error, rest continue.

## Test Count Baseline (2026-03-24)

| Category | Files | Tests |
|----------|-------|-------|
| Page tests | 14 | ~140 |
| Widget tests (dashboard) | 8 | ~50 |
| Widget tests (risk) | 8 | ~43 |
| Widget tests (analytics) | 10 | ~38 |
| Widget tests (ML) | 1 | ~8 |
| Widget tests (strategies) | 2 | ~14 |
| Widget tests (builder) | 7 | ~46 |
| Component tests (feedback, layout, chat, trading) | 7 | ~54 |
| Hook tests | 4 | ~26 |
| Store tests | 1 | ~10 |
| Lib tests (formatters, constants) | 2 | ~32 |
| API/WebSocket tests | 1 | ~13 |
| Widget infrastructure tests | 3 | ~29 |
| Query hook tests | 1 | ~8 |
| **Total** | **86** | **801** |

## Design System

### Colors (dark-only theme)

| Token | Value | Usage |
|-------|-------|-------|
| `--color-background` | `#0a0a0f` | Page background (NOT pure black) |
| `--color-surface-1` | `#111118` | Cards, sidebar, bars |
| `--color-surface-2` | `#1a1a24` | Popovers, elevated surfaces |
| `--color-surface-3` | `#222233` | Inputs, secondary |
| `--color-primary` | `#6366f1` | Indigo accent |
| `--color-profit` | `#00c853` | Profit, uptick, success |
| `--color-loss` | `#ff1744` | Loss, downtick, error |
| `--color-warn` | `#f59e0b` | Warnings, degraded |
| `--color-text-primary` | `#e4e4ef` | Body text (~92% white, NOT pure white) |
| `--color-text-secondary` | `#8888a0` | Labels, secondary |
| `--color-text-muted` | `#55556a` | Disabled, placeholder |

### Typography

- **UI text**: `Inter` (sans-serif)
- **Prices, data, timestamps**: `JetBrains Mono` (monospace) via `.font-mono` class
- **Density system**: `data-density="compact|normal|relaxed"` on root element

### Layout Constants

| Variable | Value | Description |
|----------|-------|-------------|
| `--sidebar-w` | `56px` | Sidebar width (icon-only) |
| `--topbar-h` | `42px` | Top bar height |
| `--statusbar-h` | `28px` | Bottom status bar height |

## Patterns

### Formatting (NEVER raw toLocaleString)

```typescript
import { formatINR, formatISTTime, formatCompact, formatPnL } from "@/lib/formatters";

formatINR(123456)     // "₹1,23,456"
formatISTTime(Date.now()) // "14:32:15"
formatCompact(250000)  // "2.5L"
formatPnL(1234)       // "+₹1,234"
formatPnL(-567)       // "-₹567"
```

### cn() for conditional classes

```typescript
import { cn } from "@/lib/utils";
<div className={cn("base-class", isActive && "text-primary", disabled && "opacity-50")} />
```

### P&L colors (NEVER raw green-500 / red-500)

```
text-[var(--color-profit)]   # Profit, uptick
text-[var(--color-loss)]     # Loss, downtick
bg-[var(--color-profit-bg)]  # Profit background (12% alpha)
bg-[var(--color-loss-bg)]    # Loss background (12% alpha)
```

### API Client

```typescript
import api from "@/api/client";
const { data } = await api.get("/risk/metrics");
```

JWT token auto-attached from auth store. 401 triggers token refresh. CSRF from cookie.

### Stores (Zustand 5)

```typescript
import { useAuthStore } from "@/stores/auth.store";
import { useConnectionStore } from "@/stores/connection.store";
import { useUIStore } from "@/stores/ui.store";

// Always use selectors to prevent unnecessary re-renders
const status = useConnectionStore((s) => s.status);
```

### Testing

- Every component test wraps in `MemoryRouter` + `QueryClientProvider` via `renderWithProviders`
- Components using `Tooltip` must be wrapped in `TooltipProvider`
- Mock API calls with `vi.mock("@/api/client", ...)`
- Mock react-grid-layout with `vi.mock("react-grid-layout", ...)` in WidgetGrid-dependent tests
- Use `data-testid` for test selectors
- Test file location: alongside component in `__tests__/` directory

## Gotchas

1. **shadcn/ui imports `radix-ui`** (monorepo style), NOT `@radix-ui/react-*`
2. **Tailwind CSS 4** uses `@import "tailwindcss"` not `@tailwind base/components/utilities`
3. **motion** imported from `motion/react`, NOT `framer-motion`
4. **react-router-dom v7** uses `createBrowserRouter` + `RouterProvider`
5. **react-grid-layout v2**: uses `ResponsiveGridLayout` + `useContainerWidth()`, NOT `WidthProvider(Responsive)` (v1 pattern)
6. **Tooltip** requires `TooltipProvider` ancestor (including in tests)
7. **window.__ENV__** provides runtime config — set in `public/config.js` (dev) or injected by Docker entrypoint (prod)
8. **Dark theme only** — no light mode toggle. All colors via CSS variables.
9. **Read-only dashboard** — NO buy/sell buttons, NO toggle switches for trading. All mutations via AI Chat.
10. **Emergency controls** (Kill Switch, Halt All) are the ONLY mutation buttons visible in the UI.
11. **Widget wiring is TWO steps**: (1) Register in `widget-registry.ts` with lazy import AND (2) add widget ID to a preset in `presets.ts`. Missing step 2 = registered but invisible.
12. **Plotly chunk is large** (~4.8MB minified). It is lazy-loaded only on the ML Pipeline page. Do not import Plotly in non-ML pages.
13. **nginx.conf hostnames baked in**: `proxy_pass http://forge:8000` — must rebuild visor image after hostname changes.

## Known Limitations

- Pipeline, SimulationLab, Chat (full-screen), Activity pages are stubs with placeholder content
- Chat Panel sidebar is functional but full-screen `/chat` page is a stub
- `operations` workspace preset uses WidgetPlaceholder components (4 widgets not yet implemented)
- Plotly 3D surface widget (ParameterSurface) produces a large JS chunk
