# Chetak Trading Platform -- Unified System Architecture

> **Version 3.0 (QCLAW)** | 11-Pod Production Topology | 2026-02-16

> [!CAUTION]
> **Path & Status Corrections (2026-02-17):**
> - All services use `src/` directory structure (not `app/`). See [`docs/TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md) for accurate module paths.
> - **Event Sourcing (write-side) is ACTIVE**: `EventPublisher` is imported and called in 3 OMS modules: `gateway.py`, `fill_tracker.py`, `order_lifecycle.py`. Events are published to Kafka on the live order path alongside Redis pub/sub and DB writes. The **read-side** (`chetak-projections`, CQRS consumer) is built but NOT yet consuming from live topics.
> - PriceLevelTree, OrderList, SymbolBook data structures are **planned but not implemented**.

> [!IMPORTANT]
> **QCLAW v2.0 Upgrade (Feb 2026)**: This document has been updated to reflect the QCLAW (Quantitative Command-Logic-Adapter-Worker) architecture. Key changes:
> - **Event Sourcing**: All order/position state changes flow through Kafka event topics (see Pod 3 topics below). The `chetak-events` package provides `EventPublisher`.
> - **CQRS**: Read models (Redis DB 5 + TimescaleDB) are maintained by projection workers. The `chetak-projections` package provides read model logic.
> - **SEBI Compliance**: Algo Registry, mandatory `algo_id` tagging on all orders, OTR monitoring via `compliance-worker`.
> - **New Kafka Topics**: `trading.events.orders`, `trading.events.positions`, `trading.events.signals`, `trading.events.risk` (90-day retention, Protobuf schemas).
> - **New Workers**: `worker-projection` (event → Redis/TimescaleDB views) and `worker-compliance` (OTR monitoring) added to Pod 7.
> - **Performance**: `orjson` serialization, Kafka producer tuning (`linger_ms=5`, `batch_size=16384`, `compression_type=lz4`).
>
> **Reference Docs**: See `CLAUDE.md` Section "Architecture", `CONTRIBUTING.md` Section "CLAW Layer Rules" for developer mandates.

---

## Document Control

| Version | Date       | Author           | Changes |
|---------|------------|------------------|---------|
| 2.0     | 2026-02-10 | System Architect | Redesigned: 1 feed pod, dedicated Strategy Engine (Pod 6), Simulation pod (Pod 8), consolidated monitoring, integrated OMS/Risk/ML/Backtester/Paper Trading |
| 1.0     | 2026-02-10 | System Architect | Initial 10-pod topology with 2 feed processors and 2 monitoring pods |

**Companion Documents:**
- `MARKET_DATA_FEED_ARCHITECTURE.md` -- MDF v1.6 detailed design, P0 fixes
- `STRATEGY_ENGINE_ARCHITECTURE.md` -- Engine v3.1 with ML inference, risk, indicators
- `STRATEGY_ORCHESTRATOR_ARCHITECTURE.md` -- Orchestrator v2.1 session model
- `OMS_ARCHITECTURE.md` -- OMS v1.0 separable module design
- `WORKER_ARCHITECTURE.md` -- Pod 7 Historical Writer + ML Training Pipeline v1.0
- `AI_ML_ARCHITECTURE.md` -- AI/ML v1.0: Feature Store, Model Registry, RL, AI Assistant, Hyperopt
- `DOMAIN_ANALYSIS.md` -- DDD Strategic Design: subdomains, bounded contexts, shared packages, linguistic glossary
- `DOMAIN_GROUPING.md` -- Component-to-domain mapping, namespace refactoring plan, fitness functions
- `ARCHITECTURE_REVIEW.md` -- AWS deployment, security hardening, common domain detection, coding standards
- `IMPLEMENTATION_BLUEPRINT.md` -- File-by-file implementation spec

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Design Principles & Constraints](#2-design-principles--constraints)
3. [11-Pod Topology](#3-10-pod-topology)
4. [Pod-by-Pod Specification](#4-pod-by-pod-specification)
5. [Data Flow Architecture](#5-data-flow-architecture)
6. [Strategy Execution Architecture](#6-strategy-execution-architecture)
7. [Risk Management Architecture](#7-risk-management-architecture)
8. [AI/ML Pipeline Architecture](#8-aiml-pipeline-architecture)
9. [Order Management System](#9-order-management-system)
10. [Simulation & Analysis](#10-simulation--analysis)
11. [Inter-Pod Communication](#11-inter-pod-communication)
12. [Failure Modes & Recovery](#12-failure-modes--recovery)
13. [Monitoring & Observability](#13-monitoring--observability)
14. [Security Architecture](#14-security-architecture)
15. [Scaling Roadmap: 10 → 20 Pods](#15-scaling-roadmap-10--20-pods)
16. [Implementation Phases](#16-implementation-phases)
17. [Appendix: Technology Decisions](#17-appendix-technology-decisions)
18. [Appendix: HFT vs Retail Scope](#18-appendix-hft-vs-retail-scope-design-gap-checklist)

---

## 1. Executive Summary

This document defines the **production-grade system architecture** for the Chetak algorithmic trading platform, constrained to **10 pods**. It integrates:

- **Market Data Feed (MDF) v1.6** -- Tick ingestion, tiered dispatch (gRPC/Redis/Kafka)
- **Strategy Orchestrator v2.0** -- Session-based subscriptions, broker selection, conflict resolution
- **Strategy Engine** -- Real-time strategy execution, signal generation, position management
- **Risk Management** -- Pre-trade and real-time risk controls, kill switch
- **Order Management System** -- Smart order routing, fill tracking, advanced order types
- **ML Pipeline** -- Feature engineering, model training (offline), real-time inference
- **Simulation Suite** -- Backtesting, paper trading, stock scanning

### Design Goals

1. **Complete trading system** -- Every component from tick ingestion to order execution to risk management
2. **Preserve MDF latency targets** -- <10ms end-to-end, <200us gRPC internal
3. **Preserve Orchestrator session model** -- Session-based subscriptions, conflict resolution
4. **Live/simulation isolation** -- Live trading (Pod 6) never shares resources with backtesting (Pod 8)
5. **ML-ready architecture** -- Training in workers, inference co-located with strategy engine
6. **Clear scaling path** -- 10 pods to 20 pods without re-architecture

---

## 2. Design Principles & Constraints

### Hard Constraints

| Constraint | Value | Rationale |
|-----------|-------|-----------|
| Maximum pods | 10 | Infrastructure budget / ECS task limit |
| Maximum CPU | 18 cores (burstable) | Cost target |
| Maximum RAM | 24 GB | Cost target |
| Brokers supported | 4 (Fyers, Zerodha, Upstox, Shoonya) | Indian market coverage |
| Max symbols | 5,000 | Across all strategies |
| Max concurrent strategies | 20 per Engine instance | Single Engine (Pod 6) limit. Orchestrator accepts up to 100 but must deploy additional Engine instances beyond 20. See scaling roadmap. |
| Market hours | 09:15-15:30 IST (6h 15m) | NSE/BSE trading window |

### Design Principles

**P1: Separate data plane from execution plane**
Market data ingestion (Pod 4) is isolated from strategy execution (Pod 6). A bug in a strategy cannot crash the feed. A feed reconnection does not reset strategy state.

**P2: Separate live execution from simulation**
Live trading (Pod 6) and backtesting/paper trading (Pod 8) are in different pods. A heavy backtest cannot starve the live strategy engine of CPU. Paper trading has its own isolated portfolio state.

**P3: Risk management is co-located with execution**
Pre-trade risk checks must happen in the same process as signal generation, with zero network latency. The kill switch must be able to halt all orders without a network round-trip.

**P4: Infrastructure pods are non-negotiable**
PostgreSQL, Redis, and Kafka cannot share pods with application code. Different failure modes, scaling characteristics, and operational requirements.

**P5: Every consolidation must be splittable**
When a co-located service outgrows its pod, it must be extractable into its own pod with configuration changes only, not code changes. **Applied to OMS:** The OMS module in Pod 5 uses an `OMSGateway` abstract interface with `OMS_MODE=local|remote` toggle. See [OMS_ARCHITECTURE.md](OMS_ARCHITECTURE.md) Section 20 for extraction criteria and steps.

**P6: Monitoring is mandatory, not optional**
A trading platform without observability is a liability. All monitoring consolidates into 1 pod at this scale.

---

## 3. 11-Pod Topology

### Pod Layout Overview

```
+==============================================================================+
|                CHETAK TRADING PLATFORM -- 10-POD TOPOLOGY v2.0               |
+==============================================================================+
|                                                                              |
|  +-------------- TIER 1: INFRASTRUCTURE (3 pods) ----------------------+    |
|  |                                                                      |    |
|  |  +----------------+  +----------------+  +----------------+          |    |
|  |  | POD 1          |  | POD 2          |  | POD 3          |          |    |
|  |  |                |  |                |  |                |          |    |
|  |  | TimescaleDB    |  | Redis 7.2+     |  | Kafka 3.6      |          |    |
|  |  | (PostgreSQL 14)|  |                |  | (KRaft mode)   |          |    |
|  |  |                |  | DB0: Celery    |  |                |          |    |
|  |  | * Tick history  |  | DB1: Ticks     |  | 6 partitions   |          |    |
|  |  | * Strategy DB   |  | DB2: Sessions  |  | LZ4 compress   |          |    |
|  |  | * Audit logs    |  | DB3: Cache     |  | 7-day retain   |          |    |
|  |  | * ML features   |  | DB4: ML models |  |                |          |    |
|  |  |                |  |                |  |                |          |    |
|  |  | 1-2 CPU        |  | 0.5-1 CPU      |  | 1-2 CPU        |          |    |
|  |  | 2-4 GB RAM     |  | 1 GB RAM       |  | 2-4 GB RAM     |          |    |
|  |  +----------------+  +----------------+  +----------------+          |    |
|  +----------------------------------------------------------------------+    |
|                                                                              |
|  +-------------- TIER 2: DATA PLANE (1 pod) ---------------------------+    |
|  |                                                                      |    |
|  |  +----------------------------------------------------------------+  |    |
|  |  | POD 4: Market Data Feed                                        |  |    |
|  |  |                                                                |  |    |
|  |  | All 4 Brokers (single pod):                                    |  |    |
|  |  | * Fyers WebSocket        * Zerodha WebSocket                   |  |    |
|  |  | * Upstox WebSocket       * Shoonya WebSocket                   |  |    |
|  |  | * 5,000 symbols total    * Failover per broker                 |  |    |
|  |  |                                                                |  |    |
|  |  | +----------------------------------------------------------+  |  |    |
|  |  | | WebSocket Receiver (4 connections)                        |  |  |    |
|  |  | | orjson Normalizer                                         |  |  |    |
|  |  | | gRPC Server (:50051) -- StreamTicks                       |  |  |    |
|  |  | | Redis XADD (40-byte binary)                               |  |  |    |
|  |  | | Kafka Producer (LZ4 batch)                                |  |  |    |
|  |  | | Sequence Validator + Backpressure                         |  |  |    |
|  |  | +----------------------------------------------------------+  |  |    |
|  |  |                                                                |  |    |
|  |  | 1.5-3 CPU  |  2-4 GB RAM                                      |  |    |
|  |  +----------------------------------------------------------------+  |    |
|  +----------------------------------------------------------------------+    |
|                                                                              |
|  +-------------- TIER 3: APPLICATION (5 pods) -------------------------+    |
|  |                                                                      |    |
|  |  +----------------------------------------------------------------+  |    |
|  |  | POD 5: Backend API + Strategy Orchestrator + OMS               |  |    |
|  |  |                                                                |  |    |
|  |  | +---------------------------+  +-----------------------------+ |  |    |
|  |  | | FastAPI (:8000)           |  | Strategy Orchestrator       | |  |    |
|  |  | |                           |  |                             | |  |    |
|  |  | | * REST API                |  | * Strategy Manager          | |  |    |
|  |  | | * WebSocket Handler       |  | * Subscription Coordinator  | |  |    |
|  |  | | * Auth (JWT/PIN)          |  | * Broker Selector           | |  |    |
|  |  | | * Health + Metrics        |  | * Conflict Resolver         | |  |    |
|  |  | +---------------------------+  +-----------------------------+ |  |    |
|  |  |                                                                |  |    |
|  |  | +---------------------------+  +-----------------------------+ |  |    |
|  |  | | Order Management System   |  | Additional Modules          | |  |    |
|  |  | |                           |  |                             | |  |    |
|  |  | | * Smart Order Routing     |  | * Bot Management            | |  |    |
|  |  | | * Order Lifecycle         |  | * Strategy Marketplace      | |  |    |
|  |  | | * Fill Tracking           |  | * Reporting Engine          | |  |    |
|  |  | | * Advanced Orders         |  | * Notification Service      | |  |    |
|  |  | | * Slippage Monitoring     |  | * Webhook Router            | |  |    |
|  |  | +---------------------------+  +-----------------------------+ |  |    |
|  |  |                                                                |  |    |
|  |  | 1-2 CPU  |  2 GB RAM                                          |  |    |
|  |  +----------------------------------------------------------------+  |    |
|  |                                                                      |    |
|  |  +----------------------------------------------------------------+  |    |
|  |  | POD 6: Strategy Engine + Risk Manager + ML Inference           |  |    |
|  |  |                                                                |  |    |
|  |  | +---------------------------+  +-----------------------------+ |  |    |
|  |  | | Strategy Execution Engine |  | Risk Manager                | |  |    |
|  |  | |                           |  |                             | |  |    |
|  |  | | * Strategy Framework      |  | * Pre-Trade Risk Checks     | |  |    |
|  |  | | * Built-in Strategies     |  | * Real-Time P&L Monitoring  | |  |    |
|  |  | | * Signal Pipeline         |  | * Drawdown Circuit Breaker  | |  |    |
|  |  | | * Position Tracker        |  | * Kill Switch               | |  |    |
|  |  | | * Portfolio Manager       |  | * Exposure Limits           | |  |    |
|  |  | +---------------------------+  +-----------------------------+ |  |    |
|  |  |                                                                |  |    |
|  |  | +----------------------------------------------------------+  |  |    |
|  |  | | ML Inference                                              |  |  |    |
|  |  | | * Live Feature Computation (RSI, MACD, MA, volume)        |  |  |    |
|  |  | | * Model Serving (XGBoost, LSTM from Pod 7)                |  |  |    |
|  |  | | * Signal Scoring (rule-based + ML, confidence weighting)  |  |  |    |
|  |  | +----------------------------------------------------------+  |  |    |
|  |  |                                                                |  |    |
|  |  | 1.5-2 CPU  |  2 GB RAM                                        |  |    |
|  |  +----------------------------------------------------------------+  |    |
|  |                                                                      |    |
|  |  +----------------------------+  +------------------------------+   |    |
|  |  | POD 7: Workers             |  | POD 8: Simulation & Analysis |   |    |
|  |  |                            |  |                              |   |    |
|  |  | * Celery Worker (x4)       |  | * Backtesting Engine         |   |    |
|  |  | * Celery Beat (x1)         |  | * Paper Trading Engine       |   |    |
|  |  | * Historical Writer        |  | * Scanner / Screener         |   |    |
|  |  |   (Kafka -> TimescaleDB)   |  |   (Chartink + technical)     |   |    |
|  |  | * ML Training Pipeline     |  | * Stock Selector             |   |    |
|  |  |   (feature eng + training) |  |                              |   |    |
|  |  | * Scheduled Tasks          |  | Isolated from live trading.  |   |    |
|  |  |   (daily P&L, cleanup)     |  | Heavy backtests do not       |   |    |
|  |  |                            |  | affect live workers.         |   |    |
|  |  | 1-2 CPU  |  2 GB RAM      |  |                              |   |    |
|  |  +----------------------------+  | 1-2 CPU  |  2 GB RAM        |   |    |
|  |                                   +------------------------------+   |    |
|  |                                                                      |    |
|  |  +----------------------------------------------------------------+  |    |
|  |  | POD 9: Frontend + Nginx                                        |  |    |
|  |  |                                                                |  |    |
|  |  | * React 18 SPA (Vite build)                                    |  |    |
|  |  | * Nginx reverse proxy + static serving                         |  |    |
|  |  | * WebSocket proxy to Backend (:8000)                           |  |    |
|  |  |                                                                |  |    |
|  |  | 0.25-0.5 CPU  |  256 MB RAM                                   |  |    |
|  |  +----------------------------------------------------------------+  |    |
|  +----------------------------------------------------------------------+    |
|                                                                              |
|  +-------------- TIER 4: OBSERVABILITY (1 pod) ------------------------+    |
|  |                                                                      |    |
|  |  +----------------------------------------------------------------+  |    |
|  |  | POD 10: Monitoring (All-in-One)                                |  |    |
|  |  |                                                                |  |    |
|  |  | * Prometheus (:9090) + AlertManager (:9094)                    |  |    |
|  |  | * Grafana (:3000)                                              |  |    |
|  |  | * Loki (:3100) + Promtail (sidecar)                            |  |    |
|  |  |                                                                |  |    |
|  |  | 0.75-1.0 CPU  |  2.75 GB RAM                                  |  |    |
|  |  +----------------------------------------------------------------+  |    |
|  +----------------------------------------------------------------------+    |
|                                                                              |
+==============================================================================+
```

### Resource Budget Summary

| Pod | Service(s) | CPU Req | CPU Limit | RAM | Disk | Priority |
|-----|-----------|---------|-----------|-----|------|----------|
| 1 | TimescaleDB | 1.0 | 2.0 | 4 GB | 50 GB | Critical |
| 2 | Redis 7.2+ | 0.5 | 1.0 | 1 GB | 1 GB | Critical |
| 3 | Kafka (KRaft, single broker) | 1.0 | 1.5 | 4 GB | 20 GB | Critical |
| 4 | Market Data Feed | 1.5 | 3.0 | 3 GB | -- | Critical |
| 5 | Backend API + OMS | 1.0 | 2.0 | 2 GB | -- | High |
| 6 | Strategy Engine + Risk + ML | 1.5 | 3.0 | 3 GB | -- | Critical |
| 7 | Workers + ML Training | 1.0 | 2.0 | 2 GB | -- | High |
| 8 | Simulation & Analysis | 1.0 | 2.0 | 2 GB | -- | Normal |
| 9 | Frontend + Nginx | 0.25 | 0.5 | 256 MB | -- | Normal |
| 10 | Monitoring (all-in-one) | 0.75 | 1.0 | 2.75 GB | 10 GB | Normal |
| **Total** | | **9.5** | **18.0** | **24.0 GB** | **81 GB** | |

### Port Allocation Map

| Port | Pod | Service | Protocol |
|------|-----|---------|----------|
| 5432 | 1 | TimescaleDB | PostgreSQL |
| 6379 | 2 | Redis | Redis |
| 9092 | 3 | Kafka Broker | Kafka |
| 9093 | 3 | Kafka KRaft Controller | Kafka (internal) |
| 50051 | 4 | Feed gRPC TickService | gRPC |
| 8001 | 4 | Feed Health/Metrics | HTTP |
| 8000 | 5 | Backend API | HTTP |
| 50062 | 5/5b | OMS gRPC (future split) | gRPC |
| 50061 | 6 | Engine Control Plane | gRPC |
| 8002 | 6 | Engine Health/Metrics | HTTP |
| 8004 | 5b | OMS Health/Metrics (standalone) | HTTP |
| 9100 | 7 | Worker Health/Metrics | HTTP |
| 8003 | 8 | Simulation API | HTTP |
| 80/443 | 9 | Nginx (Frontend) | HTTP/HTTPS |
| 9090 | 10 | Prometheus | HTTP |
| 9094 | 10 | AlertManager | HTTP |
| 3000 | 10 | Grafana | HTTP |
| 3100 | 10 | Loki | HTTP |

---

## 4. Pod-by-Pod Specification

### Pod 1: TimescaleDB (PostgreSQL 14 + TimescaleDB Extension)

**Role**: Single source of truth for all persistent data.

**Databases/Schemas:**
- `trading_db.public` -- Strategy configs, broker credentials, user accounts, audit logs
- `trading_db.market_data` -- Historical tick data (TimescaleDB hypertable, compressed)
- `trading_db.analytics` -- Strategy performance, cost attribution, P&L tracking
- `trading_db.ml_features` -- Computed feature tables for ML training

**Configuration:**
```yaml
shared_buffers: 1GB
effective_cache_size: 3GB
work_mem: 64MB
max_connections: 100
wal_level: replica
max_wal_size: 2GB

# TimescaleDB compression (ticks older than 1 hour)
timescaledb.compress_after: '1 hour'
timescaledb.compress_orderby: 'timestamp DESC'
timescaledb.compress_segmentby: 'symbol'
```

**Connections from:**
- Pod 5 (Backend API) -- CRUD operations, strategy state, order records
- Pod 6 (Strategy Engine) -- Position reads, strategy config reads
- Pod 7 (Workers) -- Historical Writer batch inserts via `COPY`, ML feature writes
- Pod 8 (Simulation) -- Historical data reads for backtesting, paper trading state
- Pod 10 (Prometheus) -- pg_exporter for DB metrics

---

### Pod 2: Redis 7.2+

**Role**: Multi-purpose in-memory data store.

**Logical databases:**
- `DB 0` -- Celery broker + result backend (task queue for Pod 7)
- `DB 1` -- Market data streams (`tick:{symbol}` streams, binary 40-byte format)
- `DB 2` -- Session state (orchestrator subscriptions, strategy sessions, broker metrics)
- `DB 3` -- Cache (API responses, symbol metadata, broker health scores)
- `DB 4` -- ML model artifacts (serialized model binaries, feature metadata)
- `DB 5` -- OMS order state, pub/sub channels (`orders:new`, `orders:ack`, `orders:fill`), book snapshots (`oms:book:*`)

**Why single Redis (not cluster)?**
At 5,000 symbols with 40-byte binary ticks and 1,000 stream entries per symbol, peak memory is ~200 MB. A single Redis instance with 1 GB limit is sufficient.

**Configuration:**
```
maxmemory 1gb
maxmemory-policy allkeys-lru
appendonly yes
stream-node-max-entries 100
```

**Connections from:**
- Pod 4 (Feed) -- `XADD` binary ticks to streams
- Pod 5 (Backend + OMS) -- Session state, cache, order pub/sub
- Pod 6 (Strategy Engine) -- Tick stream reads, ML model loads, position pub/sub
- Pod 7 (Workers) -- Celery task queue, ML model writes
- Pod 8 (Simulation) -- Tick stream reads for paper trading, backtest cache

---

### Pod 3: Kafka 3.6 (KRaft Mode)

**Role**: Durable event log for tick replay, historical storage, and audit trail.

**Topics:**

| Topic | Partitions | Retention | Compression | Purpose |
|-------|-----------|-----------|-------------|---------|
| `market-data.ticks` | 6 | 7 days | LZ4 | Raw normalized ticks |
| `market-data.dlq` | 1 | 30 days | none | Dead letter queue |
| `strategy.signals` | 3 | 30 days | LZ4 | Strategy signal events |
| `strategy.events` | 3 | 30 days | LZ4 | Deploy/undeploy/error events |
| `order.events` | 3 | 90 days | LZ4 | Order execution audit trail |
| `risk.events` | 1 | 90 days | LZ4 | Risk breaches, kill switch activations |

**Configuration:**
```properties
process.roles=broker,controller
node.id=0
controller.quorum.voters=0@kafka:9093
num.partitions=6
default.replication.factor=1
linger.ms=5
compression.type=lz4
log.retention.hours=168
log.segment.bytes=536870912
```

**Connections from:**
- Pod 4 (Feed) -- Produce to `market-data.ticks`
- Pod 5 (Backend/OMS) -- Produce to `order.events`, consume fill confirmations
- Pod 6 (Strategy Engine) -- Produce to `strategy.signals`, `risk.events`
- Pod 7 (Workers) -- Consume from `market-data.ticks`, `strategy.events`, `order.events`

---

### Pod 4: Market Data Feed

**Role**: The latency-critical data plane. Ingests broker WebSocket ticks and dispatches via 3 tiered paths.

**Design adopted from MDF v1.6** with consolidation to a single pod:

| MDF v1.6 Design | v2.0 Adaptation | Rationale |
|-----------------|-----------------|-----------|
| 2-3 shards | 1 pod, all brokers | Single symbol registry, 4 WS connections |
| Broker-affinity sharding | Single pod, all brokers together | Simplifies failover, no shard management |
| HPA min=3, max=10 | Fixed at 1 | Backpressure + Kafka buffer handle spikes |
| 6 Kafka partitions | 6 Kafka partitions | Sufficient for 1 consumer group |
| Symbol hash via xxhash | Adopted as-is | P0 fix preserved |
| Sequence gap detection | Adopted as-is | P0 fix preserved |
| Per-component shutdown | Adopted as-is | P0 fix preserved |

**Broker Connections (all in single pod):**
```
POD 4 -- Market Data Feed (Single Pod)
  |-- Fyers WebSocket      (primary for F&O derivatives)
  |-- Zerodha WebSocket    (primary for equities)
  |-- Upstox WebSocket     (secondary / failover)
  |-- Shoonya WebSocket    (secondary / failover)
  |-- Total: ~5,000 symbols across all connections
```

**Internal Architecture:**

```
+--------------------------------------------------------------+
|  FEED PROCESSOR POD 4                                        |
|                                                              |
|  +------------------+                                        |
|  | WS Receiver (x4) |   4 Broker WebSockets -> Raw JSON     |
|  | (aiohttp)        |                                        |
|  +--------+---------+                                        |
|           | raw bytes                                        |
|           v                                                  |
|  +------------------+                                        |
|  | Normalizer       |   orjson.loads() -> Normalized (~0.1ms)|
|  | (orjson)         |                                        |
|  +--------+---------+                                        |
|           | {s, t, p, v, q, _v}                              |
|           v                                                  |
|  +------------------------------------------------------+   |
|  | TIERED DISPATCHER                                     |   |
|  |                                                       |   |
|  |  (1) CRITICAL PATH --- gRPC Stream -----> Pod 6       |   |
|  |      Protobuf encode      ~100-200us   Strategy Engine|   |
|  |                                                       |   |
|  |  (2) FAST PATH -------- Redis XADD ----> Pod 2       |   |
|  |      BinaryTickCodec      ~300-500us   (tick streams) |   |
|  |      (40-byte struct)                                 |   |
|  |                                                       |   |
|  |  (3) SLOW PATH -------- Kafka Queue ---> Pod 3       |   |
|  |      Async, non-blocking  ~5ms         (historical)   |   |
|  |      LZ4 compressed                                   |   |
|  +------------------------------------------------------+   |
|                                                              |
|  +------------------------------------------------------+   |
|  | CONTROL PLANE                                         |   |
|  | * gRPC TickService.Subscribe (symbol add/remove)       |   |
|  | * Health endpoint (/health, /ready)                   |   |
|  | * Prometheus metrics (/metrics)                       |   |
|  | * Backpressure: bounded queues (Redis 10K, Kafka 50K) |   |
|  | * Sequence gap detection + recovery                   |   |
|  | * Graceful shutdown (per-component timeouts)          |   |
|  +------------------------------------------------------+   |
+--------------------------------------------------------------+
```

**Ports:** gRPC `:50051`, Health/Metrics `:8001`

---

### Pod 5: Backend API + Strategy Orchestrator + OMS

**Role**: Unified application server combining REST API, WebSocket handler, Strategy Orchestrator, Order Management System, and support modules.

**Module Layout:**

```
Pod 5: Backend API + Orchestrator + OMS
|
+-- FastAPI Application (:8000)
|   +-- /api/v1/              REST endpoints
|   +-- /ws/                  WebSocket handler (real-time UI updates)
|   +-- /health/              Liveness, readiness, detailed health
|   +-- /metrics              Prometheus metrics endpoint
|   |
|   +-- Orchestrator Router (/api/v1/orchestrator/)
|   |   +-- POST   /strategies             Deploy strategy (session-based)
|   |   +-- DELETE /strategies/{id}         Undeploy (graceful shutdown)
|   |   +-- PATCH  /strategies/{id}         Pause/resume
|   |   +-- GET    /strategies              List active strategies
|   |   +-- POST   /strategies/{id}/heartbeat
|   |   +-- GET    /brokers                 Broker performance metrics
|   |   +-- GET    /analytics/costs         Cost attribution
|   |
|   +-- OMS Router (/api/v1/orders/)
|   |   +-- POST   /orders                 Place order (routes to broker)
|   |   +-- GET    /orders                 Order history + filters
|   |   +-- GET    /orders/{id}            Order detail + fills
|   |   +-- DELETE /orders/{id}            Cancel order
|   |   +-- POST   /orders/bracket         Bracket order (entry+SL+target)
|   |   +-- POST   /orders/cover           Cover order (entry+SL)
|   |   +-- POST   /orders/gtt             Good-Till-Triggered
|   |   +-- GET    /positions              Current positions
|   |   +-- POST   /positions/square-off   Square off position(s)
|   |
|   +-- Bot Router (/api/v1/bots/)
|   |   +-- CRUD + start/stop/pause
|   |
|   +-- Marketplace Router (/api/v1/marketplace/)
|   |   +-- Browse, compare, deploy, rate strategies
|   |
|   +-- Reports Router (/api/v1/reports/)
|   |   +-- Day-end P&L, performance reports (JSON/Excel/PDF)
|   |
|   +-- Webhook Router (/api/v1/webhooks/)
|       +-- POST /chartink       Chartink scanner webhooks
|       +-- POST /custom         Custom signal webhooks
|
+-- Strategy Orchestrator Module (in-process)
|   +-- StrategyManager            Lifecycle state machine
|   +-- SubscriptionCoordinator    Session-based MDF subscriptions
|   +-- BrokerSelector             Weighted scoring (latency/cost/reliability)
|   +-- ConflictResolver           Priority-based conflict resolution
|   +-- StateReconciler            Periodic sync with Feed Processor
|   +-- CircuitBreaker             Resilient gRPC to Pod 4
|   +-- MarketDataFeedClient       gRPC client for subscription APIs
|
+-- Order Management System (SEPARABLE MODULE -- see OMS_ARCHITECTURE.md)
|   |   Accessed ONLY through OMSGateway interface (Design Principle P5).
|   |   Toggle: OMS_MODE=local (in-process, default) | OMS_MODE=remote (gRPC to Pod 5b)
|   |
|   +-- OMSGateway (ABC)           Single entry point for all OMS operations
|   |   +-- LocalOMSGateway        In-process (default): direct call to OMSCore
|   |   +-- GrpcOMSGateway         Remote (future): gRPC stub to OMS pod :50062
|   +-- OMSCore                    Wires all OMS components together
|   +-- OrderBook (per symbol)     PyLimitBook-inspired: SortedDict + DLL, integer prices
|   +-- OrderRouter                Smart routing to broker APIs (weighted scoring)
|   +-- OrderLifecycle             State machine: new->submitted->partial->filled->cancelled
|   +-- FillTracker                Track fills, compute avg price, slippage, dedup
|   +-- AdvancedOrderEngine        Bracket, cover, GTT, iceberg, TWAP logic
|   +-- SlippageMonitor            Per-order slippage tracking + alerts
|   +-- RiskLayer3                 Rate limiter, capital check, broker health, market hours
|   +-- BookPublisher              Publish bid/ask volume + spread to Redis for Pod 6
|   +-- RedisOrderSubscriber       Listen orders:new from Pod 6 (Strategy Engine)
|   |
|   NOTE: When OMS outgrows Pod 5 (>100 orders/sec, >60% CPU), extract to
|   Pod 5b with OMS_MODE=remote. Broker adapters move with OMS. See
|   OMS_ARCHITECTURE.md Section 20 "Pod Extraction Guide" for steps.
|
+-- Notification Service (in-process)
|   +-- TelegramBot                Telegram alerts (orders, risk, P&L)
|   +-- InAppNotifier              Push notifications to frontend via WebSocket
|   +-- AlertRouter                Route risk/trade/system alerts
|
+-- Shared Infrastructure
    +-- asyncpg connection pool (-> Pod 1)
    +-- Redis connection pool (-> Pod 2)
    +-- Kafka producer (-> Pod 3, for order.events + strategy.events)
```

---

### Pod 6: Strategy Engine + Risk Manager + ML Inference

**Role**: The trading brain. Receives ticks via gRPC, evaluates strategies, checks risk, generates orders. This is the most critical application pod.

**Why a dedicated pod (not co-located with Backend)?**

| Factor | Co-located | Dedicated (chosen) |
|--------|-----------|-------------------|
| Tick processing latency | Competes with API request handling | Dedicated CPU for tick evaluation |
| Risk isolation | API bugs can affect risk checks | Risk manager runs in isolated process |
| Resource contention | Strategy compute + API serving | Pure strategy execution |
| Scaling trigger | >20 strategies | Already isolated, just add CPU |

**Module Layout:**

```
Pod 6: Strategy Engine + Risk Manager + ML Inference
|
+-- Strategy Execution Engine
|   +-- StrategyFramework          Base interface, lifecycle hooks
|   |   +-- on_tick(tick)          Called for each market tick
|   |   +-- on_signal(signal)      Called when conditions met
|   |   +-- on_fill(fill)          Called when order fills
|   |   +-- on_start() / on_stop() Lifecycle management
|   |
|   +-- Built-in Strategies
|   |   +-- EMACrossover           EMA crossover with configurable periods
|   |   +-- MomentumIntraday       Momentum with trailing stops
|   |   +-- ChartInk920            Chartink 9:20 AM momentum
|   |   +-- CustomStrategy         User-defined Python strategies (sandboxed)
|   |
|   +-- Signal Pipeline
|   |   +-- IndicatorEngine        Compute RSI, MACD, MA, BB, volume
|   |   +-- ConditionEvaluator     Evaluate strategy conditions per tick
|   |   +-- SignalAggregator       Combine multiple signals with weighting
|   |
|   +-- Position Tracker
|   |   +-- PositionManager        Track entries, exits, avg price, P&L
|   |   +-- TrailingStopManager    Dynamic trailing stop adjustment
|   |   +-- PortfolioState         Multi-strategy portfolio view
|
+-- Risk Manager
|   +-- PreTradeValidator
|   |   +-- check_position_size()   Max position size per symbol/strategy
|   |   +-- check_order_value()     Max order value caps
|   |   +-- check_price_deviation() Price deviation from LTP guard
|   |   +-- check_duplicate()       Duplicate order prevention
|   |
|   +-- RealTimeMonitor
|   |   +-- track_daily_pnl()       Daily P&L limit circuit breaker
|   |   +-- track_drawdown()        Max drawdown per strategy
|   |   +-- track_exposure()        Total market exposure limits
|   |   +-- track_risk_budget()     Per-strategy risk budget allocation
|   |
|   +-- KillSwitch
|   |   +-- DeadManSwitch           Heartbeat monitoring, emergency square-off
|   |   +-- EmergencyHalt           Halt all orders, close all positions
|   |   +-- StrategyCircuitBreaker  Per-strategy halt on loss threshold
|
+-- ML Inference Module
|   +-- FeatureComputer            Real-time feature computation from ticks
|   |   +-- TechnicalFeatures      RSI, MACD, MA, BB, ATR, volume profile
|   |   +-- PatternFeatures        Candlestick patterns, support/resistance
|   |   +-- OrderFlowFeatures      Bid-ask imbalance, trade flow
|   |
|   +-- ModelServer
|   |   +-- load_model()           Load trained model from Redis (DB 4)
|   |   +-- predict()              Run inference on feature vector
|   |   +-- Models: XGBoost, LightGBM, LSTM (via ONNX runtime)
|   |
|   +-- SignalScorer
|       +-- combine_signals()      Weighted combination: rule-based + ML
|       +-- confidence_threshold() Filter by minimum confidence
|
+-- Communication Layer
    +-- gRPC Client                Receives tick stream from Pod 4 (:50051)
    +-- Order Publisher            Sends orders to Pod 5 OMS via Redis pub/sub
    +-- Position Reporter          Reports positions to Pod 5 for API exposure
    +-- Kafka Producer             Produces to strategy.signals, risk.events
    +-- Prometheus Metrics         /metrics endpoint on :8002
```

**Communication with Pod 5 (Backend/OMS):**

```
Pod 6 (Engine)                         Pod 5 (Backend/OMS)
+-------------------+                  +-------------------+
| Signal Pipeline   |                  | OMS               |
| generates signal  |                  |                   |
|                   | -- Redis pub --> | OrderRouter       |
| Risk Manager      |    channel:      | validates order   |
| approves order    |    orders:new    | routes to broker  |
|                   |                  |                   |
|                   | <-- Redis sub -- | FillTracker       |
| Position Tracker  |    channel:      | reports fill      |
| updates position  |    orders:fill   |                   |
+-------------------+                  +-------------------+
```

---

### Pod 7: Workers + Historical Writer + ML Training

> **Detailed design:** See [WORKER_ARCHITECTURE.md](WORKER_ARCHITECTURE.md) for full specifications (Historical Writer, ML Pipeline, Celery Beat schedule, configuration, observability).

**Role**: Background task processing, durable data persistence, and ML model training.

**Processes:**

| Process | Type | Responsibility |
|---------|------|----------------|
| Celery Worker (x4 concurrency) | Long-running | Order-related tasks, data sync, notifications |
| Celery Beat (x1) | Scheduler | Cron-like task scheduling |
| Historical Writer | Kafka Consumer | `market-data.ticks` -> TimescaleDB batch inserts |
| ML Training Pipeline | Scheduled/On-demand | Feature engineering, model training, model publishing |

**Historical Writer** (from MDF v1.6):
- Consumer group: `historical-writer`
- Batch size: 500 records
- Flush interval: 1 second
- Insert method: `asyncpg COPY` (10x faster than individual INSERTs)
- Commit strategy: Manual commit after successful DB write

**ML Training Pipeline:**
- **Feature Engineering**: Read historical data from TimescaleDB, compute technical features (rolling windows, indicators, patterns), write feature tables
- **Model Training**: XGBoost/LightGBM for signal scoring, LSTM for pattern recognition (via PyTorch), walk-forward validation
- **Model Publishing**: Serialize trained model, write to Redis DB 4, notify Pod 6 to reload
- **Schedule**: Retrain nightly after market close (15:30 IST + 30min buffer)

**Scheduled Tasks (Celery Beat):**
- `09:10 IST` -- Market pre-open warmup (load symbols, check broker connections)
- `15:35 IST` -- Day-end P&L calculation, report generation
- `16:00 IST` -- ML feature engineering + model retraining
- `00:00 IST` -- Data cleanup (compress old ticks, purge expired cache)
- Every 30min -- Broker token refresh check

---

### Pod 8: Simulation & Analysis

**Role**: Dedicated simulation pod for backtesting, paper trading, and stock scanning. Completely isolated from live trading.

**Why a separate pod?**
- Backtesting is CPU-intensive and bursty -- should never starve live workers
- Paper trading needs its own isolated portfolio state
- Scanner runs during market hours, competing for CPU with live tasks

**Components:**

**Backtesting Engine:**
```
BacktestEngine
  +-- DataLoader           Read historical OHLCV from TimescaleDB (Pod 1)
  +-- StrategyRunner       Run any strategy from Pod 6 framework in simulation
  +-- SimulatedExecution   Slippage model, commission model, partial fills
  +-- PerformanceCalc      Sharpe, Sortino, max drawdown, win rate, profit factor
  +-- EquityCurve          Equity curve generation, trade-by-trade detail
  +-- WalkForward          Walk-forward analysis with configurable windows
  +-- BacktraderAdapter    Optional Backtrader library integration
```

**Paper Trading Engine:**
```
PaperTradingEngine
  +-- VirtualPortfolio     Simulated positions, capital, P&L
  +-- SimulatedOMS         Identical API to live OMS (switchable via config)
  +-- SlippageSimulator    Realistic slippage based on volume/spread
  +-- LatencySimulator     Simulated order execution delay
  +-- LiveTickConsumer     Reads tick streams from Redis (Pod 2) for live simulation
```

**Scanner/Screener:**
```
ScannerEngine
  +-- ChartinkScanner      Chartink API integration, webhook processing
  +-- TechnicalScreener    Breakouts, crossovers, volume spikes, RSI extremes
  +-- StockSelector        Score and rank stocks by multiple criteria
  +-- FilterEngine         Volume, backtest score, win rate, Sharpe, drawdown filters
```

**Exposed as FastAPI (:8003):**
- `POST /backtest/run` -- Run backtest with strategy config
- `GET /backtest/{id}/results` -- Get backtest results
- `GET /paper-trading/portfolio` -- Paper trading portfolio
- `POST /paper-trading/order` -- Place paper trade
- `GET /scanner/alerts` -- Get scanner alerts
- `POST /scanner/scan` -- Run manual scan

Pod 5 (Backend) proxies these endpoints to Pod 8 for the Frontend.

---

### Pod 9: Frontend + Nginx

**Role**: React application served via Nginx with reverse proxy.

**No changes from v1.0.** React 18 SPA with all existing pages:
- Dashboard, Trading, Orders, Positions, Strategies
- Backtesting, Paper Trading, AI Signals, Scanner
- Bot Management, Marketplace, Analytics, Reports, Monitoring

**Real-time data flow:**
```
Pod 4 -> Redis XADD (binary) -> Pod 2 -> Pod 5 WS bridge -> Pod 9 (browser)
```

---

### Pod 10: Monitoring (All-in-One)

**Role**: Consolidated metrics, alerting, dashboards, and log aggregation.

**Components in single pod:**
- **Prometheus (:9090)** -- Metrics collection from all pods
- **AlertManager (:9094)** -- Alert routing (Telegram, email, PagerDuty). Note: Port 9093 reserved for Kafka KRaft controller.
- **Grafana (:3000)** -- Dashboards
- **Loki (:3100)** -- Log aggregation
- **Promtail** -- Log collection sidecar

**Why consolidation works at this scale:**
- 10 scrape targets at 15-second intervals is trivial for Prometheus
- Grafana serves 1-2 concurrent dashboard viewers
- Loki ingests ~50 MB/hour of logs from 10 pods
- Total resource: 0.75-1.5 CPU, 3 GB RAM is sufficient

**Scrape targets:**
- Pod 4 `:8001/metrics` -- Feed metrics
- Pod 5 `:8000/metrics` -- Backend + OMS metrics
- Pod 6 `:8002/metrics` -- Strategy Engine + Risk metrics
- Pod 7 `:9100/metrics` -- Worker metrics
- Pod 8 `:8003/metrics` -- Simulation metrics
- Pod 1 -- pg_exporter for DB metrics
- Pod 2 -- redis_exporter for Redis metrics

**Dashboards:**
1. Market Data Feed -- tick latency, throughput, queue sizes, WS connections
2. Strategy Engine -- active strategies, signal rates, position P&L, risk utilization
3. Order Management -- order fill rates, slippage, rejection rates, broker performance
4. Infrastructure -- DB connections, Redis memory, Kafka lag, pod resource usage
5. Trading P&L -- strategy performance, win rate, Sharpe ratio, drawdown

---

## 5. Data Flow Architecture

### 5.1 Complete Tick Lifecycle

```
EXTERNAL        POD 4           POD 6             POD 2        POD 3        POD 7        POD 1
Broker WS    Feed Proc     Strategy Engine       Redis        Kafka       Workers     TimescaleDB
   |              |               |                 |            |            |            |
   | raw tick     |               |                 |            |            |            |
   |------------>|               |                 |            |            |            |
   |              |               |                 |            |            |            |
   |              | (1) parse     |                 |            |            |            |
   |              | (2) normalize |                 |            |            |            |
   |              | (3) seq check |                 |            |            |            |
   |              |               |                 |            |            |            |
   |              |-- CRITICAL -->|                 |            |            |            |
   |              |   gRPC stream | evaluate        |            |            |            |
   |              |   ~100-200us  | strategy        |            |            |            |
   |              |               | check risk      |            |            |            |
   |              |               | generate signal |            |            |            |
   |              |               |                 |            |            |            |
   |              |-- FAST -------+--------------->|            |            |            |
   |              |   Redis XADD  |                 | binary     |            |            |
   |              |   40-byte     |                 | stored     |            |            |
   |              |   ~300-500us  |                 |            |            |            |
   |              |               |                 |            |            |            |
   |              |-- SLOW -------+------------------+---------->|            |            |
   |              |   Kafka       |                 |            | LZ4 batch  |            |
   |              |   async ~5ms  |                 |            |            |            |
   |              |               |                 |            |-- consume->|            |
   |              |               |                 |            |            | batch COPY |
   |              |               |                 |            |            |----------->|
   |              |               |                 |            |            | 500-row    |
```

### 5.2 Strategy Execution Flow

```
Pod 4 (Feed)                    Pod 6 (Strategy Engine)
+-----------------+             +------------------------+
| gRPC TickService| --stream--> | StrategyFramework      |
| (server stream) |             | .on_tick()             |
+-----------------+             |                        |
                                | IndicatorEngine        |
                                | .compute(tick)         |
                                |                        |
                                | ConditionEvaluator     |
                                | .evaluate()            |
                                |     |                  |
                                |     | signal?          |
                                |     v                  |
                                | MLInference            |
                                | .score(features)       |
                                |     |                  |
                                |     | confidence > threshold?
                                |     v                  |
                                | RiskManager            |
                                | .pre_trade_check()     |
                                |     |                  |
                                |     | approved?        |
                                |     v                  |
                                | OrderPublisher         |
                                | -> Redis pub/sub       |
                                +----------+-------------+
                                           |
                                           v
                                Pod 5 (Backend/OMS)
                                +------------------------+
                                | OrderRouter            |
                                | .route_to_broker()     |
                                |                        |
                                | Broker API call        |
                                |                        |
                                | FillTracker            |
                                | -> Redis pub/sub       |
                                +----------+-------------+
                                           |
                                           v
                                Pod 6 (Strategy Engine)
                                +------------------------+
                                | PositionManager        |
                                | .update_position(fill) |
                                | TrailingStopManager    |
                                | .adjust_stops()        |
                                +------------------------+
```

### 5.3 Latency Budget

| Path | Step | Latency | Cumulative | Budget |
|------|------|---------|------------|--------|
| **Critical** | Broker WS -> Feed Processor | 2-50ms (internet) | 2-50ms | External |
| | orjson parse | 0.1ms | 0.1ms | Internal |
| | Protobuf encode | 0.05ms | 0.15ms | Internal |
| | gRPC broadcast -> Strategy Engine | 0.1ms | **0.25ms** | **<0.5ms target** |
| | Strategy evaluation + risk check | 0.5ms | **0.75ms** | **<2ms target** |
| **Fast** | Binary encode (struct) | 0.05ms | 0.15ms | Internal |
| | Redis XADD (pipelined) | 0.3ms | **0.45ms** | **<1ms target** |
| **Slow** | Queue to Kafka buffer | 0.1ms | 0.1ms | Internal |
| | Kafka batch + send (LZ4) | 5ms | **5.1ms** | **<10ms target** |
| **Order** | Signal -> Redis pub/sub -> OMS | 1ms | 1ms | Internal |
| | OMS -> Broker API | 50-200ms | **51-201ms** | **<500ms target** |

---

## 6. Strategy Execution Architecture

### 6.1 Strategy Framework

Every strategy implements a common interface:

```python
class BaseStrategy:
    """Base class for all strategies. Runs in Pod 6."""

    def on_start(self, config: StrategyConfig) -> None:
        """Called when strategy is deployed. Initialize indicators, state."""

    def on_tick(self, tick: NormalizedTick) -> Optional[Signal]:
        """Called for each market tick. Return Signal or None."""

    def on_signal(self, signal: Signal) -> Optional[OrderRequest]:
        """Called when signal is generated. Return OrderRequest or None."""

    def on_fill(self, fill: OrderFill) -> None:
        """Called when order fills. Update position, adjust stops."""

    def on_stop(self) -> None:
        """Called when strategy is undeployed. Cleanup."""
```

### 6.2 Signal Pipeline

```
tick
  -> IndicatorEngine.compute()       # RSI, MACD, MA, BB, volume
  -> ConditionEvaluator.evaluate()   # Strategy-specific conditions
  -> MLInference.score()             # ML model confidence score
  -> SignalAggregator.combine()      # Weighted combination
  -> RiskManager.pre_trade_check()   # Position size, exposure, P&L limits
  -> OrderPublisher.publish()        # Send to OMS via Redis
```

### 6.3 Built-in Strategies

| Strategy | Type | Description |
|----------|------|-------------|
| EMACrossover | Trend-following | Configurable fast/slow EMA periods, ATR-based stops |
| MomentumIntraday | Momentum | Opening range breakout, volume confirmation, trailing stop |
| ChartInk920 | Scanner-based | Chartink 9:20 AM scan, momentum entry, time-based exit |
| MeanReversion | Mean-reversion | Bollinger Band extremes, RSI divergence confirmation |
| MLSignal | ML-based | Pure ML signal from trained model, confidence threshold |

### 6.4 Position Management

Each strategy maintains its own isolated position state:

```
PositionManager (per strategy)
  +-- entries: List[Entry]           # All entry fills
  +-- current_qty: int               # Net quantity
  +-- avg_entry_price: float         # Volume-weighted average
  +-- unrealized_pnl: float         # Mark-to-market P&L
  +-- realized_pnl: float           # Closed trade P&L
  +-- trailing_stop: float          # Dynamic trailing stop level
  +-- max_favorable_excursion: float # Peak unrealized profit
```

---

## 7. Risk Management Architecture

### 7.1 Risk Layers

```
Layer 1: Pre-Trade (Pod 6 -- inline, zero network latency)
  +-- Position size check     Max qty per symbol/strategy
  +-- Order value check       Max notional value per order
  +-- Price deviation check   Max % deviation from LTP
  +-- Duplicate check         Prevent duplicate orders within window
  +-- Exposure check          Total market exposure limit

Layer 2: Real-Time (Pod 6 -- continuous monitoring)
  +-- Daily P&L monitor       Halt strategy at daily loss limit
  +-- Drawdown monitor        Halt at max drawdown threshold
  +-- Risk budget tracker     Per-strategy allocation enforcement
  +-- Heartbeat monitor       Dead man switch for automated strategies

Layer 3: System-Level (Pod 5 -- OMS safeguards)
  +-- Rate limiter            Max orders per second to broker
  +-- Capital check           Available capital before order
  +-- Broker health check     Reject if broker connection unhealthy
```

**Unified Risk Configuration**: All risk thresholds are stored in the `risk_policies` table (TimescaleDB) and loaded by both Pod 5 and Pod 6 every 60 seconds via `chetak-risk-common.PolicyLoader`. This prevents threshold inconsistency between layers. See `IMPLEMENTATION_BLUEPRINT.md` Section 8.1 for DDL and `DOMAIN_ANALYSIS.md` Recommendation R3.

### 7.2 Kill Switch

The kill switch operates at three levels:

| Level | Trigger | Action | Recovery |
|-------|---------|--------|----------|
| Strategy halt | Daily loss limit or drawdown threshold | Pause strategy, cancel pending orders | Manual resume |
| Engine halt | Dead man switch timeout (no heartbeat for 2 min) | Emergency square-off all positions | Manual restart |
| System halt | Critical infrastructure failure | Cancel all pending, attempt square-off, alert | Manual intervention |

### 7.3 Risk Metrics (Prometheus)

```
risk_pre_trade_checks_total{strategy, check, result}
risk_pre_trade_rejections_total{strategy, reason}
risk_daily_pnl{strategy}
risk_drawdown_current{strategy}
risk_exposure_total{strategy}
risk_kill_switch_activations_total{level}
risk_circuit_breaker_state{strategy}     # 0=ok, 1=warning, 2=halted
```

---

## 8. AI/ML Pipeline Architecture

> **Detailed design:** See [AI_ML_ARCHITECTURE.md](AI_ML_ARCHITECTURE.md) for comprehensive specifications (Feature Store, Auto-Feature Engineering, Model Registry, RL Environment, Hyperparameter Optimization, AI Strategy Assistant, Feature Drift Detection, Shadow/Canary Deployment).

### 8.1 Overview

```
OFFLINE (Pod 7)                           ONLINE (Pod 6)
+---------------------------------+       +---------------------------+
| ML Training Pipeline            |       | ML Inference Module       |
|                                 |       |                           |
| TimescaleDB -> Feature Eng.     |       | Live Ticks -> Features    |
|    -> Model Training            |       |    -> Model.predict()     |
|    -> Validation                |       |    -> Signal Score        |
|    -> Serialize to Redis DB4    | ----> |    -> Combine with rules  |
|                                 |  load |    -> Final decision      |
| Schedule: nightly 16:00 IST    |       | Latency: <1ms inference   |
+---------------------------------+       +---------------------------+
```

### 8.2 Feature Store

| Feature Category | Features | Computation |
|-----------------|----------|-------------|
| Technical | RSI(14), MACD(12,26,9), SMA(20,50,200), EMA(9,21), BB(20,2), ATR(14) | Rolling window on OHLCV |
| Volume | Volume MA ratio, VWAP deviation, volume spike detection | Volume-based indicators |
| Pattern | Candlestick patterns (doji, hammer, engulfing), support/resistance | Pattern recognition |
| Order Flow | Bid-ask spread, trade imbalance, tick direction | Order book analysis |
| Derived | Returns (1m, 5m, 15m), volatility (realized, implied), momentum | Computed features |

### 8.3 Model Types

| Model | Framework | Use Case | Training Time | Inference Time |
|-------|-----------|----------|---------------|----------------|
| XGBoost | xgboost | Signal scoring (buy/sell/hold) | ~5 min | <0.1ms |
| LightGBM | lightgbm | Feature importance ranking | ~3 min | <0.1ms |
| LSTM | PyTorch (ONNX) | Sequence pattern recognition | ~30 min | <1ms |

### 8.4 Model Lifecycle

1. **Feature Engineering** (Pod 7): Read last N days from TimescaleDB, compute features, write feature table
2. **Training** (Pod 7): Train model on feature table, walk-forward validation, compute metrics
3. **Validation** (Pod 7): If metrics improve over current model, serialize and publish
4. **Publishing** (Pod 7): Write serialized model to Redis DB 4 with version tag
5. **Loading** (Pod 6): On startup and on Redis notification, load latest model
6. **Inference** (Pod 6): Compute features from live tick, run model.predict(), output score

---

## 9. Order Management System

> **Detailed specification:** See [OMS_ARCHITECTURE.md](OMS_ARCHITECTURE.md) for full data models,
> PyLimitBook-inspired order book structures, OMSGateway dual-mode interface, gRPC proto definition,
> order lifecycle state machine, Layer 3 risk checks, and pod extraction guide.

### 9.0 Separability (Design Principle P5)

The OMS is a **separable module** within Pod 5. All consumers access it through the `OMSGateway` abstract interface:

- **`OMS_MODE=local`** (default): `LocalOMSGateway` calls `OMSCore` in-process. Zero network overhead.
- **`OMS_MODE=remote`** (future): `GrpcOMSGateway` calls OMS via gRPC on `:50062`. OMS runs as Pod 5b.

When extracted, broker adapters (`brokers/`) travel with the OMS. Redis pub/sub (`orders:new/ack/fill`) for Pod 6 communication is already network-transparent and requires no changes.

### 9.1 Order Flow

```
Signal Source              OMS Module (Pod 5)              Broker
+----------------+        +----------------------------+  +----------+
| Pod 6: Engine  | -----> | OMSGateway (ABC)           |  |          |
| Pod 8: Paper   |  Redis |   |                        |  |          |
| Pod 5: Manual  |  pub/  | OMSCore                    |  |          |
| Webhook        |  sub   |   ├── RiskLayer3.check()   |  |          |
+----------------+        |   ├── OrderBook.add()       |  |          |
                          |   │   (SortedDict + DLL,    |  |          |
                          |   │    integer paisa prices) |  |          |
                          |   └── OrderRouter            |  |          |
                          |       .select_broker()       |->| Fyers    |
                          |       .place_order()         |  | Zerodha  |
                          |                              |  | Upstox   |
                          | OrderLifecycle               |  | Shoonya  |
                          | .track_state()               |<-+----------+
                          |   new->submitted->partial    |    fill/ack
                          |   ->filled/cancelled         |
                          |                              |
                          | FillTracker                  |
                          | .record_fill()               |
                          | .calc_slippage()             |
                          | .publish_fill() ------------>|-> Pod 6 orders:fill
                          |                              |-> Kafka order.events
                          |                              |
                          | BookPublisher                |
                          | .publish_snapshot() -------->|-> Redis oms:book:*
                          |   (bid/ask vol, spread,      |   (consumed by Pod 6
                          |    imbalance for ML)         |    OrderFlowFeatures)
                          +----------------------------+
```

### 9.2 Advanced Order Types

| Order Type | Description | Implementation |
|-----------|-------------|----------------|
| Market | Immediate execution at best price | Direct broker API call |
| Limit | Execute at specified price or better | Direct broker API call |
| Bracket | Entry + Stop Loss + Target (3 legs) | OMS manages 3 linked orders |
| Cover | Entry + Stop Loss (2 legs) | OMS manages 2 linked orders |
| GTT | Good-Till-Triggered (conditional) | OMS monitors trigger price |
| Iceberg | Large order split into smaller chunks | OMS drip-feeds to broker |
| TWAP | Time-weighted average price | OMS schedules slices over time |

### 9.3 Smart Order Routing

The OMS selects the best broker for each order based on:
1. **Broker health** -- Connection status, recent error rate
2. **Latency** -- Recent average fill latency per broker
3. **Cost** -- Brokerage charges per broker
4. **Capacity** -- Rate limits, concurrent order capacity
5. **Strategy preference** -- Strategy-level broker assignment from Orchestrator
6. **Spread awareness** -- Uses OrderBook midpoint and spread for price reasonability checks

### 9.4 Layer 3 Risk Checks (OMS-Level)

These checks run after Pod 6 pre-trade validation, as a last line of defense before broker API calls:

| # | Check | Default Limit |
|---|-------|---------------|
| 1 | Global rate limiter | 20 orders/sec |
| 2 | Per-broker rate limiter | 5 orders/sec |
| 3 | Capital sufficiency | Available > order value |
| 4 | Broker circuit breaker | CLOSED state required |
| 5 | Market hours enforcement | 09:15-15:30 IST |
| 6 | Absolute order value cap | ₹50,00,000 |

### 9.5 PyLimitBook-Inspired Data Structures

Internal order tracking uses structures adopted from the PyLimitBook project:

- **Integer prices (paisa):** All prices stored as `int` (₹2456.75 = 245675 paisa). Eliminates float comparison bugs.
- **`PriceLevelTree`:** `SortedDict` keyed by price_paisa, each value an `OrderList`. O(log N) for new price levels.
- **`OrderList`:** Doubly-linked list (DLL) of orders at same price. FIFO time priority. O(1) insert/remove.
- **`order_map`:** `dict[str, ManagedOrder]` for O(1) cancel/modify/status lookup by order_id.
- **Cached best bid/ask:** O(1) read, invalidated on mutation.

---

## 10. Simulation & Analysis

### 10.1 Backtesting Engine (Pod 8)

**Input:** Strategy config + historical date range + capital + parameters
**Output:** Performance metrics, equity curve, trade list

```
BacktestEngine.run(config)
  -> DataLoader.load(symbol, start, end)         # From TimescaleDB
  -> StrategyRunner.simulate(data, strategy)     # Tick-by-tick or bar-by-bar
     -> For each bar:
        -> strategy.on_tick(bar)
        -> if signal: SimulatedExecution.execute(signal)
           -> Apply slippage model
           -> Apply commission model
           -> Apply partial fill model
        -> Update portfolio state
  -> PerformanceCalc.compute(trades, equity)
     -> Sharpe ratio, Sortino ratio
     -> Max drawdown, max drawdown duration
     -> Win rate, profit factor
     -> Average win/loss ratio
     -> Total trades, total P&L
  -> Return BacktestResult
```

### 10.2 Paper Trading (Pod 8)

Paper trading uses the **same strategy framework as live** but with a simulated OMS:

- Subscribes to live tick streams from Redis (Pod 2)
- Runs strategies identically to Pod 6
- Orders go to SimulatedOMS instead of real broker
- SimulatedOMS applies realistic slippage, latency, partial fills
- Virtual portfolio tracked independently
- Results exposed via API (proxied through Pod 5)

**Config switch:** `EXECUTION_MODE=paper` vs `EXECUTION_MODE=live`

### 10.3 Scanner (Pod 8)

- **Chartink Integration**: Fetch alerts from Chartink API, filter by volume/score
- **Technical Screener**: Run technical conditions against live or historical data
- **Stock Selector**: Score and rank stocks by backtest performance, Sharpe, drawdown
- **Schedule**: Continuous during market hours (09:15-15:30 IST)

---

## 11. Inter-Pod Communication

### Communication Matrix

```
         Pod1  Pod2  Pod3  Pod4  Pod5  Pod6  Pod7  Pod8  Pod9  Pod10
         DB    Redis Kafka Feed  API   Eng   Wkr   Sim   FE    Mon
Pod 1    -                             TCP   TCP   TCP   TCP         TCP
Pod 2          -           TCP   TCP   TCP   TCP   TCP
Pod 3                -     TCP         TCP         TCP
Pod 4    .     TCP   TCP   -           gRPC                    HTTP
Pod 5    TCP   TCP   TCP   gRPC  -     pub/s                  HTTP
Pod 6    TCP   TCP   TCP   gRPC  pub/s -                       HTTP
Pod 7    TCP   TCP   TCP               .     -                 HTTP
Pod 8    TCP   TCP   .           HTTP        .     -           HTTP
Pod 9    .     .     .     .     HTTP  .     .     .     -
Pod 10   HTTP  HTTP  .     HTTP  HTTP  HTTP  HTTP  HTTP        -
```

### Protocol Summary

| Connection | Protocol | Port | Latency Requirement |
|-----------|----------|------|---------------------|
| Feed -> Strategy Engine (Pod 6) | gRPC (server streaming) | 50051 | <200us |
| Orchestrator (Pod 5) -> Feed | gRPC (unary) | 50051 | <100ms |
| Strategy Engine -> OMS (Pod 5) | Redis pub/sub | 6379 | <1ms |
| OMS -> Strategy Engine (fills) | Redis pub/sub | 6379 | <1ms |
| Feed -> Redis | Redis Protocol (binary XADD) | 6379 | <500us |
| Feed -> Kafka | Kafka Protocol (batched, LZ4) | 9092 | <10ms (async) |
| Backend -> Database | PostgreSQL (asyncpg) | 5432 | <5ms |
| Workers -> Database | PostgreSQL (asyncpg COPY) | 5432 | <10ms (batch) |
| Workers -> Kafka | Kafka Protocol (consumer) | 9092 | <10ms |
| Simulation -> Database | PostgreSQL (asyncpg) | 5432 | <5ms |
| Frontend -> Backend | WebSocket / HTTP | 8000 | <50ms |
| Prometheus -> All | HTTP (scrape) | various | <5s (15s interval) |

---

## 12. Failure Modes & Recovery

### Single-Pod Failures

| Failed Pod | Impact | Auto-Recovery | RTO |
|-----------|--------|---------------|-----|
| **Pod 1 (DB)** | All writes fail, reads from cache continue | K8s restarts, PV preserves data, WAL replay | <2 min |
| **Pod 2 (Redis)** | Fast path stops, Celery stalls, Engine-OMS pub/sub paused. **gRPC ticks to Engine unaffected.** | K8s restarts, AOF restore | <30s |
| **Pod 3 (Kafka)** | Slow path stops, ticks buffer in queues (50K capacity) | K8s restarts, log replay | <1 min |
| **Pod 4 (Feed)** | All market data stops, strategies get no ticks | K8s restarts, WS reconnect, resubscribe | <30s |
| **Pod 5 (API+OMS)** | API down, no order execution, existing gRPC streams continue | K8s restarts, StateReconciler repairs | <1 min |
| **Pod 6 (Engine)** | Strategy execution stops, no new orders. **Feed continues storing ticks.** | K8s restarts, reload positions from DB | <1 min |
| **Pod 7 (Workers)** | Background tasks stall, historical writes stop (Kafka buffers) | K8s restarts, Celery auto-resume | <1 min |
| **Pod 8 (Sim)** | Backtesting/paper trading unavailable. **Live trading unaffected.** | K8s restarts | <30s |
| **Pod 9 (Frontend)** | UI unavailable, trading continues via API | K8s restarts | <15s |
| **Pod 10 (Monitor)** | Metrics gap, alerts pause | K8s restarts, scrape resumes | <30s |

### Critical Observation: Feed Failure is NOT Immediately Catastrophic

- If Pod 4 crashes, Pod 6 stops receiving ticks but retains all position state
- The kill switch in Pod 6 activates after heartbeat timeout
- Existing positions can be managed via manual API calls through Pod 5
- Pod 4 restarts in ~30s and resumes tick streaming

### Multi-Pod Failure Scenarios

| Scenario | Probability | Impact | Mitigation |
|----------|------------|--------|------------|
| Feed + Engine down | Very Low | No data and no execution | Different K8s nodes via anti-affinity |
| DB + Redis down | Very Low | Complete outage | Different K8s nodes, PV backups |
| API + Engine down | Low | No new operations, feed still stores ticks | Anti-affinity rules |
| All monitoring down | Low | Blind operations | External uptime monitor (UptimeRobot) |

---

## 13. Monitoring & Observability

### Unified Metrics

**Market Data Feed Metrics (Pod 4):**
```
feed_ticks_received_total{broker, symbol}
feed_ticks_processed_total{broker}
feed_tick_processing_seconds                    # Histogram
feed_grpc_broadcast_seconds                     # <200us target
feed_redis_write_seconds                        # <500us target
feed_grpc_subscribers                           # Active gRPC consumers
feed_kafka_queue_size                           # Backpressure indicator
feed_redis_queue_size                           # Backpressure indicator
feed_websocket_connected{broker}                # 0 = disconnected
feed_gaps_detected_total{symbol}                # Sequence gaps
feed_backpressure_total{path}
feed_reconnect_attempts_total
feed_dlq_messages_total
```

**Strategy Engine Metrics (Pod 6):**
```
engine_ticks_evaluated_total{strategy}
engine_tick_evaluation_seconds{strategy}        # Histogram
engine_signals_generated_total{strategy, type}
engine_orders_published_total{strategy, side}
engine_positions_active{strategy}
engine_pnl_unrealized{strategy}
engine_pnl_realized{strategy}
engine_ml_inference_seconds                     # Histogram
engine_ml_confidence{strategy}
```

**Risk Manager Metrics (Pod 6):**
```
risk_pre_trade_checks_total{strategy, check, result}
risk_pre_trade_rejections_total{strategy, reason}
risk_daily_pnl{strategy}
risk_drawdown_current{strategy}
risk_exposure_total{strategy}
risk_kill_switch_activations_total{level}
risk_circuit_breaker_state{strategy}
```

**OMS Metrics (Pod 5):**
```
oms_orders_placed_total{broker, type, side}
oms_orders_filled_total{broker}
oms_orders_rejected_total{broker, reason}
oms_fill_latency_seconds{broker}               # Histogram
oms_slippage_bps{broker, symbol}               # Basis points
oms_active_orders
oms_advanced_orders_total{type}
```

**Strategy Orchestrator Metrics (Pod 5):**
```
orchestrator_strategy_deployments_total{type, status}
orchestrator_active_strategies{type}
orchestrator_subscription_operations_total{operation, status}
orchestrator_mdf_circuit_breaker_state
orchestrator_broker_selections_total{broker}
orchestrator_broker_score{broker, metric}
```

### Critical Alert Rules

| Alert | Expression | Severity | Action |
|-------|-----------|----------|--------|
| Feed Down | `feed_websocket_connected == 0 for 60s` | Critical | Page on-call |
| Engine Not Evaluating | `rate(engine_ticks_evaluated_total[1m]) == 0` | Critical | Check Pod 6 |
| Kill Switch Activated | `increase(risk_kill_switch_activations_total[5m]) > 0` | Critical | Investigate |
| Risk Rejection Spike | `rate(risk_pre_trade_rejections_total[5m]) > 1` | Warning | Check strategy |
| Order Rejection Spike | `rate(oms_orders_rejected_total[5m]) > 0.5` | Warning | Check broker |
| High Tick Latency | `histogram_quantile(0.99, rate(feed_tick_processing_seconds_bucket[5m])) > 0.01` | Warning | Investigate |
| Kafka Queue Growing | `feed_kafka_queue_size > 10000` | Warning | Check Kafka |
| Daily Loss Limit | `risk_daily_pnl < -threshold` | Critical | Auto-halt |

---

## 14. Security Architecture

### 14.1 Authentication & Authorization

**API Authentication (Pod 5 → Frontend/External):**

| Mechanism | Use Case | Token Lifetime |
|-----------|----------|----------------|
| JWT (access token) | API requests from frontend | 15 minutes |
| Refresh token | Token renewal | 7 days (HTTP-only cookie) |
| PIN auth | Quick re-authentication for sensitive ops (orders, kill switch) | Per-request |
| API key | Webhook endpoints (`/api/v1/webhooks/*`) | No expiry (revocable) |

**JWT Payload:**
```json
{
  "sub": "user_id",
  "username": "admin",
  "role": "admin|trader|viewer",
  "exp": 1707580800,
  "iat": 1707579900
}
```

**RBAC Roles:**

| Role | Strategies | Orders | Risk (Kill Switch) | Admin | View |
|------|-----------|--------|---------------------|-------|------|
| `admin` | CRUD + deploy | Place + cancel | Activate + resume | Full | Full |
| `trader` | Read + deploy own | Place + cancel own | View only | None | Full |
| `viewer` | Read only | Read only | View only | None | Full |

**Inter-Pod Authentication:**

| Path | Mechanism | Notes |
|------|-----------|-------|
| Pod 5 ↔ Pod 6 (gRPC) | mTLS (prod) / plaintext (dev) | K8s service mesh or manual cert rotation |
| Pod 5 ↔ Pod 4 (gRPC) | mTLS (prod) / plaintext (dev) | Same as above |
| Pod * → Redis | `requirepass` (single password) | Set via `REDIS_PASSWORD` env var |
| Pod * → TimescaleDB | Username/password per pod | Least-privilege roles (Pod 6 = read-only) |
| Pod * → Kafka | PLAINTEXT (internal) | SASL/SSL for external access only |

### 14.2 Credential Management

| Credential | Storage | Access |
|------------|---------|--------|
| Broker API keys (Fyers, Zerodha, etc.) | K8s Secrets (dev) / HashiCorp Vault (prod) | Pod 5 OMS only |
| Broker access tokens | Redis DB 2 (encrypted, short-lived) | Pod 4 + Pod 5 |
| DB credentials | K8s Secrets / Vault | Per-pod, least-privilege |
| JWT signing key | K8s Secret | Pod 5 only |
| Telegram bot token | K8s Secret | Pod 5 Notification Service |

**Broker credentials are AES-256-GCM encrypted at rest** in TimescaleDB `broker_credentials` table. Decryption key stored in Vault (prod) or K8s Secret (dev).

### 14.3 Network Security

```
                    ┌──────────── Internet ──────────────┐
                    │                                     │
                    │  ┌─────────────────────────────┐   │
                    │  │  Pod 9: Nginx (:80/:443)    │   │
                    │  │  TLS termination, WAF rules  │   │
                    │  └──────────┬──────────────────┘   │
                    │             │ HTTP (internal)       │
                    └─────────────┼───────────────────────┘
                                  │
            ┌─────────── K8s Cluster Network ──────────┐
            │                     │                     │
            │  TIER 1: Infra     TIER 2: App      TIER 3: Monitoring
            │  (Pods 1-3)        (Pods 4-9)       (Pod 10)
            │  No external       Pods 4-8: no      Grafana: internal
            │  access             ingress           only
            └──────────────────────────────────────────┘
```

**K8s NetworkPolicy rules:**
- Pods 1-3 (infra): Accept connections only from application pods (Pods 4-8)
- Pod 4 (Feed): Outbound to broker WebSockets (internet) + inbound from Pod 5/6 (gRPC)
- Pod 5 (API): Inbound from Pod 9 (Nginx) + outbound to all infra pods
- Pod 6 (Engine): No internet access. Inbound from Pod 5 (control plane) + outbound to Pod 4 (gRPC)
- Pod 9 (Nginx): Only pod with internet ingress + egress to Pod 5

### 14.4 Security Summary Table

| Layer | Implementation |
|-------|---------------|
| Broker API credentials | K8s Secrets (dev) / HashiCorp Vault (prod), AES-256-GCM encrypted in DB |
| gRPC (internal) | Plaintext in cluster, mTLS via service mesh (prod) |
| API authentication | JWT (15min) + refresh token (7d) + PIN for sensitive ops |
| Webhook authentication | API key (revocable, per-endpoint) |
| API authorization | RBAC: admin / trader / viewer roles |
| Database | SSL connections, per-pod least-privilege roles (Pod 6 = read-only) |
| Redis | `requirepass`, no public exposure |
| Kafka | PLAINTEXT internal, SASL/SSL for external |
| Network isolation | K8s NetworkPolicy per tier (infra / app / monitoring) |
| Audit logging | All orders + risk events → Kafka `order.events`, `risk.events` |
| Kill switch auth | Admin role + PIN re-authentication for manual halt |
| TLS termination | Nginx (Pod 9) with Let's Encrypt or custom certs |

### 14.5 Pod 5 Module Boundary Rules

Pod 5 houses 3 bounded contexts (see `DOMAIN_ANALYSIS.md`). Strict import boundaries are enforced:

```
services/backend/app/
├── api/v1/          # IdentityContext + API gateway
├── orchestrator/    # StrategyOrchestrationContext
├── oms/             # OrderManagementContext (separable via OMSGateway)
├── brokers/         # BrokerIntegrationContext (shared with Pod 4 via chetak-broker-common)
├── core/            # Shared infrastructure (config, database, redis_client)
└── models/          # Shared SQLAlchemy models (import OK from all modules)
```

**Import rules (enforced via ruff import linter):**

| From Module | Can Import | Cannot Import |
|-------------|-----------|---------------|
| `app/api/` | `app/core/`, `app/models/`, `app/orchestrator/` (via service interface), `app/oms/` (via OMSGateway only) | `app/oms/` internals, `app/brokers/` directly |
| `app/orchestrator/` | `app/core/`, `app/models/`, `app/oms/` (via OMSGateway only) | `app/api/`, `app/oms/` internals |
| `app/oms/` | `app/core/`, `app/models/`, `app/brokers/` (via BaseBroker only) | `app/api/`, `app/orchestrator/` |
| `app/brokers/` | `app/core/`, `chetak-broker-common` | `app/api/`, `app/orchestrator/`, `app/oms/` |

---

### 14.6 Shared Packages (DDD Shared Kernels)

Cross-pod shared code is extracted into versioned Python packages (see `DOMAIN_ANALYSIS.md` Section 12):

| Package | Contents | Consumed By | Critical Constraint |
|---------|----------|-------------|---------------------|
| `chetak-models` | NormalizedTick, OrderRequest, ManagedOrder schemas | All pods | Schema changes require version bump |
| `chetak-features` | FeatureRegistry, FeatureComputer, drift detection | Pod 6, Pod 7 | **CI parity test on every change** |
| `chetak-strategies` | BaseStrategy, IndicatorEngine, ConditionEvaluator | Pod 6, Pod 8 | **Must NOT import communication modules** |
| `chetak-broker-common` | BrokerCredentials, BrokerHealth, CircuitBreaker | Pod 4, Pod 5 | Credential handling follows 14.2 |
| `chetak-risk-common` | RiskPolicy, RiskLevel, PolicyLoader | Pod 5, Pod 6 | Reads from `risk_policies` table (see IMPLEMENTATION_BLUEPRINT.md) |
| `chetak-config-common` | ChetakBaseSettings, create_health_router(), metric helpers | All pods | Consistent /health, /ready, /metrics endpoints (see ARCHITECTURE_REVIEW.md) |

**Installation**: Each service's `requirements.txt` installs shared packages as local editable deps:
```
-e ../../packages/chetak-models
-e ../../packages/chetak-features    # Pod 6 and Pod 7 only
```

---

### 14.7 Ubiquitous Language Glossary

To prevent cross-team confusion, these terms have **context-specific meanings** (see `DOMAIN_ANALYSIS.md` Section 11):

| Term | In This Context | Means | NOT the same as |
|------|----------------|-------|-----------------|
| **Strategy** | Orchestrator (Pod 5) | `StrategyDeployment` -- session with subscriptions, costs, broker assignment | Engine's executable `BaseStrategy` |
| **Strategy** | Engine (Pod 6) | `BaseStrategy` -- executable code with `on_tick()`, `on_signal()` callbacks | Orchestrator's deployment session |
| **Strategy** | Simulation (Pod 8) | `SimulationSession` / `BacktestRun` -- same code, historical replay | Live Engine execution |
| **Order** | Engine (Pod 6) | `OrderRequest` -- immutable, pre-risk signal-derived intent | OMS's mutable `ManagedOrder` |
| **Order** | OMS (Pod 5) | `ManagedOrder` -- mutable entity with lifecycle state machine | Engine's immutable `OrderRequest` |
| **Position** | Engine (Pod 6) | `Position` -- per-strategy live position with P&L, trailing stops | API's read-only `PositionSnapshot` |
| **Position** | API (Pod 5) | `PositionSnapshot` -- aggregated read-only view for frontend | Engine's live mutable `Position` |
| **Risk** | Engine (Pod 6) | `PreTradeRisk` -- Layer 1-2 inline pre-trade checks | OMS's `OrderRisk` (Layer 3) |
| **Risk** | OMS (Pod 5) | `OrderRisk` -- Layer 3 rate limiting, capital, broker health | Engine's `PreTradeRisk` (Layer 1-2) |
| **Alert** | Notifications | `TradingAlert` -- user-facing (e.g., "RELIANCE hit target") | Monitoring's `SystemAlert` |
| **Alert** | Monitoring (Pod 10) | `SystemAlert` -- infra alert (e.g., "Redis down") | Notification's `TradingAlert` |

---

## 15. Scaling Roadmap: 10 -> 20 Pods

### When to Scale

| Trigger | Current Limit | Symptom | Action |
|---------|--------------|---------|--------|
| >5,000 symbols | 1 Feed Processor | gRPC latency >500us p99 | Add Feed Processor B (Pod 11) |
| >20 strategies | Co-located Engine | Tick eval >2ms p99 | Scale Engine CPU or add Engine B (Pod 12) |
| >10K ticks/sec writes | Co-located Historical Writer | Kafka consumer lag >1000 | Extract to dedicated Pod 13 |
| Kafka durability SLA | Single broker | Business requires replay guarantee | Add 2 Kafka brokers (Pods 14-15) |
| Heavy ML training | Co-located with Workers | Training delays task execution | Extract ML to dedicated Pod 16 |
| Heavy backtesting | Pod 8 at capacity | Backtest queue >10 | Add Simulation Pod B (Pod 17) |
| Read-heavy analytics | Single DB | Query latency >100ms | Add read replica (Pod 18) |

### Splitting Guide

| Co-location | How to Split | Config Change |
|-------------|-------------|---------------|
| Backend + OMS (Pod 5) | Set `OMS_MODE=standalone` | Environment variable |
| Backend + Orchestrator (Pod 5) | Set `ORCHESTRATOR_MODE=standalone` | Environment variable |
| Workers + Historical Writer (Pod 7) | Set `HISTORICAL_WRITER_ENABLED=false` | Environment variable |
| Workers + ML Training (Pod 7) | Set `ML_TRAINING_ENABLED=false` | Environment variable |
| Monitoring (Pod 10) | Separate docker-compose services | docker-compose.yml |
| Strategy Engine + ML (Pod 6) | Set `ML_INFERENCE_ENABLED=false`, deploy ML pod | Environment variable |

---

## 16. Implementation Phases

> **Authoritative timeline:** See [IMPLEMENTATION_BLUEPRINT.md](IMPLEMENTATION_BLUEPRINT.md) Section 9 for the detailed phase-by-phase plan with file-level specifications. The summary below is kept in sync.
>
> **Status as of 2026-02-14:** Phases 0-7 complete (Pods 4-9 implemented). Frontend SPA live with 13 pages, 9 new backend API groups, 4 Alembic migrations. See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for details.

| Phase | Scope | Hours | Key Deliverables | Status |
|-------|-------|-------|-----------------|--------|
| 0-1 | Scaffold + Shared Packages | 12 | `main-system/`, 6 chetak-* packages, TimescaleDB DDL | **DONE** |
| 2 | Feed Processor (Pod 4) | 60 | Shared package migration, Kafka keying, health router | **DONE** (42 tests) |
| 3 | Strategy Engine (Pod 6) | 40 | gRPC stubs, shared package migration, gap fill (kafka, db, control plane, EOD) | **DONE** (42 tests) |
| 4 | Backend + OMS (Pod 5) | 50 | Core infra, OMS (gateway, risk L3, slippage), API, Orchestrator | **DONE** (29 tests) |
| 5 | Workers (Pod 7) | 20 | Historical Writer, ML pipeline, Celery tasks (order, data, maintenance, notification) | **DONE** |
| 6 | Simulation (Pod 8) | 25 | Backtester, paper trading, scanner, walk-forward, API routes | **DONE** (9 tests) |
| 7 | Frontend (Pod 9) | 20 | React SPA (13 pages), Nginx reverse proxy, Zustand + React Query, 7 API modules | **DONE** |
| 8 | Docker Integration | 8 | Unified Docker Compose for all 10 pods | PENDING |
| 9 | Monitoring (Pod 10) | 15 | Prometheus, Grafana dashboards, Loki, alert rules | PENDING |
| 10 | Hardening | 25 | Load test, chaos test, security audit, K8s manifests, CI/CD | PENDING |
| **Total** | | **~275 hours** | | **80% complete** |

**Critical path:** Phases 0-7 complete. Phase 8 (Docker Integration) is the next prerequisite for full-stack local development, then Phase 9 (Monitoring) and Phase 10 (Hardening).

**Next steps:** Phase 8 (Docker Integration) to unify all pods into a single `docker compose up` workflow.

---

## 17. Appendix: Technology Decisions

### Technology Stack

| Area | Choice | Version |
|------|--------|---------|
| Language | Python 3.12+ | 3.12+ |
| Web Framework | FastAPI | Latest |
| JSON Parsing | orjson | 3.9+ |
| Validation | Pydantic v2 | 2.5+ |
| Critical Path IPC | gRPC Streaming | grpcio 1.60+ |
| Fast Path | Redis Streams (binary) | Redis 7.2+ |
| Durable Path | Kafka (LZ4 batched) | 3.6+ |
| Binary Encoding | struct (40 bytes) | stdlib |
| Symbol Hashing | xxhash (P0 fix) | 3.4+ |
| DB Driver | asyncpg | 0.29+ |
| Database | TimescaleDB (PostgreSQL 14) | Latest |
| Task Queue | Celery | Latest |
| ML Training | XGBoost, LightGBM, PyTorch | Latest |
| ML Inference | ONNX Runtime | Latest |
| Frontend | React 18 + TypeScript + Vite | Latest |
| State Management | Zustand | Latest |
| Charts | Lightweight Charts | Latest |
| Metrics | Prometheus + Grafana | Latest |
| Logging | Loki + Promtail | Latest |
| Containers | Docker, Kubernetes | Latest |

### Decision Log

| Decision | Alternatives Considered | Rationale |
|----------|------------------------|-----------|
| 1 Feed Processor (not 2) | 2 with broker-affinity shards | 5K symbols at ~1K ticks/sec is manageable with backpressure; saves 1 pod |
| Dedicated Strategy Engine | Co-located with Backend | Tick evaluation needs dedicated CPU; risk isolation from API serving |
| Dedicated Simulation pod | Co-located with Workers | Backtesting is CPU-bursty; should not starve live historical writes |
| Consolidated monitoring (1 pod) | 2 separate pods | At 10-pod scale, monitoring load is light; saves 1 pod |
| Redis pub/sub for Engine-OMS | gRPC between pods | <1ms latency, simpler than bidirectional gRPC, Redis already present |
| ML co-located in Engine | Separate ML pod | Inference is lightweight (<1ms); training in Workers is sufficient |
| Kafka KRaft (no Zookeeper) | Kafka + Zookeeper | Saves 1 pod, simpler operations |
| 6 Kafka partitions | 12 | Sufficient for 1 consumer group |
| REST API for Orchestrator | gRPC service | Simpler for 20-strategy scale |

---

## 18. Appendix: HFT vs Retail Scope (Design Gap Checklist)

Chetak is designed for **retail algorithmic / mid-frequency trading** (NSE/BSE, 4 brokers, 5K symbols). This section documents what the system has vs. what institutional HFT typically requires, and provides a checklist for future HFT upgrades.

### 18.1 Chetak Capabilities (Aligned for Retail Algo)

| Component | Implementation | Latency Target |
|-----------|----------------|----------------|
| Market data ingestion | WebSocket from brokers, tiered dispatch (gRPC/Redis/Kafka) | gRPC internal <200µs |
| Order processing | Redis pub/sub Engine→OMS | <1ms |
| Order book | PyLimitBook-inspired (OMS): SortedDict + DLL, integer prices | O(1) cancel/modify |
| Risk management | 3-layer (PreTrade, RealTime, KillSwitch) | Inline, zero network latency |
| ML inference | Co-located in Engine (XGBoost/LightGBM/ONNX) | <1ms |
| Latency measurement | Prometheus histograms (tick eval, ML, order publish) | Stage-level budgets |
| Performance roadmap | uvloop, hiredis, msgspec, numba, SIMD (STRATEGY_ENGINE §18.4) | Documented |

### 18.2 Intentionally Not Adopted (Retail Scope)

| Component | Rationale (from MARKET_DATA_FEED_RESEARCH.md) |
|-----------|-----------------------------------------------|
| FPGA / hardware acceleration | Overkill for current scale (~10K tps) |
| Co-location / exchange proximity | Expensive; not necessary for NSE/BSE retail |
| Kernel bypass (DPDK, Solarflare) | Diminishing returns for <1ms improvement |
| C++/Rust critical path | Python sufficient for 10K tps |

### 18.3 HFT Upgrade Checklist (Future)

If targeting **institutional HFT** (sub-50µs order-to-confirm, co-location):

| # | Component | Status | Notes |
|---|-----------|--------|------|
| 1 | Co-location / exchange proximity | Not adopted | Place servers in same DC as NSE/BSE |
| 2 | Direct exchange feeds (FIX, ITCH, SBE) | Broker WebSocket only | Bypass broker; decode exchange protocols |
| 3 | FPGA or C++/Rust critical path | Python | Hardware or native code for feed decode + order path |
| 4 | Kernel bypass (DPDK, Solarflare) | Standard TCP | Ultra-low latency NICs |
| 5 | PTP / precise time sync | Not specified | Microsecond coordination across pods |
| 6 | Sub-50µs order-to-confirm | Target ~2ms internal + broker | Requires all above |

**Reference:** `MARKET_DATA_FEED_RESEARCH.md` documents the adoption vs. non-adoption rationale.
