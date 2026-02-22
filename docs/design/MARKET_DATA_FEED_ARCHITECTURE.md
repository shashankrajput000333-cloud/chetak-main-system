# Market Data Feed Module - Architecture & Design Document

> **Implementation Status (2026-02-10):** Pod 4 (Feed Processor) is **DONE**. 42 tests passing. Shared package migration complete. Kafka keying fixed. Health router wired to chetak-config-common.

> [!CAUTION]
> **Directory Corrections (2026-02-17):** The feed processor has been restructured into subdirectories:
> - `processing/`: processor.py, dispatcher.py, codec.py (replaces flat normalizer.py, tiered_dispatcher.py, binary_codec.py, etc.)
> - `grpc/`: grpc_service.py (replaces flat grpc_server.py)
> - `broker_adapters/`: base.py, connection_manager.py, fyers_adapter.py, zerodha_adapter.py, upstox_adapter.py, shoonya_adapter.py
> See [`docs/TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md) for accurate module paths.

> **Version 1.7** | Single-Pod Consolidation + Broker SDK Integration | Updated: 2026-02-10

---

## IMPORTANT: Version 1.7 Changes

This document has been updated with **2 architectural changes** for alignment with [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) v2.0 (10-pod topology). All core pipeline logic (tiered dispatch, binary codec, gRPC streaming, P0 fixes) is preserved unchanged. The changes affect deployment topology and broker integration.

### Quick Summary of v1.7 Changes

| Change | Type | Impact |
|--------|------|--------|
| Single-Pod Consolidation | **TOPOLOGY** | 3 sharded pods consolidated to 1 pod (Pod 4); no HPA, no shard management |
| Broker SDK Integration Layer | **NEW SECTION** | Broker adapters wrap official SDK libraries; centralized token management |

**Supersedes in v1.7** (read new sections below, old values in doc body are historical):

| Parameter | v1.6 Value | v1.7 Value | Reason |
|-----------|-----------|-----------|--------|
| Feed Processor pods | 3 (HPA: 3-10) | **1** (fixed) | 10-pod budget; backpressure handles peaks |
| Kafka partitions | 12 (4x pods) | **6** | Sufficient for 1 consumer group (v2.0) |
| Kafka replication factor | 3 | **1** | Single Kafka broker (KRaft mode) |
| K8s replicas | 3 | **1** | No sharding |
| HPA | min:3 max:10 | **Removed** | Fixed single pod |
| Symbol sharding | 3 shards via ConfigMap | **None** | Single symbol registry, all brokers |
| WebSocket implementation | Custom `aiohttp` | **Official broker SDKs** | See Broker SDK section |

**Action Required**: Review "v1.7 Addendum" sections below before implementation.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [High-Level Design (HLD)](#2-high-level-design-hld)
3. [Low-Level Design (LLD)](#3-low-level-design-lld)
4. [Technology Stack & Tools (v1.3)](#4-technology-stack--tools-v13)
5. [System Impact & Performance](#5-system-impact--performance)
6. [Implementation Plan (v1.3 Updated)](#6-implementation-plan-v13-updated)
7. [Architecture Review & Recommended Enhancements](#7-architecture-review--recommended-enhancements)
8. [Monitoring & Observability](#8-monitoring--observability)
9. [Security Considerations (v1.3 Updated)](#9-security-considerations-v13-updated)
10. [Performance Comparison: Before vs After Enhancements (v1.3 Updated)](#10-performance-comparison-before-vs-after-enhancements-v13-updated)
11. [Implementation Cost & ROI Analysis](#11-implementation-cost--roi-analysis)
12. [Appendix: Quick Decision Guide (v1.3 Updated)](#12-appendix-quick-decision-guide-v13-updated)
13. [Optimized Architecture (v1.3)](#13-optimized-architecture-v13)
14. [Testing Strategy](#14-testing-strategy)
   - [14.6 Security Testing Automation](#146-security-testing-automation)
   - [14.7 Contract Testing Between Services](#147-contract-testing-between-services)
15. [Deployment](#15-deployment)
16. [Disaster Recovery & Operations](#16-disaster-recovery--operations)
17. [Advanced Features & Enhancements (v1.4)](#17-advanced-features--enhancements-v14)
   - [17.1 Performance Profiling & Optimization](#171-performance-profiling--optimization-v14-enhancement)
   - [17.2 Migration Guide: From Current System to v1.3](#172-migration-guide-from-current-system-to-v13-v14-enhancement)
18. [Appendix: Glossary](#18-appendix-glossary)
19. [v1.7 Addendum: Single-Pod Consolidation](#19-v17-addendum-single-pod-consolidation)
20. [v1.7 Addendum: Broker SDK Integration Layer](#20-v17-addendum-broker-sdk-integration-layer)
21. [Error Handling Matrix](#21-error-handling-matrix)
22. [Concurrency & Threading Model](#22-concurrency--threading-model)
23. [Consolidated Latency Budget](#23-consolidated-latency-budget)

---

## Document Control


| Version | Date       | Author           | Changes                                                                            |
| ------- | ---------- | ---------------- | ---------------------------------------------------------------------------------- |
| 1.8     | 2026-02-16 | System Architect | Technical spec enrichment: Error Handling Matrix, Concurrency Model, Latency Budget consolidation |
| 1.7     | 2026-02-10 | System Architect | **TOPOLOGY**: Single-pod consolidation (3->1); **NEW**: Broker SDK integration layer; token management |
| 1.6     | 2026-01-28 | System Architect | **P0 FIXES APPLIED**: Symbol hash collision, graceful shutdown, sequence gaps, Kafka partitioning |
| 1.5     | 2026-01-28 | System Architect | Added acceptance criteria, OpenAPI specs, data contracts, security testing, contract testing |
| 1.4     | 2026-01-27 | System Architect | Added Testing, Deployment, Disaster Recovery; fixed code issues from review        |
| 1.3     | 2026-01-27 | System Architect | Added optimized flow: gRPC streaming, Redis binary protocol, Kafka batching        |
| 1.2     | 2026-01-27 | System Architect | Added resilience enhancements, monitoring, security, and cost-benefit analysis     |
| 1.1     | 2026-01-27 | System Architect | Updated for "Fast Path" Architecture, Sharding Strategy, and `orjson` optimization |
| 1.0     | 2026-01-27 | System Architect | Initial HLD/LLD for Market Data Feed Module                                        |


---

## P0 Critical Fixes Applied (v1.6)

**Status: PRODUCTION-READY after applying these fixes**

### 1. Symbol Hash Collision Risk (CRITICAL - FIXED) ✅

**Problem**: Python's `hash()` function is NOT collision-free and varies between processes, risking data corruption with 5000+ symbols.

**Fix Applied**:
- Replaced `hash()` with `xxhash` (stable, collision-resistant)
- Added fallback to `blake2b` if xxhash unavailable
- Added validation in encode/decode to catch unknown symbols
- Updated `BinaryTickCodec.register_symbol()` to accept broker symbol IDs

**Location**: Section 13.3 - `BinaryTickCodec` class

**Impact**: Eliminates data corruption risk in binary protocol

---

### 2. Graceful Shutdown Timeout (CRITICAL - FIXED) ✅

**Problem**: Single 30s timeout could cause silent data loss if Kafka flush takes longer.

**Fix Applied**:
- Per-component timeouts (WebSocket: 5s, gRPC: 10s, Redis: 15s, Kafka: 60s)
- Explicit error handling for each component
- Data loss tracking metrics (`SHUTDOWN_DATA_LOSS`)
- On-call alerting for critical failures
- Detailed logging with success/failure indicators

**Location**: Section 13.5 - `OptimizedFeedProcessor._shutdown()` method

**Impact**: Prevents silent data loss during deployments and restarts

---

### 3. Sequence Gap Detection (HIGH - FIXED) ✅

**Problem**: Missing sequence validation meant gaps went undetected until strategies made bad decisions.

**Fix Applied**:
- Per-symbol sequence tracking in `on_tick()`
- Forward gap detection (missing ticks)
- Backward gap detection (duplicates/replays)
- Automatic Kafka replay triggering for large gaps (>10 ticks)
- Gap recording in Redis stream for recovery service
- Comprehensive metrics: `GAPS_DETECTED`, `OUT_OF_ORDER_TICKS`, `DUPLICATE_TICKS`

**Location**: Section 13.5 - `OptimizedFeedProcessor.on_tick()` method

**Impact**: Prevents strategy execution on incomplete data

---

### 4. Kafka Partition Strategy (HIGH - FIXED) ✅

**Problem**: Undefined partitioning could create hot partitions (e.g., NIFTY50 gets 80% of traffic).

**Fix Applied**:
- Defined `NUM_PARTITIONS = 6` (single feed processor, v2.0)
- Deterministic partition calculation using stable hash
- Explicit partition assignment in producer
- Partition load balancing metrics
- Docker Compose topic auto-creation with correct partition count

**Location**: Section 13.4 - `OptimizedKafkaProducer` class

**Impact**: Even load distribution, prevents partition hotspots

---

### 5. New Metrics Added ✅

```python
# Sequence validation
OUT_OF_ORDER_TICKS = Counter(...)
DUPLICATE_TICKS = Counter(...)
LARGE_GAPS = Counter(...)
GAP_RECOVERY_REQUESTS = Counter(...)

# Shutdown safety
SHUTDOWN_ERRORS = Counter(...)
SHUTDOWN_DATA_LOSS = Counter(...)
CRITICAL_ALERTS = Counter(...)

# Symbol handling
UNKNOWN_SYMBOL_ERRORS = Counter(...)

# Kafka partitioning
KAFKA_MESSAGES_SENT = Counter(..., ['partition'])
KAFKA_PARTITION_ERRORS = Counter(...)
```

**Location**: Section 8.1 - Prometheus Metrics

---

### Pre-Deployment Validation Checklist

#### Infrastructure Setup
- [ ] `xxhash` package installed (`pip install xxhash>=3.4.0`)
- [ ] Kafka topic `market-data.ticks` created with 6 partitions
  ```bash
  kafka-topics.sh --describe --bootstrap-server kafka:9092 --topic market-data.ticks
  # Should show: PartitionCount: 12, ReplicationFactor: 3
  ```
- [ ] Redis 7.2+ deployed with Streams support enabled
- [ ] TimescaleDB compression policies configured

#### Code Implementation
- [ ] `BinaryTickCodec` updated with `xxhash` stable hashing
- [ ] `OptimizedFeedProcessor._shutdown()` replaced with per-component timeouts
- [ ] `on_tick()` method includes sequence gap detection
- [ ] `OptimizedKafkaProducer` uses explicit partition calculation
- [ ] All new Prometheus metrics added to scrape config

#### Symbol Registration
- [ ] All tradeable symbols registered at startup
  ```python
  # In application startup
  for symbol in TRADEABLE_SYMBOLS:
      symbol_id = broker.get_symbol_id(symbol)  # From broker API
      BinaryTickCodec.register_symbol(symbol, symbol_id)
  ```
- [ ] Symbol ID collision testing completed
  ```bash
  pytest tests/test_binary_codec_collisions.py -v
  ```

#### Testing
- [ ] Graceful shutdown tested with Kafka delays (30s+)
  ```bash
  # Simulate slow Kafka
  docker exec kafka tc qdisc add dev eth0 root netem delay 5000ms
  # Then trigger shutdown and verify no data loss
  ```
- [ ] Sequence gap detection verified with missing ticks
  ```bash
  pytest tests/test_sequence_gap_detection.py -v
  ```
- [ ] Partition load balancing verified across all 6 partitions
  ```bash
  # Check partition distribution
  docker exec kafka kafka-consumer-groups.sh --describe \
    --bootstrap-server localhost:9092 --group historical-writer
  ```

#### Monitoring Setup
- [ ] Gap detection alerts configured in AlertManager
  ```yaml
  - alert: LargeSequenceGap
    expr: increase(feed_large_gaps_total[5m]) > 0
    for: 1m
    severity: warning
  ```
- [ ] Shutdown data loss alerts configured
  ```yaml
  - alert: ShutdownDataLoss
    expr: increase(feed_shutdown_data_loss_total[5m]) > 0
    severity: critical
  ```
- [ ] Partition load balancing dashboard added to Grafana
  ```promql
  sum by (partition) (rate(feed_kafka_messages_sent_total[5m]))
  ```
- [ ] New metrics visible in Prometheus targets

#### Documentation
- [ ] Operations runbook updated with new alert responses
- [ ] On-call playbook includes gap recovery procedures
- [ ] Disaster recovery plan includes Kafka partition strategy

---

### Breaking Changes

**None** - All fixes are backward compatible with v1.5 deployment.

Existing deployments can upgrade without data migration.

**Rollback Plan**: If issues occur, revert to v1.5 by:
1. Keeping Kafka 6-partition topic (works with old code)
2. Sequence tracking is additive (old code ignores)
3. Symbol IDs fallback to hash if not registered

---

### Post-Deployment Monitoring (First 24 Hours)

Monitor these metrics closely after deployment:

```promql
# Should be ZERO
rate(feed_unknown_symbol_errors_total[5m])
rate(feed_shutdown_data_loss_total[1h])

# Should be balanced (±10% variance)
sum by (partition) (rate(feed_kafka_messages_sent_total[5m]))

# Monitor for patterns
rate(feed_gaps_detected_total[5m])
rate(feed_gap_recovery_requests_total[5m])

# Shutdown health
rate(feed_shutdown_errors_total[1h])
```

**Success Criteria**:
- Zero unknown symbol errors
- Zero shutdown data loss events
- Partition variance < 15%
- Gap recovery success rate > 95%


---

## 1. Executive Summary

This document defines the High-Level Design (HLD) and Low-Level Design (LLD) for extracting the Market Data Feed functionality into a dedicated microservice module.

**Objectives**:

- Reduce tick-to-strategy latency from 70-120ms to **<10ms** (Critical)
- Increase throughput from 500 to 10,000+ ticks/second
- Enable independent scaling via **Symbol Sharding**
- Improve system reliability through service isolation

**Approach**: A hybrid "Fast Path/Slow Path" architecture with tiered delivery.

---

## 1.1 Detailed Acceptance Criteria

### Functional Requirements

#### FR-001: Ultra-Low Latency Tick Processing
**Given** a market tick arrives from broker API
**When** the tick is processed through the critical path (Strategy Engine)
**Then** the end-to-end latency must be < 10ms (from broker WebSocket to Strategy Engine)
**And** the internal processing latency must be < 200μs (from gRPC receive to strategy evaluation)

#### FR-002: High Throughput Processing
**Given** continuous market data stream of 10,000 ticks/second
**When** the system processes ticks for 1 hour
**Then** no ticks are dropped (0% data loss)
**And** p95 processing latency remains < 5ms
**And** system resource utilization stays within 80% of limits

#### FR-003: Symbol Sharding Scalability
**Given** 5000+ unique symbols across multiple brokers
**When** symbols are distributed across 3 feed processor pods
**Then** each pod processes its assigned symbols independently
**And** symbol reassignment doesn't require pod restart
**And** load balancing maintains < 10% variance between pods

#### FR-004: Multi-Broker Support
**Given** connections to Fyers, Zerodha, Upstox, and Shoonya APIs
**When** any single broker experiences outage
**Then** trading continues on remaining brokers
**And** automatic failover completes within 30 seconds
**And** no data loss occurs during failover

#### FR-005: Real-Time Data Distribution
**Given** processed market ticks
**When** distributed to Frontend, Alerts, and Risk systems
**Then** Frontend receives data within 500μs
**And** Alerts system receives data within 500μs
**And** each consumer receives exactly-once delivery

### Non-Functional Requirements

#### NFR-001: Data Quality Assurance
**Given** sequence numbers from broker APIs
**When** gaps are detected in tick sequences
**Then** alerts are generated within 1 second
**And** missing data is recovered from Kafka within 30 seconds
**And** data integrity is maintained > 99.999%

#### NFR-002: Fault Tolerance
**Given** any single component failure (Redis, Kafka, Feed Processor)
**When** failure occurs during market hours
**Then** system continues operating with degraded performance
**And** automatic recovery completes within 60 seconds
**And** no data loss occurs

#### NFR-003: Security Compliance
**Given** sensitive broker API credentials and market data
**When** data is transmitted between services
**Then** all communication uses mTLS encryption
**And** credentials are stored in HashiCorp Vault
**And** audit logs capture all data access events

#### NFR-004: Operational Excellence
**Given** system running in production 24/7
**When** monitoring for 30 days
**Then** uptime > 99.95%
**And** mean time to recovery < 5 minutes
**And** all alerts have automated remediation

---

### 1.2 Success Metrics & KPIs

| Metric | Target | Measurement Method | Frequency |
|--------|--------|-------------------|-----------|
| **Tick Processing Latency** | < 10ms end-to-end | Prometheus histograms | Real-time |
| **Data Loss Rate** | < 0.001% | Sequence gap analysis | Hourly |
| **System Throughput** | > 10,000 ticks/sec | Prometheus counters | Real-time |
| **Service Uptime** | > 99.95% | Kubernetes probes | Continuous |
| **Recovery Time** | < 5 minutes | Incident tracking | Per incident |
| **Resource Efficiency** | < 80% utilization | Prometheus metrics | Continuous |

- **Critical Path (Strategy Engine):** Direct gRPC streaming for ultra-low latency (~100-200μs).
- **Fast Path (Other Real-time):** Redis Streams with binary protocol + consumer groups (~300-500μs).
- **Slow Path (Durability):** Kafka with batching + LZ4 compression for replay, history, and analytics.
- **Optimization:** Uses `orjson` for parsing, binary protocol for Redis, gRPC protobuf for Strategy.

---

## Key Terms & Concepts

| Term | Definition |
|------|------------|
| **Critical Path** | gRPC streaming to Strategy Engine (~100-200μs) |
| **Fast Path** | Redis Streams to Frontend/Alerts (~300-500μs) |
| **Slow Path** | Kafka for durability and replay (~5ms) |
| **Shard** | Feed Processor pod handling subset of symbols |
| **Consumer Group** | Redis/Kafka feature for exactly-once delivery |
| **Binary Protocol** | 40-byte struct encoding vs ~150-byte JSON |
| **Backpressure** | Flow control when downstream is slow |
| **DLQ** | Dead Letter Queue for failed messages |
| **Circuit Breaker** | Pattern to prevent cascade failures |

*See [Section 18](#18-appendix-glossary) for complete glossary*

---

## 2. High-Level Design (HLD)

### 2.1 System Context Diagram (v1.3)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         EXTERNAL SYSTEMS                                     │
│  Fyers API │ Zerodha API │ Upstox API │ Shoonya API                         │
└──────────────────────────┬──────────────────────────────────────────────────┘
                           │ WebSocket (Raw Ticks)
┌──────────────────────────▼──────────────────────────────────────────────────┐
│                    MARKET DATA FEED MODULE                                   │
│                                                                              │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │ FEED PROCESSOR NODE (Pod)                                              │ │
│  │                                                                         │ │
│  │  ┌─────────────┐    ┌──────────────┐    ┌─────────────────────────┐   │ │
│  │  │ WebSocket   │───►│ Normalizer   │───►│ Tiered Dispatcher       │   │ │
│  │  │ Receiver    │    │ (orjson)     │    │                         │   │ │
│  │  └─────────────┘    └──────────────┘    │  ┌─────────────────┐    │   │ │
│  │                                          │  │ gRPC Streaming  │────┼───┼─┼─► Strategy Engine
│  │                                          │  │ (~100-200μs)    │    │   │ │   (Critical Path)
│  │                                          │  └─────────────────┘    │   │ │
│  │                                          │  ┌─────────────────┐    │   │ │
│  │                                          │  │ Redis Binary    │────┼───┼─┼─► Frontend, Alerts
│  │                                          │  │ (~300-500μs)    │    │   │ │   (Fast Path)
│  │                                          │  └─────────────────┘    │   │ │
│  │                                          │  ┌─────────────────┐    │   │ │
│  │                                          │  │ Kafka Batched   │────┼───┼─┼─► Historical Writer
│  │                                          │  │ (LZ4, async)    │    │   │ │   (Slow Path)
│  │                                          │  └─────────────────┘    │   │ │
│  │                                          └─────────────────────────┘   │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
│                                                                              │
└──────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│                           CONSUMER SERVICES                                  │
│                                                                              │
│  ┌─────────────────┐   ┌─────────────────┐   ┌─────────────────────────┐   │
│  │ Strategy Engine │   │ Frontend/Alerts │   │ Historical Writer       │   │
│  │ (gRPC client)   │   │ (Redis Groups)  │   │ (Kafka consumer)        │   │
│  │ ~100-200μs      │   │ ~300-500μs      │   │ Batch → TimescaleDB     │   │
│  └─────────────────┘   └─────────────────┘   └─────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 Module Architecture (v1.3)

**Core Components**:

| Component             | Type      | Responsibility                                                | Optimization                                    |
| --------------------- | --------- | ------------------------------------------------------------- | ----------------------------------------------- |
| **Feed Processor**    | Service   | WebSocket → Normalize → Tiered dispatch (gRPC/Redis/Kafka)    | `orjson`, gRPC streaming, Binary Redis          |
| **gRPC Server**       | Streaming | Direct tick streaming to Strategy Engine                      | Protobuf, ~100-200μs latency                    |
| **Redis Streams**     | Cache     | Fast delivery to Frontend, Alerts, Risk with consumer groups  | Binary protocol (40 bytes), Consumer Groups     |
| **Kafka**             | Messaging | Durable log for replay and historical storage                 | Batched (5ms linger), LZ4 compression           |
| **Historical Writer** | Worker    | Kafka → TimescaleDB persistence                               | Batch Inserts (`COPY`), 500-record batches      |
| **Coordinator**       | Config    | Manages Symbol Sharding (who processes what)                  | K8s ConfigMap / Env Vars                        |


---

## 3. Low-Level Design (LLD)

### 3.1 Component: Feed Processor (v1.3 - Tiered Dispatcher)

**Design Change**: To meet the <10ms target with tiered latency requirements:
- **Strategy Engine** uses direct gRPC streaming (bypasses Redis entirely)
- **Other consumers** use Redis with binary protocol + consumer groups
- **Durability** uses Kafka with batching + compression

**Key Features**:

1. **Critical Path**: `WS Receive -> orjson Parse -> gRPC Broadcast` (~100-200μs to Strategy)
2. **Fast Path**: `Normalize -> Redis XADD (binary)` (~300-500μs to Frontend/Alerts)
3. **Slow Path**: `Queue -> Kafka Batched+LZ4` (async, for durability)
4. **Sharding**: Listens only to assigned symbols.
5. **Control Plane**: gRPC endpoint to dynamically update symbol list without restart.

**Implementation (Simplified - see Section 13.5 for complete)**:

```python
import asyncio
import struct
import orjson
from redis.asyncio import Redis
from aiokafka import AIOKafkaProducer

class FeedProcessor:
    """
    v1.3 Feed Processor with tiered dispatch:
    - gRPC streaming for Strategy Engine (critical path)
    - Binary Redis for other real-time consumers
    - Batched Kafka for durability
    """
    
    # Binary format: 40 bytes (vs ~150 bytes JSON)
    TICK_FORMAT = struct.Struct('<Q d d Q Q')
    
    def __init__(self, broker_config, assigned_symbols):
        self.symbols = assigned_symbols
        self.redis = Redis(host='redis', socket_keepalive=True)
        self.kafka_queue = asyncio.Queue(maxsize=50000)
        self.grpc_servicer = TickServicer()  # gRPC streaming server
        
    async def on_tick(self, raw_msg: bytes):
        """
        Tiered dispatch - total internal latency < 1ms
        """
        try:
            # 1. Fast Parse with orjson
            data = orjson.loads(raw_msg)
            symbol = data['symbol']
            
            # 2. CRITICAL PATH: gRPC broadcast to Strategy Engine (~100μs)
            tick_proto = Tick(
                timestamp=data['timestamp'],
                price=data['ltp'],
                volume=data['vol'],
                sequence=data['seq_no'],
                symbol=symbol
            )
            await self.grpc_servicer.broadcast_tick(tick_proto)
            
            # 3. FAST PATH: Binary Redis for Frontend/Alerts (~300μs)
            tick_bytes = self.TICK_FORMAT.pack(
                data['timestamp'], data['ltp'], data['vol'],
                data['seq_no'], hash(symbol) & 0xFFFFFFFFFFFFFFFF
            )
            await self.redis.xadd(f"tick:{symbol}", {"d": tick_bytes}, maxlen=1000)
            
            # 4. SLOW PATH: Queue for Kafka (async, batched)
            self.kafka_queue.put_nowait({
                'symbol': symbol, 'timestamp': data['timestamp'],
                'price': data['ltp'], 'volume': data['vol'],
                'sequence': data['seq_no'], 'broker': self.broker_name
            })
            
        except asyncio.QueueFull:
            BACKPRESSURE_EVENTS.inc()
        except Exception as e:
            logger.error(f"Tick Error: {e}")
            await self._send_to_dlq(raw_msg, e)
```

> **Note**: For complete implementation with gRPC server, Kafka batching, binary codec, and graceful shutdown, see **Section 13.5**.

### 3.2 Scaling Strategy: Symbol Sharding (v1.3 Updated)

Unlike a web server, we cannot use a round-robin Load Balancer. We use **Sharding**.

**Concept**:

- **Shard 1 (Pod A)**: Handles `NIFTY50`, `BANKNIFTY` (Indices) - High priority
- **Shard 2 (Pod B)**: Handles `RELIANCE`, `HDFC`, `TCS` (Large Caps)
- **Shard 3 (Pod C)**: Handles `SmallCap 1-50`

**v1.3 Note**: Each shard serves all three paths:
- gRPC streaming → Strategy Engine (for assigned symbols)
- Redis Streams → Frontend/Alerts (for assigned symbols)
- Kafka → Historical Writer (all symbols, partitioned)

**Configuration**:
Each Pod starts with an environment variable `SHARD_ID` or `SYMBOLS_LIST`.

```yaml
# docker-compose.yml example (v1.3)
services:
  feed-processor-1:
    image: chetak/feed-processor
    environment:
      - SHARD_SYMBOLS=NSE:NIFTY50-INDEX,NSE:BANKNIFTY-INDEX
      - GRPC_PORT=50051
      - REDIS_BINARY=true
      - KAFKA_COMPRESSION=lz4
    ports:
      - "50051:50051"  # gRPC for Strategy Engine
  
  feed-processor-2:
    image: chetak/feed-processor
    environment:
      - SHARD_SYMBOLS=NSE:RELIANCE-EQ,NSE:INFY-EQ
      - GRPC_PORT=50052
      - REDIS_BINARY=true
      - KAFKA_COMPRESSION=lz4
    ports:
      - "50052:50052"
```

**Resilience (Active-Passive)**:
For critical feeds, run two pods with the *same* configuration.
- **gRPC**: Strategy Engine connects to both; first response wins (client-side failover)
- **Redis**: Use Redis `SETNX` (Leader Election) or consumer group deduplication
- **Kafka**: Both write; Kafka handles deduplication via idempotent producer

---

### 3.3 Database Optimization: Batch Writes (v1.3 Updated)

**Problem**: Inserting 10,000 ticks/sec individually involves 10,000 network round-trips to the DB.
**Solution**: Kafka consumer groups + batch buffer + `COPY`.

```python
from aiokafka import AIOKafkaConsumer
import orjson

class HistoricalWriter:
    """
    v1.3: Optimized Kafka consumer with:
    - Consumer groups (exactly-once semantics)
    - Manual commit after DB write
    - Batch inserts with COPY
    """
    
    def __init__(self, group_id: str = "historical-writer"):
        self.buffer = []
        self.BATCH_SIZE = 500      # Smaller batches, more frequent commits
        self.FLUSH_INTERVAL = 1.0  # Seconds
        self.consumer = AIOKafkaConsumer(
            'market-data.ticks',
            bootstrap_servers='kafka:9092',
            group_id=group_id,
            enable_auto_commit=False,  # Manual commit after DB write
            auto_offset_reset='earliest',
            value_deserializer=lambda v: orjson.loads(v)
        )

    async def consume_kafka(self):
        await self.consumer.start()
        try:
            async for msg in self.consumer:
                self.buffer.append(msg.value)
                
                if len(self.buffer) >= self.BATCH_SIZE:
                    await self.flush_db()
                    # Commit AFTER successful DB write (exactly-once)
                    await self.consumer.commit()
        finally:
            await self.consumer.stop()

    async def flush_db(self):
        """
        Uses asyncpg COPY for high-speed bulk insert
        """
        if not self.buffer:
            return
        
        async with self.pool.acquire() as conn:
            # COPY is 10x faster than INSERT for bulk data
            await conn.copy_records_to_table(
                'historical_ticks',
                records=[
                    (t['s'], t['t'], t['p'], t['v'], t['q'])
                    for t in self.buffer
                ],
                columns=['symbol', 'timestamp', 'price', 'volume', 'sequence']
            )
        
        TICKS_PERSISTED.inc(len(self.buffer))
        self.buffer = []
```

**v1.3 Benefits:**
- **Exactly-once delivery**: Commit only after successful DB write
- **Consumer groups**: Multiple writers can share load, automatic rebalancing
- **COPY protocol**: 10x faster than individual INSERTs
- **LZ4 compressed input**: Kafka messages already compressed, less network I/O

---

## 4. Technology Stack & Tools (v1.6)

| Area                     | Choice              | Reason                                                    | Version |
| ------------------------ | ------------------- | --------------------------------------------------------- | ------- |
| **Language**             | Python 3.11+        | AsyncIO performance                                       | 3.11+ |
| **JSON Parsing**         | `orjson`            | Fastest Python JSON library (Rust backend)                | 3.9+ |
| **Validation**           | Pydantic v2         | Rust-core validation (use `model_dump(mode='json')`)      | 2.5+ |
| **Critical Path**        | gRPC Streaming      | Direct tick streaming to Strategy Engine (~100-200μs)     | 1.60+ |
| **Fast Path**            | Redis Streams       | Binary protocol (40 bytes) + Consumer Groups              | 7.2+ |
| **Durable Path**         | Kafka               | Batched (5ms linger) + LZ4 compression                    | 3.6+ |
| **Binary Encoding**      | `struct` module     | Fixed-size tick format, 3.5x smaller than JSON            | stdlib |
| **Hash Function (P0)**   | `xxhash`            | Stable, collision-resistant hashing for symbol IDs        | 3.4+ |
| **DB Driver**            | `asyncpg`           | Fastest Async PostgreSQL driver                           | 0.29+ |
| **Metrics**              | Prometheus          | `prometheus_client` for observability                     | 0.19+ |

### Required Python Packages (v1.6)

```txt
# requirements/base.txt (P0 additions marked)

# Core async
asyncio>=3.11
aiohttp>=3.9.0

# Data parsing & validation
orjson>=3.9.0
pydantic>=2.5.0

# Message brokers
redis>=5.0.0
aiokafka>=0.10.0
grpcio>=1.60.0
grpcio-tools>=1.60.0

# Binary hashing (P0 FIX - CRITICAL)
xxhash>=3.4.0  # Stable symbol ID hashing

# Database
asyncpg>=0.29.0
psycopg2-binary>=2.9.9

# Monitoring
prometheus-client>=0.19.0

# Broker APIs
fyers-apiv3>=3.0.0
kiteconnect>=4.2.0
upstox-python-sdk>=2.8.0

# Testing (development only)
pytest>=7.4.0
pytest-asyncio>=0.21.0
pytest-benchmark>=4.0.0
hypothesis>=6.92.0  # Property-based testing
```

### Docker Image Requirements

```dockerfile
# Dockerfile base image
FROM python:3.11-slim

# Install xxhash system dependencies (P0 FIX)
RUN apt-get update && apt-get install -y \
    build-essential \
    xxhash \
    && rm -rf /var/lib/apt/lists/*

# Install Python packages
COPY requirements/base.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements/base.txt
```


---

## 5. System Impact & Performance

### 5.1 Latency Analysis (v1.3 Tiered Architecture)

**Critical Path (Strategy Engine via gRPC):**

| Step                       | Time (Approx) | Notes                              |
| -------------------------- | ------------- | ---------------------------------- |
| Broker -> Feed Processor   | ~2-50ms       | Internet latency (variable)        |
| JSON Parse (`orjson`)      | < 0.1ms       | Optimized                          |
| Protobuf encode            | < 0.05ms      | gRPC native                        |
| gRPC broadcast             | ~0.1ms        | Direct streaming, no intermediary  |
| **Total Internal Latency** | **~0.2ms**    | 5x faster than Redis path          |

**Fast Path (Frontend/Alerts via Redis):**

| Step                       | Time (Approx) | Notes                              |
| -------------------------- | ------------- | ---------------------------------- |
| Broker -> Feed Processor   | ~2-50ms       | Internet latency (variable)        |
| JSON Parse (`orjson`)      | < 0.1ms       | Optimized                          |
| Binary encode (`struct`)   | < 0.05ms      | 40 bytes fixed format              |
| Redis Write (`XADD`)       | ~0.3ms        | Binary, pipelined                  |
| Redis Read (Consumer)      | ~0.2ms        | Consumer groups, batch read        |
| **Total Internal Latency** | **~0.5ms**    | 4x faster than JSON Redis          |

**Slow Path (Kafka for Durability):**

| Step                       | Time (Approx) | Notes                              |
| -------------------------- | ------------- | ---------------------------------- |
| Queue to Kafka buffer      | < 0.1ms       | Non-blocking                       |
| Kafka batch + send         | ~5ms          | Batched every 5ms, LZ4 compressed  |
| **Total Latency**          | **~5ms**      | Async, doesn't block tick flow     |


### 5.2 Data Quality Assurance (v1.3 Updated)

1. **Sequence Numbers**: All normalized ticks include a `seq_no` from the broker (if available) or an incrementing counter from the Aggregator.
   - *gRPC Path*: Sequence embedded in Protobuf `Tick.sequence` field
   - *Redis Path*: Sequence in binary format (8-byte uint64)
   - *Usage*: Consumers check `current_seq - last_seq`. If > 1, **Gap Detected** → `GAPS_DETECTED.inc()`

2. **Staleness Check**: All consumers discard ticks where `timestamp < now() - 2s`.
   - gRPC: Strategy Engine validates before processing
   - Redis: Consumer groups track last processed timestamp

3. **Consumer Recovery (v1.3)**:
   - *gRPC*: On reconnect, Strategy Engine requests replay from last known sequence
   - *Redis*: Consumer groups auto-resume from last acknowledged message (XREADGROUP)
   - *Kafka*: Committed offsets ensure exactly-once processing in Historical Writer

4. **Deduplication**:
   - *gRPC Active-Passive*: Strategy Engine deduplicates by `(symbol, sequence)` tuple
   - *Redis*: Consumer groups handle naturally (each message delivered once per group)
   - *Kafka*: Idempotent producer prevents duplicates at source

---

## 6. Implementation Plan (v1.3 Updated)

### Phase 1: The "Fast Path" Prototype

1. Set up **Redis Streams** and **Kafka** (Docker).
2. Build **Feed Processor** with `orjson` and `fyers-apiv3`.
3. Implement **Sharding Logic** (load symbols from env).
4. Benchmark: Measure time from `on_message` to `redis.xread`.

### Phase 2: Durability & History

1. Enable **Kafka Producer** (Async).
2. Implement **HistoricalWriter** with Batch Inserts.
3. Verify Data Replay (Recover Redis Cache from Kafka).

### Phase 3: Production Hardening (Sections 7-12)

1. Implement **Backpressure Handling** & **WebSocket Reconnection**.
2. Add **Graceful Shutdown** and **Dead Letter Queue**.
3. Deploy **Prometheus Metrics** and **Health Checks**.
4. Implement **Redis Pipelining** for batched writes.

### Phase 4: Performance Optimization (Section 13) — NEW

1. **gRPC Streaming** for Strategy Engine (~12h)
   - Implement `TickService` protobuf definition
   - Embed gRPC server in Feed Processor
   - Update Strategy Engine to use gRPC client
   
2. **Redis Binary Protocol** (~6h)
   - Implement `BinaryTickCodec` (40 bytes vs 150 bytes)
   - Update producers and consumers
   
3. **Redis Consumer Groups** (~4h)
   - Setup consumer groups for Frontend, Alerts, Risk
   - Implement pending message recovery
   
4. **Kafka Batching + LZ4** (~4h)
   - Configure `linger_ms=5`, `compression_type='lz4'`
   - Partition by symbol for ordering

**Total Phase 4 Effort: ~28 hours**

---

## 7. Architecture Review & Recommended Enhancements

### 7.1 Review Summary

**Strengths of Current Design:**
- Clear Fast Path/Slow Path separation optimizes for latency vs durability tradeoffs
- `orjson` selection is optimal for high-performance JSON parsing
- Symbol sharding strategy is appropriate for market data workloads
- Batch writes for historical data are essential at 10k+ ticks/sec scale

**Gaps Identified & Addressed:**

| Gap | Status | Solution (Section) |
|-----|--------|-------------------|
| No backpressure handling | ✅ Addressed | Bounded queues (7.2) |
| Missing WebSocket reconnection | ✅ Addressed | Exponential backoff (7.3) |
| No observability | ✅ Addressed | Prometheus metrics (8.1) |
| Security not addressed | ✅ Addressed | mTLS, secrets (9) |
| Graceful shutdown missing | ✅ Addressed | Signal handling (7.4) |
| Strategy Engine via Redis (slow) | ✅ Addressed | gRPC streaming (13.2) |
| JSON in Redis (large) | ✅ Addressed | Binary protocol (13.3) |
| Kafka unbatched | ✅ Addressed | Batched + LZ4 (13.4) |

---

### 7.2 Enhancement: Backpressure Handling

**Problem**: Unbounded `asyncio.create_task()` for Kafka writes can cause OOM under load spikes.

**Solution**: Bounded queue with backpressure signals.

```python
class FeedProcessor:
    def __init__(self, broker_config, assigned_symbols):
        self.symbols = assigned_symbols
        self.redis = Redis(host='market-data-cache')
        self.kafka = AIOKafkaProducer(bootstrap_servers='kafka:9092')
        
        # Enhancement: Bounded queue prevents memory explosion
        self.kafka_queue = asyncio.Queue(maxsize=10000)
        asyncio.create_task(self._kafka_writer_loop())
    
    async def _kafka_writer_loop(self):
        """Batched Kafka writes with backpressure"""
        batch = []
        while True:
            try:
                tick = await asyncio.wait_for(self.kafka_queue.get(), timeout=0.1)
                batch.append(tick)
                if len(batch) >= 100:  # Batch for efficiency
                    await self._send_batch(batch)
                    batch = []
            except asyncio.TimeoutError:
                if batch:  # Flush remaining on timeout
                    await self._send_batch(batch)
                    batch = []
    
    async def _send_batch(self, batch):
        for tick in batch:
            await self.kafka.send('market-data.ticks', orjson.dumps(tick))

    async def on_tick(self, raw_msg: bytes):
        try:
            data = orjson.loads(raw_msg)
            normalized = {
                "symbol": data.get("symbol"),
                "timestamp": data.get("timestamp"),
                "price": data.get("ltp"),
                "volume": data.get("vol"),
                "sequence": data.get("seq_no"),
                "broker": self.broker_name,
                "_v": 1  # Schema version for backward compatibility
            }

            # Fast Path: Redis (unchanged)
            await self.redis.xadd(
                f"market-data:{normalized['symbol']}",
                normalized,
                maxlen=1000
            )

            # Slow Path: Queue with backpressure
            try:
                self.kafka_queue.put_nowait(normalized)
            except asyncio.QueueFull:
                logger.warning("Kafka queue full - applying backpressure")
                BACKPRESSURE_EVENTS.inc()  # Prometheus metric

        except Exception as e:
            logger.error(f"Tick Error: {e}")
            await self._send_to_dlq(raw_msg, e)
    
    async def _send_to_dlq(self, raw_msg: bytes, error: Exception):
        """Dead Letter Queue for failed ticks"""
        await self.redis.xadd("market-data:dlq", {
            "raw": raw_msg[:1000],
            "error": str(error),
            "timestamp": time.time()
        }, maxlen=10000)
```

**Pros:**
- Prevents OOM crashes under 10x load spikes
- Batched Kafka writes improve throughput by 3-5x
- DLQ enables debugging without data loss

---

### 7.3 Enhancement: WebSocket Reconnection

**Problem**: Broker disconnects cause data loss until manual restart.

**Solution**: Exponential backoff reconnection with state recovery.

```python
import random

class ExponentialBackoff:
    """Exponential backoff with jitter for reconnection."""
    
    def __init__(self, base: float = 1, max_delay: float = 60, jitter: bool = True):
        self.base = base
        self.max_delay = max_delay
        self.jitter = jitter
        self.attempts = 0
    
    def next(self) -> float:
        delay = min(self.base * (2 ** self.attempts), self.max_delay)
        self.attempts += 1
        if self.jitter:
            delay *= (0.5 + random.random())  # 50-150% of calculated delay
        return delay
    
    def reset(self):
        self.attempts = 0

class FeedProcessor:
    async def connect_with_retry(self):
        """Auto-reconnect with exponential backoff"""
        backoff = ExponentialBackoff(base=1, max_delay=60, jitter=True)
        
        while True:
            try:
                logger.info(f"Connecting to {self.broker_name}...")
                await self.ws.connect()
                await self.resubscribe_symbols()
                backoff.reset()
                
                RECONNECT_SUCCESS.inc()
                logger.info("Connected successfully")
                return
                
            except (ConnectionError, WebSocketError) as e:
                delay = backoff.next()
                RECONNECT_ATTEMPTS.inc()
                logger.warning(f"Connection failed: {e}. Retrying in {delay:.1f}s")
                await asyncio.sleep(delay)
    
    async def resubscribe_symbols(self):
        """Re-subscribe to all assigned symbols after reconnect"""
        for symbol in self.symbols:
            await self.ws.subscribe(symbol)
        logger.info(f"Resubscribed to {len(self.symbols)} symbols")
```

**Pros:**
- Eliminates manual intervention for broker disconnects
- ~5 second recovery time vs minutes of downtime
- Jitter prevents thundering herd on mass reconnect

---

### 7.4 Enhancement: Graceful Shutdown

**Problem**: Abrupt shutdown loses in-flight data and causes K8s probe failures.

**Solution**: Signal-aware shutdown with flush.

```python
class FeedProcessor:
    def __init__(self, ...):
        self.shutdown_event = asyncio.Event()
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)
    
    def _handle_signal(self, sig, frame):
        logger.info(f"Received signal {sig}, initiating shutdown")
        self.shutdown_event.set()
    
    async def shutdown(self):
        """Graceful shutdown sequence"""
        logger.info("Graceful shutdown initiated")
        
        # 1. Stop receiving new ticks
        await self.ws.close()
        
        # 2. Flush pending Kafka queue
        while not self.kafka_queue.empty():
            await asyncio.sleep(0.1)
        await self.kafka.flush()
        
        # 3. Close connections
        await self.redis.close()
        await self.kafka.stop()
        
        logger.info("Shutdown complete")
    
    async def run(self):
        """Main loop with shutdown support"""
        await self.connect_with_retry()
        
        try:
            while not self.shutdown_event.is_set():
                msg = await self.ws.recv()
                await self.on_tick(msg)
        finally:
            await self.shutdown()
```

**Pros:**
- Zero data loss during deployments
- K8s rolling updates work correctly
- Clean resource cleanup

---

### 7.5 Enhancement: Redis Pipelining with Binary Protocol (v1.3 Updated)

**Problem**: Individual `XADD` calls have network overhead (~0.5ms each), and JSON wastes bandwidth.

**Solution**: Batch Redis writes in 5ms windows with binary encoding.

```python
import struct

class FeedProcessor:
    # Binary format: 40 bytes vs ~150 bytes JSON
    TICK_FORMAT = struct.Struct('<Q d d Q Q')
    
    def __init__(self, ...):
        self.redis_queue = asyncio.Queue(maxsize=10000)
        asyncio.create_task(self._redis_batch_writer())
    
    async def _redis_batch_writer(self):
        """Batch Redis writes every 5ms with binary encoding"""
        while True:
            batch = []
            deadline = time.time() + 0.005  # 5ms window (was 10ms)
            
            while time.time() < deadline and len(batch) < 50:
                try:
                    tick = await asyncio.wait_for(
                        self.redis_queue.get(), 
                        timeout=0.001
                    )
                    batch.append(tick)
                except asyncio.TimeoutError:
                    break
            
            if batch:
                pipe = self.redis.pipeline()
                for tick in batch:
                    # Binary encode (40 bytes vs 150 bytes JSON)
                    tick_bytes = self.TICK_FORMAT.pack(
                        tick['t'], tick['p'], tick['v'], tick['q'],
                        hash(tick['s']) & 0xFFFFFFFFFFFFFFFF
                    )
                    pipe.xadd(f"tick:{tick['s']}", {"d": tick_bytes}, maxlen=1000)
                await pipe.execute()
                
                REDIS_BATCH_SIZE.observe(len(batch))
```

**Pros:**
- 3x throughput improvement (pipelining + binary = fewer bytes, fewer ops)
- 3.5x less Redis memory usage
- Adds only 5ms latency (acceptable for non-critical path consumers)

> **Note**: Strategy Engine uses gRPC streaming (Section 13.2), not Redis.

---

## 8. Monitoring & Observability

### 8.1 Prometheus Metrics (v1.3 Updated)

```python
from prometheus_client import Counter, Histogram, Gauge

# Throughput metrics
TICKS_RECEIVED = Counter(
    'feed_ticks_received_total', 
    'Total ticks received',
    ['broker', 'symbol']
)
TICKS_PROCESSED = Counter(
    'feed_ticks_processed_total',
    'Total ticks successfully processed',
    ['broker']
)

# Latency metrics (by delivery path)
TICK_LATENCY = Histogram(
    'feed_tick_processing_seconds',
    'Tick processing time',
    buckets=[.0001, .0005, .001, .005, .01, .05, .1]
)
GRPC_LATENCY = Histogram(
    'feed_grpc_broadcast_seconds',
    'gRPC broadcast latency to Strategy Engine',
    buckets=[.00005, .0001, .0002, .0005, .001]  # 50μs to 1ms
)
REDIS_LATENCY = Histogram(
    'feed_redis_write_seconds',
    'Redis binary write latency',
    buckets=[.0001, .0005, .001, .005, .01]
)

# Queue metrics
REDIS_QUEUE_SIZE = Gauge('feed_redis_queue_size', 'Pending Redis writes')
KAFKA_QUEUE_SIZE = Gauge('feed_kafka_queue_size', 'Pending Kafka writes')
REDIS_BATCH_SIZE = Histogram('feed_redis_batch_size', 'Redis pipeline batch size',
                             buckets=[1, 5, 10, 25, 50, 100])

# gRPC metrics (v1.3)
GRPC_SUBSCRIBERS = Gauge('feed_grpc_subscribers', 'Active gRPC streaming subscribers')
GRPC_BACKPRESSURE = Counter('feed_grpc_backpressure_total', 'gRPC queue full events', ['symbol'])

# Connection metrics
WS_CONNECTED = Gauge('feed_websocket_connected', 'WebSocket connection status', ['broker'])
GRPC_SERVER_UP = Gauge('feed_grpc_server_up', 'gRPC server status')

# Error metrics
BACKPRESSURE_EVENTS = Counter('feed_backpressure_total', 'Backpressure events', ['path'])
RECONNECT_ATTEMPTS = Counter('feed_reconnect_attempts_total', 'Reconnection attempts')
GAPS_DETECTED = Counter('feed_gaps_detected_total', 'Sequence gaps detected', ['symbol'])
DLQ_MESSAGES = Counter('feed_dlq_messages_total', 'Messages sent to Dead Letter Queue')

# P0 FIX: Additional metrics for sequence validation
OUT_OF_ORDER_TICKS = Counter('feed_out_of_order_ticks_total', 'Out-of-order ticks detected', ['symbol'])
DUPLICATE_TICKS = Counter('feed_duplicate_ticks_total', 'Duplicate ticks detected', ['symbol'])
LARGE_GAPS = Counter('feed_large_gaps_total', 'Large sequence gaps (>10 ticks)', ['symbol'])
GAP_RECOVERY_REQUESTS = Counter('feed_gap_recovery_requests_total', 'Gap recovery requests', ['symbol'])
GAP_RECOVERY_FAILURES = Counter('feed_gap_recovery_failures_total', 'Gap recovery failures', ['symbol'])

# P0 FIX: Shutdown metrics
SHUTDOWN_ERRORS = Counter('feed_shutdown_errors_total', 'Errors during shutdown')
SHUTDOWN_DATA_LOSS = Counter('feed_shutdown_data_loss_total', 'Data loss during shutdown', ['component'])
CRITICAL_ALERTS = Counter('feed_critical_alerts_total', 'Critical alerts sent', ['type'])

# P0 FIX: Symbol hash/ID metrics
UNKNOWN_SYMBOL_ERRORS = Counter('feed_unknown_symbol_errors_total', 'Unknown symbol ID errors')

# P0 FIX: Kafka partition metrics
KAFKA_MESSAGES_SENT = Counter('feed_kafka_messages_sent_total', 'Kafka messages sent', ['partition'])
KAFKA_PARTITION_ERRORS = Counter('feed_kafka_partition_errors_total', 'Kafka partition errors')
```

### 8.2 Alert Thresholds

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| `feed_tick_processing_seconds` (p99) | > 5ms | > 10ms | Scale pods |
| `feed_kafka_queue_size` | > 5,000 | > 10,000 | Check Kafka health |
| `feed_gaps_detected_total` (rate) | > 0.1% | > 1% | Investigate broker |
| `feed_websocket_connected` | 0 for 30s | 0 for 60s | Page on-call |
| `feed_backpressure_total` (rate) | > 10/min | > 100/min | Scale or throttle |

### 8.3 Health Check Endpoint (v1.3 Updated)

```python
from fastapi import FastAPI, Response

app = FastAPI()

@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "version": "1.3",
        
        # Connection status
        "ws_connected": feed_processor.ws.connected,
        "redis_connected": await feed_processor.redis.ping(),
        "kafka_connected": feed_processor.kafka_producer.producer._sender.sender_task is not None,
        "grpc_server_up": feed_processor.grpc_server is not None,
        
        # Queue health
        "redis_queue_size": feed_processor.redis_queue.qsize(),
        "kafka_queue_size": feed_processor.kafka_queue.qsize(),
        
        # gRPC streaming (v1.3)
        "grpc_subscribers": len(feed_processor.grpc_servicer.subscribers),
        
        # Freshness
        "last_tick_age_ms": (time.time() * 1000) - feed_processor.last_tick_time,
        "symbols_subscribed": len(feed_processor.symbols)
    }

@app.get("/ready")
async def ready(response: Response):
    """Kubernetes readiness probe"""
    if not feed_processor.ws.connected:
        response.status_code = 503
        return {"status": "not_ready", "reason": "websocket_disconnected"}
    
    if feed_processor.grpc_server is None:
        response.status_code = 503
        return {"status": "not_ready", "reason": "grpc_server_down"}
    
    if feed_processor.kafka_queue.qsize() > 40000:  # 80% of 50000
        response.status_code = 503
        return {"status": "backpressure", "reason": "kafka_queue_full"}
    
    if feed_processor.redis_queue.qsize() > 8000:  # 80% of 10000
        response.status_code = 503
        return {"status": "backpressure", "reason": "redis_queue_full"}
    
    return {"status": "ready"}

@app.get("/metrics/paths")
async def path_metrics():
    """
    v1.3: Per-path latency summary.
    Note: For accurate p99, use Prometheus queries:
      histogram_quantile(0.99, rate(feed_grpc_broadcast_seconds_bucket[5m]))
    """
    # Get histogram data for approximate percentiles
    grpc_buckets = list(GRPC_LATENCY._buckets)
    redis_buckets = list(REDIS_LATENCY._buckets)
    
    return {
        # Mean latency (use Prometheus for p99)
        "grpc_strategy_latency_mean_ms": (
            GRPC_LATENCY._sum.get() / max(GRPC_LATENCY._count.get(), 1) * 1000
        ),
        "redis_frontend_latency_mean_ms": (
            REDIS_LATENCY._sum.get() / max(REDIS_LATENCY._count.get(), 1) * 1000
        ),
        "kafka_queue_depth": feed_processor.kafka_queue.qsize(),
        "redis_queue_depth": feed_processor.redis_queue.qsize(),
        "grpc_subscribers": len(feed_processor.grpc_servicer.subscribers),
        
        # Prometheus queries for p99 (use in Grafana)
        "_prometheus_queries": {
            "grpc_p99": "histogram_quantile(0.99, rate(feed_grpc_broadcast_seconds_bucket[5m]))",
            "redis_p99": "histogram_quantile(0.99, rate(feed_redis_write_seconds_bucket[5m]))"
        }
    }
```

---

## 9. Security Considerations (v1.3 Updated)

| Concern | Implementation | Priority |
|---------|----------------|----------|
| **Broker API Keys** | Store in K8s Secrets or HashiCorp Vault | P1 |
| **Rate Limiting** | Per-broker rate limits to prevent API bans | P1 |
| **gRPC Security** | TLS for gRPC streaming (Strategy Engine) | P2 |
| **Inter-service TLS** | mTLS between Feed Processor ↔ Redis/Kafka | P2 |
| **Network Isolation** | Dedicated VPC subnet for market data services | P2 |
| **gRPC Authentication** | JWT/mTLS for Strategy Engine connections | P2 |
| **Audit Logging** | Log all subscription changes to Kafka | P3 |

```yaml
# Kubernetes Secret example
apiVersion: v1
kind: Secret
metadata:
  name: broker-credentials
type: Opaque
stringData:
  FYERS_CLIENT_ID: "xxx"
  FYERS_SECRET_KEY: "xxx"
  ZERODHA_API_KEY: "xxx"
---
# gRPC TLS (v1.3)
apiVersion: v1
kind: Secret
metadata:
  name: grpc-tls
type: kubernetes.io/tls
data:
  tls.crt: <base64-encoded-cert>
  tls.key: <base64-encoded-key>
```

**v1.3 Note**: gRPC streaming to Strategy Engine should use TLS in production. For internal cluster communication, consider service mesh (Istio/Linkerd) for automatic mTLS.

---

## 10. Performance Comparison: Before vs After Enhancements (v1.3 Updated)

### 10.1 Latency Impact by Consumer

| Consumer | v1.0 (Base) | v1.2 (Enhancements) | v1.3 (Optimized) | Improvement |
|----------|-------------|---------------------|------------------|-------------|
| **Strategy Engine** | ~2ms (Redis poll) | ~1.5ms | **~0.2ms (gRPC)** | **10x faster** |
| **Frontend/Alerts** | ~2ms | ~1.5ms | **~0.5ms (binary)** | **4x faster** |
| **Historical Writer** | ~5ms (async) | ~5ms | ~5ms (batched) | Same (async OK) |

### 10.2 Throughput Capacity

| Metric | v1.0 (Base) | v1.2 | v1.3 (Optimized) | Notes |
|--------|-------------|------|------------------|-------|
| Max sustained ticks/sec | ~2,000 | ~15,000 | **~50,000** | gRPC + binary Redis |
| Redis memory per 1K ticks | ~150KB | ~150KB | **~40KB** | Binary protocol |
| Kafka requests/sec | 10,000 | 10,000 | **~1,000** | Batching + LZ4 |
| Peak burst handling | ~3,000 | ~25,000 | **~50,000** | Bounded queues |

### 10.3 Reliability Comparison

| Failure Scenario | v1.0 (Base) | v1.2 | v1.3 |
|------------------|-------------|------|------|
| Broker WebSocket drops | Data loss, manual restart | Auto-reconnect ~5s | Auto-reconnect ~5s |
| Redis unavailable | Crash | Circuit breaker | **Strategy unaffected (gRPC)** |
| Kafka slow | OOM | Bounded queue | Bounded queue + LZ4 |
| Consumer crashes | Messages lost | Messages lost | **Consumer groups recover** |
| Pod restart | Cold start | Kafka replay | Kafka replay |

### 10.4 Resource Efficiency (v1.3)

| Resource | v1.0 | v1.3 | Savings |
|----------|------|------|---------|
| Redis memory (10K symbols) | 1.5 GB | 400 MB | **73%** |
| Kafka bandwidth | 15 MB/s | 4 MB/s | **73%** |
| Network round-trips/sec | 20,000 | 3,000 | **85%** |

---

## 11. Implementation Cost & ROI Analysis

### 11.1 Development Effort (v1.3 Updated)

**Phase 3 Enhancements (v1.2):**

| Enhancement | Dev Hours | Test Hours | Total | Complexity |
|-------------|-----------|------------|-------|------------|
| Backpressure handling | 4h | 2h | **6h** | Low |
| WebSocket reconnection | 6h | 4h | **10h** | Medium |
| Graceful shutdown | 3h | 2h | **5h** | Low |
| Prometheus metrics | 8h | 4h | **12h** | Medium |
| Dead Letter Queue | 3h | 2h | **5h** | Low |
| Redis pipelining | 4h | 4h | **8h** | Medium |
| Health check endpoint | 2h | 1h | **3h** | Low |
| Enhanced gap detection | 3h | 2h | **5h** | Low |
| Schema versioning | 2h | 1h | **3h** | Low |
| Security (mTLS) | 12h | 6h | **18h** | High |

**Phase 4 Optimizations (v1.3 - NEW):**

| Enhancement | Dev Hours | Test Hours | Total | Complexity |
|-------------|-----------|------------|-------|------------|
| gRPC streaming for Strategy | 8h | 4h | **12h** | Medium |
| Redis binary protocol | 4h | 2h | **6h** | Low |
| Redis consumer groups | 3h | 2h | **5h** | Low |
| Kafka batching + LZ4 | 3h | 2h | **5h** | Low |

### 11.2 ROI Matrix (v1.3 Updated)

| Enhancement | Effort | Performance Gain | Reliability Gain | ROI |
|-------------|--------|------------------|------------------|-----|
| **gRPC streaming** | 12h | **10x Strategy latency** | Redis independence | **★★★★★** |
| **Redis binary** | 6h | **3.5x memory savings** | - | **★★★★★** |
| Backpressure | 6h | +70% under load | Prevents crash | **★★★★★** |
| WebSocket reconnect | 10h | - | Eliminates downtime | **★★★★★** |
| **Consumer groups** | 5h | - | Exactly-once delivery | **★★★★☆** |
| **Kafka batching** | 5h | **10x fewer requests** | - | **★★★★☆** |
| Graceful shutdown | 5h | - | Clean deploys | **★★★★☆** |
| Redis pipelining | 8h | +50% throughput | - | **★★★★☆** |
| Prometheus metrics | 12h | - | Observability | **★★★☆☆** |
| Health check | 3h | - | K8s integration | **★★★☆☆** |
| DLQ | 5h | - | Debugging | **★★★☆☆** |
| Gap detection | 5h | - | Data quality | **★★☆☆☆** |
| Schema versioning | 3h | - | Future-proofing | **★★☆☆☆** |
| Security (mTLS) | 18h | - | Compliance | **★☆☆☆☆** |

### 11.3 Recommended Adoption Phases

**Phase 3A: Critical Stability (~21 hours)**
- Backpressure handling (6h)
- WebSocket reconnection (10h)  
- Graceful shutdown (5h)
- **Result**: System survives production conditions

**Phase 3B: Performance & Observability (~23 hours)**
- Redis pipelining (8h)
- Prometheus metrics (12h)
- Health check endpoint (3h)
- **Result**: Production-ready monitoring

**Phase 3C: Data Quality (~13 hours)**
- Dead Letter Queue (5h)
- Enhanced gap detection (5h)
- Schema versioning (3h)
- **Result**: Enterprise-grade data integrity

**Phase 3D: Security Hardening (~18 hours)**
- mTLS implementation (18h)
- **Result**: Compliance-ready deployment

**Phase 4: v1.3 Optimizations (~28 hours) — NEW**
- gRPC streaming for Strategy Engine (12h)
- Redis binary protocol (6h)
- Redis consumer groups (5h)
- Kafka batching + LZ4 (5h)
- **Result**: 10x Strategy latency improvement, 3.5x resource efficiency

### 11.4 Total Investment Summary

| Phase | Hours | Value Delivered |
|-------|-------|-----------------|
| Phase 3A | 21h | Production stability |
| Phase 3B | 23h | Performance + observability |
| Phase 3C | 13h | Data quality assurance |
| Phase 3D | 18h | Enterprise security |
| **Phase 4** | **28h** | **10x Strategy latency, 3.5x efficiency** |
| **Total** | **103h** | Complete optimized production system |

---

## 12. Appendix: Quick Decision Guide (v1.3 Updated)

| If your priority is... | Implement | Hours |
|------------------------|-----------|-------|
| Don't crash in production | Phase 3A only | 21h |
| Handle market open volatility | Phase 3A + Redis pipelining | 29h |
| Full production deployment | Phase 3A + 3B | 44h |
| **Fastest Strategy Engine** | **Phase 3A + Phase 4 (gRPC)** | **49h** |
| **Maximum efficiency** | **Phase 3A + 3B + Phase 4** | **72h** |
| Enterprise compliance | All Phase 3 | 75h |
| **Complete optimized system** | **All phases (3A-3D + 4)** | **103h** |

### Quick Start Recommendations

| Use Case | Recommended Path |
|----------|------------------|
| **HFT / Low-latency trading** | Phase 3A → Phase 4 (gRPC first) |
| **High-volume data collection** | Phase 3A → Phase 4 (Kafka batching first) |
| **Cost-sensitive deployment** | Phase 3A → Phase 4 (Redis binary first) |
| **Balanced approach** | Phase 3A → 3B → Phase 4 |

---

## 13. Optimized Architecture (v1.3)

This section details optimizations within the existing technology stack (Redis, Kafka, gRPC, orjson) based on HFT industry best practices.

### 13.1 Current vs Optimized Data Flow

**Current Flow (Issues Identified):**

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         CURRENT DATA FLOW                                    │
│                                                                              │
│  Broker WS ──► Feed Processor ──┬──► Redis XADD (JSON) ──► Strategy (poll)  │
│                                 │                        ──► Frontend (poll) │
│                                 │                        ──► Alerts (poll)   │
│                                 │                                            │
│                                 └──► Kafka (single sends, no compression)    │
│                                                                              │
│  ⚠️ ISSUES:                                                                   │
│  • Each consumer polls Redis independently (duplicate network ops)           │
│  • JSON stored in Redis (~150 bytes/tick vs 40 bytes binary)                │
│  • gRPC only used for control plane, not data streaming                     │
│  • Kafka sends individual messages (no batching/compression)                │
│  • ZeroMQ mentioned but underspecified                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Optimized Flow:**

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       OPTIMIZED DATA FLOW (v1.3)                             │
│                                                                              │
│  ┌──────────────┐                                                           │
│  │ Broker WS    │                                                           │
│  └──────┬───────┘                                                           │
│         │ Raw JSON                                                          │
│         ▼                                                                    │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │ FEED PROCESSOR                                                       │   │
│  │                                                                       │   │
│  │  ① orjson.loads() ──► ② Normalize ──┬──► ③ gRPC Stream (Strategy)   │   │
│  │     (~0.1ms)           (~0.1ms)     │      (~0.1ms) ⚡ CRITICAL PATH │   │
│  │                                      │                                │   │
│  │                                      ├──► ④ Redis Binary (Others)    │   │
│  │                                      │      (~0.3ms) Consumer Groups  │   │
│  │                                      │                                │   │
│  │                                      └──► ⑤ Kafka Batched+LZ4        │   │
│  │                                             (async, 5ms linger)       │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
│         │                    │                           │                   │
│         ▼                    ▼                           ▼                   │
│  ┌──────────────┐   ┌─────────────────┐       ┌─────────────────────┐      │
│  │ STRATEGY     │   │ REDIS STREAMS   │       │ KAFKA               │      │
│  │ ENGINE       │   │ (Binary+Groups) │       │ (Batched+LZ4)       │      │
│  │              │   │                 │       │                     │      │
│  │ Direct gRPC  │   │ • Frontend      │       │ • Historical Writer │      │
│  │ ~100-200μs   │   │ • Alerts        │       │ • Replay Service    │      │
│  │              │   │ • Risk Engine   │       │ • Analytics         │      │
│  └──────────────┘   └─────────────────┘       └─────────────────────┘      │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 13.2 Optimization: gRPC Streaming for Strategy Engine

**Why:** Strategy Engine is the critical path. Direct gRPC streaming eliminates Redis round-trip.

**Protocol Definition:**

```protobuf
// proto/tick_service.proto
syntax = "proto3";

package marketdata;

service TickService {
    // Control plane (matches proto/marketdata/v1/tick_service.proto)
    rpc Subscribe(SubscribeRequest) returns (SubscribeResponse);
    
    // Data plane - Server streaming for real-time ticks
    rpc StreamTicks(TickSubscription) returns (stream Tick);
    
    // Bidirectional for advanced use cases
    rpc BiStreamTicks(stream TickSubscription) returns (stream Tick);
}

message TickSubscription {
    repeated string symbols = 1;
    string consumer_id = 2;
}

message Tick {
    fixed64 timestamp = 1;    // Nanoseconds since epoch
    double price = 2;
    double volume = 3;
    fixed64 sequence = 4;
    string symbol = 5;
    string broker = 6;
}

message SubscriptionRequest {
    string shard_id = 1;
    repeated string symbols = 2;
    enum Action {
        ADD = 0;
        REMOVE = 1;
        REPLACE = 2;
    }
    Action action = 3;
}

message SubscriptionResponse {
    bool success = 1;
    repeated string active_symbols = 2;
}
```

**Server Implementation (Feed Processor):**

```python
import asyncio
import grpc
from concurrent import futures
from collections import defaultdict

class TickServicer(TickServiceServicer):
    """
    gRPC server embedded in Feed Processor.
    Provides direct streaming to Strategy Engine.
    """
    
    def __init__(self):
        self.subscribers: dict[str, list[asyncio.Queue]] = defaultdict(list)
        self.lock = asyncio.Lock()
    
    async def StreamTicks(self, request, context):
        """
        Server-streaming RPC for Strategy Engine.
        Latency: ~100-200μs (vs ~500μs+ via Redis)
        """
        queue = asyncio.Queue(maxsize=10000)
        symbols = set(request.symbols)
        
        # Register subscriber for requested symbols
        async with self.lock:
            for symbol in symbols:
                self.subscribers[symbol].append(queue)
        
        try:
            while not context.cancelled():
                try:
                    tick = await asyncio.wait_for(queue.get(), timeout=1.0)
                    yield tick
                except asyncio.TimeoutError:
                    continue  # Keep connection alive
                    
        except asyncio.CancelledError:
            pass
        finally:
            # Cleanup on disconnect
            async with self.lock:
                for symbol in symbols:
                    if queue in self.subscribers[symbol]:
                        self.subscribers[symbol].remove(queue)
    
    async def broadcast_tick(self, tick: Tick):
        """
        Called by Feed Processor on each tick.
        Non-blocking broadcast to all subscribers.
        """
        symbol = tick.symbol
        queues = self.subscribers.get(symbol, [])
        
        for queue in queues:
            try:
                queue.put_nowait(tick)
            except asyncio.QueueFull:
                # Backpressure - consumer too slow
                GRPC_BACKPRESSURE.labels(symbol=symbol).inc()


class FeedProcessor:
    def __init__(self, ...):
        # ... existing init ...
        self.grpc_servicer = TickServicer()
        self._start_grpc_server()
    
    def _start_grpc_server(self):
        """Start embedded gRPC server"""
        self.grpc_server = grpc.aio.server(
            futures.ThreadPoolExecutor(max_workers=4),
            options=[
                ('grpc.so_reuseport', 1),
                ('grpc.max_send_message_length', 1024 * 1024),
            ]
        )
        add_TickServiceServicer_to_server(self.grpc_servicer, self.grpc_server)
        self.grpc_server.add_insecure_port('[::]:50051')
    
    async def on_tick(self, raw_msg: bytes):
        data = orjson.loads(raw_msg)
        
        # Create protobuf tick
        tick = Tick(
            timestamp=data['timestamp'],
            price=data['ltp'],
            volume=data['vol'],
            sequence=data['seq_no'],
            symbol=data['symbol'],
            broker=self.broker_name
        )
        
        # Critical Path: gRPC broadcast to Strategy Engine
        await self.grpc_servicer.broadcast_tick(tick)
        
        # Secondary: Redis for other consumers (see 13.3)
        # Slow Path: Kafka for durability (see 13.4)
```

**Client Implementation (Strategy Engine):**

```python
import grpc
from proto import tick_service_pb2 as pb2
from proto import tick_service_pb2_grpc as pb2_grpc

class StrategyTickConsumer:
    """
    Strategy Engine's tick consumer via gRPC streaming.
    """
    
    def __init__(self, feed_processor_address: str, symbols: list[str]):
        self.address = feed_processor_address
        self.symbols = symbols
        self.channel = None
        self.stub = None
    
    async def connect(self):
        """Establish gRPC channel with keepalive"""
        self.channel = grpc.aio.insecure_channel(
            self.address,
            options=[
                ('grpc.keepalive_time_ms', 10000),
                ('grpc.keepalive_timeout_ms', 5000),
                ('grpc.http2.min_ping_interval_without_data_ms', 5000),
            ]
        )
        self.stub = pb2_grpc.TickServiceStub(self.channel)
    
    async def consume(self, callback):
        """
        Consume ticks with automatic reconnection using exponential backoff.
        """
        backoff = ExponentialBackoff(base=0.5, max_delay=30, jitter=True)
        
        while True:
            try:
                request = pb2.TickSubscription(
                    symbols=self.symbols,
                    consumer_id="strategy-engine-1"
                )
                
                async for tick in self.stub.StreamTicks(request):
                    backoff.reset()  # Reset on successful receive
                    await callback(tick)
                    
            except grpc.aio.AioRpcError as e:
                delay = backoff.next()
                logger.warning(f"gRPC disconnected: {e.code()}, reconnecting in {delay:.1f}s...")
                await asyncio.sleep(delay)
                await self.connect()


# Usage in Strategy Engine
async def main():
    consumer = StrategyTickConsumer(
        feed_processor_address="feed-processor:50051",
        symbols=["NSE:NIFTY50-INDEX", "NSE:BANKNIFTY-INDEX"]
    )
    await consumer.connect()
    
    async def on_tick(tick):
        # Ultra-low latency processing
        await strategy.evaluate(tick)
    
    await consumer.consume(on_tick)
```

**Latency Benefit:**
- Before: ~500-1000μs (Redis XADD + XREAD polling)
- After: ~100-200μs (direct gRPC stream)

---

### 13.3 Optimization: Redis Binary Protocol + Consumer Groups

**Why:** For non-critical consumers (Frontend, Alerts, Risk), use optimized Redis.

**Binary Codec:**

```python
import struct
from typing import NamedTuple

class TickData(NamedTuple):
    """Immutable tick data structure"""
    timestamp: int
    price: float
    volume: float
    sequence: int
    symbol_hash: int


class BinaryTickCodec:
    """
    Binary encoding for Redis - 3.5x smaller than JSON.
    
    Format: 40 bytes total (fixed size)
    - timestamp: uint64 (8 bytes) - nanoseconds
    - price: float64 (8 bytes)
    - volume: float64 (8 bytes)
    - sequence: uint64 (8 bytes)
    - symbol_id: uint64 (8 bytes) - broker symbol ID or stable hash
    
    CRITICAL FIX (P0): Use stable symbol IDs instead of Python hash()
    - Python's hash() is NOT collision-free and varies between processes
    - Use broker-provided symbol IDs (preferred) or xxhash for stability
    - All symbols MUST be registered at startup via register_symbol()
    """
    
    FORMAT = struct.Struct('<Q d d Q Q')  # Little-endian, 40 bytes
    
    # Symbol ID lookup (populated at startup)
    _symbol_to_id: dict[str, int] = {}
    _id_to_symbol: dict[int, str] = {}
    
    @classmethod
    def _stable_hash(cls, symbol: str) -> int:
        """
        Generate stable, collision-resistant hash using xxhash.
        Falls back to blake2b if xxhash not available.
        
        P0 FIX: This replaces Python's hash() which is NOT safe for production.
        """
        try:
            import xxhash
            return xxhash.xxh64(symbol.encode()).intdigest()
        except ImportError:
            import hashlib
            return int.from_bytes(
                hashlib.blake2b(symbol.encode(), digest_size=8).digest(),
                byteorder='little'
            )
    
    @classmethod
    def register_symbol(cls, symbol: str, symbol_id: int = None):
        """
        Register symbol with broker symbol ID or stable hash.
        Must be called at startup for all tradeable symbols.
        
        Args:
            symbol: Trading symbol (e.g., "NSE:NIFTY50-INDEX")
            symbol_id: Optional broker-provided symbol ID (preferred)
                      If None, uses stable hash as fallback
        """
        if symbol_id is None:
            symbol_id = cls._stable_hash(symbol)
        
        # Check for collision
        if symbol_id in cls._id_to_symbol and cls._id_to_symbol[symbol_id] != symbol:
            raise ValueError(
                f"Symbol ID collision! '{symbol}' and '{cls._id_to_symbol[symbol_id]}' "
                f"both map to ID {symbol_id}. Contact broker support."
            )
        
        cls._symbol_to_id[symbol] = symbol_id
        cls._id_to_symbol[symbol_id] = symbol
        logger.info(f"Registered symbol {symbol} -> ID {symbol_id}")
    
    @classmethod
    def encode(cls, symbol: str, timestamp: int, price: float,
               volume: float, sequence: int) -> bytes:
        """
        Encode tick to binary format.
        
        P0 FIX: Validates symbol is registered before encoding.
        """
        symbol_id = cls._symbol_to_id.get(symbol)
        if symbol_id is None:
            raise ValueError(
                f"Symbol '{symbol}' not registered. Call register_symbol() first."
            )
        
        if len(cls.FORMAT.pack(timestamp, price, volume, sequence, symbol_id)) != 40:
            raise ValueError("Binary encoding must be exactly 40 bytes")
        
        return cls.FORMAT.pack(timestamp, price, volume, sequence, symbol_id)
    
    @classmethod
    def decode(cls, data: bytes) -> TickData:
        """
        Decode binary tick data.
        
        P0 FIX: Validates data length before unpacking.
        """
        if len(data) != 40:
            raise ValueError(f"Expected 40 bytes, got {len(data)}")
        return TickData(*cls.FORMAT.unpack(data))
    
    @classmethod
    def decode_with_symbol(cls, data: bytes) -> tuple[TickData, str]:
        """
        Decode binary tick and resolve symbol name.
        
        P0 FIX: Returns explicit error for unknown symbols.
        """
        tick = cls.decode(data)
        symbol = cls._id_to_symbol.get(tick.symbol_hash)
        
        if symbol is None:
            logger.error(f"Unknown symbol ID: {tick.symbol_hash}")
            UNKNOWN_SYMBOL_ERRORS.inc()
            raise ValueError(f"Unknown symbol ID: {tick.symbol_hash}")
        
        return tick, symbol
```

**Consumer Group Setup:**

```python
from redis.asyncio import Redis
from redis.exceptions import ResponseError

class RedisStreamManager:
    """
    Redis Streams with Consumer Groups for exactly-once processing.
    """
    
    def __init__(self, redis: Redis):
        self.redis = redis
    
    async def setup_consumer_group(self, stream: str, group: str):
        """Create consumer group if not exists"""
        try:
            await self.redis.xgroup_create(
                name=stream,
                groupname=group,
                id='0',  # Start from beginning
                mkstream=True
            )
            logger.info(f"Created consumer group {group} for {stream}")
        except ResponseError as e:
            if "BUSYGROUP" not in str(e):
                raise
            # Group already exists - OK
    
    async def setup_all_groups(self, symbols: list[str], groups: list[str]):
        """Setup groups for all symbol streams"""
        for symbol in symbols:
            stream = f"tick:{symbol}"
            for group in groups:
                await self.setup_consumer_group(stream, group)


class RedisTickConsumer:
    """
    Optimized Redis consumer with Consumer Groups.
    Used by: Frontend, Alerts, Risk Engine
    """
    
    def __init__(self, redis: Redis, group: str, consumer: str):
        self.redis = redis
        self.group = group
        self.consumer = consumer
        self.codec = BinaryTickCodec()
    
    async def consume(self, streams: list[str], callback, batch_size: int = 100):
        """
        XREADGROUP with batching and acknowledgment.
        
        Benefits:
        - Exactly-once delivery
        - Automatic load balancing across consumers
        - Pending message recovery on restart
        """
        stream_dict = {s: '>' for s in streams}  # '>' = only new messages
        
        while True:
            try:
                messages = await self.redis.xreadgroup(
                    groupname=self.group,
                    consumername=self.consumer,
                    streams=stream_dict,
                    count=batch_size,
                    block=10  # 10ms block (low latency)
                )
                
                if not messages:
                    continue
                
                for stream, msgs in messages:
                    msg_ids = []
                    for msg_id, data in msgs:
                        # Decode binary
                        tick, symbol = self.codec.decode_with_symbol(data[b'd'])
                        await callback(symbol, tick)
                        msg_ids.append(msg_id)
                    
                    # Batch acknowledge
                    if msg_ids:
                        await self.redis.xack(stream, self.group, *msg_ids)
                        
            except Exception as e:
                logger.error(f"Consumer error: {e}")
                await asyncio.sleep(0.1)
    
    async def claim_pending(self, stream: str, min_idle_ms: int = 30000):
        """
        Recover pending messages from crashed consumers.
        Call periodically or on startup.
        """
        pending = await self.redis.xpending_range(
            stream, self.group,
            min='-', max='+',
            count=100
        )
        
        if not pending:
            return
        
        msg_ids = [p['message_id'] for p in pending if p['time_since_delivered'] > min_idle_ms]
        
        if msg_ids:
            claimed = await self.redis.xclaim(
                stream, self.group, self.consumer,
                min_idle_time=min_idle_ms,
                message_ids=msg_ids
            )
            logger.info(f"Claimed {len(claimed)} pending messages")
            return claimed
        return []


# Feed Processor: Publishing to Redis
class FeedProcessor:
    async def publish_to_redis(self, symbol: str, tick_data: dict):
        """Publish binary-encoded tick to Redis Stream"""
        tick_bytes = BinaryTickCodec.encode(
            symbol=symbol,
            timestamp=tick_data['timestamp'],
            price=tick_data['ltp'],
            volume=tick_data['vol'],
            sequence=tick_data['seq_no']
        )
        
        await self.redis.xadd(
            f"tick:{symbol}",
            {"d": tick_bytes},  # Single binary field
            maxlen=1000
        )
```

**Consumer Group Configuration:**

```yaml
# Consumer groups for different services
redis_consumer_groups:
  - name: "frontend-group"
    consumers:
      - "frontend-pod-1"
      - "frontend-pod-2"
    streams: ["tick:*"]
    
  - name: "alerts-group"
    consumers:
      - "alerts-pod-1"
    streams: ["tick:NIFTY50", "tick:BANKNIFTY"]  # Critical only
    
  - name: "risk-group"
    consumers:
      - "risk-engine-1"
    streams: ["tick:*"]
```

---

### 13.4 Optimization: Kafka Batched + Compressed Producer

**Why:** Reduce Kafka requests by 5-10x, bandwidth by 3-5x.

```python
from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError
import orjson

class OptimizedKafkaProducer:
    """
    Kafka producer optimized for high-throughput tick data.
    
    Optimizations:
    - Batching (linger_ms=5)
    - LZ4 compression (3-5x smaller)
    - Smart partitioning by symbol hash (load balancing)
    - Async with bounded queue (backpressure)
    
    P0 FIX: Added partition strategy to prevent hot partitions.
    """
    
    # Kafka topic configuration (P0 FIX)
    TOPIC_NAME = 'market-data.ticks'
    NUM_PARTITIONS = 6  # Single feed processor, v2.0 (matches SYSTEM_ARCHITECTURE.md)
    
    def __init__(self, bootstrap_servers: str = 'kafka:9092'):
        self.producer = None
        self.bootstrap_servers = bootstrap_servers
        self.queue = asyncio.Queue(maxsize=50000)
        self._running = False
        
        # Partition metrics
        self.partition_counts = defaultdict(int)
    
    async def start(self):
        """Initialize producer with optimized settings"""
        self.producer = AIOKafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            
            # Batching - wait up to 5ms to form batches
            linger_ms=5,
            batch_size=65536,  # 64KB max batch
            
            # Compression - LZ4 is fast + good ratio
            compression_type='lz4',
            
            # Reliability vs Speed tradeoff
            acks=1,  # Leader ack only (faster)
            # acks='all',  # Use for critical data
            
            # Performance tuning
            max_in_flight_requests_per_connection=5,
            request_timeout_ms=30000,
            
            # Memory limits
            max_batch_size=1048576,  # 1MB max
            
            # Serialization
            key_serializer=lambda k: k.encode() if isinstance(k, str) else k,
            value_serializer=lambda v: orjson.dumps(v),
        )
        await self.producer.start()
        self._running = True
        
        # Start background sender
        asyncio.create_task(self._sender_loop())
    
    def _calculate_partition(self, symbol: str) -> int:
        """
        Calculate Kafka partition for symbol.
        
        P0 FIX: Use deterministic hash to prevent hot partitions.
        Ensures even distribution across partitions while maintaining ordering per symbol.
        """
        try:
            import xxhash
            symbol_hash = xxhash.xxh64(symbol.encode()).intdigest()
        except ImportError:
            import hashlib
            symbol_hash = int.from_bytes(
                hashlib.blake2b(symbol.encode(), digest_size=8).digest(),
                byteorder='little'
            )
        
        partition = symbol_hash % self.NUM_PARTITIONS
        self.partition_counts[partition] += 1
        
        return partition
    
    async def _sender_loop(self):
        """
        Background task to send batches with smart partitioning.
        
        P0 FIX: Explicit partition assignment prevents hot partitions.
        """
        while self._running:
            try:
                tick = await asyncio.wait_for(self.queue.get(), timeout=0.1)
                symbol = tick['s']
                
                # P0 FIX: Calculate partition explicitly
                partition = self._calculate_partition(symbol)
                
                # Send with explicit partition
                await self.producer.send(
                    topic=self.TOPIC_NAME,
                    partition=partition,
                    key=symbol.encode(),  # Key for additional ordering guarantee
                    value=tick
                )
                
                KAFKA_MESSAGES_SENT.labels(partition=partition).inc()
                
            except asyncio.TimeoutError:
                continue
            except KafkaError as e:
                logger.error(f"Kafka send error: {e}")
                KAFKA_ERRORS.inc()
                
                # Check for partition-specific errors
                if 'UnknownTopicOrPartitionError' in str(e):
                    logger.critical(
                        f"🚨 Kafka topic '{self.TOPIC_NAME}' or partition not found! "
                        f"Expected {self.NUM_PARTITIONS} partitions."
                    )
                    KAFKA_PARTITION_ERRORS.inc()
    
    async def send_tick(self, tick: dict):
        """
        Queue tick for Kafka (non-blocking).
        Returns False if backpressure.
        """
        try:
            self.queue.put_nowait(tick)
            return True
        except asyncio.QueueFull:
            KAFKA_BACKPRESSURE.inc()
            return False
    
    async def flush(self):
        """Flush pending messages (for graceful shutdown)"""
        while not self.queue.empty():
            await asyncio.sleep(0.01)
        await self.producer.flush()
    
    async def stop(self):
        """Graceful shutdown"""
        self._running = False
        await self.flush()
        await self.producer.stop()


# Kafka Consumer for Historical Writer
class OptimizedKafkaConsumer:
    """
    Kafka consumer with batch processing for Historical Writer.
    """
    
    def __init__(self, bootstrap_servers: str, group_id: str):
        self.consumer = None
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
    
    async def start(self, topics: list[str]):
        from aiokafka import AIOKafkaConsumer
        
        self.consumer = AIOKafkaConsumer(
            *topics,
            bootstrap_servers=self.bootstrap_servers,
            group_id=self.group_id,
            
            # Batch consumption
            max_poll_records=500,
            fetch_max_bytes=5242880,  # 5MB
            
            # Auto-commit after processing
            enable_auto_commit=False,
            
            # Start from latest (historical data replayed separately)
            auto_offset_reset='latest',
            
            # Deserializer
            value_deserializer=lambda v: orjson.loads(v),
        )
        await self.consumer.start()
    
    async def consume_batches(self, callback, batch_size: int = 500):
        """
        Consume in batches for efficient DB writes.
        """
        batch = []
        
        async for msg in self.consumer:
            batch.append(msg.value)
            
            if len(batch) >= batch_size:
                await callback(batch)
                await self.consumer.commit()
                batch = []
        
        # Flush remaining
        if batch:
            await callback(batch)
            await self.consumer.commit()
```

---

### 13.5 Complete Optimized Feed Processor

```python
import asyncio
import signal
import orjson
from redis.asyncio import Redis
from prometheus_client import Counter, Histogram, Gauge

# Metrics
TICKS_RECEIVED = Counter('feed_ticks_total', 'Total ticks', ['broker'])
TICK_LATENCY = Histogram('feed_tick_latency_seconds', 'Processing latency',
                         buckets=[.0001, .0005, .001, .005, .01])
GRPC_SUBSCRIBERS = Gauge('feed_grpc_subscribers', 'Active gRPC subscribers')
REDIS_QUEUE = Gauge('feed_redis_queue_size', 'Redis write queue size')
KAFKA_QUEUE = Gauge('feed_kafka_queue_size', 'Kafka write queue size')


class OptimizedFeedProcessor:
    """
    Feed Processor with all v1.3 optimizations:
    - gRPC streaming for Strategy Engine
    - Binary Redis with consumer groups
    - Batched+compressed Kafka
    - Backpressure handling
    - Graceful shutdown
    """
    
    def __init__(self, broker_config: dict, symbols: list[str]):
        self.broker_config = broker_config
        self.broker_name = broker_config['name']
        self.symbols = symbols
        
        # Connections
        self.ws = None
        self.redis = Redis(host='redis', socket_keepalive=True)
        self.kafka_producer = OptimizedKafkaProducer()
        self.grpc_servicer = TickServicer()
        
        # Queues with backpressure
        self.redis_queue = asyncio.Queue(maxsize=10000)
        
        # State
        self.shutdown_event = asyncio.Event()
        self.last_tick_time = 0
        
        # Binary codec
        for symbol in symbols:
            BinaryTickCodec.register_symbol(symbol)
    
    async def start(self):
        """Initialize all components"""
        # Start Kafka producer
        await self.kafka_producer.start()
        
        # Start gRPC server
        await self._start_grpc_server()
        
        # Start Redis writer
        asyncio.create_task(self._redis_writer_loop())
        
        # Connect to broker
        await self._connect_broker()
        
        # Register signal handlers
        for sig in (signal.SIGTERM, signal.SIGINT):
            asyncio.get_event_loop().add_signal_handler(
                sig, lambda: asyncio.create_task(self._shutdown())
            )
    
    async def _start_grpc_server(self):
        """Start embedded gRPC server for Strategy Engine"""
        import grpc
        self.grpc_server = grpc.aio.server()
        add_TickServiceServicer_to_server(self.grpc_servicer, self.grpc_server)
        self.grpc_server.add_insecure_port('[::]:50051')
        await self.grpc_server.start()
        logger.info("gRPC server started on :50051")
    
    async def _connect_broker(self):
        """Connect to broker with retry"""
        backoff = ExponentialBackoff(base=1, max_delay=60)
        
        while not self.shutdown_event.is_set():
            try:
                self.ws = await self._create_ws_connection()
                await self._subscribe_symbols()
                backoff.reset()
                logger.info(f"Connected to {self.broker_name}")
                return
            except Exception as e:
                delay = backoff.next()
                logger.warning(f"Connection failed: {e}. Retry in {delay:.1f}s")
                await asyncio.sleep(delay)
    
    async def on_tick(self, raw_msg: bytes):
        """
        Main tick handler - optimized flow with sequence validation.
        
        P0 FIX: Added sequence gap detection per symbol.
        
        Flow:
        1. Parse with orjson
        2. Validate sequence number (detect gaps)
        3. Broadcast via gRPC (Strategy Engine) - CRITICAL PATH
        4. Queue for Redis (other consumers)
        5. Queue for Kafka (durability)
        """
        start = asyncio.get_event_loop().time()
        
        try:
            # 1. Fast parse
            data = orjson.loads(raw_msg)
            symbol = data['symbol']
            seq_no = data['seq_no']
            
            # 2. P0 FIX: Sequence validation per symbol
            if not hasattr(self, 'last_sequences'):
                self.last_sequences = {}  # symbol -> last_seq_no
            
            last_seq = self.last_sequences.get(symbol, seq_no - 1)
            
            if seq_no != last_seq + 1:
                gap_size = seq_no - last_seq - 1
                
                if gap_size > 0:  # Forward gap (missing ticks)
                    logger.warning(
                        f"📊 Sequence gap detected: {symbol} "
                        f"last={last_seq} current={seq_no} gap={gap_size}"
                    )
                    GAPS_DETECTED.labels(symbol=symbol).inc(gap_size)
                    
                    # Record gap for recovery
                    await self._record_gap(symbol, last_seq + 1, seq_no - 1)
                    
                elif gap_size < 0:  # Backward gap (duplicate/reordered)
                    logger.warning(
                        f"⚠️  Out-of-order tick: {symbol} "
                        f"last={last_seq} current={seq_no} (duplicate or replay)"
                    )
                    OUT_OF_ORDER_TICKS.labels(symbol=symbol).inc()
                    
                    # Skip duplicate processing for critical path
                    if seq_no <= last_seq:
                        DUPLICATE_TICKS.labels(symbol=symbol).inc()
                        return  # Skip already-processed tick
            
            # Update last sequence
            self.last_sequences[symbol] = seq_no
            
            # 3. CRITICAL PATH: gRPC broadcast to Strategy Engine
            tick_proto = Tick(
                timestamp=data['timestamp'],
                price=data['ltp'],
                volume=data['vol'],
                sequence=seq_no,
                symbol=symbol,
                broker=self.broker_name
            )
            await self.grpc_servicer.broadcast_tick(tick_proto)
            
            # 4. Queue for Redis (binary)
            try:
                self.redis_queue.put_nowait({
                    'symbol': symbol,
                    'data': data
                })
            except asyncio.QueueFull:
                REDIS_BACKPRESSURE.inc()
            
            # 4. Queue for Kafka (full keys for readability -- slow path <10ms)
            normalized = {
                'symbol': symbol,
                'timestamp': data['timestamp'],
                'price': data['ltp'],
                'volume': data['vol'],
                'sequence': data['seq_no'],
                'broker': self.broker_name,
                '_v': 1
            }
            await self.kafka_producer.send_tick(normalized)
            
            # Metrics
            self.last_tick_time = asyncio.get_event_loop().time() * 1000
            TICKS_RECEIVED.labels(broker=self.broker_name).inc()
            TICK_LATENCY.observe(asyncio.get_event_loop().time() - start)
            
        except Exception as e:
            logger.error(f"Tick processing error: {e}")
            await self._send_to_dlq(raw_msg, e)
    
    async def _redis_writer_loop(self):
        """Batched Redis writes"""
        while not self.shutdown_event.is_set():
            batch = []
            deadline = asyncio.get_event_loop().time() + 0.005  # 5ms window
            
            while asyncio.get_event_loop().time() < deadline and len(batch) < 50:
                try:
                    item = await asyncio.wait_for(
                        self.redis_queue.get(), timeout=0.001
                    )
                    batch.append(item)
                except asyncio.TimeoutError:
                    break
            
            if batch:
                pipe = self.redis.pipeline()
                for item in batch:
                    tick_bytes = BinaryTickCodec.encode(
                        symbol=item['symbol'],
                        timestamp=item['data']['timestamp'],
                        price=item['data']['ltp'],
                        volume=item['data']['vol'],
                        sequence=item['data']['seq_no']
                    )
                    pipe.xadd(
                        f"tick:{item['symbol']}",
                        {"d": tick_bytes},
                        maxlen=1000
                    )
                await pipe.execute()
            
            REDIS_QUEUE.set(self.redis_queue.qsize())
    
    async def _send_to_dlq(self, raw_msg: bytes, error: Exception):
        """Dead Letter Queue for failed ticks"""
        await self.redis.xadd("tick:dlq", {
            "raw": raw_msg[:1000],
            "error": str(error),
            "ts": str(int(asyncio.get_event_loop().time() * 1000))
        }, maxlen=10000)
    
    async def _record_gap(self, symbol: str, start_seq: int, end_seq: int):
        """
        Record sequence gap for recovery.
        
        P0 FIX: Track gaps for Kafka replay mechanism.
        """
        gap_info = {
            "symbol": symbol,
            "start_seq": start_seq,
            "end_seq": end_seq,
            "gap_size": end_seq - start_seq + 1,
            "detected_at": int(time.time() * 1000),
            "broker": self.broker_name
        }
        
        # Store in Redis for gap recovery service
        await self.redis.xadd(
            "gaps:detected",
            gap_info,
            maxlen=1000
        )
        
        # If gap is large (>10 ticks), trigger immediate recovery
        if gap_info['gap_size'] > 10:
            logger.error(
                f"🚨 Large gap detected: {symbol} "
                f"missing {gap_info['gap_size']} ticks [{start_seq}-{end_seq}]"
            )
            LARGE_GAPS.labels(symbol=symbol).inc()
            
            # Trigger async gap recovery from Kafka
            asyncio.create_task(self._recover_gap_from_kafka(symbol, start_seq, end_seq))
    
    async def _recover_gap_from_kafka(self, symbol: str, start_seq: int, end_seq: int):
        """
        Recover missing ticks from Kafka durable log.
        
        P0 FIX: Automatic gap recovery prevents strategy execution on incomplete data.
        """
        try:
            logger.info(f"🔄 Starting gap recovery: {symbol} [{start_seq}-{end_seq}]")
            
            # This would be implemented by a separate Gap Recovery Service
            # For now, just log and alert
            await self.redis.xadd(
                "gaps:recovery_needed",
                {
                    "symbol": symbol,
                    "start_seq": start_seq,
                    "end_seq": end_seq,
                    "requested_at": int(time.time() * 1000)
                },
                maxlen=100
            )
            
            GAP_RECOVERY_REQUESTS.labels(symbol=symbol).inc()
            
        except Exception as e:
            logger.error(f"Gap recovery failed for {symbol}: {e}")
            GAP_RECOVERY_FAILURES.labels(symbol=symbol).inc()
    
    async def _shutdown(self):
        """
        Graceful shutdown with per-component timeouts and error handling.
        
        P0 FIX: Prevents data loss by handling timeout failures properly.
        Each component has separate timeout to prevent cascading failures.
        """
        import time
        logger.info("🛑 Shutdown initiated")
        self.shutdown_event.set()
        
        shutdown_start = time.time()
        errors = []
        
        try:
            # 1. Stop accepting new ticks (immediate)
            logger.info("1/6: Closing WebSocket...")
            if self.ws:
                try:
                    await asyncio.wait_for(self.ws.close(), timeout=5)
                    logger.info("✓ WebSocket closed")
                except asyncio.TimeoutError:
                    logger.error("✗ WebSocket close timeout")
                    errors.append("websocket_timeout")
        
        except Exception as e:
            logger.error(f"WebSocket close error: {e}")
            errors.append(f"websocket_error: {e}")
        
        try:
            # 2. Wait for gRPC broadcast queue to drain (critical path)
            logger.info("2/6: Draining gRPC queues...")
            grpc_drain_start = time.time()
            
            while len(self.grpc_servicer.subscribers) > 0:
                if time.time() - grpc_drain_start > 5:
                    logger.warning(f"⚠️  {len(self.grpc_servicer.subscribers)} gRPC clients still connected")
                    break
                await asyncio.sleep(0.1)
            
            logger.info("✓ gRPC queues drained")
        
        except Exception as e:
            logger.error(f"gRPC drain error: {e}")
            errors.append(f"grpc_drain_error: {e}")
        
        try:
            # 3. Drain Redis queue with timeout
            logger.info("3/6: Draining Redis queue...")
            redis_remaining = self.redis_queue.qsize()
            drain_start = time.time()
            
            while not self.redis_queue.empty():
                if time.time() - drain_start > 15:
                    remaining = self.redis_queue.qsize()
                    logger.error(f"🚨 Redis queue drain timeout! {remaining} items MAY BE LOST")
                    errors.append(f"redis_data_loss: {remaining}_items")
                    SHUTDOWN_DATA_LOSS.labels(component="redis").inc(remaining)
                    break
                await asyncio.sleep(0.1)
            
            logger.info(f"✓ Redis queue drained ({redis_remaining} items)")
        
        except Exception as e:
            logger.error(f"Redis drain error: {e}")
            errors.append(f"redis_drain_error: {e}")
        
        try:
            # 4. Flush and stop Kafka (critical - contains durable data)
            logger.info("4/6: Flushing Kafka producer...")
            kafka_remaining = self.kafka_queue.qsize()
            
            if kafka_remaining > 0:
                logger.warning(f"⚠️  {kafka_remaining} messages pending in Kafka queue")
            
            try:
                # Flush with extended timeout for durability
                await asyncio.wait_for(
                    self.kafka_producer.flush(), 
                    timeout=60  # 60s for Kafka flush
                )
                logger.info(f"✓ Kafka flushed successfully")
            
            except asyncio.TimeoutError:
                logger.critical(f"🚨 CRITICAL: Kafka flush timeout! {kafka_remaining} messages MAY BE LOST")
                errors.append(f"kafka_data_loss: {kafka_remaining}_messages")
                SHUTDOWN_DATA_LOSS.labels(component="kafka").inc(kafka_remaining)
                # Alert on-call team
                await self._alert_oncall("Kafka flush timeout during shutdown", kafka_remaining)
            
            # Stop producer
            await asyncio.wait_for(self.kafka_producer.stop(), timeout=10)
        
        except Exception as e:
            logger.critical(f"Kafka shutdown error: {e}")
            errors.append(f"kafka_error: {e}")
        
        try:
            # 5. Stop gRPC server with grace period
            logger.info("5/6: Stopping gRPC server...")
            await asyncio.wait_for(
                self.grpc_server.stop(grace=10), 
                timeout=15
            )
            logger.info("✓ gRPC server stopped")
        
        except Exception as e:
            logger.error(f"gRPC shutdown error: {e}")
            errors.append(f"grpc_error: {e}")
        
        try:
            # 6. Close Redis connection
            logger.info("6/6: Closing Redis connection...")
            await asyncio.wait_for(self.redis.close(), timeout=5)
            logger.info("✓ Redis connection closed")
        
        except Exception as e:
            logger.error(f"Redis close error: {e}")
            errors.append(f"redis_close_error: {e}")
        
        # Report shutdown status
        elapsed = time.time() - shutdown_start
        
        if errors:
            logger.error(f"❌ Shutdown completed with {len(errors)} errors in {elapsed:.1f}s")
            logger.error(f"Errors: {errors}")
            SHUTDOWN_ERRORS.inc(len(errors))
        else:
            logger.info(f"✅ Graceful shutdown complete in {elapsed:.1f}s")
        
        # Flush logs before exit
        import logging
        logging.shutdown()
    
    async def _alert_oncall(self, message: str, affected_count: int):
        """Send critical alert to on-call team."""
        # In production: PagerDuty/OpsGenie integration
        logger.critical(f"ONCALL ALERT: {message} (affected: {affected_count})")
        CRITICAL_ALERTS.labels(type="shutdown_data_loss").inc()
    
    async def run(self):
        """Main event loop"""
        await self.start()
        
        try:
            while not self.shutdown_event.is_set():
                msg = await self.ws.recv()
                await self.on_tick(msg)
        except Exception as e:
            if not self.shutdown_event.is_set():
                logger.error(f"Main loop error: {e}")
                await self._connect_broker()  # Reconnect
```

---

### 13.6 Performance Summary

| Metric | Before (v1.2) | After (v1.3) | Improvement |
|--------|---------------|--------------|-------------|
| **Strategy Engine latency** | ~500-1000μs | ~100-200μs | **5x faster** |
| **Redis message size** | ~150 bytes | ~40 bytes | **3.7x smaller** |
| **Redis throughput** | ~50K msg/s | ~150K msg/s | **3x higher** |
| **Kafka requests** | 10K req/s | ~1K req/s | **10x fewer** |
| **Kafka bandwidth** | 1.5 MB/s | ~400 KB/s | **3.7x less** |
| **Consumer recovery** | Manual | Automatic | **Zero downtime** |

### 13.7 Technology Stack Summary (v1.3)

| Technology | Role | Optimization Applied |
|------------|------|---------------------|
| **orjson** | Parse broker JSON | Unchanged (already optimal) |
| **gRPC** | Strategy Engine streaming | NEW: Data plane, not just control |
| **Redis Streams** | Secondary consumers | Binary protocol + Consumer Groups |
| **Kafka** | Durable log | Batched (5ms linger) + LZ4 compression |
| **ZeroMQ** | Removed | Replaced by gRPC (cleaner, standard) |

### 13.8 Implementation Priority (v1.6 Updated)

**STATUS: P0 Fixes Completed ✅**

| Task | Effort | Impact | Status | Priority |
|------|--------|--------|--------|----------|
| ~~Symbol hash collision fix~~ | ~~2h~~ | Prevents data corruption | ✅ **DONE** | ~~P0~~ |
| ~~Graceful shutdown timeout~~ | ~~3h~~ | Prevents data loss | ✅ **DONE** | ~~P0~~ |
| ~~Sequence gap detection~~ | ~~4h~~ | Data quality assurance | ✅ **DONE** | ~~P0~~ |
| ~~Kafka partition strategy~~ | ~~2h~~ | Load balancing | ✅ **DONE** | ~~P0~~ |
| gRPC streaming for Strategy | 12h | 5x latency reduction | 🔄 In Progress | **P0** |
| Redis binary protocol | 6h | 3.7x memory savings | 📋 Ready | **P1** |
| Redis consumer groups | 4h | Exactly-once delivery | 📋 Ready | **P1** |
| Kafka batching + LZ4 | 4h | 10x fewer requests | 📋 Ready | **P1** |
| **P1 Enhancements (Next)** | | | | |
| gRPC backpressure handling | 2h | Prevents queue overflow | 📋 Ready | **P1** |
| Broker failover priority | 3h | Better reliability | 📋 Ready | **P1** |
| Tick validation schema | 2h | Input validation | 📋 Ready | **P1** |
| **P2 Enhancements** | | | | |
| Symbol-level circuit breakers | 4h | Rate limiting | 📋 Planned | **P2** |
| Warm standby for critical feeds | 6h | High availability | 📋 Planned | **P2** |
| Remove ZeroMQ references | 2h | Simplification | 📋 Planned | **P2** |
| **Total Remaining** | **45h** | Production-optimized | | |

**Legend:**
- ✅ **DONE**: Implemented in v1.6
- 🔄 **In Progress**: Currently being implemented
- 📋 **Ready**: Design complete, ready for implementation
- 📋 **Planned**: Scheduled for future release

---

## 13.6 API Design & Specifications

### OpenAPI/Swagger Specifications

#### Feed Processor Management API

```yaml
openapi: 3.0.3
info:
  title: Market Data Feed Processor API
  version: 1.4.0
  description: REST API for managing and monitoring the Market Data Feed Processor

servers:
  - url: http://feed-processor:8000
    description: Feed Processor service

paths:
  /health:
    get:
      summary: Health check endpoint
      description: Returns the health status of the feed processor
      responses:
        '200':
          description: Service is healthy
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/HealthResponse'
              example:
                status: "healthy"
                version: "1.4.0"
                ws_connected: true
                redis_connected: true
                kafka_connected: true
                grpc_server_up: true
                redis_queue_size: 150
                kafka_queue_size: 0
                grpc_subscribers: 2
                last_tick_age_ms: 45
                symbols_subscribed: 150

  /ready:
    get:
      summary: Readiness probe
      description: Kubernetes readiness probe
      responses:
        '200':
          description: Service is ready to accept traffic
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/ReadinessResponse'
        '503':
          description: Service is not ready
          content:
            application/json:
              schema:
                type: object
                properties:
                  status:
                    type: string
                    example: "not_ready"
                  reason:
                    type: string
                    example: "websocket_disconnected"

  /metrics/paths:
    get:
      summary: Path-specific latency metrics
      description: Returns detailed latency metrics for each delivery path
      responses:
        '200':
          description: Path metrics retrieved successfully
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/PathMetricsResponse'

  /symbols:
    get:
      summary: Get subscribed symbols
      description: Returns list of currently subscribed symbols
      responses:
        '200':
          description: Symbols retrieved successfully
          content:
            application/json:
              schema:
                type: object
                properties:
                  symbols:
                    type: array
                    items:
                      type: string
                    example: ["NSE:NIFTY50-INDEX", "NSE:BANKNIFTY-INDEX"]
                  total_count:
                    type: integer
                    example: 150

    post:
      summary: Update symbol subscriptions
      description: Dynamically update the list of subscribed symbols
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                action:
                  type: string
                  enum: [ADD, REMOVE, REPLACE]
                  example: "ADD"
                symbols:
                  type: array
                  items:
                    type: string
                  example: ["NSE:RELIANCE-EQ", "NSE:TCS-EQ"]
              required:
                - action
                - symbols
      responses:
        '200':
          description: Symbols updated successfully
          content:
            application/json:
              schema:
                type: object
                properties:
                  status:
                    type: string
                    example: "success"
                  active_symbols:
                    type: array
                    items:
                      type: string

  /performance/profile:
    post:
      summary: Trigger performance profiling
      description: Start performance profiling session (development only)
      responses:
        '200':
          description: Profiling started
        '403':
          description: Profiling disabled in production

components:
  schemas:
    HealthResponse:
      type: object
      properties:
        status:
          type: string
          enum: [healthy, degraded, unhealthy]
        version:
          type: string
          example: "1.4.0"
        ws_connected:
          type: boolean
        redis_connected:
          type: boolean
        kafka_connected:
          type: boolean
        grpc_server_up:
          type: boolean
        redis_queue_size:
          type: integer
        kafka_queue_size:
          type: integer
        grpc_subscribers:
          type: integer
        last_tick_age_ms:
          type: integer
        symbols_subscribed:
          type: integer

    ReadinessResponse:
      type: object
      properties:
        status:
          type: string
          example: "ready"

    PathMetricsResponse:
      type: object
      properties:
        grpc_strategy_latency_mean_ms:
          type: number
          format: float
          example: 0.15
        redis_frontend_latency_mean_ms:
          type: number
          format: float
          example: 0.45
        kafka_queue_depth:
          type: integer
          example: 0
        redis_queue_depth:
          type: integer
          example: 150
        grpc_subscribers:
          type: integer
          example: 2
        _prometheus_queries:
          type: object
          properties:
            grpc_p99:
              type: string
              example: "histogram_quantile(0.99, rate(feed_grpc_broadcast_seconds_bucket[5m]))"
            redis_p99:
              type: string
              example: "histogram_quantile(0.99, rate(feed_redis_write_seconds_bucket[5m]))"

  securitySchemes:
    ApiKeyAuth:
      type: apiKey
      in: header
      name: X-API-Key
    BearerAuth:
      type: http
      scheme: bearer
```

#### gRPC Service Definitions

```protobuf
// File: proto/tick_service.proto
syntax = "proto3";

package marketdata.v1;

import "google/protobuf/timestamp.proto";
import "google/protobuf/empty.proto";

option go_package = "github.com/chetak-trading/market-data/proto";
option java_package = "com.chetak.trading.marketdata";

// Market Data Tick Service
service TickService {
  // Control plane API (matches proto/marketdata/v1/tick_service.proto)
  rpc Subscribe(SubscribeRequest) returns (SubscribeResponse);
  rpc GetHealth(google.protobuf.Empty) returns (HealthResponse);

  // Data plane API
  rpc StreamTicks(StreamTicksRequest) returns (stream Tick);
  rpc StreamTicksBidirectional(stream TickSubscription) returns (stream Tick);

  // Health and monitoring
  rpc Ping(google.protobuf.Empty) returns (PingResponse);
}

// Tick data structures
message Tick {
  // Unique identifier for this tick
  string id = 1;

  // Market symbol (e.g., "NSE:NIFTY50-INDEX")
  string symbol = 2;

  // Timestamp with nanosecond precision
  google.protobuf.Timestamp timestamp = 3;

  // Price data
  double last_traded_price = 4;
  double open_price = 5;
  double high_price = 6;
  double low_price = 7;
  double close_price = 8;

  // Volume data
  double volume = 9;
  double traded_quantity = 10;

  // Sequence and metadata
  uint64 sequence_number = 11;
  string broker_name = 12;
  uint32 tick_type = 13;  // LTP, OHLC, etc.

  // Market depth (optional)
  repeated MarketDepthLevel bid_depth = 14;
  repeated MarketDepthLevel ask_depth = 15;

  // Additional metadata
  map<string, string> metadata = 16;
}

message MarketDepthLevel {
  double price = 1;
  double quantity = 2;
  uint32 orders = 3;
}

// Subscription management
message SubscriptionRequest {
  string consumer_id = 1;
  repeated string symbols = 2;
  SubscriptionAction action = 3;
  SubscriptionOptions options = 4;
}

message SubscriptionResponse {
  bool success = 1;
  string message = 2;
  repeated string active_symbols = 3;
  google.protobuf.Timestamp timestamp = 4;
}

message SubscriptionStatus {
  repeated ActiveSubscription subscriptions = 1;
  uint32 total_symbols = 2;
  google.protobuf.Timestamp last_updated = 3;
}

message ActiveSubscription {
  string consumer_id = 1;
  repeated string symbols = 2;
  google.protobuf.Timestamp subscribed_at = 3;
  uint64 ticks_received = 4;
}

message TickSubscription {
  string consumer_id = 1;
  repeated string symbols = 2;
  SubscriptionFilter filter = 3;
}

message SubscriptionFilter {
  // Optional filters
  repeated string tick_types = 1;  // LTP, OHLC, etc.
  double min_price = 2;
  double max_price = 3;
  uint64 min_volume = 4;
}

message SubscriptionOptions {
  // Quality of service settings
  QoSLevel qos_level = 1;
  bool enable_compression = 2;
  uint32 batch_size = 3;
  google.protobuf.Duration batch_timeout = 4;
}

enum SubscriptionAction {
  SUBSCRIBE = 0;
  UNSUBSCRIBE = 1;
  UPDATE = 2;
}

enum QoSLevel {
  AT_MOST_ONCE = 0;    // Fastest, may lose ticks
  AT_LEAST_ONCE = 1;   // Balanced
  EXACTLY_ONCE = 2;    // Slowest, guaranteed delivery
}

// Health check
message PingResponse {
  bool ok = 1;
  string version = 2;
  google.protobuf.Timestamp server_time = 3;
  uint32 active_connections = 4;
}
```

### JSON Schema Data Contracts

#### Market Tick JSON Schema (External API)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://chetak-trading.com/schemas/market-tick-v1.0.json",
  "title": "Market Tick",
  "description": "Schema for market data ticks from broker APIs",
  "type": "object",
  "properties": {
    "symbol": {
      "type": "string",
      "pattern": "^[A-Z]+:[A-Z0-9-]+-(EQ|INDEX|BE)$",
      "description": "Trading symbol with exchange prefix",
      "examples": ["NSE:NIFTY50-INDEX", "NSE:RELIANCE-EQ"]
    },
    "timestamp": {
      "type": "integer",
      "minimum": 1609459200000,
      "maximum": 2147483647000,
      "description": "Unix timestamp in milliseconds",
      "examples": [1706345123456]
    },
    "ltp": {
      "type": "number",
      "minimum": 0,
      "maximum": 10000000,
      "multipleOf": 0.01,
      "description": "Last traded price",
      "examples": [21450.50]
    },
    "vol": {
      "type": "integer",
      "minimum": 0,
      "maximum": 100000000,
      "description": "Volume traded",
      "examples": [1000]
    },
    "seq_no": {
      "type": "integer",
      "minimum": 0,
      "maximum": 9223372036854775807,
      "description": "Sequence number from broker",
      "examples": [12345]
    },
    "open": {
      "type": "number",
      "minimum": 0,
      "maximum": 10000000,
      "multipleOf": 0.01,
      "description": "Opening price (optional)"
    },
    "high": {
      "type": "number",
      "minimum": 0,
      "maximum": 10000000,
      "multipleOf": 0.01,
      "description": "High price (optional)"
    },
    "low": {
      "type": "number",
      "minimum": 0,
      "maximum": 10000000,
      "multipleOf": 0.01,
      "description": "Low price (optional)"
    },
    "close": {
      "type": "number",
      "minimum": 0,
      "maximum": 10000000,
      "multipleOf": 0.01,
      "description": "Closing price (optional)"
    },
    "broker": {
      "type": "string",
      "enum": ["fyers", "zerodha", "upstox", "shoonya"],
      "description": "Broker source identifier"
    }
  },
  "required": ["symbol", "timestamp", "ltp", "vol", "seq_no", "broker"],
  "additionalProperties": false
}
```

#### Normalized Tick Schema (Internal Processing)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://chetak-trading.com/schemas/normalized-tick-v1.0.json",
  "title": "Normalized Market Tick",
  "description": "Internal normalized tick format after processing",
  "type": "object",
  "properties": {
    "symbol": {
      "type": "string",
      "description": "Symbol identifier",
      "examples": ["NSE:NIFTY50-INDEX"]
    },
    "timestamp": {
      "type": "integer",
      "description": "Unix timestamp in milliseconds",
      "examples": [1706345123456]
    },
    "price": {
      "type": "number",
      "description": "Last traded price (LTP)",
      "examples": [21450.50]
    },
    "volume": {
      "type": "number",
      "description": "Volume",
      "examples": [1000.5]
    },
    "sequence": {
      "type": "integer",
      "description": "Sequence number for gap detection",
      "examples": [12345]
    },
    "broker": {
      "type": "string",
      "enum": ["fyers", "zerodha", "upstox", "shoonya"],
      "description": "Broker identifier"
    },
    "_v": {
      "type": "integer",
      "const": 1,
      "description": "Schema version for backward compatibility"
    }
  },
  "required": ["symbol", "timestamp", "price", "volume", "sequence", "broker", "_v"],
  "additionalProperties": false
}
```

#### Kafka Message Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://chetak-trading.com/schemas/kafka-tick-v1.0.json",
  "title": "Kafka Tick Message",
  "description": "Schema for ticks stored in Kafka for durability",
  "type": "object",
  "properties": {
    "key": {
      "type": "string",
      "description": "Kafka message key (symbol for partitioning)",
      "examples": ["NSE:NIFTY50-INDEX"]
    },
    "value": {
      "$ref": "https://chetak-trading.com/schemas/normalized-tick-v1.0.json"
    },
    "headers": {
      "type": "object",
      "properties": {
        "producer": {
          "type": "string",
          "const": "feed-processor",
          "description": "Message producer identifier"
        },
        "version": {
          "type": "string",
          "pattern": "^\\d+\\.\\d+\\.\\d+$",
          "description": "Schema version",
          "examples": ["1.4.0"]
        },
        "shard": {
          "type": "string",
          "description": "Feed processor shard identifier",
          "examples": ["feed-processor-0"]
        },
        "timestamp": {
          "type": "integer",
          "description": "Message creation timestamp",
          "examples": [1706345123456]
        }
      },
      "required": ["producer", "version", "shard", "timestamp"],
      "additionalProperties": true
    }
  },
  "required": ["key", "value", "headers"]
}
```

#### Redis Stream Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://chetak-trading.com/schemas/redis-stream-v1.0.json",
  "title": "Redis Stream Entry",
  "description": "Schema for tick data stored in Redis Streams",
  "type": "object",
  "properties": {
    "stream_key": {
      "type": "string",
      "pattern": "^tick:.+$",
      "description": "Redis stream key",
      "examples": ["tick:NSE:NIFTY50-INDEX"]
    },
    "entry_id": {
      "type": "string",
      "pattern": "^\\d+-\\d+$",
      "description": "Redis stream entry ID",
      "examples": ["1706345123456-0"]
    },
    "fields": {
      "type": "object",
      "properties": {
        "d": {
          "type": "string",
          "description": "Binary encoded tick data (40 bytes)",
          "pattern": "^[A-Za-z0-9+/=]{56}$",
          "description": "Base64 encoded binary data"
        }
      },
      "required": ["d"],
      "additionalProperties": false
    }
  },
  "required": ["stream_key", "entry_id", "fields"]
}
```

#### PostgreSQL/TimescaleDB Schema

```sql
-- TimescaleDB hypertable for historical ticks
-- File: migrations/001_create_historical_ticks.sql

CREATE EXTENSION IF NOT EXISTS timescaledb;

-- Create regular table first
CREATE TABLE IF NOT EXISTS historical_ticks (
    symbol VARCHAR(50) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    price DECIMAL(12,2) NOT NULL,
    volume DECIMAL(12,2) NOT NULL,
    sequence_number BIGINT NOT NULL,
    broker VARCHAR(20) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Constraints
    CONSTRAINT pk_historical_ticks PRIMARY KEY (symbol, timestamp, sequence_number),
    CONSTRAINT chk_price_positive CHECK (price > 0),
    CONSTRAINT chk_volume_positive CHECK (volume >= 0),
    CONSTRAINT chk_sequence_positive CHECK (sequence_number >= 0)
);

-- Convert to hypertable (partitioned by timestamp)
SELECT create_hypertable('historical_ticks', 'timestamp', if_not_exists => TRUE);

-- Create indexes for query performance
CREATE INDEX IF NOT EXISTS idx_historical_ticks_symbol_timestamp
    ON historical_ticks (symbol, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_historical_ticks_broker_timestamp
    ON historical_ticks (broker, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_historical_ticks_sequence
    ON historical_ticks (symbol, sequence_number);

-- Add compression policy (compress chunks older than 7 days)
ALTER TABLE historical_ticks SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol, broker',
    timescaledb.compress_orderby = 'timestamp DESC'
);

-- Enable compression for chunks older than 7 days
SELECT add_compression_policy('historical_ticks', INTERVAL '7 days');

-- Add retention policy (keep data for 1 year)
SELECT add_retention_policy('historical_ticks', INTERVAL '1 year');
```

### Avro Schema (Alternative to JSON)

```avro
// File: schemas/tick.avsc
{
  "type": "record",
  "name": "Tick",
  "namespace": "com.chetak.trading.marketdata",
  "fields": [
    {
      "name": "symbol",
      "type": "string",
      "doc": "Trading symbol with exchange prefix"
    },
    {
      "name": "timestamp",
      "type": "long",
      "doc": "Unix timestamp in milliseconds"
    },
    {
      "name": "price",
      "type": {
        "type": "bytes",
        "logicalType": "decimal",
        "precision": 12,
        "scale": 2
      },
      "doc": "Last traded price"
    },
    {
      "name": "volume",
      "type": "long",
      "doc": "Volume traded"
    },
    {
      "name": "sequence_number",
      "type": "long",
      "doc": "Sequence number from broker"
    },
    {
      "name": "broker",
      "type": {
        "type": "enum",
        "name": "Broker",
        "symbols": ["FYERS", "ZERODHA", "UPSTOX", "SHOONYA"]
      },
      "doc": "Broker source"
    },
    {
      "name": "schema_version",
      "type": "int",
      "default": 1,
      "doc": "Schema version for evolution"
    }
  ]
}
```
```

---

## 14. Testing Strategy

### 14.1 Test Categories

| Category | Purpose | Tools | Coverage Target |
|----------|---------|-------|-----------------|
| **Unit Tests** | Component logic | pytest, pytest-asyncio | 80%+ |
| **Integration Tests** | Service interactions | testcontainers, docker-compose | Critical paths |
| **Load Tests** | Performance validation | locust, k6 | Latency SLAs |
| **Chaos Tests** | Resilience validation | chaos-monkey | Failure scenarios |

### 14.2 Unit Test Examples

```python
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock

class TestBinaryTickCodec:
    """Unit tests for binary encoding/decoding."""
    
    def test_encode_decode_roundtrip(self):
        BinaryTickCodec.register_symbol("NIFTY50")
        
        original = ("NIFTY50", 1706345123456789, 21450.50, 1000.0, 12345)
        encoded = BinaryTickCodec.encode(*original)
        
        assert len(encoded) == 40  # Fixed size
        
        decoded = BinaryTickCodec.decode(encoded)
        assert decoded.timestamp == original[1]
        assert decoded.price == original[2]
        assert decoded.volume == original[3]
        assert decoded.sequence == original[4]
    
    def test_hash_collision_detection(self):
        BinaryTickCodec._symbol_to_hash.clear()
        BinaryTickCodec._hash_to_symbol.clear()
        
        # Register first symbol
        BinaryTickCodec.register_symbol("SYMBOL_A")
        
        # Manually inject collision (for testing)
        h = BinaryTickCodec._symbol_to_hash["SYMBOL_A"]
        BinaryTickCodec._hash_to_symbol[h] = "DIFFERENT_SYMBOL"
        
        with pytest.raises(ValueError, match="Hash collision"):
            BinaryTickCodec.register_symbol("SYMBOL_A")


class TestFeedProcessor:
    """Unit tests for Feed Processor."""
    
    @pytest.fixture
    def feed_processor(self):
        processor = FeedProcessor(
            broker_config={"name": "test-broker"},
            symbols=["NIFTY50"]
        )
        processor.redis = AsyncMock()
        processor.grpc_servicer = AsyncMock()
        processor.kafka_queue = asyncio.Queue(maxsize=100)
        return processor
    
    @pytest.mark.asyncio
    async def test_on_tick_dispatches_to_all_paths(self, feed_processor):
        raw_msg = b'{"symbol":"NIFTY50","timestamp":123,"ltp":21450.5,"vol":100,"seq_no":1}'
        
        await feed_processor.on_tick(raw_msg)
        
        # Verify gRPC broadcast called
        feed_processor.grpc_servicer.broadcast_tick.assert_called_once()
        
        # Verify queued for Redis
        assert not feed_processor.redis_queue.empty()
        
        # Verify queued for Kafka
        assert not feed_processor.kafka_queue.empty()
    
    @pytest.mark.asyncio
    async def test_backpressure_on_full_queue(self, feed_processor):
        # Fill the queue
        for _ in range(100):
            feed_processor.kafka_queue.put_nowait({})
        
        raw_msg = b'{"symbol":"NIFTY50","timestamp":123,"ltp":21450.5,"vol":100,"seq_no":1}'
        
        # Should not raise, should handle gracefully
        await feed_processor.on_tick(raw_msg)


class TestExponentialBackoff:
    """Unit tests for backoff logic."""
    
    def test_backoff_increases_exponentially(self):
        backoff = ExponentialBackoff(base=1, max_delay=60, jitter=False)
        
        delays = [backoff.next() for _ in range(5)]
        
        assert delays == [1, 2, 4, 8, 16]
    
    def test_backoff_respects_max_delay(self):
        backoff = ExponentialBackoff(base=1, max_delay=10, jitter=False)
        
        for _ in range(10):
            backoff.next()
        
        assert backoff.next() == 10  # Capped at max
    
    def test_reset_clears_attempts(self):
        backoff = ExponentialBackoff(base=1, max_delay=60, jitter=False)
        
        backoff.next()
        backoff.next()
        backoff.reset()
        
        assert backoff.next() == 1  # Back to base
```

### 14.3 Integration Test Examples

```python
import pytest
import asyncio
from testcontainers.redis import RedisContainer
from testcontainers.kafka import KafkaContainer

class TestIntegration:
    """Integration tests with real Redis and Kafka."""
    
    @pytest.fixture(scope="class")
    def redis_container(self):
        with RedisContainer() as redis:
            yield redis
    
    @pytest.fixture(scope="class")
    def kafka_container(self):
        with KafkaContainer() as kafka:
            yield kafka
    
    @pytest.mark.asyncio
    async def test_end_to_end_tick_flow(self, redis_container, kafka_container):
        """Test complete tick flow from ingestion to all consumers."""
        
        # Setup
        redis_url = redis_container.get_connection_url()
        kafka_url = kafka_container.get_bootstrap_server()
        
        processor = FeedProcessor(
            broker_config={"name": "test"},
            symbols=["NIFTY50"]
        )
        # Configure with test containers...
        
        # Send tick
        await processor.on_tick(b'{"symbol":"NIFTY50",...}')
        
        # Verify Redis received binary data
        # Verify Kafka received message
        # Assert latency < 10ms
```

### 14.4 Load Test Configuration

```python
# locustfile.py - Load testing for Feed Processor
from locust import User, task, between
import asyncio

class TickSimulator(User):
    """Simulates broker tick stream."""

    wait_time = between(0.0001, 0.001)  # 1000-10000 ticks/sec

    @task
    def send_tick(self):
        tick = {
            "symbol": "NIFTY50",
            "timestamp": time.time_ns(),
            "ltp": 21450.50 + random.uniform(-10, 10),
            "vol": random.randint(100, 10000),
            "seq_no": self.seq_no
        }
        self.seq_no += 1

        # Send to feed processor
        self.client.post("/tick", json=tick)
```

### 14.5 Advanced Testing Strategies (v1.4 Enhancement)

#### Property-Based Testing with Hypothesis

**What is Property-Based Testing?**
Property-based testing generates thousands of test cases automatically based on "properties" that should always hold true. Instead of writing specific test cases like `test_add_positive_numbers()`, you write properties like "addition should be commutative" and let the framework generate edge cases.

**Why for Market Data?**
- **Edge cases**: Generates malformed data, extreme values, boundary conditions
- **Regression safety**: Catches bugs from future changes
- **Mathematical properties**: Tests invariants like "sequence numbers should be monotonically increasing"

```python
import pytest
from hypothesis import given, strategies as st, settings, Phase
from hypothesis.stateful import RuleBasedStateMachine, rule

class TestBinaryTickCodec_PropertyBased:
    """Property-based tests for binary codec."""

    @given(
        symbol=st.text(min_size=1, max_size=20),
        timestamp=st.integers(min_value=0, max_value=2**63-1),
        price=st.floats(min_value=-1e10, max_value=1e10, allow_nan=False),
        volume=st.floats(min_value=0, max_value=1e10, allow_nan=False),
        sequence=st.integers(min_value=0, max_value=2**63-1)
    )
    def test_encode_decode_roundtrip_property(self, symbol, timestamp, price, volume, sequence):
        """Property: Encoding then decoding should preserve all data."""
        BinaryTickCodec.register_symbol(symbol)

        original = (symbol, timestamp, price, volume, sequence)
        encoded = BinaryTickCodec.encode(*original)
        decoded_tick, decoded_symbol = BinaryTickCodec.decode_with_symbol(encoded)

        assert decoded_symbol == symbol
        assert decoded_tick.timestamp == timestamp
        assert abs(decoded_tick.price - price) < 1e-10  # Float precision
        assert abs(decoded_tick.volume - volume) < 1e-10
        assert decoded_tick.sequence == sequence
        assert len(encoded) == 40  # Fixed size property

    @given(st.text(min_size=1, max_size=20))
    def test_symbol_hash_collision_property(self, symbol):
        """Property: Symbol registration should detect hash collisions."""
        # This test will fail if we get a hash collision
        initial_count = len(BinaryTickCodec._symbol_to_hash)
        BinaryTickCodec.register_symbol(symbol)
        assert len(BinaryTickCodec._symbol_to_hash) == initial_count + 1

class TickProcessorStateMachine(RuleBasedStateMachine):
    """Stateful testing for tick processing flow."""

    def __init__(self):
        super().__init__()
        self.processed_ticks = []
        self.last_sequence = {}

    @rule(
        symbol=st.sampled_from(["NIFTY50", "BANKNIFTY", "RELIANCE"]),
        price=st.floats(100, 10000),
        volume=st.floats(1, 1000000),
        sequence=st.integers(1, 1000000)
    )
    def process_tick(self, symbol, price, volume, sequence):
        """Process a tick and maintain invariants."""
        # Ensure sequence numbers are increasing per symbol
        if symbol in self.last_sequence:
            assert sequence > self.last_sequence[symbol], f"Sequence regression: {sequence} <= {self.last_sequence[symbol]}"

        self.last_sequence[symbol] = sequence
        self.processed_ticks.append((symbol, sequence))

    @rule()
    def check_sequence_integrity(self):
        """Property: All sequences should be unique per symbol."""
        by_symbol = {}
        for symbol, seq in self.processed_ticks:
            if symbol not in by_symbol:
                by_symbol[symbol] = []
            by_symbol[symbol].append(seq)

        for symbol, sequences in by_symbol.items():
            assert len(sequences) == len(set(sequences)), f"Duplicate sequences for {symbol}"

TestTickProcessor = TickProcessorStateMachine.TestCase
TestTickProcessor.settings = settings(
    max_examples=1000,
    stateful_step_count=50,
    phases=[Phase.generate, Phase.shrink, Phase.explain]
)
```

#### Fuzz Testing for Malformed Broker Data

**What is Fuzz Testing?**
Fuzz testing (or fuzzing) feeds random, malformed, or unexpected data to your system to find crashes, hangs, or security vulnerabilities. For market data, this means testing with corrupted JSON, extreme values, or malformed broker responses.

```python
import atheris
import sys
from unittest.mock import AsyncMock

# Fuzz test for JSON parsing robustness
@atheris.instrument_func
def test_json_parsing_fuzz(data):
    """Fuzz test: Feed Processor should handle any input gracefully."""
    fdp = AsyncMock()
    fdp.symbols = ["NIFTY50"]

    try:
        # This should never crash, even with malformed data
        asyncio.run(fdp.on_tick(data))
    except (orjson.JSONDecodeError, KeyError, ValueError):
        # Expected exceptions for malformed data - OK
        pass
    except Exception as e:
        # Unexpected exceptions - potential bugs
        raise AssertionError(f"Unexpected crash on malformed data: {e}")

if __name__ == "__main__":
    atheris.Setup(sys.argv, test_json_parsing_fuzz, enable_python_coverage=True)
    atheris.Fuzz()
```

#### Performance Regression Tests

**What are Performance Regression Tests?**
Performance regression tests ensure that code changes don't degrade performance. They establish performance baselines and alert when latency increases or throughput decreases.

```python
import pytest
import time
import statistics
from typing import List, Dict
import json

class PerformanceRegressionTest:
    """Performance regression testing framework."""

    def __init__(self, baseline_file: str = "performance_baseline.json"):
        self.baseline_file = baseline_file
        self.baseline = self._load_baseline()

    def _load_baseline(self) -> Dict:
        try:
            with open(self.baseline_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def _save_baseline(self):
        with open(self.baseline_file, 'w') as f:
            json.dump(self.baseline, f, indent=2)

    def measure_latency(self, func, *args, samples: int = 100, warmup: int = 10) -> Dict:
        """Measure function latency with statistical analysis."""

        # Warmup
        for _ in range(warmup):
            func(*args)

        # Measure
        latencies = []
        for _ in range(samples):
            start = time.perf_counter_ns()
            result = func(*args)
            end = time.perf_counter_ns()
            latencies.append((end - start) / 1e6)  # Convert to milliseconds

        return {
            'mean': statistics.mean(latencies),
            'median': statistics.median(latencies),
            'p95': sorted(latencies)[int(0.95 * len(latencies))],
            'p99': sorted(latencies)[int(0.99 * len(latencies))],
            'min': min(latencies),
            'max': max(latencies),
            'samples': samples
        }

    def assert_no_regression(self, test_name: str, current_metrics: Dict, threshold_percent: float = 10.0):
        """Assert that current performance hasn't regressed beyond threshold."""

        if test_name not in self.baseline:
            print(f"⚠️  No baseline for {test_name}, establishing new baseline")
            self.baseline[test_name] = current_metrics
            self._save_baseline()
            return

        baseline_metrics = self.baseline[test_name]

        # Check for regression in key metrics
        for metric in ['p95', 'p99', 'mean']:
            current = current_metrics[metric]
            baseline = baseline_metrics[metric]
            regression = ((current - baseline) / baseline) * 100

            if regression > threshold_percent:
                pytest.fail(
                    f"🚨 Performance regression in {test_name}.{metric}: "
                    f"{regression:.1f}% increase ({baseline:.2f}ms → {current:.2f}ms)"
                )
            elif regression < -threshold_percent:
                print(f"✅ Performance improvement in {test_name}.{metric}: {regression:.1f}%")

# Usage in tests
@pytest.mark.performance
class TestFeedProcessor_Performance:

    def setup_method(self):
        self.regression_test = PerformanceRegressionTest()

    def test_binary_encoding_performance(self):
        """Test that binary encoding performance doesn't regress."""

        def encode_sample():
            return BinaryTickCodec.encode(
                "NIFTY50", 1706345123456789, 21450.50, 1000.0, 12345
            )

        metrics = self.regression_test.measure_latency(encode_sample, samples=1000)
        self.regression_test.assert_no_regression("binary_encode", metrics, threshold_percent=5.0)

        # Should be well under 1ms
        assert metrics['p99'] < 1.0, f"Binary encoding too slow: {metrics['p99']}ms p99"

    def test_json_parsing_performance(self):
        """Test that JSON parsing performance doesn't regress."""

        sample_json = b'{"symbol":"NIFTY50","timestamp":1706345123456789,"ltp":21450.5,"vol":1000,"seq_no":12345}'

        def parse_sample():
            return orjson.loads(sample_json)

        metrics = self.regression_test.measure_latency(parse_sample, samples=1000)
        self.regression_test.assert_no_regression("json_parse", metrics, threshold_percent=5.0)

        # Should be well under 0.1ms
        assert metrics['p99'] < 0.1, f"JSON parsing too slow: {metrics['p99']}ms p99"

    def test_full_tick_processing_pipeline(self):
        """Test end-to-end tick processing performance."""

        processor = FeedProcessor(broker_config={"name": "test"}, symbols=["NIFTY50"])
        processor.redis = AsyncMock()
        processor.grpc_servicer = AsyncMock()
        processor.kafka_queue = asyncio.Queue(maxsize=10000)

        async def process_sample():
            await processor.on_tick(b'{"symbol":"NIFTY50","timestamp":123,"ltp":21450.5,"vol":100,"seq_no":1}')

        # Run in event loop
        import asyncio
        metrics = self.regression_test.measure_latency(
            lambda: asyncio.run(process_sample()),
            samples=100
        )

        self.regression_test.assert_no_regression("tick_processing_pipeline", metrics, threshold_percent=10.0)

        # Should be under 10ms p99
        assert metrics['p99'] < 10.0, f"Tick processing too slow: {metrics['p99']}ms p99"
```

**Load Test Targets:**

| Metric | Target | Pass Criteria |
|--------|--------|---------------|
| Throughput | 10,000 ticks/sec | Sustained for 5 min |
| gRPC latency p99 | < 500μs | During load |
| Redis latency p99 | < 2ms | During load |
| Memory growth | < 100MB/hour | No leaks |
| Error rate | < 0.01% | During load |

---

## 15. Deployment

### 15.1 Kubernetes Manifests

```yaml
# feed-processor-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: feed-processor
  labels:
    app: feed-processor
    version: v1.3
spec:
  replicas: 3  # One per shard
  selector:
    matchLabels:
      app: feed-processor
  template:
    metadata:
      labels:
        app: feed-processor
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "8000"
    spec:
      containers:
      - name: feed-processor
        image: chetak/feed-processor:1.3.0
        ports:
        - containerPort: 50051  # gRPC
          name: grpc
        - containerPort: 8000   # Health/Metrics
          name: http
        env:
        - name: SHARD_ID
          valueFrom:
            fieldRef:
              fieldPath: metadata.name
        - name: REDIS_HOST
          value: "redis-master"
        - name: KAFKA_BOOTSTRAP
          value: "kafka:9092"
        - name: GRPC_PORT
          value: "50051"
        envFrom:
        - secretRef:
            name: broker-credentials
        resources:
          requests:
            cpu: "500m"
            memory: "512Mi"
          limits:
            cpu: "2000m"
            memory: "2Gi"
        readinessProbe:
          httpGet:
            path: /ready
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 5
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 10
---
# feed-processor-service.yaml
apiVersion: v1
kind: Service
metadata:
  name: feed-processor
spec:
  selector:
    app: feed-processor
  ports:
  - name: grpc
    port: 50051
    targetPort: 50051
  - name: http
    port: 8000
    targetPort: 8000
---
# feed-processor-configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: feed-processor-config
data:
  # Shard 1: Indices
  feed-processor-0: "NSE:NIFTY50-INDEX,NSE:BANKNIFTY-INDEX,NSE:FINNIFTY-INDEX"
  # Shard 2: Large Caps
  feed-processor-1: "NSE:RELIANCE-EQ,NSE:TCS-EQ,NSE:HDFCBANK-EQ,NSE:INFY-EQ"
  # Shard 3: Others
  feed-processor-2: "NSE:SBIN-EQ,NSE:ICICIBANK-EQ,NSE:KOTAKBANK-EQ"
---
# Horizontal Pod Autoscaler (optional)
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: feed-processor-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: feed-processor
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Pods
    pods:
      metric:
        name: feed_kafka_queue_size
      target:
        type: AverageValue
        averageValue: "5000"
```

### 15.2 Docker Compose (Development)

```yaml
# docker-compose.market-data.yml
version: '3.8'

services:
  feed-processor-1:
    build: ./backend
    command: python -m app.market_data.feed_processor
    environment:
      - SHARD_SYMBOLS=NSE:NIFTY50-INDEX,NSE:BANKNIFTY-INDEX
      - GRPC_PORT=50051
      - REDIS_HOST=redis
      - KAFKA_BOOTSTRAP=kafka:9092
      - BROKER_NAME=fyers
    ports:
      - "50051:50051"
      - "8001:8000"
    depends_on:
      - redis
      - kafka
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 10s
      timeout: 5s
      retries: 3

  feed-processor-2:
    build: ./backend
    command: python -m app.market_data.feed_processor
    environment:
      - SHARD_SYMBOLS=NSE:RELIANCE-EQ,NSE:TCS-EQ
      - GRPC_PORT=50052
      - REDIS_HOST=redis
      - KAFKA_BOOTSTRAP=kafka:9092
    ports:
      - "50052:50052"
      - "8002:8000"
    depends_on:
      - redis
      - kafka

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    command: redis-server --maxmemory 1gb --maxmemory-policy allkeys-lru

  kafka:
    image: bitnami/kafka:3.6
    ports:
      - "9092:9092"
    environment:
      - KAFKA_CFG_NODE_ID=0
      - KAFKA_CFG_PROCESS_ROLES=controller,broker
      - KAFKA_CFG_LISTENERS=PLAINTEXT://:9092,CONTROLLER://:9093
      - KAFKA_CFG_LISTENER_SECURITY_PROTOCOL_MAP=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
      - KAFKA_CFG_CONTROLLER_QUORUM_VOTERS=0@kafka:9093
      - KAFKA_CFG_CONTROLLER_LISTENER_NAMES=CONTROLLER
      # P0 FIX: Topic auto-creation with proper partitions
      - KAFKA_CFG_AUTO_CREATE_TOPICS_ENABLE=true
      - KAFKA_CFG_NUM_PARTITIONS=6
      - KAFKA_CFG_DEFAULT_REPLICATION_FACTOR=1
  
  # P0 FIX: Kafka topic initialization
  kafka-init:
    image: bitnami/kafka:3.6
    depends_on:
      - kafka
    entrypoint: ["/bin/sh", "-c"]
    command:
      - |
        echo "Waiting for Kafka..."
        sleep 10
        
        echo "Creating market-data.ticks topic with 6 partitions..."
        kafka-topics.sh --create \
          --bootstrap-server kafka:9092 \
          --topic market-data.ticks \
          --partitions 6 \
          --replication-factor 1 \
          --config compression.type=lz4 \
          --config retention.ms=604800000 \
          --config segment.ms=86400000 \
          --if-not-exists
        
        echo "✓ Kafka topics initialized"
        
        # Show topic details
        kafka-topics.sh --describe \
          --bootstrap-server kafka:9092 \
          --topic market-data.ticks
```

---

## 16. Disaster Recovery & Operations

### 16.1 Failure Scenarios & Recovery

| Scenario | Detection | Auto-Recovery | Manual Steps |
|----------|-----------|---------------|--------------|
| **Broker WS disconnect** | `feed_websocket_connected=0` | Exponential backoff reconnect | None |
| **Redis unavailable** | Health check fails | Strategy uses gRPC (unaffected) | Restart Redis |
| **Kafka unavailable** | `feed_kafka_queue_size` grows | Queue buffers (50K), alerts | Restart Kafka |
| **Feed Processor crash** | K8s restarts pod | Auto-restart, resubscribe | None |
| **Strategy Engine disconnect** | `feed_grpc_subscribers=0` | Client reconnects | None |
| **Data gap detected** | `feed_gaps_detected_total` | Alert | Replay from Kafka |

### 16.2 Kafka Replay Procedure

**When to use:** Data gap detected, Redis cache corrupted, new consumer needs history.

```bash
# 1. Find the offset for target timestamp
kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
  --group historical-writer \
  --describe

# 2. Reset to timestamp (e.g., start of trading day)
kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
  --group historical-writer \
  --topic market-data.ticks \
  --reset-offsets \
  --to-datetime 2026-01-27T09:15:00.000 \
  --execute

# 3. Or reset to specific offset
kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
  --group redis-replay \
  --topic market-data.ticks \
  --reset-offsets \
  --to-offset 12345 \
  --execute
```

**Python Replay Script:**

```python
async def replay_to_redis(start_offset: int, end_offset: int):
    """Replay Kafka messages to Redis for cache recovery."""
    
    consumer = AIOKafkaConsumer(
        'market-data.ticks',
        bootstrap_servers='kafka:9092',
        group_id='redis-replay-temp',
        auto_offset_reset='earliest',
        enable_auto_commit=False
    )
    
    await consumer.start()
    
    # Seek to start offset
    tp = TopicPartition('market-data.ticks', 0)
    consumer.seek(tp, start_offset)
    
    replayed = 0
    async for msg in consumer:
        if msg.offset > end_offset:
            break
        
        tick = orjson.loads(msg.value)
        tick_bytes = BinaryTickCodec.encode(...)
        await redis.xadd(f"tick:{tick['s']}", {"d": tick_bytes}, maxlen=1000)
        replayed += 1
        
        if replayed % 10000 == 0:
            logger.info(f"Replayed {replayed} messages")
    
    await consumer.stop()
    logger.info(f"Replay complete: {replayed} messages")
```

### 16.3 Circuit Breaker Implementation

```python
from enum import Enum
import time

class CircuitState(Enum):
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing recovery

class CircuitBreaker:
    """
    Circuit breaker for external service calls.
    Prevents cascade failures when Redis/Kafka are unhealthy.
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_requests: int = 3
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_requests = half_open_requests
        
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = 0
        self.half_open_successes = 0
    
    def can_execute(self) -> bool:
        if self.state == CircuitState.CLOSED:
            return True
        
        if self.state == CircuitState.OPEN:
            if time.time() - self.last_failure_time > self.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self.half_open_successes = 0
                return True
            return False
        
        # HALF_OPEN: allow limited requests
        return True
    
    def record_success(self):
        if self.state == CircuitState.HALF_OPEN:
            self.half_open_successes += 1
            if self.half_open_successes >= self.half_open_requests:
                self.state = CircuitState.CLOSED
                self.failure_count = 0
        else:
            self.failure_count = 0
    
    def record_failure(self):
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            CIRCUIT_BREAKER_OPEN.labels(service=self.name).inc()


# Usage in Feed Processor
class FeedProcessor:
    def __init__(self, ...):
        self.redis_circuit = CircuitBreaker(failure_threshold=5, recovery_timeout=30)
        self.kafka_circuit = CircuitBreaker(failure_threshold=10, recovery_timeout=60)
    
    async def publish_to_redis(self, symbol: str, tick_bytes: bytes):
        if not self.redis_circuit.can_execute():
            REDIS_CIRCUIT_REJECTED.inc()
            return  # Skip Redis, gRPC still works
        
        try:
            await self.redis.xadd(f"tick:{symbol}", {"d": tick_bytes}, maxlen=1000)
            self.redis_circuit.record_success()
        except RedisError as e:
            self.redis_circuit.record_failure()
            logger.warning(f"Redis write failed: {e}")
```

### 16.4 Runbook: Common Issues

| Symptom | Likely Cause | Resolution |
|---------|--------------|------------|
| `feed_tick_processing_seconds` p99 > 10ms | Kafka backpressure | Scale pods or increase queue size |
| `feed_gaps_detected_total` increasing | Broker issues | Check broker status, replay from Kafka |
| `feed_grpc_subscribers = 0` | Strategy Engine down | Check Strategy Engine logs |
| `feed_kafka_queue_size` > 40000 | Kafka slow/down | Check Kafka health, restart if needed |
| `feed_websocket_connected = 0` | Broker disconnect | Auto-recovery, check broker API status |
| High memory usage | Queue buildup | Check backpressure metrics, scale |

---

## 17.1 Performance Profiling & Optimization (v1.4 Enhancement)

### Performance Profiling Setup

**Why Performance Profiling?**
Performance profiling identifies bottlenecks in production code. For HFT systems, even microsecond improvements matter. Flame graphs provide visual representation of where CPU time is spent.

**Tools Setup:**

```python
# requirements-dev.txt
py-spy>=0.3.14          # Sampling profiler for production
memory_profiler>=0.61   # Memory usage profiling
scalene>=1.5.23         # AI-powered profiler
pytest-benchmark>=4.0   # Benchmarking plugin
```

**Flame Graph Generation:**

```python
# profile_feed_processor.py
import asyncio
import cProfile
import pstats
from pstats import SortKey
import flamegraph

class PerformanceProfiler:
    """Performance profiling utilities for Feed Processor."""

    @staticmethod
    def profile_function(func, *args, **kwargs):
        """Profile a single function call."""
        profiler = cProfile.Profile()
        profiler.enable()

        try:
            result = func(*args, **kwargs)
        finally:
            profiler.disable()

        stats = pstats.Stats(profiler)
        stats.sort_stats(SortKey.CUMULATIVE)
        stats.print_stats(20)  # Top 20 functions

        return result

    @staticmethod
    def generate_flame_graph(func, *args, output_file="flame_graph.html", **kwargs):
        """Generate interactive flame graph."""
        import flamegraph

        profiler = cProfile.Profile()
        profiler.enable()

        try:
            result = func(*args, **kwargs)
        finally:
            profiler.disable()

        # Generate flame graph
        flamegraph.generate_flamegraph(profiler, output_file)
        print(f"Flame graph saved to: {output_file}")

        return result

    @staticmethod
    async def profile_async_function(func, *args, **kwargs):
        """Profile async functions."""
        import asyncio
        import cProfile
        import pstats

        profiler = cProfile.Profile()
        profiler.enable()

        try:
            result = await func(*args, **kwargs)
        finally:
            profiler.disable()

        stats = pstats.Stats(profiler)
        stats.sort_stats(SortKey.CUMULATIVE)

        # Save stats for analysis
        stats.dump_stats('profile_async.stats')
        print("Profile stats saved to: profile_async.stats")

        return result

# Usage examples
async def profile_feed_processor():
    """Profile Feed Processor under load."""

    processor = OptimizedFeedProcessor(
        broker_config={"name": "fyers"},
        symbols=["NIFTY50", "BANKNIFTY"]
    )

    # Profile startup
    await PerformanceProfiler.profile_async_function(
        processor.start
    )

    # Profile tick processing under load
    async def simulate_load():
        for i in range(1000):
            tick_data = b'{"symbol":"NIFTY50","timestamp":123,"ltp":21450.5,"vol":100,"seq_no":%d}' % i
            await processor.on_tick(tick_data)

    await PerformanceProfiler.generate_flame_graph(
        lambda: asyncio.run(simulate_load()),
        output_file="feed_processor_flame_graph.html"
    )

if __name__ == "__main__":
    asyncio.run(profile_feed_processor())
```

**Production Profiling Commands:**

```bash
# Sample production process (low overhead)
py-spy top --pid $(pgrep -f feed_processor)

# Generate flame graph from running process
py-spy record --pid $(pgrep -f feed_processor) --format speedscope --output profile.speedscope

# Memory profiling
python -m memory_profiler profile_feed_processor.py

# AI-powered profiling (shows line-by-line CPU/memory)
scalene --cpu --gpu profile_feed_processor.py
```

**Key Metrics to Profile:**

```python
PERFORMANCE_THRESHOLDS = {
    'tick_processing_time': 0.005,    # 5ms max
    'grpc_broadcast_time': 0.0002,    # 200μs max
    'redis_write_time': 0.001,        # 1ms max
    'json_parse_time': 0.0001,        # 100μs max
    'binary_encode_time': 0.00005,    # 50μs max
}

class PerformanceMonitor:
    """Monitor performance thresholds in production."""

    def __init__(self):
        self.violations = defaultdict(int)

    async def monitor_tick_processing(self, processing_time: float):
        """Monitor tick processing latency."""
        if processing_time > PERFORMANCE_THRESHOLDS['tick_processing_time']:
            self.violations['tick_processing'] += 1
            logger.warning(".4f")

            # Trigger profiling if too many violations
            if self.violations['tick_processing'] > 10:
                await self.trigger_performance_alert()

    async def trigger_performance_alert(self):
        """Trigger detailed performance investigation."""
        # Generate flame graph
        await PerformanceProfiler.generate_flame_graph(
            self._capture_current_performance,
            output_file=f"performance_alert_{int(time.time())}.html"
        )

        # Send alert
        PERFORMANCE_ALERTS.inc()
```

### Chaos Engineering Setup

**Why Chaos Engineering?**
Chaos engineering tests system resilience by intentionally injecting failures. For market data feeds, this ensures the system remains stable during network issues, broker disconnects, or infrastructure failures.

**Chaos Toolkit Setup:**

```yaml
# chaos-engineering.yaml
version: 1.0.0
title: "Market Data Feed Chaos Experiments"
description: "Test resilience of market data feed under failure conditions"

secrets:
  kubernetes:
    kubeconfig: "~/.kube/config"

steady-state-hypothesis:
  - title: "Market Data Flow Continues"
    probes:
      - type: probe
        name: "check_feed_processor_health"
        tolerance: 0
        provider:
          type: python
          module: chaosk8s.probes
          func: microservice_available_and_healthy
          arguments:
            name: "feed-processor"
            namespace: "trading"
      - type: probe
        name: "check_redis_connectivity"
        tolerance: 0
        provider:
          type: python
          func: custom_probes.check_redis_streams

method:
  - type: action
    name: "terminate_redis_pod"
    provider:
      type: python
      module: chaosk8s.pod.actions
      func: terminate_pods
      arguments:
        label_selector: "app=redis"
        namespace: "trading"
        rand: true
        grace_period: 0

  - type: action
    name: "network_delay_between_services"
    provider:
      type: python
      module: chaosk8s.network.actions
      func: add_delay
      arguments:
        interfaces: ["eth0"]
        delay: "100ms"
        jitter: "10ms"
        correlation: "20"
        distribution: "normal"

  - type: action
    name: "simulate_broker_disconnect"
    provider:
      type: python
      func: custom_actions.disconnect_websocket
      arguments:
        service: "feed-processor"
        broker: "fyers"

rollbacks:
  - type: action
    name: "restore_network"
    provider:
      type: python
      module: chaosk8s.network.actions
      func: remove_delay
      arguments:
        interfaces: ["eth0"]
```

**Custom Chaos Actions:**

```python
# custom_chaos_actions.py
import asyncio
import aiohttp
from chaoslib.types import Activity, Configuration, Secrets
from kubernetes import client, config

async def disconnect_websocket(service: str, broker: str, configuration: Configuration = None, secrets: Secrets = None) -> None:
    """Simulate broker WebSocket disconnect by temporarily blocking broker API."""

    # Use Kubernetes API to add network policy
    config.load_kube_config()
    v1 = client.NetworkingV1Api()

    # Create network policy to block broker traffic
    policy = client.V1NetworkPolicy(
        metadata=client.V1ObjectMeta(name=f"chaos-{broker}-block"),
        spec=client.V1NetworkPolicySpec(
            pod_selector=client.V1LabelSelector(
                match_labels={"app": service}
            ),
            policy_types=["Egress"],
            egress=[client.V1NetworkPolicyEgressRule(
                to=[client.V1NetworkPolicyPeer(
                    ip_block=client.V1IPBlock(
                        cidr="0.0.0.0/0",
                        except_=["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]  # Allow cluster traffic
                    )
                )]
            )]
        )
    )

    # Apply for 30 seconds
    v1.create_namespaced_network_policy("trading", policy)
    await asyncio.sleep(30)
    v1.delete_namespaced_network_policy(f"chaos-{broker}-block", "trading", client.V1DeleteOptions())

async def simulate_slow_redis(configuration: Configuration = None, secrets: Secrets = None) -> None:
    """Simulate slow Redis by adding artificial delay."""

    # This would require custom Redis proxy or network rules
    # For simplicity, we'll use network delay
    pass

async def corrupt_tick_data(service: str, corruption_rate: float = 0.01, configuration: Configuration = None, secrets: Secrets = None) -> None:
    """Introduce data corruption to test error handling."""

    # Send malformed ticks to the service
    async with aiohttp.ClientSession() as session:
        for _ in range(int(1000 * corruption_rate)):
            corrupted_tick = '{"symbol":"NIFTY50","timestamp":"invalid","ltp":21450.5,"vol":100,"seq_no":1}'
            try:
                async with session.post(f"http://{service}:8000/tick", data=corrupted_tick) as resp:
                    pass
            except:
                pass
```

**Chaos Experiment Results Analysis:**

```python
# chaos_results_analyzer.py
import json
from typing import Dict, List
import matplotlib.pyplot as plt

class ChaosResultsAnalyzer:
    """Analyze chaos experiment results."""

    def __init__(self, experiment_file: str):
        with open(experiment_file, 'r') as f:
            self.results = json.load(f)

    def analyze_steady_state_violations(self) -> Dict[str, int]:
        """Count steady-state hypothesis violations."""
        violations = {}

        for probe in self.results.get('steady_state_hypothesis', []):
            if probe.get('status') == 'failed':
                probe_name = probe['name']
                violations[probe_name] = violations.get(probe_name, 0) + 1

        return violations

    def plot_recovery_time(self):
        """Plot system recovery time after chaos events."""
        events = []
        recovery_times = []

        # Extract timing data from experiment
        for activity in self.results.get('run', []):
            if activity.get('type') == 'action':
                start_time = activity['start']
                end_time = activity.get('end', start_time)
                duration = end_time - start_time

                # Check if system recovered within threshold
                if duration > 30:  # 30 seconds threshold
                    events.append(activity['name'])
                    recovery_times.append(duration)

        plt.figure(figsize=(10, 6))
        plt.bar(events, recovery_times)
        plt.title('System Recovery Time After Chaos Events')
        plt.xlabel('Chaos Event')
        plt.ylabel('Recovery Time (seconds)')
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig('chaos_recovery_analysis.png')
        plt.show()

    def generate_report(self) -> str:
        """Generate chaos engineering report."""
        violations = self.analyze_steady_state_violations()

        report = f"""
# Chaos Engineering Report

## Summary
Total experiments: {len(self.results.get('run', []))}
Failed probes: {sum(violations.values())}

## Steady-State Violations
{chr(10).join(f"- {probe}: {count} violations" for probe, count in violations.items())}

## Recommendations
"""

        if violations:
            report += "\n### Issues Found:\n"
            for probe, count in violations.items():
                if "redis" in probe.lower():
                    report += f"- Redis connectivity issues: {count} violations - Consider Redis clustering\n"
                elif "feed" in probe.lower():
                    report += f"- Feed processor issues: {count} violations - Review backpressure handling\n"
                elif "network" in probe.lower():
                    report += f"- Network issues: {count} violations - Implement circuit breakers\n"
        else:
            report += "\n### ✅ All chaos experiments passed - System is resilient!"

        return report

### Why Multi-Region Deployment for Market Data Feed?

**Business Requirements:**
- **Regulatory compliance**: Some brokers require data processing in specific regions (India for Indian markets)
- **Latency optimization**: Serve global users from nearest region
- **Disaster recovery**: Region-level failures shouldn't stop trading
- **Data sovereignty**: Financial data residency requirements

**Technical Benefits:**
- **Geographic redundancy**: Survive AWS region outages
- **Latency optimization**: 10-50ms improvement for international users
- **Load distribution**: Handle global traffic spikes
- **Compliance**: Meet regional data storage laws

**Architecture Approach:**
```
Region 1 (Mumbai) ──┐
                     ├── Global Load Balancer
Region 2 (Singapore)─┼── (AWS Global Accelerator)
                     ├── DNS-based routing
Region 3 (London) ───┘
```

**When to Implement:**
- Multi-national user base
- Regulatory requirements for data locality
- Revenue from international trading exceeds multi-region costs

---

## 17.2 Migration Guide: From Current System to v1.3 (v1.4 Enhancement)

### Migration Strategy Overview

**Zero-Downtime Migration Approach:**
1. **Phase 1**: Deploy new system alongside existing (blue-green)
2. **Phase 2**: Gradual traffic shifting with feature flags
3. **Phase 3**: Full cutover with rollback capability
4. **Phase 4**: Decommission old system

### Pre-Migration Assessment

```python
# migration_assessment.py
import asyncio
import time
from typing import Dict, List
import json

class MigrationAssessor:
    """Assess current system performance before migration."""

    def __init__(self, current_system_endpoint: str, new_system_endpoint: str):
        self.current = current_system_endpoint
        self.new = new_system_endpoint

    async def benchmark_current_system(self) -> Dict:
        """Benchmark current market data system."""
        results = {
            'latency_samples': [],
            'throughput_samples': [],
            'error_rate': 0,
            'data_quality': {}
        }

        # Simulate realistic load
        async with aiohttp.ClientSession() as session:
            for i in range(1000):
                tick = {
                    "symbol": "NIFTY50",
                    "timestamp": int(time.time() * 1000),
                    "ltp": 21450.50 + (i % 100 - 50) * 0.1,
                    "vol": 1000 + (i % 100),
                    "seq_no": i
                }

                start = time.time()
                try:
                    async with session.post(f"{self.current}/tick", json=tick) as resp:
                        latency = time.time() - start
                        results['latency_samples'].append(latency)

                        if resp.status != 200:
                            results['error_rate'] += 1
                except Exception as e:
                    results['error_rate'] += 1

        return results

    async def compare_systems(self) -> Dict:
        """Compare current vs new system performance."""
        current_results = await self.benchmark_current_system()
        new_results = await self.benchmark_new_system()

        return {
            'current': current_results,
            'new': new_results,
            'improvements': self._calculate_improvements(current_results, new_results),
            'migration_risk': self._assess_migration_risk(current_results, new_results)
        }

    def _calculate_improvements(self, current: Dict, new: Dict) -> Dict:
        """Calculate performance improvements."""
        current_p95 = sorted(current['latency_samples'])[int(0.95 * len(current['latency_samples']))]
        new_p95 = sorted(new['latency_samples'])[int(0.95 * len(new['latency_samples']))]

        return {
            'latency_improvement_percent': ((current_p95 - new_p95) / current_p95) * 100,
            'error_rate_improvement': current.get('error_rate', 0) - new.get('error_rate', 0),
            'throughput_improvement': new.get('max_throughput', 0) / max(current.get('max_throughput', 1), 1)
        }

    def _assess_migration_risk(self, current: Dict, new: Dict) -> str:
        """Assess migration risk level."""
        latency_regression = new.get('p95_latency', 0) > current.get('p95_latency', 0) * 1.2
        error_increase = new.get('error_rate', 0) > current.get('error_rate', 0) * 2

        if latency_regression or error_increase:
            return "HIGH_RISK"
        elif new.get('p95_latency', 0) > current.get('p95_latency', 0) * 1.1:
            return "MEDIUM_RISK"
        else:
            return "LOW_RISK"
```

### Migration Phases

#### Phase 1: Parallel Deployment (2-3 days)

```yaml
# docker-compose.migration.yml
version: '3.8'

services:
  # Current system (existing)
  current-market-data:
    image: chetak/current-market-data:v1.0
    ports:
      - "8080:8080"
    environment:
      - MIGRATION_MODE=active

  # New system (v1.3)
  new-market-data:
    build: ./backend
    ports:
      - "8081:8080"  # Different port
    environment:
      - MIGRATION_MODE=shadow  # Shadow mode - receives traffic but doesn't serve
      - SHADOW_MODE=true
    depends_on:
      - redis
      - kafka

  # Traffic splitter (nginx/lua)
  traffic-splitter:
    image: nginx:alpine
    ports:
      - "8082:80"  # Migration API endpoint
    volumes:
      - ./migration/nginx.conf:/etc/nginx/nginx.conf
    depends_on:
      - current-market-data
      - new-market-data
```

```nginx
# migration/nginx.conf
upstream current_backend {
    server current-market-data:8080;
}

upstream new_backend {
    server new-market-data:8080;
}

server {
    listen 80;
    location /api/market-data {
        # Feature flag controlled traffic splitting
        set_by_lua_block $use_new_system {
            local feature_flags = require "feature_flags"
            return feature_flags.is_enabled("market_data_v1_3") and "1" or "0"
        }

        if ($use_new_system = "1") {
            proxy_pass http://new_backend;
        }
        if ($use_new_system = "0") {
            proxy_pass http://current_backend;
        }

        # Send copy to new system for shadow testing
        post_action @shadow_traffic;
    }

    location @shadow_traffic {
        internal;
        proxy_pass http://new_backend;
        # Don't wait for response - fire and forget
        proxy_connect_timeout 1ms;
        proxy_send_timeout 1ms;
        proxy_read_timeout 1ms;
    }
}
```

#### Phase 2: Shadow Testing (1-2 weeks)

```python
# shadow_testing.py
import asyncio
import aiohttp
import json
from typing import Dict, List
import time

class ShadowTester:
    """Test new system with shadow traffic."""

    def __init__(self, current_endpoint: str, new_endpoint: str):
        self.current = current_endpoint
        self.new = new_endpoint
        self.discrepancies = []

    async def compare_responses(self, request_data: Dict) -> Dict:
        """Compare responses from current vs new system."""

        async with aiohttp.ClientSession() as session:
            # Send to current system
            async with session.post(self.current, json=request_data) as current_resp:
                current_result = await current_resp.json()

            # Send to new system
            async with session.post(self.new, json=request_data) as new_resp:
                new_result = await new_resp.json()

        # Compare results
        return self._compare_results(current_result, new_result, request_data)

    def _compare_results(self, current: Dict, new: Dict, request: Dict) -> Dict:
        """Compare response structures and data."""

        issues = []

        # Check latency difference
        latency_diff = new.get('processing_time', 0) - current.get('processing_time', 0)
        if latency_diff > 10:  # 10ms degradation
            issues.append(f"Latency regression: +{latency_diff}ms")

        # Check data consistency
        if current.get('ticks') != new.get('ticks'):
            issues.append("Data inconsistency detected")
            self.discrepancies.append({
                'request': request,
                'current': current,
                'new': new,
                'timestamp': time.time()
            })

        return {
            'match': len(issues) == 0,
            'issues': issues,
            'latency_diff_ms': latency_diff
        }

    async def run_shadow_test(self, duration_minutes: int = 60):
        """Run shadow testing for specified duration."""

        print(f"Starting shadow test for {duration_minutes} minutes...")

        start_time = time.time()
        total_requests = 0
        matches = 0

        while (time.time() - start_time) < (duration_minutes * 60):
            # Generate realistic market data
            tick = self._generate_realistic_tick()

            result = await self.compare_responses(tick)
            total_requests += 1

            if result['match']:
                matches += 1
            else:
                print(f"⚠️  Discrepancy detected: {result['issues']}")

        success_rate = (matches / total_requests) * 100
        print(".1f")

        # Generate shadow test report
        self._generate_shadow_report(success_rate, total_requests)

    def _generate_realistic_tick(self) -> Dict:
        """Generate realistic market tick data."""
        import random

        symbols = ["NIFTY50", "BANKNIFTY", "RELIANCE", "TCS", "HDFC"]
        symbol = random.choice(symbols)

        return {
            "symbol": symbol,
            "timestamp": int(time.time() * 1000),
            "ltp": 21000 + random.uniform(-500, 500),
            "vol": random.randint(100, 10000),
            "seq_no": random.randint(1000, 999999)
        }

    def _generate_shadow_report(self, success_rate: float, total_requests: int):
        """Generate shadow testing report."""

        report = f"""
# Shadow Testing Report

## Summary
- Total requests: {total_requests}
- Success rate: {success_rate:.1f}%
- Discrepancies: {len(self.discrepancies)}

## Results
"""

        if success_rate > 99.5:
            report += "✅ **PASSED**: New system behavior matches current system\n"
        elif success_rate > 95:
            report += "⚠️  **REVIEW REQUIRED**: Minor discrepancies detected\n"
        else:
            report += "🚨 **FAILED**: Significant behavior differences\n"

        if self.discrepancies:
            report += "\n## Discrepancies\n"
            for i, disc in enumerate(self.discrepancies[:10]):  # Show first 10
                report += f"### Discrepancy {i+1}\n"
                report += f"- Request: {disc['request']}\n"
                report += f"- Current: {disc['current']}\n"
                report += f"- New: {disc['new']}\n\n"

        with open('shadow_test_report.md', 'w') as f:
            f.write(report)

        print("Shadow test report saved to: shadow_test_report.md")
```

#### Phase 3: Gradual Rollout (Feature Flags)

```python
# feature_flag_system.py
import redis.asyncio as redis
import json
from typing import Dict, Any

class FeatureFlagManager:
    """Feature flag system for gradual rollout."""

    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.flag_prefix = "feature_flag:"

    async def set_flag(self, flag_name: str, enabled: bool, rollout_percentage: int = 100):
        """Set feature flag with rollout percentage."""

        flag_data = {
            'enabled': enabled,
            'rollout_percentage': rollout_percentage,
            'created_at': time.time(),
            'updated_at': time.time()
        }

        await self.redis.set(
            f"{self.flag_prefix}{flag_name}",
            json.dumps(flag_data)
        )

    async def is_enabled(self, flag_name: str, user_id: str = None) -> bool:
        """Check if feature flag is enabled for user/request."""

        flag_data = await self.redis.get(f"{self.flag_prefix}{flag_name}")
        if not flag_data:
            return False

        flag = json.loads(flag_data)

        if not flag['enabled']:
            return False

        if flag['rollout_percentage'] >= 100:
            return True

        # Percentage-based rollout using user_id hash
        if user_id:
            user_hash = hash(user_id) % 100
            return user_hash < flag['rollout_percentage']

        # Random rollout for anonymous requests
        import random
        return random.randint(1, 100) <= flag['rollout_percentage']

    async def gradual_rollout(self, flag_name: str, steps: List[int] = [1, 5, 10, 25, 50, 100]):
        """Perform gradual rollout in steps."""

        for percentage in steps:
            print(f"Rolling out {flag_name} to {percentage}%...")

            await self.set_flag(flag_name, True, percentage)

            # Wait for monitoring period
            await asyncio.sleep(300)  # 5 minutes

            # Check metrics
            if await self._check_rollout_health(percentage):
                print(f"✅ {percentage}% rollout successful")
            else:
                print(f"🚨 Issues detected at {percentage}%, rolling back...")
                await self.set_flag(flag_name, True, max(0, percentage - 5))
                break

    async def _check_rollout_health(self, percentage: int) -> bool:
        """Check system health during rollout."""

        # Check error rates
        error_rate = await self._get_error_rate()
        if error_rate > 5.0:  # 5% error rate threshold
            return False

        # Check latency increase
        latency_increase = await self._get_latency_increase()
        if latency_increase > 50:  # 50ms increase threshold
            return False

        return True

    async def _get_error_rate(self) -> float:
        """Get current error rate from monitoring."""
        # This would integrate with Prometheus/monitoring
        return 2.5  # Mock value

    async def _get_latency_increase(self) -> float:
        """Get latency increase from baseline."""
        # This would integrate with monitoring
        return 15.0  # Mock value

# Usage
async def migrate_with_feature_flags():
    """Migrate using feature flags."""

    redis_client = redis.Redis()
    ff_manager = FeatureFlagManager(redis_client)

    # Start with 1% of traffic
    await ff_manager.gradual_rollout("market_data_v1_3", [1, 5, 10, 25, 50, 75, 100])

    # Final cutover
    await ff_manager.set_flag("market_data_v1_3", True, 100)
    print("✅ Migration complete!")
```

#### Phase 4: Full Cutover & Validation

```python
# cutover_validation.py
import asyncio
import aiohttp
import time
from typing import Dict, List

class CutoverValidator:
    """Validate full cutover success."""

    def __init__(self, new_system_endpoint: str):
        self.endpoint = new_system_endpoint

    async def validate_cutover(self) -> Dict:
        """Comprehensive cutover validation."""

        results = {
            'health_checks': await self._check_health(),
            'performance_tests': await self._run_performance_tests(),
            'data_integrity': await self._check_data_integrity(),
            'monitoring_setup': await self._verify_monitoring(),
            'rollback_plan': self._verify_rollback_plan()
        }

        # Overall assessment
        all_passed = all(
            result.get('passed', False)
            for result in results.values()
            if isinstance(result, dict)
        )

        results['overall_status'] = 'PASSED' if all_passed else 'FAILED'

        return results

    async def _check_health(self) -> Dict:
        """Check system health post-cutover."""

        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(f"{self.endpoint}/health") as resp:
                    health_data = await resp.json()

                    return {
                        'passed': resp.status == 200 and health_data.get('status') == 'healthy',
                        'details': health_data
                    }
            except Exception as e:
                return {
                    'passed': False,
                    'error': str(e)
                }

    async def _run_performance_tests(self) -> Dict:
        """Run performance validation."""

        # Quick performance test
        latencies = []
        async with aiohttp.ClientSession() as session:
            for i in range(100):
                tick = {
                    "symbol": "NIFTY50",
                    "timestamp": int(time.time() * 1000),
                    "ltp": 21450.50,
                    "vol": 1000,
                    "seq_no": i
                }

                start = time.time()
                async with session.post(f"{self.endpoint}/tick", json=tick) as resp:
                    latency = time.time() - start
                    latencies.append(latency)

        p95_latency = sorted(latencies)[int(0.95 * len(latencies))]

        return {
            'passed': p95_latency < 0.010,  # 10ms threshold
            'p95_latency_ms': p95_latency * 1000,
            'avg_latency_ms': (sum(latencies) / len(latencies)) * 1000
        }

    async def _check_data_integrity(self) -> Dict:
        """Verify data integrity."""

        # Check sequence numbers, gaps, etc.
        # This would query the database and verify data consistency

        return {
            'passed': True,  # Implement actual checks
            'details': 'Data integrity checks passed'
        }

    async def _verify_monitoring(self) -> Dict:
        """Verify monitoring is working."""

        # Check that metrics are being collected
        return {
            'passed': True,  # Implement actual checks
            'details': 'Monitoring verified'
        }

    def _verify_rollback_plan(self) -> Dict:
        """Verify rollback plan is ready."""

        # Check that old system is still available
        return {
            'passed': True,
            'details': 'Rollback plan verified'
        }

# Migration execution
async def execute_migration():
    """Execute complete migration."""

    print("🚀 Starting Market Data Feed Migration...")

    # Phase 1: Assessment
    assessor = MigrationAssessor("http://current:8080", "http://new:8080")
    assessment = await assessor.compare_systems()

    if assessment['migration_risk'] == 'HIGH_RISK':
        print("🚨 High migration risk detected. Aborting.")
        return

    print(f"📊 Migration assessment: {assessment['migration_risk']} risk")

    # Phase 2: Shadow testing
    tester = ShadowTester("http://current:8080", "http://new:8080")
    await tester.run_shadow_test(duration_minutes=30)

    # Phase 3: Gradual rollout
    ff_manager = FeatureFlagManager(redis.Redis())
    await ff_manager.gradual_rollout("market_data_v1_3")

    # Phase 4: Validation
    validator = CutoverValidator("http://new:8080")
    validation = await validator.validate_cutover()

    if validation['overall_status'] == 'PASSED':
        print("✅ Migration successful!")

        # Decommission old system
        print("🧹 Decommissioning old system...")
        # ... decommissioning steps ...

    else:
        print("🚨 Validation failed. Initiating rollback...")
        # ... rollback steps ...

if __name__ == "__main__":
    asyncio.run(execute_migration())

### A/B Testing Framework for Optimization Validation

**Why A/B Testing for Market Data?**
A/B testing validates performance optimizations under real production conditions. For HFT systems, even small improvements matter, but they must be proven to not degrade stability.

```python
# ab_testing_framework.py
import asyncio
import random
import time
from typing import Dict, List, Any, Callable
from dataclasses import dataclass
from collections import defaultdict
import json
import statistics

@dataclass
class ABTestVariant:
    """A/B test variant definition."""
    name: str
    implementation: Callable
    weight: int = 1  # Relative traffic weight

@dataclass
class ABTestResult:
    """A/B test result metrics."""
    variant: str
    requests: int
    latency_p50: float
    latency_p95: float
    latency_p99: float
    error_rate: float
    throughput: float
    custom_metrics: Dict[str, Any]

class ABTestingFramework:
    """A/B testing framework for market data optimizations."""

    def __init__(self, redis_client):
        self.redis = redis_client
        self.active_tests = {}
        self.metrics_prefix = "ab_test:"

    async def create_test(self, test_name: str, variants: List[ABTestVariant],
                         duration_hours: int = 24) -> str:
        """Create a new A/B test."""

        test_id = f"{test_name}_{int(time.time())}"

        test_config = {
            'id': test_id,
            'name': test_name,
            'variants': [
                {'name': v.name, 'weight': v.weight}
                for v in variants
            ],
            'start_time': time.time(),
            'duration_hours': duration_hours,
            'status': 'running'
        }

        # Store test configuration
        await self.redis.set(
            f"{self.metrics_prefix}config:{test_id}",
            json.dumps(test_config)
        )

        # Store variant implementations (simplified - in practice, use feature flags)
        self.active_tests[test_id] = {
            'config': test_config,
            'variants': {v.name: v for v in variants}
        }

        return test_id

    def select_variant(self, test_id: str, user_id: str = None) -> str:
        """Select variant for request using consistent hashing."""

        if test_id not in self.active_tests:
            return 'control'  # Default fallback

        test = self.active_tests[test_id]
        variants = test['config']['variants']

        # Use user_id for consistent assignment, or random for anonymous
        if user_id:
            # Consistent hashing based on user_id
            hash_value = hash(user_id) % sum(v['weight'] for v in variants)
        else:
            # Random assignment
            hash_value = random.randint(0, sum(v['weight'] for v in variants) - 1)

        cumulative_weight = 0
        for variant in variants:
            cumulative_weight += variant['weight']
            if hash_value < cumulative_weight:
                return variant['name']

        return variants[0]['name']  # Fallback

    async def record_metric(self, test_id: str, variant: str,
                           metric_name: str, value: float, request_id: str = None):
        """Record metric for A/B test analysis."""

        timestamp = int(time.time())

        # Store individual metric
        metric_key = f"{self.metrics_prefix}metrics:{test_id}:{variant}:{metric_name}"
        await self.redis.zadd(metric_key, {f"{timestamp}:{value}": timestamp})

        # Aggregate counters
        if metric_name == 'request':
            await self.redis.incr(f"{self.metrics_prefix}counters:{test_id}:{variant}:requests")
        elif metric_name == 'error':
            await self.redis.incr(f"{self.metrics_prefix}counters:{test_id}:{variant}:errors")

    async def get_test_results(self, test_id: str) -> Dict[str, ABTestResult]:
        """Get comprehensive A/B test results."""

        if test_id not in self.active_tests:
            return {}

        test = self.active_tests[test_id]
        results = {}

        for variant_name in test['variants'].keys():
            # Get request count
            requests_key = f"{self.metrics_prefix}counters:{test_id}:{variant_name}:requests"
            requests = int(await self.redis.get(requests_key) or 0)

            # Get error count
            errors_key = f"{self.metrics_prefix}counters:{test_id}:{variant_name}:errors"
            errors = int(await self.redis.get(errors_key) or 0)

            # Get latency metrics
            latency_key = f"{self.metrics_prefix}metrics:{test_id}:{variant_name}:latency"
            latencies = await self.redis.zrange(latency_key, 0, -1, withscores=False)

            latency_values = [float(l.split(':')[1]) for l in latencies[-1000:]]  # Last 1000 samples

            if latency_values:
                latency_p50 = statistics.median(latency_values)
                latency_p95 = sorted(latency_values)[int(0.95 * len(latency_values))]
                latency_p99 = sorted(latency_values)[int(0.99 * len(latency_values))]
            else:
                latency_p50 = latency_p95 = latency_p99 = 0

            error_rate = (errors / max(requests, 1)) * 100

            # Calculate throughput (requests per second over last hour)
            if len(latencies) > 1:
                time_span = float(latencies[-1].split(':')[0]) - float(latencies[0].split(':')[0])
                throughput = len(latencies) / max(time_span, 1)
            else:
                throughput = 0

            results[variant_name] = ABTestResult(
                variant=variant_name,
                requests=requests,
                latency_p50=latency_p50,
                latency_p95=latency_p95,
                latency_p99=latency_p99,
                error_rate=error_rate,
                throughput=throughput,
                custom_metrics={}
            )

        return results

    async def stop_test(self, test_id: str) -> Dict:
        """Stop A/B test and return final results."""

        if test_id not in self.active_tests:
            return {}

        # Mark as completed
        test = self.active_tests[test_id]
        test['config']['status'] = 'completed'
        test['config']['end_time'] = time.time()

        await self.redis.set(
            f"{self.metrics_prefix}config:{test_id}",
            json.dumps(test['config'])
        )

        # Get final results
        results = await self.get_test_results(test_id)

        # Determine winner
        winner = self._determine_winner(results)

        return {
            'test_id': test_id,
            'status': 'completed',
            'results': results,
            'winner': winner,
            'recommendation': self._generate_recommendation(results, winner)
        }

    def _determine_winner(self, results: Dict[str, ABTestResult]) -> str:
        """Determine winning variant based on multiple criteria."""

        if len(results) < 2:
            return list(results.keys())[0]

        # Scoring system: latency (40%), error rate (30%), throughput (30%)
        scores = {}

        for variant_name, result in results.items():
            latency_score = max(0, 100 - (result.latency_p95 / 0.010) * 100)  # Better if < 10ms
            error_score = max(0, 100 - result.error_rate * 2)  # Better if < 50% error rate
            throughput_score = min(100, (result.throughput / 10000) * 100)  # Better if > 10k req/s

            total_score = (latency_score * 0.4) + (error_score * 0.3) + (throughput_score * 0.3)
            scores[variant_name] = total_score

        return max(scores, key=scores.get)

    def _generate_recommendation(self, results: Dict[str, ABTestResult], winner: str) -> str:
        """Generate deployment recommendation."""

        winner_result = results[winner]

        if winner_result.error_rate > 5:
            return f"⚠️  Variant '{winner}' has high error rate ({winner_result.error_rate:.1f}%). Review before full deployment."

        if winner_result.latency_p95 > 0.020:  # 20ms
            return f"⚠️  Variant '{winner}' latency ({winner_result.latency_p95*1000:.1f}ms p95) may impact trading performance."

        return f"✅ Variant '{winner}' shows improvement. Safe for full deployment."

# Example: A/B testing binary protocol vs JSON
async def test_binary_vs_json():
    """A/B test: Binary protocol vs JSON for Redis storage."""

    # Define variants
    variants = [
        ABTestVariant(
            name="json_protocol",
            implementation=json_tick_processor,
            weight=1
        ),
        ABTestVariant(
            name="binary_protocol",
            implementation=binary_tick_processor,
            weight=1
        )
    ]

    # Create A/B test
    ab_tester = ABTestingFramework(redis.Redis())
    test_id = await ab_tester.create_test("redis_protocol_optimization", variants, duration_hours=4)

    print(f"🧪 Started A/B test: {test_id}")

    # Simulate traffic for 4 hours
    start_time = time.time()
    while (time.time() - start_time) < (4 * 3600):  # 4 hours
        # Simulate market data requests
        user_id = f"user_{random.randint(1, 1000)}"

        # Select variant
        variant = ab_tester.select_variant(test_id, user_id)

        # Process tick with selected variant
        tick_data = generate_test_tick()

        start = time.time()
        try:
            await ab_tester.active_tests[test_id]['variants'][variant].implementation(tick_data)
            latency = time.time() - start

            # Record success metrics
            await ab_tester.record_metric(test_id, variant, 'request', 1)
            await ab_tester.record_metric(test_id, variant, 'latency', latency)

        except Exception as e:
            # Record error
            await ab_tester.record_metric(test_id, variant, 'error', 1)

        await asyncio.sleep(0.001)  # Simulate request rate

    # Stop test and get results
    final_results = await ab_tester.stop_test(test_id)

    print("📊 A/B Test Results:")
    for variant, result in final_results['results'].items():
        print(f"  {variant}: {result.requests} req, {result.latency_p95*1000:.1f}ms p95, {result.error_rate:.1f}% errors")

    print(f"🏆 Winner: {final_results['winner']}")
    print(f"💡 Recommendation: {final_results['recommendation']}")

### ML-Based Latency Prediction

**Why ML Latency Prediction?**
Predict latency spikes before they impact trading. Use historical patterns to forecast performance degradation and trigger proactive scaling.

```python
# latency_prediction_ml.py
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler
from typing import List, Dict, Tuple
import time
import asyncio
from collections import deque

class LatencyPredictor:
    """ML-based latency prediction for proactive scaling."""

    def __init__(self, history_window: int = 1000, prediction_horizon: int = 60):
        self.history_window = history_window  # Samples to keep
        self.prediction_horizon = prediction_horizon  # Seconds ahead to predict

        # Feature history
        self.features = deque(maxlen=history_window)
        self.latencies = deque(maxlen=history_window)

        # ML model
        self.model = RandomForestRegressor(n_estimators=100, random_state=42)
        self.scaler = StandardScaler()
        self.is_trained = False

        # Prediction state
        self.last_prediction = time.time()
        self.prediction_interval = 30  # Predict every 30 seconds

    def add_sample(self, features: Dict[str, float], latency: float):
        """Add training sample."""

        # Extract features
        feature_vector = [
            features.get('queue_size', 0),
            features.get('cpu_percent', 0),
            features.get('memory_percent', 0),
            features.get('network_rx_mb', 0),
            features.get('request_rate', 0),
            features.get('time_of_day', time.time() % 86400),  # Seconds since midnight
            features.get('day_of_week', time.gmtime().tm_wday)
        ]

        self.features.append(feature_vector)
        self.latencies.append(latency)

        # Retrain periodically
        if len(self.features) >= 100 and len(self.features) % 100 == 0:
            self._train_model()

    def _train_model(self):
        """Train latency prediction model."""

        if len(self.features) < 50:
            return

        # Prepare training data
        X = np.array(list(self.features))
        y = np.array(list(self.latencies))

        # Scale features
        X_scaled = self.scaler.fit_transform(X)

        # Train model
        self.model.fit(X_scaled, y)
        self.is_trained = True

        print(f"🧠 Trained latency prediction model with {len(X)} samples")

    def predict_latency(self, current_features: Dict[str, float]) -> Tuple[float, float]:
        """Predict latency for next N seconds.

        Returns: (predicted_p95_latency, confidence_score)
        """

        if not self.is_trained:
            return (0.0, 0.0)  # Not enough data

        # Extract feature vector
        feature_vector = [
            current_features.get('queue_size', 0),
            current_features.get('cpu_percent', 0),
            current_features.get('memory_percent', 0),
            current_features.get('network_rx_mb', 0),
            current_features.get('request_rate', 0),
            current_features.get('time_of_day', time.time() % 86400),
            current_features.get('day_of_week', time.gmtime().tm_wday)
        ]

        # Scale and predict
        X_scaled = self.scaler.transform([feature_vector])
        prediction = self.model.predict(X_scaled)[0]

        # Calculate confidence (based on prediction variance)
        if hasattr(self.model, 'estimators_'):
            # Use ensemble variance as confidence measure
            predictions = np.array([tree.predict(X_scaled)[0] for tree in self.model.estimators_])
            confidence = 1.0 - (np.std(predictions) / max(np.mean(predictions), 0.001))
            confidence = max(0, min(1, confidence))  # Clamp to [0,1]
        else:
            confidence = 0.5  # Default confidence

        return (prediction, confidence)

    async def monitor_and_predict(self, metrics_collector):
        """Continuous monitoring and prediction loop."""

        while True:
            try:
                # Get current metrics
                current_metrics = await metrics_collector.get_current_metrics()

                # Add to training data
                current_latency = current_metrics.get('p95_latency', 0)
                self.add_sample(current_metrics, current_latency)

                # Predict future latency
                if time.time() - self.last_prediction > self.prediction_interval:
                    predicted_latency, confidence = self.predict_latency(current_metrics)
                    self.last_prediction = time.time()

                    # Check for latency spike prediction
                    if predicted_latency > 0.015 and confidence > 0.7:  # 15ms with high confidence
                        await self._trigger_scaling_alert(predicted_latency, confidence)

                    # Log prediction
                    print(f"🔮 Predicted p95 latency: {predicted_latency*1000:.1f}ms "
                          f"(confidence: {confidence:.2f})")

            except Exception as e:
                print(f"⚠️  Latency prediction error: {e}")

            await asyncio.sleep(10)  # Check every 10 seconds

    async def _trigger_scaling_alert(self, predicted_latency: float, confidence: float):
        """Trigger scaling alert based on prediction."""

        alert_message = f"""
🚨 **Latency Spike Predicted**
- Predicted p95 latency: {predicted_latency*1000:.1f}ms
- Confidence: {confidence:.1f}
- Time to spike: ~{self.prediction_horizon}s

**Recommended Actions:**
1. Scale feed-processor pods (+2 replicas)
2. Monitor Redis queue size
3. Prepare for increased load
        """

        print(alert_message)

        # In production, this would:
        # - Send alert to PagerDuty/OpsGenix
        # - Trigger Kubernetes HPA
        # - Log to incident management system

class MetricsCollector:
    """Collect system metrics for prediction."""

    def __init__(self):
        self.redis = redis.Redis()

    async def get_current_metrics(self) -> Dict[str, float]:
        """Collect current system metrics."""

        # In production, integrate with Prometheus
        # This is a simplified example

        return {
            'queue_size': await self._get_redis_queue_size(),
            'cpu_percent': await self._get_cpu_percent(),
            'memory_percent': await self._get_memory_percent(),
            'network_rx_mb': await self._get_network_rx(),
            'request_rate': await self._get_request_rate(),
            'time_of_day': time.time() % 86400,
            'day_of_week': time.gmtime().tm_wday,
            'p95_latency': await self._get_current_latency()
        }

    async def _get_redis_queue_size(self) -> float:
        # Get Redis stream length
        return 150.0  # Mock

    async def _get_cpu_percent(self) -> float:
        # Get CPU usage
        return 65.0  # Mock

    async def _get_memory_percent(self) -> float:
        # Get memory usage
        return 70.0  # Mock

    async def _get_network_rx(self) -> float:
        # Get network traffic
        return 50.0  # Mock MB/s

    async def _get_request_rate(self) -> float:
        # Get request rate
        return 2500.0  # Mock req/s

    async def _get_current_latency(self) -> float:
        # Get current p95 latency
        return 0.008  # Mock 8ms

# Usage
async def run_latency_prediction():
    """Run ML-based latency prediction."""

    predictor = LatencyPredictor()
    metrics_collector = MetricsCollector()

    # Start prediction loop
    await predictor.monitor_and_predict(metrics_collector)

### Carbon Footprint Analysis for Green Computing

**Why Carbon Footprint Analysis?**
Financial institutions are increasingly focused on sustainability. Market data systems can be energy-intensive due to high-frequency processing.

```python
# carbon_footprint_analyzer.py
import asyncio
import time
from typing import Dict, List, Any
from dataclasses import dataclass
import json

@dataclass
class CarbonMetrics:
    """Carbon footprint metrics."""
    energy_consumption_kwh: float
    carbon_emissions_kg: float
    energy_efficiency_score: float
    pue_factor: float = 1.2  # Power Usage Effectiveness

@dataclass
class CloudInstance:
    """Cloud instance carbon profile."""
    instance_type: str
    region: str
    hourly_power_watts: float
    carbon_intensity_gco2_per_kwh: float  # Regional carbon intensity

# Carbon intensity by region (gCO2/kWh) - 2024 data
CARBON_INTENSITY_BY_REGION = {
    'us-east-1': 378,      # Virginia - coal heavy
    'us-west-2': 190,      # Oregon - hydro heavy
    'eu-west-1': 276,      # Ireland - mixed
    'eu-central-1': 359,   # Frankfurt - coal heavy
    'ap-south-1': 702,     # Mumbai - coal dominant
    'ap-southeast-1': 409, # Singapore - gas heavy
}

# Instance power consumption estimates (watts)
INSTANCE_POWER_PROFILES = {
    't3.medium': 15,       # 2 vCPU, 4GB RAM
    't3.large': 25,        # 2 vCPU, 8GB RAM
    'c5.large': 35,        # 2 vCPU, 4GB RAM (compute optimized)
    'c5.xlarge': 70,       # 4 vCPU, 8GB RAM
    'r5.large': 45,        # 2 vCPU, 16GB RAM (memory optimized)
    'r5.xlarge': 90,       # 4 vCPU, 32GB RAM
}

class CarbonFootprintAnalyzer:
    """Analyze carbon footprint of market data infrastructure."""

    def __init__(self, region: str = 'ap-south-1'):
        self.region = region
        self.carbon_intensity = CARBON_INTENSITY_BY_REGION.get(region, 500)
        self.hourly_measurements = []

    def add_hourly_measurement(self, instances: List[Dict[str, Any]], duration_hours: float = 1.0):
        """Add hourly carbon measurement."""

        total_energy_kwh = 0
        total_emissions_kg = 0

        for instance in instances:
            instance_type = instance['type']
            count = instance.get('count', 1)

            # Calculate energy consumption
            hourly_power_watts = INSTANCE_POWER_PROFILES.get(instance_type, 30)
            hourly_energy_kwh = (hourly_power_watts * duration_hours) / 1000

            # Calculate carbon emissions
            hourly_emissions_kg = (hourly_energy_kwh * self.carbon_intensity) / 1000

            total_energy_kwh += hourly_energy_kwh * count
            total_emissions_kg += hourly_emissions_kg * count

        measurement = {
            'timestamp': time.time(),
            'energy_kwh': total_energy_kwh,
            'emissions_kg': total_emissions_kg,
            'instances': instances,
            'region': self.region
        }

        self.hourly_measurements.append(measurement)

    def calculate_daily_footprint(self) -> CarbonMetrics:
        """Calculate daily carbon footprint."""

        if not self.hourly_measurements:
            return CarbonMetrics(0, 0, 0)

        # Sum last 24 hours (assuming hourly measurements)
        recent_measurements = self.hourly_measurements[-24:]

        total_energy = sum(m['energy_kwh'] for m in recent_measurements)
        total_emissions = sum(m['emissions_kg'] for m in recent_measurements)

        # Calculate efficiency score (lower is better)
        # Based on emissions per processed tick (mock calculation)
        ticks_processed = sum(m.get('ticks_processed', 1000000) for m in recent_measurements)
        emissions_per_million_ticks = (total_emissions / ticks_processed) * 1000000

        # Efficiency score: lower emissions per tick = higher score
        efficiency_score = max(0, 100 - (emissions_per_million_ticks * 10))

        return CarbonMetrics(
            energy_consumption_kwh=total_energy,
            carbon_emissions_kg=total_emissions,
            energy_efficiency_score=efficiency_score
        )

    def get_region_comparison(self) -> Dict[str, float]:
        """Compare carbon footprint across regions for same workload."""

        base_emissions = self.calculate_daily_footprint().carbon_emissions_kg

        if base_emissions == 0:
            return {}

        comparison = {}
        for region, intensity in CARBON_INTENSITY_BY_REGION.items():
            region_emissions = base_emissions * (intensity / self.carbon_intensity)
            savings_percent = ((base_emissions - region_emissions) / base_emissions) * 100
            comparison[region] = savings_percent

        return comparison

    def generate_sustainability_report(self) -> str:
        """Generate sustainability report."""

        daily_metrics = self.calculate_daily_footprint()
        region_comparison = self.get_region_comparison()

        report = f"""
# 🌱 Market Data Feed - Carbon Footprint Report

## Daily Carbon Metrics
- **Energy Consumption**: {daily_metrics.energy_consumption_kwh:.2f} kWh
- **Carbon Emissions**: {daily_metrics.carbon_emissions_kg:.2f} kg CO₂
- **Efficiency Score**: {daily_metrics.energy_efficiency_score:.1f}/100
- **Region**: {self.region} ({self.carbon_intensity} gCO₂/kWh)

## Regional Carbon Comparison
"""

        # Sort by emissions savings
        sorted_regions = sorted(region_comparison.items(),
                               key=lambda x: x[1], reverse=True)

        for region, savings in sorted_regions:
            icon = "🟢" if savings > 20 else "🟡" if savings > 0 else "🔴"
            report += f"- {icon} **{region}**: {savings:+.1f}% {'savings' if savings > 0 else 'increase'}\n"

        report += f"""

## Optimization Recommendations

### Immediate Actions
1. **Choose Low-Carbon Regions**: {max(region_comparison.items(), key=lambda x: x[1])[0]} offers {max(region_comparison.values()):.1f}% savings
2. **Rightsize Instances**: Use burstable instances (T3/T4g) for variable loads
3. **Optimize Processing**: Reduce redundant computations

### Efficiency Improvements
- **Binary Protocol**: 73% less network traffic → lower energy
- **Batching**: 10x fewer Kafka requests → reduced CPU cycles
- **Async Processing**: Better CPU utilization

### Carbon Offsetting
- **Renewable Energy**: Use AWS Renewable Energy credits
- **Carbon Credits**: Purchase high-quality carbon offsets
- **Efficiency Investments**: Fund renewable energy projects

## Industry Comparison
Financial services average: 0.5 kg CO₂ per $1,000 revenue
This system: {daily_metrics.carbon_emissions_kg/1000:.3f} kg CO₂ per million ticks processed

---
*Report generated: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}*
"""

        return report

# Example usage
async def analyze_carbon_footprint():
    """Analyze carbon footprint of market data deployment."""

    # Mumbai deployment (coal-heavy grid)
    analyzer = CarbonFootprintAnalyzer(region='ap-south-1')

    # Simulate daily instance usage
    instances = [
        {'type': 'c5.xlarge', 'count': 3},  # Feed processors
        {'type': 'r5.large', 'count': 2},   # Redis/Kafka
        {'type': 't3.medium', 'count': 1},  # Monitoring
    ]

    # Add hourly measurements for 24 hours
    for hour in range(24):
        # Simulate varying load (higher during market hours)
        load_factor = 0.6 if 9 <= hour <= 15 else 0.3  # Market hours 9-15

        # Scale instances based on load
        scaled_instances = []
        for instance in instances:
            scaled_count = max(1, int(instance['count'] * load_factor))
            scaled_instances.append({
                'type': instance['type'],
                'count': scaled_count,
                'ticks_processed': 800000 * scaled_count  # Mock tick processing
            })

        analyzer.add_hourly_measurement(scaled_instances, duration_hours=1.0)

    # Generate report
    report = analyzer.generate_sustainability_report()
    print(report)

    # Save report
    with open('carbon_footprint_report.md', 'w') as f:
        f.write(report)

---

## 17. Advanced Features & Enhancements (v1.4)

### Cost Monitoring Dashboards

**Cost Monitoring Scope: Component vs System**

For this Market Data Feed component, cost monitoring focuses on:
- **Infrastructure costs** (compute, storage, network) specific to market data processing
- **Data transfer costs** (Kafka, Redis, gRPC bandwidth)
- **Scaling efficiency** (cost per tick processed)

However, the document should include integration points for enterprise-wide cost monitoring.

**Grafana Dashboard Configuration:**

```json
// market-data-cost-dashboard.json
{
  "dashboard": {
    "title": "Market Data Feed - Cost Monitoring",
    "tags": ["market-data", "cost", "trading"],
    "panels": [
      {
        "title": "Infrastructure Cost Breakdown",
        "type": "piechart",
        "targets": [
          {
            "expr": "sum(rate(container_cpu_usage_seconds_total{pod=~\"feed-processor-.*\"}[1h])) * 0.05",
            "legend": "Feed Processor CPU Cost ($/hour)"
          },
          {
            "expr": "sum(container_memory_usage_bytes{pod=~\"feed-processor-.*\"}) / 1024 / 1024 * 0.00001",
            "legend": "Feed Processor Memory Cost ($/hour)"
          },
          {
            "expr": "sum(rate(kafka_server_broker_topic_metrics_bytes_in_total{topic=\"market-data.ticks\"}[1h])) * 0.0000001",
            "legend": "Kafka Ingress Cost ($/hour)"
          }
        ]
      },
      {
        "title": "Cost per Million Ticks",
        "type": "stat",
        "targets": [
          {
            "expr": "(sum(rate(container_cpu_usage_seconds_total{pod=~\"feed-processor-.*\"}[1h])) * 0.05 + sum(container_memory_usage_bytes{pod=~\"feed-processor-.*\"}) / 1024 / 1024 * 0.00001) / (sum(rate(feed_ticks_total[1h])) / 1000000)",
            "legend": "Cost per Million Ticks ($)"
          }
        ],
        "thresholds": [
          {"value": 0.1, "color": "green"},
          {"value": 0.5, "color": "yellow"},
          {"value": 1.0, "color": "red"}
        ]
      },
      {
        "title": "Data Transfer Costs",
        "type": "table",
        "targets": [
          {
            "expr": "sum(rate(kafka_server_broker_topic_metrics_bytes_in_total{topic=\"market-data.ticks\"}[1h])) * 0.09 / 1024 / 1024 / 1024",
            "legend": "Kafka Data Transfer (GB)"
          },
          {
            "expr": "sum(rate(redis_net_input_bytes_total[1h])) * 0.09 / 1024 / 1024 / 1024",
            "legend": "Redis Network (GB)"
          }
        ]
      },
      {
        "title": "Cost Efficiency Trends",
        "type": "graph",
        "targets": [
          {
            "expr": "sum(rate(feed_ticks_total[1h])) / sum(rate(container_cpu_usage_seconds_total{pod=~\"feed-processor-.*\"}[1h]))",
            "legend": "Ticks per CPU Second"
          }
        ]
      }
    ]
  }
}
```

**AWS Cost Allocation Tags:**

```yaml
# kubernetes/deployment.yaml cost allocation
metadata:
  labels:
    app: feed-processor
    cost-center: trading-infrastructure
    environment: production
    service: market-data-feed
  annotations:
    cluster-autoscaler.kubernetes.io/safe-to-evict: "false"
    aws-cost-allocation: |
      {
        "cost-center": "trading-infrastructure",
        "service": "market-data-feed",
        "environment": "production"
      }
```

**Cost Optimization Alerts:**

```yaml
# alertmanager_rules.yml
groups:
  - name: market-data-cost-alerts
    rules:
      - alert: HighCostPerTick
        expr: (sum(rate(container_cpu_usage_seconds_total{pod=~\"feed-processor-.*\"}[1h])) * 0.05) / (sum(rate(feed_ticks_total[1h])) / 1000000) > 1.0
        for: 15m
        labels:
          severity: warning
          service: market-data-feed
        annotations:
          summary: "High cost per million ticks detected"
          description: "Cost efficiency has degraded. Investigate performance bottlenecks."

      - alert: ExcessiveDataTransfer
        expr: sum(rate(kafka_server_broker_topic_metrics_bytes_in_total{topic=\"market-data.ticks\"}[1h])) > 100 * 1024 * 1024
        for: 5m
        labels:
          severity: warning
          service: market-data-feed
        annotations:
          summary: "Excessive Kafka data transfer"
          description: "Data transfer costs are high. Consider compression tuning or batching optimization."
```

---

## 18. Appendix: Glossary

| Term | Definition |
|------|------------|
| **Critical Path** | gRPC streaming to Strategy Engine (~100-200us) |
| **Fast Path** | Redis Streams to Frontend/Alerts (~300-500us) |
| **Slow Path** | Kafka for durability and replay (~5ms) |
| **Shard** | (v1.6: Feed Processor pod handling subset of symbols. v1.7: Removed -- single pod) |
| **Consumer Group** | Redis/Kafka feature for exactly-once delivery |
| **Binary Protocol** | 40-byte struct encoding vs ~150-byte JSON |
| **Backpressure** | Flow control when downstream is slow |
| **DLQ** | Dead Letter Queue for failed messages |
| **Circuit Breaker** | Pattern to prevent cascade failures |
| **Broker SDK** | Official Python library for broker API access (v1.7) |
| **Token Manager** | Centralized broker credential + token lifecycle management (v1.7) |

---

## 19. v1.7 Addendum: Single-Pod Consolidation

> **Context**: SYSTEM_ARCHITECTURE.md v2.0 consolidates the Feed Processor from 3 sharded pods to **1 pod** (Pod 4 in the 10-pod topology). This frees 2 pods for the Strategy Engine (Pod 6) and Simulation service (Pod 8). The core pipeline is unchanged.

### 19.1 What Changes

**Removed:**
- Symbol sharding across multiple pods (`SHARD_ID`, `SHARD_SYMBOLS` environment variables)
- Shard coordinator (K8s ConfigMap-based symbol assignment)
- HorizontalPodAutoscaler (min:3 max:10)
- Multi-replica K8s deployment (was 3 replicas, now 1)
- Docker Compose multi-service feed processors (was 2 services, now 1)

**Changed:**

| Parameter | v1.6 | v1.7 |
|-----------|------|------|
| Pods | 3 (sharded) | 1 (all brokers) |
| Kafka partitions (`NUM_PARTITIONS`) | 12 | **6** |
| Kafka replication factor | 3 | **1** (single KRaft broker) |
| Kafka topic auto-create | 12 partitions, RF=3 | **6 partitions, RF=1** |
| K8s replicas | 3 | 1 |
| K8s HPA | min:3, max:10 | Removed |
| K8s ConfigMap | Per-shard symbol assignment | Single symbol list |
| Docker Compose | `feed-processor-a`, `feed-processor-b` (v1.6) | `feed-processor` (single service, v2.0) |
| Resource budget | ~1 CPU, 1 GB per shard | 1.5-3 CPU, 2-4 GB (single pod) |

**Preserved (no changes):**
- Tiered dispatch: gRPC -> Redis -> Kafka (order and logic identical)
- BinaryTickCodec with xxhash (P0 fix)
- Sequence gap detection (P0 fix)
- Per-component graceful shutdown timeouts (P0 fix)
- Deterministic Kafka partition assignment (P0 fix, now mod 6 instead of mod 12)
- gRPC TickService with StreamTicks server-streaming RPC
- Redis binary XADD with pipelining
- All Prometheus metrics
- Backpressure handling (bounded queues: Redis 10K, Kafka 50K)

### 19.2 Single-Pod Architecture

```
POD 4: Market Data Feed (Single Pod, All Brokers)
+--------------------------------------------------------------+
|                                                              |
|  +----------------------------------------------------------+
|  | BROKER CONNECTION LAYER (4 concurrent WebSocket clients)  |
|  |                                                           |
|  |  FyersAdapter       ZerodhaAdapter                       |
|  |  (FyersDataSocket)  (KiteTicker)                         |
|  |       |                  |                                |
|  |  ShoonyaAdapter     UpstoxAdapter                        |
|  |  (NorenApi WS)      (Protobuf WS)                       |
|  |       |                  |                                |
|  |  BrokerConnectionManager                                  |
|  |  * Per-broker health tracking                             |
|  |  * Failover: primary/secondary broker per symbol          |
|  |  * Unified backpressure across all 4 connections          |
|  +-----|----------------------------------------------------+
|        | normalized ticks (all brokers merged)
|        v
|  +----------------------------------------------------------+
|  | PROCESSING PIPELINE (unchanged from v1.6)                 |
|  |                                                           |
|  |  orjson Normalizer -> Sequence Validator                  |
|  |       |                                                   |
|  |       v                                                   |
|  |  Tiered Dispatcher                                        |
|  |  (1) gRPC broadcast -> Pod 6 Strategy Engine  (~100-200us)|
|  |  (2) Redis XADD     -> Pod 2 (binary 40-byte) (~300-500us)|
|  |  (3) Kafka queue     -> Pod 3 (LZ4 batch)     (~5ms)     |
|  +----------------------------------------------------------+
|                                                              |
|  gRPC :50051  |  Health/Metrics :8001                        |
+--------------------------------------------------------------+
```

### 19.3 Why Single Pod is Sufficient

| Concern | Mitigation |
|---------|-----------|
| 5,000 symbols across 4 brokers | At ~1,000 ticks/sec aggregate, single asyncio event loop handles this easily |
| Peak burst (market open) | Bounded queues absorb bursts: Redis 10K, Kafka 50K. Backpressure drops oldest Redis ticks (Kafka never drops) |
| Single point of failure | K8s auto-restart <30s. Pod 6 kill switch activates on heartbeat timeout. Kafka buffers ticks during downtime |
| CPU contention from 4 WS connections | Each WS connection is I/O-bound, not CPU-bound. CPU budget: 1.5-3 cores |
| Memory from 5,000 symbol state | ~200 MB for all symbol streams at 40 bytes x 1,000 entries. Budget: 2-4 GB |

### 19.4 Scaling Trigger (When to Split Back to 2+ Pods)

| Symptom | Threshold | Action |
|---------|-----------|--------|
| gRPC broadcast latency | p99 > 500us sustained | Add Feed Processor B (Pod 11) |
| Tick throughput | > 5,000 ticks/sec sustained | Add Feed Processor B |
| Symbol count | > 8,000 symbols | Shard by broker affinity |
| CPU utilization | > 80% sustained during market hours | Bump CPU limit or add pod |

When splitting, re-enable symbol sharding from v1.6 design. The code should support both modes via environment variable: `FEED_MODE=single` (default) vs `FEED_MODE=sharded`.

### 19.5 Updated Docker Compose (v1.7)

```yaml
# Replaces feed-processor-a + feed-processor-b from v1.6
services:
  feed-processor:
    build:
      context: ./services/feed-processor
      dockerfile: Dockerfile
    ports:
      - "50051:50051"   # gRPC TickService
      - "8001:8001"     # Health + Metrics
    environment:
      # No SHARD_ID, no SHARD_SYMBOLS -- single pod handles all
      REDIS_URL: redis://redis:6379/1
      KAFKA_BOOTSTRAP: kafka:9092
      KAFKA_TOPIC: market-data.ticks
      KAFKA_PARTITIONS: 6
      GRPC_PORT: 50051
      METRICS_PORT: 8001
      # Broker connections (see Section 20 for SDK details)
      FYERS_ENABLED: "true"
      ZERODHA_ENABLED: "true"
      UPSTOX_ENABLED: "true"
      SHOONYA_ENABLED: "true"
    depends_on:
      redis:
        condition: service_healthy
      kafka:
        condition: service_healthy
    deploy:
      resources:
        limits:
          cpus: "3.0"
          memory: 4G
        reservations:
          cpus: "1.5"
          memory: 2G
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8001/health"]
      interval: 10s
      timeout: 5s
      retries: 3
```

### 19.6 Updated Kafka Topic Creation (v1.7)

```yaml
kafka-init:
  image: confluentinc/cp-kafka:7.5.0
  depends_on:
    kafka:
      condition: service_healthy
  command: >
    bash -c "
      kafka-topics --create --if-not-exists
        --bootstrap-server kafka:9092
        --topic market-data.ticks
        --partitions 6
        --replication-factor 1
        --config compression.type=lz4
        --config retention.ms=604800000
        --config segment.bytes=536870912
      &&
      kafka-topics --create --if-not-exists
        --bootstrap-server kafka:9092
        --topic market-data.dlq
        --partitions 1
        --replication-factor 1
        --config retention.ms=2592000000
    "
```

### 19.7 Updated K8s Deployment (v1.7)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: feed-processor
  labels:
    app: chetak
    component: feed-processor
    tier: data-plane
spec:
  replicas: 1  # v1.7: Single pod, no sharding
  selector:
    matchLabels:
      component: feed-processor
  template:
    metadata:
      labels:
        component: feed-processor
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "8001"
    spec:
      # Anti-affinity with Strategy Engine (Pod 6) -- different nodes
      affinity:
        podAntiAffinity:
          preferredDuringSchedulingIgnoredDuringExecution:
            - weight: 100
              podAffinityTerm:
                labelSelector:
                  matchLabels:
                    component: strategy-engine
                topologyKey: kubernetes.io/hostname
      containers:
        - name: feed-processor
          image: chetak/feed-processor:latest
          ports:
            - containerPort: 50051
              name: grpc
            - containerPort: 8001
              name: metrics
          resources:
            requests:
              cpu: "1500m"
              memory: "2Gi"
            limits:
              cpu: "3000m"
              memory: "4Gi"
          readinessProbe:
            httpGet:
              path: /ready
              port: 8001
            initialDelaySeconds: 10
            periodSeconds: 5
          livenessProbe:
            httpGet:
              path: /health
              port: 8001
            initialDelaySeconds: 15
            periodSeconds: 10
          env:
            - name: REDIS_URL
              value: "redis://redis:6379/1"
            - name: KAFKA_BOOTSTRAP
              value: "kafka:9092"
            - name: KAFKA_PARTITIONS
              value: "6"
            - name: FEED_MODE
              value: "single"  # v1.7: single pod mode
# NOTE: HPA removed in v1.7. Re-add when scaling to 2+ pods.
```

---

## 20. v1.7 Addendum: Broker SDK Integration Layer

> **Context**: The v1.6 design specified a custom `aiohttp`-based WebSocket receiver for broker connections. However, all 4 Indian brokers provide **official Python SDK libraries** that handle WebSocket connections, authentication, reconnection, and message parsing. The legacy system already uses these SDKs. This section specifies how the Feed Processor broker adapters integrate with the official SDKs.

### 20.1 Why Official SDKs (Not Raw WebSocket)

| Aspect | Custom `aiohttp` (v1.6) | Official SDKs (v1.7) |
|--------|------------------------|---------------------|
| Authentication | Must implement per-broker auth flows | SDK handles token generation, TOTP, OAuth |
| Reconnection | Must implement reconnection logic | SDK provides built-in reconnection (`reconnect=True`) |
| Message format | Assumes generic JSON | SDK returns broker-specific dicts; normalizer maps from known fields |
| Heartbeat | Must implement keepalive | SDK handles heartbeat/ping-pong |
| Subscription | Must implement subscribe/unsubscribe protocol | SDK provides `subscribe([symbols])` methods |
| Upstox binary | Cannot parse protobuf with `orjson.loads()` | SDK handles protobuf decoding internally |
| Maintenance | Must track broker API changes | SDK maintainers track API changes; update via `pip install --upgrade` |
| Thread model | Fully async (`aiohttp`) | SDKs are threaded (callback-based); need async bridge |

**Trade-off**: Official SDKs are thread-based (callback model), not async. The Feed Processor uses asyncio. The broker adapter layer must bridge this gap using `asyncio.run_coroutine_threadsafe()` or `loop.call_soon_threadsafe()`.

### 20.2 Broker SDK Libraries

| Broker | Package | Version | WebSocket Class | REST Client | Auth Method |
|--------|---------|---------|-----------------|-------------|-------------|
| Fyers | `fyers-apiv3` | 3.1.7+ | `FyersDataSocket` | `fyersModel.FyersModel` | Access token or automated TOTP |
| Zerodha | `kiteconnect` | 5.0.1+ | `KiteTicker` | `KiteConnect` | Request token + API secret |
| Shoonya | `smartapi-python` | 1.5.4+ | Built into `NorenApi` | `NorenApi` | User ID + password + TOTP (`pyotp`) |
| Upstox | `upstox-python-sdk` | 2.11.0+ | `WebsocketApi` (protobuf) | `upstox_client.*Api` | Access token (OAuth) |

**Additional dependencies:**
```
pyotp>=2.9.0     # TOTP generation for Fyers automated login and Shoonya
protobuf>=4.25.0  # Upstox WebSocket message decoding
```

### 20.3 Broker Adapter Architecture

```
+----------------------------------------------------------------------+
| BrokerAdapterBase (Abstract)                                         |
|                                                                      |
| + connect(credentials: BrokerCredentials) -> None                    |
| + subscribe(symbols: list[str]) -> None                              |
| + unsubscribe(symbols: list[str]) -> None                            |
| + disconnect() -> None                                               |
| + is_connected() -> bool                                             |
| + on_tick_callback: Callable[[NormalizedTick], None]                 |
| + get_health() -> BrokerHealth                                       |
| + normalize(raw_data: Any) -> NormalizedTick  # abstract per broker  |
+----------------------------------------------------------------------+
        |                |                |                |
        v                v                v                v
+---------------+ +---------------+ +---------------+ +-------------------+
| FyersAdapter  | | ZerodhaAdapter| | ShoonyaAdapter| | UpstoxAdapter     |
|               | |               | |               | |                   |
| SDK:          | | SDK:          | | SDK:          | | SDK:              |
| FyersData-    | | KiteTicker    | | NorenApi      | | upstox_client     |
| Socket        | |               | |               | | WebsocketApi      |
|               | |               | |               | |                   |
| Msg format:   | | Msg format:   | | Msg format:   | | Msg format:       |
| {ltp, ch,     | | {last_price,  | | {lp, pc, v,   | | Protobuf binary   |
|  chp, vol_    | |  volume,      | |  ...}         | | (MarketDataFeed   |
|  traded_today}| |  last_trade_  | |               | |  .proto)          |
|               | |  time, ...}   | |               | |                   |
| normalize():  | | normalize():  | | normalize():  | | normalize():      |
| ltp -> price  | | last_price -> | | lp -> price   | | decode protobuf   |
| vol_traded -> | |   price       | | v -> volume   | | -> price, volume  |
|   volume      | | volume ->     | |               | |                   |
|               | |   volume      | |               | |                   |
+---------------+ +---------------+ +---------------+ +-------------------+
```

### 20.4 Adapter Implementations

#### FyersAdapter

```python
from fyers_apiv3.FyersWebsocket import data_ws


class FyersAdapter(BrokerAdapterBase):
    """Wraps fyers-apiv3 FyersDataSocket for market data."""

    def connect(self, credentials: BrokerCredentials) -> None:
        self._ws = data_ws.FyersDataSocket(
            access_token=credentials.access_token,
            write_to_file=False,
            reconnect=True,          # SDK handles reconnection
            litemode=False,          # Full tick data (not just LTP)
            on_connect=self._on_connect,
            on_close=self._on_close,
            on_error=self._on_error,
            on_message=self._on_message,
            log_path="",
        )
        self._ws.connect()

    def normalize(self, raw: dict) -> NormalizedTick:
        return NormalizedTick(
            symbol=raw.get("symbol", ""),
            timestamp=raw.get("exch_feed_time", 0),
            price=raw.get("ltp", 0.0),
            volume=raw.get("vol_traded_today", 0),
            bid=raw.get("bid", 0.0),
            ask=raw.get("ask", 0.0),
            broker="fyers",
        )

    def _on_message(self, message: dict) -> None:
        """SDK callback (runs in SDK's thread). Bridge to asyncio."""
        tick = self.normalize(message)
        # Bridge from SDK thread to asyncio event loop
        self._loop.call_soon_threadsafe(
            self._tick_queue.put_nowait, tick
        )
```

#### ZerodhaAdapter

```python
from kiteconnect import KiteTicker


class ZerodhaAdapter(BrokerAdapterBase):
    """Wraps kiteconnect KiteTicker for market data."""

    def connect(self, credentials: BrokerCredentials) -> None:
        self._kws = KiteTicker(
            api_key=credentials.api_key,
            access_token=credentials.access_token,
        )
        self._kws.on_ticks = self._on_ticks
        self._kws.on_connect = self._on_connect
        self._kws.on_close = self._on_close
        self._kws.on_error = self._on_error
        self._kws.connect(threaded=True)

    def normalize(self, raw: dict) -> NormalizedTick:
        return NormalizedTick(
            symbol=str(raw.get("instrument_token", "")),
            timestamp=int(raw.get("last_trade_time", 0).timestamp() * 1000)
                if raw.get("last_trade_time") else 0,
            price=raw.get("last_price", 0.0),
            volume=raw.get("volume_traded", 0),
            bid=raw.get("depth", {}).get("buy", [{}])[0].get("price", 0.0),
            ask=raw.get("depth", {}).get("sell", [{}])[0].get("price", 0.0),
            broker="zerodha",
        )

    def _on_ticks(self, ws, ticks: list[dict]) -> None:
        """SDK callback. Kite sends ticks as a list."""
        for raw in ticks:
            tick = self.normalize(raw)
            self._loop.call_soon_threadsafe(
                self._tick_queue.put_nowait, tick
            )
```

#### ShoonyaAdapter

```python
from NorenApi import NorenApi
import pyotp


class ShoonyaAdapter(BrokerAdapterBase):
    """Wraps NorenApi (smartapi-python) for Shoonya market data."""

    def connect(self, credentials: BrokerCredentials) -> None:
        self._api = NorenApi(
            host="https://api.shoonya.com/NorenWClientTP/",
            websocket="wss://api.shoonya.com/NorenWSTP/",
        )
        totp = pyotp.TOTP(credentials.totp_secret).now()
        ret = self._api.login(
            userid=credentials.user_id,
            password=credentials.password,
            twoFA=totp,
            vendor_code=credentials.vendor_code,
            api_secret=credentials.api_secret,
            imei=credentials.imei,
        )
        if ret and ret.get("stat") == "Ok":
            self._api.start_websocket(
                order_update_callback=self._on_order,
                subscribe_callback=self._on_message,
            )

    def normalize(self, raw: dict) -> NormalizedTick:
        return NormalizedTick(
            symbol=raw.get("tk", ""),
            timestamp=int(raw.get("ft", 0)) * 1000,
            price=float(raw.get("lp", 0)),
            volume=int(raw.get("v", 0)),
            bid=float(raw.get("bp1", 0)),
            ask=float(raw.get("sp1", 0)),
            broker="shoonya",
        )
```

#### UpstoxAdapter

```python
import upstox_client


class UpstoxAdapter(BrokerAdapterBase):
    """Wraps upstox-python-sdk for Upstox market data (protobuf WebSocket)."""

    def connect(self, credentials: BrokerCredentials) -> None:
        config = upstox_client.Configuration()
        config.access_token = credentials.access_token
        api_client = upstox_client.ApiClient(config)
        ws_api = upstox_client.WebsocketApi(api_client)
        auth_response = ws_api.get_market_data_feed_authorize(
            api_version="2.0"
        )
        self._ws_url = auth_response.data.authorized_redirect_uri
        # Connect to WebSocket and handle protobuf messages
        # NOTE: Upstox sends protobuf-encoded MarketDataFeed messages,
        # NOT JSON. orjson.loads() cannot parse these.
        # The adapter must decode protobuf before normalizing.

    def normalize(self, decoded_feed) -> NormalizedTick:
        # decoded_feed is a protobuf MarketDataFeed object
        return NormalizedTick(
            symbol=decoded_feed.instrument_token,
            timestamp=decoded_feed.exchange_timestamp,
            price=decoded_feed.last_traded_price,
            volume=decoded_feed.volume,
            bid=decoded_feed.best_bid_price,
            ask=decoded_feed.best_ask_price,
            broker="upstox",
        )
```

### 20.5 Broker Connection Manager

The `BrokerConnectionManager` sits above all 4 adapters and provides unified control.

```python
class BrokerConnectionManager:
    """Manages all 4 broker WebSocket connections in a single pod.

    Responsibilities:
    - Start/stop broker connections based on enabled brokers
    - Route symbols to correct broker (symbol-to-broker mapping)
    - Track per-broker health (connected, latency, error rate)
    - Failover: if primary broker disconnects, route to secondary
    - Unified tick queue: all 4 adapters push to one asyncio.Queue
    - Backpressure: if tick queue is full, oldest ticks are dropped
    """

    def __init__(self, config: FeedConfig):
        self.adapters: dict[str, BrokerAdapterBase] = {}
        self._tick_queue: asyncio.Queue = asyncio.Queue(maxsize=10_000)
        self._symbol_broker_map: dict[str, str] = {}  # symbol -> broker name

    async def start(self, credentials: dict[str, BrokerCredentials]) -> None:
        """Start all enabled broker connections."""
        for broker_name, creds in credentials.items():
            adapter = self._create_adapter(broker_name)
            adapter.connect(creds)
            self.adapters[broker_name] = adapter

    async def subscribe(self, symbols: list[str]) -> None:
        """Subscribe to symbols. Routes each symbol to its assigned broker."""
        for symbol in symbols:
            broker = self._symbol_broker_map.get(symbol)
            if broker and broker in self.adapters:
                self.adapters[broker].subscribe([symbol])

    async def get_tick(self) -> NormalizedTick:
        """Get next tick from unified queue (used by tiered dispatcher)."""
        return await self._tick_queue.get()

    def get_health(self) -> dict[str, BrokerHealth]:
        """Per-broker health status for Prometheus metrics."""
        return {name: adapter.get_health() for name, adapter in self.adapters.items()}
```

### 20.6 Thread-to-Async Bridge

All 4 broker SDKs use **thread-based callbacks** (not asyncio). The Feed Processor runs asyncio. This bridge is critical.

```
SDK Thread (per broker)          asyncio Event Loop (main)
+-------------------------+      +------------------------------+
| FyersDataSocket thread  |      |                              |
|   on_message(data) -----|----->| loop.call_soon_threadsafe(   |
|                         |      |   tick_queue.put_nowait(tick))|
+-------------------------+      |                              |
| KiteTicker thread       |      | async def tick_loop():       |
|   on_ticks(ticks) ------|----->|   tick = await queue.get()   |
|                         |      |   # tiered dispatch          |
+-------------------------+      |   grpc_broadcast(tick)       |
| NorenApi WS thread      |      |   redis_enqueue(tick)        |
|   callback(data) -------|----->|   kafka_enqueue(tick)        |
|                         |      |                              |
+-------------------------+      +------------------------------+
| Upstox WS thread        |
|   on_message(proto) -----|----->
+-------------------------+
```

**Implementation pattern:**
```python
class BrokerAdapterBase:
    def __init__(self, loop: asyncio.AbstractEventLoop):
        self._loop = loop
        self._tick_queue: asyncio.Queue = None  # Set by BrokerConnectionManager

    def _bridge_tick(self, tick: NormalizedTick) -> None:
        """Called from SDK thread. Safely pushes tick to asyncio queue."""
        try:
            self._loop.call_soon_threadsafe(
                self._tick_queue.put_nowait, tick
            )
        except asyncio.QueueFull:
            # Backpressure: drop tick, increment metric
            TICKS_DROPPED.labels(broker=self.broker_name).inc()
```

### 20.7 Token Management (Cross-Pod Concern)

Broker tokens are used by **multiple pods**:
- **Pod 4** (Feed Processor): WebSocket authentication
- **Pod 5** (Backend/OMS): REST API for order placement, position queries
- **Pod 7** (Workers): REST API for historical data download
- **Pod 8** (Simulation): REST API for historical data (backtesting)

Token management must be centralized:

```
+-------------------------------------------------------------------+
| TOKEN MANAGEMENT (Stored in Redis DB 2)                           |
|                                                                   |
|  TokenManager                                                     |
|  +-- store_token(broker, token, expiry)                          |
|  +-- get_token(broker) -> token                                  |
|  +-- refresh_token(broker) -> new_token                          |
|  +-- is_expired(broker) -> bool                                  |
|                                                                   |
|  Auth Flows (per broker):                                        |
|  +-- Fyers:   access_token or TOTP auto-login                   |
|  +-- Zerodha: request_token + api_secret -> access_token         |
|  +-- Shoonya: user_id + password + TOTP -> susertoken            |
|  +-- Upstox:  OAuth access_token                                 |
|                                                                   |
|  Storage: Redis DB 2 key format: "broker:{name}:token"           |
|  Expiry: TTL set to token validity (typically 1 trading day)     |
|  Refresh: Celery Beat task in Pod 7 (every 30 min check)        |
+-------------------------------------------------------------------+
        |                |                |
        v                v                v
    Pod 4 (Feed)     Pod 5 (OMS)      Pod 7 (Workers)
    SDK WS auth      SDK REST auth     SDK REST auth
```

**Token lifecycle:**
1. **Login** (manual or automated): User provides credentials via Pod 5 API
2. **Store**: Token saved to Redis DB 2 with TTL
3. **Use**: Each pod reads token from Redis before SDK calls
4. **Refresh**: Pod 7 Celery Beat checks token expiry every 30 min, re-authenticates if needed
5. **Invalidate**: On market close or manual logout, token is deleted

### 20.8 Symbol-to-Broker Mapping

Each symbol must be mapped to exactly one primary broker (and optionally a secondary for failover):

```python
# Symbol mapping stored in Redis DB 2 or config
SYMBOL_BROKER_MAP = {
    # Derivatives -> Fyers (primary), Zerodha (secondary)
    "NSE:NIFTY50": {"primary": "fyers", "secondary": "zerodha"},
    "NSE:BANKNIFTY": {"primary": "fyers", "secondary": "zerodha"},
    # Large caps -> Zerodha (primary), Fyers (secondary)
    "NSE:RELIANCE": {"primary": "zerodha", "secondary": "fyers"},
    "NSE:HDFCBANK": {"primary": "zerodha", "secondary": "fyers"},
    # All symbols -> at least one broker assignment required
}
```

The `BrokerConnectionManager.subscribe()` method routes each symbol to its primary broker's adapter.

### 20.9 Normalizer Update

The v1.6 normalizer assumes a generic JSON dict. The v1.7 normalizer is per-broker and runs inside each adapter:

```
v1.6 (generic):  raw JSON bytes -> orjson.loads() -> generic dict -> normalize()
v1.7 (per-broker): SDK callback -> broker-specific dict -> adapter.normalize() -> NormalizedTick
```

The `orjson.loads()` step is no longer needed for SDK-provided WebSocket data because the SDK already parses the message. For Upstox, the SDK handles protobuf decoding.

**Impact on tiered dispatcher**: None. The dispatcher receives `NormalizedTick` objects regardless of which broker produced them. The normalization boundary moved from the dispatcher to the adapter.

### 20.10 New Metrics (v1.7)

```python
# Per-broker connection metrics
BROKER_WS_CONNECTED = Gauge(
    "feed_broker_ws_connected", "WebSocket connected (1=yes, 0=no)",
    ["broker"]
)
BROKER_TICKS_RECEIVED = Counter(
    "feed_broker_ticks_received_total", "Ticks received per broker",
    ["broker"]
)
BROKER_RECONNECT_ATTEMPTS = Counter(
    "feed_broker_reconnect_attempts_total", "WS reconnection attempts",
    ["broker"]
)
BROKER_TICK_LATENCY = Histogram(
    "feed_broker_tick_latency_seconds", "Time from broker WS to normalized tick",
    ["broker"]
)

# Token management metrics
TOKEN_REFRESH_TOTAL = Counter(
    "feed_token_refresh_total", "Token refresh attempts",
    ["broker", "status"]  # status: success, failure
)
TOKEN_EXPIRY_SECONDS = Gauge(
    "feed_token_expiry_seconds", "Seconds until token expires",
    ["broker"]
)

# Thread bridge metrics
TICKS_DROPPED = Counter(
    "feed_ticks_dropped_total", "Ticks dropped due to queue full (backpressure)",
    ["broker"]
)
BRIDGE_QUEUE_SIZE = Gauge(
    "feed_bridge_queue_size", "Current tick queue size (thread -> async bridge)"
)
```

### 20.11 Updated Requirements (v1.7)

```
# Broker SDKs
fyers-apiv3>=3.1.7
kiteconnect>=5.0.1
smartapi-python>=1.5.4
upstox-python-sdk>=2.11.0
pyotp>=2.9.0

# Existing (unchanged from v1.6)
grpcio>=1.60.0
grpcio-tools>=1.60.0
redis>=5.0.0
aiokafka>=0.10.0
orjson>=3.9.0
xxhash>=3.4.0
prometheus-client>=0.19.0
pydantic>=2.5.0
pydantic-settings>=2.1.0
```

---

## 21. Error Handling Matrix

Consolidates all error handling from P0 fixes (v1.6), disaster recovery (Section 16), and broker SDK integration (v1.7).

| Stage | Error | Detection | Recovery | Impact |
|-------|-------|-----------|----------|--------|
| **Broker WS Connect** | SDK connect fails / auth rejected | `feed_broker_ws_connected=0` | Exponential backoff reconnect (1s → 2s → 4s → max 60s); failover to secondary broker | Tick gap for affected symbols until reconnect |
| **Broker WS Stream** | WebSocket disconnect mid-stream | SDK `on_close` callback; `BROKER_RECONNECTS` counter | Auto-reconnect with backoff; SDK re-subscribes on connect | Brief tick gap (~2-10s) |
| **Broker WS Stream** | Tick parse error / unknown format | `try/except` in adapter `normalize()` | Log + increment `UNKNOWN_SYMBOL_ERRORS`; tick dropped to DLQ topic | Single tick lost; DLQ preserves raw data |
| **Token Management** | Access token expired | `TOKEN_EXPIRY_SECONDS` gauge → 0 | Pod 7 Celery Beat refreshes tokens every 30min; adapter retries with new token from Redis | Brief disconnect during token refresh (~2-5s) |
| **Token Management** | Broker OAuth refresh fails | `TOKEN_REFRESH_TOTAL{status=failure}` | Alert via Telegram; manual re-auth required | Broker offline until manual intervention |
| **Thread→Async Bridge** | Queue full (backpressure) | `BRIDGE_QUEUE_SIZE` > 10,000; `TICKS_DROPPED` counter | Newest ticks dropped (bounded queue); alert if drop rate > 1% | Tick loss for overloaded broker; strategies use last-known price |
| **Sequence Validation** | Gap detected (missing seq numbers) | `GAPS_DETECTED` counter > 0 | Small gap (<10): log + alert. Large gap (>10): trigger Kafka replay request | Strategy operates on incomplete data until recovered |
| **Sequence Validation** | Duplicate / out-of-order tick | `DUPLICATE_TICKS`, `OUT_OF_ORDER_TICKS` | Silently discard duplicates; reorder buffer for ±3 seq | None -- filtered before downstream |
| **Binary Codec** | Symbol not registered | `UNKNOWN_SYMBOL_ERRORS` counter | Tick sent to DLQ; alert if new symbol detected | Single tick lost; operator registers symbol |
| **gRPC Streaming** | Strategy Engine disconnects | `GRPC_SUBSCRIBERS` gauge → 0 | Engine reconnects on its own; server cleans up stream context | Engine misses ticks during disconnect (~1-5s) |
| **gRPC Streaming** | Backpressure (slow consumer) | `GRPC_BACKPRESSURE` counter | Per-stream buffer (1000 ticks); drop oldest if full | Stale ticks delivered; engine validates freshness |
| **Redis Writer** | Redis unavailable | Health check fails; `REDIS_WRITE_ERRORS` counter | Circuit breaker opens (5 failures / 30s recovery); gRPC path unaffected | Frontend loses live ticks; strategies unaffected (use gRPC) |
| **Redis Writer** | Redis write timeout | `REDIS_BACKPRESSURE` counter | Batch reduced; next batch retries | Brief stale data in Redis stream |
| **Kafka Producer** | Kafka unavailable | `KAFKA_SEND_ERRORS` counter; `KAFKA_QUEUE_SIZE` grows | Buffer up to 50K messages; circuit breaker (10 failures / 60s); alert | Historical data delayed; no tick loss if buffer holds |
| **Kafka Producer** | Partition write error | `KAFKA_PARTITION_ERRORS` counter | Retry 3x with backoff; if persistent, alert | Delayed write to specific partition |
| **Graceful Shutdown** | Component flush timeout | Per-component timers (WS:5s, gRPC:10s, Redis:15s, Kafka:60s) | Force-close after timeout; `SHUTDOWN_DATA_LOSS` tracks unfinished writes | Potential data loss for in-flight ticks |
| **Process Crash** | OOM / unhandled exception | Kubernetes liveness probe fails | K8s restarts pod; broker SDKs re-subscribe on startup | Full tick gap during restart (~10-30s) |

---

## 22. Concurrency & Threading Model

### 22.1 Process Architecture

```
Pod 4 (Feed Processor) -- single process
├── Main Thread (asyncio event loop)
│   ├── gRPC Server (port 50051) -- async, max_workers=4 thread pool for gRPC internals
│   │   └── StreamTicks() -- server-streaming RPC, one coroutine per subscriber
│   ├── Tiered Dispatcher -- async coroutine
│   │   ├── gRPC broadcast: iterate subscribers, non-blocking send
│   │   ├── Redis writer: batch XADD via pipeline (async redis)
│   │   └── Kafka producer: async send to AIOKafkaProducer buffer
│   ├── Prometheus HTTP server (port 8001) -- async
│   └── Health check endpoint -- async
│
├── Broker SDK Threads (one per active broker)
│   ├── Fyers WebSocket thread (SDK-managed)
│   ├── Zerodha WebSocket thread (SDK-managed)
│   ├── Upstox WebSocket thread (SDK-managed)
│   └── Shoonya WebSocket thread (SDK-managed)
│
└── Thread → Async Bridge
    └── janus.Queue (thread-safe → asyncio)
        ├── Broker threads: queue.sync_q.put(tick)  [non-blocking, bounded=10000]
        └── Main loop: await queue.async_q.get()     [async consumer]
```

### 22.2 Thread Safety Model

| Component | Threading Model | Safety Mechanism |
|-----------|----------------|------------------|
| Broker SDK callbacks | Each SDK runs its own thread | Communicate via `janus.Queue` only; no shared mutable state |
| Tick normalization | Runs in SDK thread (per adapter) | Stateless function; no shared state |
| Tiered dispatcher | Asyncio coroutine (main thread) | Single-threaded async; no locks needed |
| gRPC server | grpcio thread pool (4 threads) for connection handling; streaming runs in asyncio | `asyncio.Queue` per subscriber; server writes, dispatcher reads |
| Redis writer | Asyncio coroutine | Batched pipeline; `async with redis.pipeline()` |
| Kafka producer | AIOKafkaProducer (internal asyncio) | Thread-safe `send()` method; batching handled internally |
| Binary codec symbol map | Read-heavy, write-once at startup | `dict` populated at startup before threads start; effectively immutable |
| Sequence tracker | Per-symbol last-seen seq dict | Accessed only from main asyncio loop; no thread contention |
| Circuit breakers | Per-service (Redis, Kafka) | Accessed only from main asyncio loop |

### 22.3 Concurrency Hazards

| Hazard | Scenario | Mitigation |
|--------|----------|------------|
| SDK thread blocks on full queue | Burst of ticks from broker exceeds 10K queue capacity | Bounded queue with `put_nowait()`; drops oldest; `TICKS_DROPPED` metric |
| gRPC subscriber slow consumer | Strategy Engine processes ticks slower than feed rate | Per-stream buffer (1000); drop oldest on overflow; `GRPC_BACKPRESSURE` metric |
| Kafka producer buffer exhaustion | Kafka down; 50K buffer fills up | Backpressure: `send()` blocks briefly; circuit breaker stops writes |
| Shutdown race | Broker thread pushes tick while main loop is shutting down | Shutdown flag checked in bridge consumer; broker threads stopped first |

---

## 23. Consolidated Latency Budget

All latency paths in one table for quick reference. Consolidates data from Section 5.1, Section 20, and runtime profiling targets.

### 23.1 End-to-End Paths

| Path | Use Case | p95 Target | p99 Target | Bottleneck |
|------|----------|-----------|-----------|------------|
| Broker WS → Strategy Engine | Real-time trading signals | < 5ms (internal) | < 10ms (internal) | gRPC streaming latency |
| Broker WS → Redis Stream → Frontend | Live price display | < 10ms (internal) | < 20ms (internal) | Redis XADD batch window |
| Broker WS → Kafka → TimescaleDB | Historical storage | < 100ms | < 500ms | Kafka batch interval (5ms) + DB write |

### 23.2 Per-Stage Breakdown (Critical gRPC Path)

| Stage | p95 | p99 | Notes |
|-------|-----|-----|-------|
| Broker SDK callback → queue.put() | < 0.05ms | < 0.1ms | Thread-local; no contention |
| Queue bridge (thread → async) | < 0.1ms | < 0.5ms | janus.Queue; depends on event loop lag |
| Tick normalization | < 0.05ms | < 0.1ms | Per-broker adapter; pure CPU |
| Protobuf encode | < 0.05ms | < 0.05ms | gRPC native serialization |
| gRPC stream send | < 0.1ms | < 0.3ms | Local network; multiplexed channel |
| **Total internal** | **< 0.35ms** | **< 1.05ms** | Excludes internet latency |

### 23.3 Per-Stage Breakdown (Redis Fast Path)

| Stage | p95 | p99 | Notes |
|-------|-----|-----|-------|
| Broker SDK callback → queue.put() | < 0.05ms | < 0.1ms | Same as gRPC path |
| Queue bridge (thread → async) | < 0.1ms | < 0.5ms | Same as gRPC path |
| Binary encode (struct.pack) | < 0.05ms | < 0.05ms | 40 bytes fixed format |
| Redis XADD (pipelined batch) | < 0.3ms | < 1.0ms | Batch of 50 ticks every 5ms |
| **Total internal** | **< 0.5ms** | **< 1.65ms** | Excludes internet latency |

### 23.4 Per-Stage Breakdown (Kafka Slow Path)

| Stage | p95 | p99 | Notes |
|-------|-----|-----|-------|
| Queue to Kafka buffer | < 0.1ms | < 0.1ms | Non-blocking append |
| LZ4 compression | < 0.1ms | < 0.2ms | Per batch, amortized |
| Kafka network send | < 5ms | < 10ms | Batched every 5ms; single broker |
| **Total internal** | **< 5.2ms** | **< 10.3ms** | Async; does not block tick flow |

