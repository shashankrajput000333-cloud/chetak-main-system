# Frontend Architecture -- Pod 9

> Chetak Trading Platform -- React 18 SPA with Nginx Reverse Proxy

| Field | Value |
|-------|-------|
| Pod | 9 (Frontend + Nginx) |
| Stack | React 18, TypeScript 5, Vite 5, Tailwind CSS 3.4 |
| State | Zustand (client) + TanStack React Query (server) |
| Real-time | WebSocket via Pod 5 bridge |
| Auth | JWT (15-min access) + Refresh token (7-day httpOnly cookie) + PIN for sensitive ops |
| RBAC | admin / trader / viewer role gating |
| Deployment | Multi-stage Docker (Node build -> Nginx serve) |
| Entry | `main-system/services/frontend/` |

---

## 0. Quick Start Index

Use this section to jump directly to the area you need:

| Need | Read First |
|------|------------|
| System/pod context | Section 1 |
| Frontend file layout | Section 2 |
| Security model (JWT, refresh, PIN, RBAC) | Section 11 |
| API + WebSocket contracts | Sections 6 and 28 |
| Money/data contracts (paisa) | Section 13 |
| Performance budgets + batching | Section 14 |
| SLO/error budget targets | Section 26 |
| Observability and tracing | Sections 20 and 31 |
| Failure handling / degraded mode | Section 19 |
| Chaos/failure injection test matrix | Section 29 |
| Rollout strategy + feature flags | Section 33 |
| Type definitions | Appendix A |
| Concurrency model (main thread, WS, workers) | Appendix F |
| Error handling matrix (consolidated) | Appendix G |

---

## 1. System Context

Pod 9 is the user-facing layer of the Chetak Trading Platform. It is a single-page application served by Nginx, which also acts as a reverse proxy to Pod 5 (Backend + Orchestrator + OMS). Nginx is the **only pod with internet ingress** and terminates TLS.

```
┌─────────────────────────────────────────────────────────────────┐
│  Browser                                                        │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  React 18 SPA                                             │  │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐     │  │
│  │  │ Zustand  │ │ React    │ │ WebSocket│ │ Light-   │     │  │
│  │  │ Stores   │ │ Query    │ │ Client   │ │ weight   │     │  │
│  │  │ (client) │ │ (server) │ │ (ticks)  │ │ Charts   │     │  │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────┘     │  │
│  └───────────────────────────────────────────────────────────┘  │
│                          │ HTTP/WS                               │
└──────────────────────────┼──────────────────────────────────────┘
                           │
                    ┌──────┴──────┐
                    │   Nginx     │  Pod 9 container
                    │  (port 80)  │  TLS termination
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
         /api/*       /ws/*        /*
              │            │            │
              ▼            ▼            ▼
         Pod 5         Pod 5        Static
        Backend       WS Bridge     Assets
       (:8000)        (:8000)     (/dist)
```

### Real-Time Data Flow

```
Pod 4 (Feed) ──gRPC──> Pod 6 (Engine)
     │
     ├──Redis XADD (binary)──> Pod 2 (Redis DB 1)
     │                              │
     │                    Pod 5 WS Bridge reads stream
     │                              │
     │                    WebSocket push to browser
     │                              │
     │                    Pod 9 useWebSocket hook
     │                              │
     │                    Zustand marketStore.setTick()
     │                              │
     │                    Lightweight Charts re-render
     │
     └──Kafka LZ4──> Pod 7 (Historical Writer)
```

---

## 2. Directory Structure

```
services/frontend/
├── Dockerfile                 # Multi-stage: Node build -> Nginx
├── Dockerfile.dev             # Dev: Node Alpine + Vite dev server
├── index.html                 # Vite entry HTML
├── nginx.conf                 # Production Nginx config [P0 -- MUST CREATE]
├── package.json               # Dependencies & scripts
├── postcss.config.js          # PostCSS: Tailwind + Autoprefixer
├── tailwind.config.js         # Custom trading theme
├── tsconfig.json              # TypeScript: ES2020, strict, @/ alias
├── vite.config.ts             # Vite: React plugin, proxy, aliases
│
├── public/
│   └── index.html             # Fallback (Nginx SPA routing)
│
└── src/
    ├── main.tsx               # React entry point
    ├── App.tsx                 # Router + QueryClient setup
    ├── index.css              # Global styles + Tailwind directives
    │
    ├── api/                   # [TARGET] API layer (current: lib/api.ts)
    │   ├── client.ts          # Axios instance + interceptors
    │   ├── endpoints/         # Per-domain API modules
    │   │   ├── auth.ts
    │   │   ├── strategies.ts
    │   │   ├── trading.ts
    │   │   ├── brokers.ts
    │   │   ├── orchestrator.ts
    │   │   └── simulation.ts
    │   ├── websocket.ts       # WebSocket client (connect/reconnect/subscribe)
    │   ├── schemas.ts         # [TARGET] Zod response validation schemas
    │   └── types.ts           # API request/response types
    │
    ├── components/            # Reusable UI components
    │   ├── ui/                # Primitive components (design system)
    │   │   ├── Badge.tsx
    │   │   ├── Button.tsx
    │   │   ├── Card.tsx
    │   │   ├── Input.tsx
    │   │   ├── Modal.tsx
    │   │   ├── Select.tsx
    │   │   ├── Sidebar.tsx
    │   │   ├── StatCard.tsx
    │   │   ├── Table.tsx
    │   │   ├── Toast.tsx
    │   │   └── index.ts       # Barrel export
    │   ├── charts/            # [TARGET] Trading chart components
    │   │   ├── CandlestickChart.tsx
    │   │   ├── EquityCurve.tsx
    │   │   └── VolumeChart.tsx
    │   ├── forms/             # [TARGET] Reusable form patterns
    │   │   ├── FormField.tsx
    │   │   ├── SymbolPicker.tsx
    │   │   └── PinChallenge.tsx  # [TARGET] PIN entry modal for sensitive ops
    │   ├── feedback/          # [TARGET] Error boundaries, loading states
    │   │   ├── ErrorBoundary.tsx
    │   │   ├── LoadingSpinner.tsx
    │   │   ├── EmptyState.tsx
    │   │   └── ConnectionStatus.tsx  # [TARGET] WS connection indicator
    │   └── guards/            # [TARGET] Role-based UI guards
    │       └── RequireRole.tsx
    │
    ├── hooks/                 # [TARGET] Custom React hooks (current: inline)
    │   ├── useWebSocket.ts    # WS connection + auto-reconnect
    │   ├── useMarketData.ts   # Real-time tick subscription
    │   ├── usePermissions.ts  # [TARGET] RBAC role checks
    │   ├── useDebounce.ts     # Input debouncing
    │   ├── useMediaQuery.ts   # Responsive breakpoints
    │   └── useKeyboardShortcut.ts  # [TARGET] Keyboard shortcut registry
    │
    ├── layouts/               # Page layout shells
    │   └── AppShell.tsx       # Sidebar + header + outlet
    │
    ├── pages/                 # Route-level page components
    │   ├── auth/
    │   │   ├── LoginPage.tsx
    │   │   └── RegisterPage.tsx
    │   ├── dashboard/
    │   │   ├── DashboardPage.tsx
    │   │   └── components/
    │   │       ├── ChartPlaceholder.tsx
    │   │       └── WatchlistPanel.tsx
    │   ├── strategies/
    │   │   ├── StrategiesPage.tsx
    │   │   ├── StrategyDetailPage.tsx
    │   │   └── components/
    │   │       └── CreateStrategyModal.tsx
    │   ├── trading/
    │   │   └── TradingPage.tsx
    │   ├── brokers/
    │   │   ├── BrokersPage.tsx
    │   │   └── components/
    │   │       └── CredentialModal.tsx
    │   ├── simulation/
    │   │   ├── SimulationPage.tsx
    │   │   └── components/
    │   │       ├── BacktestTab.tsx
    │   │       ├── PaperTradingTab.tsx
    │   │       └── ScannerTab.tsx
    │   └── orchestrator/
    │       └── OrchestratorPage.tsx
    │
    ├── stores/                # Zustand state stores
    │   ├── authStore.ts       # JWT token, role, user session
    │   ├── marketStore.ts     # [TARGET] Real-time tick data
    │   ├── strategyStore.ts   # Strategy list + orchestrator
    │   ├── tradingStore.ts    # Orders + positions
    │   └── connectionStore.ts # [TARGET] WS connection state
    │
    └── utils/                 # Pure utility functions
        ├── formatters.ts      # Price (paisa->rupee), date, percentage formatters
        ├── constants.ts       # App-wide constants
        ├── validators.ts      # Client-side validation helpers
        └── price.ts           # [TARGET] Paisa/rupee conversion helpers
```

**Legend:**
- `[TARGET]` = planned but not yet implemented
- `[P0]` = blocker (must be created before production Docker build)
- All other paths exist in the current codebase
- **Current API:** `src/lib/api.ts` + `src/lib/types.ts` (single-file, will migrate to `src/api/`)

---

## 3. Technology Stack

### Core

| Library | Version | Purpose |
|---------|---------|---------|
| React | 18.3.x | UI framework (concurrent features enabled) |
| TypeScript | 5.3.x | Type safety |
| Vite | 5.1.x | Build tooling, HMR, proxy |
| React Router DOM | 6.22.x | Client-side routing |

### State Management

| Library | Version | Purpose |
|---------|---------|---------|
| Zustand | 4.5.x | Client state (auth, UI, WebSocket data) |
| TanStack React Query | 5.17.x | Server state (API caching, dedup, retry) |

### UI & Styling

| Library | Version | Purpose |
|---------|---------|---------|
| Tailwind CSS | 3.4.x | Utility-first styling |
| Lucide React | 0.312.x | Icon library |
| clsx | 2.1.x | Conditional class names |

### Charting

| Library | Version | Purpose |
|---------|---------|---------|
| Lightweight Charts | 4.1.x | Candlestick, line, area charts |

### HTTP & Real-time

| Library | Version | Purpose |
|---------|---------|---------|
| Axios | 1.6.x | HTTP client with interceptors |
| Native WebSocket | -- | Real-time tick streaming |

### Dev Tooling

| Library | Version | Purpose |
|---------|---------|---------|
| Vitest | 1.2.x | Unit & component tests |
| ESLint | 8.56.x | Linting |
| PostCSS | 8.4.x | CSS processing |
| Autoprefixer | 10.4.x | CSS vendor prefixes |

### Planned Additions

| Library | Purpose | When |
|---------|---------|------|
| React Hook Form + Zod | Form validation + API response validation | Phase 3 (forms) |
| Recharts | Analytics visualizations (equity curves, P&L charts) | Phase 4 (analytics) |
| date-fns | Date formatting (IST-aware) | Phase 3 (replace manual formatting) |
| react-hot-toast | Toast notifications | Phase 2 (notification system) |
| MSW (Mock Service Worker) | API mocking for integration tests | Phase 5 (testing) |
| Playwright | E2E browser tests | Phase 5 (CI pipeline) |

> **Note:** The Implementation Blueprint references MUI as a dependency. This has been **superseded** by the custom Tailwind component approach described in Section 7. MUI will **not** be used. Custom components give full control over P&L colors, chart integration, and dark theme without fighting library defaults.

---

## 4. Routing Architecture

### Route Map

| Path | Component | Auth | Role | Layout |
|------|-----------|------|------|--------|
| `/login` | `LoginPage` | Public (redirect if authed) | Any | None |
| `/register` | `RegisterPage` | Public (redirect if authed) | Any | None |
| `/` | `DashboardPage` | Protected | Any | AppShell |
| `/strategies` | `StrategiesPage` | Protected | admin, trader | AppShell |
| `/strategies/:id` | `StrategyDetailPage` | Protected | admin, trader | AppShell |
| `/trading` | `TradingPage` | Protected | admin, trader | AppShell |
| `/brokers` | `BrokersPage` | Protected | admin | AppShell |
| `/simulation` | `SimulationPage` | Protected | admin, trader | AppShell |
| `/orchestrator` | `OrchestratorPage` | Protected | admin | AppShell |
| `/settings` | `SettingsPage` | Protected | admin | AppShell |
| `*` | Redirect to `/` | -- | -- | -- |

### Route Guards

```tsx
interface RouteGuardProps {
  children: ReactNode;
}

// Public routes: redirect authenticated users to dashboard
function PublicRoute({ children }: RouteGuardProps) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  if (isAuthenticated) return <Navigate to="/" replace />;
  return <>{children}</>;
}

// Protected routes: redirect unauthenticated users to login
function ProtectedRoute({ children }: RouteGuardProps) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

// Role-gated routes: show 403 if user lacks required role
interface RoleGuardProps extends RouteGuardProps {
  roles: Array<"admin" | "trader" | "viewer">;
}

function RequireRole({ children, roles }: RoleGuardProps) {
  const userRole = useAuthStore((s) => s.role);
  if (!roles.includes(userRole)) return <ForbiddenPage />;
  return <>{children}</>;
}
```

### Layout Structure

```
App
├── QueryClientProvider
│   └── BrowserRouter
│       ├── /login ............... LoginPage (no shell)
│       ├── /register ........... RegisterPage (no shell)
│       └── AppShell (sidebar + header + connection status)
│           ├── / ............... DashboardPage (any role)
│           ├── /strategies ..... StrategiesPage (admin, trader)
│           ├── /strategies/:id . StrategyDetailPage (admin, trader)
│           ├── /trading ........ TradingPage (admin, trader)
│           ├── /brokers ........ BrokersPage (admin)
│           ├── /simulation ..... SimulationPage (admin, trader)
│           ├── /orchestrator ... OrchestratorPage (admin)
│           └── /settings ....... SettingsPage (admin)
```

### Code Splitting (Target)

Route-level lazy loading with `React.lazy` + `Suspense`:

```tsx
const DashboardPage = React.lazy(() => import("@/pages/dashboard/DashboardPage"));
const TradingPage = React.lazy(() => import("@/pages/trading/TradingPage"));
const SimulationPage = React.lazy(() => import("@/pages/simulation/SimulationPage"));
// ... each page lazy-loaded

// Usage with Suspense boundary
<Suspense fallback={<LoadingSpinner fullPage />}>
  <Routes>
    <Route path="/" element={<DashboardPage />} />
    {/* ... */}
  </Routes>
</Suspense>
```

---

## 5. State Management Architecture

### Principle: Two-Layer State

```
┌──────────────────────────────────────────────────────────┐
│                      React Components                     │
│                                                           │
│   useQuery()    useAuthStore()    useWebSocket()          │
│       │              │                │                   │
│       ▼              ▼                ▼                   │
│  ┌─────────┐   ┌──────────┐   ┌──────────────┐          │
│  │  React  │   │  Zustand │   │   WebSocket  │          │
│  │  Query  │   │  Stores  │   │   + Zustand  │          │
│  │ (server)│   │ (client) │   │  (real-time) │          │
│  └────┬────┘   └────┬─────┘   └──────┬───────┘          │
│       │              │                │                   │
└───────┼──────────────┼────────────────┼──────────────────┘
        │              │                │
        ▼              ▼                ▼
   REST API       localStorage      WebSocket
   (Pod 5)        (browser)         (Pod 5)
```

### Layer 1: Server State (React Query)

All data fetched from the backend goes through React Query. **Never** store API responses in Zustand.

```tsx
// Correct: React Query manages server data
const { data: strategies } = useQuery({
  queryKey: ["strategies"],
  queryFn: () => strategiesApi.list(),
  staleTime: 30_000,
});

// Wrong: Don't duplicate server data in Zustand
const setStrategies = useStrategyStore((s) => s.setStrategies);
useEffect(() => setStrategies(data), [data]); // DON'T DO THIS
```

**Configuration:**

```tsx
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,                      // Retry failed queries once
      staleTime: 30_000,             // 30s before data is considered stale
      gcTime: 5 * 60 * 1000,        // 5min garbage collection (memory management)
      refetchOnWindowFocus: false,   // No refetch on tab switch
      refetchOnReconnect: "always",  // Refetch stale data when WS/network reconnects
    },
    mutations: {
      retry: 0,                      // No retry on mutations (orders are idempotent-unsafe)
    },
  },
});
```

**Query Key Conventions:**

| Domain | Key Pattern | Example |
|--------|-------------|---------|
| Strategies | `["strategies"]`, `["strategies", id]` | `["strategies", "abc123"]` |
| Orders | `["orders"]`, `["orders", { status }]` | `["orders", { status: "OPEN" }]` |
| Positions | `["positions"]` | -- |
| Brokers | `["brokers"]` | -- |
| Orchestrator | `["orchestrator", "status"]` | -- |
| Backtest | `["backtest", id]` | `["backtest", "run-001"]` |
| User | `["user", "profile"]`, `["user", "permissions"]` | -- |

**Mutation + Invalidation Pattern:**

```tsx
const createStrategy = useMutation({
  mutationFn: (data: StrategyCreateInput) => strategiesApi.create(data),
  onSuccess: () => {
    queryClient.invalidateQueries({ queryKey: ["strategies"] });
    toast.success("Strategy created");
  },
  onError: (err: AxiosError<{ detail: string }>) => {
    toast.error(err.response?.data?.detail ?? "Failed to create strategy");
  },
});
```

### Layer 2: Client State (Zustand)

Zustand stores hold UI-only state that does not come from the server.

| Store | Responsibility | Persisted? |
|-------|---------------|------------|
| `authStore` | JWT access token (compat mode), username, role, login/logout | Yes (localStorage for compatibility mode; secure cookies in backend profile) |
| `marketStore` | Real-time ticks, watchlist selections | No (windowed: max 500 candles per symbol) |
| `strategyStore` | Orchestrator status (from WebSocket) | No |
| `tradingStore` | Live order/position updates (from WebSocket) | No |
| `connectionStore` | WebSocket connection state, reconnect attempts | No |

**Store Design Rules:**

1. One store per domain -- do not create monolith stores
2. Use selectors to prevent unnecessary re-renders: `useAuthStore((s) => s.token)`
3. Keep stores flat -- avoid deep nesting
4. Only `authStore` persists to localStorage (via manual read/write)
5. WebSocket-driven stores (`marketStore`, `tradingStore`) update via the `useWebSocket` hook
6. `marketStore` uses a **sliding window** -- evict oldest candles when exceeding 500 per symbol to prevent memory leaks during 8-hour trading sessions

### Layer 3: Real-Time State (WebSocket -> Zustand)

```
WebSocket message received
    │
    ├── type: "tick" ──────> marketStore.setTick(symbol, data)
    ├── type: "order_update" > tradingStore.updateOrder(data)
    ├── type: "position" ───> tradingStore.updatePosition(data)
    ├── type: "strategy_status" > strategyStore.updateSession(data)
    ├── type: "alert" ─────> toastNotification(data)
    ├── type: "heartbeat" ──> connectionStore.updateLastPong()
    └── unknown type ──────> console.warn + ignore (never crash)
```

---

## 6. API Layer Architecture

### HTTP Client (`lib/api.ts` -> target: `api/client.ts`)

```
┌─────────────────────────────────────────────────┐
│  Axios Instance                                  │
│  Base URL: /api/v1                               │
│                                                  │
│  Request Interceptor:                            │
│    ├── Read JWT from authStore                   │
│    ├── Set Authorization: Bearer <token>         │
│    └── If token expired → call /auth/refresh     │
│                                                  │
│  Response Interceptor:                           │
│    ├── 401 → attempt token refresh once          │
│    │         └── If refresh fails → logout       │
│    ├── 429 → retry with exponential backoff      │
│    ├── 503 → show "Backend unavailable" banner   │
│    └── 5xx → show error toast                    │
└─────────────────────────────────────────────────┘
```

### API Modules

Each domain has its own API module with typed request/response:

| Module | Endpoint Prefix | Methods |
|--------|----------------|---------|
| `authApi` | `/auth` | `login`, `register`, `refresh`, `logout` |
| `strategiesApi` | `/strategies` | `list`, `create`, `get`, `update`, `delete` |
| `tradingApi` | `/trading` | `placeOrder`, `listOrders`, `getOrder`, `cancelOrder`, `listPositions` |
| `brokersApi` | `/brokers` | `list`, `get` |
| `orchestratorApi` | `/orchestrator` | `deploy`, `undeploy`, `pause`, `resume`, `status` |
| `simulationApi` | `/backtest`, `/paper`, `/scanner` | `runBacktest`, `getResult`, `startPaper`, `stopPaper`, `runScan` |

### WebSocket Client (Target: `api/websocket.ts`)

```tsx
// Connection lifecycle
connect(token: string) → WebSocket
  ├── onopen: send { type: "auth", token }
  ├── onmessage: validate + dispatch to stores
  ├── onerror: log + attempt reconnect
  └── onclose: exponential backoff reconnect

// Reconnection strategy
attempt 1: wait 1s
attempt 2: wait 2s
attempt 3: wait 4s
attempt N: wait min(2^N, 30s) + random jitter (0-500ms)
max attempts: unlimited (trading day is ~6.5 hours)
```

### WebSocket Subscription Protocol

The client sends subscription messages after authentication to control which channels it receives:

```tsx
// Subscribe to tick data for specific symbols
send({ type: "subscribe", channel: "ticks", symbols: ["RELIANCE", "NIFTY50", "BANKNIFTY"] })

// Subscribe to order/position updates (auto-scoped to authenticated user)
send({ type: "subscribe", channel: "orders" })
send({ type: "subscribe", channel: "positions" })

// Subscribe to strategy session updates
send({ type: "subscribe", channel: "strategy_status" })

// Unsubscribe from tick data when leaving a page
send({ type: "unsubscribe", channel: "ticks", symbols: ["RELIANCE"] })
```

**Heartbeat protocol:**

```
Client sends:  { type: "ping" }          every 30 seconds
Server replies: { type: "pong" }
If no pong received within 10s → consider connection dead → reconnect
```

**Connection State UI:**

The `connectionStore` tracks WebSocket state and is displayed in the AppShell header:

| State | UI | Color |
|-------|-----|-------|
| `connected` | Green dot + "Live" | `profit` (#10b981) |
| `reconnecting` | Yellow pulse + "Reconnecting..." | `warn` (#f59e0b) |
| `disconnected` | Red dot + "Offline" | `loss` (#ef4444) |

**Stale data detection:**

If no tick is received for a symbol within 60 seconds during market hours, the symbol's price in the watchlist shows a "Stale" badge.

### Frontend Subscription Limits

Per-session limits to protect the Pod 5 WS bridge and browser rendering budget:

| Limit | Value | Rationale |
|-------|-------|-----------|
| Active chart symbols | 4 | Each chart renders at 60fps; more than 4 saturates GPU paint |
| Watchlist symbols (LTP only) | 50 | Text updates are cheap (~0.1ms each) |
| Total subscribed symbols | 200 | Pod 5 WS bridge memory budget per connection |
| Tick throttle (at Pod 5 bridge) | 4 ticks/sec/symbol max | Browser can't usefully render faster than 250ms intervals for price text |
| Max WS message size | 64 KB | Per ARCHITECTURE_REVIEW security spec |
| Max WS messages/sec to browser | ~800 | 200 symbols x 4 ticks/sec = 800 msg/sec worst case |

**Enforcement:** Pod 5 WS bridge applies server-side throttling. The frontend sends subscription requests but never receives more than the throttled rate. If the user attempts to subscribe beyond 200 symbols, the frontend shows a "Subscription limit reached" toast and rejects the request client-side.

**Throttling semantics (data correctness contract):**

- **LTP channel:** latest-wins (keep only the newest tick per symbol within each throttle window).
- **OHLC channel (if enabled):** roll up all ticks in the 250ms window into one candle update (`open`, `high`, `low`, `close`).
- **Volume channel:** cumulative delta over the throttle window (never drop traded volume).
- **Order/position/alert channels:** never throttled; delivered in-order and immediately.
- **Clock source:** server timestamp from Pod 5 bridge is authoritative for window boundaries.

---

## 7. Component Architecture

### Design System (Custom Tailwind Components)

All primitive UI components live in `src/components/ui/` and are the building blocks for all pages.

| Component | Props | Purpose |
|-----------|-------|---------|
| `Button` | `variant`, `size`, `loading`, `disabled` | Primary action element |
| `Badge` | `variant` (success, warning, danger, info) | Status indicators |
| `Card` | `title`, `actions`, `children` | Content container |
| `Input` | `label`, `error`, `type`, `aria-label` | Form input (a11y-aware) |
| `Select` | `options`, `label`, `error`, `aria-label` | Dropdown selection |
| `Modal` | `open`, `onClose`, `size`, `title` | Dialog overlay (focus-trapped) |
| `Table` | `columns`, `data`, `keyExtractor`, `renderCell` | Data table (memoized, stable row keys required) |
| `StatCard` | `label`, `value`, `delta`, `deltaType` | Metric display |
| `Sidebar` | `items`, `currentPath`, `onNavigate` | Navigation sidebar |
| `Toast` | `message`, `variant` | Notification popup |

### Component Hierarchy

```
AppShell
├── Sidebar (fixed 240px, collapsible on tablet)
│   ├── Logo
│   ├── NavItem[] (icon + label, role-filtered)
│   └── (footer: settings, version)
├── Header (56px)
│   ├── (left: breadcrumb / page title)
│   ├── (center: ConnectionStatus indicator)
│   └── (right: role badge + username + sign out)
└── <Outlet /> (page content)
    │
    ├── DashboardPage (any role)
    │   ├── StatCard (P&L, Win Rate, Sharpe, etc.)
    │   ├── CandlestickChart (Lightweight Charts)
    │   └── WatchlistPanel (symbol list + LTP + stale badge)
    │
    ├── StrategiesPage (admin, trader)
    │   ├── Table (strategy list)
    │   ├── CreateStrategyModal
    │   └── (row click -> StrategyDetailPage)
    │
    ├── StrategyDetailPage (admin, trader)
    │   ├── Card (parameters)
    │   ├── Card (performance)
    │   └── Button (deploy / backtest)
    │
    ├── TradingPage (admin, trader -- order placement requires PIN)
    │   ├── Card (order form)
    │   ├── Table (open orders)
    │   └── Table (positions)
    │
    ├── BrokersPage (admin)
    │   ├── Card[] (broker status cards)
    │   └── CredentialModal (connect broker)
    │
    ├── SimulationPage (admin, trader -- tab layout)
    │   ├── BacktestTab
    │   │   ├── Form (strategy, dates, capital)
    │   │   └── EquityCurve (results)
    │   ├── PaperTradingTab
    │   │   └── (start/stop, live results)
    │   └── ScannerTab
    │       ├── Form (filters)
    │       └── Table (scan results)
    │
    └── OrchestratorPage (admin)
        ├── Table (active sessions with StrategyState badges)
        ├── Table (subscriptions)
        └── Table (conflict log)
```

### Component Conventions

1. **File naming:** PascalCase for components (`Button.tsx`), camelCase for hooks (`useWebSocket.ts`)
2. **Exports:** Named exports for types, default exports for components
3. **Props:** Always type props as an interface, export from the component file
4. **Styling:** Tailwind utility classes via `className` + `clsx()` for conditionals
5. **No class components:** Functional components with hooks only
6. **Co-location:** Page-specific components live in `pages/<domain>/components/`
7. **Shared components:** Reusable across 2+ pages go in `components/`
8. **Accessibility:** All interactive components must have `aria-label` or visible label text. Modals trap focus. Live data uses `aria-live` regions.
9. **Performance:** Chart components use imperative API (not React re-renders) for tick updates. Table components are wrapped in `React.memo`. Column definitions use `useMemo`.

### Chart Rendering Strategy (Lightweight Charts + React)

Lightweight Charts is an imperative canvas library. It must **not** be driven by React re-renders for tick data. React re-render per tick = ~16ms (virtual DOM diff + layout + paint). Direct `series.update()` = ~1ms (canvas paint only).

```
CandlestickChart component lifecycle:

  mount (useEffect):
    1. const chart = createChart(containerRef.current, options)
    2. const series = chart.addCandlestickSeries(seriesOptions)
    3. series.setData(initialCandles)        // historical data from React Query
    4. chartRef.current = { chart, series }  // store in ref, NOT state

  tick updates (Zustand .subscribe, NOT useEffect):
    5. const unsub = marketStore.subscribe(
         (state) => state.ticks[symbol],
         (tick) => {
           if (tick && chartRef.current) {
             chartRef.current.series.update({
               time: tick.timestamp,
               open: paisaToRupee(tick.open),
               high: paisaToRupee(tick.high),
               low: paisaToRupee(tick.low),
               close: paisaToRupee(tick.ltp),
             });
           }
         }
       );

  resize:
    6. ResizeObserver on container -> chart.applyOptions({ width, height })

  unmount (useEffect cleanup):
    7. unsub()                  // unsubscribe from Zustand
    8. chart.remove()           // dispose canvas + WebGL context
    9. chartRef.current = null  // prevent stale reference
```

**Why Zustand `.subscribe()` instead of `useEffect`?**

`useEffect` triggers a React re-render cycle. Zustand's `.subscribe()` runs the callback outside React's render loop, allowing direct imperative canvas updates with zero virtual DOM overhead. This is critical at 60 updates/sec.

---

## 8. Design System & Theme

### Color Palette

```
Background Surfaces                   Semantic Colors
┌──────────────────────┐             ┌──────────────────────┐
│ surface-900  #0f172a │ (darkest)   │ profit    #10b981    │ (emerald)
│ surface-800  #1e293b │             │ loss      #ef4444    │ (red)
│ surface-700  #334155 │             │ primary   #6366f1    │ (indigo)
│ surface-600  #475569 │ (lightest)  │ warn      #f59e0b    │ (amber)
└──────────────────────┘             │ info      #0ea5e9    │ (sky)
                                     └──────────────────────┘
Primary Variants
┌──────────────────────────────────────┐
│ primary.DEFAULT  #6366f1 (indigo)    │
│ primary.hover    #818cf8 (lighter)   │
│ primary.muted    #4f46e5 (darker)    │
└──────────────────────────────────────┘

Text Colors (from Tailwind slate palette)
┌──────────────────────────────────────┐
│ slate-200  Primary text              │
│ slate-400  Secondary / muted text    │
│ slate-500  Disabled text             │
│ slate-700  Borders                   │
└──────────────────────────────────────┘
```

**WCAG AA Compliance (verified):**

| Foreground | Background | Contrast Ratio | Pass? |
|------------|------------|----------------|-------|
| `#10b981` (profit) | `#0f172a` (surface-900) | 7.2:1 | AA + AAA |
| `#ef4444` (loss) | `#0f172a` (surface-900) | 5.1:1 | AA |
| `#e2e8f0` (slate-200) | `#1e293b` (surface-800) | 9.7:1 | AA + AAA |
| `#94a3b8` (slate-400) | `#1e293b` (surface-800) | 4.6:1 | AA |

### Typography

| Usage | Font | Weight | Class |
|-------|------|--------|-------|
| Body text | Inter | 400 | `font-sans` |
| Labels, headings | Inter | 500-700 | `font-sans font-medium` |
| Prices, numbers | JetBrains Mono | 400-500 | `font-mono-price` |
| Code | JetBrains Mono | 400 | `font-mono` |

**Custom class:** `.font-mono-price` uses `font-variant-numeric: tabular-nums` for aligned decimal columns.

### Spacing & Layout

| Element | Value |
|---------|-------|
| Sidebar width | 240px (`ml-60` on content), 64px collapsed (`ml-16`) |
| Header height | 56px (`h-14`) |
| Page padding | 24px (`p-6`) |
| Card gap | 16px (`gap-4`) |
| Grid columns | 12-column fluid grid |

### Dark Theme

The entire app uses a dark theme by default. The `surface-*` colors are the primary background tones. No light mode toggle is planned -- trading apps benefit from dark backgrounds (reduced eye strain, better chart contrast).

---

## 9. Build & Deployment

### Development

```bash
cd main-system/services/frontend
npm install
npm run dev          # Vite dev server on :5173
```

**Vite Dev Server:**
- Port: 5173
- HMR enabled (React Fast Refresh)
- Proxy: `/api/*` -> `http://backend:8000` (Docker service name)
- WS Proxy: `/ws/*` -> `ws://backend:8000`

### Production Build

```bash
npm run build        # tsc + vite build -> dist/
npm run preview      # Preview production build locally
```

**Output:** `dist/` directory with hashed assets and `index.html`.

### Build Optimization (vite.config.ts)

Vendor chunk splitting keeps the initial bundle under the 300KB budget and enables long-term caching for stable vendor code:

```tsx
// vite.config.ts -- build section
build: {
  rollupOptions: {
    output: {
      manualChunks: {
        "vendor-react": ["react", "react-dom", "react-router-dom"],
        "vendor-state": ["zustand", "@tanstack/react-query"],
        "vendor-network": ["axios"],
        "vendor-icons": ["lucide-react"],
        "vendor-charts": ["lightweight-charts"],
        "vendor-forms": ["react-hook-form", "zod"],    // when added
      },
    },
  },
  chunkSizeWarningLimit: 180, // Practical threshold for React vendor chunk
  sourcemap: "hidden",        // Upload to Sentry only, never serve
}
```

**Implementation status (2026-02-11):**
- Route-level `React.lazy` + `Suspense` is implemented in `src/App.tsx`.
- Current chunks include `vendor-react`, `vendor-state`, `vendor-network`, `vendor-icons`, and per-page lazy chunks.
- `vendor-charts` is intentionally empty until chart pages import `lightweight-charts` in the active route bundle.

**Expected chunk sizes (gzipped):**

| Chunk | Size | Cached? |
|-------|------|---------|
| `vendor-react` | ~45KB | Long-term (changes rarely) |
| `vendor-state` | ~15KB | Long-term |
| `vendor-charts` | ~45KB | Long-term |
| `vendor-forms` | ~20KB | Long-term (when added) |
| App shell (AppShell, Sidebar, Header) | ~20KB | Per deploy |
| Per-page chunks (lazy-loaded) | ~10-30KB each | Per deploy |
| **Total initial load** | **~80KB** | Shell + vendor-react + vendor-state |
| **Total with Dashboard** | **~125KB** | + vendor-charts + DashboardPage |

The Trading, Simulation, and Orchestrator pages load on-demand, only when the user navigates to them.

### Docker

**Production (multi-stage):**

```dockerfile
# Stage 1: Build
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
ARG VITE_APP_VERSION=unknown
ENV VITE_APP_VERSION=$VITE_APP_VERSION
RUN npm run build

# Stage 2: Serve
FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
EXPOSE 80
HEALTHCHECK CMD wget -qO- http://localhost/health || exit 1
CMD ["nginx", "-g", "daemon off;"]
```

**Development:**

```dockerfile
FROM node:20-alpine
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
```

### Nginx Configuration

> **IMPORTANT:** This file must be created at `services/frontend/nginx.conf` before production Docker builds. The Dockerfile already references it.

```nginx
worker_processes auto;
events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    sendfile on;
    keepalive_timeout 65;

    # Gzip compression
    gzip on;
    gzip_vary on;
    gzip_proxied any;
    gzip_comp_level 6;
    gzip_types text/plain text/css application/json application/javascript
               text/xml application/xml application/xml+rss text/javascript
               application/wasm;
    gzip_min_length 256;

    server {
        listen 80;
        root /usr/share/nginx/html;
        index index.html;

        # --- Kubernetes probe endpoints ---

        # Liveness probe
        location /health {
            access_log off;
            return 200 '{"status":"healthy","pod":"9"}';
            add_header Content-Type application/json;
        }

        # Readiness probe (frontend only)
        location /ready {
            access_log off;
            return 200 '{"status":"ready","component":"frontend-static"}';
            add_header Content-Type application/json;
        }

        # Upstream readiness (backend reachability)
        location /ready/upstream {
            access_log off;
            proxy_pass http://backend:8000/health;
            proxy_connect_timeout 2s;
            proxy_read_timeout 2s;
            error_page 502 503 504 = @not_ready;
        }

        location @not_ready {
            return 503 '{"status":"not_ready","reason":"backend_unavailable"}';
            add_header Content-Type application/json;
        }

        # Metrics endpoint (stub_status, not Prometheus text format)
        location /metrics {
            access_log off;
            stub_status on;
            allow 10.0.0.0/8;      # Pod network only
            allow 172.16.0.0/12;
            allow 192.168.0.0/16;
            deny all;
        }

        # --- Proxy rules ---

        # API proxy -> Pod 5
        location /api/ {
            proxy_pass http://backend:8000;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_connect_timeout 5s;
            proxy_read_timeout 30s;
        }

        # WebSocket proxy -> Pod 5
        location /ws/ {
            proxy_pass http://backend:8000;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection "upgrade";
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_read_timeout 86400;
            proxy_buffering off;            # Critical: don't buffer WS frames (latency)
            proxy_request_buffering off;    # Don't buffer request body
        }

        # --- Static assets ---

        # Hashed assets: aggressive caching (1 year), no logging
        location /assets/ {
            expires 1y;
            add_header Cache-Control "public, immutable";
            access_log off;
        }

        # index.html: never cache (so new deploys take effect immediately)
        location = /index.html {
            add_header Cache-Control "no-store, must-revalidate";
        }

        # SPA fallback
        location / {
            try_files $uri $uri/ /index.html;
            add_header Cache-Control "no-cache";
        }

        # --- Security headers ---
        add_header X-Frame-Options "DENY" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
        add_header Referrer-Policy "strict-origin-when-cross-origin" always;
        add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
        # X-XSS-Protection is legacy; retained for compatibility only.
        add_header X-XSS-Protection "1; mode=block" always;
        add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; img-src 'self' data: https:; font-src 'self' https://fonts.gstatic.com; connect-src 'self' https://$host wss://$host; frame-ancestors 'none'; base-uri 'self'; form-action 'self'" always;
    }
}
```

**Metrics compatibility note:** `stub_status` is useful for local diagnostics but is not Prometheus exposition format. For Pod 10 scraping, run `nginx-prometheus-exporter` (sidecar) and scrape the exporter's `/metrics` endpoint.

**CSP environment policy:**

- **Production:** use the strict CSP above (no `ws://`, no `'unsafe-inline'`).
- **Development:** a relaxed CSP may be used for Vite/HMR in local environment only.

---

## 10. Environment Variables

All client-side env vars must be prefixed with `VITE_` (Vite requirement).

| Variable | Default | Purpose |
|----------|---------|---------|
| `VITE_API_URL` | `/api/v1` | Backend API base URL |
| `VITE_WS_URL` | `/ws` | WebSocket endpoint |
| `VITE_APP_VERSION` | `unknown` | Build version (set by CI, shown in UI footer) |

**Note:** In production, Nginx handles proxying, so the defaults (`/api/v1`, `/ws`) work without VITE_ overrides. In development, Vite's proxy does the same.

---

## 11. Security

### Authentication Model (Three-Factor)

Per SYSTEM_ARCHITECTURE.md, the frontend implements a three-factor authentication model:

| Factor | Mechanism | Lifetime | Storage |
|--------|-----------|----------|---------|
| **1. Credentials** | Username + password | Login only | Never stored |
| **2. JWT Access Token** | Bearer token in API headers and/or `access_token` cookie | 15 minutes | `Secure` + `HttpOnly` cookie (prod default), `localStorage` (compatibility) |
| **3. Refresh Token** | Auto-renewal of access token | 7 days | `httpOnly` cookie (set by backend) |
| **PIN** | 4-6 digit code for sensitive ops | Per-action | Never stored (entered each time) |

### Deployment Profiles (Security)

| Profile | Token Storage | CSRF Requirement | Default Use |
|---------|---------------|------------------|-------------|
| **Production (recommended)** | Access + refresh in `Secure`, `HttpOnly`, `SameSite=Strict` cookies | Mandatory (`double-submit` cookie or signed CSRF token header) | Yes |
| **Compatibility (legacy SPA mode)** | Access token in `localStorage`, refresh in `httpOnly` cookie | Recommended | Dev/local migration only |

**Production default:** cookie-centric token transport is the baseline profile for security-sensitive deployments.

### Security Hardening Option (Production-High)

For deployments with stricter threat models:

- Keep both access and refresh tokens in `Secure`, `HttpOnly`, `SameSite=Strict` cookies.
- Enforce CSRF protection for all state-changing endpoints.
- Keep access-token TTL at 15 minutes and rotate refresh token on every refresh.
- Keep PIN challenge unchanged for sensitive operations.

This mode minimizes XSS token-exfiltration risk at the cost of additional CSRF handling complexity.

### Authentication Flow

```
LoginPage
  │
  ├── POST /api/v1/auth/login { username, password }
  │       │
  │       ▼
  │   Response: { access_token, token_type, role }
  │   + Set-Cookie: access_token=<token>; HttpOnly; Secure; SameSite=Strict
  │   + Set-Cookie: refresh_token=<token>; HttpOnly; Secure; SameSite=Strict
  │       │
  │       ▼
  │   authStore.login(access_token, username, role)
  │       ├── Production profile: access token remains in Secure+HttpOnly cookie
  │       ├── Compatibility profile: localStorage.setItem("chetak_token", access_token)
  │       ├── localStorage.setItem("chetak_username", username)
  │       └── localStorage.setItem("chetak_role", role)
  │       │
  │       ▼
  │   Navigate to /
  │
  ├── Token refresh (automatic, silent):
  │   Axios interceptor detects 401 OR token nearing expiry
  │       │
  │       ▼
  │   POST /api/v1/auth/refresh (cookie sent automatically)
  │       │
  │       ▼
  │   Response: { access_token }
  │       │
  │       ▼
  │   authStore.updateToken(new_access_token)  // compatibility mode
  │   + backend rotates refresh cookie and updates access_token cookie
  │   Retry original failed request
  │
  └── Logout:
      POST /api/v1/auth/logout (invalidates refresh token server-side)
      authStore.logout()
        ├── localStorage.removeItem("chetak_token")   // compatibility profile
        ├── localStorage.removeItem("chetak_username")
        ├── localStorage.removeItem("chetak_role")
        └── queryClient.clear()
```

### Token Refresh Logic (Axios Interceptor)

```tsx
let isRefreshing = false;
let failedQueue: Array<{ resolve: Function; reject: Function }> = [];

api.interceptors.response.use(
  (res) => res,
  async (err) => {
    const originalRequest = err.config;

    if (err.response?.status === 401 && !originalRequest._retry) {
      if (isRefreshing) {
        // Queue request while refresh is in-flight
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then((token) => {
          originalRequest.headers.Authorization = `Bearer ${token}`;
          return api(originalRequest);
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const { data } = await api.post("/auth/refresh");
        authStore.getState().updateToken(data.access_token);
        // Retry queued requests
        failedQueue.forEach(({ resolve }) => resolve(data.access_token));
        failedQueue = [];
        originalRequest.headers.Authorization = `Bearer ${data.access_token}`;
        return api(originalRequest);
      } catch (refreshErr) {
        failedQueue.forEach(({ reject }) => reject(refreshErr));
        failedQueue = [];
        authStore.getState().logout();
        window.location.href = "/login";
        return Promise.reject(refreshErr);
      } finally {
        isRefreshing = false;
      }
    }

    return Promise.reject(err);
  }
);
```

### PIN Challenge (Sensitive Operations)

Certain actions require a PIN confirmation before execution. The PIN is entered via a `PinChallenge` modal and sent as a header with the request.

| Operation | Requires PIN? |
|-----------|--------------|
| Place order (live) | Yes |
| Cancel all orders (kill switch) | Yes |
| Modify broker credentials | Yes |
| Deploy strategy to live | Yes |
| Place order (paper trading) | No |
| View data (any) | No |
| Run backtest | No |

**PIN header handling requirements (`X-Trading-PIN`):**

1. Nginx access logs MUST NOT log request headers containing `X-Trading-PIN` or `Authorization`.
2. Backend request logging middleware MUST redact `X-Trading-PIN`, `Authorization`, and cookies before logging.
3. Error telemetry exporters MUST drop these headers completely (not masked values).
4. A CI security test MUST verify that PIN values never appear in logs or traces.

```tsx
// PinChallenge component usage
const [showPin, setShowPin] = useState(false);

const handlePlaceOrder = () => setShowPin(true);

const onPinConfirmed = (pin: string) => {
  placeOrderMutation.mutate(
    { ...orderData },
    { headers: { "X-Trading-PIN": pin } }
  );
  setShowPin(false);
};

<PinChallenge
  open={showPin}
  onConfirm={onPinConfirmed}
  onCancel={() => setShowPin(false)}
  title="Confirm Order"
  description="Enter your trading PIN to place this order"
/>
```

### Role-Based Access Control (RBAC)

Three roles gate frontend UI behavior. Role is stored in `authStore` after login.

| Feature | admin | trader | viewer |
|---------|-------|--------|--------|
| View dashboard, positions, P&L | Yes | Yes | Yes |
| Place/cancel orders | Yes | Yes | No |
| Create/edit strategies | Yes | Yes | No |
| Deploy strategies (orchestrator) | Yes | Yes | No |
| Kill switch (cancel all) | Yes | No | No |
| Manage broker credentials | Yes | No | No |
| User management | Yes | No | No |
| View settings page | Yes | No | No |

**`usePermissions` hook:**

```tsx
type Role = "admin" | "trader" | "viewer";
type Permission = "place_order" | "manage_strategy" | "deploy_strategy"
  | "kill_switch" | "manage_brokers" | "manage_users" | "view_settings";

const ROLE_PERMISSIONS: Record<Role, Permission[]> = {
  admin: ["place_order", "manage_strategy", "deploy_strategy",
          "kill_switch", "manage_brokers", "manage_users", "view_settings"],
  trader: ["place_order", "manage_strategy", "deploy_strategy"],
  viewer: [],
};

function usePermissions() {
  const role = useAuthStore((s) => s.role);
  return {
    can: (permission: Permission) => ROLE_PERMISSIONS[role]?.includes(permission) ?? false,
    role,
  };
}

// Usage in components
const { can } = usePermissions();
if (can("place_order")) {
  return <OrderForm />;
}
return <Badge variant="info">View-only mode</Badge>;
```

### Security Rules

1. **No `dangerouslySetInnerHTML`** -- audit all components
2. **No `eval()` or `Function()`** -- never
3. **WebSocket auth:** send JWT in first message payload (never in URL query params)
4. **Source maps:** `hidden-source-map` in production (CI uploads to error tracker only)
5. **Dependencies:** `npm audit` in CI on every PR
6. **CSP:** Nginx adds Content-Security-Policy header (see nginx.conf above)
7. **Frame protection:** `X-Frame-Options: DENY`
8. **Token storage:** Production default is cookie-centric (`Secure` + `HttpOnly` + `SameSite=Strict` for access and refresh). localStorage mode is compatibility-only.
9. **PIN for sensitive ops:** Order placement, kill switch, broker credential changes
10. **Role gating:** Sidebar items, route guards, and action buttons respect user role

---

## 12. Error Handling Strategy

### Layer 1: React Query Error Handling

```tsx
// Global defaults (see Section 5 for full config)
// queries: retry 1, mutations: retry 0

// Per-query error handling
const { data, error, isError } = useQuery({
  queryKey: ["orders"],
  queryFn: () => tradingApi.listOrders(),
});
if (isError) return <ErrorMessage error={error} />;
```

### Layer 2: Axios Interceptor

See Section 11 for the full token-refresh interceptor. Additional error handling:

```tsx
api.interceptors.response.use(
  (res) => res,
  (err) => {
    const status = err.response?.status;
    if (status === 429) {
      toast.warn("Rate limited. Retrying...");
      // Exponential backoff handled by React Query retry
    }
    if (status === 503) {
      connectionStore.getState().setBackendUnavailable(true);
    }
    if (status >= 500 && status !== 503) {
      toast.error("Server error. Please try again.");
    }
    return Promise.reject(err);
  }
);
```

### Layer 3: ErrorBoundary Components

```tsx
<ErrorBoundary fallback={<CriticalError />}>
  <AppShell>
    <ErrorBoundary fallback={<PageError />}>
      <Outlet />  {/* Individual page errors caught here */}
    </ErrorBoundary>
  </AppShell>
</ErrorBoundary>
```

### Layer 4: Global Unhandled Rejection

```tsx
window.addEventListener("unhandledrejection", (event) => {
  console.error("Unhandled promise rejection:", event.reason);
  // Send to error tracking service (Sentry)
  captureException(event.reason);
});

window.addEventListener("error", (event) => {
  console.error("Uncaught error:", event.error);
  captureException(event.error);
});
```

---

## 13. Data Contracts & Validation

### Price Representation (Paisa Convention)

Per OMS_ARCHITECTURE.md, the backend stores all prices as **paisa (integer)**. 1 paisa = INR 0.01. The frontend must convert at the boundary.

```tsx
// utils/price.ts

/** Convert backend paisa (int) to display rupees (float) */
export function paisaToRupee(paisa: number): number {
  return paisa / 100;
}

/** Convert user-input rupees (float) to backend paisa (int) */
export function rupeeToPaisa(rupees: number): number {
  return Math.round(rupees * 100);
}

/** Format paisa as display string: "₹2,456.75" */
export function formatPrice(paisa: number): string {
  const rupees = paisa / 100;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
  }).format(rupees);
}
```

**Rules:**
- All API responses contain prices in **paisa** -- convert on receipt for display
- All API requests must send prices in **paisa** -- convert on submit
- Chart Y-axis displays rupees (converted from paisa)
- Order form inputs accept rupees from user, convert to paisa before API call

### Response Validation (Zod Schemas -- Target)

Don't trust backend responses blindly. Validate shapes before dispatching to stores:

```tsx
// api/schemas.ts
import { z } from "zod";

// Enums (aligned with OMS_ARCHITECTURE.md)
export const OrderStatusEnum = z.enum([
  "new", "submitted", "accepted", "partial",
  "filled", "cancelled", "rejected", "expired", "error"
]);

export const StrategyStateEnum = z.enum([
  "pending", "deploying", "active", "paused",
  "stopping", "stopped", "error"
]);

// WebSocket message validation
const TickMessage = z.object({
  type: z.literal("tick"),
  symbol: z.string(),
  ltp: z.number(),           // paisa
  volume: z.number(),
  timestamp: z.string(),
});

const OrderUpdateMessage = z.object({
  type: z.literal("order_update"),
  order_id: z.string(),
  status: OrderStatusEnum,
  filled_qty: z.number().optional(),
  avg_price: z.number().optional(),  // paisa
});

const PositionMessage = z.object({
  type: z.literal("position"),
  symbol: z.string(),
  qty: z.number(),
  avg_price: z.number(),      // paisa
  pnl: z.number(),            // paisa
});

const HeartbeatMessage = z.object({ type: z.literal("pong") });
const AlertMessage = z.object({ type: z.literal("alert"), message: z.string(), severity: z.string() });
const StrategyStatusMessage = z.object({ type: z.literal("strategy_status"), session_id: z.string(), state: StrategyStateEnum });

export const WsMessage = z.discriminatedUnion("type", [
  TickMessage,
  OrderUpdateMessage,
  PositionMessage,
  HeartbeatMessage,
  AlertMessage,
  StrategyStatusMessage,
]);

// Usage in WebSocket handler
function onMessage(event: MessageEvent) {
  try {
    const raw = JSON.parse(event.data);
    const msg = WsMessage.parse(raw);
    // Dispatch to stores based on msg.type
  } catch (err) {
    console.warn("Invalid WebSocket message:", err);
    // Graceful degradation: log and skip, never crash
  }
}
```

### Graceful Degradation

If a response field is missing or malformed:
- Display "N/A" or "--" instead of crashing
- Log the validation error for debugging
- Never show raw paisa values to the user (always convert or show "N/A")

---

## 14. Performance

### Performance Budgets

| Metric | Target | Measurement Tool |
|--------|--------|-----------------|
| Largest Contentful Paint (LCP) | < 2.0s | Lighthouse |
| Interaction to Next Paint (INP) | < 200ms | Lighthouse / Web Vitals |
| First Input Delay (FID) | < 100ms (legacy) | Lighthouse |
| Cumulative Layout Shift (CLS) | < 0.1 | Lighthouse |
| Initial bundle (gzipped) | < 300KB | `npx vite-bundle-visualizer` |
| Per-route chunk (gzipped) | < 50KB | Vite build output |
| Tick-to-render latency | < 50ms | `performance.mark()` / `performance.measure()` |
| WebSocket reconnect time | < 5s | Custom metric |
| React Query cache hit rate | > 80% | React Query DevTools |
| Memory after 8h session | < 500MB | Chrome DevTools heap snapshot |

### Bundle Size

- **Code splitting:** Lazy load all route-level pages via `React.lazy`
- **Tree shaking:** Vite + ES modules handle this automatically
- **Icon imports:** Import individual icons from `lucide-react` (not the entire library)
- **Chart library:** Lightweight Charts is ~45KB gzipped (already lightweight)

### Rendering

- **Zustand selectors:** Always use selectors to subscribe to specific slices
- **React Query staleTime:** 30s default prevents unnecessary refetches
- **Memoization:** `React.memo` for chart components, `useMemo` for derived data (see Memoization Rules below)
- **Virtual scrolling:** For order/position tables with 100+ rows (`@tanstack/react-virtual`)
- **Tick batching:** requestAnimationFrame-based (see Tick Batching Architecture below)
- **Table keys:** Always use stable `row.id` as key, never array index

### Tick Batching Architecture

WebSocket ticks arrive at up to 800 msg/sec (worst case: 200 symbols x 4 ticks/sec). Rendering each tick individually would cause 800 React re-renders/sec, far exceeding the 60fps budget. The solution: buffer ticks and flush once per animation frame.

```
ws.onmessage(event)
    |
    +-- Zod validate: WsMessage.safeParse(JSON.parse(event.data))
    |
    +-- type: "tick"
    |       |
    |       +-- tickBuffer.set(symbol, tickData)    // O(1) overwrite: latest per symbol only
    |       |
    |       +-- if (!rafPending) {
    |               rafPending = true;
    |               requestAnimationFrame(flushTicks);
    |           }
    |
    +-- type: other --> dispatch immediately (low frequency)

flushTicks():
    const batch = new Map(tickBuffer);   // snapshot
    tickBuffer.clear();
    rafPending = false;

    // Single Zustand update for ALL symbols in batch
    marketStore.getState().applyBatch(batch);

    // Direct chart updates (imperative, bypasses React)
    for (const [symbol, tick] of batch) {
        chartRefs.get(symbol)?.series.update({
            time: tick.timestamp,
            open: paisaToRupee(tick.open),
            high: paisaToRupee(tick.high),
            low: paisaToRupee(tick.low),
            close: paisaToRupee(tick.ltp),
        });
    }
```

**Result:** 800 ticks/sec -> ~60 store updates/sec (one per frame). Chart updates bypass React entirely via imperative Lightweight Charts API.

**Performance measurement:**

```tsx
// In ws.onmessage handler
performance.mark("tick-received");

// In flushTicks, after DOM update
requestAnimationFrame(() => {
    performance.mark("tick-rendered");
    performance.measure("tick-to-render", "tick-received", "tick-rendered");
    const entry = performance.getEntriesByName("tick-to-render").pop();
    if (entry && entry.duration > 50) {
        console.warn(`Tick render exceeded 50ms budget: ${entry.duration}ms`);
    }
    performance.clearMeasures("tick-to-render");
    performance.clearMarks("tick-received");
    performance.clearMarks("tick-rendered");
});
```

### Memoization Rules

| Pattern | When to Use | Example |
|---------|-------------|---------|
| `React.memo(Component)` | Component receives stable props but parent re-renders often | Chart wrappers, StatCard, Badge |
| `useMemo(() => value, [deps])` | Expensive computation or stable reference needed for child props | Table column definitions, filtered/sorted lists |
| `useCallback(fn, [deps])` | Function passed as prop to memoized children | Row click handlers, form submit handlers |
| Zustand `.subscribe()` | Imperative updates that should NOT trigger React re-render | Chart tick updates, performance metrics |

**Anti-patterns to avoid:**

```tsx
// BAD: column definition recreated every render -> Table always re-renders
function TradingPage() {
  const columns = [{ key: "symbol", label: "Symbol" }, ...];  // new ref each render
  return <Table columns={columns} data={orders} />;
}

// GOOD: stable reference via useMemo
function TradingPage() {
  const columns = useMemo(() => [
    { key: "symbol", label: "Symbol" },
    // ...
  ], []);  // empty deps = created once
  return <MemoizedTable columns={columns} data={orders} />;
}

// BAD: inline handler creates new function per row per render
render: (row) => <Button onClick={() => cancel(row.id)} />

// GOOD: useCallback + row id
const handleCancel = useCallback(
  (id: string) => cancelMutation.mutate(id),
  [cancelMutation]
);
render: (row) => <Button onClick={() => handleCancel(row.id)} />
```

### Memory Leak Prevention

Trading apps run for 6-8 hours continuously. The following strategies prevent memory growth:

| Strategy | Implementation |
|----------|---------------|
| **Tick data windowing** | `marketStore` keeps max 500 candles per symbol; evict oldest on insert |
| **WebSocket message throttling** | Batch tick updates with `requestAnimationFrame` before dispatching to stores |
| **React Query GC** | `gcTime: 5 * 60 * 1000` (5 min) evicts stale cache entries |
| **Subscription cleanup** | `useWebSocket` hook unsubscribes on component unmount via `useEffect` cleanup |
| **Event listener cleanup** | All `addEventListener` calls have matching `removeEventListener` in `useEffect` return |
| **Timer cleanup** | All `setInterval` / `setTimeout` cleared in `useEffect` return |
| **Detached DOM prevention** | Chart instances disposed via `chart.remove()` in cleanup |
| **Memory profiling** | Chrome DevTools heap snapshot at session start + 4 hours; compare retained sizes |

### Network

- **Gzip:** Nginx compresses all text assets (see nginx.conf)
- **Cache headers:** Static assets with content hashes get `max-age=31536000, immutable`
- **Proxy:** Nginx eliminates CORS overhead
- **WebSocket:** Binary frames for tick data (future optimization)
- **Request deduplication:** React Query deduplicates concurrent identical requests

---

## 15. Accessibility (a11y)

### Standards

Target: **WCAG 2.1 AA** compliance for all interactive elements.

### Requirements

| Area | Implementation |
|------|---------------|
| **Live data regions** | Tick prices, P&L: `aria-live="polite"`. Alerts: `aria-live="assertive"` |
| **Keyboard navigation** | All interactive elements reachable via Tab. Order form: Tab order follows visual layout |
| **Focus management** | Modal open: focus trapped inside. Modal close: focus returns to trigger. Route change: focus moves to page heading |
| **Color alone** | Never convey information by color alone. Profit/loss also use directional arrows (up/down) |
| **Chart alternatives** | Candlestick charts provide a "View as table" toggle for screen readers |
| **Form errors** | Linked via `aria-describedby` to the input; announced on change |
| **Skip navigation** | Hidden "Skip to main content" link as first focusable element |
| **Reduced motion** | Respect `prefers-reduced-motion` media query; disable chart animations |

### Color Contrast (Verified)

See Section 8 for contrast ratio table. All color combinations meet WCAG AA (4.5:1 for text, 3:1 for large text/UI elements).

---

## 16. Internationalization (i18n) Foundation

### Current Scope: English + Indian Number Formatting

The first release is English-only, but the following conventions are established for India-centric formatting:

| Format | Convention | Example |
|--------|-----------|---------|
| **Numbers** | Indian numbering system (lakhs/crores) | `12,34,567.89` (not `1,234,567.89`) |
| **Currency** | INR with Rupee symbol | `₹12,34,567.89` |
| **Dates** | DD-MMM-YYYY (IST) | `11-Feb-2026` |
| **Times** | HH:MM:SS IST (24h) | `14:30:15 IST` |
| **Timezone** | Always display IST; market hours: 09:15 - 15:30 IST | -- |
| **Percentages** | 2 decimal places | `12.45%` |

### Number Formatting Implementation

```tsx
// utils/formatters.ts

/** Format number with Indian numbering system (lakhs, crores) */
export function formatIndianNumber(value: number, decimals = 2): string {
  return new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value);
}

/** Format as INR currency */
export function formatINR(paisa: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
  }).format(paisa / 100);
}

/** Format date in IST */
export function formatDateIST(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  }).format(new Date(iso));
}

/** Format time in IST */
export function formatTimeIST(iso: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
    timeZone: "Asia/Kolkata",
  }).format(new Date(iso));
}
```

### Future i18n Path

When Hindi/regional language support is needed, add `react-i18next` with namespace-per-page JSON translation files. All user-facing strings should already use the formatters above (not hardcoded formats).

---

## 17. Keyboard Shortcuts

### Shortcut Registry

Global shortcuts registered via `useKeyboardShortcut` hook. Disabled when a modal is open or an input is focused.

| Shortcut | Action | Context |
|----------|--------|---------|
| `B` | Open Buy order form | TradingPage |
| `S` | Open Sell order form | TradingPage |
| `Escape` | Close modal / cancel current action | Global |
| `Ctrl+K` / `Cmd+K` | Open command palette / symbol search | Global |
| `1` - `7` | Navigate to page (Dashboard, Strategies, Trading, Brokers, Simulation, Orchestrator, Settings) | Global |
| `Ctrl+Shift+K` | Kill switch (cancel all orders, requires PIN) | Global (admin only) |
| `?` | Show keyboard shortcut help overlay | Global |

### Implementation Pattern

```tsx
// hooks/useKeyboardShortcut.ts
function useKeyboardShortcut(
  key: string,
  callback: () => void,
  options?: { ctrl?: boolean; shift?: boolean; disabled?: boolean }
) {
  useEffect(() => {
    if (options?.disabled) return;

    const handler = (e: KeyboardEvent) => {
      // Skip if user is typing in an input/textarea
      const target = e.target as HTMLElement;
      if (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable) return;

      const ctrlMatch = options?.ctrl ? (e.ctrlKey || e.metaKey) : true;
      const shiftMatch = options?.shift ? e.shiftKey : true;

      if (e.key === key && ctrlMatch && shiftMatch) {
        e.preventDefault();
        callback();
      }
    };

    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [key, callback, options?.ctrl, options?.shift, options?.disabled]);
}
```

---

## 18. Responsive & Mobile Strategy

### Breakpoints

| Breakpoint | Width | Layout |
|------------|-------|--------|
| `sm` | < 640px | Mobile: sidebar hidden, hamburger menu, stacked layout |
| `md` | 640-1024px | Tablet: sidebar collapsed to 64px (icon-only), 2-column grid |
| `lg` | 1024-1280px | Desktop: sidebar expanded (240px), 3-column grid |
| `xl` | > 1280px | Wide desktop: full layout with side panels |

### Responsive Behavior per Component

| Component | Mobile (`sm`) | Tablet (`md`) | Desktop (`lg+`) |
|-----------|---------------|---------------|-----------------|
| **Sidebar** | Hidden; hamburger menu + slide-out drawer | Collapsed (64px, icon-only) | Full (240px) |
| **Header** | Compact; hide breadcrumb | Standard | Full with breadcrumb |
| **Charts** | Full-width, reduced height | Full-width | Grid cell |
| **Order form** | Bottom sheet (full-width) | Sidebar panel | Card in grid |
| **Tables** | Horizontal scroll with sticky first column | Truncated columns | Full columns |
| **StatCards** | 2-column grid | 3-column grid | 4-column grid |

### Page Priority

| Priority | Pages | Mobile optimized? |
|----------|-------|-------------------|
| Critical | Dashboard, Positions (in Trading) | Yes -- must be usable on phone |
| Important | Trading (order form), Strategies | Yes -- functional on tablet |
| Desktop-only | Scanner, Orchestrator, Settings | No -- desktop/tablet only |

### Chart Responsiveness

Lightweight Charts automatically resizes via `ResizeObserver`. The wrapper component handles:

```tsx
function ChartContainer({ children }: { children: ReactNode }) {
  const containerRef = useRef<HTMLDivElement>(null);
  // Chart auto-resizes via Lightweight Charts' built-in autoSize option
  return (
    <div ref={containerRef} className="w-full h-64 md:h-80 lg:h-96">
      {children}
    </div>
  );
}
```

---

## 19. Offline & Degraded Mode

### Network State Detection

| Scenario | Detection | Frontend Behavior |
|----------|-----------|-------------------|
| **Browser offline** | `navigator.onLine` + `offline` event | Show "Offline" banner. Pause all polling. Disable order form. Display cached data with "Last updated" timestamp. |
| **WebSocket disconnects** | `onclose` event | Show "Reconnecting..." banner (yellow). Freeze tick prices (show stale badge). Disable order form. Auto-reconnect with exponential backoff. |
| **Backend returns 503** | Axios interceptor | Show "Backend unavailable" banner. Allow viewing cached React Query data. Disable mutations. Auto-retry with backoff. |
| **Backend returns 429** | Axios interceptor | Show "Rate limited" toast. Queue subsequent requests. React Query retry handles backoff. |
| **Stale React Query cache** | `staleTime` exceeded | Show "Last updated X seconds ago" badge on affected data. Background refetch in progress. |
| **WebSocket stale symbol** | No tick for 60s during market hours | Show "Stale" badge next to symbol price in watchlist. |

### Offline Banner Component

```tsx
function OfflineBanner() {
  const isOnline = useOnlineStatus();       // navigator.onLine + events
  const wsState = useConnectionStore((s) => s.state);
  const backendAvailable = useConnectionStore((s) => s.backendAvailable);

  if (!isOnline) {
    return <Banner variant="error">You are offline. Cached data shown.</Banner>;
  }
  if (wsState === "reconnecting") {
    return <Banner variant="warning">Reconnecting to live feed...</Banner>;
  }
  if (!backendAvailable) {
    return <Banner variant="error">Backend unavailable. Read-only mode.</Banner>;
  }
  return null;
}
```

### Order Form Safety

When connectivity is degraded, the order form is **disabled** with a clear message explaining why. This prevents users from submitting orders that may fail silently or get stuck.

---

## 20. Observability & Error Tracking

### Client-Side Error Tracking

| Tool | Purpose |
|------|---------|
| Sentry (recommended) | JS error capture, breadcrumbs, session replay |
| Source maps | Uploaded to Sentry during CI build (never served to browser) |

**Setup:**

```tsx
// main.tsx
import * as Sentry from "@sentry/react";

Sentry.init({
  dsn: import.meta.env.VITE_SENTRY_DSN,
  release: import.meta.env.VITE_APP_VERSION,
  environment: import.meta.env.MODE,
  tracesSampleRate: 0.1,       // 10% performance sampling
  replaysSessionSampleRate: 0, // No session replay by default
  replaysOnErrorSampleRate: 1, // Replay on error
});
```

**Replay masking policy (mandatory when replay is enabled):**

```tsx
Sentry.init({
  // ...
  replaysSessionSampleRate: 0,
  replaysOnErrorSampleRate: 1,
  beforeSend(event) {
    // Drop sensitive headers if present
    if (event.request?.headers) {
      delete event.request.headers.Authorization;
      delete event.request.headers.Cookie;
      delete event.request.headers["X-Trading-PIN"];
    }
    return event;
  },
  integrations: [
    // Pseudocode: ensure all inputs are masked in replay
    // replayIntegration({ maskAllText: true, blockAllMedia: true })
  ],
});
```

Add an integration test that simulates PIN entry and verifies no PIN/auth data appears in replay payloads.

### Web Vitals Reporting

Core Web Vitals reported on every page navigation:

```tsx
import { onLCP, onFID, onCLS } from "web-vitals";

function reportWebVitals() {
  onLCP((metric) => sendToAnalytics("LCP", metric.value));
  onFID((metric) => sendToAnalytics("FID", metric.value));
  onCLS((metric) => sendToAnalytics("CLS", metric.value));
}
```

### Custom Metrics

Exposed for Grafana dashboards (via backend API endpoint that Pod 10 scrapes):

| Metric | Type | Description |
|--------|------|-------------|
| `frontend_ws_connection_state` | Gauge | 0=disconnected, 1=reconnecting, 2=connected |
| `frontend_tick_render_latency_ms` | Histogram | Time from WS message receipt to DOM update |
| `frontend_api_request_duration_ms` | Histogram | Axios request duration by endpoint |
| `frontend_active_subscriptions` | Gauge | Number of WebSocket channel subscriptions |
| `frontend_js_errors_total` | Counter | Unhandled JS errors |
| `frontend_cache_hit_ratio` | Gauge | React Query cache hit percentage |

### Logging Convention

```tsx
// Use structured console methods for log levels
console.debug("Tick received", { symbol, ltp });      // Development only
console.info("WebSocket connected");                    // Notable events
console.warn("Stale data for symbol", { symbol });     // Degraded state
console.error("Failed to parse WS message", { raw });  // Errors -> Sentry
```

---

## 21. Testing Strategy

### Test Pyramid

```
        ╱╲
       ╱  ╲       E2E (Playwright) -- critical user flows
      ╱────╲      - Login -> Dashboard -> Place Order
     ╱      ╲     - Strategy CRUD -> Deploy
    ╱────────╲
   ╱          ╲   Integration -- React Testing Library
  ╱            ╲  - Page components with mocked API (MSW)
 ╱──────────────╲ - Store interactions
╱                ╲
╱──────────────────╲  Unit -- Vitest
                      - Utility functions (formatters, price conversion)
                      - Store logic (auth, market, trading)
                      - Zod schema validation
                      - API response parsing
```

### Test Setup

| Tool | Purpose |
|------|---------|
| Vitest | Test runner (Vite-native, fast) |
| React Testing Library | Component testing (user-centric) |
| MSW (Mock Service Worker) | API mocking for integration tests |
| Playwright | E2E browser tests (CI pipeline) |

### Test File Convention

```
src/
├── utils/
│   ├── formatters.ts
│   ├── price.ts
│   └── __tests__/
│       ├── formatters.test.ts
│       └── price.test.ts
├── stores/
│   ├── authStore.ts
│   └── __tests__/
│       └── authStore.test.ts
├── api/
│   ├── schemas.ts
│   └── __tests__/
│       └── schemas.test.ts
└── pages/
    └── dashboard/
        ├── DashboardPage.tsx
        └── __tests__/
            └── DashboardPage.test.tsx
```

### Critical Test Scenarios

| Priority | Scenario | Type |
|----------|----------|------|
| P0 | Paisa-to-rupee conversion accuracy | Unit |
| P0 | Login -> token storage -> API auth header | Integration |
| P0 | 401 -> token refresh -> retry request | Integration |
| P0 | Order placement with PIN challenge | Integration |
| P1 | WebSocket reconnection after disconnect | Integration |
| P1 | Zod schema rejects malformed WS messages | Unit |
| P1 | Role-based UI rendering (viewer can't see order form) | Integration |
| P2 | Full login -> place order flow | E2E |
| P2 | Strategy create -> deploy -> verify status | E2E |

---

## 22. Implementation Roadmap

### Phase 1: Current State (Implemented)

- [x] React 18 + TypeScript + Vite setup
- [x] Tailwind CSS dark theme
- [x] React Router with auth guards
- [x] Zustand stores (auth, strategy, trading)
- [x] React Query integration
- [x] Axios API client with JWT interceptor
- [x] 11 UI components (design system primitives)
- [x] 7 page routes (Dashboard, Strategies, Trading, Brokers, Simulation, Orchestrator, Auth)
- [x] AppShell layout (sidebar + header)
- [x] Docker (production + dev)

### Phase 2: Core Infrastructure (Next -- P0)

- [ ] **Create `nginx.conf`** (production Docker builds are broken without it)
- [ ] WebSocket client (`api/websocket.ts` + `useWebSocket` hook)
- [ ] WebSocket subscription protocol (subscribe/unsubscribe channels)
- [ ] `marketStore` for real-time tick data (with 500-candle sliding window)
- [ ] `connectionStore` for WebSocket state + ConnectionStatus UI
- [ ] Candlestick chart integration (Lightweight Charts)
- [ ] ErrorBoundary components (app-level + page-level)
- [ ] Route-level code splitting (`React.lazy`)
- [ ] Paisa/rupee price conversion utilities (`utils/price.ts`)

### Phase 3: Security & Auth (P0)

- [ ] Token refresh flow (Axios interceptor with queue)
- [ ] `PinChallenge` modal component
- [ ] PIN-gated order placement, kill switch, broker credential changes
- [ ] RBAC: `usePermissions` hook + `RequireRole` guard component
- [ ] Role-based sidebar filtering
- [ ] Logout with server-side refresh token invalidation

### Phase 4: Forms & Validation

- [ ] React Hook Form + Zod integration
- [ ] Form components (`FormField`, `SymbolPicker`)
- [ ] Zod schemas for API response validation (`api/schemas.ts`)
- [ ] Zod schemas for WebSocket message validation
- [ ] Backtest config form validation
- [ ] Order form validation (with paisa conversion)
- [ ] Strategy create/edit form validation

### Phase 5: Analytics & Monitoring

- [ ] Recharts for equity curves and analytics
- [ ] Performance metrics dashboard
- [ ] Trade journal / history pages
- [ ] Alerts configuration page
- [ ] Sentry integration (error tracking + session replay)
- [ ] Web Vitals reporting
- [ ] Custom frontend metrics (tick latency, cache hit ratio)

### Phase 6: Polish & Optimization

- [ ] Virtual scrolling for large tables (`@tanstack/react-virtual`)
- [ ] Toast notification system (`react-hot-toast`)
- [ ] Keyboard shortcuts (`useKeyboardShortcut` hook + help overlay)
- [ ] Responsive design (mobile sidebar, tablet layout, chart resizing)
- [ ] Offline/degraded mode banners and safety
- [ ] Indian number formatting (`Intl.NumberFormat` with `en-IN`)
- [ ] date-fns integration for IST-aware date formatting
- [ ] `VITE_APP_VERSION` in UI footer

### Phase 7: Testing & Hardening

- [ ] Unit tests (formatters, price conversion, Zod schemas, store logic)
- [ ] Integration tests (auth flow, WebSocket reconnection, role gating)
- [ ] MSW mock handlers for all API endpoints
- [ ] E2E tests (Playwright: login, order placement, strategy CRUD)
- [ ] Lighthouse performance audit (verify budgets)
- [ ] Memory profiling (8-hour session heap snapshot)
- [ ] Accessibility audit (axe-core + manual keyboard testing)

---

## 23. Key Decisions & Rationale

| Decision | Rationale |
|----------|-----------|
| **Zustand over Redux** | Minimal boilerplate, excellent TypeScript support, no providers needed. Trading apps have 3-5 stores max -- Redux overhead not justified. |
| **React Query over SWR** | Better devtools, mutation support, query invalidation, built-in retry. Critical for trading data freshness. |
| **Tailwind over CSS Modules** | Utility-first speeds up iteration. Dark theme defined once in config. No CSS file sprawl. |
| **Custom components over MUI/shadcn** | Trading UI is specialized. Custom components give full control over P&L colors, chart integration, and dark theme without fighting library defaults. *Note: Implementation Blueprint references MUI -- this is superseded.* |
| **Lightweight Charts over TradingView** | Open source, 45KB gzipped, MIT license. No iframe embedding or licensing costs. Sufficient for candlestick + volume. |
| **Axios over fetch** | Interceptors (JWT injection, 401 handling, token refresh queue), request cancellation, better TypeScript types. |
| **Vite over Next.js** | SPA is sufficient (no SSR needed). Vite is faster HMR, simpler config, and Nginx handles routing. |
| **Dark theme only** | Trading apps are used in extended sessions. Dark backgrounds reduce eye strain and provide better chart contrast. |
| **Zod for validation** | Runtime type safety for API responses and WebSocket messages. Prevents silent data corruption. Discriminated unions for WS message types. |
| **Paisa integer convention** | Avoids floating-point errors in price calculations. All conversion happens at the frontend boundary (display and input). |
| **Indian number formatting** | Target user base is Indian traders. `12,34,567` (lakhs/crores) is expected, not `1,234,567`. |
| **localStorage + httpOnly cookie** | Access token in localStorage for JS access; refresh token in httpOnly cookie for XSS protection. Best compromise for SPA security. |

---

## 24. Integration Points with Other Pods

| Pod | Integration | Transport | Direction |
|-----|-------------|-----------|-----------|
| Pod 5 (Backend) | REST API | HTTP via Nginx proxy | Request/Response |
| Pod 5 (Backend) | WebSocket bridge | WS via Nginx proxy | Server push |
| Pod 5 (OMS) | Order placement/status | REST via Backend API (PIN-gated) | Bidirectional |
| Pod 6 (Engine) | Strategy status | REST via Backend API | Read-only |
| Pod 8 (Simulation) | Backtest/Paper results | REST via Backend API | Request/Response |

**Important:** Pod 9 never communicates directly with Pods 1-4, 6-8. All communication flows through Pod 5 (Backend), which acts as the API gateway.

---

## 25. Decision Records (ADR-lite)

Major architecture choices should be documented in ADR-lite format to preserve context over time.

### ADR Template

```md
### ADR-<id>: <decision title>

- Date: YYYY-MM-DD
- Status: proposed | accepted | superseded | deprecated
- Owners: Pod 9, Pod 5
- Context: <what problem are we solving?>
- Decision: <what we chose>
- Alternatives considered:
  - Option A: <reason rejected>
  - Option B: <reason rejected>
- Operational impact: <metrics, deployment, runbook changes>
- Security impact: <auth, RBAC, secrets, CSP, etc.>
- Rollback trigger: <what metric or incident causes rollback>
- Rollback plan: <exact steps>
```

### Required ADRs for Pod 9

| ADR ID | Decision Area |
|--------|----------------|
| ADR-009-01 | Access token storage mode (`localStorage` vs cookie-centric) |
| ADR-009-02 | WebSocket throttling semantics (latest-wins + OHLC rollup) |
| ADR-009-03 | Subscription caps (4 active charts / 200 symbols max) |
| ADR-009-04 | Chart update strategy (`series.update()` imperative path) |
| ADR-009-05 | Readiness policy (`/ready` vs `/ready/upstream`) |

---

## 26. SLO & Error Budget

### Frontend SLO Targets

| SLI | SLO Target | Window | Measurement |
|-----|------------|--------|-------------|
| Frontend availability (`/health`) | >= 99.90% | 30 days | K8s probe logs |
| Upstream reachability (`/ready/upstream`) | >= 99.50% | 30 days | Nginx + backend health |
| Tick-to-render latency | p99 < 50ms | 1 day rolling | `performance.measure` |
| WebSocket reconnect time | p99 < 5s | 1 day rolling | client telemetry |
| Page interaction latency (INP) | p75 < 200ms | 28 days | Web Vitals |
| Initial dashboard load | p95 < 2.0s | 7 days | RUM/Lighthouse CI |

### Error Budget

| SLO | Monthly Error Budget |
|-----|-----------------------|
| 99.90% frontend availability | 43m 49s downtime/month |
| 99.50% upstream reachability | 3h 39m downtime/month |

### Burn-Rate Alerts

| Burn Rate | Duration | Action |
|-----------|----------|--------|
| > 14x | 5 min | Page on-call immediately |
| > 6x | 30 min | Escalate + freeze non-critical deploys |
| > 2x | 6 hr | Prioritize reliability fixes over feature work |

---

## 27. Configuration Surface (Tunable Runtime Controls)

All runtime knobs must have defaults, bounds, and ownership.

| Key | Default | Safe Range | Owner | Purpose |
|-----|---------|------------|-------|---------|
| `VITE_API_URL` | `/api/v1` | URL | Pod 9 | REST base URL |
| `VITE_WS_URL` | `/ws` | URL | Pod 9 | WebSocket endpoint |
| `VITE_APP_VERSION` | `unknown` | semver/git sha | CI | Build identity |
| `WS_MAX_SYMBOLS` | `200` | `50-500` | Pod 5 bridge | Max subscribed symbols |
| `WS_TICK_MAX_HZ` | `4` | `1-10` | Pod 5 bridge | Throttle per symbol |
| `WS_HEARTBEAT_SEC` | `30` | `10-60` | Pod 9 | Ping interval |
| `WS_PONG_TIMEOUT_SEC` | `10` | `3-30` | Pod 9 | Reconnect threshold |
| `TICK_STALE_MS` | `60000` | `10000-300000` | Pod 9 | Stale symbol badge threshold |
| `RQ_STALE_MS` | `30000` | `1000-300000` | Pod 9 | React Query stale time |
| `RQ_GC_MS` | `300000` | `60000-1800000` | Pod 9 | React Query cache gc |
| `MARKET_WINDOW_CANDLES` | `500` | `100-5000` | Pod 9 | In-memory candle cap per symbol |
| `MAX_WS_MSG_BYTES` | `65536` | `8192-262144` | Pod 5 bridge | Message size guardrail |

**Rule:** if a key changes runtime behavior, add it here before rollout.

---

## 28. API/WebSocket Contract Versioning

### Versioning Policy

| Contract | Version Field | Transport | Backward Compatibility |
|----------|---------------|-----------|------------------------|
| REST | `/api/v1` path version | HTTP | `v1` maintained until `v2` reaches parity |
| WebSocket | `protocol_version` in auth ack | WS | Server supports latest and previous minor |

### WebSocket Handshake (Versioned)

```json
// Client -> Server
{ "type": "auth", "token": "<jwt>", "protocol_version": "1.1", "request_id": "..." }

// Server -> Client
{
  "type": "auth_ok",
  "protocol_version": "1.1",
  "request_id": "...",
  "ts_ms": 1739270400000,
  "session_id": "...",                 // compatibility top-level field
  "payload": { "session_id": "...", "username": "..." }
}
```

**Compatibility note:** the backend emits an envelope (`payload`, `request_id`, `ts_ms`) and keeps top-level `session_id` for clients using the earlier handshake shape.

### Deprecation Policy

| Stage | Duration | Requirement |
|-------|----------|-------------|
| Announce | Day 0 | Mark field/event as deprecated in docs + changelog |
| Dual support | >= 2 releases | Accept old and new fields simultaneously |
| Remove old | After dual window | Major/minor bump + migration note |

**Rule:** WebSocket message type removals require a migration note and canary validation.

---

## 29. Failure Injection / Chaos Test Matrix

Run these tests in staging before major releases.

| Test ID | Injection | Expected Behavior | Pass Criteria |
|---------|-----------|-------------------|---------------|
| CH-01 | Drop WS connection every 30s for 10 min | Client reconnects, shows banner, no crash | p99 reconnect < 5s |
| CH-02 | Backend returns 503 for 20% requests | UI enters read-only degraded mode | No order submission while degraded |
| CH-03 | Burst ticks at 5x normal | Batching keeps UI responsive | INP remains < 200ms p75 |
| CH-04 | Malformed WS payloads | Zod rejects + logs warning | Zero unhandled exceptions |
| CH-05 | Slow API (`>5s`) | Loading state + retry policy | No blocked main thread |
| CH-06 | Time skew (+/- 30s) between client/server | Stale logic uses server timestamp | No false stale badges |
| CH-07 | Memory soak (8h session) | Sliding window evicts old candles | Browser memory < 500MB |
| CH-08 | Feature flag rollback during session | Graceful fallback to old behavior | No reload required for safety flags |

---

## 30. Browser Compatibility Matrix

| Feature | Chrome | Edge | Firefox | Safari | Fallback |
|---------|--------|------|---------|--------|----------|
| React 18 SPA | 110+ | 110+ | 110+ | 16+ | Not supported below baseline |
| WebSocket | Yes | Yes | Yes | Yes | Long-polling not planned |
| ResizeObserver | Yes | Yes | Yes | Yes | Window resize listener (reduced fidelity) |
| PerformanceObserver (Web Vitals) | Yes | Yes | Partial | Partial | Send limited metrics where unavailable |
| `requestAnimationFrame` batching | Yes | Yes | Yes | Yes | `setTimeout(16ms)` emergency fallback |
| Intl `en-IN` formatting | Yes | Yes | Yes | Yes | Polyfill if missing |

**Browser support policy:** last 2 stable versions for Chromium browsers, modern Firefox, Safari 16+.

---

## 31. Tracing and Correlation IDs

### Correlation Strategy

| Header | Producer | Consumer | Purpose |
|--------|----------|----------|---------|
| `X-Request-ID` | Browser (if absent, Nginx generates) | Pod 5 logs/traces | Request correlation |
| `traceparent` | Browser (OpenTelemetry) | Pod 5 services | Distributed tracing |
| `X-Session-ID` | Pod 5 WS auth ack | Browser + backend logs | Session-level debugging |

### Nginx Forwarding Requirements

Ensure proxy forwards correlation headers:

```nginx
proxy_set_header X-Request-ID $request_id;
proxy_set_header traceparent $http_traceparent;
```

### Logging Convention

- Frontend errors include `request_id` and `session_id` when available.
- Backend logs must echo incoming `X-Request-ID`.
- Incident runbooks reference correlation IDs as first triage step.

---

## 32. Data Retention & Privacy (Frontend)

### Data Classification

| Category | Example | Storage | Retention |
|----------|---------|---------|-----------|
| Authentication | JWT access token, role | Browser storage/cookie | Token TTL |
| Trading metadata | Order IDs, symbol, status | In-memory + query cache | Session + cache gc |
| PII | Username/email (if displayed) | In-memory only | Session |
| Error telemetry | Stack traces, route, build version | Sentry/monitoring backend | 30-90 days (env-specific) |

### Privacy Rules

1. Never log credentials, PIN, refresh tokens, or full JWT payloads.
2. Mask order payload fields in client error reports where not required.
3. Redact headers (`Authorization`, cookies) before telemetry export.
4. Session replay (if enabled) must mask inputs and disable on auth/PIN screens.

---

## 33. Rollout and Feature Flag Strategy

### Rollout Phases

| Phase | Scope | Guardrails |
|-------|-------|------------|
| Canary | Internal users only | Monitor INP, WS reconnect, JS errors |
| Pilot | 5-10% users | Auto-rollback if error budget burn > 6x |
| Gradual | 25% -> 50% -> 100% | Hold each step for one trading day |
| Full | 100% | Post-release verification checklist |

### Feature Flags (Recommended)

| Flag | Default | Purpose |
|------|---------|---------|
| `ff_ws_batching` | on | Enable rAF tick batching |
| `ff_ws_symbol_cap` | on | Enforce subscription limit |
| `ff_cookie_auth_mode` | off | Enable high-security cookie-centric token mode |
| `ff_virtualized_tables` | off | Rollout table virtualization safely |
| `ff_chart_imperative_updates` | on | Use direct `series.update()` path |

### Auto-Rollback Triggers

- p99 reconnect time > 10s for 15 min
- JS errors increase > 3x baseline for 15 min
- INP p75 > 300ms for 30 min
- Order action failure rate > 2% for 10 min

Rollback should be possible by flag change first; binary rollback second.

---

## 34. UI Feature Enhancements (Industry-Inspired)

This section proposes high-impact UI capabilities inspired by mature algo trading systems such as Freqtrade, Jesse, Hummingbot, and other professional trading platforms.

### Inspiration Mapping

| Inspiration | Strength | Pod 9 Enhancement |
|-------------|----------|-------------------|
| Freqtrade | strategy analytics, experiment workflows | Experiment comparison workspace with baseline pinning |
| Jesse | clean trade lifecycle visibility, replay-style analysis | Trade journal + candle-by-candle trade replay |
| Hummingbot | bot control UX and status transparency | Bot control center with heartbeat, inventory/risk status |
| Pro OMS consoles | risk-first pre-trade checks | Risk preview modal before order submit |
| TradingView-like workflows | fast chart interaction | Multi-chart layouts + linked cursors + fast symbol switching |

### Priority Feature Roadmap

#### P0 (Safety + Operational Clarity)

1. **Global Risk Banner**
   - Always-visible risk state (`normal`, `degraded`, `kill-switch-active`)
   - Read-only lock state when backend/WS is unavailable

2. **Risk Preview + Confirm Modal**
   - Before submit: estimated slippage, margin/capital impact, policy checks, and PIN challenge
   - Explicit accept/abort with audit event

3. **Live Strategy Health Matrix**
   - Columns: strategy, state, heartbeat age, open positions, drawdown, broker route
   - Fast filters: `active`, `errored`, `stale-heartbeat`

#### P1 (Research-to-Execution Loop)

4. **Experiment Comparison Workspace**
   - Compare backtest runs side-by-side (PnL, Sharpe, drawdown, win-rate, latency)
   - Pin a baseline and show deltas (absolute and %)

5. **Trade Journal + Replay**
   - Replay session timeline with candles + order markers + fills
   - "Why this trade?" panel: signal rules and risk checks at execution time

6. **Connection Diagnostics Drawer**
   - WS RTT, reconnect count, stale symbol count, upstream readiness, API error rate
   - One-click export for incident debugging

#### P2 (Advanced Portfolio UX)

7. **Exposure Heatmap**
   - Sector/symbol concentration and correlated risk clusters
   - Alerts for concentration and drawdown threshold proximity

8. **Template-Driven Bot Presets**
   - Profiles: `conservative`, `balanced`, `aggressive`, `research`
   - Maps presets to strategy/risk parameter bundles

9. **Command Palette (`Ctrl/Cmd+K`)**
   - Jump to symbol, deploy strategy, pause all, open diagnostics, open replay

### Route and Component Additions

| Route | Purpose |
|------|---------|
| `/control-center` | Unified live operations and bot status |
| `/experiments` | Backtest/experiment comparison |
| `/journal` | Trade history and replay |
| `/diagnostics` | Connectivity and runtime diagnostics |

| Component | Purpose |
|----------|---------|
| `RiskPreviewModal` | Pre-trade checks + confirm + PIN |
| `StrategyHealthTable` | Live strategy and heartbeat state |
| `ExperimentDiffCard` | Metric deltas vs baseline |
| `TradeReplayChart` | Timeline + fills over candles |
| `ConnectionDiagnosticsDrawer` | WS/API health visibility |
| `ExposureHeatmap` | Portfolio concentration visualization |

### Implementation Guardrails

- All privileged actions must reuse RBAC + PIN security gates.
- Heavy views (replay, heatmap, large tables) must be lazy-loaded and virtualized.
- All new actions emit structured observability events (`request_id`, `session_id`, route, action type).
- Keyboard-first operation is mandatory for high-frequency workflows.

---

## Appendix A: TypeScript Types

The `lib/types.ts` file defines all shared types. Target: migrate to `api/types.ts`.

### Enums (Aligned with OMS_ARCHITECTURE.md + STRATEGY_ORCHESTRATOR_ARCHITECTURE.md)

```tsx
// Order enums
export type OrderStatus = "new" | "submitted" | "accepted" | "partial"
  | "filled" | "cancelled" | "rejected" | "expired" | "error";

export type OrderSide = "BUY" | "SELL";

export type OrderType = "MARKET" | "LIMIT" | "SL" | "SL_M";

export type ProductType = "MIS" | "CNC" | "NRML";

// Terminal order states (no further transitions)
export const TERMINAL_ORDER_STATES: OrderStatus[] = [
  "filled", "cancelled", "rejected", "expired", "error"
];

// Strategy enums
export type StrategyState = "pending" | "deploying" | "active" | "paused"
  | "stopping" | "stopped" | "error";

export type StrategyType = "momentum" | "pairs" | "arbitrage"
  | "mean_reversion" | "hft" | "research";

export type LatencyPriority = "critical" | "high" | "normal" | "low";

// Auth
export type UserRole = "admin" | "trader" | "viewer";
```

### Key Interfaces

```tsx
// Auth
interface TokenResponse {
  access_token: string;
  token_type: string;
  role: UserRole;
}

// Strategy
interface Strategy {
  id: string;
  name: string;
  type: StrategyType;
  parameters: Record<string, unknown>;
  state: StrategyState;
  created_at: string;
  updated_at: string;
}

interface StrategySession {
  strategy_id: string;
  session_id: string;
  state: StrategyState;
  strategy_type: StrategyType;
  subscribed_symbols: string[];
  broker_mapping: Record<string, string>;
  deployed_at: string;
  last_heartbeat: string;
  error_message?: string;
  metrics?: Record<string, number>;
}

// Trading (prices in paisa)
interface Order {
  id: string;
  symbol: string;
  side: OrderSide;
  type: OrderType;
  product: ProductType;
  qty: number;
  price: number;            // paisa
  trigger_price?: number;   // paisa
  status: OrderStatus;
  filled_qty: number;
  avg_price: number;        // paisa
  placed_at: string;
  updated_at: string;
}

interface PlaceOrderRequest {
  symbol: string;
  side: OrderSide;
  type: OrderType;
  product: ProductType;
  qty: number;
  price?: number;           // paisa (required for LIMIT, SL)
  trigger_price?: number;   // paisa (required for SL, SL_M)
}

interface Position {
  symbol: string;
  product: ProductType;
  qty: number;
  avg_price: number;        // paisa
  ltp: number;              // paisa
  pnl: number;              // paisa
  pnl_percent: number;      // percentage (float)
}

// Simulation
interface BacktestConfig {
  strategy_id: string;
  start_date: string;
  end_date: string;
  initial_capital: number;  // paisa
  symbols: string[];
}

interface BacktestResult {
  id: string;
  status: "running" | "completed" | "failed";
  metrics?: BacktestMetrics;
  equity_curve?: Array<{ date: string; equity: number }>; // equity in paisa
}

interface BacktestMetrics {
  total_return: number;
  sharpe_ratio: number;
  max_drawdown: number;
  win_rate: number;
  total_trades: number;
}

// Orchestrator
interface OrchestratorStatus {
  active_sessions: StrategySession[];
  total_subscriptions: number;
  conflicts: ConflictLog[];
}
```

## Appendix B: Tailwind Config

Custom theme defined in `tailwind.config.js`:

```js
/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "Fira Code", "monospace"],
      },
      colors: {
        surface: {
          900: "#0f172a",
          800: "#1e293b",
          700: "#334155",
          600: "#475569",
        },
        profit: "#10b981",
        loss: "#ef4444",
        primary: {
          DEFAULT: "#6366f1",
          hover: "#818cf8",
          muted: "#4f46e5",
        },
        warn: "#f59e0b",
        info: "#0ea5e9",
      },
    },
  },
  plugins: [
    // Custom utility for tabular numbers (price alignment)
    function ({ addUtilities }) {
      addUtilities({
        ".font-mono-price": {
          "font-family": "'JetBrains Mono', 'Fira Code', monospace",
          "font-variant-numeric": "tabular-nums",
        },
      });
    },
  ],
};
```

## Appendix C: Performance Risk Matrix

Cross-reference of performance risks, their severity, and mitigation status. Use this to prioritize implementation work.

| # | Risk | Severity | Mitigation | Status |
|---|------|----------|------------|--------|
| 1 | **Tick storm without batching** -- 800 msg/sec causes 800 React re-renders | Critical | rAF-based tick batching (Section 14) | Design complete, code not implemented |
| 2 | **No code splitting** -- all pages in one bundle | High | `React.lazy` per route + Vite `manualChunks` (Sections 4, 9) | Mitigated in code (`src/App.tsx`, `vite.config.ts`) |
| 3 | **Table re-render storm** -- inline column defs + index keys | High | `useMemo` for columns, `keyExtractor` prop, `React.memo` wrapper (Section 14) | Design complete, code not implemented |
| 4 | **8-hour memory leak** -- no eviction for ticks, queries, charts | High | 500-candle window, `gcTime: 5min`, `chart.remove()` cleanup (Section 14) | Design complete, code not implemented |
| 5 | **Nginx proxy buffering WebSocket** -- default `proxy_buffering on` adds latency | Medium | `proxy_buffering off` in nginx.conf (Section 9) | Mitigated in code (`services/frontend/nginx.conf`) |
| 6 | **No Vite chunk splitting** -- vendors not separated | Medium | `manualChunks` config (Section 9) | Mitigated in code (`vite.config.ts`) |
| 7 | **Chart driven by React renders** -- 16ms per tick instead of 1ms | Medium | Imperative `series.update()` via Zustand `.subscribe()` (Section 7) | Design complete, code not implemented |
| 8 | **Subscription limit undefined** -- Pod 5 WS bridge overload | Medium | 200-symbol cap, 4 ticks/sec/symbol throttle at bridge (Section 6) | Design complete, enforcement not built |
| 9 | **No `refetchOnReconnect`** -- stale data after WS reconnect | Low | `refetchOnReconnect: "always"` in QueryClient config (Section 5) | Mitigated in code (`src/App.tsx`) |
| 10 | **Font loading delay** -- Inter + JetBrains Mono from Google Fonts | Low | `font-display: swap` + preload hints in `index.html` | Not addressed |

### Resource Constraints (from SYSTEM_ARCHITECTURE.md)

| Resource | Budget | Impact |
|----------|--------|--------|
| Pod 9 CPU | 0.25-0.5 cores | Nginx gzip at level 6 is safe; level 9 would saturate |
| Pod 9 RAM | 256 MB | Nginx + static files only; browser handles all app logic |
| Frontend-Backend latency | < 50ms | Nginx `proxy_buffering off` + keep-alive required |
| System tick throughput | 10,000+ ticks/sec | Browser sees max ~800/sec after Pod 5 throttling |
| Browser memory (8h) | < 500 MB | Sliding window + GC + chart dispose required |

---

## Appendix D: Current Implementation Snapshot (2026-02-11)

This snapshot reflects the currently implemented behavior across Pod 9 frontend and Pod 5 backend integration points.

### Implemented and Aligned

- **Auth contract:** `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/me`, `/auth/pin-verify` available.
- **Token model:** access token (15m) + refresh token (7d), refresh rotation enabled.
- **Transport compatibility:** backend accepts bearer header and `access_token` cookie for API auth.
- **RBAC/PIN enforcement:** sensitive backend routes protected with role checks and `X-Trading-PIN`.
- **WebSocket baseline:** `/ws` auth-first protocol, ping/pong, subscribe/unsubscribe, request IDs, protocol version field.
- **WS session controls:** Redis-backed WS session tracking and local forced disconnect on logout.
- **Frontend performance:** route-level lazy loading implemented, vendor chunk splitting configured.
- **Nginx WS path:** `/ws` and `/ws/*` both routed by `location ^~ /ws`.

### Partial / Compatibility Mode

- **Frontend auth store:** still persists access token/role/username in localStorage for compatibility mode.
- **Cookie-centric mode:** backend cookies are active; frontend still keeps compatibility token path for progressive migration.
- **WS handshake shape:** backend emits envelope fields plus top-level `session_id` for backward compatibility.
- **Price input contract:** backend accepts `price_paisa` (preferred) and `price` (compatibility conversion path).

### Not Yet Implemented (from design intent)

- **Full frontend WS client architecture:** dedicated `api/websocket.ts` and `useWebSocket` hook with complete typed dispatch pipeline.
- **End-to-end Zod validation pipeline:** API and WS runtime schema validation integrated across all UI entry points.
- **Security test automation:** CI checks for PIN/auth header redaction in logs/traces/replay payloads.
- **Chart-specific runtime optimization:** active lightweight-charts integration with Zustand subscription-based imperative updates.

### Operational Verification Commands

```bash
# Frontend production build check
cd main-system/services/frontend && npm run build

# Backend syntax check
cd main-system/services/backend && python -m compileall src
```

---

## Appendix E: Design-to-Implementation Alignment Checklist

Quick audit table mapping key design requirements to current code locations.

| Design Item | Implementation File(s) | Status |
|---|---|---|
| Auth endpoints (`login`, `refresh`, `logout`, `me`, `pin-verify`) | `services/backend/src/api/v1/endpoints/auth.py` | Implemented |
| Access/refresh lifetime (15m/7d) | `services/backend/src/core/config.py`, `services/backend/src/core/auth.py` | Implemented |
| Cookie + bearer compatibility for access token | `services/backend/src/core/auth.py`, `services/backend/src/api/v1/endpoints/auth.py` | Implemented |
| Refresh-token rotation + revocation (Redis-backed) | `services/backend/src/core/auth.py`, `services/backend/src/main.py` | Implemented |
| RBAC enforcement on trading/strategy/orchestrator routes | `services/backend/src/api/v1/endpoints/trading.py`, `services/backend/src/api/v1/endpoints/strategies.py`, `services/backend/src/api/v1/endpoints/orchestrator.py` | Implemented |
| PIN-gated sensitive operations (`X-Trading-PIN`) | `services/backend/src/core/auth.py`, `services/backend/src/api/v1/endpoints/trading.py`, `services/backend/src/api/v1/endpoints/orchestrator.py` | Implemented |
| Route-specific rate limits (login/PIN/order/orchestrator actions) | `services/backend/src/core/rate_limit.py`, `services/backend/src/api/v1/endpoints/auth.py`, `services/backend/src/api/v1/endpoints/trading.py`, `services/backend/src/api/v1/endpoints/orchestrator.py` | Implemented |
| WebSocket auth-first protocol with heartbeat + subscriptions | `services/backend/src/main.py` | Implemented |
| WS envelope (`request_id`, `protocol_version`, `ts_ms`, `payload`) + top-level compatibility `session_id` | `services/backend/src/main.py` | Implemented |
| WS session tracking + logout disconnect behavior | `services/backend/src/main.py`, `services/backend/src/notifications/in_app_notifier.py`, `services/backend/src/api/v1/endpoints/auth.py` | Implemented (multi-pod global disconnect pending) |
| WS proxy correctness (`/ws` and `/ws/*`) | `services/frontend/nginx.conf` | Implemented |
| Nginx WS low-latency proxying (`proxy_buffering off`) | `services/frontend/nginx.conf` | Implemented |
| React Query defaults (`gcTime`, `refetchOnReconnect`, mutation retry) | `services/frontend/src/App.tsx` | Implemented |
| Route-level code splitting (`React.lazy`) | `services/frontend/src/App.tsx` | Implemented |
| Vite vendor chunk strategy | `services/frontend/vite.config.ts` | Implemented |
| Frontend role state + route role guards | `services/frontend/src/stores/authStore.ts`, `services/frontend/src/App.tsx`, `services/frontend/src/pages/auth/LoginPage.tsx` | Implemented |
| Paisa-first order contract with compatibility fallback | `services/backend/src/api/v1/endpoints/trading.py`, `services/frontend/src/lib/api.ts` | Implemented |
| Full dedicated frontend WS client module (`api/websocket.ts`, `useWebSocket`) | Planned paths in Section 6 | Not implemented |
| Full Zod runtime validation for API + WS payloads | Planned paths in Section 13 | Not implemented |
| CI security tests for PIN/auth redaction in logs/telemetry | CI/security test suite | Not implemented |

---

## Appendix F: Concurrency Model

### F.1 Main Thread Budget

The browser main thread must handle rendering, JavaScript execution, and user input within a **16.6ms frame budget** (60fps). The following components compete for main thread time:

| Activity | Budget per Frame | Notes |
|----------|-----------------|-------|
| React reconciliation (tick batch) | < 4ms | Batched via `requestAnimationFrame`; single Zustand update per frame |
| React reconciliation (user interaction) | < 8ms | Route transitions, form inputs, modal opens |
| Layout + paint | < 4ms | Tailwind utility classes minimize reflows |
| Garbage collection | ~1ms (amortized) | Keep object allocation low; reuse tick buffer Map |
| **Headroom** | **~3ms** | Safety margin for browser internals |

### F.2 WebSocket Lifecycle

```
App Mount
  │
  ├── 1. Auth: obtain JWT access token
  │
  ├── 2. WS Connect: new WebSocket("/ws")
  │       ├── onopen → send { type: "auth", token: accessToken }
  │       ├── server responds { type: "auth_ok", session_id }
  │       └── subscribe: send { type: "subscribe", symbols: [...] }
  │
  ├── 3. Steady State
  │       ├── Incoming ticks → tickBuffer (Map<symbol, tick>)
  │       │     └── requestAnimationFrame → flushTicks → Zustand batch update
  │       ├── Incoming orders/fills → dispatch immediately (low frequency)
  │       └── Heartbeat: ping every 30s, expect pong within 10s
  │
  ├── 4. Reconnect (on disconnect / pong timeout)
  │       ├── Exponential backoff: 1s → 2s → 4s → 8s → max 30s
  │       ├── Re-auth on connect (token may have refreshed)
  │       ├── Re-subscribe to all active symbols
  │       └── connectionStore.setReconnecting(true) → UI shows indicator
  │
  └── 5. Teardown (on logout or unmount)
          ├── Send { type: "unsubscribe_all" }
          ├── ws.close(1000, "logout")
          └── Clear tickBuffer, cancel rAF
```

### F.3 Web Worker Considerations (Future)

Currently all processing runs on the main thread. Future optimization candidates:

| Candidate | Benefit | Complexity | Priority |
|-----------|---------|-----------|----------|
| Tick deserialization + validation | Offload JSON.parse + Zod to worker thread | Medium -- requires `postMessage` serialization overhead | Low (current load < 800 msg/s is manageable) |
| Chart data aggregation | OHLCV candle building from ticks for Lightweight Charts | Medium -- worker builds candles, posts to main thread | Medium (useful for 4h+ sessions) |
| Backtest result processing | Parse large backtest result JSON (100K+ trades) | Low -- one-shot transfer | High (prevents UI freeze on result load) |

### F.4 Async Operation Summary

| Operation | Mechanism | Concurrency Limit | Timeout |
|-----------|-----------|-------------------|---------|
| API calls (REST) | Axios + React Query | 6 per host (browser default) | 30s (Axios default) |
| WebSocket | Single persistent connection | 1 (multiplexed via message types) | Heartbeat: 30s ping, 10s pong deadline |
| Token refresh | Axios interceptor (queued) | 1 in-flight refresh at a time (mutex) | 10s |
| Route lazy load | `React.lazy` + `import()` | Browser controls concurrency | N/A (no timeout) |
| Image/asset load | Browser native | 6 per host | N/A |

---

## Appendix G: Error Handling Matrix

Consolidated from Sections 12, 19, and 29 into structured per-layer format.

| Layer | Error | Detection | Recovery | User Impact |
|-------|-------|-----------|----------|-------------|
| **API (Axios)** | 401 Unauthorized | Interceptor status check | Auto-refresh token; retry original request once | Transparent if refresh succeeds; redirect to login if fails |
| **API (Axios)** | 403 Forbidden | Interceptor status check | Toast "Access denied"; no retry | Action blocked; user sees error toast |
| **API (Axios)** | 429 Rate Limited | Interceptor status check | Toast warning; React Query exponential backoff retry | Brief delay; user sees "Rate limited" toast |
| **API (Axios)** | 500 Server Error | Interceptor status ≥ 500 | Toast "Server error"; React Query retry 1x after 1s | Degraded; user may retry manually |
| **API (Axios)** | 503 Service Unavailable | Interceptor status = 503 | `connectionStore.setBackendUnavailable(true)` → degraded mode banner | Full degraded mode; cached data only |
| **API (Axios)** | Network error (offline) | `navigator.onLine` + Axios error | Switch to offline mode (Section 19); queue mutations | Stale data displayed; mutations queued |
| **WebSocket** | Connection refused | `ws.onerror` callback | Exponential backoff reconnect (1s→30s) | "Reconnecting..." indicator in header |
| **WebSocket** | Auth rejected | Server sends `{ type: "auth_error" }` | Refresh JWT, reconnect | Brief reconnect; transparent |
| **WebSocket** | Heartbeat timeout (>10s) | Missing pong after ping | Close + reconnect with backoff | Brief tick gap (~2-5s) |
| **WebSocket** | Malformed message | `JSON.parse` throws or Zod validation fails | Log error; drop message; increment error counter | Single update missed |
| **React Query** | Query fetch failure | `isError` state | Retry 1x (queries); show `<ErrorMessage>` on persistent failure | Error message replaces component content |
| **React Query** | Mutation failure | `onError` callback | No auto-retry (mutations); toast error; user retries manually | Action failed; user sees error toast |
| **React** | Component render crash | `ErrorBoundary` catches | Outer boundary: `<CriticalError>` (app shell); inner: `<PageError>` (per route) | Page shows error fallback; other pages unaffected |
| **Global** | Unhandled promise rejection | `window.onunhandledrejection` | Capture to Sentry; log to console | No UI impact (unless cascading) |
| **Global** | Uncaught JS error | `window.onerror` | Capture to Sentry; ErrorBoundary catches if in React tree | Depends on location; ErrorBoundary may catch |
| **Chart** | Lightweight Charts data error | `try/catch` around `series.update()` | Skip bad data point; log warning | Single candle/tick may be missing |
| **Auth** | Refresh token expired (7d) | 401 on refresh endpoint | Clear auth store; redirect to `/login` | Session ends; user must re-authenticate |

