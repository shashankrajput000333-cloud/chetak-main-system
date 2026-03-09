# Chetak Trading Platform -- API Contract

> **Audience**: Frontend developers, integration agents, API consumers.
> **Base URL**: `http://localhost:8000/api/v1`
> **WebSocket**: `ws://localhost:8000/ws`
> **Generated from**: Source code audit of `services/backend/src/api/v1/endpoints/` (24 modules, ~120 endpoints)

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
| `[STUB]` | Returns placeholder/hardcoded data. Not yet implemented. |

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
| Response | `{ "message": "Logged out" }` |
| Side effects | Clears `access_token` and `refresh_token` cookies |

### `GET /auth/csrf` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "csrf_token": string }` |
| Notes | Token must be sent as `X-CSRF-Token` header on all mutation requests |

### `GET /auth/me` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "username": string, "role": string, "is_admin": bool }` |

### `POST /auth/set-pin` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "pin": string }` (4-digit) |
| Response | `{ "message": "Trading PIN set" }` |
| Notes | PIN required for trading operations via `X-Trading-PIN` header |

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
| Response | `StrategyResponse` |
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
| Side effects | Publishes `config:strategy_updated` to Redis for live hot-reload |

### `DELETE /strategies/{strategy_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Response | `{ "message": "Strategy deleted" }` |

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

### `GET /strategies/types` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `string[]` -- list of registered strategy type names |

---

## 5. Trading

**Prefix**: `/trading` | **Rate limit**: 20 req/min (orders), 30 req/min (queries)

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

### `GET /trading/fills` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?order_id=uuid&symbol=NSE:RELIANCE&limit=100` |
| Response | `FillRecord[]` |

### `GET /trading/pnl` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?strategy_id=uuid&date=2026-03-06` |
| Response | `{ "daily_pnl": float, "total_pnl": float, "trades": int, "win_rate": float }` |

---

## 6. Orchestrator

**Prefix**: `/orchestrator`

### `GET /orchestrator/status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "phase": string, "engine_state": string, "oms_status": string, "uptime_seconds": float, "subscriptions": [], "conflicts": [], "total_strategies": int }` |

### `POST /orchestrator/phase/{phase}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Path | phase: `pre_market`, `market_open`, `market_close`, `eod`, `post_market`, `overnight` |
| Response | `{ "phase": string, "message": string }` |
| Side effects | Triggers lifecycle phase transition in strategy engine |

### `POST /orchestrator/start` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Response | `{ "status": "started", "message": string }` |

### `POST /orchestrator/stop` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Response | `{ "status": "stopped", "message": string }` |

### `GET /orchestrator/health` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | None (public) |
| Response | `{ "status": "healthy"|"degraded"|"unhealthy", "checks": object }` |

---

## 7. Risk Management

**Prefix**: `/risk` | **Rate limit**: 30 req/min

### `GET /risk/kill-switch/status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "active": bool, "source": string, "triggered_at": string|null, "reason": string }` |

> **Note (B3)**: Kill switch state is in-memory + Redis pub/sub. On OMS restart, state resets to inactive.

### `POST /risk/kill-switch/activate` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Body | `{ "reason": string }` |
| Response | `{ "active": true, "message": string }` |
| Side effects | Blocks all new orders, cancels open orders, publishes `killswitch:state` to Redis |

### `POST /risk/kill-switch/reset` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Response | `{ "active": false, "message": string }` |
| Side effects | Publishes `killswitch:state` reset to Redis |

### `GET /risk/metrics` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "daily_loss": float, "daily_loss_limit": float, "otr": float, "otr_limit": 50, "total_orders_today": int, "rejected_orders_today": int, "margin_used": float, "margin_available": float }` |

### `GET /risk/limits` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "max_order_value": float, "max_daily_orders": int, "max_position_size": int, "daily_loss_limit": float, "otr_limit": float }` |

### `PATCH /risk/limits` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | Partial limits object |
| Response | Updated limits object |

### `GET /risk/exposure` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "total_exposure": float, "by_symbol": object, "by_strategy": object }` |

### `POST /risk/strategies/{strategy_id}/halt` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Response | `{ "strategy_id": string, "halted": true }` |
| Side effects | Publishes to `killswitch:strategy` Redis channel |

### `POST /risk/strategies/{strategy_id}/resume` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) + `X-Trading-PIN` |
| Response | `{ "strategy_id": string, "halted": false }` |

---

## 8. Brokers

**Prefix**: `/brokers`

### `GET /brokers` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `BrokerInfo[]` |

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

### `GET /brokers/{name}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `BrokerInfo` (detailed, with extended metrics) |

### `PUT /brokers/{name}/credentials` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "api_key": string, "api_secret": string, "totp_secret"?: string }` |
| Response | `{ "message": "Credentials stored" }` |
| Notes | Runtime storage only (lost on restart). Future: persist to vault. |

### `POST /brokers/{name}/test` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Response | `{ "name": string, "connected": bool, "message": string, "latency_ms"?: float }` |

### `GET /brokers/{name}/funds` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "available_cash": float, "used_margin": float, "total_balance": float, "broker_data": object }` |

### `GET /brokers/{name}/holdings` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `HoldingItem[]` (CNC delivery holdings from broker) |

### `GET /brokers/{name}/order-book` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `BrokerOrder[]` (all orders for current trading day from broker) |

---

## 9. Intelligence Center

**Prefix**: `/intelligence`

### `GET /intelligence/leaderboard` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `StrategyLeaderboardEntry[]` |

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
| Response | `MLModelComparison[]` |
| Source | Redis DB 4 `ml:model:*:meta` |

### `GET /intelligence/autopilot-log` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?limit=50` |
| Response | `AutopilotLogEntry[]` |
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

---

## 10. Analytics

**Prefix**: `/analytics`

### `GET /analytics/performance` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?strategy_id=uuid&period=7d|30d|90d|1y` |
| Response | `{ "sharpe_ratio": float, "sortino_ratio": float, "max_drawdown": float, "win_rate": float, "profit_factor": float, "total_trades": int, "equity_curve": float[] }` |

### `GET /analytics/drawdown` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?strategy_id=uuid` |
| Response | `{ "current_drawdown": float, "max_drawdown": float, "drawdown_duration_days": int, "recovery_factor": float }` |

### `GET /analytics/correlation` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "matrix": object, "high_correlation_pairs": string[][] }` |
| Notes | Strategy-to-strategy return correlation matrix |

---

## 11. Reporting

**Prefix**: `/reports`

### `GET /reports/daily` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?date=2026-03-06` |
| Response | `DailyReport` (PnL, trades, positions, risk metrics for the day) |

### `GET /reports/monthly` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?year=2026&month=3` |
| Response | `MonthlyReport` |

### `GET /reports/strategy/{strategy_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `StrategyReport` (detailed per-strategy performance report) |

### `GET /reports/tax` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?financial_year=2025-26` |
| Response | `TaxReport` (STCG/LTCG, turnover, audit applicability for Indian tax) |

---

## 12. Market Data

**Prefix**: `/market-data`

### `GET /market-data/quote/{symbol}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Path | symbol: URL-encoded, e.g., `NSE%3ARELIANCE` |
| Response | `{ "symbol": string, "ltp": float, "open": float, "high": float, "low": float, "close": float, "volume": int, "timestamp": string }` |

### `GET /market-data/ohlcv/{symbol}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Path | symbol: URL-encoded |
| Query | `?timeframe=1m|5m|15m|1h|daily&from=2026-03-01&to=2026-03-06&limit=500` |
| Response | `OHLCVBar[]` |

```json
{
  "timestamp": "2026-03-06T10:30:00Z",
  "open": 2445.0, "high": 2468.0, "low": 2440.0, "close": 2465.0,
  "volume": 125000
}
```

### `GET /market-data/ticks/{symbol}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?limit=100` |
| Response | `TickData[]` (raw ticks from `historical_ticks` table) |

### `GET /market-data/instruments` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?exchange=NSE&segment=equity` |
| Response | `Instrument[]` |

### `GET /market-data/status` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "market_open": bool, "session": string, "next_open": string, "feed_connected": bool, "symbols_subscribed": int }` |

---

## 13. ML Dashboard

**Prefix**: `/ml`

### `GET /ml/models` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `MLModelInfo[]` |

```json
{
  "model_id": "xgboost_v3",
  "model_type": "xgboost",
  "accuracy": 0.62,
  "sharpe": 1.2,
  "last_trained": "2026-03-05T18:00:00Z",
  "features_used": 42,
  "status": "champion"
}
```

### `GET /ml/drift` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "psi_score": float, "drift_detected": bool, "features_drifted": string[], "last_checked": string }` |

### `GET /ml/predictions` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?symbol=NSE:RELIANCE&limit=50` |
| Response | `Prediction[]` |

---

## 14. Backtesting

**Prefix**: `/backtest` | **Tag**: `[PROXY]` (forwards to arena service on port 8003)

> All backtest endpoints proxy to the simulation (arena) service. Arena must be running.

### `POST /backtest/run` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "strategy_type": string, "symbols": string[], "start_date": string, "end_date": string, "parameters"?: object, "initial_capital"?: float }` |
| Response | `{ "task_id": string, "status": "queued" }` |

### `GET /backtest/status/{task_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "task_id": string, "status": "queued"|"running"|"completed"|"failed", "progress": float, "result"?: BacktestResult }` |

### `GET /backtest/results/{task_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `BacktestResult` |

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

### `GET /backtest/list` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?limit=20&offset=0` |
| Response | `BacktestSummary[]` |

### `POST /backtest/optimize` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "strategy_type": string, "symbols": string[], "start_date": string, "end_date": string, "param_grid": object }` |
| Response | `{ "task_id": string, "status": "queued" }` |

### `POST /backtest/compare` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "task_ids": string[] }` |
| Response | `ComparisonResult` (side-by-side metrics for multiple backtests) |

### `POST /backtest/portfolio` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "strategies": [{ "type": string, "symbols": string[], "weight": float }], "start_date": string, "end_date": string }` |
| Response | `{ "task_id": string }` |

### `POST /backtest/stress` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "strategy_type": string, "symbols": string[], "scenarios": string[] }` |
| Response | `{ "task_id": string }` |

### `POST /backtest/ml` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "model_type": string, "symbols": string[], "start_date": string, "end_date": string }` |
| Response | `{ "task_id": string }` |

---

## 15. Walk-Forward

**Prefix**: `/walk-forward` | **Tag**: `[PROXY]`

### `POST /walk-forward/run` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "strategy_type": string, "symbols": string[], "in_sample_days": int, "out_sample_days": int, "windows": int, "parameters"?: object }` |
| Response | `{ "task_id": string, "status": "queued" }` |

### `GET /walk-forward/status/{task_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "task_id": string, "status": string, "progress": float, "result"?: WalkForwardResult }` |

### `GET /walk-forward/results/{task_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `WalkForwardResult` (per-window metrics, overall efficiency ratio) |

---

## 16. Monte Carlo

**Prefix**: `/monte-carlo` | **Tag**: `[PROXY]`

### `POST /monte-carlo/simulate` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "returns": float[], "num_simulations": int, "num_days": int, "initial_capital"?: float, "confidence_levels"?: float[] }` |
| Response | `{ "task_id": string }` or inline `MonteCarloResult` |

```json
{
  "percentiles": { "5": -12000, "25": -3000, "50": 5000, "75": 15000, "95": 32000 },
  "probability_of_loss": 0.35,
  "expected_return": 8500,
  "max_drawdown_95": -18000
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

### `GET /paper-trading/status/{session_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "session_id": string, "status": string, "pnl": float, "trades": int, "positions": object[] }` |

### `POST /paper-trading/stop/{session_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Response | `{ "session_id": string, "status": "stopped", "final_pnl": float }` |

### `GET /paper-trading/sessions` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `PaperSession[]` |

### `GET /paper-trading/results/{session_id}` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `PaperTradingResult` (full session metrics, trades, equity curve) |

---

## 18. Advanced Orders

**Prefix**: `/advanced-orders` | **Rate limit**: 20 req/60s

> **Data Integrity (B2)**: These endpoints now inject the real `OrderRouter` from the OMS gateway when available. If the OMS gateway is not initialized (e.g., during startup), they fall back to a stub that returns simulated order IDs.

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
| Auth | Bearer JWT (admin, trader, viewer) |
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

### `POST /options/iv-surface` `[MATH]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "symbol": string, "spot": float, "chain": [{ "strike": float, "expiry_days": float, "market_price": float, "option_type": "CE"|"PE" }] }` |
| Response | `{ "surface": [{ "strike": float, "expiry_days": float, "iv": float }], "atm_iv": float, "skew": float }` |

### `GET /options/chain/{symbol}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?expiry=2026-03-27` |
| Response | `OptionChainEntry[]` |
| Notes | Fetches from broker. Only Fyers and Upstox support this (Zerodha/Shoonya return empty). |

---

## 20. Scanner

**Prefix**: `/scanner` | **Tag**: `[PROXY]`

### `POST /scanner/scan` `[PROXY]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "criteria": object, "universe"?: string[], "limit"?: int }` |
| Response | `ScanResult[]` |
| Notes | Forwards to arena service. Criteria is strategy-specific filter object. |

---

## 21. Instruments

**Prefix**: `/instruments`

### `GET /instruments/search` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?q=RELIANCE&exchange=NSE&segment=equity&limit=20` |
| Response | `Instrument[]` |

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
| limit | int | 20 | Max results |

---

## 22. Trade Journal

**Prefix**: `/journal`

### `GET /journal/entries` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?strategy_id=uuid&from=2026-03-01&to=2026-03-06&limit=100&offset=0` |
| Response | `JournalEntry[]` |

```json
{
  "id": "uuid",
  "strategy_id": "uuid",
  "symbol": "NSE:RELIANCE",
  "side": "buy",
  "entry_price": 2450.50,
  "exit_price": 2465.00,
  "quantity": 5,
  "pnl": 72.50,
  "fees": 12.30,
  "entry_time": "2026-03-06T10:30:00Z",
  "exit_time": "2026-03-06T14:15:00Z",
  "tags": ["momentum", "breakout"],
  "notes": ""
}
```

### `GET /journal/entries/{entry_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `JournalEntry` (detailed) |

### `PATCH /journal/entries/{entry_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin, trader) |
| Body | `{ "tags"?: string[], "notes"?: string }` |
| Response | `JournalEntry` |
| Notes | Only tags and notes are editable. Trade data is immutable. |

### `GET /journal/summary` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Query | `?period=7d|30d|90d` |
| Response | `{ "total_trades": int, "winning": int, "losing": int, "win_rate": float, "total_pnl": float, "avg_pnl": float, "best_trade": float, "worst_trade": float, "avg_holding_time_min": float }` |

### `GET /journal/tags` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `string[]` (all unique tags across journal entries) |

---

## 23. Audit Log

**Prefix**: `/audit-log`

### `GET /audit-log` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Query | `?action=order_placed|kill_switch_activated|strategy_updated&from=2026-03-01&to=2026-03-06&limit=100&offset=0` |
| Response | `AuditEntry[]` |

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

### `GET /audit-log/actions` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Response | `string[]` (all unique action types) |

---

## 24. AI Chat

**Prefix**: `/chat`

### `POST /chat/message` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Body | `{ "message": string, "session_id"?: string }` |
| Response | SSE stream (Server-Sent Events) |
| Content-Type | `text/event-stream` |

SSE event format:
```
data: {"type": "token", "content": "The strategy..."}
data: {"type": "token", "content": " performed well"}
data: {"type": "done", "session_id": "uuid"}
```

### `GET /chat/sessions` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `ChatSession[]` |

### `GET /chat/sessions/{session_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "session_id": string, "messages": ChatMessage[], "created_at": string }` |

### `DELETE /chat/sessions/{session_id}` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "message": "Session deleted" }` |

---

## 25. Autonomous Pipeline

**Prefix**: `/autonomous` | **Tag**: `[STUB]`

> **All 6 endpoints return hardcoded placeholder data.** The autonomous pipeline backend logic exists (Celery tasks, ML models) but these API endpoints are not yet wired to it. They serve as a contract for future frontend integration.

### `GET /autonomous/status` `[STUB]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "status": "idle", "last_run": null, "next_run": null, "pipeline_version": "0.1.0" }` |

### `GET /autonomous/config` `[STUB]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `{ "enabled": false, "risk_checks_enabled": true, "max_daily_trades": 50, "confidence_threshold": 0.6 }` |

### `PATCH /autonomous/config` `[STUB]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | Partial config object |
| Response | Updated config object (hardcoded) |

### `GET /autonomous/decisions` `[STUB]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `Decision[]` (empty array) |

### `GET /autonomous/decisions/{decision_id}` `[STUB]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT |
| Response | `Decision` (404 -- no decisions exist) |

### `POST /autonomous/override` `[STUB]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
| Body | `{ "decision_id": string, "action": "approve"|"reject" }` |
| Response | `{ "message": "Override applied" }` (hardcoded) |

---

## 26. Admin

**Prefix**: `/admin`

### `GET /admin/kill-switch` `[LIVE]`

| Field | Value |
|-------|-------|
| Auth | Bearer JWT (admin) |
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
| PnL | REST `GET /trading/pnl` | On-demand |
| Strategy metrics | REST `GET /strategies/{id}/metrics` | On-demand (from trade journal) |
| Kill switch | WebSocket `kill_switch` channel | Real-time |
| Order status | WebSocket `orders` channel | Real-time |
| Fills | WebSocket `positions` channel | Real-time |

### Known Limitations

1. **B1**: `strategy_id` on positions opened before the fix may be empty string.
2. **B2**: Advanced order IDs are real when OMS gateway is initialized; fall back to simulated IDs during startup window.
3. **B3**: Kill switch state is ephemeral -- resets on OMS restart. Frontend should poll `GET /risk/kill-switch/status` on reconnect.
4. **B4**: Strategy responses include redundant `id`/`strategy_id` and `params`/`parameters` pairs. Use canonical names.

---

*Generated from source code audit. Last updated: 2026-03-09.*
