# Chetak Trading Platform -- API Contract

> **Audience**: Frontend developers, integration agents, API consumers.
> **Base URL**: `http://localhost:8000/api/v1`
> **WebSocket**: `ws://localhost:8000/ws`
> **Verified against**: `services/backend/src/api/v1/endpoints/` (24 mounted modules, 119 endpoints)

---

## Table of Contents

1. [Getting Started](#1-getting-started)
2. [Authentication](#2-authentication)
3. [Dashboard](#3-dashboard)
4. [Strategies](#4-strategies)
5. [Trading](#5-trading)
6. [Orchestrator](#6-orchestrator)
7. [Risk Management](#7-risk-management)
8. [Brokers](#8-brokers)
9. [Intelligence Center](#9-intelligence-center)
10. [Analytics](#10-analytics)
11. [Reporting](#11-reporting)
12. [Market Data](#12-market-data)
13. [ML Dashboard](#13-ml-dashboard)
14. [Backtesting](#14-backtesting)
15. [Walk-Forward](#15-walk-forward)
16. [Monte Carlo](#16-monte-carlo)
17. [Paper Trading](#17-paper-trading)
18. [Advanced Orders](#18-advanced-orders)
19. [Options](#19-options)
20. [Scanner](#20-scanner)
21. [Instruments](#21-instruments)
22. [Trade Journal](#22-trade-journal)
23. [Audit Log](#23-audit-log)
24. [AI Chat](#24-ai-chat)
25. [Autonomous Pipeline](#25-autonomous-pipeline)
26. [Admin](#26-admin)
27. [WebSocket Protocol](#27-websocket-protocol)
28. [Enums and Constants](#28-enums-and-constants)
29. [Error Handling](#29-error-handling)
30. [Frontend Integration Notes](#30-frontend-integration-notes)

---

## 1. Getting Started

### Base Configuration

| Setting | Value |
|---------|-------|
| Base URL | `http://localhost:8000/api/v1` |
| WebSocket | `ws://localhost:8000/ws` |
| Content-Type | `application/json` |
| Auth | Bearer JWT via `Authorization` header OR `access_token` HTTP-only cookie |
| CSRF | Required for mutations; send `X-CSRF-Token` header (obtain via `GET /auth/csrf`) |
| Rate Limiting | Per-endpoint, per-IP; returns HTTP 429 when exceeded |

### Authentication Flow

```
1. POST /auth/login  -> access_token (JWT, 60min) + refresh_token (cookie, 7d)
2. All requests:     Authorization: Bearer <access_token>
3. Mutations:        X-CSRF-Token: <csrf_token>
4. Trading ops:      X-Trading-PIN: <4-digit-pin>
5. Token refresh:    POST /auth/refresh (uses refresh_token cookie)
```

### CORS

The server allows configurable origins. Default dev: `http://localhost:3000`.

### Middleware Stack

All requests pass through: `AuditMiddleware` -> `CSRFMiddleware` -> `IPWhitelistMiddleware` -> `RequestLoggingMiddleware` -> `SecurityHeadersMiddleware` -> `ServiceAuthMiddleware`.

### Reliability Tags

Each endpoint is marked with a reliability tag:

| Tag | Meaning |
|-----|---------|
| `[LIVE]` | Real data from DB/Redis/OMS. Production-ready. |
| `[PROXY]` | Forwards to arena/worker service. Requires that service to be running. |
| `[MATH]` | Pure computation (no DB persistence). Always available. |
| `[DORMANT]` | Code is wired but data source is never populated. Returns empty/404. |

---

## 2. Authentication

**Prefix**: `/auth` | **Rate limit**: 5 req/min (login), 10 req/min (others)

### `POST /auth/login` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | None (public) |
| Body | `{ "username": string, "password": string }` |
| Response | `{ "access_token": string, "token_type": "bearer", "user": { "username", "role", "is_admin" } }` |
| Side effects | Sets `refresh_token` HTTP-only cookie (7d), sets `access_token` cookie |

### `POST /auth/register` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | None (public) |
| Body | `{ "username": string, "password": string, "email"?: string }` |
| Response | `{ "id": int, "username": string, "role": string }` |
| Notes | First registered user gets `admin` role. Subsequent users get `viewer`. |

### `POST /auth/refresh` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | `refresh_token` cookie |
| Body | None |
| Response | `{ "access_token": string, "token_type": "bearer" }` |

### `POST /auth/logout` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | None |
| Response | 204 No Content |
| Side effects | Clears `access_token` and `refresh_token` cookies |

### `GET /auth/me` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "username": string, "role": string }` |

### `POST /auth/pin-verify` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "pin": string }` (4-digit) |
| Response | `{ "ok": bool }` |
| Notes | Verifies trading PIN. Used as middleware for trade-sensitive endpoints. |

### `GET /auth/csrf` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "csrf_token": string }` |
| Notes | Token must be sent as `X-CSRF-Token` header on all mutation requests |

---

## 3. Dashboard

**Prefix**: `/dashboard`

### `GET /dashboard/summary` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | See below |

```json
{
  "strategies": { "total": 0, "active": 0, "paused": 0 },
  "orders": { "total": 0, "open": 0, "filled": 0, "rejected": 0 },
  "positions": { "total": 0, "long": 0, "short": 0 },
  "kill_switch": { "active": false, "source": "", "triggered_at": null },
  "pnl": { "daily": 0.0, "total": 0.0 }
}
```

---

## 4. Strategies

**Prefix**: `/strategies` | **Rate limit**: 30 req/min

### `GET /strategies` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?enabled=true|false` (optional filter) |
| Response | `StrategyResponse[]` |

```json
{
  "strategy_id": "uuid",
  "id": "uuid",
  "name": "ema_crossover_RELIANCE",
  "type": "ema_crossover",
  "symbols": ["NSE:RELIANCE"],
  "enabled": true,
  "parameters": { "fast_period": 9, "slow_period": 21 },
  "params": { "fast_period": 9, "slow_period": 21 },
  "risk_budget": 10000.0,
  "max_position_size": 5,
  "created_at": "2026-03-06T10:00:00Z",
  "updated_at": "2026-03-06T10:00:00Z"
}
```

> **Note (B4)**: `id` aliases `strategy_id`; `params` aliases `parameters`. Use `strategy_id` and `parameters` as canonical fields.

### `POST /strategies` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "name": string, "type": string, "symbols": string[], "parameters": object, "risk_budget"?: float, "max_position_size"?: int }` |
| Response | `StrategyResponse` (201) |
| Side effects | Publishes `config:strategy_updated` to Redis |

### `GET /strategies/{strategy_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `StrategyResponse` |

### `PATCH /strategies/{strategy_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | Partial `{ "parameters"?: object, "symbols"?: string[], "enabled"?: bool, "risk_budget"?: float, "max_position_size"?: int }` |
| Response | `StrategyResponse` |
| Side effects | Creates version snapshot; publishes `config:strategy_updated` to Redis for live hot-reload |

### `GET /strategies/{strategy_id}/versions` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `StrategyVersionResponse[]` — parameter version history with timestamps |

### `DELETE /strategies/{strategy_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Response | 204 No Content |

### `POST /strategies/{strategy_id}/enable` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Response | `StrategyResponse` |
| Notes | Convenience wrapper for PATCH with `enabled: true` |

### `POST /strategies/{strategy_id}/disable` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Response | `StrategyResponse` |

### `GET /strategies/{strategy_id}/metrics` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "strategy_id": string, "total_trades": int, "winning_trades": int, "losing_trades": int, "win_rate": float, "total_pnl": float, "avg_pnl": float, "max_drawdown": float }` |
| Source | `analytics.trade_journal` table |

### `GET /strategies/{strategy_id}/regime-performance` `[DORMANT]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "strategy_id": string, "entries": [{ "regime": string, "trades": int, "win_rate": float, "total_pnl": float }] }` |
| Notes | **DORMANT**: Reads `perf:{strategy_id}:regime` from Redis DB 2. Regime performance is tracked in-memory by the strategy engine but never written to Redis. Always returns empty entries. |

---

## 5. Trading

**Prefix**: `/trading` | **Rate limit**: 30 req/min (orders), 30 req/min (queries)

### `POST /trading/orders` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` + `X-CSRF-Token` |
| Body | See below |
| Response | `{ "order_id": string, "status": "accepted"|"rejected", "message": string, "broker_order_id"?: string }` |
| Side effects | 11-guard OMS pipeline, Redis `orders:ack` pub/sub, Kafka `order-events` |

Request body:
```json
{
  "symbol": "NSE:RELIANCE",
  "side": "buy",
  "quantity": 5,
  "price": 2450.50,
  "order_type": "limit",
  "product_type": "MIS",
  "strategy_id": "uuid",
  "algo_id": "EMA_CROSS_01"
}
```

| Body Field | Type | Default | Notes |
|-----------|------|---------|-------|
| symbol | string | required | Format: `EXCHANGE:SYMBOL` |
| side | string | required | `"buy"` or `"sell"` |
| quantity | int | required | Must be > 0 |
| price | float | 0.0 | Required for limit orders |
| order_type | string | `"market"` | `"market"` or `"limit"` |
| product_type | string | `"MIS"` | `"MIS"`, `"CNC"`, or `"NRML"` |
| strategy_id | string | `""` | Links order to strategy |
| algo_id | string | `"LEGACY_MANUAL"` | SEBI-required algorithm identifier |

### `GET /trading/orders` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?status=open|filled|cancelled&symbol=NSE:RELIANCE&limit=50&offset=0` |
| Response | `OrderListItem[]` |

```json
{
  "order_id": "uuid",
  "id": "uuid",
  "symbol": "NSE:RELIANCE",
  "side": "buy",
  "quantity": 5,
  "price": 2450.50,
  "order_type": "limit",
  "product_type": "MIS",
  "status": "filled",
  "strategy_id": "uuid",
  "algo_id": "EMA_CROSS_01",
  "broker_order_id": "...",
  "fill_price": 2450.25,
  "filled_quantity": 5,
  "created_at": "2026-03-06T10:30:00Z",
  "updated_at": "2026-03-06T10:30:01Z"
}
```

> **Note**: `price` is in rupees (paisa/100 conversion applied server-side). `id` aliases `order_id`.

### `GET /trading/orders/{order_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `OrderListItem` |

### `DELETE /trading/orders/{order_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Response | `{ "order_id": string, "status": "cancelled"|"failed", "message": string }` |

### `GET /trading/positions` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `PositionItem[]` |

```json
{
  "symbol": "NSE:RELIANCE",
  "side": "buy",
  "quantity": 5,
  "avg_price": 2450.50,
  "avg_entry": 2450.50,
  "ltp": 2465.00,
  "pnl": 72.50,
  "pnl_percent": 0.59,
  "strategy_id": "uuid"
}
```

> **Data Integrity (B1)**: `strategy_id` was missing from fill records prior to the fix. Positions opened before the fix may show `strategy_id: ""`.

> **Note**: `avg_price` and `avg_entry` are in rupees (paisa/100 conversion). `ltp`, `pnl`, `pnl_percent` are nullable (null when no live price available).

### `POST /trading/positions/{symbol}/close` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "strategy_id"?: string }` |
| Response | `{ "order_id": string, "status": string, "message": string }` |
| Notes | Aggregates open fills for symbol, submits counter market order |

### `GET /trading/live-pnl` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "realized_pnl": float, "unrealized_pnl": float, "total_pnl": float, "positions_count": int, "orders_count": int, "fills_count": int }` |
| Source | Aggregated from OMS gateway in-memory state |

### `POST /trading/reconcile` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Response | `{ "status": string, "mismatches": int, "corrections": int, "details": object }` |
| Notes | Triggers OMS ↔ broker reconciliation across all connected brokers |

### `POST /trading/webhooks/{broker}/orders` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | None (broker webhook — validates internally) |
| Body | Broker-specific order update payload |
| Response | `{ "status": "accepted" }` (202 Accepted) |
| Side effects | Publishes to `orders:updates` Redis channel (same as WebSocket Tier 1) |
| Notes | Tier 2 webhook: receives broker order/fill push updates via HTTP |

### `GET /trading/orders/{order_id}/latency` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "order_id": string, "oms_received_ms": int, "broker_ack_ms": int, "fill_received_ms": int, "total_latency_ms": int }` |
| Notes | Latency breakdown waterfall for a specific order |

---

## 6. Orchestrator

**Prefix**: `/orchestrator`

### `GET /orchestrator/status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "phase": string, "engine_state": string, "oms_status": string, "uptime_seconds": float, "subscriptions": [], "conflicts": [], "total_strategies": int }` |

### `POST /orchestrator/deploy` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "strategy_id": string }` |
| Response | `{ "status": string, "strategy_id": string, "message": string }` |
| Side effects | Deploys strategy via StrategyManager, logs to audit trail, broadcasts to `strategy_status` |

### `POST /orchestrator/undeploy` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "strategy_id": string }` |
| Response | `{ "status": string, "strategy_id": string }` |

### `POST /orchestrator/pause` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "strategy_id": string }` |
| Response | `{ "status": string, "strategy_id": string }` |

### `POST /orchestrator/resume` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "strategy_id": string }` |
| Response | `{ "status": string, "strategy_id": string }` |

---

## 7. Risk Management

**Prefix**: `/risk` | **Rate limit**: 20 req/min

### `GET /risk/var` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Query | `?lookback_days=252` |
| Response | `{ "var_95": float, "var_99": float, "cvar_95": float, "cvar_99": float, "portfolio_value": float, "method": "historical" }` |

### `POST /risk/stress-test` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "scenarios"?: [{ "name": string, "description"?: string, "shocks"?: object }] }` |
| Response | `{ "results": [{ "scenario_name": string, "impact": float, "impact_pct": float, "stressed_value": float }], "portfolio_value": float }` |

### `GET /risk/concentration` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "hhi": float, "is_concentrated": bool, "entries": [{ "symbol": string, "sector": string, "weight_pct": float, "value": float }] }` |

### `GET /risk/correlations` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "pairs": [{ "symbol_a": string, "symbol_b": string, "correlation": float }], "high_correlation_count": int }` |

### `GET /risk/kill-switch/status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "is_active": bool, "state": string, "triggered_by": string, "triggered_at_ms": int, "reason": string, "history": KillSwitchEvent[] }` |

> **Note (B3)**: Kill switch state is in-memory + Redis pub/sub. On OMS restart, state resets to inactive.

### `POST /risk/kill-switch/activate` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Body | `{ "reason": string }` |
| Response | `KillSwitchStatusResponse` |
| Side effects | Blocks all new orders, cancels open orders, publishes `killswitch:state` to Redis |

### `POST /risk/kill-switch/deactivate` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Response | `KillSwitchStatusResponse` |
| Side effects | Resumes normal trading, publishes `killswitch:state` to Redis |

### `POST /risk/strategies/{strategy_id}/halt` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Body | `{ "reason"?: string }` (default: `"operator"`) |
| Response | `{ "status": "halt_requested", "strategy_id": string }` |
| Side effects | Publishes to `killswitch:strategy` Redis channel |

### `POST /risk/strategies/{strategy_id}/resume` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Response | `{ "status": "resume_requested", "strategy_id": string }` |

---

## 8. Brokers

**Prefix**: `/brokers`

### `GET /brokers` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `BrokerStatusResponse[]` |

```json
{
  "name": "fyers",
  "display_name": "Fyers",
  "connected": true,
  "active": true,
  "score": 0.95,
  "latency_ms": 45.2,
  "fill_rate": 0.98,
  "last_heartbeat": "2026-03-06T10:30:00Z"
}
```

> **Note**: `connected` = has valid token in store AND `BrokerSelector.is_available`. A broker without a token shows `connected: false` even if metrics look healthy.

### `GET /brokers/{broker_name}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `BrokerDetailResponse` (detailed scoring: latency, fill_rate, slippage, error, cost, margin, is_available) |

### `GET /brokers/{broker_name}/auth-url` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "auth_url": string, "broker": string }` |
| Notes | Returns broker-specific OAuth authorization URL. Rate limit: 10 req/60s. |

### `POST /brokers/{broker_name}/exchange-token` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "auth_code": string, "redirect_uri"?: string }` |
| Response | `{ "broker": string, "status": string, "message": string }` |
| Notes | Exchanges OAuth authorization code for access token. Rate limit: 10 req/60s. |

### `GET /brokers/{broker_name}/token-status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "broker": string, "has_token": bool, "obtained_at_ms": int, "expires_at_ms": int, "is_valid": bool }` |

### `PUT /brokers/{broker_name}/credentials` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "api_key": string, "api_secret": string, "totp_secret"?: string, "app_id"?: string, "user_id"?: string, "password"?: string }` |
| Response | `{ "broker": string, "status": string, "message": string }` |
| Notes | Runtime storage only (lost on restart). Use env vars for persistence. |

### `POST /brokers/{broker_name}/test` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Response | `{ "broker": string, "connected": bool, "message": string, "latency_ms"?: float }` |

---

## 9. Intelligence Center

**Prefix**: `/intelligence`

### `GET /intelligence/leaderboard` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `LeaderboardEntry[]` |

```json
{
  "strategy_id": "uuid",
  "name": "ema_crossover_RELIANCE",
  "type": "ema_crossover",
  "sharpe": 1.45,
  "total_pnl": 2500.0,
  "win_rate": 0.65,
  "max_drawdown": -800.0,
  "trades": 42,
  "rank": 1
}
```

### `GET /intelligence/allocation` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "allocations": AllocationEntry[], "total_capital": float, "method": "half_kelly" }` |
| Source | Redis DB 3 `autopilot:snapshot:{date}` |

### `GET /intelligence/ml-comparison` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `MlModelEntry[]` |
| Source | Redis DB 4 `ml:model:*:meta` |

### `GET /intelligence/autopilot-log` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?limit=50` |
| Response | `AutoPilotLogEntry[]` |
| Source | Redis DB 3 `autopilot:log:*` |

### `POST /intelligence/override` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "strategy_id": string, "allocation_override": float }` |
| Response | `{ "message": string, "expires_at": string }` |
| Side effects | 24h TTL override in Redis DB 3, publishes `config:strategy_updated` |

### `GET /intelligence/config` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "auto_allocate": bool, "rebalance_frequency": string, "risk_target": float }` |
| Source | Redis DB 3 `autopilot:config` |

### `PUT /intelligence/config` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `AutoPilotConfig` object |
| Response | `AutoPilotConfig` (updated) |

---

## 10. Analytics

**Prefix**: `/analytics`

### `GET /analytics/attribution` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "by_strategy": object, "by_symbol": object, "period": string }` |
| Source | `analytics.trade_journal` table |

### `GET /analytics/monthly` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "best_month": object, "worst_month": object, "entries": MonthlyEntry[] }` |

### `GET /analytics/by-strategy` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `ByStrategyEntry[]` (per-strategy Sharpe, max_drawdown_pct, PnL) |

### `GET /analytics/drawdown` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "max_drawdown_pct": float, "current_drawdown_pct": float, "points": [{ "date": string, "drawdown_pct": float }] }` |
| Source | Redis DB 2 `perf:{sid}:{YYYY-MM-DD}` snapshot keys |
| Notes | Data-dependent: returns empty until daily performance snapshots exist in Redis. |

### `GET /analytics/rolling-metrics` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "entries": [{ "date": string, "sharpe_30": float, "sharpe_60": float, "sharpe_90": float, "sortino_30": float, "calmar_30": float }] }` |
| Source | Redis DB 2 `perf:{sid}:{YYYY-MM-DD}` snapshot keys |
| Notes | Data-dependent: requires 31+ daily snapshots for meaningful rolling windows. |

### `GET /analytics/sentiment` `[DORMANT]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "market_score": float, "market_direction": string, "symbols": [{ "symbol": string, "score": float, "articles": int, "direction": string }] }` |
| Notes | **DORMANT**: Reads `sentiment:*` keys from Redis DB 3. FinBERT sentiment task exists (`services/worker/src/tasks/fundamentals_tasks.py`) but is not scheduled in Celery beat. Always returns empty. |

### `GET /analytics/attribution/brinson` `[DORMANT]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "period_days": int, "portfolio_return": float, "benchmark_return": float, "allocation_effect": float, "selection_effect": float, "sectors": [] }` |
| Notes | **DORMANT**: Brinson-Fachler decomposition engine exists but is called with empty dicts — always returns zeros. Needs portfolio weights and benchmark weights wiring. |

### `GET /analytics/fill-quality` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "entries": [{ "symbol": string, "avg_slippage_bps": float, "fill_rate": float, "avg_latency_ms": float, "total_fills": int }], "overall_slippage_bps": float, "overall_fill_rate": float }` |
| Source | OMS `FillQualityScorer` (in-memory rolling window) |

### `GET /analytics/correlation-risk` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "entries": [{ "pair": string, "correlation": float, "penalty": float }], "max_penalty": float }` |
| Source | Redis DB 2 `ml:correlation_penalties` |

### `GET /analytics/time-of-day` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "entries": [{ "hour": int, "trade_count": int, "avg_pnl": float, "total_pnl": float, "win_rate": float }] }` |
| Source | `trade_log` table |

### `GET /analytics/returns-histogram` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "bins": [{ "bin_start": float, "bin_end": float, "count": int }], "mean": float, "median": float, "skew": float, "total_trades": int }` |
| Source | `trade_log` table |

---

## 11. Reporting

**Prefix**: `/reports`

### `GET /reports/trades/export` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | CSV `StreamingResponse` (symbol, side, qty, price, charges) |
| Content-Type | `text/csv` |

### `GET /reports/pnl` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "by_symbol": object, "realized": float, "unrealized": float }` |

### `GET /reports/tax-summary` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?financial_year=2025-26` |
| Response | `{ "financial_year": string, "total_tax": float, "categories": [{ "type": string, "turnover": float, "tax_amount": float }] }` |
| Notes | STCG/LTCG breakdown for Indian tax compliance |

### `GET /reports/margin` `[DORMANT]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "peak_utilization_pct": float, "avg_utilization_pct": float, "snapshots": MarginSnapshotEntry[], "breach_count": int }` |
| Notes | **DORMANT**: `margin_snapshot` table exists but nothing writes to it. Always returns empty. Needs a periodic margin snapshot writer (e.g., Celery task calling broker `get_funds()` and inserting). |

---

## 12. Market Data

**Prefix**: `/market-data`

### `GET /market-data/candles` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?symbol=NSE:RELIANCE&start=2026-03-01&end=2026-03-06&timeframe=1m|5m|15m|1h|1d` |
| Response | `{ "symbol": string, "timeframe": string, "candles": OHLCVBar[] }` |

```json
{
  "timestamp": "2026-03-06T10:30:00Z",
  "open": 2445.0, "high": 2468.0, "low": 2440.0, "close": 2465.0,
  "volume": 125000
}
```

### `POST /market-data/download` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "symbol": string, "start_date": string, "end_date": string, "timeframe"?: string }` |
| Response | `{ "task_id": string, "status": "queued" }` |
| Notes | Enqueues Celery task for broker historical data download. Rate limit: 5 req/60s. |

### `GET /market-data/gaps` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?symbol=NSE:RELIANCE` |
| Response | `{ "symbol": string, "gaps": [{ "start": string, "end": string, "missing_candles": int }] }` |

### `GET /market-data/status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "ohlcv_1m": { "latest": string, "count": int }, "ticks": { "latest": string, "count": int } }` |

### `GET /market-data/fundamentals/{symbol}` `[DORMANT]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "symbol": string, "pe_ratio": float, "pb_ratio": float, "market_cap": float, "sector": string, "earnings_date": string, "dividend_yield": float, "high_52w": float, "low_52w": float }` |
| Notes | **DORMANT**: `fundamental_data` table exists but `scripts/ingest_fundamentals.py` is never scheduled. Always returns 404. Needs ingestion wiring (e.g., Celery task or bootstrap script). |

### `GET /market-data/bhavcopy` `[DORMANT]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?date=2026-03-17` (optional, defaults to today) |
| Response | `{ "date": string, "entries": [{ "symbol": string, "delivery_pct": float, ... }] }` |
| Notes | **DORMANT**: Reads `bhavcopy:{date}` from Redis DB 3. Bhavcopy download Celery task exists but has not confirmed the Redis key format matches. Returns empty when key absent. |

### `GET /market-data/scanner/premarket` `[DORMANT]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?date=2026-03-17` (optional, defaults to today) |
| Response | `{ "date": string, "entries": [{ "symbol": string, "change_pct": float, ... }] }` |
| Notes | **DORMANT**: Reads `scanner:premarket:{date}` from Redis DB 3. ChartinkScanner task exists but has not confirmed the Redis key format matches. Returns empty when key absent. |

---

## 13. ML Dashboard

**Prefix**: `/ml`

### `GET /ml/status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "anomaly_detector": object, "drift_monitor": object, "model_server": object, "adaptive_sizer": object }` |
| Source | Redis DB 2 `ml:pipeline:status` |

### `GET /ml/drift/{strategy_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "strategy_id": string, "psi_scores": object, "severity": string, "overall_penalty": float, "last_checked": string }` |
| Source | Redis DB 2 `ml:drift:{strategy_id}` |

### `GET /ml/inference/{strategy_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "strategy_id": string, "records": [{ "timestamp": string, "model_score": float, "anomaly_penalty": float, "drift_penalty": float, "final_confidence": float }] }` |

---

## 14. Backtesting

**Prefix**: `/backtest` | **Tag**: `[PROXY]` (forwards to arena service on port 8003)

> All backtest endpoints proxy to the simulation (arena) service. Arena must be running.

### `POST /backtest/run` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "strategy_type": string, "symbols": string[], "start_date": string, "end_date": string, "parameters"?: object, "initial_capital"?: float }` |
| Response | `BacktestResponse` |
| Notes | Timeout: 120s. Rate limit: 5 req/60s. |

```json
{
  "metrics": {
    "total_return": 0.125,
    "sharpe_ratio": 1.45,
    "max_drawdown": -0.08,
    "win_rate": 0.62,
    "profit_factor": 1.8,
    "total_trades": 156
  },
  "equity_curve": [{ "date": "2026-01-01", "equity": 100000 }],
  "trades": [{ "date": "...", "symbol": "...", "side": "buy", "price": 0, "pnl": 0 }]
}
```

### `GET /backtest/results/{backtest_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `BacktestResponse` |

### `GET /backtest/list` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `BacktestListItem[]` |

### `POST /backtest/run-vectorized` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | Same as `/run` |
| Response | `BacktestResponse` |
| Notes | Vectorized backtest engine (faster, less granularity) |

### `POST /backtest/portfolio` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "strategies": [{ "type": string, "symbols": string[], "weight": float }], "start_date": string, "end_date": string }` |
| Response | Proxied result |

### `POST /backtest/stress` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "strategy_type": string, "symbols": string[], "scenarios": string[] }` |
| Response | Proxied result |

### `POST /backtest/ml` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "model_type": string, "symbols": string[], "start_date": string, "end_date": string }` |
| Response | Proxied result |

### `POST /backtest/parity/compute` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | Parity configuration |
| Response | Proxied result |
| Notes | Computes risk-parity allocation weights |

### `GET /backtest/parity/{strategy_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | Parity results for strategy |

---

## 15. Walk-Forward

**Prefix**: `/walk-forward` | **Tag**: `[PROXY]`

### `POST /walk-forward/run` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "strategy_type": string, "symbols": string[], "in_sample_days": int, "out_sample_days": int, "windows": int, "parameters"?: object }` |
| Response | `WalkForwardResponse` |
| Notes | Enqueues Celery task `worker.run_walk_forward`. Rate limit: 3 req/60s. |

### `GET /walk-forward/{result_uid}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `WalkForwardResponse` (per-window metrics, overall efficiency ratio) |

### `GET /walk-forward` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `WalkForwardListItem[]` (list of past walk-forward runs) |

---

## 16. Monte Carlo

**Prefix**: `/monte-carlo` | **Tag**: `[PROXY]`

### `POST /monte-carlo/run` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "trade_pnls": float[], "num_simulations": int, "initial_capital": float, "ruin_threshold"?: float, "num_trades_forward"?: int }` |
| Response | `MonteCarloResponse` |
| Notes | Rate limit: 5 req/60s. |

```json
{
  "probability_of_ruin": 0.05,
  "percentiles": { "5": -12000, "25": -3000, "50": 5000, "75": 15000, "95": 32000 },
  "fan_chart": [[...]],
  "expected_return": 8500
}
```

---

## 17. Paper Trading

**Prefix**: `/paper-trading` | **Tag**: `[PROXY]`

### `POST /paper-trading/start` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "strategy_type": string, "symbols": string[], "initial_capital"?: float, "parameters"?: object }` |
| Response | `{ "session_id": string, "status": "running" }` |
| Notes | Rate limit: 5 req/60s. |

### `GET /paper-trading/{session_id}/status` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "session_id": string, "status": string, "equity": float, "pnl": float, "trades": int, "drawdown": float }` |

### `GET /paper-trading/{session_id}/portfolio` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "positions": [{ "symbol": string, "side": string, "qty": int, "avg_price": float, "unrealized_pnl": float, "realized_pnl": float }] }` |

### `POST /paper-trading/{session_id}/stop` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "session_id": string, "status": "stopped", "final_metrics": object }` |

### `GET /paper-trading/sessions` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `PaperSession[]` |

---

## 18. Advanced Orders

**Prefix**: `/advanced-orders` | **Rate limit**: 20 req/60s

> **Data Integrity (B2)**: These endpoints inject the real `OrderRouter` from the OMS gateway when available. If the OMS gateway is not initialized (e.g., during startup), they fall back to a stub that returns simulated order IDs.

### `POST /advanced-orders/bracket` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "symbol": string, "side": string, "qty": int, "entry_price": float, "stop_loss": float, "target": float }` |
| Response | `AdvancedOrderResponse` |

```json
{
  "order_id": "uuid",
  "order_type": "bracket",
  "status": "submitted",
  "legs": [
    { "leg": "entry", "order_id": "...", "price": 2450.0 },
    { "leg": "target", "order_id": "...", "price": 2480.0 },
    { "leg": "stop_loss", "order_id": "...", "price": 2430.0 }
  ],
  "message": ""
}
```

### `POST /advanced-orders/cover` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "symbol": string, "side": string, "qty": int, "price": float, "stop_loss": float }` |
| Response | `AdvancedOrderResponse` |

### `POST /advanced-orders/gtt` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "symbol": string, "side": string, "qty": int, "trigger_price": float, "limit_price"?: float }` |
| Response | `AdvancedOrderResponse` (status: `"pending_trigger"`) |
| Notes | GTT = Good Till Trigger. Order activates when trigger_price is hit. |

### `POST /advanced-orders/iceberg` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "symbol": string, "side": string, "qty": int, "price": float, "chunk_size"?: int }` |
| Response | `AdvancedOrderResponse` (legs = individual chunks) |
| Notes | Large order split into smaller visible chunks to reduce market impact |

### `POST /advanced-orders/twap` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) + `X-Trading-PIN` |
| Body | `{ "symbol": string, "side": string, "qty": int, "price": float, "duration_sec"?: int, "num_slices"?: int }` |
| Response | `AdvancedOrderResponse` (legs = time slices) |
| Notes | TWAP = Time-Weighted Average Price. Defaults: 300s duration, 10 slices. |

### `GET /advanced-orders/{order_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `AdvancedOrderResponse` |

---

## 19. Options

**Prefix**: `/options` | **Tag**: `[MATH]` (pure computation, no DB)

### `POST /options/greeks` `[MATH]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "spot": float, "strike": float, "expiry_days": float, "rate": float, "volatility": float, "option_type": "CE"|"PE" }` |
| Response | `{ "delta": float, "gamma": float, "theta": float, "vega": float, "rho": float, "price": float }` |

### `POST /options/payoff` `[MATH]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "legs": [{ "strike": float, "option_type": "CE"|"PE", "side": "buy"|"sell", "qty": int, "premium": float }], "spot_range": [float, float] }` |
| Response | `{ "payoff_curve": [{ "spot": float, "pnl": float }], "max_profit": float, "max_loss": float, "breakevens": float[] }` |

### `POST /options/strategy-builder` `[MATH]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | Strategy construction parameters |
| Response | `{ "name": string, "legs": object[], "net_premium": float }` |

### `POST /options/iv-surface` `[MATH]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "symbol": string, "spot": float, "chain": [{ "strike": float, "expiry_days": float, "market_price": float, "option_type": "CE"|"PE" }] }` |
| Response | `{ "surface": [{ "strike": float, "expiry_days": float, "iv": float }], "atm_iv": float, "skew": float }` |

---

## 20. Scanner

**Prefix**: `/scanner` | **Tag**: `[PROXY]`

### `POST /scanner/run` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "criteria": object, "universe"?: string[], "limit"?: int }` |
| Response | `ScanResponse` |
| Notes | Forwards to arena service. Criteria is strategy-specific filter object. |

---

## 21. Instruments

**Prefix**: `/instruments`

### `GET /instruments/search` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?q=RELIANCE&exchange=NSE&segment=equity&limit=20` |
| Response | `InstrumentSearchResult[]` |

```json
{
  "symbol": "NSE:RELIANCE",
  "name": "Reliance Industries Limited",
  "exchange": "NSE",
  "segment": "equity",
  "lot_size": 1,
  "tick_size": 0.05,
  "isin": "INE002A01018"
}
```

| Query Param | Type | Default | Notes |
|-------------|------|---------|-------|
| q | string | required | ILIKE search on symbol and name columns |
| exchange | string | optional | Filter by exchange (NSE, BSE) |
| segment | string | optional | Filter by segment (equity, fno) |
| limit | int | 20 | Max 50 |

---

## 22. Trade Journal

**Prefix**: `/journal`

### `GET /journal` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?strategy_id=uuid&order_id=uuid&tag=momentum&limit=100` |
| Response | `JournalEntryResponse[]` |

```json
{
  "id": "uuid",
  "title": "Breakout trade on RELIANCE",
  "body": "Entered on momentum signal...",
  "tags": ["momentum", "breakout"],
  "sentiment": "bullish",
  "strategy_id": "uuid",
  "order_id": "uuid",
  "created_at": "2026-03-06T10:30:00Z",
  "updated_at": "2026-03-06T14:15:00Z"
}
```

### `POST /journal` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "title": string, "body"?: string, "tags"?: string[], "sentiment"?: "bullish"|"bearish"|"neutral", "strategy_id"?: string, "order_id"?: string }` |
| Response | `JournalEntryResponse` (201) |

### `GET /journal/{entry_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `JournalEntryResponse` |

### `PATCH /journal/{entry_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | Partial `{ "title"?: string, "body"?: string, "tags"?: string[], "sentiment"?: string }` |
| Response | `JournalEntryResponse` |

### `DELETE /journal/{entry_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | 204 No Content |

---

## 23. Audit Log

**Prefix**: `/audit-log`

### `GET /audit-log` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Query | `?action=order_placed&username=admin&resource_type=order&search=RELIANCE&page=1&page_size=100` |
| Response | `{ "entries": AuditEntry[], "total": int, "page": int, "page_size": int }` |

```json
{
  "id": "uuid",
  "timestamp": "2026-03-06T10:30:00Z",
  "action": "order_placed",
  "user": "admin",
  "ip": "192.168.1.1",
  "details": { "order_id": "uuid", "symbol": "NSE:RELIANCE", "algo_id": "EMA_CROSS_01" },
  "source": "api"
}
```

| Query Param | Type | Default | Notes |
|-------------|------|---------|-------|
| action | string | optional | Filter by action type |
| username | string | optional | Filter by username |
| resource_type | string | optional | Filter by resource type |
| search | string | optional | Free-text search |
| page | int | 1 | Pagination page |
| page_size | int | 100 | Max 200 |

### `POST /audit-log/compliance-report` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | Report parameters |
| Response | `ComplianceReportResponse` |
| Notes | Generates SEBI compliance report from audit trail |

---

## 24. AI Chat

**Prefix**: `/chat`

### `POST /chat/message` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "message": string, "conversation_id"?: string }` |
| Response | `ChatResponse` |
| Notes | Processes user message, detects intent, executes tools (T1-T3 tiers) |

### `GET /chat/history/{conversation_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `ChatMessage[]` (conversation history) |
| Notes | In-memory per process — lost on restart |

### `POST /chat/confirm/{conversation_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "tool_id": string, "pin"?: string }` |
| Response | `{ "status": string }` |
| Notes | Confirms pending T1-T3 tool action with optional PIN |

### `POST /chat/reject/{conversation_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "tool_id": string }` |
| Response | `{ "status": string }` |

---

## 25. Autonomous Pipeline

**Prefix**: `/autonomous` | **Tag**: `[LIVE]`

> These endpoints read from Redis and the ML pipeline. Data is populated by Celery beat tasks (daily_learning, walk_forward_validator, training_pipeline).

### `GET /autonomous/training-status` `[PARTIAL]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "downloads": { "status": string, "last_run": string, "symbols_count": int }, "training": { "status": string, "last_run": string, "models_trained": int }, "walk_forward": { "status": string, "last_run": string, "folds_complete": int } }` |
| Notes | **PARTIAL**: `downloads` section reads `autonomous:download:status` from Redis DB 3 — only populated when autonomous download task runs. `features` section reads from `ml_features.models` table. Returns idle defaults when no training has run. |

### `GET /autonomous/battle-plan` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | Current allocation, regime state, and rebalance schedule |

### `GET /autonomous/report-card` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | Model accuracy, Sharpe ratios, PnL attribution per strategy |

### `GET /autonomous/learning-log` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | Recent training decisions, drift warnings, model promotions |

### `GET /autonomous/models` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | List of trained ML models with metadata |

### `GET /autonomous/data-status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | OHLCV data coverage, gap detection, pipeline health per symbol |

### `POST /autonomous/real-money/toggle` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "enabled": bool }` |
| Response | `{ "status": string, "enabled": bool }` |
| Notes | Enables/disables real money mode (default: disabled). 6 sequential safety checks run before activation. |

---

## 26. Admin

**Prefix**: `/admin`

### `GET /admin/kill-switch` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | Same as `GET /risk/kill-switch/status` |
| Notes | Convenience alias for the risk kill-switch endpoint |

---

## 27. WebSocket Protocol

**Endpoint**: `ws://localhost:8000/ws`

### Connection

```
ws://localhost:8000/ws?token=<jwt_access_token>
```

Authentication via query parameter. Connection rejected with 4001 if token is invalid/expired.

### Message Format

All server messages use `ws_envelope()` format:

```json
{
  "type": "tick|fill|order|kill_switch|heartbeat|error|subscribed",
  "data": { ... },
  "timestamp": 1709712600000
}
```

### Client Commands

#### Subscribe to symbol ticks

```json
{ "action": "subscribe", "channel": "symbol", "symbols": ["NSE:RELIANCE", "NSE:TCS"] }
```

Server responds:
```json
{ "type": "subscribed", "data": { "channel": "symbol", "symbols": ["NSE:RELIANCE", "NSE:TCS"] }, "timestamp": ... }
```

Then streams tick updates:
```json
{ "type": "tick", "data": { "symbol": "NSE:RELIANCE", "price": 2465.50, "volume": 100, "timestamp": 1709712600000 }, "timestamp": ... }
```

#### Subscribe to positions/fills

```json
{ "action": "subscribe", "channel": "positions" }
```

Streams fill events:
```json
{ "type": "fill", "data": { "order_id": "uuid", "symbol": "NSE:RELIANCE", "side": "buy", "quantity": 5, "fill_price": "2450.25", "fees": "12.30" }, "timestamp": ... }
```

#### Subscribe to orders

```json
{ "action": "subscribe", "channel": "orders" }
```

Streams order state changes:
```json
{ "type": "order", "data": { "order_id": "uuid", "status": "filled", "symbol": "NSE:RELIANCE" }, "timestamp": ... }
```

#### Subscribe to kill switch

```json
{ "action": "subscribe", "channel": "kill_switch" }
```

### Ping/Pong

Server sends `ping` every 30 seconds. Client must respond with:
```json
{ "action": "pong" }
```

Connection closed after 60 seconds without pong response.

### Error Messages

```json
{ "type": "error", "data": { "message": "Invalid channel", "code": "INVALID_CHANNEL" }, "timestamp": ... }
```

---

## 28. Enums and Constants

### OrderSide

| Value | String |
|-------|--------|
| `BUY` | `"buy"` |
| `SELL` | `"sell"` |

### OrderType

| Value | String |
|-------|--------|
| `MARKET` | `"market"` |
| `LIMIT` | `"limit"` |
| `SL` | `"sl"` |
| `SL_MARKET` | `"sl_market"` |

### ProductType

| Value | String |
|-------|--------|
| `MIS` | `"MIS"` |
| `CNC` | `"CNC"` |
| `NRML` | `"NRML"` |

### OrderStatus

| Value | String | Description |
|-------|--------|-------------|
| `NEW` | `"new"` | Order created, not yet submitted to broker |
| `SUBMITTED` | `"submitted"` | Sent to broker, awaiting ack |
| `PARTIAL` | `"partial"` | Partially filled |
| `FILLED` | `"filled"` | Fully filled |
| `CANCELLED` | `"cancelled"` | Cancelled by user or system |
| `REJECTED` | `"rejected"` | Rejected by OMS guards or broker |

### SignalType

| Value | String |
|-------|--------|
| `ENTRY_LONG` | `"entry_long"` |
| `ENTRY_SHORT` | `"entry_short"` |
| `EXIT_LONG` | `"exit_long"` |
| `EXIT_SHORT` | `"exit_short"` |
| `SCALE_IN` | `"scale_in"` |
| `SCALE_OUT` | `"scale_out"` |

### Strategy Types (registered)

`ema_crossover`, `macd_divergence`, `rsi_reversal`, `bollinger_squeeze`, `atr_breakout`, `obv_trend`, `cci_reversal`, `momentum_surge`, `volatility_contraction`, `gap_reversal`, `pattern_breakout`, `opening_range_breakout`, `volume_breakout`, `gap_and_go`, `pivot_bounce`, `mtf_confluence`, `obv_divergence`, `chartink_momentum`, `pair_trading`

### Lifecycle Phases

`pre_market` -> `market_open` -> `market_close` -> `eod` -> `post_market` -> `overnight`

---

## 29. Error Handling

### HTTP Error Response Format

```json
{
  "detail": "Human-readable error message"
}
```

For validation errors (422):
```json
{
  "detail": [
    {
      "loc": ["body", "quantity"],
      "msg": "ensure this value is greater than 0",
      "type": "value_error"
    }
  ]
}
```

### Error Codes

| HTTP Code | Meaning | Common Causes |
|-----------|---------|---------------|
| 400 | Bad Request | Invalid parameters, malformed JSON |
| 401 | Unauthorized | Missing/expired JWT, invalid credentials |
| 403 | Forbidden | Insufficient role (e.g., viewer trying to trade), invalid CSRF, wrong trading PIN |
| 404 | Not Found | Order/strategy/session not found |
| 409 | Conflict | Duplicate order (idempotency), strategy name already exists |
| 422 | Validation Error | Pydantic validation failed (see detail array) |
| 429 | Rate Limited | Too many requests. Retry after `Retry-After` header seconds. |
| 500 | Server Error | Internal error. Check server logs. |
| 502 | Bad Gateway | Arena/worker service unreachable (proxy endpoints) |
| 503 | Service Unavailable | Kill switch active, OMS not ready |

### OMS Rejection Reasons

When `POST /trading/orders` returns `status: "rejected"`, the `message` field contains the guard that rejected:

| Message Pattern | Guard | Meaning |
|----------------|-------|---------|
| `"Kill switch active"` | KillSwitch | Global halt is active |
| `"Invalid algo_id"` | AlgoRegistry | algo_id not in SEBI registry |
| `"Duplicate order"` | Idempotency | Same idempotency_key within 1s |
| `"Daily order limit"` | RiskLayer3 | Exceeded daily order count |
| `"Max order value"` | RiskLayer3 | Single order value exceeds limit |
| `"Duplicate order detected"` | DuplicateCheck | Same symbol+side+qty within window |
| `"Invalid lot size"` | LotSizeCheck | Quantity not a multiple of lot size |
| `"Circuit limit breach"` | CircuitLimit | Price outside circuit limits |
| `"Position concentration"` | RiskPipeline | Would exceed position concentration limit |
| `"Quantity must be > 0"` | QuantityCheck | Zero or negative quantity |
| `"Wash trade detected"` | WashTrade | Opposite-side order on same symbol within window |
| `"Broker rate limit"` | BrokerRateLimit | Broker API rate limit exceeded |
| `"Daily loss limit"` | DailyLossGuard | Confirmed daily loss exceeds limit |
| `"Insufficient margin"` | MarginSimulator | Not enough funds for the trade |

---

## 30. Frontend Integration Notes

### Price Handling

- **API returns rupees**, not paisa. Server-side conversion: `price_paisa / 100`.
- Display prices with 2 decimal places for equity, 2 for options.
- PnL values are in rupees. Negative = loss.

### Timestamps

- All timestamps are ISO 8601 UTC strings (`2026-03-06T10:30:00Z`).
- For Indian market display, convert to IST (UTC+5:30).
- WebSocket timestamps are epoch milliseconds (integer).

### Authentication

1. Call `POST /auth/login` with credentials.
2. Store `access_token` from response (valid 60 minutes).
3. Include `Authorization: Bearer <token>` on all requests.
4. For mutations (POST/PATCH/DELETE): call `GET /auth/csrf` first, send token as `X-CSRF-Token`.
5. For trading operations: send `X-Trading-PIN: <4-digit-pin>`.
6. Refresh before expiry: `POST /auth/refresh` (uses cookie automatically).

### Role-Based Access

| Role | Can View | Can Trade | Can Admin |
|------|----------|-----------|-----------|
| `viewer` | All data, orders, positions | No | No |
| `trader` | All data | Place/cancel orders | No |
| `admin` | All data | Place/cancel orders | Strategies, kill switch, risk limits, brokers |

### WebSocket Best Practices

- Connect once, subscribe to multiple channels.
- Reconnect with exponential backoff on disconnect.
- Always respond to ping with pong within 60s.
- Subscribe to `kill_switch` channel to show global alerts.
- Subscribe to `orders` channel for real-time order status updates.

### Canonical Field Names

Use these field names when multiple aliases exist:

| Canonical | Alias (also returned) | Where |
|-----------|----------------------|-------|
| `strategy_id` | `id` | Strategy responses |
| `parameters` | `params` | Strategy responses |
| `order_id` | `id` | Order responses |
| `avg_price` | `avg_entry` | Position responses |

### Data Freshness

| Data Type | Source | Freshness |
|-----------|--------|-----------|
| Tick prices | WebSocket `symbol` channel | Real-time (~50ms latency) |
| Positions | REST `GET /trading/positions` | On-demand (reflects latest fills) |
| Live PnL | REST `GET /trading/live-pnl` | On-demand (from OMS gateway) |
| Strategy metrics | REST `GET /strategies/{id}/metrics` | On-demand (from trade journal) |
| Kill switch | WebSocket `kill_switch` channel | Real-time |
| Order status | WebSocket `orders` channel | Real-time |
| Fills | WebSocket `positions` channel | Real-time |
| ML status | REST `GET /ml/status` | Cached in Redis (refreshed per tick cycle) |

### Known Limitations

1. **B1**: `strategy_id` on positions opened before the fix may be empty string.
2. **B2**: Advanced order IDs are real when OMS gateway is initialized; fall back to simulated IDs during startup window.
3. **B3**: Kill switch state is ephemeral -- resets on OMS restart. Frontend should poll `GET /risk/kill-switch/status` on reconnect.
4. **B4**: Strategy responses include redundant `id`/`strategy_id` and `params`/`parameters` pairs. Use canonical names.

### Unmounted Endpoint Modules

The following endpoint files exist but are NOT registered in `router.py` and are therefore unreachable:

| File | Routes | Status |
|------|--------|--------|
| `algo_management.py` | POST/PUT/GET for algo registry | Dead code — not mounted |
| `queries.py` | GET positions, open orders, daily PnL | Dead code — not mounted |

---

*Verified against source code. Last updated: 2026-03-10.*
