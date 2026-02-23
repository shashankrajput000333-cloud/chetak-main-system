# Frontend Service (Visor) - Claude Code Context

> Auto-loaded when working in `services/frontend/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
npm run dev                          # Vite dev server on :3000
npm test                             # 223 tests expected (vitest)
npm run build                        # Production build
npm run lint                         # ESLint
```

## Tech Stack

React 19 + TypeScript 5.x + Vite + Tailwind CSS + Zustand (state) + Axios (HTTP) + Recharts (charts) + Zod (validation) + vitest + React Testing Library

## Architecture

```
src/
├── api/                    # Axios client + endpoint functions
│   └── client.ts           # Base Axios instance with interceptors
├── stores/                 # Zustand state stores (9 stores)
│   ├── authStore.ts        # JWT token + role in localStorage
│   ├── tradingStore.ts     # Orders, positions, fills
│   ├── strategyStore.ts    # Strategy configs + deployment
│   ├── marketStore.ts      # Live market data, watchlist
│   ├── connectionStore.ts  # WebSocket connection state
│   ├── riskStore.ts        # Risk metrics, kill switch
│   ├── analyticsStore.ts   # PnL, performance charts
│   ├── optionsStore.ts     # Options chain, Greeks
│   └── reportingStore.ts   # Report generation
├── components/
│   ├── ui/                 # Primitives: Button, Card, Input, Badge, Modal, Table, Select, Sidebar, StatCard, Toast
│   ├── charts/             # EquityCurve, CandlestickChart, VolumeChart
│   ├── forms/              # SymbolPicker, PinChallenge
│   ├── guards/             # RequireRole (RBAC gate)
│   └── feedback/           # ConnectionStatus, ErrorBoundary, LoadingSpinner, EmptyState
├── pages/                  # Route pages
├── hooks/                  # Custom React hooks
├── lib/                    # Utilities
└── types/                  # TypeScript type definitions
```

## State Management (Zustand)

All stores follow the same pattern — `create<State>((set) => ({...}))` with no middleware.

### Auth Flow
1. Login form → `POST /api/v1/auth/login` with username + password
2. Response: JWT token + role
3. `useAuthStore.login(token, username, role)` → saves to `localStorage`
4. All API calls: Axios interceptor attaches `Authorization: Bearer <token>`
5. 401 response → interceptor calls `useAuthStore.logout()` → redirect to login

**localStorage keys**: `chetak_token`, `chetak_username`, `chetak_role`
**Roles**: `"admin" | "trader" | "viewer"` — enforced by `RequireRole` guard component

### PIN Challenge
Destructive actions (kill switch, strategy deploy/undeploy) require a trading PIN. `PinChallenge` modal intercepts the action, sends PIN to `/api/v1/auth/verify-pin`, then proceeds on success.

### WebSocket Connection
`connectionStore.ts` tracks WebSocket state: `"connected" | "reconnecting" | "disconnected"`. Reconnect logic with exponential backoff. `lastPong` timestamp for heartbeat monitoring.

## API Client Pattern

```typescript
// api/client.ts
const api = axios.create({ baseURL: "/api/v1" });

// Request interceptor: attach Bearer token
api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Response interceptor: 401 → logout
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) useAuthStore.getState().logout();
    return Promise.reject(error);
  }
);
```

All endpoint functions in `api/` use this shared `api` instance. Never create separate Axios instances.

## Gotchas

### Build & Deploy
- **nginx.conf hostnames baked in**: `proxy_pass http://forge:8000` in production nginx config. Must rebuild visor Docker image after any backend hostname change.
- **lucide-react version**: Must use `lucide-react>=0.400` with React 19. Older versions cause runtime errors.
- **Vite proxy in dev**: Dev server proxies `/api` to `http://localhost:8000` (forge). Docker uses nginx reverse proxy instead.

### State & Data
- **Token in localStorage**: Persists across tabs and page refreshes. `useAuthStore` reads initial state from localStorage on store creation.
- **Role validation client-side only**: `RequireRole` prevents UI rendering but server MUST enforce RBAC on every endpoint. Never trust client-side role checks for security.
- **Zustand store isolation**: Each store is independent. Cross-store reads use `useOtherStore.getState()` (not hooks). This is intentional — avoids circular dependencies.

### Indian Market Display
- **Indian number formatting**: Use `Intl.NumberFormat('en-IN')` for currency display. ₹1,00,000 (1 lakh), ₹1,00,00,000 (1 crore). NOT `en-US` format.
- **IST timestamps**: All timestamps from the API are UTC. Convert to IST (UTC+5:30) for display using `toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })`.
- **Market status indicator**: Trading hours 09:15-15:30 IST. Connection status badge should reflect both WebSocket state AND market hours.
- **Currency symbol**: Always `₹` (INR), never `$`. Use `₹` prefix, not suffix.

### Testing
- **vitest + React Testing Library**: Tests in `*.test.ts` / `*.test.tsx` files alongside source.
- **Store tests**: Create fresh store instances per test. Don't rely on global store state between tests.
- **Mock API**: Use `vi.mock()` for Axios calls. Never make real HTTP requests in unit tests.

### Component Patterns
- **UI primitives in `components/ui/`**: Always check existing components before creating new ones. `Button`, `Card`, `Input`, `Badge`, `Modal`, `Table`, `Select`, `Toast` are already built.
- **Error boundaries**: `ErrorBoundary` component catches rendering errors. Wrap page-level components, not individual widgets.
- **Loading states**: Use `LoadingSpinner` for async operations, `EmptyState` for no-data scenarios. Both are pre-built.
- **Form validation**: Use Zod schemas for runtime validation. Define schemas alongside the form component.
