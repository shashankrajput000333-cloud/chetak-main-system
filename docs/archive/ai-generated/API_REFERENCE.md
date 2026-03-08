> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Chetak API Reference

Complete reference for all REST, WebSocket, and gRPC endpoints.

**Base URLs:**
- Backend REST API: `http://localhost:8000/api/v1`
- Backend WebSocket: `ws://localhost:8000/ws`
- Simulation REST API: `http://localhost:8200/api/v1`
- Feed Processor gRPC: `localhost:50051`
- Strategy Engine gRPC: `localhost:50052`
- Frontend Dev: `http://localhost:5173`

---

## Table of Contents

1. [Authentication](#1-authentication)
2. [Trading / Orders](#2-trading--orders)
3. [Strategies](#3-strategies)
4. [Orchestrator](#4-orchestrator)
5. [Brokers](#5-brokers)
6. [Simulation -- Backtesting](#6-simulation--backtesting)
7. [Simulation -- Paper Trading](#7-simulation--paper-trading)
8. [Simulation -- Scanner](#8-simulation--scanner)
9. [WebSocket Protocol](#9-websocket-protocol)
10. [gRPC Services](#10-grpc-services)
11. [Health & Readiness](#11-health--readiness)

---

## 1. Authentication

All authenticated endpoints require `Authorization: Bearer <token>` header.

### POST `/api/v1/auth/login`

Login with username and password.

**Request Body:**
```json
{
  "username": "string",
  "password": "string"
}
```

**Response (200):** `TokenResponse`
```json
{
  "access_token": "string",
  "refresh_token": "string",
  "token_type": "bearer"
}
```

### POST `/api/v1/auth/register`

Register a new user account.

**Request Body:**
```json
{
  "username": "string",
  "password": "string",
  "email": "string"
}
```

**Response (201):** User created.

### POST `/api/v1/auth/refresh`

Refresh an expired access token.

**Request Body:**
```json
{
  "refresh_token": "string"
}
```

**Response (200):** `RefreshResponse`
```json
{
  "access_token": "string"
}
```

### POST `/api/v1/auth/logout`

Invalidate the current session.

**Response (204):** No content.

### GET `/api/v1/auth/me`

Get current authenticated user info.

**Response (200):**
```json
{
  "username": "string",
  "role": "string"
}
```

### POST `/api/v1/auth/pin-verify`

Verify trading PIN for sensitive operations.

**Request Body:**
```json
{
  "pin": "string"
}
```

**Response (200):**
```json
{
  "valid": true
}
```

### GET `/api/v1/auth/csrf`

Issue a CSRF token for state-changing requests.

**Response (200):** `CsrfTokenResponse`
```json
{
  "csrf_token": "string"
}
```

---

## 2. Trading / Orders

**Requires roles:** `admin`, `trader` (unless noted).

### POST `/api/v1/trading/orders`

Place a new order.

> **QCLAW v2.0**: Orders are now published as `OrderPlacedEvent` to Kafka via `EventPublisher`. All orders **must** include `algo_id` for SEBI compliance. Position updates come from CQRS projections (Redis DB 5), not direct DB queries.

**Request Body:** `OrderCreate`
```json
{
  "symbol": "RELIANCE",
  "side": "BUY",
  "quantity": 10,
  "order_type": "LIMIT",
  "price": 2500.0,
  "algo_id": "ALGO-001",
  "strategy_id": "optional-uuid",
  "pin": "1234"
}
```

**Response (200):** `OrderResponse`
```json
{
  "order_id": "uuid",
  "symbol": "RELIANCE",
  "side": "BUY",
  "quantity": 10,
  "algo_id": "ALGO-001",
  "status": "accepted",
  "created_at": "2025-02-14T10:00:00Z"
}
```

### GET `/api/v1/trading/orders`

List all orders. Roles: `admin`, `trader`, `viewer`.

**Response (200):** `OrderResponse[]`

### GET `/api/v1/trading/orders/{order_id}`

Get a specific order. Roles: `admin`, `trader`, `viewer`.

**Response (200):** `OrderResponse`

### DELETE `/api/v1/trading/orders/{order_id}`

Cancel an order.

**Request Body:**
```json
{
  "pin": "1234"
}
```

**Response (200):** `OrderResponse` with status `cancelled`.

### GET `/api/v1/trading/positions`

List open positions. Roles: `admin`, `trader`, `viewer`.

**Response (200):**
```json
[
  {
    "symbol": "RELIANCE",
    "quantity": 10,
    "avg_price": 2490.50,
    "pnl": 95.00
  }
]
```

---

## 3. Strategies

### GET `/api/v1/strategies/`

List all strategies. Roles: `admin`, `trader`, `viewer`.

**Response (200):** `StrategyResponse[]`
```json
[
  {
    "id": "uuid",
    "name": "ema_crossover",
    "strategy_type": "ema_crossover",
    "status": "active",
    "symbols": ["RELIANCE", "TCS"],
    "params": {},
    "created_at": "2025-02-14T10:00:00Z"
  }
]
```

### POST `/api/v1/strategies/`

Create a new strategy. Roles: `admin`, `trader`.

**Request Body:** `StrategyCreate`
```json
{
  "name": "My EMA Strategy",
  "strategy_type": "ema_crossover",
  "symbols": ["RELIANCE"],
  "params": {"fast_period": 9, "slow_period": 21}
}
```

**Response (201):** `StrategyResponse`

### GET `/api/v1/strategies/{strategy_id}`

Get strategy details. Roles: `admin`, `trader`, `viewer`.

**Response (200):** `StrategyResponse`

### PATCH `/api/v1/strategies/{strategy_id}`

Update strategy parameters. Roles: `admin`, `trader`.

**Request Body:**
```json
{
  "params": {"fast_period": 12}
}
```

**Response (200):** `StrategyResponse`

### DELETE `/api/v1/strategies/{strategy_id}`

Delete a strategy. Roles: `admin`, `trader`.

**Response (204):** No content.

---

## 4. Orchestrator

### POST `/api/v1/orchestrator/deploy`

Deploy a strategy to the engine. Roles: `admin`, `trader`.

**Request Body:** `DeployRequest`
```json
{
  "strategy_id": "uuid",
  "broker": "fyers",
  "capital": 100000,
  "pin": "1234"
}
```

**Response (200):** `DeployResponse`
```json
{
  "session_id": "uuid",
  "status": "deployed",
  "message": "Strategy deployed successfully"
}
```

### POST `/api/v1/orchestrator/undeploy`

Undeploy a running strategy. Roles: `admin`, `trader`.

**Request Body:**
```json
{
  "strategy_id": "uuid",
  "pin": "1234"
}
```

**Response (200):** Undeploy confirmation.

### POST `/api/v1/orchestrator/pause`

Pause a running strategy.

**Request Body:**
```json
{
  "strategy_id": "uuid"
}
```

**Response (200):** Pause confirmation.

### POST `/api/v1/orchestrator/resume`

Resume a paused strategy.

**Request Body:**
```json
{
  "strategy_id": "uuid"
}
```

**Response (200):** Resume confirmation.

### GET `/api/v1/orchestrator/status`

Get orchestrator status (all sessions). Roles: `admin`, `trader`, `viewer`.

**Response (200):**
```json
{
  "active_sessions": [],
  "total_deployed": 0,
  "uptime_seconds": 3600
}
```

---

## 5. Brokers

### GET `/api/v1/brokers/`

List all configured brokers and their connection status.

**Response (200):** `BrokerStatusResponse[]`
```json
[
  {
    "name": "fyers",
    "connected": true,
    "symbols_subscribed": 42,
    "ticks_per_second": 150
  }
]
```

### GET `/api/v1/brokers/{broker_name}`

Get details for a specific broker.

**Response (200):** `BrokerStatusResponse`

---

## 6. Simulation -- Backtesting

Base path: `/api/v1/backtest`

### POST `/api/v1/backtest/run`

Run a backtest.

**Request Body:** `BacktestRequest`
```json
{
  "strategy_type": "ema_crossover",
  "symbols": ["RELIANCE"],
  "start_date": "2024-01-01",
  "end_date": "2024-12-31",
  "capital": 100000,
  "params": {"fast_period": 9, "slow_period": 21}
}
```

**Response (200):** `BacktestResponse`
```json
{
  "backtest_id": "uuid",
  "status": "completed",
  "metrics": {
    "total_return_pct": 12.5,
    "sharpe_ratio": 1.8,
    "max_drawdown_pct": -5.2,
    "win_rate": 0.62,
    "total_trades": 48
  },
  "equity_curve": []
}
```

### GET `/api/v1/backtest/results/{backtest_id}`

Get backtest results.

**Response (200):** `BacktestResponse`

### GET `/api/v1/backtest/list`

List all backtests.

**Response (200):** `BacktestResponse[]`

---

## 7. Simulation -- Paper Trading

Base path: `/api/v1/paper`

### POST `/api/v1/paper/start`

Start a paper trading session.

**Request Body:** `PaperSessionRequest`
```json
{
  "strategy_type": "ema_crossover",
  "symbols": ["RELIANCE"],
  "capital": 100000
}
```

**Response (200):** Session started.

### POST `/api/v1/paper/stop/{session_id}`

Stop a paper trading session.

**Response (200):** Session stopped.

### GET `/api/v1/paper/status/{session_id}`

Get paper trading session status.

**Response (200):** Session status with P&L.

### GET `/api/v1/paper/positions/{session_id}`

Get paper trading positions.

**Response (200):** Position list.

---

## 8. Simulation -- Scanner

Base path: `/api/v1/scanner`

### POST `/api/v1/scanner/run`

Run a stock scan.

**Request Body:** `ScanRequest`
```json
{
  "universe": "nifty_500",
  "conditions": [
    {"indicator": "rsi_14", "operator": "<", "value": 30}
  ]
}
```

**Response (200):** Scan results.

### GET `/api/v1/scanner/universes`

List available stock universes.

**Response (200):**
```json
["nifty_50", "nifty_100", "nifty_200", "nifty_500"]
```

---

## 9. WebSocket Protocol

**Endpoint:** `ws://localhost:8000/ws`

### Connection

Send authentication as first message:
```json
{
  "type": "auth",
  "token": "<jwt_access_token>",
  "protocol_version": "1.1"
}
```

**Response:**
```json
{
  "type": "auth_ok",
  "session_id": "uuid"
}
```

### Subscribe to Market Data

```json
{
  "type": "subscribe",
  "symbols": ["RELIANCE", "TCS"]
}
```

### Tick Data (Server -> Client)

```json
{
  "type": "tick",
  "symbol": "RELIANCE",
  "ltp": 2500.50,
  "volume": 12345,
  "timestamp": 1707900000000
}
```

### Order Updates (Server -> Client)

```json
{
  "type": "order_update",
  "order_id": "uuid",
  "status": "filled",
  "filled_qty": 10,
  "avg_price": 2500.25
}
```

### Strategy Signals (Server -> Client)

```json
{
  "type": "signal",
  "strategy_id": "uuid",
  "symbol": "RELIANCE",
  "signal_type": "BUY",
  "confidence": 0.85,
  "timestamp": 1707900000000
}
```

### Notifications (Server -> Client)

```json
{
  "type": "notification",
  "severity": "info",
  "message": "Strategy deployed successfully",
  "timestamp": 1707900000000
}
```

---

## 10. gRPC Services

### TickService (Feed Processor -> Strategy Engine)

**Package:** `marketdata.v1`
**Port:** `50051`

```protobuf
service TickService {
  rpc StreamTicks(StreamTicksRequest) returns (stream Tick);
  rpc Subscribe(SubscribeRequest) returns (SubscribeResponse);
  rpc GetHealth(google.protobuf.Empty) returns (HealthResponse);
}
```

**Messages:**

| Message             | Fields                                                          |
| ------------------- | --------------------------------------------------------------- |
| `Tick`              | symbol_hash, symbol, ltp, bid, ask, volume, exchange_ts, sequence |
| `StreamTicksRequest`| symbols[]                                                       |
| `SubscribeRequest`  | symbols[], session_id                                           |
| `SubscribeResponse` | success, message                                                |
| `HealthResponse`    | status, active_symbols, ticks_per_second                        |

### OrchestratorService (Backend <-> Strategy Engine)

**Package:** `orchestrator.v1`
**Port:** `50052`

```protobuf
service OrchestratorService {
  rpc StartStrategy(StartStrategyRequest) returns (StrategyResponse);
  rpc StopStrategy(StopStrategyRequest) returns (StrategyResponse);
  rpc ListStrategies(ListStrategiesRequest) returns (ListStrategiesResponse);
}
```

**Messages:**

| Message                 | Fields                                     |
| ----------------------- | ------------------------------------------ |
| `Strategy`              | id, name, status, symbols[], broker, created_at |
| `StartStrategyRequest`  | strategy_id, parameters{}                  |
| `StopStrategyRequest`   | strategy_id, reason                        |
| `StrategyResponse`      | success, message, strategy                 |
| `ListStrategiesRequest` | status_filter                              |
| `ListStrategiesResponse`| strategies[]                               |

---

## 11. Health & Readiness

All pods expose health and readiness endpoints:

| Endpoint  | Method | Description                   |
| --------- | ------ | ----------------------------- |
| `/health` | GET    | Liveness probe (always alive) |
| `/ready`  | GET    | Readiness (DB + Redis ok)     |

**Response:**
```json
{
  "status": "alive",
  "service": "backend",
  "pod": 5
}
```

---

## Error Responses

All endpoints return errors in this format:

```json
{
  "detail": "Error description",
  "status_code": 400
}
```

Common status codes:

| Code | Meaning              |
| ---- | -------------------- |
| 400  | Bad request          |
| 401  | Unauthorized         |
| 403  | Forbidden (role)     |
| 404  | Not found            |
| 422  | Validation error     |
| 429  | Rate limited         |
| 500  | Internal error       |

---

## Authentication Flow

```
1. POST /auth/login        -> access_token + refresh_token
2. Use access_token in Authorization header for all requests
3. When access_token expires -> POST /auth/refresh with refresh_token
4. On logout -> POST /auth/logout to invalidate session
5. For sensitive ops (orders, deploy) -> POST /auth/pin-verify first
```
