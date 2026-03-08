# Chetak Trading Platform — UI Research Brief for AI Design Agents

> **IMPORTANT — READ FIRST**: This document is a self-contained research brief for an AI design agent.
> You (the AI reader) have no access to the codebase. Everything you need to produce a complete UI
> design specification is in this document. Read all 8 sections completely before producing any output.
> Your task is defined in **Section 8: Design Deliverables**. Do NOT generate implementation code —
> produce a design specification document only.

---

## Document Structure

| Section | Title | Purpose |
|---------|-------|---------|
| 0 | This header | Task framing and glossary |
| 1 | Platform Overview | What Chetak is, business context, Indian market |
| 2 | User Roles & Workflows | Who uses it, how, in what order |
| 3 | Complete API Catalog | All 92 HTTP endpoints + 4 WebSocket channels |
| 4 | Business Rules & Constraints | Hard UI requirements (kill switch, PIN, SEBI) |
| 5 | Real-Time Data Architecture | WebSocket channels, subscribe patterns |
| 6 | TypeScript Type Library | All data shapes for component specification |
| 7 | Existing UI Context | Current visor UI — gaps to address in redesign |
| 8 | Design Deliverables | Exactly what you must produce and in what format |

---

## Codename Glossary

All services use cavalry codenames. Use these names in your design output:

| Codename | Role | Port |
|----------|------|------|
| **forge** | Backend / OMS API gateway | 8000 |
| **vault** | TimescaleDB (time-series + trading DB) | 5432 |
| **pulse** | Redis (sessions, ticks, engine state) | 6379 |
| **herald** | Kafka (event streaming) | 9092 |
| **scout** | Feed Processor (market data ingestion) | 8001 |
| **brain** | Strategy Engine | 8002 |
| **rider** | Worker / Celery | 9100 |
| **arena** | Simulation service (backtest, paper trading) | 8003 |
| **visor** | Frontend (the UI you are designing) | 3000 |
| **sentinel** | Compliance Worker | 9102 |

The **visor** frontend communicates ONLY with **forge** (`http://forge:8000` in Docker,
`/api/v1` in the browser via nginx proxy). All other services are internal. The visor never
calls arena, brain, or scout directly.

---

## Key Conventions (Critical for Correct Design)

1. **All API calls go to**: `GET/POST/etc /api/v1/<domain>/<path>` — single entry point
2. **Auth**: JWT Bearer token in `Authorization` header. Auto-refreshed on 401.
3. **CSRF**: `X-CSRF-Token` header required on all state-changing requests (POST/PUT/PATCH/DELETE)
4. **PIN**: Trading PIN required for sensitive operations. Two placements:
   - `X-Trading-PIN: <pin>` header → order placement, order cancellation, advanced orders
   - `{"pin": "<pin>"}` in request body → position close, kill switch, deploy/undeploy
5. **Prices**: Two representations — `price_paisa` (integer, rupees × 100) and `price` (float, rupees).
   Display to users always in rupees (₹). API accepts both; responses include both.
6. **Timestamps**: All epoch-millisecond integers (`EpochMs`). Convert to IST for display.
7. **Order side values**: lowercase `"buy"` / `"sell"`. Order type values: UPPERCASE `"MARKET"` / `"LIMIT"`.
8. **Kill switch**: When globally active, ALL order submission returns HTTP 403. UI must block and explain.

---

## Section 1: Platform Overview & Business Context

### What Chetak Is

Chetak is a **professional algorithmic trading platform** for Indian equity and derivatives markets
(NSE/BSE). It is designed for a single operator (solo trader or small trading desk) running multiple
automated strategies simultaneously with full SEBI regulatory compliance.

The platform automates the complete trading lifecycle:
- **Strategy execution**: Multiple simultaneous algorithmic strategies (momentum, mean-reversion, options)
- **Order management**: Full OMS with 11-step pre-trade risk guard chain
- **Risk monitoring**: Real-time VaR, kill switch, per-strategy halt, OTR compliance
- **Analytics**: Attribution, tax reporting, ML-driven signal quality monitoring
- **Broker integration**: Fyers, Zerodha, Upstox, Shoonya (4 brokers, smart routing)

### Indian Market Context

- **Exchange**: NSE (National Stock Exchange), BSE (Bombay Stock Exchange)
- **Market hours**: 9:15 AM – 3:30 PM IST (Monday–Friday, excluding NSE holidays)
- **Pre-market**: 9:00–9:15 AM (order collection); Post-market: 3:30–4:00 PM
- **Timezone**: All display times in IST (UTC+5:30). API timestamps are epoch-ms UTC.
- **Regulator**: SEBI (Securities and Exchange Board of India)
- **Currency**: Indian Rupee (₹). Indian number format: ₹1,23,456.78 (lakh/crore system)
- **Instrument format**: `EXCHANGE:SYMBOL` → `NSE:RELIANCE`, `NSE:NIFTY25MARFUT`, `NSE:NIFTY25MAR24000CE`
- **Lot sizes**: Equity = 1 share. Futures/Options have fixed lot sizes (e.g., Nifty = 75 units)

### SEBI Compliance Requirements (Visible in UI)

SEBI mandates that the UI must make these signals visible and accessible:

| Requirement | UI implication |
|-------------|----------------|
| **algo_id on all orders** | Every order detail must show the registered algo ID |
| **Audit trail** | Admin-only audit log with every action, user, IP, timestamp |
| **Kill switch** | Must be accessible from every trading screen within 1 click |
| **OTR monitoring** | Order-to-Trade Ratio displayed in risk dashboard (threshold < 50) |
| **Algo approval** | Algo registry with PENDING/APPROVED/REJECTED workflow |

### Architecture Summary (UI-Relevant)

```
Browser (visor:3000)
    │ HTTP REST + WebSocket
    ▼
nginx proxy (in visor Docker image)
    │ /api → forge:8000
    │ /ws  → forge:8000
    ▼
forge (OMS + API Gateway, port 8000)
    ├── vault (TimescaleDB, port 5432) — historical data, orders, strategies
    ├── pulse (Redis, port 6379) — real-time state, sessions, ticks
    ├── herald (Kafka, port 9092) — event streaming (internal)
    ├── brain (Strategy Engine, port 8002) — algo execution (internal)
    ├── arena (Simulation, port 8003) — backtest, paper trading (proxied)
    └── scout (Feed Processor, port 8001) — market data (internal)
```

The visor frontend NEVER communicates with arena, brain, or scout directly. forge is the sole gateway.
Backtest and paper trading calls hit forge endpoints which proxy to arena.

### Current Platform Status

- **Phase M3 complete**: All 15 containers healthy, 35 DB tables, 28+ API endpoints, seed data
- **11 trading strategies** deployed: EMA crossover, momentum, RSI, Bollinger Bands, VWAP, ATR, OBV, CCI, gap, pattern variants, OptionsStrategy base
- **4 broker adapters**: Fyers (TOTP auto-login), Zerodha (OAuth manual), Upstox (TOTP auto), Shoonya (TOTP auto)
- **ML pipeline active**: DriftMonitor, AnomalyDetector, AdaptiveSizer (quantum confidence scoring)
- **Smart execution**: TWAP, VWAP, Iceberg, Adaptive algorithms (square-root market impact model)
- **Redesign motivation**: Current UI is functional but lacks unified notification system, broker status
  visibility in trading flow, ML signal transparency, and guided onboarding

---

## Section 2: User Roles & Workflows

### User Roles

| Role | Access Level | Typical User |
|------|-------------|--------------|
| **admin** | Full system access: brokers, credentials, audit log, algo approval, kill switch activate | System operator, platform owner |
| **trader** | Trading + analytics: place orders, manage strategies, backtest, paper trade | Active trader running algos |
| **viewer** | Read-only: dashboard, positions, analytics, market data | Monitoring-only stakeholder |

All roles can: view dashboard, market data, analytics, live P&L.
Only **trader+**: place orders, manage strategies, use paper trading, access journal.
Only **admin**: manage broker credentials, view audit log, approve algos, activate global kill switch.

### Workflow 1: Admin Morning Checklist (Daily, pre-9:15 AM IST)

Goal: Ensure platform is ready for market open.

```
1. Login → Dashboard (check kill switch status — must be INACTIVE)
2. Brokers page → verify all 4 broker connections (composite_score > 0.8)
3. Brokers page → check token validity for each broker (expires_at > market close)
4. Algo Management → check for PENDING algos awaiting approval
5. Risk Center → verify kill switch history (no unexpected activations overnight)
6. Dashboard → confirm all target strategies show status ACTIVE or STOPPED (not ERROR)
```

Screens visited: Login → Dashboard → Brokers → Algo Management → Risk Center

### Workflow 2: Trader Session Setup (Daily, 9:00–9:15 AM IST)

Goal: Arm strategies for market open.

```
1. Login → Dashboard (KPI snapshot)
2. Strategy Manager → review each strategy (enabled status, last metrics)
3. Orchestrator → deploy strategies not yet running (select broker, symbols)
4. Strategy Manager → enable target strategies
5. Dashboard → confirm strategy_status WebSocket shows ACTIVE for target strategies
6. Order Book → place 1 test market order on liquid instrument (verify broker path works)
7. Live P&L → monitor for first fills
```

Screens visited: Login → Dashboard → Strategy Manager → Orchestrator → Order Book → Live P&L

### Workflow 3: Strategy Monitoring Loop (Continuous, market hours)

Goal: Track strategy health and intervene if needed.

```
1. Dashboard → check KPIs (net P&L, open orders, kill switch badge)
2. Strategy Manager → scan per-strategy metrics (win_rate, total_pnl, active_positions)
3. Live P&L → breakdown by position (unrealized P&L color coding)
4. ML Dashboard → check AnomalyDetector warmup, DriftMonitor PSI scores
5. Risk Center → VaR utilization, concentration HHI, correlation check
6. If a strategy shows ERROR state → Orchestrator → undeploy + investigate
7. If risk breach → Risk Center → per-strategy halt OR global kill switch
```

Screens visited: Dashboard → Strategy Manager → Live P&L → ML Dashboard → Risk Center → Orchestrator

### Workflow 4: Trade Review (Post-market, 3:30–5:00 PM IST)

Goal: Analyze day's performance and update records.

```
1. Analytics → Attribution (P&L by strategy and symbol for today)
2. Trade Journal → filter by today → review each trade (entry/exit/slippage)
3. Trade Journal → add notes on notable trades (sentiment, tags)
4. Analytics → Monthly view (cumulative)
5. Reports → Export trades CSV (for external analysis)
6. Reports → Tax summary (if financial year reporting needed)
7. Strategy Manager → adjust params for tomorrow (PATCH strategy)
```

Screens visited: Analytics → Trade Journal → Reports → Strategy Manager

### Workflow 5: Research & Backtesting (Ongoing)

Goal: Validate new strategy ideas before deploying live capital.

```
1. Backtest → run strategy against historical data (select symbols, date range, params)
2. Backtest results → review metrics (Sharpe, max drawdown, profit factor, equity curve)
3. Walk Forward → validate out-of-sample on multiple windows
4. Monte Carlo → assess probability of ruin, fan chart
5. Paper Trading → deploy strategy in live simulation (no real capital)
6. Paper Trading → monitor for 1-2 weeks (status, equity, open_positions)
7. Paper Trading → stop session → review final metrics
8. If metrics acceptable → Strategy Manager → create new strategy → Orchestrator → deploy live
```

Screens visited: Backtest → Walk Forward → Monte Carlo → Paper Trading → Strategy Manager → Orchestrator

### Workflow 6: Incident Response (On-demand)

Goal: Respond to unexpected market event or system alert.

```
1. Kill switch banner triggers (WebSocket strategy_status or HTTP 403 on order)
2. Risk Center → Kill Switch panel → view reason + history
3. If warranted: Risk Center → Activate global kill switch (admin + PIN)
4. Monitor Order Book → all open orders should show CANCELLED
5. Investigate cause (broker issue, extreme volatility, OTR breach)
6. Fix issue → Deactivate kill switch → Re-enable strategies
7. Audit Log → review all actions taken during incident
```

Screens visited: Risk Center → Order Book → Brokers → Audit Log

---

## Section 3: Complete API Catalog

**Base URL**: `http://localhost:8000/api/v1` (development) | `/api/v1` (production via nginx proxy)
**Auth header**: `Authorization: Bearer <JWT_ACCESS_TOKEN>`
**CSRF header**: `X-CSRF-Token: <token>` (from GET /auth/csrf, required on all mutations)
**Content-Type**: `application/json` on all requests with bodies

### Standard Error Response Format
```json
{ "detail": "Error message string" }
// OR for validation errors:
{ "detail": [{ "loc": ["body", "field"], "msg": "field required", "type": "missing" }] }
```

Common HTTP status codes:
- `200` Success | `204` No content | `400` Bad request | `401` Unauthenticated
- `403` Forbidden (also: kill switch active on order submission) | `404` Not found
- `409` Conflict (duplicate) | `422` Validation error | `503` Service unavailable (DB pool down)

---

### Domain 1: Auth & Session
**Base path**: `/api/v1/auth` | **Auth required**: No (login/register) | Yes (other endpoints)

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| POST | `/auth/login` | Login with credentials, get JWT | No | No |
| POST | `/auth/refresh` | Rotate refresh token for new access token | Cookie | No |
| POST | `/auth/logout` | Revoke refresh token, clear cookies | Cookie | No |
| POST | `/auth/register` | Register new user (role=trader default) | No | No |
| GET | `/auth/me` | Get current user info | Yes | No |
| POST | `/auth/pin-verify` | Verify trading PIN (for sensitive UIs) | Yes | No |
| GET | `/auth/csrf` | Issue CSRF token for state-changing ops | Yes | No |

#### Request/Response Shapes
```
POST /auth/login
  Body: { username: string, password: string }
  Response: { access_token: string, token_type: "bearer", role: "admin"|"trader"|"viewer" }
  Cookies set: refresh_token (httpOnly, secure, samesite=strict)

POST /auth/register
  Body: { username: string, email: string, password: string }
  Response: { message: string, username: string }

GET /auth/me
  Response: { username: string, role: "admin"|"trader"|"viewer" }

POST /auth/pin-verify
  Body: { pin: string }
  Response: { ok: true }

GET /auth/csrf
  Response: { csrf_token: string }
```

#### UI Notes
- Tokens stored in httpOnly cookies (no localStorage). The axios client reads CSRF from cookie.
- On 401: axios interceptor auto-calls `/auth/refresh` and queues concurrent requests.
- After 3 failed PIN attempts: session may lock. Show specific error message.
- Role determines which nav items are visible (see Section 2 for role mapping).

---

### Domain 2: Dashboard
**Base path**: `/api/v1/dashboard` | **Auth**: trader/viewer | **Rate limit**: 30 req/min

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| GET | `/dashboard/summary` | Aggregate all KPIs in one call | trader/viewer | No |

#### Response Shape
```
GET /dashboard/summary
  Response: {
    total_strategies: int,       // count of all strategies in DB
    active_strategies: int,      // currently deployed and ACTIVE
    total_orders_today: int,     // orders placed since midnight IST
    open_orders: int,            // status = "submitted" | "partial"
    filled_orders: int,          // status = "filled" today
    total_positions: int,        // unique symbol:side positions open
    total_realized_pnl: float,   // realized P&L today (rupees)
    kill_switch_active: bool,    // global kill switch state
    kill_switch_reason: string,  // reason if active, "" if not
    timestamp_ms: EpochMs        // when this snapshot was taken
  }
```

#### UI Notes
- Call this once on Dashboard load. Update via WebSocket events (orders/positions channels).
- Do NOT poll this endpoint — use WebSocket for real-time. Poll maximum every 30s if WS unavailable.
- `kill_switch_active: true` should trigger a persistent alert banner on Dashboard.

---

### Domain 3: Trading — Orders
**Base path**: `/api/v1/trading` | **Auth**: trader | **Rate limit**: 30 req/min for POST

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| POST | `/trading/orders` | Place new order | trader | Yes (X-Trading-PIN header) |
| GET | `/trading/orders` | List orders with optional filters | trader/viewer | No |
| GET | `/trading/orders/{order_id}` | Get single order detail | trader/viewer | No |
| DELETE | `/trading/orders/{order_id}` | Cancel order | trader | Yes (X-Trading-PIN header) |
| GET | `/trading/orders/{order_id}/latency` | Latency waterfall for order | trader/viewer | No |

#### Place Order
```
POST /trading/orders
  Headers: X-Trading-PIN: <4-6 digit pin>
  Body: {
    symbol: string,          // "NSE:RELIANCE"
    side: "buy" | "sell",    // LOWERCASE
    quantity: int,           // number of shares/lots
    price_paisa?: int,       // rupees × 100 (e.g., 245000 = ₹2450.00)
    price?: float,           // OR use float rupees (e.g., 2450.00)
    order_type: "MARKET" | "LIMIT"  // UPPERCASE
  }
  // Either price_paisa OR price must be provided (not both required)
  // Kill switch active → HTTP 403 { "detail": "Kill switch is active" }
  Response: { order_id: string, status: "submitted"|"accepted"|"rejected", message: string }
```

#### List Orders
```
GET /trading/orders?symbol=NSE:RELIANCE&status=filled&limit=100
  Query params:
    symbol?: string          // filter by symbol
    status?: string          // filter by status value
    limit?: int (default 100)
  Response: OrderListItem[] (see TypeScript types in Section 6)
```

#### Latency Waterfall
```
GET /trading/orders/{order_id}/latency
  Response: {
    order_id: string,
    waterfall: {
      oms_received_ms: EpochMs,
      risk_check_complete_ms: EpochMs,
      broker_submitted_ms: EpochMs,
      broker_ack_ms?: EpochMs,
      fill_received_ms?: EpochMs
    },
    total_latency_ms: float
  }
```

#### UI Notes
- Kill switch check happens server-side. UI should also check `kill_switch_active` from dashboard/WS before showing order form.
- `X-Trading-PIN` is a request header, not in the body. The axios client must add it.
- Order status flows: `new` → `submitted` → `partial` → `filled` | `cancelled` | `rejected`
- WebSocket `orders` channel delivers real-time status updates (no need to poll GET /orders for updates).

---

### Domain 4: Trading — Positions & P&L
**Base path**: `/api/v1/trading` | **Auth**: trader/viewer

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| GET | `/trading/positions` | List all open positions | trader/viewer | No |
| GET | `/trading/positions/{symbol}` | Get position for specific symbol | trader/viewer | No |
| POST | `/trading/positions/{symbol}/close` | Close position (counter-order) | trader | Yes (body pin) |
| GET | `/trading/live-pnl` | Real-time P&L across all positions | trader/viewer | No |
| POST | `/trading/reconcile` | Manual OMS↔broker reconciliation | admin | No |
| POST | `/trading/webhooks/{broker}/orders` | Broker webhook receiver (internal) | No auth | No |

#### Position Shapes
```
GET /trading/positions
  Response: PositionItem[] → each: {
    symbol: string,
    side: "buy" | "sell",
    quantity: int,
    avg_price_paisa: int,        // average entry price in paisa
    avg_price: float,            // rupees display
    current_price_paisa?: int,   // latest market price in paisa
    unrealized_pnl?: float,      // rupees
    realized_pnl?: float,        // rupees
    strategy_id?: string
  }

POST /trading/positions/{symbol}/close
  Body: { pin: string }          // PIN in body, NOT header
  Response: { order_id: string, status: string, message: string }

GET /trading/live-pnl
  Response: {
    total_realized_pnl: float,
    total_unrealized_pnl: float,
    net_pnl: float,
    positions: PositionItem[],
    open_order_count: int,
    filled_order_count: int
  }
```

#### UI Notes
- `close` sends a counter-order (buy→sell or sell→buy) at market price.
- PIN for close is in the **body** (`{pin: "1234"}`), unlike order placement where it's a header.
- WebSocket `positions` channel sends updates on every fill event.

---

### Domain 5: Strategies
**Base path**: `/api/v1/strategies` | **Auth**: trader (read/write), viewer (read)

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| GET | `/strategies/` | List all strategies | trader/viewer | No |
| POST | `/strategies/` | Create new strategy | trader | No |
| GET | `/strategies/{id}` | Get strategy by ID | trader/viewer | No |
| PATCH | `/strategies/{id}` | Update strategy (triggers hot-reload) | trader | No |
| DELETE | `/strategies/{id}` | Delete strategy | trader | No |
| POST | `/strategies/{id}/enable` | Enable strategy | trader | No |
| POST | `/strategies/{id}/disable` | Disable strategy | trader | No |
| GET | `/strategies/{id}/metrics` | Get performance metrics | trader/viewer | No |
| GET | `/strategies/{id}/versions` | Get parameter version history | trader/viewer | No |

#### Strategy Shapes
```
GET /strategies/
  Response: StrategyResponse[] → each: {
    strategy_id: string,        // UUID
    id: string,                 // alias for strategy_id
    name: string,               // display name
    strategy_type: string,      // registry key: "ema_crossover" | "momentum" | "rsi_reversal" etc.
    type: string,               // alias for strategy_type
    symbols: string[],          // ["NSE:RELIANCE", "NSE:INFY"]
    parameters: Record<string, any>,  // all custom params in JSONB
    params: Record<string, any>,      // alias for parameters
    enabled: bool,
    created_at: EpochMs,
    updated_at: EpochMs
  }

POST /strategies/
  Body: {
    name: string,
    strategy_type: string,      // must match registered strategy key
    symbols: string[],
    params?: Record<string, any>,
    risk_budget?: float,        // default 50000.0 (₹50K)
    max_position_size?: int     // default 100
  }

PATCH /strategies/{id}
  Body: { name?, params?, risk_budget?, enabled? }  // partial update
  // On success: publishes to Redis channel "config:strategy_updated" → brain hot-reloads

GET /strategies/{id}/metrics
  Response: {
    total_pnl: float,           // total realized P&L
    win_rate: float,            // 0.0-1.0
    total_trades: int,
    winning_trades: int,
    losing_trades: int,
    active_positions: int
  }
```

#### Available Strategy Types
`ema_crossover`, `momentum`, `rsi_reversal`, `bollinger_bands`, `vwap_bounce`, `atr_breakout`,
`obv_divergence`, `cci_reversal`, `gap_fill`, `volatility_breakout`, `options` (base class)

#### UI Notes
- Strategy `params` is a freeform JSON blob. The UI should show a key-value editor for known param types.
- PATCH triggers live hot-reload in brain (strategy engine) via Redis pub/sub — the running strategy
  uses new params on the next tick evaluation cycle.
- `enabled` (DB field) is different from `state` (runtime, from Orchestrator). A strategy can be
  enabled=true in DB but STOPPED in orchestrator (not deployed). Both dimensions must be visible.

---

### Domain 6: Orchestrator
**Base path**: `/api/v1/orchestrator` | **Auth**: trader | **PIN**: Yes for deploy/undeploy

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| POST | `/orchestrator/deploy` | Deploy strategy to brain | trader | Yes (body) |
| POST | `/orchestrator/undeploy` | Stop running strategy | trader | Yes (body) |
| POST | `/orchestrator/pause` | Pause strategy (no new orders) | trader | No |
| POST | `/orchestrator/resume` | Resume paused strategy | trader | No |
| GET | `/orchestrator/status` | Full orchestrator state snapshot | trader/viewer | No |

#### Shapes
```
POST /orchestrator/deploy
  Body: {
    strategy_id: string,     // must exist in DB
    symbols?: string[],      // override DB symbols
    broker?: string,         // "fyers" | "zerodha" | "upstox" | "shoonya"
    params?: Record<string, any>,  // override DB params
    pin: string
  }
  Response: { session_id: string, status: string, message: string }

POST /orchestrator/undeploy
  Body: { strategy_id: string, pin: string }
  Response: { status: string, strategy_id: string }

POST /orchestrator/pause
  Body: { strategy_id: string }
  Response: { status: string, strategy_id: string }

GET /orchestrator/status
  Response: {
    active_sessions: int,
    total_sessions: int,
    total_strategies: int,
    sessions: SessionInfo[],         // runtime sessions in brain
    subscriptions: string[],         // active market data subscriptions
    conflicts: ConflictInfo[]        // symbol conflicts between strategies
  }
  SessionInfo: {
    session_id: string,
    strategy_id: string,
    state: "pending"|"deploying"|"active"|"paused"|"stopping"|"stopped"|"error",
    symbols: string[],
    broker: string
  }
```

#### UI Notes
- **Session vs Strategy**: A "session" is a runtime deployment instance in brain. A "strategy" is a
  DB record. One strategy_id can have at most one active session at a time.
- Strategy state machine: `pending → deploying → active → paused → stopping → stopped → error`
- State changes are broadcast on WebSocket `strategy_status` channel.
- The UI needs to show BOTH the DB strategy (enabled/disabled) AND the runtime session state.
- Conflicts array shows when multiple strategies are trading the same symbol (risk context).

---

### Domain 7: Risk Management
**Base path**: `/api/v1/risk` | **Auth**: trader/viewer (read), admin (kill switch write)

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| GET | `/risk/var` | Portfolio Value-at-Risk | trader/viewer | No |
| POST | `/risk/stress-test` | Run stress scenarios | trader/viewer | No |
| GET | `/risk/concentration` | Portfolio concentration (HHI) | trader/viewer | No |
| GET | `/risk/correlations` | Pairwise asset correlations | trader/viewer | No |
| GET | `/risk/kill-switch/status` | Kill switch state + history | trader/viewer | No |
| POST | `/risk/kill-switch/activate` | Activate global kill switch | admin | Yes (body) |
| POST | `/risk/kill-switch/deactivate` | Deactivate global kill switch | admin | Yes (body) |
| POST | `/risk/strategies/{id}/halt` | Halt specific strategy (Redis pub) | trader | No |
| POST | `/risk/strategies/{id}/resume` | Resume halted strategy (Redis pub) | trader | No |

#### Risk Shapes
```
GET /risk/var?lookback_days=252
  Response: {
    var_95: float,           // 95th percentile 1-day VaR (rupees, negative means loss)
    var_99: float,           // 99th percentile
    cvar_95: float,          // Expected Shortfall (CVaR) at 95%
    cvar_99: float,          // Expected Shortfall at 99%
    portfolio_value: float,  // total portfolio mark-to-market
    method: "historical"
  }

POST /risk/stress-test
  Body: { scenarios: StressScenario[] }
  StressScenario: { name: string, shocks: Record<string, float> }  // symbol → % shock
  Response: {
    results: [{ scenario_name: string, impact: float, impact_pct: float, stressed_value: float }],
    portfolio_value: float
  }

GET /risk/concentration
  Response: {
    hhi: float,              // Herfindahl-Hirschman Index 0-10000 (>2500 = concentrated)
    is_concentrated: bool,
    entries: [{ symbol: string, weight_pct: float, value: float }]
  }

GET /risk/correlations
  Response: {
    pairs: [{ symbol_a: string, symbol_b: string, correlation: float }],
    high_correlation_count: int  // pairs with |correlation| > 0.7
  }

GET /risk/kill-switch/status
  Response: {
    is_active: bool,
    state: "active" | "inactive",
    triggered_by?: string,    // username who activated
    triggered_at_ms?: EpochMs,
    reason?: string,
    history: KillSwitchEvent[]  // last 10 events
  }
  KillSwitchEvent: { action: "activated"|"deactivated", user: string, reason: string, timestamp_ms: EpochMs }

POST /risk/kill-switch/activate
  Body: { reason: string, pin: string }
  Response: KillSwitchStatusResponse (same as status)

POST /risk/strategies/{id}/halt
  Body: { reason?: string }   // reason defaults to "operator"
  Response: { status: "halt_requested", strategy_id: string }
  // NOTE: sends Redis pub/sub message. Brain must be running to receive. Does NOT block OMS.

POST /risk/strategies/{id}/resume
  Response: { status: "resume_requested", strategy_id: string }
```

#### UI Notes — Kill Switch Design (Critical)

**Two distinct kill switch levels — design them differently:**

| Level | Mechanism | Effect | UI Severity |
|-------|-----------|--------|-------------|
| **Global Kill Switch** | OMS state change | Blocks ALL orders (HTTP 403) | RED banner, full-screen alert |
| **Per-Strategy Halt** | Redis pub/sub | Signals brain to stop signals (OMS still accepts if submitted) | ORANGE badge on strategy card |

- Global kill switch affects even manually placed orders from the UI.
- Per-strategy halt only works if brain (strategy engine) is running. If brain is down, halt has no effect.
- The global kill switch status should be visible from EVERY page (persistent banner/badge in header).
- HHI > 2500 = concentrated (orange warning). HHI > 5000 = dangerously concentrated (red alert).

---

### Domain 8: Market Data
**Base path**: `/api/v1/market-data` | **Auth**: trader/viewer | **Rate limits**: Candles 60/min, Download 5/min

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| GET | `/market-data/candles` | Query OHLCV candles | trader/viewer | No |
| POST | `/market-data/download` | Trigger historical data download | trader | No |
| GET | `/market-data/gaps` | Detect missing candle intervals | trader/viewer | No |
| GET | `/market-data/fundamentals/{symbol}` | Fundamental data for symbol | trader/viewer | No |
| GET | `/market-data/status` | Pipeline health (latest timestamps) | trader/viewer | No |

#### Shapes
```
GET /market-data/candles?symbol=NSE:RELIANCE&timeframe=5m&limit=200
  Query params:
    symbol: string (required)
    timeframe: "1m" | "5m" | "15m" | "1h" | "daily"
    start_date?: string (ISO date, e.g., "2026-01-01")
    end_date?: string
    limit?: int (default 500, max ~500)
  Response: {
    symbol: string,
    timeframe: string,
    count: int,
    candles: [{ ts: EpochMs, symbol: string, o: float, h: float, l: float, c: float, v: int }]
  }

POST /market-data/download
  Body: { symbol: string, broker?: "fyers", days?: int (default 365) }
  Response: { status: "queued", task_id: string, message: string }
  // Async — creates a Celery task. No status polling endpoint exists.

GET /market-data/fundamentals/{symbol}
  Response: {
    symbol, pe_ratio, pb_ratio, market_cap, sector, industry,
    earnings_date, dividend_yield, eps, book_value, face_value,
    high_52w, low_52w, updated_at
  }

GET /market-data/status
  Response: {
    ohlcv_1m_latest_ts: EpochMs | null,
    ohlcv_1m_row_count: int,
    ticks_latest_ts: EpochMs | null,
    ticks_row_count: int,
    status: "healthy" | "stale" | "empty"
  }
```

#### Real-Time: WebSocket `ticks` channel
```
Subscribe: { type: "subscribe", channel: "ticks", symbols: ["NSE:RELIANCE", "NSE:INFY"] }
Receive:   { type: "tick", data: { symbol: string, price: float, volume: int, bid: float, ask: float, timestamp: EpochMs } }
           { type: "candle", data: { symbol: string, timestamp: EpochMs, open: float, high: float, low: float, close: float, volume: int } }
```

#### UI Notes
- Candles follow OHLCV aggregation chain: `historical_ticks → ohlcv_1m (60s) → 5m/15m/1h (re-aggregate) → daily (15:35 IST)`
- Higher timeframes depend on 1m data, NOT raw ticks. If 1m data is missing, higher TFs will have gaps.
- Use WebSocket `candle` events to extend a live chart without re-fetching all candles.
- `market-data/status` shows if data pipeline is healthy — display in a subtle indicator in market data screens.

---

### Domain 9: Analytics
**Base path**: `/api/v1/analytics` | **Auth**: trader/viewer | **No rate limit**

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| GET | `/analytics/attribution` | P&L attribution by strategy + symbol | trader/viewer | No |
| GET | `/analytics/monthly` | Monthly P&L summary | trader/viewer | No |
| GET | `/analytics/by-strategy` | Per-strategy performance comparison | trader/viewer | No |

#### Shapes
```
GET /analytics/attribution?start_date=2026-01-01&end_date=2026-03-01
  Response: {
    total_pnl: float,
    total_trades: int,
    win_rate: float,           // 0.0-1.0
    sharpe_ratio: float,
    by_strategy: [{ strategy_id: string, pnl: float, trade_count: int, win_rate: float }],
    by_symbol: [{ symbol: string, pnl: float, trade_count: int }]
  }

GET /analytics/monthly
  Response: {
    entries: [{ year: int, month: int, pnl: float, return_pct: float, trade_count: int }],
    best_month_pnl: float,
    worst_month_pnl: float
  }

GET /analytics/by-strategy
  Response: {
    strategies: [{
      strategy_id: string,
      total_pnl: float,
      trade_count: int,
      win_rate: float,         // 0.0-1.0
      sharpe: float,
      max_drawdown_pct: float  // percentage, positive value (e.g., 12.5 = 12.5% drawdown)
    }]
  }
```

---

### Domain 10: Backtest
**Base path**: `/api/v1/backtest` | **Auth**: trader | **Rate limit**: 5 req/min | **Timeout**: 120s

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| POST | `/backtest/run` | Run backtest (proxied to arena) | trader | No |

#### Shape
```
POST /backtest/run
  Body: {
    strategy_name: string,   // strategy type key (not strategy_id)
    symbols: string[],
    start_date: string,      // "YYYY-MM-DD"
    end_date: string,
    initial_capital?: float, // default 1,000,000 (₹10L)
    params?: Record<string, any>,
    slippage_bps?: int       // default 5 (0.05%)
  }
  Response: {
    backtest_id: string,
    strategy_name: string,
    status: "completed" | "failed",
    metrics: {
      total_pnl: float,
      total_trades: int,
      win_rate: float,
      sharpe: float,
      sortino: float,
      max_drawdown: float,       // absolute rupees value
      max_drawdown_pct: float,   // percentage
      profit_factor: float,
      elapsed_ms: int
    },
    equity_curve: [{ timestamp: EpochMs, equity: float }]  // sampled points
  }
```

#### UI Notes
- This call can take up to 120 seconds. Show a progress/loading state.
- Proxied to arena. If arena is down, this returns 503.
- `equity_curve` is sampled (not every tick) — suitable for a line chart.
- `profit_factor` > 1.5 is considered good. `sharpe` > 1.0 is acceptable.

---

### Domain 11: Paper Trading
**Base path**: `/api/v1/paper-trading` | **Auth**: trader | Proxied to arena

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/paper-trading/start` | Start simulation session |
| GET | `/paper-trading/status/{session_id}` | Get session P&L + stats |
| POST | `/paper-trading/stop/{session_id}` | Stop session |
| GET | `/paper-trading/portfolio/{session_id}` | Get open positions |
| GET | `/paper-trading/sessions` | List all sessions |

#### Shapes
```
POST /paper-trading/start
  Body: { strategy_name: string, strategy_params?: Record<string, any>, symbols: string[], initial_capital?: float }
  Response: { session_id: string, status: string, strategy: string, symbols: string[], message: string }

GET /paper-trading/status/{session_id}
  Response: {
    session_id: string,
    running: bool,
    equity: float,               // current portfolio value
    available_capital: float,    // unused cash
    total_pnl: float,
    total_fees: float,
    trade_count: int,
    open_positions: int,
    max_drawdown_pct: float,
    tick_count: int,             // ticks processed
    signal_count: int            // signals generated
  }

POST /paper-trading/stop/{session_id}
  Response: { session_id, status: "stopped", total_pnl, total_fees, trade_count, max_drawdown_pct, final_equity }
```

---

### Domain 12: Trade Journal
**Base path**: `/api/v1/journal` (CRUD) + `/api/v1/analytics/journal` (paginated trade list)

| Method | Path | Purpose | Auth | PIN |
|--------|------|---------|------|-----|
| GET | `/analytics/journal` | Paginated trade list from fills | trader/viewer | No |
| GET | `/analytics/journal/stats` | Aggregated trade statistics | trader/viewer | No |
| GET | `/journal/` | List personal journal entries | trader/viewer | No |
| POST | `/journal/` | Create journal entry | trader | No |
| GET | `/journal/{entry_id}` | Get single entry | trader/viewer | No |
| PUT | `/journal/{entry_id}` | Update entry | trader | No |
| DELETE | `/journal/{entry_id}` | Delete entry | trader | No |

#### Shapes
```
GET /analytics/journal?strategy_id=...&limit=50&offset=0
  Query: strategy_id?, symbol?, side?, start_date?, end_date?, limit, offset
  Response: { trades: TradeEntry[], total: int, page: int, page_size: int }
  TradeEntry: {
    id: string, symbol: string, side: "BUY"|"SELL",
    strategy_id: string, strategy_name?: string,
    entry_time: EpochMs, exit_time?: EpochMs,
    entry_price: float, exit_price?: float,
    quantity: int, realized_pnl: float,
    slippage_bps: float, hold_duration_sec: int,
    exit_reason?: string, algo_id: string, order_id: string
  }

GET /analytics/journal/stats?strategy_id=...&start_date=...&end_date=...
  Response: {
    total_trades: int, winning_trades: int, losing_trades: int,
    win_rate: float, profit_factor: float,
    avg_hold_sec: float, avg_slippage_bps: float,
    avg_win: float, avg_loss: float,
    best_trade_pnl: float, worst_trade_pnl: float,
    total_pnl: float, expectancy: float
  }

POST /journal/
  Body: { title: string, body: string, order_id?: string, strategy_id?: string, tags?: string[], sentiment?: "bullish"|"bearish"|"neutral" }
  Response: JournalEntry { id, user_id, title, body, tags, sentiment, created_at, updated_at }
```

---

### Domain 13: ML Pipeline
**Base path**: `/api/v1/ml` | **Auth**: trader/viewer | Data sourced from Redis DB 2

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/ml/pipeline-status` | Full ML pipeline state |
| GET | `/ml/drift/{strategy_id}` | Feature drift analysis |
| GET | `/ml/inferences/{strategy_id}` | Recent model inference records |

#### Shapes
```
GET /ml/pipeline-status
  Response: {
    anomaly_detector: {
      active: bool,
      warmup_current: int,       // ticks processed so far
      warmup_required: int,      // typically 100
      threshold: float           // Mahalanobis threshold (4.5 for 8 features)
    },
    drift_monitor: {
      active: bool,
      reference_set: bool,       // whether reference distribution is set
      reference_samples: int     // needs 2000+ for stable PSI
    },
    model_server: {
      champion: { name: string, version: string, accuracy: float, predictions: int },
      challenger: { name?: string, version?: string, accuracy?: float, predictions?: int }
    },
    adaptive_sizer: {
      active: bool,
      current_penalty: float     // 0.0-1.0; < 0.5 → signal rejected, < 1.0 → qty reduced
    }
  }

GET /ml/drift/{strategy_id}
  Response: {
    strategy_id: string,
    features: [{ feature: string, psi: float, severity: "ok"|"warn"|"high" }],
    overall_penalty: float    // applied to signal confidence
  }
  // PSI interpretation: < 0.1 ok, 0.1-0.2 warn, > 0.2 high drift

GET /ml/inferences/{strategy_id}?symbol=NSE:RELIANCE
  Response: InferenceRecord[] → each: {
    timestamp: EpochMs, symbol: string,
    model_score: float, anomaly_penalty: float, drift_penalty: float,
    regime_penalty: float, correlation_penalty: float,
    final_confidence: float,  // product of all penalties × model_score
    quantity: int,            // suggested position size
    signal: "BUY" | "SELL" | "HOLD"
  }
```

#### UI Notes
- `adaptive_sizer.current_penalty < 0.5` means ALL signals currently rejected. Show prominent warning.
- `anomaly_detector.warmup_current < warmup_required` means detector not yet active. Show progress bar.
- Feature drift `severity: "high"` means PSI > 0.2 — strategy is trading on stale feature distribution.
- inference records are for transparency/debugging — show them in a collapsible panel, not primary view.

---

### Domain 14: Brokers
**Base path**: `/api/v1/brokers` | **Auth**: admin | **Rate limit**: Standard

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/brokers/` | List all 4 brokers with scores |
| GET | `/brokers/{broker_name}` | Detailed score breakdown |
| GET | `/brokers/{broker_name}/auth-url` | OAuth URL (Zerodha only) |
| POST | `/brokers/{broker_name}/exchange-token` | Exchange OAuth code for token |
| GET | `/brokers/{broker_name}/token-status` | Token validity check |
| PUT | `/brokers/{broker_name}/credentials` | Store credentials (in-memory!) |
| POST | `/brokers/{broker_name}/test` | Test broker connection |

#### Shapes
```
GET /brokers/
  Response: BrokerStatusResponse[] → each: {
    broker: "fyers" | "zerodha" | "upstox" | "shoonya",
    connected: bool,
    composite_score: float,   // 0.0-1.0 overall health
    latency_p50: float,       // ms
    fill_rate: float,         // 0.0-1.0
    error_rate: float,        // 0.0-1.0
    is_available: bool
  }

GET /brokers/{broker_name}/token-status
  Response: {
    broker: string,
    has_token: bool,
    token_status: "valid" | "expired" | "needs_refresh" | "not_obtained",
    obtained_at_ms: EpochMs,
    expires_at_ms: EpochMs
  }

PUT /brokers/{broker_name}/credentials
  Body: { api_key?, api_secret?, totp_secret?, app_id?, user_id?, password? }
  // CRITICAL: stored in-memory only in forge. Lost on forge restart.
  Response: { broker: string, status: string, message: string }

POST /brokers/{broker_name}/test
  Response: { broker: string, connected: bool, message: string }
```

#### Broker Notes
- `composite_score` combines: latency (20%), fill rate (30%), slippage (20%), error rate (20%), cost (5%), margin (5%)
- **Zerodha** is the only broker requiring manual OAuth. All others use TOTP auto-login.
- Token `expires_at` for Zerodha is typically 6:00 AM next day (Zerodha specific).
- For Fyers/Upstox/Shoonya: tokens are valid until ~3:30 AM next day.
- The UI should warn 30 minutes before token expiry with countdown timer.
- **Credentials are lost on restart** — prominently warn the admin on the Brokers page.

---

### Domain 15: Algo Management (SEBI)
**Base path**: `/api/v1/admin/algos` | **Auth**: admin (approve/reject), trader (register)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/admin/algos/` | List algos with status filter |
| POST | `/admin/algos/register` | Register new algorithm |
| GET | `/admin/algos/{algo_id}` | Get algo detail |
| PUT | `/admin/algos/{algo_id}/approve` | Approve algo |
| PUT | `/admin/algos/{algo_id}/reject` | Reject algo |

#### Shapes
```
POST /admin/algos/register
  Body: {
    algo_id: string,              // e.g., "EMA_V2_NIFTY"
    strategy_name: string,        // maps to strategy_type
    version: string,              // "1.0.0"
    description?: string,
    exchange_approval_ref?: string,  // NSE/BSE approval reference number
    max_order_value?: float,
    max_open_positions?: int
  }
  Response: AlgoRecord { ...body, approval_status: "PENDING", created_at, created_by }

PUT /admin/algos/{algo_id}/approve
  Body: { exchange_ref: string }  // NSE/BSE approval reference
  Response: AlgoRecord { ...fields, approval_status: "APPROVED", approved_at, approved_by }
```

#### UI Notes
- Every order MUST have an `algo_id`. Only APPROVED algos are accepted by OMS.
- The PENDING→APPROVED→REJECTED workflow is a SEBI compliance requirement.
- Show badge count of pending approvals in admin navigation.

---

### Domain 16: Reports
**Base path**: `/api/v1/reports` | **Auth**: trader/viewer (most), admin (CSV export)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/reports/trades/export` | Export trades to CSV (Blob response) |
| GET | `/reports/pnl` | P&L statement by symbol |
| GET | `/reports/tax-summary` | Tax computation (Indian FY: STT, TDS) |
| GET | `/reports/margin` | Margin utilization history |

#### Shapes
```
GET /reports/trades/export?start_date=2026-01-01&end_date=2026-03-01&strategy_id=...
  Response: Blob (Content-Type: text/csv, Content-Disposition: attachment; filename="trades.csv")
  // Download as file — use <a download> or window.URL.createObjectURL()

GET /reports/pnl
  Response: {
    total_realized: float, total_unrealized: float, total_charges: float,
    entries: [{ symbol: string, realized_pnl: float, unrealized_pnl: float, charges: float }]
  }

GET /reports/tax-summary?financial_year=2025-26
  Response: {
    financial_year: string,    // "2025-26"
    categories: [{ category: "Equity Intraday"|"Equity Delivery"|"F&O", gross_pnl, net_pnl, tax_amount, tax_rate_pct }],
    total_tax: float,
    total_net_pnl: float
  }

GET /reports/margin?days=30
  Response: {
    peak_utilization_pct: float,
    avg_utilization_pct: float,
    breach_count: int,          // times > 100%
    snapshots: [{ timestamp: EpochMs, used_margin: float, available_margin: float, utilization_pct: float }]
  }
```

---

### Domain 17: Audit Log (SEBI)
**Base path**: `/api/v1/audit-log` | **Auth**: admin only

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/audit-log/` | Paginated audit log |

```
GET /audit-log/?page=1&page_size=50&action=ORDER_PLACED&username=admin
  Query: page, page_size, action?, username?, resource_type?, search?
  Response: {
    entries: AuditEntry[],
    total: int, page: int, page_size: int
  }
  AuditEntry: {
    id: int, action: string, user_id: string, username: string,
    ip_address: string, resource_type: string, resource_id: string,
    old_value?: string, new_value?: string,
    result: "success" | "failure",
    details: string, request_id: string, created_at: EpochMs
  }
```

Common `action` values: `ORDER_PLACED`, `ORDER_CANCELLED`, `STRATEGY_DEPLOYED`, `STRATEGY_UNDEPLOYED`,
`KILL_SWITCH_ACTIVATED`, `KILL_SWITCH_DEACTIVATED`, `LOGIN`, `LOGOUT`, `CREDENTIAL_UPDATED`, `ALGO_APPROVED`

---

### Domain 18: Chat / AI Assistant
**Base path**: `/api/v1/chat` | **Auth**: trader/viewer | **SSE**: requires nginx `proxy_buffering off`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/chat/message` | Send message, get AI response |
| GET | `/chat/history/{conversation_id}` | Get conversation history |
| POST | `/chat/confirm/{tool_id}` | Confirm pending tool action (with PIN) |
| POST | `/chat/reject/{tool_id}` | Reject pending tool action |

```
POST /chat/message
  Body: { message: string, conversation_id?: string, provider?: "claude" }
  Response: { conversation_id: string, message: ChatMessage }
  ChatMessage: { id: string, role: "user"|"assistant", parts: (TextPart|ToolCallPart|ToolResultPart)[], timestamp: EpochMs }
  // Tool tiers: T0 = no confirmation, T1-T3 = require PIN confirmation

POST /chat/confirm/{tool_id}
  Body: { tool_id: string, pin?: string }   // PIN required for T1-T3 tools
  Response: { status: string, result: any }
```

#### UI Notes
- Chat uses SSE (Server-Sent Events) for streaming. nginx has `proxy_buffering off` + 300s timeout.
- T1-T3 tool actions (place order, halt strategy, etc.) require a PIN confirmation dialog.
- Max 200 conversations per session (LRU eviction). Show conversation list in sidebar.

---

### Domain 19: Options
**Base path**: `/api/v1/options` | **Auth**: trader/viewer

```
POST /options/greeks
  Body: { spot, strike, time_to_expiry, volatility, option_type: "CE"|"PE", risk_free_rate?, dividend_yield? }
  Response: { delta, gamma, theta, vega, rho, price }

POST /options/payoff
  Body: { legs: [{ option_type, strike, premium, qty?, is_buy?, lot_size? }], spot: float, range_pct?: float }
  Response: { points: [{ spot_price: float, pnl: float }], breakeven_prices: float[], max_profit: float, max_loss: float }
```

---

### Domain 20: Advanced Orders
**Base path**: `/api/v1/advanced-orders` | **Auth**: trader | **PIN**: Yes (X-Trading-PIN header)

```
POST /advanced-orders/bracket   Body: { symbol, quantity, price, stop_loss, target }
POST /advanced-orders/cover     Body: { symbol, quantity, price, trigger_price }
POST /advanced-orders/gtt       Body: { symbol, quantity, price, trigger_condition }
POST /advanced-orders/iceberg   Body: { symbol, quantity, price, iceberg_qty }  // splits into smaller disclosed_qty slices
POST /advanced-orders/twap      Body: { symbol, quantity, price, num_slices, time_interval }  // in seconds
GET  /advanced-orders/{order_id}  Response: AdvancedOrderResponse { order_id, status, message, child_orders?: [] }
```

---

### Domain 21: Monte Carlo
**Base path**: `/api/v1/monte-carlo` | **Auth**: trader | Proxied to arena

```
POST /monte-carlo/run
  Body: { trade_pnls: float[], num_simulations?: int (default 1000), initial_capital?: float, ruin_threshold?: float (default 0.5), num_trades_forward?: int }
  Response: {
    result_uid: string, status: string,
    probability_of_ruin: float,       // 0.0-1.0
    median_final_capital: float, mean_final_capital: float,
    percentile_5: float, percentile_25: float, percentile_75: float, percentile_95: float,
    median_max_dd: float, p95_max_dd: float,
    fan_chart: [{ step: int, p5: float, p25: float, p50: float, p75: float, p95: float }]
  }

GET /monte-carlo/{result_uid}   // Fetch saved result by UID
```

---

### Domain 22: Walk Forward
**Base path**: `/api/v1/walk-forward` | **Auth**: trader | Proxied to arena

```
POST /walk-forward/run
  Body: { strategy_name, symbols, start_date, end_date, param_grid: Record<string, float[]>, n_windows?: int (default 5), train_pct?: float (default 0.7), initial_capital?: float }
  Response: {
    result_uid: string, status: string,
    windows: [{ window_idx: int, train_sharpe: float, test_sharpe: float, best_params: Record<string, any> }],
    avg_train_sharpe: float, avg_test_sharpe: float, overfit_ratio: float
  }

GET /walk-forward/{result_uid}   // Fetch saved result
GET /walk-forward/?limit=20      // List past runs
```

---

### UI Page → API Cross-Reference Index

| UI Screen | Primary REST Endpoints | WebSocket Channels | Auth | PIN required |
|-----------|----------------------|-------------------|------|-------------|
| **Login** | POST /auth/login, POST /auth/refresh | — | Public | No |
| **Dashboard** | GET /dashboard/summary | orders, positions, strategy_status | trader/viewer | No |
| **Order Book** | GET /trading/orders, POST /trading/orders, DELETE /trading/orders/{id} | orders | trader | Yes (place/cancel) |
| **Positions / Live P&L** | GET /trading/positions, GET /trading/live-pnl, POST /positions/{sym}/close | positions | trader | Yes (close) |
| **Strategy Manager** | GET/POST/PATCH/DELETE /strategies/, GET /strategies/{id}/metrics | strategy_status | trader | No |
| **Orchestrator** | GET /orchestrator/status, POST /orchestrator/deploy, /undeploy, /pause, /resume | strategy_status | trader | Yes (deploy/undeploy) |
| **Risk Center** | GET /risk/var, /concentration, /correlations, /kill-switch/status; POST /kill-switch/activate | — | admin (kill switch) | Yes (kill switch) |
| **Market Data** | GET /market-data/candles, /status, /fundamentals/{sym} | ticks | trader/viewer | No |
| **Backtest** | POST /backtest/run | — | trader | No |
| **Paper Trading** | POST /paper-trading/start, GET /status/{id}, POST /stop/{id}, GET /portfolio/{id} | — | trader | No |
| **Analytics** | GET /analytics/attribution, /monthly, /by-strategy | — | trader/viewer | No |
| **Trade Journal** | GET /analytics/journal, /stats; GET/POST/PUT/DELETE /journal/ | — | trader/viewer | No |
| **ML Dashboard** | GET /ml/pipeline-status, /drift/{id}, /inferences/{id} | — | trader/viewer | No |
| **Brokers** | GET/PUT /brokers/, /credentials, POST /test, GET /token-status | — | admin | No |
| **Algo Management** | GET/POST /admin/algos/, PUT /{id}/approve, /reject | — | admin | No |
| **Options** | POST /options/greeks, /payoff | — | trader | No |
| **Advanced Orders** | POST /advanced-orders/{type}, GET /{id} | — | trader | Yes |
| **Monte Carlo** | POST /monte-carlo/run, GET /{uid} | — | trader | No |
| **Walk Forward** | POST /walk-forward/run, GET /, GET /{uid} | — | trader | No |
| **Reports** | GET /reports/pnl, /tax-summary, /margin, /trades/export | — | trader/admin | No |
| **Audit Log** | GET /audit-log/ | — | admin | No |
| **Chat / AI** | POST /chat/message, GET /chat/history/{id}, POST /chat/confirm/{tool_id} | — | trader/viewer | Yes (T1-T3) |

---

## Section 4: Business Rules & Hard Constraints

### Rule 1: Global Kill Switch — Non-Negotiable UI Requirements

The global kill switch is a SEBI-mandated emergency stop. When active:
- **HTTP 403** is returned on ANY order submission (place, cancel, advanced orders)
- **ALL automated strategies stop generating orders** (via kill_switch_sync to brain)
- The reason for activation is logged in audit trail

**UI MUST**:
1. Show a persistent RED banner/alert on every screen when kill switch is active
2. Banner must display: "KILL SWITCH ACTIVE — [reason]" and timestamp since activation
3. Order entry form must be disabled (not just error — disabled/hidden) when active
4. Kill switch status from `/risk/kill-switch/status` is the authoritative source
5. WebSocket `strategy_status` updates do NOT signal global kill switch state — must poll or read from REST
6. Only admin role can activate/deactivate. Non-admin should see a "Contact admin" message.
7. Deactivation requires both admin role AND PIN.

Kill switch history (last 10 events) must be accessible from the Risk Center.

### Rule 2: Per-Strategy Halt — Different from Global Kill Switch

Per-strategy halt (`POST /risk/strategies/{id}/halt`) works differently:
- Publishes a Redis message to `killswitch:strategy` channel
- The brain (strategy engine) must be running to receive this message
- Does NOT prevent the OMS from accepting that strategy's orders if they were already in flight
- Does NOT block manual orders from the UI

**UI MUST distinguish**:
- Global kill switch = RED (emergency, system-wide, OMS-level)
- Per-strategy halt = ORANGE (operational, strategy-level, brain-level)
- These are DIFFERENT controls on DIFFERENT severity levels

### Rule 3: PIN Verification

PIN is a 4-6 digit numeric code set separately from login password.

| Action | PIN location | HTTP header vs body |
|--------|-------------|---------------------|
| Place order | Header | `X-Trading-PIN: 1234` |
| Cancel order | Header | `X-Trading-PIN: 1234` |
| Close position | Body | `{ "pin": "1234" }` |
| Deploy strategy | Body | `{ "pin": "1234", ... }` |
| Undeploy strategy | Body | `{ "pin": "1234", ... }` |
| Activate kill switch | Body | `{ "pin": "1234", "reason": "..." }` |
| Deactivate kill switch | Body | `{ "pin": "1234" }` |
| Advanced orders | Header | `X-Trading-PIN: 1234` |
| Chat T1-T3 tools | Body (confirm endpoint) | `{ "tool_id": "...", "pin": "1234" }` |

**UI pattern for PIN-protected actions**:
1. User clicks "Place Order" button
2. UI shows PIN input modal (no server call yet)
3. User enters PIN → UI sends the full request with PIN
4. On success: close modal, show confirmation
5. On 403 (wrong PIN): show "Incorrect PIN" in modal, allow retry
6. On repeated failures: show "Too many attempts. Session may be locked."

The PIN modal should be reusable across all PIN-protected actions. Cache PIN for the session
(30 minutes or until logout) to avoid repeated entry for rapid trading.

### Rule 4: SEBI Compliance Signals in UI

| Requirement | Where to display | What to show |
|-------------|-----------------|--------------|
| **algo_id** | Order detail, trade journal, audit log | Full algo_id string (e.g., "EMA_V2_NSE") |
| **Audit trail** | Admin-only Audit Log page | Paginated, filterable, downloadable |
| **OTR monitoring** | Risk Center | Order-to-Trade Ratio gauge (threshold < 50) |
| **Algo approval** | Algo Management page | PENDING badge count in admin nav |

### Rule 5: Strategy State Machine

Strategies have two independent dimensions:
- **DB `enabled`**: is this strategy allowed to run? (set via PATCH or enable/disable endpoints)
- **Runtime `state`**: is it currently deployed and active? (from orchestrator)

Valid transitions for runtime state:
```
    PENDING → DEPLOYING → ACTIVE ←→ PAUSED
                                ↓
                            STOPPING → STOPPED
                                ↓
                              ERROR
```

UI must show BOTH dimensions simultaneously on every strategy card:
- DB enabled=false + no session: "Disabled" (grey)
- DB enabled=true + session ACTIVE: "Live" (green)
- DB enabled=true + session PAUSED: "Paused" (yellow)
- DB enabled=true + session ERROR: "Error" (red, with error detail)
- DB enabled=true + no session: "Ready" (blue, not yet deployed)

Transitions that require confirmation:
- DEPLOY (from Ready → PENDING → ACTIVE): requires PIN
- UNDEPLOY (from ACTIVE → STOPPING → STOPPED): requires PIN
- PAUSE/RESUME: no PIN
- ENABLE/DISABLE (DB field): no PIN, instant effect

### Rule 6: Financial Precision & Display

**Storage/transmission**: prices as paisa integers (rupees × 100) to avoid float rounding
**Display format**: Indian number system with 2 decimal places

```
₹1,23,456.78    (crore/lakh comma system: 1,23,456 = 1 lakh 23 thousand 456)
₹45.50          (paise shown when non-zero)
-₹12,345.00     (losses in red, prefix with minus)
+₹1,23,456.78   (gains in green, explicit plus for clarity)
```

**Conversion rules**:
- Display: `rupees = price_paisa / 100` → format as `₹${rupees.toLocaleString("en-IN", {minimumFractionDigits:2})}`
- Submit: `price_paisa = Math.round(rupeesInput * 100)` or send `price: float` directly
- P&L can be negative — always show sign (+ or -)
- Market cap in crores: `₹12,345 Cr` (1 crore = 10 million)

**Fields that are paisa integers** (divide by 100 to display):
`price_paisa`, `avg_price_paisa`, `fill_price_paisa`, `current_price_paisa`

**Fields that are float rupees** (display directly):
`total_pnl`, `realized_pnl`, `unrealized_pnl`, `portfolio_value`, `equity`, `var_95`, `total_realized`, `avg_win`, `avg_loss`

### Rule 7: Broker Credentials — Persistence Warning

Broker credentials entered via `PUT /brokers/{name}/credentials` are stored **in-memory only** in forge.
They are **lost when forge restarts** (Docker restart, deployment update, crash recovery).

**UI MUST**:
- Show a persistent warning on the Brokers page: "Credentials are not persisted. Re-enter after restart."
- Show when credentials were last entered (from token `obtained_at_ms`)
- Show token expiry countdown (IST time)
- The Fyers, Upstox, Shoonya tokens auto-refresh via background TOTP login (scout handles this)
- Zerodha requires manual OAuth flow every day (no TOTP available)

### Rule 8: Rate Limiting — Design for Graceful Degradation

UI should not hammer endpoints. Respect these server-side rate limits:

| Endpoint Group | Limit | On limit hit |
|----------------|-------|-------------|
| Login attempts | 5/min per IP | Show "Too many attempts. Try again in X seconds." |
| Candle queries | 60/min | Debounce chart interactions (min 1s between fetches) |
| Dashboard summary | 30/min | Use WebSocket for real-time, not polling |
| Trading orders (POST) | 30/min | Disable submit button briefly after each order |
| Backtest/Monte Carlo | 5/min | Show cooldown timer after run |
| Data downloads | 5/min | One download at a time, show queue |

HTTP 429 response format: `{ "detail": "Rate limit exceeded. Retry after X seconds." }`

### Rule 9: Error States — Every Component Must Handle These

Every component that fetches data must have defined behavior for:
- **Loading**: skeleton/spinner (not blank white space)
- **Empty**: meaningful empty state message with action (e.g., "No strategies yet. Create one →")
- **Error**: error message with retry button (log error to console, show user-friendly message)
- **Stale data**: indicator when WebSocket is disconnected and data may be outdated
- **Unauthorized (401)**: trigger logout flow (handled globally by axios interceptor)
- **Forbidden (403)**: show access denied with role explanation (not blank page)
- **Service unavailable (503)**: show "Platform service temporarily unavailable. Retrying..."

### Rule 10: Websocket Disconnect — Data Staleness Indication

When the WebSocket connection is lost:
- Show a subtle connectivity indicator in the header/status bar: "Reconnecting..." (orange dot)
- Real-time data (positions, orders, strategy_status) becomes stale
- Show staleness badge on widgets that depend on live WebSocket data: "Last updated 3m ago"
- Do NOT show stale P&L values without the staleness indicator
- Once reconnected: refresh data from REST, then re-subscribe to channels
- Reconnect with exponential backoff: 1s → 2s → 4s → 8s → 16s → 30s (max)

---

## Section 5: Real-Time Data Architecture

### WebSocket Endpoint

**URL**: `ws://localhost:8000/ws` (development) | `wss://<hostname>/ws` (production via nginx)

The nginx proxy configuration adds `Upgrade: websocket` headers automatically.
forge manages all WebSocket connections. Ticks from scout (feed processor) are relayed
by forge to subscribed clients via Redis pub/sub channel `ticks:*`.

### Authentication & Session

```
// Step 1: Connect
const ws = new WebSocket("wss://hostname/ws");

// Step 2: Authenticate immediately on open
ws.onopen = () => {
  ws.send(JSON.stringify({ type: "auth", token: JWT_ACCESS_TOKEN }));
};

// Step 3: Subscribe to channels
ws.send(JSON.stringify({ type: "subscribe", channel: "orders" }));
ws.send(JSON.stringify({ type: "subscribe", channel: "positions" }));
ws.send(JSON.stringify({ type: "subscribe", channel: "strategy_status" }));
ws.send(JSON.stringify({ type: "subscribe", channel: "ticks", symbols: ["NSE:RELIANCE", "NSE:NIFTY50"] }));

// Step 4: Heartbeat every 30s
setInterval(() => ws.send(JSON.stringify({ type: "ping", timestamp: Date.now() })), 30000);
```

### Channel Reference

#### Channel: `ticks`
Subscribe with specific symbols list. Receive one message per tick from market.

```typescript
// Subscribe
{ type: "subscribe", channel: "ticks", symbols: ["NSE:RELIANCE", "NSE:INFY"] }

// Unsubscribe specific symbols
{ type: "unsubscribe", channel: "ticks", symbols: ["NSE:INFY"] }

// Received messages:
{ type: "tick", data: {
    symbol: "NSE:RELIANCE",
    price: 2450.50,           // LTP (Last Traded Price) in rupees
    volume: 12345,            // cumulative volume for today
    bid: 2450.40,
    ask: 2450.60,
    timestamp: 1740803400000  // EpochMs
}}

{ type: "candle", data: {
    symbol: "NSE:RELIANCE",
    timestamp: 1740803400000, // candle open time EpochMs
    open: 2448.00,
    high: 2452.00,
    low: 2447.50,
    close: 2450.50,
    volume: 98765
}}
```

Tick rate during market hours: ~100ms per symbol. Candle events: every 60s (1m candle close).
Subscribing to >10 symbols simultaneously may impact UI performance — throttle rendering.

#### Channel: `orders`
Receive real-time order status updates. No symbol filter — all orders for authenticated user.

```typescript
{ type: "subscribe", channel: "orders" }

// Received:
{ type: "order", data: OrderListItem }   // full order object, same shape as GET /trading/orders response
```

Update frequency: on every order state change (submitted → partial → filled | cancelled | rejected).

#### Channel: `positions`
Receive real-time position updates on every fill event.

```typescript
{ type: "subscribe", channel: "positions" }

// Received:
{ type: "position", data: PositionItem }   // full position object
```

Update frequency: on every fill that changes a position.

#### Channel: `strategy_status`
Receive strategy runtime state transitions.

```typescript
{ type: "subscribe", channel: "strategy_status" }

// Received:
{ type: "strategy_status", data: {
    strategy_id: string,
    status: "pending"|"deploying"|"active"|"paused"|"stopping"|"stopped"|"error",
    message?: string    // error detail if status is "error"
}}
```

Update frequency: on deploy, undeploy, pause, resume, error events.

### WebSocket Connection Lifecycle (Full State Machine)

```
DISCONNECTED
    │ (page load or session restore)
    ↓
CONNECTING
    │ (WebSocket.onopen)
    ↓
AUTHENTICATING  ─── send { type: "auth", token }
    │ (auth ack received OR timeout 5s)
    ↓
SUBSCRIBING  ─── send subscribe messages per channel
    │
    ↓
CONNECTED  ←────────────────────────────────────────┐
    │ (messages flow, ping/pong active)              │
    │ (WebSocket.onclose or heartbeat timeout)       │
    ↓                                               │
RECONNECTING                                        │
    │ (exponential backoff wait)                    │
    │ 1s → 2s → 4s → 8s → 16s → 30s (then 30s each)│
    └────────────────────────────────────────────────┘
```

**Connection state must be shown in UI**:
- Green dot: CONNECTED
- Orange pulsing: CONNECTING | RECONNECTING | AUTHENTICATING
- Red dot: FAILED (after max retries, ~5 minutes)

**On reconnect**:
1. Re-send auth message
2. Re-send all active subscriptions
3. Fetch REST snapshot for orders + positions + strategy_status to fill the gap
4. Update all real-time widgets with REST data before WS resumes

### Pages That Require WebSocket vs REST Polling

| Page | WebSocket required | If WS unavailable |
|------|--------------------|-------------------|
| Dashboard | Yes (orders, positions, strategy_status) | Poll /dashboard/summary every 30s |
| Order Book | Yes (orders) | Poll GET /trading/orders every 10s |
| Positions / Live P&L | Yes (positions) | Poll GET /trading/live-pnl every 15s |
| Strategy Manager | Yes (strategy_status) | Poll GET /orchestrator/status every 30s |
| Market Data / Charts | Yes (ticks, candles) | Only show historical REST candles |
| Analytics | No | REST only (historical data) |
| Backtest / Paper | No | REST only (async job result) |
| Trade Journal | No | REST only |
| ML Dashboard | No | REST only (Redis snapshots, not streaming) |
| Risk Center | No (kill switch uses REST) | REST only |
| Brokers | No | REST only |
| Reports | No | REST only |
| Chat | SSE (not WS) | Degraded: streaming disabled, show full response on complete |

### Tick Rendering Performance Guidelines

When rendering live tick data:
- **Throttle UI updates**: Update chart/price display at most 10 times/second (100ms debounce)
- **Price flash animation**: Flash green on price increase, red on decrease (150ms duration)
- **Volume bar**: Use cumulative volume, reset at market open (9:15 AM IST)
- **Symbol count**: Each subscribed symbol generates ~6-10 ticks/second during active market
- **Use virtual rendering** for order books and position lists to handle high update rates
- **Batch state updates**: Group multiple tick updates into single React state update per animation frame

---

## Section 6: TypeScript Type Library

> Use these exact type definitions when specifying component props, API hooks, and state shapes
> in your design specification. These are derived from the backend Pydantic schemas.

### Utility Types

```typescript
type Paisa = number;      // integer, always rupees × 100. e.g., 245050 = ₹2450.50
type Rupees = number;     // float, display value. e.g., 2450.50
type EpochMs = number;    // integer milliseconds since Unix epoch UTC
type StrategyId = string; // UUID v4 string
type OrderId = string;    // UUID v4 string
type SessionId = string;  // UUID v4 string
type AlgoId = string;     // human-readable, e.g., "EMA_V2_NIFTY"
type Symbol = string;     // "EXCHANGE:TICKER", e.g., "NSE:RELIANCE", "NSE:NIFTY25MARFUT"
type BrokerName = "fyers" | "zerodha" | "upstox" | "shoonya";
```

### Enums

```typescript
// CRITICAL: side is lowercase, order_type is UPPERCASE
enum OrderSide {
  BUY = "buy",
  SELL = "sell"
}

enum OrderType {
  MARKET = "MARKET",
  LIMIT = "LIMIT",
  SL = "SL",
  SL_MARKET = "SL_MARKET"
}

enum OrderStatus {
  NEW = "new",
  SUBMITTED = "submitted",
  PARTIAL = "partial",
  FILLED = "filled",
  CANCELLED = "cancelled",
  REJECTED = "rejected"
}

enum StrategyState {
  PENDING = "pending",
  DEPLOYING = "deploying",
  ACTIVE = "active",
  PAUSED = "paused",
  STOPPING = "stopping",
  STOPPED = "stopped",
  ERROR = "error"
}

enum AlgoApprovalStatus {
  PENDING = "PENDING",
  APPROVED = "APPROVED",
  REJECTED = "REJECTED"
}

enum SignalType {
  BUY = "BUY",       // uppercase in inference records
  SELL = "SELL",
  HOLD = "HOLD"
}

enum DriftSeverity {
  OK = "ok",         // PSI < 0.1
  WARN = "warn",     // PSI 0.1-0.2
  HIGH = "high"      // PSI > 0.2
}

enum UserRole {
  ADMIN = "admin",
  TRADER = "trader",
  VIEWER = "viewer"
}
```

### Auth Types

```typescript
interface User {
  username: string;
  role: UserRole;
}

interface LoginRequest {
  username: string;
  password: string;
}

interface AuthResponse {
  access_token: string;
  token_type: "bearer";
  role: UserRole;
}
```

### Strategy Types

```typescript
interface Strategy {
  strategy_id: StrategyId;
  id: StrategyId;            // alias
  name: string;
  strategy_type: string;     // e.g., "ema_crossover"
  type: string;              // alias for strategy_type
  symbols: Symbol[];
  parameters: Record<string, unknown>;   // all custom params (freeform JSON)
  params: Record<string, unknown>;       // alias
  enabled: boolean;          // DB field: allowed to run
  created_at: EpochMs;
  updated_at: EpochMs;
}

interface StrategyMetrics {
  total_pnl: Rupees;
  win_rate: number;          // 0.0-1.0
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  active_positions: number;
}

interface StrategyCreate {
  name: string;
  strategy_type: string;
  symbols: Symbol[];
  params?: Record<string, unknown>;
  risk_budget?: Rupees;      // default 50000 (₹50K)
  max_position_size?: number; // default 100
}

interface StrategyUpdate {
  name?: string;
  params?: Record<string, unknown>;
  risk_budget?: Rupees;
  enabled?: boolean;
}

// Runtime session (from orchestrator, separate from DB strategy)
interface SessionInfo {
  session_id: SessionId;
  strategy_id: StrategyId;
  state: StrategyState;
  symbols: Symbol[];
  broker: BrokerName;
}

interface OrchestratorStatus {
  active_sessions: number;
  total_sessions: number;
  total_strategies: number;
  sessions: SessionInfo[];
  subscriptions: string[];    // e.g., ["NSE:RELIANCE", "NSE:INFY"]
  conflicts: Array<{ symbol: Symbol; strategies: StrategyId[] }>;
}
```

### Order Types

```typescript
interface PlaceOrderRequest {
  symbol: Symbol;
  side: OrderSide;
  quantity: number;
  price_paisa?: Paisa;  // OR use price (not both required)
  price?: Rupees;
  order_type: OrderType;
}

interface OrderListItem {
  order_id: OrderId;
  id: OrderId;              // alias
  symbol: Symbol;
  side: OrderSide;
  quantity: number;
  price_paisa: Paisa;
  price?: Rupees;
  order_type: OrderType;
  status: OrderStatus;
  strategy_id?: StrategyId;
  algo_id?: AlgoId;
  filled_quantity?: number;
  filled_price_paisa?: Paisa;
  created_at: EpochMs;
  updated_at: EpochMs;
}

interface OrderResponse {
  order_id: OrderId;
  status: "submitted" | "accepted" | "rejected";
  message: string;
}

interface LatencyWaterfall {
  order_id: OrderId;
  waterfall: {
    oms_received_ms?: EpochMs;
    risk_check_complete_ms?: EpochMs;
    broker_submitted_ms?: EpochMs;
    broker_ack_ms?: EpochMs;
    fill_received_ms?: EpochMs;
  };
  total_latency_ms: number;
}
```

### Position & P&L Types

```typescript
interface PositionItem {
  symbol: Symbol;
  side: OrderSide;
  quantity: number;
  avg_price_paisa: Paisa;
  avg_price: Rupees;           // display value
  current_price_paisa?: Paisa;
  unrealized_pnl?: Rupees;
  realized_pnl?: Rupees;
  strategy_id?: StrategyId;
}

interface LivePnL {
  total_realized_pnl: Rupees;
  total_unrealized_pnl: Rupees;
  net_pnl: Rupees;
  positions: PositionItem[];
  open_order_count: number;
  filled_order_count: number;
}

interface DashboardSummary {
  total_strategies: number;
  active_strategies: number;
  total_orders_today: number;
  open_orders: number;
  filled_orders: number;
  total_positions: number;
  total_realized_pnl: Rupees;
  kill_switch_active: boolean;
  kill_switch_reason: string;
  timestamp_ms: EpochMs;
}
```

### Risk Types

```typescript
interface KillSwitchEvent {
  action: "activated" | "deactivated";
  user: string;
  reason: string;
  timestamp_ms: EpochMs;
}

interface KillSwitchStatus {
  is_active: boolean;
  state: "active" | "inactive";
  triggered_by?: string;
  triggered_at_ms?: EpochMs;
  reason?: string;
  history: KillSwitchEvent[];
}

interface VaRResponse {
  var_95: Rupees;        // negative = potential loss
  var_99: Rupees;
  cvar_95: Rupees;       // Expected Shortfall (worse than VaR)
  cvar_99: Rupees;
  portfolio_value: Rupees;
  method: string;
}

interface ConcentrationEntry {
  symbol: Symbol;
  weight_pct: number;    // 0-100
  value: Rupees;
}

interface ConcentrationResponse {
  hhi: number;           // 0-10000. > 2500 = concentrated, > 5000 = dangerous
  is_concentrated: boolean;
  entries: ConcentrationEntry[];
}

interface CorrelationResponse {
  pairs: Array<{ symbol_a: Symbol; symbol_b: Symbol; correlation: number }>; // -1 to 1
  high_correlation_count: number;  // |correlation| > 0.7
}
```

### Broker Types

```typescript
interface BrokerStatus {
  broker: BrokerName;
  connected: boolean;
  composite_score: number;   // 0.0-1.0
  latency_p50: number;       // ms
  fill_rate: number;         // 0.0-1.0
  error_rate: number;        // 0.0-1.0
  is_available: boolean;
}

interface BrokerDetail extends BrokerStatus {
  latency_score: number;
  fill_rate_score: number;
  slippage_score: number;
  cost_score: number;
  margin_score: number;
  reason: string;
}

interface TokenStatus {
  broker: BrokerName;
  has_token: boolean;
  token_status: "valid" | "expired" | "needs_refresh" | "not_obtained";
  obtained_at_ms: EpochMs;
  expires_at_ms: EpochMs;
}
```

### Market Data Types

```typescript
interface Candle {
  ts: EpochMs;
  symbol: Symbol;
  o: number; h: number; l: number; c: number;  // OHLC in rupees
  v: number;  // volume
}

interface Tick {
  symbol: Symbol;
  price: Rupees;   // LTP (Last Traded Price) — NOT ltp, field is named price
  volume: number;
  bid: Rupees;
  ask: Rupees;
  timestamp: EpochMs;
}

interface Fundamentals {
  symbol: Symbol;
  pe_ratio?: number; pb_ratio?: number;
  market_cap?: Rupees;  // in crores (×10M)
  sector?: string; industry?: string;
  earnings_date?: string;  // ISO date
  dividend_yield?: number;  // percentage
  eps?: number; book_value?: number; face_value?: number;
  high_52w?: Rupees; low_52w?: Rupees;
  updated_at?: EpochMs;
}
```

### Analytics Types

```typescript
interface AttributionResponse {
  total_pnl: Rupees;
  total_trades: number;
  win_rate: number;       // 0.0-1.0
  sharpe_ratio: number;
  by_strategy: Array<{ strategy_id: StrategyId; pnl: Rupees; trade_count: number; win_rate: number }>;
  by_symbol: Array<{ symbol: Symbol; pnl: Rupees; trade_count: number }>;
}

interface MonthlyEntry {
  year: number;
  month: number;          // 1-12
  pnl: Rupees;
  return_pct: number;     // percentage (e.g., 2.5 = 2.5%)
  trade_count: number;
}

interface MonthlyResponse {
  entries: MonthlyEntry[];
  best_month_pnl: Rupees;
  worst_month_pnl: Rupees;
}

interface ByStrategyEntry {
  strategy_id: StrategyId;
  total_pnl: Rupees;
  trade_count: number;
  win_rate: number;
  sharpe: number;
  max_drawdown_pct: number;  // positive percentage (e.g., 12.5 = 12.5%)
}
```

### Trade Journal Types

```typescript
interface TradeEntry {
  id: string;
  symbol: Symbol;
  side: "BUY" | "SELL";   // uppercase in trade list
  strategy_id: StrategyId;
  strategy_name?: string;
  entry_time: EpochMs;
  exit_time?: EpochMs;     // null for open trades
  entry_price: Rupees;
  exit_price?: Rupees;     // null for open trades
  quantity: number;
  realized_pnl: Rupees;    // 0 for open trades
  slippage_bps: number;    // basis points
  hold_duration_sec: number;
  exit_reason?: string;    // "eod_close" | "stop_loss" | "target" | "manual"
  algo_id: AlgoId;
  order_id: OrderId;
  broker?: BrokerName;
}

interface TradeStats {
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate: number;          // 0.0-1.0
  profit_factor: number;     // gross_wins / gross_losses
  avg_hold_sec: number;
  avg_slippage_bps: number;
  avg_win: Rupees;
  avg_loss: Rupees;          // positive value (magnitude of loss)
  best_trade_pnl: Rupees;
  worst_trade_pnl: Rupees;   // negative value
  total_pnl: Rupees;
  expectancy: Rupees;        // expected value per trade
}

interface JournalEntry {
  id: string;
  user_id: string;
  order_id?: OrderId;
  strategy_id?: StrategyId;
  title: string;
  body: string;
  tags: string[];
  sentiment: "bullish" | "bearish" | "neutral";
  created_at: EpochMs;
  updated_at: EpochMs;
}
```

### ML Pipeline Types

```typescript
interface ModelInfo {
  name: string;
  version: string;
  accuracy: number;    // 0.0-1.0
  predictions: number; // total predictions made
}

interface MlPipelineStatus {
  anomaly_detector: {
    active: boolean;
    warmup_current: number;    // ticks processed
    warmup_required: number;   // typically 100
    threshold: number;         // Mahalanobis distance threshold (4.5 default)
  };
  drift_monitor: {
    active: boolean;
    reference_set: boolean;    // true = has reference distribution
    reference_samples: number; // needs 2000+ for stable estimates
  };
  model_server: {
    champion: ModelInfo;
    challenger?: ModelInfo;    // null if no challenger
  };
  adaptive_sizer: {
    active: boolean;
    current_penalty: number;   // 0.0-1.0. < 0.5 → all signals rejected!
  };
}

interface DriftFeature {
  feature: string;
  psi: number;              // Population Stability Index
  severity: DriftSeverity;  // ok | warn | high
}

interface DriftStatus {
  strategy_id: StrategyId;
  features: DriftFeature[];
  overall_penalty: number;  // applied to signal confidence
}

interface InferenceRecord {
  timestamp: EpochMs;
  symbol: Symbol;
  model_score: number;           // raw model output 0.0-1.0
  anomaly_penalty: number;       // 0.0-1.0 (1.0 = no penalty)
  drift_penalty: number;
  regime_penalty: number;
  correlation_penalty: number;
  final_confidence: number;      // product of all penalties × model_score
  quantity: number;              // suggested position size
  signal: SignalType;
}
```

### Simulation Types

```typescript
interface BacktestMetrics {
  total_pnl: Rupees;
  total_trades: number;
  win_rate: number;
  sharpe: number;
  sortino: number;
  max_drawdown: Rupees;          // absolute value
  max_drawdown_pct: number;      // percentage
  profit_factor: number;
  elapsed_ms: number;
}

interface BacktestResult {
  backtest_id: string;
  strategy_name: string;
  status: "completed" | "failed";
  metrics: BacktestMetrics;
  equity_curve: Array<{ timestamp: EpochMs; equity: Rupees }>;
}

interface MonteCarloResponse {
  result_uid: string;
  status: string;
  probability_of_ruin: number;    // 0.0-1.0
  median_final_capital: Rupees;
  mean_final_capital: Rupees;
  percentile_5: Rupees;
  percentile_25: Rupees;
  percentile_75: Rupees;
  percentile_95: Rupees;
  median_max_dd: Rupees;
  p95_max_dd: Rupees;
  fan_chart: Array<{ step: number; p5: Rupees; p25: Rupees; p50: Rupees; p75: Rupees; p95: Rupees }>;
}

interface WalkForwardWindow {
  window_idx: number;
  train_sharpe: number;
  test_sharpe: number;
  best_params: Record<string, unknown>;
}

interface WalkForwardResponse {
  result_uid: string;
  status: string;
  windows: WalkForwardWindow[];
  avg_train_sharpe: number;
  avg_test_sharpe: number;
  overfit_ratio: number;    // avg_train_sharpe / avg_test_sharpe (> 1.5 = overfitting)
}
```

### Algo Registry Types

```typescript
interface AlgoRecord {
  algo_id: AlgoId;
  strategy_name: string;
  version: string;
  description?: string;
  exchange_approval_ref?: string;
  max_order_value?: Rupees;
  max_open_positions?: number;
  approval_status: AlgoApprovalStatus;
  approved_at?: string;    // ISO datetime
  approved_by?: string;
  created_at: string;      // ISO datetime
  updated_at: string;
  created_by?: string;
}
```

### Chat Types

```typescript
interface TextPart {
  type: "text";
  text: string;
}

interface ToolCallPart {
  type: "tool_call";
  tool_id: string;
  tool_name: string;
  tool_tier: "T0" | "T1" | "T2" | "T3";  // T0=no confirm, T1-T3=require PIN
  args: Record<string, unknown>;
  requires_confirmation: boolean;
}

interface ToolResultPart {
  type: "tool_result";
  tool_id: string;
  result: unknown;
  status: "success" | "error" | "rejected";
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  parts: Array<TextPart | ToolCallPart | ToolResultPart>;
  timestamp: EpochMs;
}
```

### WebSocket Message Types

```typescript
interface WsAuthMessage { type: "auth"; token: string; }
interface WsSubscribeMessage { type: "subscribe"; channel: string; symbols?: Symbol[]; }
interface WsPingMessage { type: "ping"; timestamp: EpochMs; }
interface WsPongMessage { type: "pong"; timestamp: EpochMs; }
interface WsTickMessage { type: "tick"; data: Tick; }
interface WsCandleMessage { type: "candle"; data: Candle; }
interface WsOrderMessage { type: "order"; data: OrderListItem; }
interface WsPositionMessage { type: "position"; data: PositionItem; }
interface WsStrategyStatusMessage {
  type: "strategy_status";
  data: { strategy_id: StrategyId; status: StrategyState; message?: string; };
}

type WsIncomingMessage =
  | WsPongMessage | WsTickMessage | WsCandleMessage
  | WsOrderMessage | WsPositionMessage | WsStrategyStatusMessage;
```

---

## Section 7: Existing UI Context (Improvement Reference)

> This section describes the **current** visor frontend (v2.0, 2026-03-01) so the design AI understands what exists and where it falls short. The new design should improve upon these gaps, not replicate them.

---

### 7.1 Existing Page Inventory (18 Pages)

The current visor has these pages (all React 19 SPAs at the paths shown):

| Page | URL Path | Primary Role |
|------|----------|-------------|
| Dashboard | `/` | KPI overview, live P&L, strategy cards |
| Order Book | `/orders` | Place orders, view fill history |
| Strategies | `/strategies` | List, enable/disable, view metrics |
| Backtest | `/backtest` | Run backtest, view results + equity curve |
| Paper Trading | `/paper-trading` | Start/stop paper sessions, portfolio view |
| Analytics | `/analytics` | Attribution by strategy+symbol, monthly PnL |
| Trade Journal | `/journal` | CRUD journal entries, trade notes |
| Market Data | `/market-data` | OHLCV charts, pipeline health, gap detection |
| Risk | `/risk` | VaR/CVaR gauges, concentration HHI, kill switch |
| Brokers | `/brokers` | Connection status, token management |
| Orchestrator | `/orchestrator` | Deploy/undeploy strategies |
| Algo Management | `/algo-management` | SEBI algo registry, approve/reject |
| Options | `/options` | Greeks, payoff diagrams |
| Reports | `/reports` | CSV export, PnL by symbol, tax summary |
| Audit Log | `/audit` | SEBI audit trail (admin only) |
| Chat | `/chat` | AI chat with SSE streaming |
| ML Dashboard | `/ml` | Pipeline status, drift monitor, anomaly detector |
| Scanner | `/scanner` | Symbol scanner (proxy to arena) |

---

### 7.2 Technology Stack (Current)

> The design AI may propose a different stack if well-justified, but should be aware of what is already built.

| Layer | Technology | Notes |
|-------|-----------|-------|
| Framework | React 19 + TypeScript 5.x | Concurrent features, transitions |
| Build | Vite 5 | HMR, tree-shaking |
| UI Components | shadcn/ui (Radix primitives) | Headless, composable |
| Animation | Framer Motion | Page transitions, price flash |
| Charts | Recharts + lightweight-charts | Line/bar charts + TradingView-style candles |
| Layout | react-grid-layout | Draggable/resizable widget grid |
| Validation | Zod | Client-side schema validation |
| State | React Context + local useState | No Redux/Zustand currently |
| HTTP | Axios with interceptors | JWT auto-attach, CSRF header, 401 redirect |
| WebSocket | Custom ChetakWSClient class | Reconnect, auth, subscribe |
| Styling | Tailwind CSS v3 | Dark-mode-first, utility classes |

---

### 7.3 Current UX Patterns (Preserve or Improve)

**Density System**: Three density modes — `compact` (condensed tables), `comfortable` (standard), `spacious` (wide padding). Applies platform-wide via CSS custom properties. Traders use compact; analysts prefer spacious.

**Workspace Presets**: Four named presets — `Default`, `Trading` (order book + positions prominent), `Analytics` (charts + journal), `Compact` (minimal chrome). Activated via keyboard shortcuts `Ctrl+1`, `Ctrl+2`, `Ctrl+3`, `Ctrl+4`. Layouts persist in `localStorage`.

**Dark Mode Only**: The platform runs in a single dark-mode quant terminal aesthetic. There is NO light mode. Color palette: `#0a0a0f` (background), `#1a1a2e` (card), `#00d4aa` (accent/brand), `#ef4444` (danger/negative PnL), `#22c55e` (positive PnL).

**Price Flash Animations**: When a tick arrives with a price change, the price element flashes green (price up) or red (price down) for 150ms. This is essential for live trading — DO NOT remove in the new design.

**SEBI Audit Trail**: Individual trade detail panels include an expandable "Audit Trail" section showing `algo_id`, `broker_order_id`, order lifecycle timestamps, and fill breakdown. This is SEBI-mandatory and must be present.

**Session Timer**: Header shows a countdown HH:MM:SS to market close (15:30 IST). Turns red in the last 30 minutes.

**Keyboard Navigation**: `Ctrl+O` opens the global order entry modal. `Ctrl+K` opens a command palette. `Ctrl+1-4` switch workspace presets. `Esc` closes modals.

---

### 7.4 Known UX Gaps (The New Design MUST Address These)

> These are documented weaknesses in the current design. The new design spec MUST propose solutions.

**Gap 1 — No Unified Notification Center**
Fill notifications, strategy state changes, drift alerts, and system errors are each surfaced differently (toast for fills, badge on nav icon for strategy, console for errors). There is no single panel where a trader can see all recent events in chronological order. A running live system on a busy trading day generates 50-200 relevant events. The trader misses many.

*What is needed*: A persistent notification feed (right-side panel or overlay) with categories (fills, strategy, risk, system), severity levels (info/warning/critical), and mark-as-read. Critical events (kill switch, margin breach) should auto-expand.

**Gap 2 — Kill Switch Not Prominently Visible**
The global kill switch control lives only on the Risk page (`/risk`). A trader on the Order Book page or Dashboard has no visual indicator that the kill switch is active — they will receive a `403 Forbidden` error when placing an order with no explanation visible on screen.

*What is needed*: A `KillSwitchBanner` that is ALWAYS visible at the top of every screen when the kill switch is active (global level = red banner, per-strategy halt = amber badge on strategy card). The banner must show: activated time, activated by, and a one-click deactivate button for admins.

**Gap 3 — Broker Status Not Surfaced in Trading Flow**
The broker connection status lives only on the Brokers page (`/brokers`). If a broker goes offline mid-session, traders on the Order Book page have no visual warning. Orders will fail at submission with a generic "broker error".

*What is needed*: A `BrokerStatusBar` (persistent in the app header or Order Book) showing the active broker's connection score (0-100), token validity countdown (e.g., "Token valid 14h 23m"), and a warning badge when score < 70. Status should poll `GET /api/v1/brokers/status` every 60s.

**Gap 4 — Strategy Signals and ML Inference Not Visible in Trading Flow**
The Dashboard shows strategy P&L but not the signal pipeline status. A trader cannot see: (a) when did a strategy last generate a signal? (b) is the ML pipeline currently penalizing signal confidence? (c) is the anomaly detector in warmup phase?

*What is needed*: Strategy cards should show a "last signal at HH:MM" timestamp and a small ML confidence indicator (green = `penalty >= 1.0`, amber = `0.5 <= penalty < 1.0`, red = `penalty < 0.5` = signals rejected). The ML Dashboard data should be summarized in a header status chip, not buried in a separate page.

**Gap 5 — Risk Dashboard Lacks Real-Time OTR Display**
The Risk page has VaR gauges and concentration HHI but does NOT display the Order-to-Trade Ratio (OTR), which is the SEBI compliance metric most likely to trigger regulatory action. The compliance worker (sentinel) monitors it, but the value is not surfaced in the UI.

*What is needed*: An OTR gauge on the Risk page with a threshold line at 50 (SEBI limit). Should show current OTR and a rolling 30-minute trend sparkline. If OTR > 45, display an amber warning; OTR > 50, display a red critical alert.

**Gap 6 — No Guided Onboarding Flow**
A first-time user (or a user after a forge restart that cleared broker credentials) must navigate to: Brokers (enter credentials) -> test connection -> Orchestrator (deploy strategies) -> Algo Management (check approvals) -> Dashboard. There is no guided flow — a new admin can get lost.

*What is needed*: A guided onboarding checklist card on the Dashboard that appears when: (a) no broker is connected, or (b) no strategy is deployed. Steps: 1. Connect broker -> 2. Verify token -> 3. Deploy strategy -> 4. Start trading. Dismissible after completion.

---

### 7.5 Pages That Need Full Redesign vs. Refinement

| Page | Assessment | Priority |
|------|-----------|----------|
| Dashboard | Needs redesign — KPI layout is flat, no hierarchy | HIGH |
| Order Book | Needs redesign — order entry and fill table should be two-panel | HIGH |
| Risk | Needs redesign — add OTR gauge, kill switch prominence | HIGH |
| Strategies | Refinement — add signal pipeline status per card | MEDIUM |
| Orchestrator | Merge into Strategies page (redundant navigation) | MEDIUM |
| Brokers | Refinement — add token expiry countdown | MEDIUM |
| Analytics | Refinement — attribution chart needs drill-down | MEDIUM |
| ML Dashboard | Redesign — too technical, needs distilled summary view | MEDIUM |
| Backtest | Refinement — metrics table needs statistical significance labels | LOW |
| Reports | Functional, needs cosmetic polish only | LOW |
| Audit Log | Functional (admin-only, SEBI-compliant), keep as-is | LOW |

---

## Section 8: Design Deliverables Specification

> **AI READER — THIS IS YOUR TASK LIST.** After reading Sections 0-7, produce the following deliverables in order. Each is described precisely. Do not skip any item. Do not write implementation code.

---

### 8.0 Before You Begin: Ground Rules

1. **Output is a design specification document only.** Not TypeScript, not JSX, not CSS. Design spec.
2. **Use ASCII box drawings for all wireframe mockups.** No rendered code.
3. **Name all components in PascalCase** matching React conventions (e.g., `KillSwitchBanner`, `OrderEntryForm`).
4. **Group everything by user role** where role-based visibility applies (admin / trader / viewer).
5. **Reference TypeScript types from Section 6** when specifying component props or state shapes.
6. **Reference API endpoints from Section 3** when specifying data sources.
7. **Reference WebSocket channels from Section 5** when specifying real-time behavior.
8. **Flag API gaps** — if a screen requires data that no endpoint provides, explicitly mark it as `[API GAP: needs new endpoint]`.
9. **Address all 6 gaps from Section 7.4** — propose a concrete solution for each gap in the relevant screen spec.

---

### 8.1 Deliverable 1: Screen Inventory

Produce a complete table of all UI screens with the following columns:

| Column | Description |
|--------|-------------|
| Screen Name | PascalCase component name (e.g., `DashboardPage`) |
| URL Path | React Router path (e.g., `/`) |
| Access Roles | `admin` \| `trader` \| `viewer` (comma-separated) |
| Purpose | One sentence describing what a user does here |
| REST Data Sources | `GET /api/v1/...` endpoint paths, comma-separated |
| WebSocket Channels | `ticks` \| `orders` \| `positions` \| `strategy_status`, comma-separated or "none" |
| Update Frequency | `real-time` \| `polling (Ns)` \| `static` |
| PIN Required | `yes` \| `no` |

Include at minimum: Dashboard, OrderBook, StrategyManager, BacktestPage, PaperTradingPage, AnalyticsPage, TradeJournalPage, MarketDataPage, RiskCenter, BrokerManager, OrchestratorPage, AlgoManagementPage, OptionsPage, ReportsPage, AuditLogPage, ChatPage, MLDashboardPage, ScannerPage.

Propose any additional screens that are clearly missing from the current 18 (e.g., a unified notification center, profile/settings page).

---

### 8.2 Deliverable 2: Information Architecture

Define the navigation structure. Specify:

**2a. Primary Navigation** (left sidebar or top nav): List all nav items in display order with their icon description, label text, URL, and minimum required role.

**2b. Secondary Navigation** (per-section tabs or sub-nav): For each primary nav section that has sub-pages, list the sub-navigation items.

**2c. Global Persistent Elements**: Describe every element that appears on ALL pages regardless of route. This MUST include:
- App header (what goes in it)
- `KillSwitchBanner` placement and visibility rules
- `BrokerStatusBar` placement
- Notification center access point
- ML Pipeline status chip
- Session timer (market hours countdown)

**2d. Role-Based Visibility Rules**: A table showing which nav items are hidden/disabled for viewer role vs trader role vs admin role.

**2e. Quick-Access Controls**: Define the keyboard shortcut map for the full application (not just Ctrl+1-4).

---

### 8.3 Deliverable 3: Component Hierarchy

For each of the 18+ screens from Deliverable 1, produce a component tree in the following format:

```
PageName
├── PageHeader (props: title, breadcrumb?)
├── MainContent
│   ├── ComponentA (props: {field: Type}, state: {field: Type})
│   │   ├── SubComponentA1 (props: ...)
│   │   └── SubComponentA2 (props: ...)
│   └── ComponentB (props: ...)
└── SidePanel? (optional)
```

Rules:
- Leaf components must list their key props with TypeScript types from Section 6
- State that lives in global context (e.g., WebSocket messages, kill switch status) must be marked as `[global]`
- State that lives in local component state must be marked as `[local]`
- Async data (from REST) must show the loading/error/empty states as a comment

---

### 8.4 Deliverable 4: Data Flow Diagrams (5 Critical Screens)

For the 5 most complex screens, produce ASCII data flow diagrams showing how data moves from source to display. Use this format:

```
[Source] ──── transformation ────> [Consumer]
```

Produce diagrams for:

**4a. Dashboard Data Flow**
Show: `/dashboard/summary` REST response -> KPI widget population -> WebSocket `orders` + `positions` + `strategy_status` channels -> live update mechanism -> which KPIs update in real-time vs on page refresh.

**4b. Order Placement Flow**
Show: User input -> `OrderEntryForm` validation -> PIN modal -> `POST /api/v1/trading/orders` with `X-Trading-PIN` header -> success/error handling -> WebSocket `orders` channel fill notification -> order list update.

**4c. Strategy Deploy Flow**
Show: Strategy list fetch -> user clicks Deploy -> PIN required -> `POST /api/v1/orchestrator/deploy` -> polling strategy status or WebSocket `strategy_status` channel -> state badge update (`pending -> deploying -> active`).

**4d. Kill Switch Activation Flow**
Show: Admin clicks activate -> PIN modal (body PIN) -> `POST /api/v1/risk/kill-switch/activate` -> HTTP 403 guard active on all order endpoints -> `KillSwitchBanner` appears on all screens -> deactivation flow.

**4e. Live P&L Update Flow**
Show: WebSocket `positions` channel message -> `PositionItem` data shape -> unrealized P&L calculation (price * quantity vs avg_price) -> `LivePnLWidget` update -> price flash animation -> daily P&L aggregation.

---

### 8.5 Deliverable 5: Key Component Specifications

Produce a detailed specification for each of the following 10 critical components. For each, include:
- **Purpose**: What it does in one sentence
- **Props**: TypeScript interface (using types from Section 6)
- **States**: All visual states (loading, empty, error, active, stale-data)
- **Behavior**: User interactions and system events it responds to
- **API Calls**: Which endpoints it calls, when, and how often
- **WebSocket**: Which channels it subscribes to, if any
- **ASCII Wireframe**: A box-drawing mockup of the component in its default state

**Component 5.1: KillSwitchBanner**
- Appears at the TOP of every page when `is_active === true` (global) or when any strategy is halted (amber variant)
- Must show: status, triggered_by, triggered_at (IST time), "Deactivate" button (admin only, requires PIN)
- Two severity variants: RED (global kill switch) and AMBER (per-strategy halt)

**Component 5.2: OrderEntryForm**
- Symbol picker (autocomplete from `GET /api/v1/market-data/instruments/search`), side toggle (BUY/SELL), order type (MARKET/LIMIT), quantity input, price input (LIMIT only), PIN input
- Validation: quantity > 0, price_paisa > 0 for LIMIT, symbol in correct format `NSE:XXX`
- Submit: disabled if kill switch active (show tooltip explaining why)
- On 403: display "Kill switch is active — orders blocked"

**Component 5.3: StrategyCard**
- Shows: strategy name, symbols list, current state badge (color-coded by `StrategyState` enum), last P&L, enable/disable toggle, "last signal" timestamp, ML penalty indicator
- State badge colors: `active`=green, `paused`=amber, `error`=red, `deploying`=blue (animated pulse), `stopped`=gray
- WebSocket: subscribes to `strategy_status` channel, updates badge on state change

**Component 5.4: LivePnLWidget**
- Shows: total unrealized P&L in rupees (color-coded green/red), daily realized P&L, total P&L (sum)
- Breakdown: expandable list of positions with individual P&L
- Refreshes from WebSocket `positions` channel on each message
- Price flash: the total P&L value flashes on update (150ms green/red flash)

**Component 5.5: BrokerStatusBar**
- Persistent strip in the header or Order Book sidebar
- Shows: broker name, connection score (0-100) as a colored badge, token obtained_at, token expires_at as "expires in Xh Ym"
- Score colors: >= 80 green, 60-79 amber, < 60 red
- Polls `GET /api/v1/brokers/status` every 60s
- When score < 60: show "Broker degraded — orders may fail" warning

**Component 5.6: PortfolioRiskPanel**
- Three sub-panels: (a) VaR gauge showing VaR 95%, VaR 99%, CVaR with threshold lines; (b) Concentration HHI bar chart by symbol; (c) Correlation heatmap (abbreviated, top 5 symbols)
- OTR gauge: circular gauge with SEBI limit line at 50, amber warning at 45, red at 50+
- Data: `GET /api/v1/risk/var`, `GET /api/v1/risk/concentration`, polling every 30s

**Component 5.7: TradeJournalRow**
- Expandable table row for a journal entry
- Collapsed: date, strategy, symbols, outcome (P&L), sentiment badge, tags
- Expanded: full notes text, linked trade list, edit/delete actions
- Sentiment badge: bullish (green arrow up), bearish (red arrow down), neutral (gray dash)
- Export action: triggers `GET /api/v1/journal/trades/export` CSV download

**Component 5.8: MlPipelineStatus**
- Compact status display (header chip in collapsed form, expandable panel in ML Dashboard)
- Shows: anomaly detector status (warmup progress % or "active"), drift monitor (PSI per feature — red if > 0.2), model server (last inference timestamp), adaptive sizer (current penalty)
- When `current_penalty < 0.5`: show "SIGNALS BLOCKED" in red — this is a critical trading-impacting state

**Component 5.9: ChatPanel**
- SSE streaming message display
- Tool call parts: show tool name, tier badge (T0=silent, T1=info, T2=confirm, T3=confirm+PIN), args summary
- T2/T3 tool calls: show a confirmation card the user must approve before execution
- T3 tool calls: show PIN input inline within the chat message
- Connection indicator: pulsing dot (connected=green, reconnecting=amber, disconnected=red)

**Component 5.10: AuditTrailTable**
- Paginated table of audit events (from `GET /api/v1/audit-log`)
- Columns: timestamp (IST), event_type, user, strategy, algo_id, order_id, details
- Filterable by: date range, event_type, user, strategy
- algo_id column: always visible, always populated (SEBI requirement — if missing, row is flagged red)
- Export: `GET /api/v1/audit-log/export` CSV

---

### 8.6 Deliverable 6: Non-Functional Requirements for Design

The design specification must address how each of these NFRs is reflected in component behavior and layout choices.

**Performance**:
- Dashboard must load all KPIs in a single `GET /api/v1/dashboard/summary` call — specify that the design must NOT trigger N separate endpoint calls for KPI widgets.
- Rate limits (from Section 4.6) must be respected: dashboard polling at 30 req/min max, candle queries at 60 req/min max. Specify polling intervals per component.
- Target: Dashboard visible and interactive within 500ms of page load (KPI skeletons shown during load).

**Responsiveness**:
- Desktop-first: minimum viewport 1280px wide. All primary trading screens (Dashboard, Order Book, Risk) must be usable at exactly 1280px without horizontal scroll.
- Tablet (768px): Order Book, Dashboard, Risk must degrade gracefully. Side panels may collapse.
- Mobile (< 768px): out of scope — trading UI requires keyboard precision.

**Accessibility**:
- Order Entry Form: full keyboard navigation (Tab order: symbol -> side -> type -> quantity -> price -> PIN -> submit). Submit via Enter key.
- Kill Switch Banner: must be announced via ARIA live region when it appears.
- Color-coded P&L: never use color alone — pair with +/- sign and directional icon.
- All data tables: sortable columns accessible via keyboard.

**Real-Time Update Behavior**:
- WebSocket updates must NOT cause layout shifts. Specify: use fixed-height table rows, numeric columns with fixed widths, smooth transition for value changes.
- Specify debounce/throttle strategy for tick updates (throttle to max 10 DOM updates/second per symbol).
- Stale data indicator: when WebSocket is disconnected, show "stale data" badge on any widget that relies on real-time updates. Reconnection attempt must be visible to user.

**Error States**:
Every component specification must include all four states:
- `loading`: skeleton / spinner
- `empty`: "No data" with context (e.g., "No orders placed today")
- `error`: error message + retry action
- `stale`: last-known data with timestamp and reconnect indicator

**Financial Display Standards**:
- All rupee amounts: use Indian numbering system (1,23,456.78 — two digit grouping after first three digits)
- Prefix with ₹ symbol
- Negative values: parentheses preferred for accounting view, minus sign for live P&L
- Paisa conversion reminder (Section 4.5) must be documented as a note in any component that receives `price_paisa` and displays a rupee amount

---

### 8.7 Deliverable 7: Gap Resolution Proposals

For each of the 6 gaps from Section 7.4, propose a concrete solution:

- **Gap 1 (Notifications)**: Specify the `NotificationCenter` component. Where does it live? What events trigger it? What is the data shape of a notification? How does it integrate with WebSocket messages?
- **Gap 2 (Kill Switch Visibility)**: `KillSwitchBanner` is already specified in 5.1. Confirm how it integrates into the layout — does it push content down or overlay? Where is the deactivate button accessible for non-admin traders (view-only version)?
- **Gap 3 (Broker Status)**: `BrokerStatusBar` is already specified in 5.5. Propose whether it lives in the global header, in the Order Book sidebar, or both. Justify.
- **Gap 4 (ML Visibility)**: `MlPipelineStatus` is already specified in 5.8. Propose how the collapsed chip variant (header) communicates the most critical state (signals blocked) without cluttering the header.
- **Gap 5 (OTR Display)**: `PortfolioRiskPanel` addresses OTR in 5.6. Propose the precise data source — which endpoint provides current OTR value? (Check Section 3 Domain 7: Risk). If no endpoint exists, flag it as `[API GAP]`.
- **Gap 6 (Onboarding)**: Specify the `OnboardingChecklist` component. What triggers it to appear? What API calls does it use to determine checklist item status? How does it guide users to the correct pages?

---

### 8.8 Final Instructions

1. Produce all 7 deliverables above in order, clearly labeled with their deliverable number.
2. Use markdown headers to separate deliverables.
3. Use ASCII box art for all wireframes. Example format acceptable:
   ```
   ┌─────────────────────────────────────────┐
   │ KillSwitchBanner                        │
   │ ● KILL SWITCH ACTIVE — Trading halted   │
   │   Activated by: admin @ 09:23:11 IST    │
   │                          [Deactivate ▶] │
   └─────────────────────────────────────────┘
   ```
4. Do NOT generate TypeScript source files, JSX, CSS, or any implementation code.
5. Do NOT propose changes to the backend API unless flagging them as `[API GAP]`.
6. The output document is a design specification. A human developer will implement from it later.

---

**STOP. Your task is complete when you have produced all 7 deliverables above. Do not generate code. Do not implement. The design specification document is the final output.**

---

*Document end. This research brief covers the complete Chetak platform context required for UI design specification generation. Total sections: 0-8.*
