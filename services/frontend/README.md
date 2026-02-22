# Frontend (visor)

Single-page application providing trading dashboard, strategy management, analytics, and risk monitoring.
Codename: **visor** | Port: **3000** (dev) / **80** (prod via nginx) | React 18 + TypeScript 5

## Architecture

| Layer | Directory | Description |
|-------|-----------|-------------|
| Pages | `src/pages/` | 16 pages (Dashboard, Strategies, Trading, Brokers, Simulation, Orchestrator, Options, Risk, Analytics, MonteCarlo, Reports, WalkForward, Audit, Login, Register, StrategyDetail) |
| State | `src/stores/` | 9 Zustand stores (auth, market, strategy, trading, connection, options, risk, analytics, reporting) |
| API | `src/api/` | Axios client with JWT interceptor, 12 endpoint modules, Zod schemas |
| Components | `src/components/` | UI (10), Charts (3), Feedback (4), Forms (2), Guards (1) |
| Hooks | `src/hooks/` | useWebSocket, useMarketData, useDebounce, useKeyboardShortcut |

## Key Modules

| Path | Description |
|------|-------------|
| `src/App.tsx` | Routing + auth guards + role-based access (admin/trader/viewer) |
| `src/api/client.ts` | Axios instance with JWT auto-refresh interceptor |
| `src/api/websocket.ts` | Singleton WebSocket with reconnect and heartbeat |
| `src/api/endpoints/` | 12 API modules (auth, strategies, trading, brokers, orchestrator, risk, analytics, reporting, monteCarlo, advancedOrders, options, walkForward) |
| `src/api/schemas.ts` | Zod runtime validation schemas for API responses |
| `src/stores/authStore.ts` | JWT token persistence, login/logout, role management |
| `src/stores/marketStore.ts` | Live tick updates from WebSocket |
| `src/pages/dashboard/DashboardPage.tsx` | Reference implementation (polling + WS + charts) |
| `src/components/charts/` | TradingView lightweight-charts (candlestick, PnL, equity curve) |
| `src/components/guards/AuthGuard.tsx` | Route protection with role checks |
| `nginx.conf` | Production reverse proxy (API + WS to forge:8000) |

## Tech Stack

| Library | Version | Purpose |
|---------|---------|---------|
| React | 18 | UI framework |
| TypeScript | 5 | Type safety |
| Vite | 5 | Build tool and dev server |
| TanStack Query | 5 | Server state (polling, caching, mutations) |
| Zustand | 4.5 | Client state management |
| TailwindCSS | 3.4 | Utility-first styling |
| lightweight-charts | 4.1 | TradingView charting library |
| Zod | 4.3 | Runtime schema validation |
| MSW | 2 | API mocking for tests |
| Vitest | -- | Test runner |

## Configuration

| Source | Details |
|--------|---------|
| `config.js` | Runtime env vars injected at container start (API URL, WS URL, feature flags) |
| `.env.development` | Dev server defaults (`VITE_API_URL=http://localhost:8000`) |
| `vite.config.ts` | Path alias `@/*` -> `src/*`, proxy config for dev |
| `nginx.conf` | Production: proxies `/api/v1/*` and `/ws` to `forge:8000` |

## External Connections

| Service | Protocol | Details |
|---------|----------|---------|
| Backend (forge) | HTTP | REST API at `/api/v1/*` (proxied by nginx in prod, Vite in dev) |
| Backend (forge) | WebSocket | Live updates at `/ws` (proxied by nginx in prod) |

## Key Patterns and Gotchas

- **Server state**: TanStack Query for all API data (automatic polling, caching, refetch on window focus).
- **Client state**: Zustand for UI state, auth tokens, WebSocket-driven market data.
- **WebSocket updates**: Directly mutate Zustand stores (market ticks, order updates, notifications).
- **Zod validation**: Runtime validation on all API responses before state updates.
- **Lazy-loaded routes**: All pages use `React.lazy()` for code splitting.
- **Role-based guards**: Three roles (admin, trader, viewer). Trading PIN required for order placement.
- **Path alias**: `@/*` maps to `src/*` (configured in vite.config.ts and tsconfig.json).
- **nginx.conf gotcha**: Has baked-in upstream hostnames (`forge:8000`). Must rebuild visor image after hostname changes.
- **config.js gotcha**: Injected at runtime for environment variables. Do not use `import.meta.env` for deployment-specific values.

## Testing

```bash
cd services/frontend && npm test
# 223 Vitest tests passing
# Uses MSW (Mock Service Worker) for API mocking
```

## Common Changes

| Task | Files to Modify |
|------|----------------|
| Add page | `src/pages/<name>/` + route in `src/App.tsx` |
| Add API endpoint | `src/api/endpoints/<name>.ts` + Zod schema in `src/api/schemas.ts` |
| Add store | `src/stores/<name>Store.ts` (Zustand) |
| Add chart | `src/components/charts/` (lightweight-charts) |
| Add WebSocket event | `src/api/websocket.ts` handler + Zustand store update |
| Change API proxy | `nginx.conf` (prod) or `vite.config.ts` (dev) |
