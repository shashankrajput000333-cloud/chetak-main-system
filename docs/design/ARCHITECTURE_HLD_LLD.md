# Chetak Trading Platform — Architecture (HLD + LLD)

> **Version:** 5.0 (QCLAW) | **Date:** 2026-02-16 | **Scope:** Frontend → Backend → Persistence (all layers, including Options, Risk, Analytics, Monte Carlo, Walk-Forward, Reporting, Audit, Advanced Orders, DI Layer, Application Cache, Connection Pool Tuning, Testing Infrastructure, ML Training Pipeline, ChartInk Scanner, gRPC Feed Adapter, Indian Market Calendar, Position Sizing, IV Surface)

> [!IMPORTANT]
> **Current Architecture (Feb 2026)**: Backend LLD (Section 3) uses direct DB writes + Redis pub/sub for order flow.
> - **Write Path**: Strategy Engine → Redis pub/sub (`orders:new`) → `LocalOMSGateway` → TimescaleDB.
> - **Read Path**: Direct DB queries + Redis snapshots (from `PositionReporter`).
> - **SEBI Compliance**: `algo_id` mandatory on all `OrderRequest`. OTR monitoring via `worker-compliance`.
> - **Packages Built (Not Yet Integrated)**: `chetak-events` (event definitions + publisher), `chetak-projections` (read model logic). These will enable Event Sourcing + CQRS when wired into the live path.
> - **Workers**: `worker-projection`, `worker-compliance` in Pod 7.

---

## Table of Contents

1. [High-Level Design (HLD)](#1-high-level-design)
   - 1.1 System Overview
   - 1.2 10-Pod Topology
   - 1.3 Data Flow Diagram
   - 1.4 Network & Port Map
   - 1.5 Technology Stack
2. [Frontend Low-Level Design (LLD)](#2-frontend-lld)
   - 2.1 Layer Architecture
   - 2.2 Entry Point & Routing
   - 2.3 API Layer (REST + WebSocket)
   - 2.4 State Management (Zustand + React Query)
   - 2.5 Component Hierarchy
   - 2.6 Design System
   - 2.7 Real-Time Data Flow
3. [Backend Low-Level Design (LLD)](#3-backend-lld)
   - 3.1 FastAPI Application (Pod 5)
   - 3.2 Authentication & Security
   - 3.3 API Route Map
   - 3.4 Order Management System (OMS)
   - 3.5 Orchestrator
4. [Strategy Engine (Pod 6)](#4-strategy-engine)
   - 4.1 Tick Evaluation Pipeline
   - 4.2 Risk Management (3 Layers)
   - 4.3 ML Inference
5. [Feed Processor (Pod 4)](#5-feed-processor)
   - 5.1 Tiered Tick Distribution
   - 5.2 Broker Adapters
6. [Worker & Simulation (Pods 7-8)](#6-worker--simulation)
7. [Persistence Layer (LLD)](#7-persistence-layer)
   - 7.1 TimescaleDB Schema
   - 7.2 Redis Multi-DB Architecture
   - 7.3 Kafka Topics & Retention
8. [Message Contracts](#8-message-contracts)
   - 8.1 gRPC Protobuf
   - 8.2 Redis Channels
   - 8.3 Kafka Message Formats
9. [Observability Stack](#9-observability-stack)
10. [Configuration & Secrets](#10-configuration--secrets)

---

### Module-Level Architecture Documents

For detailed technical specs (Component LLD, DDL, Error Handling Matrix, Concurrency Model, Security, Latency Budgets) see the per-module docs:

| Module | Document | Key Technical Sections |
|--------|----------|----------------------|
| Backend / OMS | [OMS_ARCHITECTURE.md](OMS_ARCHITECTURE.md) | Sections 23-27: DDL, Error Matrix, Concurrency, Security, Latency Budget |
| Strategy Engine | [STRATEGY_ENGINE_ARCHITECTURE.md](STRATEGY_ENGINE_ARCHITECTURE.md) | Sections 27-29: Concurrency, Security, DDL |
| Strategy Orchestrator | [STRATEGY_ORCHESTRATOR_ARCHITECTURE.md](STRATEGY_ORCHESTRATOR_ARCHITECTURE.md) | Sections 19-22: Error Matrix, Concurrency, Sequence Diagrams, DDL |
| Market Data Feed | [MARKET_DATA_FEED_ARCHITECTURE.md](MARKET_DATA_FEED_ARCHITECTURE.md) | Sections 21-23: Error Matrix, Concurrency, Latency Budget |
| Worker / Celery | [WORKER_ARCHITECTURE.md](WORKER_ARCHITECTURE.md) | Sections 18-24: Component LLD, DDL, Error Matrix, Concurrency, Security, Sequence Diagrams |
| ML Pipeline | [ML_MODULE_ARCHITECTURE.md](ML_MODULE_ARCHITECTURE.md) | Full gold-standard spec (v1.3) |
| Frontend | [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md) | Appendix F-G: Concurrency Model, Error Handling Matrix |
| ML Research / Vision | [AI_ML_ARCHITECTURE.md](AI_ML_ARCHITECTURE.md) | Research roadmap, references ML_MODULE for implementation |

---

## 1. High-Level Design

### 1.1 System Overview

Chetak is a **10-pod microservice platform** for algorithmic trading on Indian equity markets (NSE/BSE). It ingests real-time ticks from 4 brokers, evaluates strategies with sub-millisecond latency, manages orders through a 3-layer risk system, and provides a React dashboard for monitoring and control.

```
┌─────────────────────────────────────────────────────────────────┐
│                        USER (Browser)                           │
│                     React 18 + Vite SPA                         │
│              http://localhost:5173  (dev)  / :3000 (prod)       │
└──────────────────┬──────────────────┬───────────────────────────┘
                   │ REST /api/v1/*   │ WebSocket /ws
                   ▼                  ▼
┌──────────────────────────────────────────────────────────────┐
│                Pod 5 — Backend API (FastAPI)                  │
│         :8000 │ Auth, Trading, Strategies, Orchestrator       │
│               │ OMS Gateway, Risk Layer 3                     │
└───────┬───────┴───────┬──────────┬──────────┬───────────────┘
        │               │          │          │
   ┌────▼────┐   ┌──────▼───┐  ┌──▼──┐  ┌───▼────────┐
   │ Pod 1   │   │ Pod 2    │  │Pod 3│  │ Pod 6      │
   │TimescaleDB│  │ Redis    │  │Kafka│  │Strat Engine│
   │  :5432  │   │  :6379   │  │:9092│  │  :8002     │
   └─────────┘   └──────────┘  └─────┘  └──────┬─────┘
                                           gRPC │ :50051
                                         ┌──────▼──────┐
                                         │ Pod 4       │
                                         │Feed Processor│
                                         │ :8001 :50051│
                                         └──────┬──────┘
                                                │ WebSocket
                                     ┌──────────┼──────────┐
                                     │          │          │
                                  Fyers    Zerodha    Upstox  Shoonya
                                (Broker APIs — External)
```

### 1.2 10-Pod Topology

| Pod | Service | Port(s) | Role | Scaling |
|-----|---------|---------|------|---------|
| 1 | TimescaleDB | 5432 | Relational + time-series DB | Vertical |
| 2 | Redis 7.2 | 6379 | Cache, sessions, pub/sub, order channels | Vertical |
| 3 | Kafka (KRaft) | 9092 | Durable event bus | Horizontal (partitions) |
| 4 | Feed Processor | 8001, 50051 | Tick ingestion, normalization, distribution | Single (broker affinity) |
| 5 | Backend API | 8000 | REST API, OMS, Orchestrator | Horizontal (stateless) |
| 6 | Strategy Engine | 8002 | Strategy evaluation, risk, ML inference | Vertical (latency-critical) |
| 7 | Worker (Celery) | 9100 | Async tasks, ML training, data aggregation | Horizontal (workers) |
| 8 | Simulation | 8003 | Backtesting, paper trading, scanner | Horizontal (stateless) |
| 9 | Frontend | 3000/5173 | React SPA | Static (CDN-ready) |
| 10 | Monitoring | 9090,3001,3100,9094 | Prometheus, Grafana, Loki, AlertManager | Vertical |

### 1.3 Data Flow Diagram

```
                    REAL-TIME DATA FLOWS
═══════════════════════════════════════════════════════

Broker WSS ──► Pod 4 (Feed) ──┬──► gRPC Stream ──► Pod 6 (Engine)
                               │      <200 μs           │
                               ├──► Redis Streams        │ Signal
                               │      <500 μs            ▼
                               └──► Kafka Topic    Redis orders:new
                                     <10 ms              │
                                                         ▼
                                                  Pod 5 (OMS)
                                                    │
                                              Risk Layer 3
                                                    │
                                              Order Router
                                                    │
                                              Broker API
                                                    │
                                              Fill ──► Redis orders:fill
                                                         │
                                                         ▼
                                                  Pod 6 (Engine)
                                                  Position Update

═══════════════════════════════════════════════════════
                    REQUEST-RESPONSE FLOWS

Browser ──► Pod 5 ──► TimescaleDB (CRUD)
Browser ──► Pod 5 ──► Redis (sessions, cache)
Browser ──► Pod 8 ──► TimescaleDB (backtest queries)
Pod 7   ──► Kafka ──► TimescaleDB (tick archival)
Pod 7   ──► Redis DB4 (ML model publish)
```

### 1.4 Network & Port Map

| Port | Protocol | Service | Internal DNS |
|------|----------|---------|-------------|
| 5432 | TCP | PostgreSQL/TimescaleDB | `timescaledb:5432` |
| 6379 | TCP | Redis | `redis:6379` |
| 9092 | TCP | Kafka (KRaft) | `kafka:9092` |
| 8000 | HTTP | Backend API | `backend:8000` |
| 8001 | HTTP | Feed Processor health | `feed-processor:8001` |
| 8002 | HTTP | Strategy Engine health | `strategy-engine:8002` |
| 8003 | HTTP | Simulation API | `simulation:8003` |
| 50051 | gRPC | Feed Processor ticks | `feed-processor:50051` |
| 5173 | HTTP | Frontend dev server | `localhost:5173` |
| 3000 | HTTP | Frontend prod | `frontend:3000` |
| 9090 | HTTP | Prometheus | `prometheus:9090` |
| 3001 | HTTP | Grafana | `grafana:3001` |
| 3100 | HTTP | Loki | `loki:3100` |
| 9094 | HTTP | AlertManager | `alertmanager:9094` |

### 1.5 Technology Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| **Frontend** | React + TypeScript | 18.3 + 5.3 |
| **Build** | Vite | 5.4 |
| **Styling** | Tailwind CSS | 3.4 |
| **Charts** | Lightweight Charts | 4.1 |
| **State** | Zustand + React Query | 4.5 + 5.17 |
| **Validation** | Zod | 4.3 |
| **Backend** | FastAPI + Uvicorn | Latest |
| **Auth** | JWT (HS256) + bcrypt | PyJWT |
| **ORM/DB** | asyncpg (raw SQL) | Latest |
| **Task Queue** | Celery + Redis | Latest |
| **Messaging** | aiokafka | Latest |
| **RPC** | gRPC + Protobuf | grpcio |
| **Database** | TimescaleDB (PostgreSQL 14) | Latest |
| **Cache** | Redis 7.2 | AOF + maxmemory 1GB |
| **Event Bus** | Kafka 3.6 (KRaft) | LZ4 compression |
| **Monitoring** | Prometheus + Grafana + Loki | Latest |

---

## 2. Frontend LLD

### 2.1 Layer Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    PRESENTATION LAYER                        │
│  Pages: Dashboard, Strategies, Trading, Brokers,             │
│         Simulation, Orchestrator, Login, Register,            │
│         Options, Risk, Analytics, Monte Carlo,                │
│         Walk-Forward, Reports, Audit                          │
│  Layouts: AppShell (sidebar + header + outlet)               │
│  Components: UI library (10), Charts (3), Forms (2)          │
├─────────────────────────────────────────────────────────────┤
│                    STATE MANAGEMENT LAYER                     │
│  Zustand Stores:                                             │
│    authStore     – token, username, role (→ localStorage)    │
│    marketStore   – ticks Map, candles Map, watchlist Set      │
│    tradingStore  – orders[], positions[]                      │
│    strategyStore – strategies[], orchestratorStatus           │
│    connectionStore – WS status, reconnect attempts            │
│  React Query: server-state cache (30s stale, 5m GC)          │
├─────────────────────────────────────────────────────────────┤
│                    DATA ACCESS LAYER                          │
│  REST API Client (axios):                                    │
│    Base URL: /api/v1                                         │
│    Interceptors: Bearer token, 401 → refresh → retry queue   │
│    PIN header: X-Trading-PIN on order/deploy mutations        │
│  WebSocket Client (singleton):                               │
│    URL: /ws                                                  │
│    Channels: ticks, orders, positions, strategy_status        │
│    Heartbeat: 30s ping, 10s pong timeout                     │
│    Auto-reconnect: exponential backoff (max 30s)              │
│  Zod Schemas: Request/response validation                    │
├─────────────────────────────────────────────────────────────┤
│                    INFRASTRUCTURE                             │
│  Vite: dev server :5173, proxy → backend:8000                │
│  TypeScript: strict mode, path aliases (@/*)                 │
│  Tailwind: custom theme (surface, profit, loss, primary)      │
│  Code splitting: 6 vendor chunks, lazy-loaded pages           │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 Entry Point & Routing

```
src/main.tsx
  └─ React.StrictMode
       └─ <App />
            ├─ BrowserRouter
            ├─ QueryClientProvider (retry:1, stale:30s)
            └─ Routes
                 ├─ /login .............. PublicRoute → LoginPage
                 ├─ /register ........... PublicRoute → RegisterPage
                 └─ / ................... ProtectedRoute → AppShell
                      ├─ / .............. Dashboard (admin, trader, viewer)
                      ├─ /strategies ..... StrategiesPage (admin, trader)
                      ├─ /strategies/:id . StrategyDetailPage (admin, trader)
                      ├─ /trading ........ TradingPage (admin, trader)
                      ├─ /brokers ........ BrokersPage (admin)
                      ├─ /simulation ..... SimulationPage (admin, trader)
                      ├─ /orchestrator ... OrchestratorPage (admin, trader)
                      ├─ /options ........ OptionsPage (admin, trader)
                      ├─ /risk ........... RiskPage (admin, trader)
                      ├─ /analytics ...... AnalyticsPage (admin, trader)
                      ├─ /monte-carlo .... MonteCarloPage (admin, trader)
                      ├─ /walk-forward ... WalkForwardPage (admin, trader)
                      ├─ /reports ........ ReportsPage (admin)
                      └─ /audit .......... AuditPage (admin)
```

**Route Guards:**
- `ProtectedRoute` — checks `authStore.isAuthenticated`, redirects to `/login`
- `PublicRoute` — redirects authenticated users to `/`
- `RequireRole` — renders "Access Denied" if role not in allowed list

### 2.3 API Layer

#### REST Client (`src/lib/api.ts`)

```
axios.create({ baseURL: "/api/v1", withCredentials: true })
  │
  ├─ Request Interceptor
  │    └─ Adds: Authorization: Bearer {token}
  │
  └─ Response Interceptor (401 handler)
       ├─ If refreshing → queue request
       ├─ POST /auth/refresh → get new token
       ├─ Update authStore
       ├─ Replay queued requests
       └─ On refresh failure → logout
```

**API Modules:**

| Module | Endpoints | PIN Required |
|--------|-----------|-------------|
| `authApi` | login, register, refresh, logout, me | No |
| `strategiesApi` | list, get, create, update, delete | No |
| `tradingApi` | placeOrder, listOrders, cancelOrder, listPositions, closePosition | Yes (place, cancel, close) |
| `brokersApi` | list, get, updateCredentials, testConnection | No |
| `orchestratorApi` | status, deploy, undeploy, pause, resume | Yes (deploy, undeploy) |
| `simulationApi` | runBacktest, startPaperTrading, stopPaperTrading, runScan | No |
| `optionsApi` | calculateGreeks, calculatePayoff, getChain | No |
| `riskApi` | calculateVaR, runStressTest, getConcentration, getMarginSnapshot | No |
| `analyticsApi` | getPnL, getAttribution, getDrawdown, getTradeLog, getEquityCurve | No |
| `monteCarloApi` | runSimulation, runFromBacktest, listResults | No |
| `reportingApi` | generateReport, listReports, exportTrades, exportPnL, getTaxSummary | No |
| `walkForwardApi` | runWalkForward, listResults, getResult | No |
| `advancedOrdersApi` | placeBracket, trailingStop, iceberg, twap | Yes (all) |

#### WebSocket Client (`src/api/websocket.ts`)

```
Connection Lifecycle:
  1. Auth → send { type: "auth", token }
  2. Subscribe → send { type: "subscribe", channels: ["ticks"], symbols: [...] }
  3. Receive → dispatch to Zustand stores
  4. Heartbeat → ping every 30s, expect pong within 10s
  5. Reconnect → exponential backoff (1s, 2s, 4s, 8s, ... max 30s)

Message Types (Incoming):
  tick     → marketStore.updateTick()
  candle   → marketStore.updateCandle()
  order    → tradingStore.setOrders()
  position → tradingStore.setPositions()
  strategy_status → strategyStore.setOrchestratorStatus()
```

### 2.4 State Management

```
┌─────────────────────────────────────────────────────────┐
│                   STATE ARCHITECTURE                     │
├──────────────┬──────────────────────────────────────────┤
│ authStore    │ token, username, role, isAuthenticated    │
│ (Zustand)    │ Persists to localStorage                  │
│              │ Read by: API interceptor, route guards     │
├──────────────┼──────────────────────────────────────────┤
│ marketStore  │ ticks: Map<symbol, TickData>              │
│ (Zustand)    │ candles: Map<symbol, CandleData[]>        │
│              │ watchlist: Set<symbol>                     │
│              │ Written by: WebSocket client               │
│              │ Read by: Charts, WatchlistPanel            │
├──────────────┼──────────────────────────────────────────┤
│ tradingStore │ orders: Order[], positions: Position[]     │
│ (Zustand)    │ Written by: WebSocket + React Query        │
│              │ Read by: TradingPage, Dashboard            │
├──────────────┼──────────────────────────────────────────┤
│ connectionStore │ status, reconnectAttempts, lastPong    │
│ (Zustand)       │ Written by: WebSocket client            │
│                 │ Read by: AppShell (status indicator)     │
├──────────────┼──────────────────────────────────────────┤
├──────────────┼──────────────────────────────────────────┤
│ optionsStore │ greeksResult, payoffData, chainData      │
│ (Zustand)    │ Written by: React Query mutations         │
│              │ Read by: OptionsPage                      │
├──────────────┼──────────────────────────────────────────┤
│ riskStore    │ varData, stressTestResults, concentration │
│ (Zustand)    │ marginSnapshot                            │
│              │ Read by: RiskPage, Dashboard               │
├──────────────┼──────────────────────────────────────────┤
│ analyticsStore│ pnlData, attributionData, drawdownData  │
│ (Zustand)     │ equityCurve                              │
│               │ Read by: AnalyticsPage, Dashboard         │
├──────────────┼──────────────────────────────────────────┤
│ reportingStore│ reports[], currentReport, taxSummary     │
│ (Zustand)     │ Read by: ReportsPage                     │
├──────────────┼──────────────────────────────────────────┤
│ React Query  │ Server-state cache for all REST calls      │
│              │ Stale: 30s, GC: 5min, Retry: 1             │
│              │ Auto-refetch on reconnect                   │
│              │ queryKey patterns: ["orders"], ["strategies"]│
│              │ New keys: ["greeks"], ["var"], ["pnl"],     │
│              │ ["reports"], ["walk-forward"], ["monte-carlo"]│
└──────────────┴──────────────────────────────────────────┘
```

### 2.5 Component Hierarchy

```
<AppShell>
  ├─ <Sidebar> ─── Navigation links, logout
  ├─ <header> ─── ConnectionStatus, user info
  ├─ <ErrorBoundary>
  │    └─ <Outlet /> ─── Page content
  │
  │  ┌─ DashboardPage
  │  │    ├─ StatCard × 5 (P&L, Positions, Strategies, Brokers, Sessions)
  │  │    ├─ Risk Overview (Drawdown, Daily Orders, Kill Switch)
  │  │    ├─ CandlestickChart + VolumeChart (symbol-selectable)
  │  │    ├─ WatchlistPanel (live WebSocket ticks, add/remove)
  │  │    └─ Recent Orders Table (searchable)
  │  │
  │  ├─ TradingPage
  │  │    ├─ Place Order Form (7 order types incl. Bracket/Cover/GTT)
  │  │    ├─ PinChallenge modal (gates all mutations)
  │  │    ├─ Open Orders Table (cancel with PIN)
  │  │    └─ Positions Table (close with PIN)
  │  │
  │  ├─ StrategyDetailPage
  │  │    ├─ Deploy / Pause / Resume / Undeploy buttons (PIN for deploy/undeploy)
  │  │    ├─ Config card (type, symbols, params JSON)
  │  │    ├─ EquityCurve chart (P&L from positions)
  │  │    ├─ Active Positions table
  │  │    └─ Signal Log table
  │  │
  │  ├─ BrokersPage
  │  │    ├─ Broker cards × 4 (Fyers, Zerodha, Upstox, Shoonya)
  │  │    ├─ Credential modal → API save
  │  │    └─ Test Connection button
  │  │
  │  ├─ SimulationPage (3 tabs)
  │  │    ├─ BacktestTab (config form + EquityCurve + metrics table)
  │  │    ├─ PaperTradingTab (strategy select + session control + positions)
  │  │    └─ ScannerTab (filter builder + sortable results)
  │  │
  │  ├─ OrchestratorPage
  │  │    ├─ Sessions table (with Pause/Resume/Undeploy actions)
  │  │    ├─ Subscriptions grid (symbol → strategy mapping)
  │  │    └─ Conflict log table
  │  │
  │  ├─ OptionsPage
  │  │    ├─ GreeksCalculator (BSM inputs → delta/gamma/theta/vega/rho)
  │  │    ├─ PayoffChart (multi-leg payoff diagram)
  │  │    └─ OptionsChain (symbol/expiry lookup)
  │  │
  │  ├─ RiskPage
  │  │    ├─ VaRDashboard (portfolio VaR with confidence slider)
  │  │    ├─ StressTestCards (scenario-based impact analysis)
  │  │    ├─ ConcentrationChart (HHI, top holdings)
  │  │    └─ MarginSnapshot (current margin utilization)
  │  │
  │  ├─ AnalyticsPage
  │  │    ├─ PnLPanel (daily/weekly/monthly P&L breakdown)
  │  │    ├─ AttributionTable (by strategy, by symbol)
  │  │    ├─ DrawdownChart (current + max drawdown)
  │  │    └─ EquityCurve (portfolio value over time)
  │  │
  │  ├─ MonteCarloPage
  │  │    ├─ SimulationForm (trade P&Ls, capital, # simulations)
  │  │    ├─ ResultsPanel (probability of ruin, CI intervals)
  │  │    └─ EquityFanChart (percentile bands)
  │  │
  │  ├─ WalkForwardPage
  │  │    ├─ WalkForwardForm (strategy, windows, train %)
  │  │    └─ ResultsTable (per-window + aggregated metrics)
  │  │
  │  ├─ ReportsPage
  │  │    ├─ PerformanceReportGenerator (strategy + date range)
  │  │    ├─ TradeExportPanel (CSV/JSON download)
  │  │    └─ TaxSummaryPanel (FY-based STCG/LTCG)
  │  │
  │  └─ AuditPage
  │       ├─ AuditLogTable (paginated, wired to GET /api/v1/audit-log)
  │       ├─ SearchInput (ILIKE across user, action, resource)
  │       └─ ActionFilter (LOGIN, LOGOUT, ORDER_PLACED, KILL_SWITCH, etc.)
```

### 2.6 Design System

```
Typography:
  Sans: Inter (UI text)
  Mono: JetBrains Mono (prices, IDs)

Color Palette:
  surface-900: #0f172a   (page background)
  surface-800: #1e293b   (card background)
  surface-700: #334155   (borders, dividers)
  profit:      #10b981   (green — gains)
  loss:        #ef4444   (red — losses)
  primary:     #6366f1   (indigo — actions)
  warn:        #f59e0b   (amber — warnings)
  info:        #0ea5e9   (sky — informational)

Component Library (10 components):
  Badge, Button, Card, Input, Modal, Select,
  Sidebar, StatCard, Table, Toast

Chart Library (3 components):
  CandlestickChart, VolumeChart, EquityCurve
  (all using lightweight-charts with dark theme)

Form Components (2):
  PinChallenge (4-6 digit PIN modal)
  SymbolPicker (search + dropdown)
```

### 2.7 Real-Time Data Flow (Frontend ↔ Backend)

```
                    ┌─────────────────────────┐
                    │      BROWSER (SPA)       │
                    │                          │
                    │  useMarketData(symbols)   │
                    │       │                  │
                    │       ▼                  │
                    │  WebSocket Client        │
                    │    subscribe("ticks",    │
                    │      symbols)            │
                    │       │                  │
                    └───────┼──────────────────┘
                            │ ws://backend:8000/ws
                            ▼
                    ┌───────────────────────┐
                    │   Pod 5 — Backend     │
                    │   WebSocket Handler   │
                    │                       │
                    │  Redis pub/sub ◄──────│──── Pod 6 (Strategy Engine)
                    │  ├─ tick events       │       publishes position/order
                    │  ├─ order updates     │       updates
                    │  └─ strategy status   │
                    │                       │
                    │  Broadcasts to all    │
                    │  authenticated WS     │
                    │  connections          │
                    └───────────────────────┘
```

---

## 3. Backend LLD

### 3.1 FastAPI Application (Pod 5)

```
Startup Sequence:
  1. asyncpg connection pool (min=5, max=20)
  2. Redis multi-DB connections (DB 0,2,3,5)
  3. JWT auth config + refresh revocation callbacks
  4. Rate limiter (Redis-backed, fallback in-memory)
  5. Session revocation listener (Redis pub/sub)
  6. CSRF middleware
  7. Audit logger wired to DB pool
  8. OpenTelemetry tracing (if OTLP endpoint configured)

Middleware Chain (outermost first = first in processing):
  ┌─────────────────────────────────────────┐
  │ 1. SecurityHeadersMiddleware             │
  │    X-Content-Type-Options, X-Frame-Options│
  │    Strict-Transport-Security, CSP         │
  ├─────────────────────────────────────────┤
  │ 2. IPWhitelistMiddleware                 │
  │    Optional IP whitelist enforcement      │
  ├─────────────────────────────────────────┤
  │ 3. ServiceAuthMiddleware                 │
  │    Internal service-to-service auth       │
  ├─────────────────────────────────────────┤
  │ 4. TracingMiddleware (OpenTelemetry)     │
  │    Trace context propagation              │
  ├─────────────────────────────────────────┤
  │ 5. CORSMiddleware                        │
  │    origins: localhost:3000, :5173         │
  │    methods: *, headers: *, credentials   │
  ├─────────────────────────────────────────┤
  │ 6. AuditMiddleware                       │
  │    Logs all state-changing operations     │
  │    Persists to audit_log table            │
  ├─────────────────────────────────────────┤
  │ 7. CSRFMiddleware                        │
  │    applies to: POST/PUT/PATCH/DELETE     │
  │    exempt: /auth/login, /register,       │
  │            /refresh, /csrf               │
  │    validates: cookie vs X-CSRF-Token     │
  ├─────────────────────────────────────────┤
  │ 8. RequestLoggingMiddleware              │
  │    injects: X-Request-ID (UUID8)        │
  │    logs: method, path, status, latency   │
  │    redacts: Authorization, Cookie        │
  └─────────────────────────────────────────┘

Health Endpoints:
  GET /health   → { "status": "ok" }
  GET /healthz  → lightweight readiness probe (Kubernetes/LB)
  GET /ready    → checks DB pool + Redis ping
  GET /metrics  → Prometheus exposition
  GET /api/v1/debug/pool-stats → asyncpg pool metrics (size, free, used)

Dependency Injection (api/deps.py):
  12 factory functions providing Pg*Repository instances via FastAPI Depends():
    get_order_repo, get_strategy_repo, get_user_repo,
    get_fill_repo, get_trade_log_repo, get_margin_snapshot_repo,
    get_backtest_repo, get_walk_forward_repo, get_monte_carlo_repo,
    get_paper_trading_repo, get_risk_snapshot_repo, get_performance_report_repo
  All resolve asyncpg.Pool from app lifespan → PgXxxRepository(pool)
  Raises HTTP 503 if database pool is unavailable

Application Cache (core/cache.py):
  Backend: Redis DB 3
  Methods: get(key), set(key, value, ttl), delete(key), invalidate_prefix(prefix)
  Graceful degradation: returns None if Redis is unavailable
  Used for hot-path reads (strategy configs, risk params)

Connection Pool Tuning (core/database.py):
  statement_cache_size: 100 (configurable via BACKEND_DB_STATEMENT_CACHE_SIZE)
  command_timeout: 30s (configurable via BACKEND_DB_COMMAND_TIMEOUT)
  max_inactive_connection_lifetime: 300s
  Pool health_check() and pool_stats() methods
```

### 3.2 Authentication & Security

```
┌──────────────────────────────────────────────────────────┐
│                  AUTH FLOW (JWT)                          │
├──────────────────────────────────────────────────────────┤
│                                                          │
│  POST /auth/login                                        │
│    ├─ Validate username/password (bcrypt)                │
│    ├─ Resolve role: resolve_user_role(username)          │
│    │   ├─ BACKEND_ADMIN_USERS CSV → "admin"              │
│    │   ├─ BACKEND_VIEWER_USERS CSV → "viewer"            │
│    │   └─ Default → "trader"                             │
│    ├─ Issue access_token (HS256, 15min expiry)          │
│    ├─ Issue refresh_token (7-day expiry, JTI)           │
│    ├─ Set cookies: access_token, refresh_token           │
│    └─ Return: { access_token, token_type, role }         │
│                                                          │
│  POST /auth/refresh                                      │
│    ├─ Read refresh_token from cookie                     │
│    ├─ Validate JTI not in revoked set                    │
│    │   └─ Redis DB2: auth:refresh:revoked:{jti}          │
│    ├─ Revoke old JTI                                     │
│    ├─ Issue new access_token + refresh_token              │
│    └─ Token rotation (old refresh invalidated)           │
│                                                          │
│  Trading PIN:                                            │
│    ├─ Header: X-Trading-PIN                              │
│    ├─ Required for: place order, cancel order,           │
│    │   close position, deploy, undeploy                  │
│    └─ Verified via bcrypt hash in DB                     │
│                                                          │
│  Rate Limiting (Token Bucket):                           │
│    ├─ /auth/login: 5 req/min                             │
│    ├─ /auth/register: 5 req/min                          │
│    ├─ /auth/pin-verify: 3 req/min                        │
│    ├─ /trading/orders: 30 req/min                        │
│    ├─ /orchestrator/deploy: 10 req/min                   │
│    └─ Redis-backed with in-memory fallback               │
└──────────────────────────────────────────────────────────┘
```

### 3.3 API Route Map

```
/api/v1/
├── auth/
│   ├── POST /login          [public, 5/min]
│   ├── POST /register       [public, 5/min]
│   ├── POST /refresh        [public, 20/min]
│   ├── POST /logout         [authenticated, 20/min]
│   ├── GET  /me             [authenticated]
│   ├── POST /pin-verify     [authenticated, 3/min]
│   └── GET  /csrf           [authenticated, 60/min]
│
├── strategies/
│   ├── GET    /             [admin, trader, viewer]
│   ├── POST   /             [admin, trader]
│   ├── GET    /{id}         [admin, trader, viewer]
│   ├── PATCH  /{id}         [admin, trader]
│   └── DELETE /{id}         [admin, trader]
│
├── trading/
│   ├── POST   /orders       [admin, trader, PIN, 30/min]
│   ├── GET    /orders       [admin, trader, viewer]
│   ├── GET    /orders/{id}  [admin, trader, viewer]
│   ├── DELETE /orders/{id}  [admin, trader, PIN, 30/min]
│   └── GET    /positions    [admin, trader, viewer]
│
├── brokers/
│   ├── GET    /             [admin, 120/min]
│   └── GET    /{name}       [admin, 120/min]
│
├── orchestrator/
│   ├── POST /deploy         [admin, trader, PIN, 10/min]
│   ├── POST /undeploy       [admin, trader, PIN, 10/min]
│   ├── POST /pause          [admin, trader, 30/min]
│   ├── POST /resume         [admin, trader, 30/min]
│   └── GET  /status         [admin, trader, viewer]
│
├── backtest/
│   ├── POST /run            [admin, trader, 10/min]
│   ├── GET  /results        [admin, trader]
│   └── GET  /results/{uid}  [admin, trader]
│
├── paper-trading/
│   ├── POST /start          [admin, trader, 10/min]
│   ├── POST /stop           [admin, trader]
│   ├── GET  /sessions       [admin, trader]
│   └── GET  /portfolio/{uid}[admin, trader]
│
├── walk-forward/
│   ├── POST /run            [admin, trader, 10/min]
│   ├── GET  /results        [admin, trader]
│   └── GET  /results/{uid}  [admin, trader]
│
├── options/
│   ├── POST /greeks         [admin, trader, 60/min]
│   ├── POST /payoff         [admin, trader, 60/min]
│   └── GET  /chain          [admin, trader]
│
├── risk/
│   ├── POST /var            [admin, trader, 30/min]
│   ├── POST /stress-test    [admin, trader, 30/min]
│   ├── POST /concentration  [admin, trader]
│   └── GET  /margin         [admin, trader]
│
├── analytics/
│   ├── GET  /pnl            [admin, trader, viewer]
│   ├── GET  /attribution    [admin, trader]
│   ├── GET  /drawdown       [admin, trader]
│   ├── GET  /trades         [admin, trader]
│   └── GET  /equity-curve   [admin, trader]
│
├── monte-carlo/
│   ├── POST /run            [admin, trader, 10/min]
│   ├── POST /run-from-backtest [admin, trader, 10/min]
│   └── GET  /results        [admin, trader]
│
├── reports/
│   ├── POST /performance    [admin, 10/min]
│   ├── GET  /               [admin]
│   ├── GET  /export/trades  [admin]
│   ├── GET  /export/pnl     [admin]
│   └── GET  /tax-summary    [admin]
│
├── audit-log/
│   └── GET  /               [admin, paginated, filterable]
│
├── market-data/
│   ├── GET  /candles        [admin, trader]
│   ├── POST /download       [admin]
│   ├── GET  /gaps           [admin]
│   └── GET  /status         [admin]
│
├── options/  (additional)
│   └── POST /iv-surface     [admin, trader, 60/min]
│
├── trading/  (additional)
│   └── GET  /orders/{id}/latency  [admin, trader]
│
└── advanced-orders/
    ├── POST /bracket        [admin, trader, PIN, 30/min]
    ├── POST /trailing-stop  [admin, trader, PIN, 30/min]
    ├── POST /iceberg        [admin, trader, PIN, 30/min]
    └── POST /twap           [admin, trader, PIN, 30/min]
```

### 3.4 Order Management System (OMS)

```
┌──────────────────────────────────────────────────────────────┐
│                    OMS ARCHITECTURE                           │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  Frontend                                                    │
│    │ POST /trading/orders { symbol, side, qty, price, type } │
│    │ + X-Trading-PIN header                                  │
│    ▼                                                         │
│  ┌─────────────┐                                             │
│  │ API Route   │ Pydantic validation + PIN verification      │
│  └──────┬──────┘                                             │
│         ▼                                                    │
│  ┌─────────────┐                                             │
│  │ OMS Gateway │ submit_order(request) → OrderAck            │
│  └──────┬──────┘                                             │
│         ▼                                                    │
│  ┌─────────────┐  Risk Layer 3 Checks:                       │
│  │ Risk L3     │  ├─ Daily order count ≤ 1,000               │
│  │             │  ├─ Max order value ≤ ₹500,000              │
│  │             │  └─ Duplicate detection (time window)       │
│  └──────┬──────┘                                             │
│         ▼                                                    │
│  ┌─────────────┐                                             │
│  │Order Router │  Selects broker based on:                   │
│  │             │  ├─ Health (connection + error rate)         │
│  │             │  ├─ Latency (avg fill time)                 │
│  │             │  ├─ Cost (brokerage charges)                │
│  │             │  └─ Capacity (rate limits)                  │
│  └──────┬──────┘                                             │
│         ▼                                                    │
│  ┌─────────────┐                                             │
│  │Order        │  State Machine:                             │
│  │Lifecycle    │  NEW → SUBMITTED → PARTIAL → FILLED         │
│  │             │       ↘ REJECTED  ↗ CANCELLED               │
│  └──────┬──────┘                                             │
│         ▼                                                    │
│  ┌─────────────┐                                             │
│  │Fill Tracker │  Records fills, computes avg fill price     │
│  │             │  Publishes: Redis orders:fill, Kafka audit  │
│  └──────┬──────┘                                             │
│         ▼                                                    │
│  ┌─────────────┐                                             │
│  │Slippage Mon │  Tracks: expected vs actual (basis points)  │
│  │             │  Alert threshold: 50 bps                    │
│  └─────────────┘                                             │
│                                                              │
│  Advanced Order Types:                                       │
│  ├─ MARKET, LIMIT, SL, SL-M (standard)                     │
│  ├─ BRACKET (entry + SL + target = 3 legs)                  │
│  ├─ COVER (entry + SL = 2 legs)                             │
│  ├─ GTT (trigger-based conditional)                         │
│  ├─ ICEBERG (split into visible chunks)                     │
│  └─ TWAP (time-weighted average price)                      │
└──────────────────────────────────────────────────────────────┘
```

### 3.5 Orchestrator

```
┌──────────────────────────────────────────────────────────────┐
│                  ORCHESTRATOR                                │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  Strategy Lifecycle:                                         │
│  PENDING → DEPLOYING → ACTIVE ⇌ PAUSED → STOPPING → STOPPED │
│                                                              │
│  Deploy Flow:                                                │
│    1. Create StrategySession (state=PENDING)                 │
│    2. BrokerSelector scores available brokers                │
│    │   └─ Score = latency×0.4 + errorRate×0.4 + cost×0.2   │
│    3. SubscriptionCoordinator tracks symbol→strategy refs    │
│    │   └─ FeedAdapter ABC: LoggingFeedAdapter (dev),         │
│    │      GrpcFeedAdapter (prod, gRPC Subscribe/Unsubscribe) │
│    4. State → DEPLOYING → ACTIVE                             │
│                                                              │
│  Conflict Resolution:                                        │
│    ├─ Opposite signals on same symbol → priority wins        │
│    ├─ Capacity limits per symbol (configurable)              │
│    └─ Resolution history (last 100 kept)                     │
│                                                              │
│  GET /orchestrator/status returns:                           │
│    { sessions[], subscriptions[], conflicts[],               │
│      active_sessions, total_strategies }                     │
└──────────────────────────────────────────────────────────────┘
```

---

## 4. Strategy Engine (Pod 6)

### 4.1 Tick Evaluation Pipeline

```
gRPC Tick Stream (from Pod 4)
  │
  ▼
Queue → for each tick:
  │
  ├─ 1. Filter: is symbol subscribed by any strategy?
  │
  ├─ 2. Kill Switch check: is strategy halted?
  │      ├─ Strategy halt: skip this strategy
  │      ├─ Engine halt: dead man switch timeout (120s)
  │      └─ System halt: emergency square-off all
  │
  ├─ 3. Mark-to-market: update position unrealized P&L
  │
  ├─ 4. Real-Time Monitor (Risk Layer 2):
  │      ├─ Daily P&L ≤ ₹50,000 per strategy
  │      ├─ Max drawdown ≤ 10% portfolio
  │      └─ Exposure ≤ ₹2M per strategy
  │
  ├─ 5. Trailing stop check: update/trigger
  │
  ├─ 6. Strategy evaluation:
  │      strategy.on_tick(tick) → Signal(type, price, confidence)
  │
  ├─ 7. Pre-Trade Validator (Risk Layer 1):
  │      ├─ Position size ≤ max_position_size
  │      ├─ Order value ≤ ₹500,000
  │      ├─ Price deviation ≤ 5% from LTP
  │      ├─ Total exposure ≤ ₹2M
  │      └─ Duplicate window: 1,000ms
  │
  └─ 8. Publish order → Redis orders:new → Pod 5 OMS
```

### 4.2 Risk Management (3 Layers)

```
                        3-LAYER RISK SYSTEM

┌─────────────────────────────────────────────────────────────┐
│ LAYER 1 — Pre-Trade Validator (Pod 6, before order submit)  │
│   • Max position size per symbol                            │
│   • Max order value: ₹500,000                               │
│   • Price deviation from LTP: ≤ 5%                          │
│   • Total exposure cap: ₹2,000,000                          │
│   • Duplicate detection: 1s window                          │
├─────────────────────────────────────────────────────────────┤
│ LAYER 2 — Real-Time Monitor (Pod 6, continuous)             │
│   • Daily P&L limit: ₹50,000/strategy                      │
│   • Max drawdown: 10% portfolio                             │
│   • Exposure limit: ₹2M/strategy                            │
│   • Circuit breaker: 0=healthy, 1=warning, 2=breach         │
│   • Kill switch: strategy / engine / system halt             │
├─────────────────────────────────────────────────────────────┤
│ LAYER 3 — Pre-Submission Guard (Pod 5 OMS, at order entry)  │
│   • Daily order count: ≤ 1,000                              │
│   • Max single order value: ₹500,000                        │
│   • Duplicate order prevention                              │
│   • LotSizeCheck (F&O lot size validation via instruments)   │
│   • CircuitLimitCheck (circuit limit detection)              │
└─────────────────────────────────────────────────────────────┘
```

### 4.3 ML Inference

```
Model Server (Pod 6):
  ├─ Model Storage: Redis DB 4
  ├─ Supported Formats: XGBoost, LightGBM, ONNX
  ├─ Feature Computation:
  │   └─ Technical indicators → feature vectors
  │      (RSI, MACD, MA, volume patterns, ATR)
  ├─ Inference: <1ms per tick
  ├─ Confidence threshold: 0.6
  ├─ Ensemble support: multi-model averaging
  └─ Training: Worker Pod 7, Celery task `worker.train_model`

Training Pipeline (Worker Pod 7, ModelTrainer):
  1. Fetch OHLCV from TimescaleDB `market_data.ohlcv_1m`
  2. OfflineFeatureEngineer.compute_from_candles() → feature matrix
     (RSI, MACD, MA crossovers, volume ratios, ATR, Bollinger)
  3. Generate labels: forward returns → buy/sell/hold
     (thresholds: ±0.2%, 5-bar lookahead)
  4. 80/20 temporal train/test split (no data leakage)
  5. Train XGBClassifier (max_depth=6, n_estimators=200, scale_pos_weight)
  6. ModelValidator: accuracy threshold + PSI drift check
  7. ModelPublisher: serialize to Redis DB 4 (pickle)

ML Strategy Flow:
  tick → feature_compute() → model.predict() → confidence score
    → if confidence ≥ 0.6: emit Signal(BUY/SELL, confidence)
    → else: Signal(HOLD)
```

---

## 5. Feed Processor (Pod 4)

### 5.1 Tiered Tick Distribution

```
Broker WebSocket
  │
  ▼
BrokerConnectionManager
  ├─ Fyers adapter
  ├─ Zerodha adapter
  ├─ Upstox adapter
  └─ Shoonya adapter
  │
  ▼
Normalize → NormalizedTick { symbol, ltp, volume, bid, ask, timestamp, sequence, broker }
  │
  ▼
TieredDispatcher
  │
  ├─── Critical Path ──► gRPC server-streaming → Pod 6
  │    Latency: <200 μs
  │    Format: Protobuf Tick message
  │    Purpose: Strategy evaluation (lowest latency)
  │
  ├─── Fast Path ──► Redis Streams (DB 1)
  │    Latency: <500 μs
  │    Format: BinaryTickCodec (40 bytes)
  │    Batching: 5ms window, up to 50 items
  │    Purpose: Dashboard ticks, other consumers
  │
  └─── Durable Path ──► Kafka topic (market-data.ticks)
       Latency: <10 ms
       Format: JSON (LZ4 compressed)
       Partitioning: key=symbol (deterministic)
       Purpose: Historical archival → TimescaleDB
```

### 5.2 Broker Adapters

```
BrokerAdapterBase (Abstract)
  ├─ connect() / disconnect()
  ├─ subscribe(symbols) / unsubscribe(symbols)
  ├─ on_tick(raw_data) → NormalizedTick
  └─ health_check() → { connected, error_count, tick_rate }

Implementations:
  ├─ FyersAdapter    ─── Fyers WebSocket SDK
  ├─ ZerodhaAdapter  ─── KiteConnect ticker
  ├─ UpstoxAdapter   ─── Upstox WebSocket
  └─ ShoonyaAdapter  ─── ShoonyaApi WebSocket

Thread Safety:
  Broker SDKs run in separate threads
  Ticks bridged to asyncio via thread-safe queue
```

---

## 6. Worker & Simulation (Pods 7-8)

### Worker Pod 7 (Celery)

```
Task Categories:
  ├─ Order Tasks
  │   ├─ worker.reconcile_orders — OMS vs broker reconciliation
  │   ├─ worker.eod_settlement — End-of-day settlement
  │   └─ worker.sync_positions — 5-min interval during market hours
  │
  ├─ Data Tasks
  │   ├─ worker.aggregate_ohlcv — Ticks → 1m candles
  │   ├─ worker.cleanup_old_data — Retention cleanup (90 days)
  │   ├─ worker.download_historical_data — Daily at 16:30 IST
  │   ├─ worker.detect_data_gaps — Daily at 17:00 IST (auto_fill)
  │   └─ worker.apply_corporate_actions — Weekly Sun 04:00 IST
  │
  ├─ ML Tasks
  │   └─ worker.train_model — XGBoost training pipeline
  │       ├─ Fetch OHLCV from TimescaleDB ohlcv_1m
  │       ├─ OfflineFeatureEngineer (RSI, MACD, MA, volume, ATR)
  │       ├─ Label generation (forward returns ±0.2%, 5-bar)
  │       ├─ Train XGBClassifier (temporal 80/20 split)
  │       ├─ ModelValidator (accuracy + PSI drift)
  │       └─ ModelPublisher → Redis DB 4 (pickle)
  │
  ├─ Simulation Tasks
  │   └─ worker.run_walk_forward — Delegated from Backend API
  │       ├─ WalkForwardOptimizer (services/simulation)
  │       └─ Persists results to walk_forward_results table
  │
  ├─ Notification Tasks
  │   ├─ worker.send_telegram — Telegram alerts
  │   ├─ worker.send_email — Email alerts
  │   ├─ worker.alert_risk_breach — Multi-channel urgent alert
  │   └─ worker.send_eod_summary — Daily at 15:45 IST
  │
  └─ Maintenance Tasks
      ├─ worker.trigger_compression — TimescaleDB compression
      └─ worker.health_check — Dependency health

Celery Beat Schedule:
  sync-positions-5m         — every 5 min (market hours)
  eod-summary-report        — daily at 15:45 IST
  auto-gap-backfill-daily   — daily at 17:00 IST
  download-historical-daily — daily at 16:30 IST
  apply-corp-actions-weekly — Sunday 04:00 IST

Task Routing:
  worker.train_model        → ml queue
  worker.run_walk_forward   → data queue
```

### Simulation Pod 8 (FastAPI)

```
Endpoints:
  POST /backtest/run    → Queue backtest job
  GET  /backtest/{id}   → Get results
  GET  /backtest/list   → List all backtests

  POST /paper/start     → Start paper trading session
  POST /paper/stop/{id} → Stop session
  GET  /paper/status/{id}
  GET  /paper/positions/{id}

  POST /scanner/run     → Run stock scanner
  GET  /scanner/universes

Backtest Engine:
  ├─ Historical data replay from TimescaleDB
  ├─ Simulated execution (slippage: 0.05%, commission: 0.03%)
  ├─ Metrics: Sharpe, Sortino, max drawdown, win rate, profit factor
  ├─ Equity curve generation
  └─ Trade-by-trade records

Paper Trading Engine:
  ├─ Live tick subscription from Redis
  ├─ Simulated OMS (no real broker calls)
  ├─ Virtual portfolio tracking
  └─ Same strategy logic as live

Scanner:
  ├─ ChartinkScanner (live HTTP integration):
  │   ├─ CSRF token fetch from chartink.com meta tag
  │   ├─ POST to /screener/process with scan_clause
  │   ├─ Rate limiting: 1 req/sec, retry on 429/5xx
  │   └─ JSON response → ScanResult dataclass list
  ├─ TechnicalScreener (pre-built scan clauses):
  │   ├─ screen_breakouts(): volume breakout + price > 20-day high
  │   └─ screen_volume_spikes(): volume > 2x 20-day average
  ├─ Universe filtering (NIFTY 50, NIFTY 500, etc.)
  └─ Scoring and ranking
```

---

## 7. Persistence Layer

### 7.1 TimescaleDB Schema

> **Source of truth**: `infrastructure/timescaledb/init.sql`. The schema below mirrors the
> actual DDL. ID convention: `SERIAL` PK + `VARCHAR` unique business ID per table.

```sql
══════════════════════════════════════════════════════════
  PUBLIC SCHEMA (Transactional)
══════════════════════════════════════════════════════════

users
  ├─ id               SERIAL PRIMARY KEY
  ├─ username         VARCHAR(100) UNIQUE NOT NULL
  ├─ email            VARCHAR(255) UNIQUE
  ├─ hashed_password  VARCHAR(255)
  ├─ pin_hash         VARCHAR(255)
  ├─ is_active        BOOLEAN DEFAULT TRUE
  ├─ is_admin         BOOLEAN DEFAULT FALSE
  ├─ created_at       TIMESTAMPTZ DEFAULT NOW()
  └─ updated_at       TIMESTAMPTZ DEFAULT NOW()

strategies
  ├─ id               SERIAL PRIMARY KEY
  ├─ strategy_id      VARCHAR(100) UNIQUE NOT NULL    -- business key
  ├─ strategy_type    VARCHAR(50) NOT NULL
  ├─ name             VARCHAR(255)
  ├─ description      TEXT
  ├─ parameters       JSONB DEFAULT '{}'
  ├─ constraints      JSONB DEFAULT '{}'
  ├─ is_active        BOOLEAN DEFAULT FALSE
  ├─ created_by       INTEGER REFERENCES users(id)
  ├─ created_at       TIMESTAMPTZ DEFAULT NOW()
  └─ updated_at       TIMESTAMPTZ DEFAULT NOW()

strategy_sessions
  ├─ id               SERIAL PRIMARY KEY
  ├─ session_id       VARCHAR(255) UNIQUE NOT NULL    -- business key
  ├─ strategy_id      VARCHAR(100) REFERENCES strategies(strategy_id)
  ├─ state            VARCHAR(20) NOT NULL DEFAULT 'pending'
  ├─ subscribed_symbols TEXT[] DEFAULT '{}'
  ├─ broker_mapping   JSONB DEFAULT '{}'
  ├─ deployed_at      TIMESTAMPTZ
  ├─ stopped_at       TIMESTAMPTZ
  ├─ error_message    TEXT
  ├─ metrics          JSONB DEFAULT '{}'
  └─ created_at       TIMESTAMPTZ DEFAULT NOW()

orders
  ├─ id               SERIAL PRIMARY KEY
  ├─ order_id         VARCHAR(100) UNIQUE NOT NULL    -- business key
  ├─ strategy_id      VARCHAR(100)
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ side             VARCHAR(10) NOT NULL             -- 'buy' | 'sell'
  ├─ order_type       VARCHAR(20) NOT NULL             -- MARKET, LIMIT, SL, SL_M
  ├─ product_type     VARCHAR(10) DEFAULT 'MIS'        -- MIS, CNC, NRML
  ├─ quantity         INTEGER NOT NULL
  ├─ price_paisa      BIGINT                           -- ₹2456.75 = 245675
  ├─ trigger_price_paisa BIGINT DEFAULT 0
  ├─ stop_loss_paisa  BIGINT DEFAULT 0
  ├─ target_paisa     BIGINT DEFAULT 0
  ├─ status           VARCHAR(20) DEFAULT 'new'
  │     -- new, submitted, accepted, partial, filled, cancelled, rejected, expired, error
  ├─ broker           VARCHAR(50)
  ├─ broker_order_id  VARCHAR(100)
  ├─ idempotency_key  VARCHAR(100)
  ├─ parent_order_id  VARCHAR(100)                    -- bracket/cover child link
  ├─ tag              VARCHAR(100)                    -- user tracking tag
  ├─ filled_quantity  INTEGER DEFAULT 0
  ├─ avg_fill_price_paisa BIGINT DEFAULT 0
  ├─ fees_paisa       BIGINT DEFAULT 0
  ├─ created_at       TIMESTAMPTZ DEFAULT NOW()
  └─ updated_at       TIMESTAMPTZ DEFAULT NOW()
  Indexes:
    idx_orders_strategy  (strategy_id, created_at DESC)
    idx_orders_symbol    (symbol, created_at DESC)
    idx_orders_status    (status) WHERE status NOT IN ('filled','cancelled','rejected')

fills
  ├─ id               SERIAL PRIMARY KEY
  ├─ fill_id          VARCHAR(100) UNIQUE NOT NULL    -- business key
  ├─ order_id         VARCHAR(100) NOT NULL REFERENCES orders(order_id)
  ├─ strategy_id      VARCHAR(100)
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ side             VARCHAR(10) NOT NULL
  ├─ quantity         INTEGER NOT NULL
  ├─ fill_price_paisa BIGINT NOT NULL
  ├─ fees_paisa       BIGINT DEFAULT 0
  ├─ slippage_paisa   BIGINT DEFAULT 0
  ├─ broker           VARCHAR(50)
  ├─ timestamp        TIMESTAMPTZ NOT NULL             -- exchange fill time
  └─ created_at       TIMESTAMPTZ DEFAULT NOW()
  Indexes:
    idx_fills_order     (order_id)
    idx_fills_strategy  (strategy_id, timestamp DESC)

positions
  ├─ id               SERIAL PRIMARY KEY
  ├─ strategy_id      VARCHAR(100) NOT NULL
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ side             VARCHAR(10) NOT NULL
  ├─ current_qty      INTEGER DEFAULT 0
  ├─ avg_entry_price  DOUBLE PRECISION DEFAULT 0      -- rupees (analytics math)
  ├─ realized_pnl     DOUBLE PRECISION DEFAULT 0
  ├─ unrealized_pnl   DOUBLE PRECISION DEFAULT 0
  └─ updated_at       TIMESTAMPTZ DEFAULT NOW()
  Constraints: UNIQUE (strategy_id, symbol)

corporate_actions
  ├─ id               SERIAL PRIMARY KEY
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ action_type      VARCHAR(20) NOT NULL             -- split, dividend, merger, rights
  ├─ ex_date          DATE NOT NULL
  ├─ ratio            DOUBLE PRECISION NOT NULL
  ├─ ratio_numerator  INTEGER                          -- e.g., 2 for 2:1 split
  ├─ ratio_denominator INTEGER                         -- e.g., 1 for 2:1 split
  ├─ applied          BOOLEAN DEFAULT FALSE            -- whether adjustment applied
  ├─ source           VARCHAR(50)                      -- fyers_api, zerodha_api, nse_feed, manual
  ├─ verified         BOOLEAN DEFAULT FALSE
  └─ created_at       TIMESTAMPTZ DEFAULT NOW()
  Indexes: idx_corp_actions_date (ex_date, symbol)

instruments
  ├─ id               SERIAL PRIMARY KEY
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ exchange         VARCHAR(10) NOT NULL DEFAULT 'NSE'
  ├─ segment          VARCHAR(20) DEFAULT 'EQ'         -- EQ, FO, CD
  ├─ lot_size         INTEGER DEFAULT 1
  ├─ tick_size        DOUBLE PRECISION DEFAULT 0.05
  ├─ circuit_limit_pct DOUBLE PRECISION DEFAULT 20.0
  ├─ expiry_date      DATE
  ├─ strike_price     DOUBLE PRECISION
  ├─ option_type      VARCHAR(2)                       -- CE, PE
  ├─ created_at       TIMESTAMPTZ DEFAULT NOW()
  └─ updated_at       TIMESTAMPTZ DEFAULT NOW()
  Constraints: UNIQUE (symbol, exchange)

broker_credentials
  ├─ id               SERIAL PRIMARY KEY
  ├─ user_id          INTEGER REFERENCES users(id)
  ├─ broker_name      VARCHAR(50) NOT NULL
  ├─ credentials_encrypted BYTEA NOT NULL              -- AES-256-GCM encrypted JSON
  ├─ is_active        BOOLEAN DEFAULT TRUE
  ├─ created_at       TIMESTAMPTZ DEFAULT NOW()
  └─ updated_at       TIMESTAMPTZ DEFAULT NOW()
  Constraints: UNIQUE (user_id, broker_name)

risk_policies
  ├─ id               SERIAL PRIMARY KEY
  ├─ scope            VARCHAR(20) NOT NULL DEFAULT 'global'
  ├─ scope_id         VARCHAR(100)                     -- strategy_id or symbol; NULL for global
  │ -- Engine risk (Layer 1-2, Pod 6) --
  ├─ max_position_size      INTEGER DEFAULT 1000
  ├─ max_drawdown_pct       DOUBLE PRECISION DEFAULT 5.0
  ├─ max_loss_per_trade     DOUBLE PRECISION DEFAULT 5000
  ├─ daily_loss_limit       DOUBLE PRECISION DEFAULT 25000
  ├─ max_price_deviation_pct DOUBLE PRECISION DEFAULT 5.0
  ├─ max_exposure_inr       DOUBLE PRECISION DEFAULT 2000000
  ├─ duplicate_order_window_ms INTEGER DEFAULT 1000
  │ -- OMS risk (Layer 3, Pod 5) --
  ├─ rate_limit_per_sec            INTEGER DEFAULT 10
  ├─ global_rate_limit_per_sec     INTEGER DEFAULT 20
  ├─ per_broker_rate_limit_per_sec INTEGER DEFAULT 5
  ├─ max_order_value_inr    DOUBLE PRECISION DEFAULT 500000
  ├─ max_concurrent_orders  INTEGER DEFAULT 100
  │ -- Market hours --
  ├─ enforce_market_hours   BOOLEAN DEFAULT TRUE
  ├─ market_open_time       TIME DEFAULT '09:15:00'
  ├─ market_close_time      TIME DEFAULT '15:30:00'
  ├─ market_hours_buffer_min INTEGER DEFAULT 5
  │ -- Kill switch --
  ├─ kill_switch_enabled    BOOLEAN DEFAULT TRUE
  │ -- Metadata --
  ├─ is_active        BOOLEAN DEFAULT TRUE
  ├─ updated_by       INTEGER REFERENCES users(id)
  ├─ created_at       TIMESTAMPTZ DEFAULT NOW()
  └─ updated_at       TIMESTAMPTZ DEFAULT NOW()
  Indexes: UNIQUE (scope, scope_id) WHERE is_active = TRUE
  Seed: global policy auto-inserted on init

audit_log
  ├─ id               SERIAL PRIMARY KEY
  ├─ action           VARCHAR(50) NOT NULL
  ├─ user_id          INTEGER REFERENCES users(id)
  ├─ username         VARCHAR(100) DEFAULT ''
  ├─ ip_address       VARCHAR(45) DEFAULT ''
  ├─ resource_type    VARCHAR(50) DEFAULT ''
  ├─ resource_id      VARCHAR(100) DEFAULT ''
  ├─ old_value        TEXT DEFAULT ''
  ├─ new_value        TEXT DEFAULT ''
  ├─ result           VARCHAR(20) DEFAULT 'success'
  ├─ details          JSONB DEFAULT '{}'
  ├─ request_id       VARCHAR(100) DEFAULT ''
  └─ created_at       TIMESTAMPTZ DEFAULT NOW()
  Indexes:
    idx_audit_action    (action)
    idx_audit_user      (user_id)
    idx_audit_created   (created_at DESC)
  Trigger: prevent_audit_update (append-only, SEBI compliance)

══════════════════════════════════════════════════════════
  RESULT & ANALYSIS TABLES (Migration 003)
══════════════════════════════════════════════════════════

backtest_results
  ├─ id               SERIAL PRIMARY KEY
  ├─ result_uid       VARCHAR(100) UNIQUE NOT NULL
  ├─ strategy_name    VARCHAR(100) NOT NULL
  ├─ config           JSONB DEFAULT '{}'
  ├─ metrics          JSONB DEFAULT '{}'
  ├─ equity_curve     JSONB DEFAULT '[]'
  ├─ trades           JSONB DEFAULT '[]'
  ├─ status           VARCHAR(20) DEFAULT 'completed'
  └─ created_at       TIMESTAMPTZ DEFAULT NOW()
  Indexes: idx_bt_results_strategy (strategy_name)

walk_forward_results
  ├─ id               SERIAL PRIMARY KEY
  ├─ result_uid       VARCHAR(100) UNIQUE NOT NULL
  ├─ strategy_name    VARCHAR(100) NOT NULL
  ├─ config           JSONB DEFAULT '{}'
  ├─ windows          JSONB DEFAULT '[]'
  ├─ aggregated_metrics JSONB DEFAULT '{}'
  ├─ status           VARCHAR(20) DEFAULT 'completed'
  └─ created_at       TIMESTAMPTZ DEFAULT NOW()

paper_trading_sessions
  ├─ id               SERIAL PRIMARY KEY
  ├─ session_uid      VARCHAR(100) UNIQUE NOT NULL
  ├─ strategy_name    VARCHAR(100) NOT NULL
  ├─ symbols          JSONB DEFAULT '[]'
  ├─ initial_capital  DOUBLE PRECISION DEFAULT 100000
  ├─ portfolio        JSONB DEFAULT '{}'
  ├─ started_at       TIMESTAMPTZ DEFAULT NOW()
  └─ stopped_at       TIMESTAMPTZ
  Indexes: idx_pt_sessions_strategy (strategy_name)

monte_carlo_results
  ├─ id               SERIAL PRIMARY KEY
  ├─ backtest_id      INTEGER REFERENCES backtest_results(id)
  ├─ config           JSONB DEFAULT '{}'
  ├─ result           JSONB DEFAULT '{}'
  └─ created_at       TIMESTAMPTZ DEFAULT NOW()

risk_snapshots
  ├─ id               SERIAL PRIMARY KEY
  ├─ snapshot_uid     VARCHAR(100) UNIQUE NOT NULL
  ├─ timestamp        TIMESTAMPTZ DEFAULT NOW()
  ├─ var_result       JSONB DEFAULT '{}'
  ├─ stress_result    JSONB DEFAULT '{}'
  ├─ concentration    JSONB DEFAULT '{}'
  └─ correlations     JSONB DEFAULT '{}'
  Indexes: idx_risk_snapshots_ts (timestamp DESC)

performance_reports
  ├─ id               SERIAL PRIMARY KEY
  ├─ report_uid       VARCHAR(100) UNIQUE NOT NULL
  ├─ period_start     DATE
  ├─ period_end       DATE
  ├─ attribution      JSONB DEFAULT '{}'
  ├─ monthly          JSONB DEFAULT '[]'
  ├─ by_strategy      JSONB DEFAULT '{}'
  └─ created_at       TIMESTAMPTZ DEFAULT NOW()

options_chain_cache
  ├─ id               SERIAL PRIMARY KEY
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ expiry           DATE NOT NULL
  ├─ chain_data       JSONB DEFAULT '{}'
  └─ fetched_at       TIMESTAMPTZ DEFAULT NOW()
  Indexes: UNIQUE (symbol, expiry)

══════════════════════════════════════════════════════════
  HYPERTABLES (Time-Series, Auto-Compressed)
══════════════════════════════════════════════════════════

market_data.historical_ticks
  ├─ timestamp        TIMESTAMPTZ NOT NULL
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ price            DOUBLE PRECISION NOT NULL
  ├─ volume           DOUBLE PRECISION DEFAULT 0
  ├─ bid              DOUBLE PRECISION
  ├─ ask              DOUBLE PRECISION
  ├─ broker           VARCHAR(50)
  └─ sequence         BIGINT DEFAULT 0
  Chunk: 1 hour
  Compress: segmentby=symbol, orderby=timestamp DESC, after 1 hour
  Retain: 90 days
  Indexes: idx_ticks_symbol_time (symbol, timestamp DESC)

market_data.ohlcv_1m
  ├─ ts               TIMESTAMPTZ NOT NULL
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ o                DOUBLE PRECISION NOT NULL        -- open
  ├─ h                DOUBLE PRECISION NOT NULL        -- high
  ├─ l                DOUBLE PRECISION NOT NULL        -- low
  ├─ c                DOUBLE PRECISION NOT NULL        -- close
  └─ v                BIGINT DEFAULT 0                 -- volume
  Chunk: 1 day
  Compress: segmentby=symbol, orderby=ts DESC, after 7 days
  Indexes: idx_ohlcv_symbol_time (symbol, ts DESC)
  Constraints: UNIQUE (ts, symbol)

ml_features.feature_vectors
  ├─ ts               TIMESTAMPTZ NOT NULL
  ├─ symbol           VARCHAR(50) NOT NULL
  ├─ features         DOUBLE PRECISION[] NOT NULL      -- 18-element vector
  ├─ label            DOUBLE PRECISION                 -- forward return (training target)
  └─ model_version    VARCHAR(50)
  Chunk: 7 days
  Retain: 180 days

analytics.strategy_performance
  ├─ timestamp        TIMESTAMPTZ NOT NULL
  ├─ strategy_id      VARCHAR(100) NOT NULL
  ├─ pnl              DOUBLE PRECISION DEFAULT 0
  ├─ trades_count     INTEGER DEFAULT 0
  ├─ win_rate         DOUBLE PRECISION DEFAULT 0
  ├─ sharpe_ratio     DOUBLE PRECISION
  └─ max_drawdown     DOUBLE PRECISION
  Chunk: 1 day
```

### 7.2 Redis Multi-DB Architecture

```
┌──────────────────────────────────────────────────────────┐
│                 REDIS 7.2 (maxmemory: 1GB, AOF)          │
├──────┬───────────────────────────────────────────────────┤
│ DB 0 │ Celery Broker                                     │
│      │ Keys: celery task queues                          │
├──────┼───────────────────────────────────────────────────┤
│ DB 1 │ Feed Processor (binary ticks)                     │
│      │ Keys: Redis Streams per symbol                    │
│      │ Format: BinaryTickCodec (40 bytes)                │
│      │ decode_responses=False                            │
├──────┼───────────────────────────────────────────────────┤
│ DB 2 │ Sessions & Auth                                   │
│      │ ws:session:{session_id} → JSON                    │
│      │ ws:user_sessions:{username} → Set                 │
│      │ auth:refresh:revoked:{jti} → TTL=7d               │
│      │ PUB/SUB: auth:session_revoked                     │
├──────┼───────────────────────────────────────────────────┤
│ DB 3 │ Cache & Rate Limiting                             │
│      │ ratelimit:{route}:{ip} → counter (TTL)            │
├──────┼───────────────────────────────────────────────────┤
│ DB 4 │ ML Model Storage                                  │
│      │ model:{model_name}:{version} → binary             │
│      │ Written by: Worker (nightly training)              │
│      │ Read by: Strategy Engine (inference)               │
├──────┼───────────────────────────────────────────────────┤
│ DB 5 │ OMS Channels                                      │
│      │ PUB/SUB: orders:new (Pod 6 → Pod 5)               │
│      │ PUB/SUB: orders:ack (Pod 5 → Pod 6)               │
│      │ PUB/SUB: orders:fill (Pod 5 → Pod 6)              │
│      │ HASH: oms:book:{symbol} → order snapshots          │
└──────┴───────────────────────────────────────────────────┘
```

### 7.3 Kafka Topics & Retention

```
┌──────────────────────┬────────────┬───────────┬──────────────┐
│ Topic                │ Partitions │ Retention │ Compression  │
├──────────────────────┼────────────┼───────────┼──────────────┤
│ market-data.ticks    │ 6          │ 7 days    │ LZ4          │
│ market-data.dlq      │ 1          │ 30 days   │ LZ4          │
│ strategy.signals     │ 3          │ 30 days   │ LZ4          │
│ strategy.events      │ 3          │ 30 days   │ LZ4          │
│ order.events         │ 3          │ 90 days   │ LZ4          │
│ risk.events          │ 1          │ 90 days   │ LZ4          │
└──────────────────────┴────────────┴───────────┴──────────────┘

Partitioning Strategy:
  market-data.ticks → key=symbol (same symbol → same partition → ordering)
  order.events → key=order_id (all events for one order in sequence)
  strategy.signals → key=strategy_id
```

---

## 8. Message Contracts

### 8.1 gRPC Protobuf (`proto/marketdata/v1/tick_service.proto`)

```protobuf
service TickService {
  rpc StreamTicks (StreamTicksRequest) returns (stream Tick);
  rpc Subscribe (SubscribeRequest) returns (SubscribeResponse);
  rpc GetHealth (google.protobuf.Empty) returns (HealthResponse);
}

message Tick {
  uint32 symbol_hash = 1;
  string symbol = 2;
  double ltp = 3;
  double bid = 4;
  double ask = 5;
  int64  volume = 6;
  int64  exchange_ts = 7;
  uint64 sequence = 8;
}

message HealthResponse {
  string status = 1;
  int32  active_symbols = 2;
  double ticks_per_second = 3;
}
```

### 8.2 Redis Channel Message Formats

```json
// orders:new (Pod 6 → Pod 5)
{
  "order_id": "uuid",
  "strategy_id": "uuid",
  "symbol": "RELIANCE",
  "side": "BUY",
  "quantity": 10,
  "price_paisa": 245650,
  "order_type": "LIMIT",
  "timestamp_ms": 1707900000000
}

// orders:fill (Pod 5 → Pod 6)
{
  "order_id": "uuid",
  "fill_price_paisa": 245700,
  "fill_quantity": 10,
  "slippage_paisa": 50,
  "timestamp_ms": 1707900001234
}
```

### 8.3 Kafka Tick Message Format

```json
{
  "s": "RELIANCE",
  "t": 1707900000123,
  "p": 2456.50,
  "v": 15000,
  "q": 987654321,
  "b": "fyers",
  "bid": 2456.40,
  "ask": 2456.60,
  "_v": 1
}
```

---

## 9. Observability Stack

```
┌─────────────────────────────────────────────────────────────┐
│                   OBSERVABILITY                              │
├──────────────┬──────────────────────────────────────────────┤
│ Prometheus   │ Scrapes all pods every 15s                   │
│ :9090        │ Targets: backend:8000, feed:8001,            │
│              │   engine:8002, worker:9100, sim:8003          │
│              │ Metrics: request count, latency, order count, │
│              │   tick rate, position P&L, risk breaches       │
├──────────────┼──────────────────────────────────────────────┤
│ Grafana      │ Dashboards: Trading, Risk, System Health     │
│ :3001        │ Datasources: Prometheus, Loki                │
│              │ Auth: admin/admin (configurable)              │
├──────────────┼──────────────────────────────────────────────┤
│ Loki         │ Log aggregation from all containers          │
│ :3100        │ Labels: container_name, compose_service       │
│              │ Retention: configurable                       │
├──────────────┼──────────────────────────────────────────────┤
│ Promtail     │ Docker log collector                          │
│              │ Scrapes: /var/lib/docker/containers/*/*.log   │
│              │ Labels: extracted from Docker metadata         │
├──────────────┼──────────────────────────────────────────────┤
│ AlertManager │ Alert routing and notification                │
│ :9094        │ Channels: Telegram, email (via Worker tasks)  │
└──────────────┴──────────────────────────────────────────────┘

Every pod exposes:
  GET /health  → liveness probe
  GET /ready   → readiness probe (checks dependencies)
  GET /metrics → Prometheus exposition format
```

---

## 10. Configuration & Secrets

```
Environment Variable Prefixes:
  BACKEND_*     → Pod 5 (e.g., BACKEND_JWT_SECRET)
  FEED_*        → Pod 4 (e.g., FEED_GRPC_PORT)
  ENGINE_*      → Pod 6 (e.g., ENGINE_KILL_SWITCH_TIMEOUT)
  WORKER_*      → Pod 7
  SIM_*         → Pod 8
  CHETAK_*      → Shared (e.g., CHETAK_REDIS_URL)

Pydantic Settings Hierarchy:
  ChetakBaseSettings          ← shared: Redis, Kafka, TimescaleDB
    ├─ BackendConfig          ← JWT, CORS, rate limits
    ├─ FeedConfig             ← broker API keys, gRPC port
    ├─ EngineConfig           ← risk limits, kill switch timeout
    ├─ WorkerConfig           ← Celery, ML training schedule
    └─ SimConfig              ← backtest defaults

Production Guards (@model_validator):
  ├─ BACKEND_JWT_SECRET ≠ "change-me-in-production"
  ├─ BACKEND_TRADING_PIN ≠ "1234"
  └─ Rejects local defaults when environment=production

Secret Storage:
  ├─ .env file (local development)
  ├─ Docker Compose defaults: ${VAR:-change-me-local}
  ├─ broker_credentials table: AES-256-GCM encrypted
  └─ Production: Docker secrets / Vault (planned)
```

---

> **End of Architecture Document**
>
> This document covers the complete system from the React browser layer through
> REST/WebSocket, FastAPI middleware, OMS, Orchestrator, Strategy Engine,
> Feed Processor, Worker, Simulation, and down to TimescaleDB, Redis, and Kafka
> persistence layers — all 10 pods.
>
> **v3.0 additions**: Options pricing (BSM Greeks, payoff diagrams, chain lookup),
> Risk management (VaR, stress testing, concentration analysis, margin snapshots),
> Analytics (P&L attribution, drawdown, equity curves, trade logs),
> Monte Carlo simulation (trade reshuffling, probability of ruin, fan charts),
> Walk-Forward analysis (rolling optimization windows, out-of-sample validation),
> Reporting (performance reports, trade/P&L export, tax summaries),
> Audit trail (full event logging with structured persistence),
> Advanced Orders (bracket, trailing stop, iceberg, TWAP),
> and the corresponding 7 new database tables, 9 API endpoint groups,
> 7 frontend pages, 4 Zustand stores, and comprehensive test suites.
>
> **v4.0 additions**: Full XGBoost ML training pipeline (ModelTrainer with
> OfflineFeatureEngineer, ModelValidator, ModelPublisher), ChartInk scanner
> HTTP integration (CSRF token, rate limiting, retry), GrpcFeedAdapter for
> feed-processor Subscribe/Unsubscribe RPCs, audit-log REST API with pagination
> and filtering, walk-forward Celery task delegation, async Alembic configuration,
> Indian Market Calendar (NSE holidays, expiry detection), position sizing
> (Kelly, risk parity, volatility-adjusted), IV surface (Newton-Raphson BSM),
> slippage models (volume-adjusted, Almgren-Chriss market impact), instruments
> table for F&O lot/tick/circuit data, LotSizeCheck and CircuitLimitCheck
> in Risk Layer 3, order latency waterfall, and historical data pipeline
> (download, gap detection, corporate action adjustment).
