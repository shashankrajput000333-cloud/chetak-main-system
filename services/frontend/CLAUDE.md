# Chetak Frontend (visor) v4 — Claude Code Context

> **Service**: Frontend / visor | **Port**: 3000 | **Stack**: Vite 6, React 19, TypeScript 5.x, Tailwind CSS 4, shadcn/ui

## Quick Commands

```bash
cd services/frontend
npm run dev          # Start dev server on :3000
npm test             # Run vitest (69+ tests)
npm run build        # Production build
npx tsc --noEmit     # Type check only
```

## Architecture

### Core Philosophy: "Observe, Don't Operate"

This is an **autonomous supervision terminal**. The system trades autonomously via 28 strategies, 7 ML models, HMM regime detection, and a 10-guard OMS risk pipeline. The UI exists to:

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
| Icons | Lucide React | 0.575+ |
| Animations | motion | 12.x |
| Routing | react-router-dom | 7.x |
| HTTP | Axios | 1.7+ |
| Testing | Vitest + React Testing Library | 3.x / 16.x |

### File Patterns

| Pattern | Description |
|---------|-------------|
| `src/pages/*.tsx` | 13 page components (lazy-loaded) |
| `src/components/layout/*.tsx` | AppShell, Sidebar, TopBar, StatusBar, ChatPanel |
| `src/components/controls/*.tsx` | KillSwitch, HaltAll (emergency buttons) |
| `src/components/ui/*.tsx` | shadcn/ui primitives (17 components) |
| `src/components/feedback/*.tsx` | ErrorBoundary, LoadingSkeleton |
| `src/hooks/use*.ts` | Custom React hooks |
| `src/stores/*.store.ts` | Zustand stores (auth, connection, ui) |
| `src/api/client.ts` | Axios instance with JWT + CSRF interceptors |
| `src/api/endpoints/*.ts` | Per-domain API endpoint modules |
| `src/lib/formatters.ts` | formatINR, formatISTTime, formatCompact, etc. |
| `src/lib/constants.ts` | NAV_ITEMS, market session helpers, REGIME_CONFIG |
| `src/lib/utils.ts` | cn() class merger |
| `src/config.ts` | Runtime config from window.__ENV__ |
| `src/design-tokens/*.css` | colors, typography, density, animations |
| `src/router.tsx` | React Router with lazy imports |
| `src/test/setup.ts` | Vitest setup (mocks for matchMedia, ResizeObserver) |
| `src/test/test-utils.tsx` | renderWithProviders (QueryClient + MemoryRouter) |

### 13 Screens (Pages)

| Screen | Path | Purpose |
|--------|------|---------|
| Dashboard | `/` | KPI cards, equity curve, positions, orders, strategy health |
| Strategies | `/strategies` | 28 strategy cards grid |
| Strategy Detail | `/strategies/:id` | Individual strategy deep-dive |
| Pipeline | `/pipeline` | React Flow DAG, task status |
| Risk | `/risk` | VaR, correlation, OTR, kill switch panel |
| Analytics | `/analytics` | Tearsheet, Q-Q plot, monthly heatmap |
| ML Pipeline | `/ml` | Model comparison, drift, anomaly |
| Simulation Lab | `/simulation` | Backtest, Monte Carlo, stress test |
| Back Office | `/backoffice` | Trade journal, reconciliation |
| Brokers | `/brokers` | Broker connections, token status |
| Strategy Builder | `/builder` | NL + visual strategy creation |
| AI Chat | `/chat` | Full-screen AI conversation |
| Settings | `/settings` | Platform configuration |
| Activity | `/activity` | Real-time event feed |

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

- Every component test wraps in `MemoryRouter` + `QueryClientProvider`
- Components using `Tooltip` must be wrapped in `TooltipProvider`
- Mock API calls with `vi.mock("@/api/client", ...)`
- Use `data-testid` for test selectors
- Test file location: alongside component in `__tests__/` directory

## Gotchas

1. **shadcn/ui imports `radix-ui`** (monorepo style), NOT `@radix-ui/react-*`
2. **Tailwind CSS 4** uses `@import "tailwindcss"` not `@tailwind base/components/utilities`
3. **motion** imported from `motion/react`, NOT `framer-motion`
4. **react-router-dom v7** uses `createBrowserRouter` + `RouterProvider`
5. **Tooltip** requires `TooltipProvider` ancestor (including in tests)
6. **window.__ENV__** provides runtime config — set in `public/config.js` (dev) or injected by Docker entrypoint (prod)
7. **Dark theme only** — no light mode toggle. All colors via CSS variables.
8. **Read-only dashboard** — NO buy/sell buttons, NO toggle switches for trading. All mutations via AI Chat.
9. **Emergency controls** (Kill Switch, Halt All) are the ONLY mutation buttons visible in the UI.
