# Frontend (visor)

Professional trading dashboard for the Chetak algo trading platform.
Codename: **visor** | Port: **5173** (dev) / **80** (prod via nginx) | React 19 + TypeScript 5.x

## Architecture

| Layer | Directory | Description |
|-------|-----------|-------------|
| Pages | `src/pages/` | 18 pages — Dashboard (draggable grid), Trading (3-panel terminal), Strategies (card/table + detail), ML Dashboard, AI Chat, Trade Journal, and 11 more |
| State | `src/stores/` | 9 Zustand stores (auth, market, strategy, trading, connection, options, risk, analytics, reporting) |
| API | `src/api/` | Axios client with JWT interceptor, 14 endpoint modules (incl. ML + Chat), Zod schemas |
| Components | `src/components/` | shadcn/ui (25+), Layout (4), Trading (3), Charts (3), Feedback (4), Forms (2), Guards (1) |
| Hooks | `src/hooks/` | useWebSocket, useMarketData, useDebounce, useKeyboardShortcut |

## Tech Stack

| Library | Version | Purpose |
|---------|---------|---------|
| React | 19 | UI framework |
| TypeScript | 5.x | Type safety |
| Vite | 6 | Build tool and dev server |
| Tailwind CSS | v4 | Utility-first styling (with `@tailwindcss/vite` plugin) |
| shadcn/ui | -- | 25+ Radix UI component primitives (copied into codebase) |
| TanStack Query | 5 | Server state (polling, caching, mutations) |
| Zustand | 5 | Client state management |
| lightweight-charts | 5 | TradingView candlestick + volume charts |
| recharts | 3 | Analytics charts (bar, area, radial) |
| react-grid-layout | 2.2 | Draggable/resizable dashboard widgets |
| motion | 12 | Page transitions, kill switch banner animation |
| @tanstack/react-virtual | 3 | Virtualized grids and tables |
| cmdk | 1 | Command palette (Ctrl+K) |
| sonner | 2 | Toast notifications |
| Zod | 3 | Runtime schema validation |
| Vitest + RTL + MSW | -- | Testing: test runner, React Testing Library, Mock Service Worker |

## Pages (17)

| Page | Route | Description |
|------|-------|-------------|
| `DashboardPage` | `/` | Draggable widget grid (P&L, strategies, chart, watchlist, positions, orders) |
| `TradingPage` | `/trading` | 3-panel terminal: candlestick chart + order entry + blotter tabs |
| `StrategiesPage` | `/strategies` | Card/table toggle view with sparklines, enable/disable switches |
| `StrategyDetailPage` | `/strategies/:id` | Config editor + equity curve + drawdown + positions |
| `MlDashboardPage` | `/ml` | ML pipeline status, drift PSI chart, penalty gauge, inference table |
| `ChatPage` | `/chat` | AI assistant with tool-tier safety (T0-T3), order preview cards |
| `RiskPage` | `/risk` | Kill switch, VaR dashboard, stress tests, concentration, correlation |
| `AnalyticsPage` | `/analytics` | P&L attribution, monthly heatmap, stats row |
| `SimulationPage` | `/simulation` | 3 tabs: Backtest, Paper Trading, Scanner |
| `OptionsPage` | `/options` | Chain grid, Greeks calculator, payoff diagram |
| `BrokersPage` | `/brokers` | Broker cards with credential dialogs, connection test |
| `OrchestratorPage` | `/orchestrator` | Session grid with Pause/Resume/Undeploy actions |
| `ReportsPage` | `/reports` | PnL reports, trade history, CSV export |
| `AuditPage` | `/audit` | SEBI audit trail viewer with search + action filter |
| `MonteCarloPage` | `/monte-carlo` | Monte Carlo simulation config + results |
| `WalkForwardPage` | `/walk-forward` | Walk-forward analysis config + results |
| `LoginPage` / `RegisterPage` | `/login`, `/register` | Auth forms (no sidebar) |

## Key Modules

| Path | Description |
|------|-------------|
| `src/App.tsx` | Routing + lazy loading + auth guards + role-based access |
| `src/api/client.ts` | Axios instance with JWT auto-refresh interceptor |
| `src/api/websocket.ts` | Singleton WebSocket with reconnect and heartbeat |
| `src/api/endpoints/` | 14 API modules (auth, strategies, trading, brokers, orchestrator, risk, analytics, reporting, monteCarlo, advancedOrders, options, walkForward, ml, chat) |
| `src/stores/authStore.ts` | JWT token + role persistence in localStorage |
| `src/stores/marketStore.ts` | Live tick updates from WebSocket |
| `src/components/layout/app-shell.tsx` | Main layout: Sidebar + Header + KillSwitchBanner + Outlet (with page transitions) |
| `src/components/layout/sidebar.tsx` | Collapsible sidebar with 6 nav groups, localStorage persistence |
| `src/components/layout/header.tsx` | Kill switch button, search trigger, clock, connection dot |
| `src/components/layout/command-palette.tsx` | Ctrl+K — navigate pages, search symbols, toggle kill switch |
| `src/components/ui/` | shadcn/ui primitives (25+ components) |
| `src/lib/formatters.ts` | `formatINR()`, `formatIST()`, `formatCompact()` for Indian market display |
| `src/lib/utils.ts` | `cn()` — clsx + tailwind-merge utility |
| `src/config.ts` | Runtime env vars from `window.__ENV__` (API URL, WS URL, AI flag) |
| `nginx.conf` | Production reverse proxy: API + WS + SSE chat to forge:8000 |

## Component Library (shadcn/ui)

All UI primitives are in `src/components/ui/`. Import directly from component files:

```typescript
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
```

**Available**: Button, Card, Input, Label, Badge, Dialog, Select, Table, Tabs, Command, DropdownMenu, Tooltip, Sheet, Popover, ScrollArea, Skeleton, Switch, Separator, Progress, Slider, Toggle, ToggleGroup, Accordion, Alert, Checkbox, Sonner

## Layout Architecture

```
<App>
  <QueryClientProvider>
    <TooltipProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" />
          <Route path="/register" />
          <Route element={<ProtectedRoute><AppShell /></ProtectedRoute>}>
            <Route index element={<DashboardPage />} />
            ...17 page routes
          </Route>
        </Routes>
      </BrowserRouter>
    </TooltipProvider>
  </QueryClientProvider>
</App>
```

**AppShell** = Sidebar (collapsible, 60px to 240px) + Header (kill switch + search + clock) + KillSwitchBanner (animated, shown when active) + content (with motion page transitions) + CommandPalette (Ctrl+K) + Toaster (sonner)

**Sidebar groups**: Overview (Dashboard, Trading, AI Chat) | Strategies (Strategies, Orchestrator) | Risk & Analytics (Risk, Analytics, Options, ML Dashboard) | Simulation (Simulation, Monte Carlo, Walk-Forward) | System (Brokers, Reports, Audit)

## Configuration

| Source | Details |
|--------|---------|
| `config.js.template` | Runtime env vars: `API_BASE_URL`, `WS_BASE_URL`, `ENVIRONMENT`, `AI_CHAT_ENABLED` |
| `vite.config.ts` | Path alias `@/*` -> `src/*`, dev proxy, manual chunks for code splitting |
| `nginx.conf` | Production: proxies `/api/*` and `/ws/*` to forge:8000, SSE `/api/v1/chat` with buffering disabled |

## External Connections

| Service | Protocol | Details |
|---------|----------|---------|
| Backend (forge) | HTTP REST | `/api/v1/*` — 28+ endpoints (proxied by nginx in prod, Vite in dev) |
| Backend (forge) | WebSocket | `/ws` — live ticks, order updates, position updates, heartbeat |
| Backend (forge) | SSE | `/api/v1/chat` — AI chat streaming (nginx: `proxy_buffering off`, 300s timeout) |

## Key Patterns

- **Server state**: TanStack Query for all API data (automatic polling, caching, refetch).
- **Client state**: Zustand for UI state, auth tokens, WebSocket-driven market data.
- **WebSocket updates**: Directly mutate Zustand stores (market ticks, order updates).
- **Page transitions**: `AnimatePresence` + `motion.div` in AppShell for fade+slide on route changes.
- **Kill switch polling**: TanStack Query with `refetchInterval: 3000ms` for safety-critical state.
- **Lazy-loaded routes**: All pages use `React.lazy()` + `Suspense` for code splitting.
- **Role-based guards**: Three roles (admin, trader, viewer). Trading PIN for destructive actions.
- **Indian formatting**: `formatINR()` for ₹ en-IN locale, `formatIST()` for UTC to IST conversion.
- **Command palette**: Ctrl+K opens cmdk-based command palette for navigation and actions.

## Gotchas

- **nginx.conf hostnames**: Has baked-in `proxy_pass http://forge:8000`. Must rebuild visor image after hostname changes.
- **nginx SSE block**: `/api/v1/chat` has a separate location block with `proxy_buffering off` and 300s timeout. Must come before the generic `/api/` block.
- **config.js runtime injection**: `envsubst` runs at container startup. Do not use `import.meta.env` for deployment-specific values.
- **Dockerfile build memory**: Uses `NODE_OPTIONS="--max-old-space-size=4096"` for the larger shadcn + recharts + motion bundle.
- **lucide-react**: Must use `>=0.400` with React 19.

## Code Splitting (vite.config.ts)

Manual chunks for optimal caching:
- `vendor-react`: react, react-dom, react-router-dom
- `vendor-state`: zustand, @tanstack/react-query
- `vendor-ui`: Radix UI primitives (dialog, dropdown, tabs, tooltip, popover, select)
- `vendor-charts-lw`: lightweight-charts
- `vendor-charts-recharts`: recharts
- `vendor-network`: axios
- `vendor-icons`: lucide-react

## Testing

```bash
cd services/frontend && npm test
# 163 Vitest tests passing (post-UI-rewrite v2 baseline)
# Uses MSW (Mock Service Worker) for API mocking
# React Testing Library for component testing
```

## Common Changes

| Task | Files to Modify |
|------|----------------|
| Add page | `src/pages/<name>/` + lazy import in `App.tsx` + route + sidebar nav item |
| Add API endpoint | `src/api/endpoints/<name>.ts` with typed interfaces |
| Add store | `src/stores/<name>Store.ts` (Zustand) |
| Add chart | `src/components/charts/` (recharts or lightweight-charts) |
| Add WebSocket event | `src/api/websocket.ts` handler + Zustand store update |
| Add shadcn component | `npx shadcn@latest add <name>` (copies into `components/ui/`) |
| Change API proxy | `nginx.conf` (prod) or `vite.config.ts` (dev) |
| Add nav item | `src/components/layout/sidebar.tsx` — add to `NAV_GROUPS` |
| Add command | `src/components/layout/command-palette.tsx` — add to command list |
