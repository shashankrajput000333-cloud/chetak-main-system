# Frontend State Flow

> Covers how data moves through the visor frontend: API polling, WebSocket events, Zustand stores, and React rendering.

## Data Flow Overview

```
                          ┌─────────────┐
                          │   forge     │
                          │  (backend)  │
                          └──┬──────┬───┘
                             │      │
                    REST API │      │ WebSocket
                    (HTTP)   │      │ (/ws)
                             │      │
              ┌──────────────▼──┐ ┌─▼────────────────┐
              │  TanStack Query │ │  WebSocket Client  │
              │  (server state) │ │  (api/websocket.ts)│
              │                 │ │                    │
              │  refetchInterval│ │  onMessage()       │
              │  staleTime      │ │  reconnect logic   │
              └────────┬────────┘ └─────────┬──────────┘
                       │                    │
                       │  query.data        │  store.setState()
                       ▼                    ▼
              ┌──────────────────────────────────┐
              │       Zustand Stores (9)          │
              │                                    │
              │  authStore     → token, role        │
              │  marketStore   → ticks, watchlist   │
              │  tradingStore  → orders, positions  │
              │  strategyStore → strategies, active │
              │  connectionStore → ws state, ping   │
              │  riskStore     → VaR, killSwitch    │
              │  optionsStore  → chain, greeks      │
              │  analyticsStore → perf, attribution │
              │  reportingStore → reports, exports  │
              └───────────────┬────────────────────┘
                              │
                              │  useStore(selector)
                              ▼
              ┌──────────────────────────────────┐
              │       React Components            │
              │                                    │
              │  Pages → Layout → UI Primitives    │
              │                                    │
              │  Re-render only when selected       │
              │  state slice changes               │
              └────────────────────────────────────┘
```

## Server State (TanStack Query)

TanStack Query manages all HTTP API data. Components use `useQuery()` hooks that handle caching, background refetching, and error states.

### Key Query Patterns

| Pattern | Example | Config |
|---------|---------|--------|
| **Polling** | Kill switch status | `refetchInterval: 3000` (every 3s) |
| **Stale time** | Strategy list | `staleTime: 30_000` (30s) |
| **On-demand** | Backtest results | `enabled: false` → manual trigger |
| **Mutations** | Toggle kill switch | `useMutation()` + `invalidateQueries()` |

### Query Client Configuration

```typescript
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,                        // One retry on failure
      staleTime: 30_000,               // 30s before considered stale
      gcTime: 5 * 60 * 1000,           // 5 min garbage collection
      refetchOnWindowFocus: false,      // Don't refetch on tab switch
      refetchOnReconnect: "always",     // Always refetch after reconnect
    },
    mutations: { retry: 0 },           // No retry for mutations
  },
});
```

## Client State (Zustand)

Zustand stores hold UI state and WebSocket-driven real-time data. Each store is independent — cross-store reads use `useOtherStore.getState()` (synchronous, not hooks) to avoid circular dependencies.

### Store Interactions

```
WebSocket tick message
    → marketStore.updateTick(symbol, price, volume)
    → React re-renders price displays (via selector)

User clicks "Place Order"
    → tradingStore.submitOrder(details)
    → API mutation → invalidate orders query
    → tradingStore.addPendingOrder(order)

Kill switch toggled
    → API mutation → refetch kill switch query
    → AppShell renders KillSwitchBanner (animated)
    → All trading buttons check killSwitchActive flag

Login
    → authStore.login(token, username, role)
    → localStorage: chetak_token, chetak_username, chetak_role
    → Axios interceptor reads token on every request
```

### Auth Flow

```
LoginPage                        authStore               Axios Interceptor
    |                                |                           |
    |-- submit(user, pass) --------> |                           |
    |                                |-- POST /auth/login -----> |
    |                                |<-- { token, role } ------- |
    |                                |                           |
    |                                |-- localStorage.set() ---> |
    |                                |-- setState({ token }) --> |
    |                                |                           |
    |<-- redirect to / ------------- |                           |
    |                                                            |
    |           (subsequent requests)                            |
    |                                |-- getState().token -----> |
    |                                |   attach Bearer header    |
    |                                                            |
    |           (401 response)                                   |
    |                                |<-- interceptor catches -- |
    |                                |-- logout() → clear state  |
    |<-- redirect to /login -------- |                           |
```

## WebSocket Events

| Event | Direction | Handler | Store Updated |
|-------|-----------|---------|---------------|
| `tick` | Server → Client | `onTick()` | `marketStore` |
| `order_update` | Server → Client | `onOrderUpdate()` | `tradingStore` |
| `position_update` | Server → Client | `onPositionUpdate()` | `tradingStore` |
| `heartbeat` | Bidirectional | `onPong()` | `connectionStore` |

### Reconnection Strategy

```
Connected → onClose() → state: "reconnecting"
    → wait 1s → attempt reconnect
    → fail → wait 2s → attempt
    → fail → wait 4s → attempt
    → ... (exponential backoff, max 30s)
    → success → state: "connected" → resubscribe
```

## Kill Switch Flow (Safety-Critical)

The kill switch state is the most important piece of state in the system. It uses multiple redundant paths:

```
1. TanStack Query polls GET /risk/kill-switch every 3s
2. AppShell reads killSwitch?.active from query
3. If active:
   a. KillSwitchBanner renders (motion animation)
   b. Trading page disables all order buttons
   c. AI Chat tool calls return "kill switch active" error
4. Toggle mutation: POST /risk/kill-switch/activate or /deactivate
5. On success: invalidate query → immediate UI update
6. Toast notification confirms state change
```

## Page Transition Flow

```
User clicks sidebar link
    → React Router updates location
    → AppShell's AnimatePresence detects key change
    → Current page: exit animation (opacity: 1→0, y: 0→-8)
    → New page: entry animation (opacity: 0→1, y: 8→0)
    → Duration: 150ms ease-out
```

## Command Palette Flow

```
User presses Ctrl+K
    → AppShell sets cmdOpen = true
    → CommandPalette (cmdk) renders
    → User types search query
    → Filtered: pages, symbols, actions
    → User selects item
    → navigate(path) or execute action
    → setCmdOpen(false)
```

## Related

- `src/App.tsx` — routing, lazy loading, provider setup
- `src/components/layout/app-shell.tsx` — layout, kill switch polling, page transitions
- `src/api/client.ts` — Axios interceptors
- `src/api/websocket.ts` — WebSocket client
- `src/stores/` — all 9 Zustand stores
