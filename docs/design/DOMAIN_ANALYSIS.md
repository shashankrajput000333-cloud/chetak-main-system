# Chetak Trading Platform -- DDD Strategic Design Analysis

> **Version 1.1 (QCLAW)** | Domain-Driven Design | Subdomain Identification & Bounded Context Mapping | 2026-02-16

> [!CAUTION]
> **Corrections (2026-02-17):**
> - All `app/oms/` paths should read `src/oms/` — the directory was renamed.
> - PriceLevelTree/OrderList/SymbolBook are **planned but not implemented**.
> - Event Sourcing (`chetak-events`, `chetak-projections`) is **built but NOT integrated** into the live order path.
> - See [`docs/TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md) for accurate module paths.

> [!NOTE]
> **QCLAW v2.0 Addendum**: Two new shared packages added as DDD Shared Kernels: `chetak-events` (Event Sourcing write model) and `chetak-projections` (CQRS read model). These introduce a new `EventSourcingContext` bounded context spanning Pod 5 (OMS) and Pod 7 (Workers). See `SYSTEM_ARCHITECTURE.md` v3.0 for details.

---

## Document Control

| Version | Date       | Author           | Changes |
|---------|------------|------------------|---------|
| 1.0     | 2026-02-10 | System Architect | Initial DDD strategic design analysis of 10-pod trading platform |

**Companion Documents:**
- `SYSTEM_ARCHITECTURE.md` -- 10-pod topology, resource budgets, data flows
- `OMS_ARCHITECTURE.md` -- Order Management System detailed design
- `STRATEGY_ENGINE_ARCHITECTURE.md` -- Strategy Engine + Risk + ML Inference
- `STRATEGY_ORCHESTRATOR_ARCHITECTURE.md` -- Session lifecycle, subscription coordination
- `MARKET_DATA_FEED_ARCHITECTURE.md` -- Market Data Feed v1.6
- `WORKER_ARCHITECTURE.md` -- Workers + ML Training Pipeline
- `AI_ML_ARCHITECTURE.md` -- AI/ML Architecture (Feature Store, Model Registry, RL, AI Assistant)
- `IMPLEMENTATION_BLUEPRINT.md` -- File-by-file implementation spec
- `DOMAIN_GROUPING.md` -- Component-to-domain mapping, namespace refactoring, fitness functions

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Subdomain Map](#2-subdomain-map)
3. [Core Domains](#3-core-domains)
4. [Supporting Subdomains](#4-supporting-subdomains)
5. [Generic Subdomains](#5-generic-subdomains)
6. [Cohesion Assessment](#6-cohesion-assessment)
7. [Cross-Domain Cohesion Matrix](#7-cross-domain-cohesion-matrix)
8. [Low Cohesion Issues](#8-low-cohesion-issues)
9. [Bounded Context Map](#9-bounded-context-map)
10. [Context Integration Patterns](#10-context-integration-patterns)
11. [Linguistic Conflict Register](#11-linguistic-conflict-register)
12. [Recommendations](#12-recommendations)

---

## 1. Executive Summary

The Chetak Trading Platform is an algorithmic trading system for Indian equities (NSE/BSE) with a 10-pod Kubernetes architecture. This document applies DDD Strategic Design to identify subdomains, classify them by business value, assess internal cohesion, detect boundary issues, and map bounded contexts with their integration patterns.

### Domain at a Glance

| Classification | Count | Subdomains |
|---------------|-------|------------|
| **Core Domain** | 3 | Strategy Execution, Order Management, Market Data Ingestion |
| **Supporting Subdomain** | 5 | Strategy Orchestration, ML Intelligence, Simulation & Analysis, Broker Integration, Risk Management |
| **Generic Subdomain** | 4 | Identity & Access, Notifications & Alerts, Data Persistence, Observability & Monitoring |

### Key Finding

The platform exhibits **strong architectural alignment with domain boundaries** -- the 10-pod topology maps cleanly to bounded contexts. However, 4 issues require attention: the Strategy entity spans 3 contexts with different semantics, the Broker concept is split across 2 pods with overlapping responsibilities, Risk is layered across 2 pods without a unifying domain model, and the ML Feature computation is duplicated across Pod 6/Pod 7 with a fragile parity requirement.

---

## 2. Subdomain Map

```
┌─────────────────────────────────────────────────────────────────────────┐
│                     CHETAK TRADING PLATFORM                            │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    CORE DOMAINS (Competitive Advantage)          │   │
│  │                                                                   │   │
│  │  ┌─────────────────┐  ┌──────────────────┐  ┌───────────────┐   │   │
│  │  │ Market Data      │  │ Strategy         │  │ Order         │   │   │
│  │  │ Ingestion        │  │ Execution        │  │ Management    │   │   │
│  │  │                   │  │                    │  │               │   │   │
│  │  │ Tick, Symbol,     │  │ Strategy, Signal,  │  │ Order, Fill, │   │   │
│  │  │ Candle, Feed,     │  │ Position, Entry,   │  │ Book, Route, │   │   │
│  │  │ BrokerConnection  │  │ Portfolio, Stop    │  │ Slippage     │   │   │
│  │  │                   │  │                    │  │               │   │   │
│  │  │ Pod 4             │  │ Pod 6              │  │ Pod 5 (OMS)  │   │   │
│  │  └─────────────────┘  └──────────────────┘  └───────────────┘   │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │               SUPPORTING SUBDOMAINS (Business-Specific)         │   │
│  │                                                                   │   │
│  │  ┌────────────────┐  ┌────────────────┐  ┌──────────────────┐   │   │
│  │  │ Strategy       │  │ ML             │  │ Simulation &     │   │   │
│  │  │ Orchestration  │  │ Intelligence   │  │ Analysis         │   │   │
│  │  │                │  │                │  │                  │   │   │
│  │  │ Session,       │  │ Model, Feature,│  │ Backtest, Paper  │   │   │
│  │  │ Subscription,  │  │ Training,      │  │ Trade, Scanner,  │   │   │
│  │  │ Deployment     │  │ Inference, RL  │  │ VirtualPortfolio │   │   │
│  │  │                │  │                │  │                  │   │   │
│  │  │ Pod 5 (Orch)   │  │ Pod 6+7        │  │ Pod 8            │   │   │
│  │  └────────────────┘  └────────────────┘  └──────────────────┘   │   │
│  │                                                                   │   │
│  │  ┌────────────────┐  ┌────────────────┐                          │   │
│  │  │ Broker         │  │ Risk           │                          │   │
│  │  │ Integration    │  │ Management     │                          │   │
│  │  │                │  │                │                          │   │
│  │  │ BrokerAdapter, │  │ PreTradeCheck, │                          │   │
│  │  │ BrokerHealth,  │  │ KillSwitch,    │                          │   │
│  │  │ BrokerAuth     │  │ RateLimit,     │                          │   │
│  │  │                │  │ CapitalCheck   │                          │   │
│  │  │ Pod 4+5        │  │ Pod 5+6        │                          │   │
│  │  └────────────────┘  └────────────────┘                          │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │               GENERIC SUBDOMAINS (Could Be Outsourced)          │   │
│  │                                                                   │   │
│  │  ┌────────────────┐  ┌────────────────┐  ┌──────────────────┐   │   │
│  │  │ Identity &     │  │ Notifications  │  │ Observability &  │   │   │
│  │  │ Access         │  │ & Alerts       │  │ Monitoring       │   │   │
│  │  │                │  │                │  │                  │   │   │
│  │  │ User, JWT,     │  │ Telegram,      │  │ Prometheus,      │   │   │
│  │  │ RBAC, PIN      │  │ AlertManager,  │  │ Grafana, Loki,   │   │   │
│  │  │                │  │ Notification   │  │ Metrics, Health  │   │   │
│  │  │ Pod 5          │  │ Pod 5+10       │  │ Pod 10           │   │   │
│  │  └────────────────┘  └────────────────┘  └──────────────────┘   │   │
│  │                                                                   │   │
│  │  ┌────────────────┐                                               │   │
│  │  │ Data           │                                               │   │
│  │  │ Persistence    │                                               │   │
│  │  │                │                                               │   │
│  │  │ TimescaleDB,   │                                               │   │
│  │  │ Redis, Kafka   │                                               │   │
│  │  │                │                                               │   │
│  │  │ Pod 1+2+3      │                                               │   │
│  │  └────────────────┘                                               │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Core Domains

### 3.1 Market Data Ingestion

**Type**: Core Domain

**Ubiquitous Language**: tick, normalized tick, symbol, candle, feed, broker connection, subscription, binary codec, tiered dispatch, fast path, slow path, critical path

**Business Capability**: Ingest real-time market data from 4 Indian brokers (Fyers, Zerodha, Upstox, Shoonya), normalize into a canonical format, and dispatch to consumers at tiered latency levels. This is a competitive advantage because sub-millisecond tick delivery directly determines strategy execution quality.

**Key Concepts**:

| Concept | Type | Description |
|---------|------|-------------|
| `NormalizedTick` | Entity | Canonical tick with timestamp, symbol, LTP, volume, OHLC, broker source |
| `TickData` | Value Object | 40-byte binary-encoded tick (struct format) |
| `BrokerAdapter` | Service | Abstract adapter for each broker's WebSocket/API |
| `BrokerConnectionManager` | Service | Manages lifecycle of all 4 broker connections |
| `TieredDispatcher` | Service | Routes ticks to gRPC (critical), Redis (fast), Kafka (slow) |
| `BinaryTickCodec` | Service | Encodes/decodes 40-byte binary tick format |
| `TickServicer` | Service | gRPC server streaming ticks to Pod 6 |
| `BrokerHealth` | Value Object | Per-broker latency, error rate, connection state |
| `FeedConfig` | Value Object | Feed processor configuration |

**Pod**: Pod 4 (Market Data Feed)

**Dependencies**:
- → Pod 2 (Redis DB 1): XADD tick streams
- → Pod 3 (Kafka): market-data.ticks topic for Pod 7 persistence
- → Pod 6 (Engine): gRPC StreamTicks (critical path, <200us)
- ← Pod 5 (Orchestrator): gRPC TickService.Subscribe (add/remove symbols)
- ← External: 4 broker WebSocket APIs

**Cohesion Score**: **9/10**

| Dimension | Score | Justification |
|-----------|-------|---------------|
| Linguistic | 3/3 | All concepts share "market data" vocabulary |
| Usage | 3/3 | All concepts used together in tick pipeline |
| Data | 2/2 | Strong entity relationships (Tick → Symbol → Broker) |
| Change | 1/2 | Broker adapters change independently of codec (-1) |

---

### 3.2 Strategy Execution

**Type**: Core Domain

**Ubiquitous Language**: strategy, signal, position, entry, portfolio, trailing stop, kill switch, indicator, candle, condition, feature vector, model inference, order request, P&L, drawdown

**Business Capability**: Execute trading strategies in real-time by consuming market data, computing indicators, running ML inference, generating signals, managing positions, and publishing order requests. This is the primary competitive differentiator -- the quality of strategy execution directly determines P&L.

**Key Concepts**:

| Concept | Type | Description |
|---------|------|-------------|
| `BaseStrategy` | Entity (ABC) | Abstract strategy with `on_tick()`, `on_signal()` lifecycle |
| `Signal` | Value Object | BUY/SELL/HOLD signal with confidence and metadata |
| `Position` | Entity | Per-symbol/strategy position with entries, P&L, stops |
| `Entry` | Value Object | Single fill entry within a position |
| `PortfolioState` | Aggregate | Multi-strategy aggregate P&L and positions |
| `PositionManager` | Service | Per-strategy position tracking and P&L computation |
| `IndicatorEngine` | Service | Technical indicator computation (RSI, EMA, MACD, etc.) |
| `ConditionEvaluator` | Service | Composable condition evaluation for signal generation |
| `SignalAggregator` | Service | Combines rule-based and ML signals |
| `TrailingStopManager` | Service | Dynamic trailing stop management |
| `FeatureComputer` | Service | Real-time feature vector computation for ML |
| `ModelServer` | Service | In-process ML model serving (XGBoost/LightGBM) |
| `SignalScorer` | Service | Ensemble scoring combining multiple models |
| `OrderRequest` | Value Object | Immutable order request published to OMS |
| `OrderPublisher` | Service | Redis pub/sub publisher for orders |
| `StrategyExecutionEngine` | Service | Top-level orchestrator within Pod 6 |
| `PreTradeValidator` | Service | Layer 1-2 inline risk checks |
| `RealTimeMonitor` | Service | Continuous P&L and drawdown monitoring |
| `KillSwitch` | Service | 3-level emergency halt (strategy/engine/system) |

**Pod**: Pod 6 (Strategy Engine + Risk + ML Inference)

**Dependencies**:
- ← Pod 4 (Feed): gRPC StreamTicks (tick consumption)
- → Pod 5 (OMS): Redis `orders:new` (order publishing)
- ← Pod 5 (OMS): Redis `orders:fill` (fill consumption)
- ← Pod 2 (Redis DB 4): ML model loading
- ← Pod 2 (Redis DB 5): `oms:book:*` (order book state for ML features)
- → Pod 3 (Kafka): strategy.signals, risk.events (audit)
- ← Pod 5 (Orchestrator): gRPC Control Plane (deploy/undeploy commands)

**Cohesion Score**: **8/10**

| Dimension | Score | Justification |
|-----------|-------|---------------|
| Linguistic | 3/3 | Strong "strategy execution" vocabulary throughout |
| Usage | 3/3 | All concepts participate in the tick→signal→order pipeline |
| Data | 2/2 | Tight entity relationships (Strategy→Signal→Position→Order) |
| Change | 0/2 | ML inference and risk management change independently of strategy logic (-2) |

---

### 3.3 Order Management

**Type**: Core Domain

**Ubiquitous Language**: order, managed order, fill, order book, price level, bid, ask, spread, imbalance, slippage, routing, broker score, bracket order, cover order, GTT, paisa, order lifecycle, state machine, Layer 3 risk

**Business Capability**: Manage the complete order lifecycle from request to fill, including smart broker routing, fill tracking, slippage computation, advanced order types, and order book state publishing. This is a core domain because order execution quality directly impacts trading P&L and operational safety.

**Key Concepts**:

| Concept | Type | Description |
|---------|------|-------------|
| `ManagedOrder` | Entity | Order with full lifecycle (state machine: NEW→FILLED) |
| `FillRecord` | Value Object | Immutable fill with price, quantity, slippage |
| `SymbolBook` | Entity | Per-symbol order book (bid + ask PriceLevelTrees) |
| `PriceLevelTree` | Value Object | SortedDict mapping paisa price → OrderList |
| `OrderList` | Value Object | DLL of orders at a single price level |
| `BookManager` | Service | Manages all SymbolBooks |
| `OrderLifecycleManager` | Service | State machine for order transitions |
| `OrderRouter` | Service | Weighted broker selection (latency, cost, reliability) |
| `FillTracker` | Service | Fill deduplication, avg price, slippage |
| `SlippageMonitor` | Service | Per-fill slippage computation and alerts |
| `RiskLayer3` | Service | Rate limiting, capital check, broker health |
| `AdvancedOrderEngine` | Service | Bracket, Cover, GTT parent/child management |
| `BookPublisher` | Service | Publishes book state to Redis for ML features |
| `OMSGateway` | Service (ABC) | Separability interface (local or gRPC) |
| `OMSCore` | Service | Central coordinator wiring all OMS components |

**Pod**: Pod 5 (Backend API → OMS module, separable)

**Dependencies**:
- ← Pod 6 (Engine): Redis `orders:new` (order requests)
- → Pod 6 (Engine): Redis `orders:fill` (fill notifications)
- → Pod 2 (Redis DB 5): `oms:book:*` (book state snapshots)
- → Pod 3 (Kafka): order.events (audit trail for Pod 7)
- → External: 4 broker APIs (order submission, cancel, modify)
- ← Pod 1 (TimescaleDB): orders, fills, positions tables

**Cohesion Score**: **9/10**

| Dimension | Score | Justification |
|-----------|-------|---------------|
| Linguistic | 3/3 | Distinct "order management" vocabulary |
| Usage | 3/3 | All concepts participate in the order lifecycle |
| Data | 2/2 | Tight relationships (Order→Fill→Book→Route) |
| Change | 1/2 | Routing logic changes independently of book structure (-1) |

---

## 4. Supporting Subdomains

### 4.1 Strategy Orchestration

**Type**: Supporting Subdomain

**Ubiquitous Language**: session, strategy session, subscription, deployment, broker selection, cost estimation, quiescence, strategy lifecycle

**Business Capability**: Manages strategy deployment lifecycle -- accepting user requests, coordinating symbol subscriptions with the Feed Processor, selecting optimal brokers, deploying strategies to the Engine, and managing graceful shutdown with order quiescence.

**Key Concepts**:

| Concept | Type | Description |
|---------|------|-------------|
| `StrategySession` | Entity | Deployment session with subscriptions, costs, state |
| `SubscriptionCoordinator` | Service | Manages Feed Processor symbol subscriptions |
| `BrokerSelector` | Service | Cost-based broker selection for new strategies |
| `StrategyManager` | Service | Session lifecycle (deploy, pause, undeploy) |
| `CostEstimator` | Value Object | Per-symbol broker cost estimation |

**Pod**: Pod 5 (Backend API → Orchestrator module)

**Dependencies**:
- → Pod 4 (Feed): gRPC TickService.Subscribe (symbol management)
- → Pod 6 (Engine): gRPC Control Plane (deploy/undeploy)
- → Pod 5 (OMS): OMSGateway (quiescence check during undeploy)
- ← Pod 9 (Frontend): REST API (user-initiated deployments)
- → Pod 1 (TimescaleDB): strategy configs, session state

**Cohesion Score**: **8/10**

| Dimension | Score | Justification |
|-----------|-------|---------------|
| Linguistic | 3/3 | Distinct "orchestration/deployment" vocabulary |
| Usage | 2/3 | BrokerSelector used at deploy time only (-1) |
| Data | 2/2 | Session→Subscription→Strategy relationships |
| Change | 1/2 | Subscription logic changes with Feed Processor API (-1) |

---

### 4.2 ML Intelligence

**Type**: Supporting Subdomain

**Ubiquitous Language**: model, feature, feature vector, training, inference, champion, challenger, shadow, walk-forward, Monte Carlo, hyperparameter, drift, retraining, feature store, model registry, reinforcement learning, ONNX

**Business Capability**: Provides machine learning capabilities for strategy signal enhancement -- training models on historical data, managing model lifecycle (shadow → canary → production), computing features, detecting feature drift, and serving inference in real-time.

**Key Concepts**:

| Concept | Type | Description |
|---------|------|-------------|
| `FeatureDefinition` | Value Object | Feature spec (name, index, formula, bounds) |
| `FeatureRegistry` | Service | Shared feature definitions (Pod 6 + Pod 7 parity) |
| `FeatureComputer` | Service | Online real-time feature computation (Pod 6) |
| `OfflineFeatureEngineer` | Service | Batch feature computation from history (Pod 7) |
| `ModelTrainer` | Service | XGBoost/LightGBM/LSTM/Transformer training |
| `RLAgentTrainer` | Service | Reinforcement learning (PPO, A2C, SAC) |
| `RegisteredModel` | Entity | Model with version, metrics, alias |
| `ModelPublisher` | Service | Publishes trained models to Redis DB 4 |
| `ModelServer` | Service | In-process model inference (Pod 6) |
| `ShadowPredictor` | Service | Background prediction comparison |
| `ABTestRouter` | Service | Canary traffic routing |
| `FeatureDriftMonitor` | Service | PSI-based drift detection |
| `HyperparameterOptimizer` | Service | Optuna multi-objective optimization |
| `MonteCarloSimulator` | Service | Robustness validation |
| `WalkForwardValidator` | Service | Time-series cross-validation |
| `StrategyAssistant` | Service | LLM-powered AI assistant |

**Pods**: Pod 7 (Training, offline) + Pod 6 (Inference, online)

**Dependencies**:
- ← Pod 1 (TimescaleDB): historical data, feature tables
- → Pod 2 (Redis DB 4): model artifacts, feature cache
- ← Pod 3 (Kafka): market-data.ticks, order.events (training data)
- → Pod 6 (inference): in-process model loading

**Cohesion Score**: **7/10**

| Dimension | Score | Justification |
|-----------|-------|---------------|
| Linguistic | 3/3 | Distinct ML/AI vocabulary |
| Usage | 2/3 | Training and inference have different runtime patterns (-1) |
| Data | 1/2 | Feature parity requirement creates fragile coupling (-1) |
| Change | 1/2 | Training pipeline evolves independently of inference (-1) |

---

### 4.3 Simulation & Analysis

**Type**: Supporting Subdomain

**Ubiquitous Language**: backtest, paper trading, virtual portfolio, virtual position, scanner, screen, historical replay, trade log, performance metrics, Sharpe ratio, drawdown, win rate

**Business Capability**: Enables strategy validation before live deployment through historical backtesting, paper trading simulation, and market scanning. Critical for risk management but does not directly execute live trades.

**Key Concepts**:

| Concept | Type | Description |
|---------|------|-------------|
| `BacktestEngine` | Service | Historical data replay engine |
| `BacktestConfig` | Value Object | Backtest parameters (dates, capital, strategy) |
| `BacktestResult` | Value Object | Results with metrics (Sharpe, drawdown, trades) |
| `Trade` | Entity | Single round-trip trade record |
| `PaperTradingEngine` | Service | Simulated execution with virtual fills |
| `VirtualPosition` | Entity | Simulated position |
| `VirtualPortfolio` | Aggregate | Paper trading portfolio state |
| `ChartinkScanner` | Service | External Chartink API integration |
| `TechnicalScreener` | Service | Technical screening engine |
| `ScanResult` | Value Object | Scan result with matching symbols |

**Pod**: Pod 8 (Simulation & Analysis)

**Dependencies**:
- ← Pod 1 (TimescaleDB): historical tick/OHLCV data (read-only)
- ← Pod 2 (Redis): tick streams (paper trading real-time feed)
- ← Pod 5 (Backend): REST API proxy (frontend access)

**Cohesion Score**: **7/10**

| Dimension | Score | Justification |
|-----------|-------|---------------|
| Linguistic | 2/3 | Backtest and Scanner vocabularies are distinct (-1) |
| Usage | 2/3 | Backtest and Scanner rarely used together (-1) |
| Data | 2/2 | Both consume historical data |
| Change | 1/2 | Scanner depends on external APIs; backtest is self-contained (-1) |

---

### 4.4 Broker Integration

**Type**: Supporting Subdomain

**Ubiquitous Language**: broker adapter, broker health, circuit breaker, failover, authentication, OAuth, API key, WebSocket connection, reconnection, version manager

**Business Capability**: Provides a uniform abstraction over 4 Indian broker APIs for both market data ingestion and order execution. Business-specific (Indian broker APIs are unique) but not a competitive differentiator.

**Key Concepts**:

| Concept | Type | Description |
|---------|------|-------------|
| `BaseBroker` | Entity (ABC) | Abstract broker interface for order operations |
| `BrokerAdapterBase` | Entity (ABC) | Abstract adapter for market data WebSockets |
| `FyersBroker/Adapter` | Service | Fyers implementation (data + orders) |
| `ZerodhaBroker/Adapter` | Service | Zerodha implementation |
| `UpstoxBroker/Adapter` | Service | Upstox implementation |
| `ShoonyaBroker/Adapter` | Service | Shoonya implementation |
| `BrokerFactory` | Service | Broker instance creation |
| `BrokerConnectionManager` | Service | WebSocket lifecycle management |
| `BrokerHealth` | Value Object | Per-broker health scoring |
| `BrokerCredentials` | Value Object | Encrypted broker authentication |
| `BrokerVersionManager` | Service | API version tracking |

**Pods**: Pod 4 (data adapters) + Pod 5 (order adapters)

**Dependencies**:
- → External: 4 broker APIs (Fyers, Zerodha, Upstox, Shoonya)
- ← Pod 1 (TimescaleDB): broker_credentials table
- ← Pod 7 (Celery): token refresh tasks

**Cohesion Score**: **6/10**

| Dimension | Score | Justification |
|-----------|-------|---------------|
| Linguistic | 2/3 | "Broker" is shared vocabulary but split by data vs orders (-1) |
| Usage | 1/3 | Data adapters (Pod 4) and order adapters (Pod 5) operate independently (-2) |
| Data | 2/2 | Shared credentials and health state |
| Change | 1/2 | Individual broker APIs change at different cadences (-1) |

---

### 4.5 Risk Management

**Type**: Supporting Subdomain

**Ubiquitous Language**: pre-trade check, kill switch, rate limit, capital check, position limit, drawdown threshold, market hours, protection level, circuit breaker, risk rejection

**Business Capability**: Layered defence-in-depth risk system that prevents catastrophic losses. Layer 1-2 (pre-trade, real-time monitoring) runs inline in the Engine; Layer 3 (rate limiting, capital) runs in the OMS as the last gate before broker submission.

**Key Concepts**:

| Concept | Type | Description |
|---------|------|-------------|
| `PreTradeValidator` | Service | Layer 1: inline pre-trade checks (Pod 6) |
| `RealTimeMonitor` | Service | Layer 2: continuous P&L/drawdown (Pod 6) |
| `KillSwitch` | Service | 3-level emergency halt (Pod 6) |
| `RiskLayer3` | Service | Rate limiting, capital, broker health (Pod 5 OMS) |
| `RiskCheckResult` | Value Object | Pass/fail with reason |
| `ProtectionLevel` | Enum | INFO, WARNING, BLOCK, EMERGENCY |
| `EnhancedProtectionSystem` | Service | Legacy unified protection (Pod 5 backend) |

**Pods**: Pod 6 (Layer 1-2) + Pod 5 OMS (Layer 3)

**Dependencies**:
- ← Pod 6 (Engine): strategy state, position data
- ← Pod 5 (OMS): order rate, capital, broker health
- → Pod 3 (Kafka): risk.events (audit)
- → Pod 10 (Monitoring): risk metrics and alerts

**Cohesion Score**: **6/10**

| Dimension | Score | Justification |
|-----------|-------|---------------|
| Linguistic | 2/3 | Shared "risk" vocabulary but split by layer (-1) |
| Usage | 1/3 | Layer 1-2 and Layer 3 execute in different pods at different times (-2) |
| Data | 2/2 | Both consume position and order data |
| Change | 1/2 | Layers evolve independently (engine risk vs OMS risk) (-1) |

---

## 5. Generic Subdomains

### 5.1 Identity & Access

**Type**: Generic Subdomain

**Ubiquitous Language**: user, JWT, refresh token, PIN, API key, RBAC, role, admin, trader, viewer, session

**Business Capability**: Standard authentication and authorization. JWT-based auth with PIN re-authentication for sensitive operations (order placement). Could use an off-the-shelf identity provider.

**Key Concepts**: `User`, `Token`, `Role`, `SecurityMiddleware`, `RateLimitMiddleware`

**Pod**: Pod 5 (Backend API)

**Cohesion Score**: **8/10** (well-contained, standard patterns)

---

### 5.2 Notifications & Alerts

**Type**: Generic Subdomain

**Ubiquitous Language**: notification, alert, telegram, webhook, AlertManager, severity, channel

**Business Capability**: Deliver trading alerts and system notifications via Telegram and Grafana AlertManager. Standard notification functionality.

**Key Concepts**: `NotificationService`, `TelegramBot`, `Alert`, `AlertManagerWebhook`

**Pods**: Pod 5 (Telegram integration) + Pod 10 (AlertManager)

**Cohesion Score**: **7/10** (split across pods, but common purpose)

---

### 5.3 Data Persistence

**Type**: Generic Subdomain

**Ubiquitous Language**: TimescaleDB, Redis, Kafka, hypertable, compression, topic, partition, stream, cache, multi-DB

**Business Capability**: Infrastructure-level data storage and messaging. Standard database, cache, and message queue operations.

**Key Concepts**: `TimescaleDB`, `Redis` (multi-DB), `Kafka` (KRaft), `HistoricalWriter`, `CacheManager`

**Pods**: Pod 1 (TimescaleDB), Pod 2 (Redis), Pod 3 (Kafka)

**Cohesion Score**: **5/10** (3 different technologies with different operational characteristics)

---

### 5.4 Observability & Monitoring

**Type**: Generic Subdomain

**Ubiquitous Language**: metric, counter, histogram, gauge, dashboard, alert rule, log, trace, health check, readiness, liveness

**Business Capability**: Standard monitoring stack. Prometheus metrics, Grafana dashboards, Loki logs, AlertManager alerts.

**Key Concepts**: `Prometheus`, `Grafana`, `Loki`, `Promtail`, `AlertManager`, health endpoints

**Pod**: Pod 10 (Monitoring all-in-one)

**Cohesion Score**: **8/10** (well-contained monitoring stack)

---

## 6. Cohesion Assessment

### Summary Table

| # | Subdomain | Type | Linguistic | Usage | Data | Change | **Total** |
|---|-----------|------|-----------|-------|------|--------|-----------|
| 1 | Market Data Ingestion | Core | 3 | 3 | 2 | 1 | **9/10** |
| 2 | Strategy Execution | Core | 3 | 3 | 2 | 0 | **8/10** |
| 3 | Order Management | Core | 3 | 3 | 2 | 1 | **9/10** |
| 4 | Strategy Orchestration | Supporting | 3 | 2 | 2 | 1 | **8/10** |
| 5 | ML Intelligence | Supporting | 3 | 2 | 1 | 1 | **7/10** |
| 6 | Simulation & Analysis | Supporting | 2 | 2 | 2 | 1 | **7/10** |
| 7 | Broker Integration | Supporting | 2 | 1 | 2 | 1 | **6/10** |
| 8 | Risk Management | Supporting | 2 | 1 | 2 | 1 | **6/10** |
| 9 | Identity & Access | Generic | 3 | 2 | 2 | 1 | **8/10** |
| 10 | Notifications & Alerts | Generic | 2 | 2 | 2 | 1 | **7/10** |
| 11 | Data Persistence | Generic | 1 | 1 | 2 | 1 | **5/10** |
| 12 | Observability & Monitoring | Generic | 3 | 2 | 2 | 1 | **8/10** |

**Legend**: 8-10 High Cohesion, 5-7 Medium Cohesion, 0-4 Low Cohesion

---

## 7. Cross-Domain Cohesion Matrix

| Domain A | Domain B | Coupling | Issue | Integration Pattern | Recommendation |
|----------|----------|----------|-------|---------------------|----------------|
| Strategy Execution | Order Management | 3/10 | Proper: Redis pub/sub | Published Language (Redis binary) | Current design is correct |
| Strategy Execution | Market Data | 2/10 | Proper: gRPC streaming | Open Host Service (gRPC) | Current design is correct |
| Strategy Execution | ML Intelligence | 7/10 | **High**: FeatureComputer + ModelServer co-located in Pod 6 | Shared Kernel | Consider anti-corruption layer |
| Strategy Execution | Risk Management | 8/10 | **High**: PreTradeValidator + KillSwitch inline in Engine | Shared Kernel | Intentional by design (latency) |
| Order Management | Broker Integration | 6/10 | **Medium**: OMS depends on BaseBroker adapters | Customer/Supplier | Define explicit broker contract |
| Order Management | Risk Management | 5/10 | **Medium**: RiskLayer3 embedded in OMS | Shared Kernel | Intentional by design (last gate) |
| Strategy Orchestration | Strategy Execution | 4/10 | Proper: gRPC Control Plane | Customer/Supplier | Current design is correct |
| Strategy Orchestration | Market Data | 3/10 | Proper: gRPC TickService.Subscribe | Customer/Supplier | Current design is correct |
| ML Intelligence (Training) | ML Intelligence (Inference) | 6/10 | **Medium**: Feature parity fragile coupling | Shared Kernel (FeatureRegistry) | Strengthen parity verification |
| Simulation | Strategy Execution | 4/10 | Proper: Strategy code reuse, different execution context | Conformist | Pod 8 conforms to Pod 6 strategy interface |

---

## 8. Low Cohesion Issues

### Priority: High

**Issue H1: Broker Integration Split Across 2 Pods**

- **Location**: Pod 4 (`BrokerAdapterBase` for data) vs Pod 5 (`BaseBroker` for orders)
- **Problem**: Two different abstract interfaces for the same broker. `FyersAdapter` (Pod 4) and `FyersBroker` (Pod 5) both interact with the Fyers API but have separate authentication, health tracking, and reconnection logic.
- **Concepts**: BrokerAdapter, BaseBroker, BrokerHealth, BrokerCredentials
- **Cohesion**: 6/10
- **Impact**: Duplicate credential management, inconsistent health scoring, double reconnection logic
- **Recommendation**: Create a **Shared Kernel** `broker-common` package with:
  - Unified `BrokerCredentials` and authentication
  - Shared `BrokerHealth` scoring
  - Common reconnection/circuit breaker logic
  - Pod-specific adapters for data vs order operations

---

**Issue H2: ML Feature Computation Parity Fragility**

- **Location**: Pod 6 `FeatureComputer` (online) vs Pod 7 `OfflineFeatureEngineer` (offline)
- **Problem**: Both pods must produce **byte-identical** feature vectors from the same `FeatureRegistry`. Any divergence causes training-serving skew, silently degrading model accuracy. The parity check (`verify_parity()`) is a runtime assertion, not a compile-time guarantee.
- **Concepts**: FeatureDefinition, FeatureRegistry, FeatureComputer, OfflineFeatureEngineer
- **Cohesion**: 7/10 within ML domain, but fragile cross-pod coupling
- **Impact**: Silent model accuracy degradation if features drift
- **Recommendation**:
  - Extract `FeatureRegistry` + `FeatureComputer` into a **shared Python package** (`chetak-features`) versioned and installed in both Pod 6 and Pod 7
  - Add CI pipeline that runs parity tests on every change to the shared package
  - Feature vectors should be immutable (append-only index scheme, never reorder)

---

**Issue H3: Risk Management Scattered Across 2 Pods Without Unified Model**

- **Location**: Pod 6 (`PreTradeValidator`, `RealTimeMonitor`, `KillSwitch`) vs Pod 5 OMS (`RiskLayer3`)
- **Problem**: Risk checks are intentionally split for latency reasons (Layer 1-2 must be inline), but there is no unified `RiskPolicy` model that describes the full risk envelope. Each layer defines its own thresholds independently.
- **Concepts**: PreTradeValidator, RealTimeMonitor, KillSwitch, RiskLayer3, ProtectionLevel
- **Cohesion**: 6/10
- **Impact**: Risk thresholds can become inconsistent (e.g., Engine allows 50 orders/sec but OMS rate-limits at 10/sec)
- **Recommendation**:
  - Create a **shared `RiskPolicy` configuration** in TimescaleDB that both Pod 6 and Pod 5 read
  - Define risk levels (strategy-level, engine-level, system-level) centrally
  - Both pods reload risk config periodically (every 60s) from the same source
  - Log all risk decisions to a unified `risk.events` Kafka topic for cross-layer audit

---

### Priority: Medium

**Issue M1: "Strategy" Entity Has 3 Different Meanings**

- **Location**: Pod 5 Orchestrator (`StrategySession`), Pod 6 Engine (`BaseStrategy` subclass), Pod 8 Simulation (reused `BaseStrategy`)
- **Problem**: "Strategy" means different things in each context:
  - **Orchestrator**: Deployment session with subscriptions and broker costs
  - **Engine**: Executable code with `on_tick()` and `on_signal()` callbacks
  - **Simulation**: Same executable code but in a replay/simulated environment
- **Concepts**: StrategySession, BaseStrategy, StrategyConfig
- **Cohesion**: N/A (cross-domain linguistic conflict)
- **Impact**: Confusion when discussing "strategy" across teams. "Deploy a strategy" vs "run a strategy" vs "backtest a strategy" are fundamentally different operations.
- **Recommendation**:
  - **Orchestrator context**: Use "StrategyDeployment" or "DeploymentSession" explicitly
  - **Engine context**: Keep "Strategy" (this is the primary meaning)
  - **Simulation context**: Use "BacktestRun" or "SimulationSession" when referring to the execution context
  - Document these distinctions in the shared glossary

---

**Issue M2: "Order" Transforms Across Contexts Without Explicit Translation**

- **Location**: Pod 6 (`OrderRequest`) → Pod 5 OMS (`ManagedOrder`)
- **Problem**: An `OrderRequest` (immutable, pre-risk) from Pod 6 becomes a `ManagedOrder` (mutable, post-risk) in Pod 5. This is a valid domain transformation, but there is no explicit **Anti-Corruption Layer** documenting the translation.
- **Concepts**: OrderRequest, ManagedOrder, OrderState
- **Cohesion**: N/A (cross-context translation)
- **Impact**: Low (currently well-handled via Redis serialization), but could cause confusion if new developers add fields to one side without updating the other
- **Recommendation**:
  - Add an explicit `OrderTranslator` or `OrderMapper` in OMS that documents the transformation
  - Proto definition in `oms_service.proto` already serves as a contract -- reference it in code comments

---

**Issue M3: Simulation Pod Reuses Live Strategy Code Without Isolation Guarantee**

- **Location**: Pod 8 reuses `BaseStrategy` from Pod 6
- **Problem**: Backtesting and paper trading reuse the same strategy code, which is correct, but there's no compile-time guarantee that Pod 8 cannot accidentally import live trading components (e.g., `OrderPublisher`, `GrpcTickConsumer`).
- **Concepts**: BaseStrategy, BacktestEngine, PaperTradingEngine
- **Cohesion**: 7/10 (correct reuse, weak isolation)
- **Impact**: A bug in Pod 8 could theoretically publish a real order if it imports the wrong module
- **Recommendation**:
  - Extract `BaseStrategy` + `IndicatorEngine` into a **shared `chetak-strategies` package** that does NOT include communication modules
  - Pod 6 imports `chetak-strategies` + adds communication
  - Pod 8 imports `chetak-strategies` + adds simulation adapters

---

### Priority: Low

**Issue L1: Notification Split Across Pods**

- **Location**: Pod 5 (`NotificationService`, `TelegramBot`) + Pod 10 (`AlertManager`)
- **Problem**: Two notification systems: application-level (Telegram) and infrastructure-level (AlertManager). Different vocabularies and different delivery mechanisms.
- **Recommendation**: Acceptable for now. Consider unified notification gateway in V2 if notification channels multiply.

---

## 9. Bounded Context Map

### 9.1 MarketDataContext

**Contains Subdomains**: Market Data Ingestion (Core)

**Ubiquitous Language**:
- **Tick**: A single price/volume update from a broker WebSocket
- **NormalizedTick**: Canonical tick format with broker-agnostic fields
- **Symbol**: Tradable instrument identified by exchange token and trading symbol
- **Feed**: Real-time data stream from a broker connection
- **Subscription**: Active request to receive ticks for specific symbols

**Integration Requirements**:
- Publishes to: StrategyExecutionContext via gRPC streaming (Open Host Service)
- Publishes to: DataPersistenceContext via Kafka (Published Language)
- Publishes to: DataPersistenceContext via Redis XADD (fast path)
- Consumes from: StrategyOrchestrationContext via gRPC (subscription management)

**Implementation**: Pod 4 (single service)

---

### 9.2 StrategyExecutionContext

**Contains Subdomains**: Strategy Execution (Core), Risk Management Layer 1-2 (Supporting)

**Ubiquitous Language**:
- **Strategy**: Executable trading logic with `on_tick()` and `on_signal()` callbacks
- **Signal**: BUY/SELL/HOLD output from strategy logic + ML scoring
- **Position**: Current holdings per symbol with P&L and trailing stops
- **KillSwitch**: Emergency halt mechanism (strategy/engine/system levels)

**Integration Requirements**:
- Consumes from: MarketDataContext via gRPC (tick stream)
- Publishes to: OrderManagementContext via Redis pub/sub (order requests)
- Consumes from: OrderManagementContext via Redis pub/sub (fills)
- Consumes from: MLIntelligenceContext via Redis (model artifacts)
- Controlled by: StrategyOrchestrationContext via gRPC (deploy/undeploy)

**Implementation**: Pod 6

---

### 9.3 OrderManagementContext

**Contains Subdomains**: Order Management (Core), Risk Management Layer 3 (Supporting)

**Ubiquitous Language**:
- **Order**: Managed order with lifecycle state machine (NEW→FILLED)
- **Fill**: Confirmed execution from broker (price, quantity, slippage)
- **Book**: Per-symbol order book with bid/ask price levels
- **Routing**: Weighted broker selection based on latency/cost/reliability
- **Paisa**: Integer price unit (1 paisa = ₹0.01)

**Integration Requirements**:
- Consumes from: StrategyExecutionContext via Redis pub/sub (order requests)
- Publishes to: StrategyExecutionContext via Redis pub/sub (fills, acks)
- Publishes to: DataPersistenceContext via Kafka (order events audit)
- Publishes to: StrategyExecutionContext via Redis (book state snapshots)
- Calls: BrokerIntegrationContext (broker order APIs)

**Implementation**: Pod 5 (OMS module, separable via OMSGateway)

---

### 9.4 StrategyOrchestrationContext

**Contains Subdomains**: Strategy Orchestration (Supporting)

**Ubiquitous Language**:
- **Session**: Strategy deployment lifecycle with subscriptions and costs
- **Deployment**: Act of activating a strategy with broker and symbol assignments
- **Subscription**: Active symbol feed request to Market Data Feed
- **Quiescence**: Waiting for all pending orders to complete before undeploying

**Integration Requirements**:
- Controls: MarketDataContext via gRPC (add/remove subscriptions)
- Controls: StrategyExecutionContext via gRPC (deploy/undeploy strategies)
- Uses: OrderManagementContext via OMSGateway (quiescence checks)
- Consumes from: IdentityContext (user authentication for API)

**Implementation**: Pod 5 (Orchestrator module)

---

### 9.5 MLIntelligenceContext

**Contains Subdomains**: ML Intelligence (Supporting)

**Ubiquitous Language**:
- **Model**: Trained ML artifact with version, metrics, and alias (champion/challenger)
- **Feature**: Computed input to ML model (RSI, momentum, spread, etc.)
- **Training**: Offline model fitting on historical data
- **Inference**: Real-time prediction from loaded model
- **Drift**: Statistical shift in feature distribution (PSI metric)

**Integration Requirements**:
- Publishes to: StrategyExecutionContext via Redis DB 4 (model artifacts)
- Consumes from: DataPersistenceContext via Kafka/TimescaleDB (training data)
- Shared Kernel: FeatureRegistry (must maintain byte-identical parity across training and inference)

**Implementation**: Pod 7 (training) + Pod 6 (inference, co-located with StrategyExecutionContext)

**Note**: This context intentionally spans two pods. The FeatureRegistry shared kernel is the critical coupling point.

---

### 9.6 SimulationContext

**Contains Subdomains**: Simulation & Analysis (Supporting)

**Ubiquitous Language**:
- **Backtest**: Historical strategy execution with recorded metrics
- **PaperTrade**: Simulated live execution without real broker orders
- **Scanner**: Market screening for strategy entry candidates

**Integration Requirements**:
- Consumes from: DataPersistenceContext (historical data, read-only)
- Conformist to: StrategyExecutionContext (reuses BaseStrategy interface)
- Exposed via: StrategyOrchestrationContext (API proxy for frontend)

**Implementation**: Pod 8 (isolated from live trading -- Design Principle: Pod 6 and Pod 8 never share CPU)

---

### 9.7 BrokerIntegrationContext

**Contains Subdomains**: Broker Integration (Supporting)

**Ubiquitous Language**:
- **Adapter**: Broker-specific implementation of a standard interface
- **Health**: Per-broker availability and latency scoring
- **Circuit Breaker**: Automatic failover when broker degrades

**Integration Requirements**:
- Consumed by: MarketDataContext (data adapters in Pod 4)
- Consumed by: OrderManagementContext (order adapters in Pod 5)
- Shared Kernel: BrokerCredentials, BrokerHealth

**Implementation**: Split across Pod 4 (data) + Pod 5 (orders). Shared credential and health state in Redis/TimescaleDB.

---

### 9.8 IdentityContext

**Contains Subdomains**: Identity & Access (Generic)

**Ubiquitous Language**: User, Token, Role, Permission, Session

**Integration Requirements**: Consumed by all API-facing contexts (Orchestration, Order Management) via JWT middleware.

**Implementation**: Pod 5 (Backend API auth module)

---

### 9.9 DataPersistenceContext

**Contains Subdomains**: Data Persistence (Generic)

**Ubiquitous Language**: Table, Topic, Stream, Cache, Database

**Integration Requirements**: Consumed by all contexts for storage.

**Implementation**: Pod 1 (TimescaleDB), Pod 2 (Redis), Pod 3 (Kafka)

---

### 9.10 ObservabilityContext

**Contains Subdomains**: Observability & Monitoring (Generic), Notifications & Alerts (Generic)

**Ubiquitous Language**: Metric, Dashboard, Alert, Log, Health

**Integration Requirements**: Consumed from all contexts via Prometheus scraping and Loki log ingestion.

**Implementation**: Pod 10 (Prometheus + Grafana + Loki + AlertManager)

---

## 10. Context Integration Patterns

```
┌──────────────────────────────────────────────────────────────────────┐
│                     CONTEXT MAP                                      │
│                                                                      │
│  ┌────────────┐   gRPC stream    ┌─────────────────┐                │
│  │ MarketData │ ═══════════════> │ StrategyExecution│                │
│  │  Context   │  (Open Host)     │    Context       │                │
│  └─────┬──────┘                  └────┬──────┬──────┘                │
│        │                              │      │                       │
│        │ gRPC sub                     │      │ Redis pub/sub         │
│        │ (Customer/                   │      │ (Published            │
│        │  Supplier)                   │      │  Language)            │
│        │                              │      │                       │
│  ┌─────┴──────┐   gRPC ctrl    ┌────┴──────┴──────┐                │
│  │ Strategy   │ <═════════════ │ OrderManagement  │                │
│  │Orchestration│ ═════════════> │    Context       │                │
│  │  Context   │  OMSGateway     └────────┬─────────┘                │
│  └────────────┘  (Customer/              │                           │
│                   Supplier)              │ Broker APIs               │
│                                          │ (Customer/Supplier)       │
│                                          │                           │
│                                   ┌──────┴─────────┐                │
│                                   │  Broker        │                │
│                                   │ Integration    │                │
│                                   │  Context       │                │
│                                   └────────────────┘                │
│                                                                      │
│  ┌────────────┐  Kafka/DB  ┌─────────────────┐                     │
│  │    ML      │ <═══════   │ DataPersistence  │                     │
│  │Intelligence│  (Conformist)│    Context      │                     │
│  │  Context   │ ═══════>   └─────────────────┘                     │
│  └────────────┘ Redis DB 4                                          │
│       ↕ Shared Kernel (FeatureRegistry)                             │
│                                                                      │
│  ┌────────────┐  Conformist ┌─────────────────┐                    │
│  │ Simulation │ ──────────> │ StrategyExecution│                    │
│  │  Context   │  (reuses    │    Context       │                    │
│  └────────────┘  BaseStrategy)                                      │
│                                                                      │
│  ┌────────────┐  JWT middleware  ┌──────────────┐                   │
│  │ Identity   │ ═══════════════> │ All API      │                   │
│  │  Context   │  (Open Host)     │ Contexts     │                   │
│  └────────────┘                  └──────────────┘                   │
│                                                                      │
│  ┌────────────┐  Prometheus scrape  ┌──────────────┐                │
│  │Observability│ <════════════════  │ All Contexts │                │
│  │  Context   │  (Conformist)       └──────────────┘                │
│  └────────────┘                                                      │
│                                                                      │
│  Legend:  ═══> Customer/Supplier   ───> Conformist                  │
│           Shared Kernel (↕)   Open Host Service (OHS)               │
└──────────────────────────────────────────────────────────────────────┘
```

### Integration Pattern Summary

| Upstream Context | Downstream Context | Pattern | Protocol | Latency |
|-----------------|-------------------|---------|----------|---------|
| MarketData | StrategyExecution | Open Host Service | gRPC streaming | <200us |
| StrategyExecution | OrderManagement | Published Language | Redis pub/sub (binary) | <1ms |
| OrderManagement | StrategyExecution | Published Language | Redis pub/sub (binary) | <1ms |
| StrategyOrchestration | MarketData | Customer/Supplier | gRPC unary | <100ms |
| StrategyOrchestration | StrategyExecution | Customer/Supplier | gRPC unary | <100ms |
| StrategyOrchestration | OrderManagement | Customer/Supplier | OMSGateway (in-process/gRPC) | <5ms |
| OrderManagement | BrokerIntegration | Customer/Supplier | Broker API (HTTP/WS) | 50-200ms |
| MLIntelligence | StrategyExecution | Shared Kernel | Redis DB 4 (model load) + FeatureRegistry | <1ms |
| MarketData | DataPersistence | Published Language | Kafka (async) | <10ms |
| OrderManagement | DataPersistence | Published Language | Kafka (async) | <10ms |
| Simulation | StrategyExecution | Conformist | Shared BaseStrategy interface | N/A |
| Identity | All API contexts | Open Host Service | JWT middleware | <1ms |
| All contexts | Observability | Conformist | Prometheus scrape + Loki push | N/A |

---

## 11. Linguistic Conflict Register

| Term | Context A | Meaning in A | Context B | Meaning in B | Resolution |
|------|-----------|-------------|-----------|-------------|------------|
| **Strategy** | StrategyOrchestration | Deployment session with subscriptions, costs, broker assignment | StrategyExecution | Executable code with `on_tick()`, `on_signal()` callbacks | Use "StrategyDeployment" / "DeploymentSession" in Orchestration context |
| **Strategy** | StrategyExecution | Live executable with real orders | Simulation | Same code but replaying historical data | Use "BacktestRun" / "SimulationSession" in Simulation context |
| **Order** | StrategyExecution | `OrderRequest` -- immutable, pre-risk-check signal-derived intent | OrderManagement | `ManagedOrder` -- mutable entity with lifecycle state machine | Valid domain transformation. Add explicit `OrderMapper` documenting translation. |
| **Position** | StrategyExecution | Per-strategy live position with P&L, entries, trailing stops | OrderManagement / Backend API | Aggregated read-only snapshot for frontend display | Use "PositionSnapshot" in API/frontend context |
| **Risk** | StrategyExecution | Inline pre-trade validation + real-time P&L monitoring (Layer 1-2) | OrderManagement | Rate limiting + capital check + broker health (Layer 3) | Use "PreTradeRisk" (Engine) vs "OrderRisk" (OMS). Unified `RiskPolicy` config. |
| **Model** | MLIntelligence (Training) | `TrainedModel` -- trained artifact with metrics, version | MLIntelligence (Inference) | `LoadedModel` / `ModelServer` -- deserialized in-memory model for prediction | Valid lifecycle stage. Clear in code via `RegisteredModel` → `LoadedModel`. |
| **Feature** | MLIntelligence (Training) | Batch-computed feature from historical data (OfflineFeatureEngineer) | MLIntelligence (Inference) | Real-time feature computed from live ticks (FeatureComputer) | Must be identical. Shared `FeatureRegistry` enforces parity. |
| **Session** | StrategyOrchestration | `StrategySession` -- deployment lifecycle with subscriptions | Identity | HTTP session / Redis session state | Different domains. No conflict if prefixed: "StrategySession" vs "UserSession". |
| **Health** | BrokerIntegration | Broker API latency, error rate, circuit breaker state | Observability | K8s liveness/readiness probe status | Different domains. Use "BrokerHealth" vs "ServiceHealth". |
| **Alert** | Notifications | User-facing trading alert (e.g., "RELIANCE hit target") | Observability | Infrastructure alert (e.g., "Redis connection failed") | Use "TradingAlert" vs "SystemAlert". |

---

## 12. Recommendations

### Immediate Actions (Before Implementation)

| # | Action | Priority | Effort | Impact |
|---|--------|----------|--------|--------|
| R1 | Create shared `chetak-features` Python package for FeatureRegistry + FeatureComputer. Install in Pod 6 and Pod 7. Add CI parity test. | High | 2 days | Eliminates training-serving skew risk |
| R2 | Create shared `chetak-strategies` Python package for BaseStrategy + IndicatorEngine. Install in Pod 6 and Pod 8. Exclude communication modules. | High | 1 day | Prevents accidental live order from simulation |
| R3 | Define unified `RiskPolicy` table in TimescaleDB. Both Pod 6 and Pod 5 load from same source. | High | 1 day | Eliminates risk threshold inconsistency |
| R4 | Create shared `chetak-broker-common` package for BrokerCredentials, BrokerHealth, CircuitBreaker. Used by Pod 4 and Pod 5. | Medium | 2 days | Reduces broker credential/health duplication |
| R5 | Standardize linguistic terms across docs: StrategyDeployment, PositionSnapshot, PreTradeRisk, OrderRisk, TradingAlert, SystemAlert | Medium | 0.5 days | Reduces team confusion |

### Architectural Observations

1. **Pod 5 is overloaded**: It houses 3 bounded contexts (Orchestration, OrderManagement, Identity). This is acceptable per Design Principle P5 (separable) but requires careful module boundaries. The OMSGateway pattern provides the right separation seam.

2. **Pod 6 co-locates 2 contexts**: StrategyExecution + ML Inference. This is intentional for latency (<200us inference) but should be monitored. If ML models grow complex, inference could bottleneck the tick pipeline.

3. **The FeatureRegistry Shared Kernel is the most fragile integration point** in the system. Any change to feature definitions must be validated across both pods before deployment. This is the highest-risk coupling.

4. **Simulation context (Pod 8) is well-isolated** from live trading (Pod 6). This is a strong design decision. The Conformist pattern (reusing BaseStrategy interface) is correct.

5. **Data flow follows domain boundaries well**: gRPC for synchronous critical path, Redis pub/sub for fast async, Kafka for durable audit. Each integration pattern matches the domain requirement.

### Shared Packages (Recommended)

| Package | Contents | Used By | Purpose |
|---------|----------|---------|---------|
| `chetak-features` | FeatureRegistry, FeatureComputer, FeatureDefinition | Pod 6, Pod 7 | Eliminate training-serving skew |
| `chetak-strategies` | BaseStrategy, IndicatorEngine, ConditionEvaluator | Pod 6, Pod 8 | Shared strategy code without communication |
| `chetak-broker-common` | BrokerCredentials, BrokerHealth, CircuitBreaker | Pod 4, Pod 5 | Unified broker abstraction |
| `chetak-risk-common` | RiskPolicy, RiskLevel, RiskCheckResult, PolicyLoader | Pod 5, Pod 6 | Unified risk configuration |
| `chetak-models` | NormalizedTick, OrderRequest, ManagedOrder (schemas only) | All pods | Shared data transfer objects |
| `chetak-config-common` | ChetakBaseSettings, create_health_router(), metric helpers | All pods | Consistent infrastructure (health, metrics, base config). See ARCHITECTURE_REVIEW.md |

---

## Appendix: Decision Log

| # | Decision | Rationale | Alternatives Considered |
|---|----------|-----------|------------------------|
| D1 | Classify Market Data Ingestion as Core (not Generic) | Sub-ms tick delivery is competitive advantage for algo trading. Generic feed solutions add latency. | Generic: Use third-party data feed (rejected: adds latency, no Indian broker support) |
| D2 | Classify Broker Integration as Supporting (not Core) | Broker APIs are specific to Indian market but not differentiating. Any competitor has the same broker access. | Core: Broker speed is advantage (rejected: advantage comes from routing, not raw integration) |
| D3 | Keep Risk split across Pod 5/6 | Layer 1-2 must be inline (zero-latency) in Engine; Layer 3 is last-gate in OMS. Unifying adds network latency. | Single Risk pod: All risk checks in one place (rejected: adds 1ms+ to critical path) |
| D4 | Co-locate ML Inference with Strategy Execution (Pod 6) | Model inference must complete within tick processing budget (<200us). Network call to separate ML pod too slow. | Separate ML Pod: Dedicated inference service (rejected: gRPC round-trip adds 1-5ms) |
| D5 | Isolate Simulation (Pod 8) from live trading (Pod 6) | Backtesting CPU spikes must never impact live strategy execution. Safety-critical isolation. | Co-locate in Pod 6 with cgroup limits (rejected: insufficient isolation guarantee) |
