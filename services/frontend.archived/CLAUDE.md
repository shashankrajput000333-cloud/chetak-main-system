# Frontend Service (Visor) - Claude Code Context

> Auto-loaded when working in `services/frontend/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
npm run dev                          # Vite dev server on :5173
npm test                             # 496 tests expected (vitest)
npm run build                        # Production build (~7s)
npm run lint                         # ESLint
```

## Tech Stack

React 19 + TypeScript 5.x + Vite 6 + Tailwind CSS v4 + shadcn/ui (Radix UI) + Zustand 5 (state) + TanStack Query 5 (server state) + Axios (HTTP) + recharts (analytics charts) + lightweight-charts v5 (candlestick) + react-grid-layout (dashboard) + motion (animations) + Zod (validation) + vitest + React Testing Library

## Architecture

```
src/
├── api/                        # Axios client + endpoint modules
│   ├── client.ts               # Base Axios instance with JWT interceptors
│   ├── endpoints/              # Typed API clients (ml.ts, chat.ts, etc.)
│   └── schemas.ts              # Zod schemas
├── stores/                     # 9 Zustand state stores
│   ├── authStore.ts            # JWT token + role in localStorage
│   ├── tradingStore.ts         # Orders, positions, fills
│   ├── strategyStore.ts        # Strategy configs + deployment
│   ├── marketStore.ts          # Live market data, watchlist
│   ├── connectionStore.ts      # WebSocket connection state
│   ├── riskStore.ts            # Risk metrics, kill switch
│   ├── analyticsStore.ts       # PnL, performance charts
│   ├── optionsStore.ts         # Options chain, Greeks
│   └── reportingStore.ts       # Report generation
├── components/
│   ├── ui/                     # shadcn/ui primitives (25+ components)
│   ├── layout/                 # AppShell, Sidebar, Header, CommandPalette
│   ├── trading/                # KillSwitchBanner, KillSwitchButton, PnlDisplay
│   ├── charts/                 # CandlestickChart, EquityCurve, VolumeChart
│   ├── forms/                  # SymbolPicker, PinChallenge
│   ├── guards/                 # RequireRole (RBAC gate)
│   └── feedback/               # ErrorBoundary, LoadingSpinner, EmptyState
├── pages/                      # 18 route pages
│   ├── dashboard/              # Draggable widget grid (react-grid-layout)
│   ├── trading/                # 3-panel terminal (chart + order entry + blotter)
│   ├── strategies/             # Card/table toggle + detail page
│   ├── ml/                     # ML pipeline dashboard (drift, anomaly, inference)
│   ├── chat/                   # AI conversational assistant (tool tiers T0-T3)
│   ├── risk/                   # Kill switch, VaR, stress test, correlation
│   ├── analytics/              # P&L attribution, monthly heatmap, stats
│   ├── simulation/             # Backtest, paper trading, scanner tabs
│   ├── options/                # Chain grid, Greeks calculator, payoff diagram
│   └── (brokers, orchestrator, reports, audit, montecarlo, walkforward, auth)
├── hooks/                      # Custom React hooks
├── lib/
│   ├── utils.ts                # cn() — clsx + tailwind-merge
│   ├── formatters.ts           # formatINR, formatIST, formatCompact
│   ├── api.ts                  # API barrel exports
│   └── types.ts                # Domain models
├── styles/globals.css          # Tailwind v4 + shadcn CSS variables + dark theme
├── config.ts                   # Runtime config (from window.__ENV__)
└── test/                       # MSW + test utilities
```

## Component Library (shadcn/ui)

All UI primitives live in `components/ui/`. Import directly:
```typescript
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
```

**Available**: Button, Card, Input, Label, Badge, Dialog, Select, Table, Tabs, Command, DropdownMenu, Tooltip, Sheet, Popover, ScrollArea, Skeleton, Switch, Separator, Progress, Slider, Toggle, ToggleGroup, Accordion, Alert, Checkbox, Sonner (toasts)

**Legacy barrel export**: `components/ui/index.ts` re-exports everything. Prefer direct imports.

## Key Patterns

### Layout
- `AppShell` = Sidebar + Header + KillSwitchBanner + Outlet (with motion page transitions)
- Sidebar persists collapsed state to localStorage (`chetak-sidebar-collapsed`)
- Command palette opens with Ctrl+K (global keyboard handler in AppShell)
- Kill switch polls every 3s via TanStack Query

### Formatting (Indian Market)
```typescript
import { formatINR, formatISTTime, formatCompact } from "@/lib/formatters";
formatINR(123456)       // "₹1,23,456"
formatISTTime(date)     // "10:32:15"
formatCompact(1_00_000) // "1.0L"
```

### Conditional Classes
```typescript
import { cn } from "@/lib/utils";
cn("text-sm", active && "text-primary", disabled && "opacity-50")
```

### Page Transitions
AppShell wraps `<Outlet />` in `<AnimatePresence>` + `<motion.div>` for fade+slide transitions.

## State Management (Zustand)

All stores follow `create<State>((set) => ({...}))` with no middleware.

### Auth Flow
1. Login → `POST /api/v1/auth/login` → JWT token + role
2. `useAuthStore.login(token, username, role)` → `localStorage`
3. Axios interceptor attaches `Authorization: Bearer <token>`
4. 401 → interceptor calls `logout()` → redirect to login

**localStorage keys**: `chetak_token`, `chetak_username`, `chetak_role`
**Roles**: `"admin" | "trader" | "viewer"` — enforced by `RequireRole` guard

### PIN Challenge
Destructive actions require trading PIN via `PinChallenge` dialog → `/api/v1/auth/verify-pin`.

## Gotchas

### Build & Deploy
- **Color system is complete**: globals.css has institutional navy (`#0a0e17`), reduced white (`#e8e9eb`), price flash animations (`flash-up`/`flash-down` classes), colorblind palettes (`[data-colorblind="true"]`), status dot pulse, glass morphism. Don't rebuild — extend via CSS variables.
- **nginx.conf hostnames baked in**: `proxy_pass http://forge:8000`. Must rebuild visor image after hostname change.
- **nginx SSE proxy**: `/api/v1/chat` has separate location block with `proxy_buffering off` and 300s timeout.
- **Dockerfile**: node:22-alpine with `--max-old-space-size=4096` for larger bundle build.
- **lucide-react version**: Must use `>=0.400` with React 19.
- **Vite proxy in dev**: Dev server proxies `/api` to `localhost:8000`.

### State & Data
- **Token in localStorage**: Persists across tabs/refreshes.
- **Role validation client-side only**: Server MUST enforce RBAC independently.
- **Zustand store isolation**: Cross-store reads via `useOtherStore.getState()` (not hooks).
- **Analytics API endpoints exist**: `/analytics/rolling-metrics` (Sharpe/Sortino), `/analytics/drawdown`, `/analytics/by-strategy`, `/analytics/correlation-risk`, `/analytics/fill-quality`, `/analytics/sentiment`, `/analytics/returns-histogram`, `/analytics/time-of-day`. Check before building new data endpoints.

### Indian Market Display
- **INR formatting**: `formatINR()` from `lib/formatters.ts`. Uses `en-IN` locale (₹1,00,000).
- **IST timestamps**: `formatIST()` / `formatISTTime()` for timezone conversion.
- **Market hours**: 09:15-15:30 IST. Market status indicator in Header.
- **Currency**: Always `₹` (INR), never `$`.

### Testing
- **vitest + RTL**: Tests in `*.test.ts(x)` alongside source.
- **496 tests** passing (50 test files, all 19 pages covered).
- **Store tests**: Fresh store instances per test.
- **Mock API**: `vi.mock()` for Axios. Never real HTTP in unit tests.

### Dashboard & Workspace
- **Workspace presets**: 4 builtin layouts (Default/Trading/Analytics/Compact) in `useLayoutPersist`. Keyboard shortcuts Ctrl+1-4 switch layouts.
- **Density system**: Compact/comfortable/spacious modes affecting padding/spacing globally. Persisted to localStorage.
- **react-grid-layout**: Dashboard widgets are drag-and-drop. Layouts stored per-workspace in localStorage.

### Component Patterns
- **Always use shadcn/ui**: Check `components/ui/` before creating new primitives.
- **Error boundaries**: `ErrorBoundary` wraps page content in AppShell.
- **Loading**: `Skeleton` from shadcn for async loading states.
- **Toasts**: `import { toast } from "sonner"` — configured in AppShell.
