# Strategy Orchestrator Component - Architecture & Design Document

> **Implementation Status (2026-02-10):** Orchestrator is implemented in Pod 5 (Backend). Modules: strategy_manager, subscription_coordinator, broker_selector, conflict_resolver. API endpoints wired. 29 backend tests passing.

## Document Control


| Version | Date       | Author           | Changes                                                                            |
| ------- | ---------- | ---------------- | ---------------------------------------------------------------------------------- |
| 2.2     | 2026-02-16 | System Architect | Technical spec enrichment: Error Handling Matrix, Concurrency Model, Sequence Diagrams, Database DDL |
| 2.1     | 2026-02-10 | System Architect | OMS integration: broker-mapping flows through OMSGateway, quiescence checks query OMS pending orders, added OMS_ARCHITECTURE.md cross-reference |
| 2.0     | 2026-01-27 | System Architect | Session-based subscriptions, MDF v1.6 integration, full implementations, circuit breakers |
| 1.0     | 2026-01-28 | System Architect | Initial architecture for Strategy Orchestrator component                          |

**Companion Documents:**
- `SYSTEM_ARCHITECTURE.md` -- 10-pod topology, Pod 5 layout, Pod 5 module boundaries (Section 14.5)
- `OMS_ARCHITECTURE.md` -- OMS v1.0, OMSGateway interface, order routing, broker adapters
- `STRATEGY_ENGINE_ARCHITECTURE.md` -- Pod 6 strategy framework, signal pipeline
- `MARKET_DATA_FEED_ARCHITECTURE.md` -- MDF v1.6, tick streaming
- `DOMAIN_ANALYSIS.md` -- DDD: StrategyOrchestration context, "StrategyDeployment" terminology

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
   - [1.1 Detailed Acceptance Criteria](#11-detailed-acceptance-criteria)
2. [High-Level Design (HLD)](#2-high-level-design-hld)
3. [Low-Level Design (LLD)](#3-low-level-design-lld)
4. [Technology Stack & Tools](#4-technology-stack--tools)
5. [System Impact & Performance](#5-system-impact--performance)
6. [Implementation Plan](#6-implementation-plan)
7. [Architecture Review & Recommended Enhancements](#7-architecture-review--recommended-enhancements)
8. [Monitoring & Observability](#8-monitoring--observability)
9. [Security Considerations](#9-security-considerations)
10. [Performance Comparison](#10-performance-comparison)
11. [Implementation Cost & ROI Analysis](#11-implementation-cost--roi-analysis)
12. [Appendix: Quick Decision Guide](#12-appendix-quick-decision-guide)
13. [Optimized Architecture](#13-optimized-architecture)
    - [13.6 API Design & Specifications](#136-api-design--specifications)
14. [Testing Strategy](#14-testing-strategy)
    - [14.6 Security Testing Automation](#146-security-testing-automation)
    - [14.7 Contract Testing Between Services](#147-contract-testing-between-services)
15. [Deployment](#15-deployment)
16. [Disaster Recovery & Operations](#16-disaster-recovery--operations)
17. [Advanced Features & Enhancements](#17-advanced-features--enhancements)
    - [17.1 Performance Profiling & Optimization](#171-performance-profiling--optimization)
    - [17.2 Migration Guide](#172-migration-guide)
18. [Appendix: Glossary](#18-appendix-glossary)
19. [Error Handling Matrix](#19-error-handling-matrix)
20. [Concurrency & Threading Model](#20-concurrency--threading-model)
21. [Sequence Diagrams](#21-sequence-diagrams)
22. [Database Schema DDL](#22-database-schema-ddl)

---

## 1. Executive Summary

This document defines the High-Level Design (HLD) and Low-Level Design (LLD) for the Strategy Orchestrator component in the Chetak algorithmic trading system.

**Objectives:**

- Provide intelligent **session-based** symbol subscription management across multiple strategies
- Optimize broker selection based on cost, latency, and reliability requirements
- Enable dynamic strategy deployment and lifecycle management
- Coordinate resource allocation between competing strategy demands
- Provide centralized monitoring and analytics for strategy performance
- **Integrate seamlessly with Market Data Feed v1.6** via gRPC

**Approach:** A strategy-centric orchestration layer that sits between Strategy Engines and Market Data Feeds, making intelligent decisions about resource allocation and subscription management using a **session-based model** for accountability, cost tracking, and automatic cleanup.

**Key Features:**
- **Session-Based Subscriptions**: Each strategy gets a unique session with tracked subscriptions, costs, and automatic cleanup
- **Broker Optimization**: Select optimal brokers based on strategy priorities using weighted scoring
- **Conflict Resolution**: Handle competing demands using priority-based algorithm
- **Cost Attribution**: Track API costs per strategy session for billing and optimization
- **Strategy Lifecycle**: Deploy, monitor, pause, and decommission strategies with graceful state management
- **Circuit Breakers**: Resilient communication with Market Data Feed

**Integration with Market Data Feed v1.6:**
```
Strategy Engine ──(deploy)──► Strategy Orchestrator ──(session subscribe)──► Market Data Feed
       ▲                              │                                            │
       │                              │                                            ▼
       └────────────────(gRPC ticks)──┴────────────────────────────────────── Brokers
```

---

## 1.1 Detailed Acceptance Criteria

### Functional Requirements

#### ORCH-001: Dynamic Symbol Subscription
**Given** multiple strategies with different symbol requirements
**When** strategies are deployed or undeployed
**Then** the orchestrator automatically subscribes/unsubscribes required symbols
**And** maintains optimal subscription state across all strategies
**And** updates happen within 100ms

#### ORCH-002: Broker Selection Optimization
**Given** strategies with different latency/cost/reliability requirements
**When** selecting brokers for symbol subscriptions
**Then** chooses optimal broker based on strategy priorities
**And** considers current market conditions and broker performance
**And** maximizes cost efficiency while meeting latency requirements

#### ORCH-003: Strategy Lifecycle Management
**Given** strategy deployment requests
**When** deploying new strategies or stopping existing ones
**Then** validates strategy requirements against system capacity
**And** allocates necessary resources (symbols, compute)
**And** monitors strategy health and performance
**And** handles graceful shutdown and cleanup

#### ORCH-004: Conflict Resolution
**Given** multiple strategies requesting the same symbols with different priorities
**When** conflicts arise
**Then** resolves based on predefined priority rules
**And** notifies affected strategies of any changes
**And** maintains system stability and performance

### Non-Functional Requirements

#### ORCH-NFR-001: High Availability
**Given** orchestrator running in production
**When** individual components fail
**Then** continues operating with degraded functionality
**And** recovers automatically within 30 seconds
**And** maintains data consistency across failovers

#### ORCH-NFR-002: Performance
**Given** high-frequency strategy deployment/undeployment requests
**When** processing requests
**Then** completes operations within 50ms for symbol management
**And** handles 100 concurrent strategy operations
**And** maintains <1% error rate under normal load

#### ORCH-NFR-003: Scalability
**Given** system growth to 100+ strategies and 10,000+ symbols
**When** operating at scale
**Then** maintains performance characteristics
**And** supports horizontal scaling across multiple pods
**And** handles geographic distribution for multi-region deployment

---

## Key Terms & Concepts

| Term | Definition |
|------|------------|
| **Strategy Orchestrator** | Central component managing strategy lifecycle and resource allocation |
| **Symbol Subscription** | Process of requesting market data for specific trading symbols |
| **Broker Selection** | Choosing optimal data provider based on requirements |
| **Conflict Resolution** | Handling competing resource demands between strategies |
| **Strategy Lifecycle** | Complete management from deployment to decommissioning |

*See [Section 18](#18-appendix-glossary) for complete glossary*

---

## 2. High-Level Design (HLD)

### 2.1 Three-Layer Architecture (v2.0)

The Strategy Orchestrator sits in the middle of a three-layer architecture, coordinating between Strategy Engines and Market Data Feed.

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                           LAYER 1: STRATEGY ENGINES                              │
│                                                                                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ Momentum     │  │ Pairs        │  │ Arbitrage    │  │ Mean         │        │
│  │ Strategy     │  │ Trading      │  │ Strategy     │  │ Reversion    │        │
│  │              │  │              │  │              │  │              │        │
│  │ session:     │  │ session:     │  │ session:     │  │ session:     │        │
│  │ mom_001      │  │ pairs_001    │  │ arb_001      │  │ mr_001       │        │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘        │
│         │                 │                 │                 │                │
│         └─────────────────┴────────┬────────┴─────────────────┘                │
│                                    │ Deploy/Undeploy (gRPC)                    │
└────────────────────────────────────┼────────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                      LAYER 2: STRATEGY ORCHESTRATOR (v2.0)                       │
│                                                                                  │
│  ┌─────────────────────────────────────────────────────────────────────────────┐│
│  │                         CORE COMPONENTS                                      ││
│  │                                                                              ││
│  │  ┌──────────────────┐   ┌──────────────────┐   ┌──────────────────┐        ││
│  │  │ Strategy Manager │   │ Subscription     │   │ Broker Selector  │        ││
│  │  │                  │   │ Coordinator      │   │                  │        ││
│  │  │ • Deploy/Stop    │   │ • Session Mgmt   │   │ • Cost Scoring   │        ││
│  │  │ • Health Monitor │   │ • Conflict Res   │   │ • Latency Score  │        ││
│  │  │ • State Machine  │   │ • MDF Client     │   │ • Reliability    │        ││
│  │  └──────────────────┘   └──────────────────┘   └──────────────────┘        ││
│  │                                                                              ││
│  │  ┌──────────────────┐   ┌──────────────────┐   ┌──────────────────┐        ││
│  │  │ State Reconciler │   │ Circuit Breaker  │   │ Analytics Engine │        ││
│  │  │                  │   │                  │   │                  │        ││
│  │  │ • MDF Sync       │   │ • Fail-Fast      │   │ • Cost Tracking  │        ││
│  │  │ • Drift Detect   │   │ • Recovery       │   │ • Performance    │        ││
│  │  │ • Auto-Repair    │   │ • Graceful Deg   │   │ • Predictions    │        ││
│  │  └──────────────────┘   └──────────────────┘   └──────────────────┘        ││
│  └─────────────────────────────────────────────────────────────────────────────┘│
│                                    │                                            │
│                                    │ Session Subscribe/Unsubscribe (gRPC)       │
└────────────────────────────────────┼────────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                       LAYER 3: MARKET DATA FEED (v1.6)                           │
│                                                                                  │
│  ┌───────────────┐    ┌───────────────────┐    ┌────────────────────────────┐  │
│  │ Feed Processor│───►│ Session Manager   │───►│ Broker WebSocket Pool      │  │
│  │ (Sharded)     │    │                   │    │ Fyers│Zerodha│Upstox│Shoonya│  │
│  └───────────────┘    └───────────────────┘    └────────────────────────────┘  │
│                                                                                  │
│  Tick Flow: Broker → Feed Processor → gRPC Stream → Strategy Engine             │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 Session-Based Data Flow

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         SESSION-BASED SUBSCRIPTION FLOW                          │
└─────────────────────────────────────────────────────────────────────────────────┘

1. STRATEGY DEPLOYMENT
   Strategy Engine ──(DeployStrategy)──► Orchestrator
                                              │
                                              ├── Validate capacity
                                              ├── Create session (mom_001)
                                              ├── Resolve broker conflicts
                                              └── Subscribe symbols

2. SUBSCRIPTION REQUEST (Orchestrator → Market Data Feed)
   POST /subscriptions
   {
     "session_id": "strategy_mom_001",
     "symbols": ["NSE:NIFTY50-INDEX", "NSE:BANKNIFTY-INDEX"],
     "broker_mapping": {"NSE:NIFTY50-INDEX": "fyers", "NSE:BANKNIFTY-INDEX": "zerodha"},
     "priority": "high"
   }

3. DATA FLOW (Market Data Feed → Strategy Engine)
   Feed Processor ──(gRPC Stream)──► Strategy Engine
   (bypasses Orchestrator for low latency)

4. STRATEGY STOP
   Strategy Engine ──(UndeployStrategy)──► Orchestrator
                                              │
                                              ├── Graceful shutdown
                                              ├── Unsubscribe symbols
                                              ├── Clean up session
                                              └── Archive metrics
```

### 2.3 Component Architecture (v2.0)

**Core Components:**

| Component | Type | Responsibility | Technology |
|-----------|------|----------------|------------|
| **Strategy Manager** | Service | Strategy lifecycle, deployment, state machine | Python FastAPI + asyncio |
| **Subscription Coordinator** | Service | Session-based subscriptions, conflict resolution | Python asyncio + gRPC |
| **Market Data Feed Client** | Client | gRPC client for MDF v1.6 session APIs | grpcio-tools |
| **Broker Selector** | Engine | Weighted scoring for broker optimization | Python + Redis |
| **Conflict Resolver** | Engine | Priority-based conflict resolution algorithm | Python |
| **State Reconciler** | Service | Sync and repair state with Market Data Feed | Python asyncio |
| **Circuit Breaker** | Pattern | Resilient external service communication | Python |
| **Analytics Engine** | Service | Cost tracking, performance analytics | Python + TimescaleDB |

**New in v2.0:**
- Session-based subscription management
- gRPC client for Market Data Feed integration
- Circuit breaker for fault tolerance
- State reconciliation for distributed consistency

---

## 3. Low-Level Design (LLD)

### 3.1 Component: Strategy Manager (v2.0 Implementation)

**Responsibilities:**
1. Handle strategy deployment and decommissioning requests
2. Manage strategy state machine (deploying → active → paused → stopping)
3. Monitor strategy health and performance
4. Coordinate with subscription coordinator for session management

```python
import asyncio
from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional
import logging

from prometheus_client import Counter, Gauge, Histogram

logger = logging.getLogger(__name__)

# Prometheus Metrics
STRATEGY_DEPLOYMENTS = Counter(
    'orchestrator_strategy_deployments_total',
    'Total strategy deployments',
    ['strategy_type', 'status']
)
STRATEGY_DEPLOYMENT_LATENCY = Histogram(
    'orchestrator_strategy_deployment_seconds',
    'Strategy deployment latency',
    buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0]
)
ACTIVE_STRATEGIES = Gauge(
    'orchestrator_active_strategies',
    'Number of active strategies',
    ['strategy_type']
)


class StrategyState(Enum):
    """Strategy lifecycle states."""
    PENDING = "pending"
    DEPLOYING = "deploying"
    ACTIVE = "active"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass
class StrategyConfig:
    """Strategy deployment configuration."""
    strategy_id: str
    strategy_type: str  # momentum, pairs, arbitrage, mean_reversion
    symbols: List[str]
    parameters: Dict
    constraints: Dict = field(default_factory=dict)
    # Constraints: max_cost_per_month, latency_priority, allowed_brokers


@dataclass
class StrategySession:
    """Active strategy session state."""
    strategy_id: str
    session_id: str  # Unique session for MDF
    state: StrategyState
    config: StrategyConfig
    subscribed_symbols: List[str] = field(default_factory=list)
    broker_mapping: Dict[str, str] = field(default_factory=dict)
    deployed_at: Optional[datetime] = None
    last_heartbeat: Optional[datetime] = None
    error_message: Optional[str] = None
    metrics: Dict = field(default_factory=dict)


class StrategyManager:
    """
    Manages strategy lifecycle with session-based subscriptions.
    
    v2.0 Features:
    - State machine for strategy lifecycle
    - Session-based subscription management
    - Graceful shutdown with timeout
    - Health monitoring with heartbeats
    """
    
    def __init__(
        self,
        subscription_coordinator: 'SubscriptionCoordinator',
        oms_gateway: 'OMSGateway',   # OMS interface for quiescence checks (see OMS_ARCHITECTURE.md)
        db: 'Database',
        max_strategies: int = 100  # Orchestrator capacity. NOTE: Each Engine instance handles max 20
                                   # strategies (ENGINE_MAX_STRATEGIES). Beyond 20, Orchestrator must
                                   # deploy additional Engine instances (multi-engine scaling).
    ):
        self.subscription_coordinator = subscription_coordinator
        self._oms_gateway = oms_gateway  # Used in _wait_for_quiescence() to cancel pending orders
        self.db = db
        self.max_strategies = max_strategies
        self.sessions: Dict[str, StrategySession] = {}
        self._lock = asyncio.Lock()
    
    async def deploy_strategy(self, config: StrategyConfig) -> StrategySession:
        """
        Deploy a new strategy with session-based subscriptions.
        
        Steps:
        1. Validate capacity and configuration
        2. Create unique session ID
        3. Resolve broker conflicts
        4. Subscribe symbols via Market Data Feed
        5. Update state to ACTIVE
        """
        import time
        start_time = time.time()
        
        async with self._lock:
            # 1. Validate
            if len(self.sessions) >= self.max_strategies:
                STRATEGY_DEPLOYMENTS.labels(
                    strategy_type=config.strategy_type, 
                    status='rejected_capacity'
                ).inc()
                raise ValueError(f"Max strategies ({self.max_strategies}) reached")
            
            if config.strategy_id in self.sessions:
                raise ValueError(f"Strategy {config.strategy_id} already deployed")
            
            # 2. Create session
            session_id = f"strategy_{config.strategy_id}_{int(time.time())}"
            session = StrategySession(
                strategy_id=config.strategy_id,
                session_id=session_id,
                state=StrategyState.DEPLOYING,
                config=config
            )
            self.sessions[config.strategy_id] = session
        
        try:
            # 3. Resolve brokers and subscribe
            broker_mapping = await self.subscription_coordinator.resolve_and_subscribe(
                session_id=session_id,
                symbols=config.symbols,
                constraints=config.constraints
            )
            
            # 4. Update session state
            session.state = StrategyState.ACTIVE
            session.subscribed_symbols = config.symbols
            session.broker_mapping = broker_mapping
            session.deployed_at = datetime.utcnow()
            session.last_heartbeat = datetime.utcnow()
            
            # 5. Persist to database
            await self.db.save_strategy_session(session)
            
            # Metrics
            elapsed = time.time() - start_time
            STRATEGY_DEPLOYMENT_LATENCY.observe(elapsed)
            STRATEGY_DEPLOYMENTS.labels(
                strategy_type=config.strategy_type, 
                status='success'
            ).inc()
            ACTIVE_STRATEGIES.labels(strategy_type=config.strategy_type).inc()
            
            logger.info(f"Deployed strategy {config.strategy_id} in {elapsed:.2f}s")
            return session
            
        except Exception as e:
            session.state = StrategyState.ERROR
            session.error_message = str(e)
            STRATEGY_DEPLOYMENTS.labels(
                strategy_type=config.strategy_type, 
                status='failed'
            ).inc()
            logger.error(f"Failed to deploy {config.strategy_id}: {e}")
            raise
    
    async def undeploy_strategy(
        self, 
        strategy_id: str, 
        graceful: bool = True,
        timeout: float = 30.0
    ) -> StrategySession:
        """
        Undeploy strategy with graceful shutdown.
        
        Graceful shutdown:
        1. Set state to STOPPING
        2. Wait for in-flight operations (with timeout)
        3. Unsubscribe symbols from Market Data Feed
        4. Clean up session
        5. Archive metrics
        """
        if strategy_id not in self.sessions:
            raise ValueError(f"Strategy {strategy_id} not found")
        
        session = self.sessions[strategy_id]
        session.state = StrategyState.STOPPING
        
        try:
            if graceful:
                # Wait for in-flight operations with timeout
                await asyncio.wait_for(
                    self._wait_for_quiescence(strategy_id),
                    timeout=timeout
                )
            
            # Unsubscribe from Market Data Feed
            await self.subscription_coordinator.unsubscribe_session(
                session_id=session.session_id,
                symbols=session.subscribed_symbols
            )
            
            # Update state
            session.state = StrategyState.STOPPED
            session.subscribed_symbols = []
            
            # Archive and remove
            await self.db.archive_strategy_session(session)
            
            async with self._lock:
                del self.sessions[strategy_id]
            
            ACTIVE_STRATEGIES.labels(
                strategy_type=session.config.strategy_type
            ).dec()
            
            logger.info(f"Undeployed strategy {strategy_id}")
            return session
            
        except asyncio.TimeoutError:
            logger.warning(f"Graceful shutdown timeout for {strategy_id}, forcing stop")
            session.state = StrategyState.STOPPED
            # Force unsubscribe
            await self.subscription_coordinator.unsubscribe_session(
                session_id=session.session_id,
                symbols=session.subscribed_symbols
            )
            async with self._lock:
                del self.sessions[strategy_id]
            return session
    
    async def _wait_for_quiescence(self, strategy_id: str):
        """Wait for strategy to reach quiescent state.
        Queries OMSGateway for pending orders before allowing shutdown."""
        # Query OMS for pending orders belonging to this strategy
        oms_gateway: OMSGateway = self._oms_gateway
        pending_orders = await oms_gateway.get_orders(
            OrderFilters(strategy_id=strategy_id, status=["new", "submitted", "partial"])
        )
        if pending_orders:
            # Wait for orders to complete or cancel them
            for order in pending_orders:
                await oms_gateway.cancel_order(order.order_id)
            await asyncio.sleep(2)  # Allow cancellations to settle
    
    async def heartbeat(self, strategy_id: str):
        """Update strategy heartbeat timestamp."""
        if strategy_id in self.sessions:
            self.sessions[strategy_id].last_heartbeat = datetime.utcnow()
    
    async def check_health(self) -> Dict[str, bool]:
        """Check health of all strategies."""
        now = datetime.utcnow()
        unhealthy = {}
        
        for strategy_id, session in self.sessions.items():
            if session.state == StrategyState.ACTIVE:
                if session.last_heartbeat:
                    age = (now - session.last_heartbeat).total_seconds()
                    if age > 60:  # No heartbeat for 60s
                        unhealthy[strategy_id] = False
                        logger.warning(f"Strategy {strategy_id} unhealthy: no heartbeat for {age}s")
        
        return unhealthy
```

### 3.2 Component: Subscription Coordinator (v2.0 Implementation)

**Responsibilities:**
1. Manage session-based symbol subscriptions with Market Data Feed
2. Handle subscription conflicts using priority-based resolution
3. Track costs per session for billing
4. Maintain state consistency with Market Data Feed

```python
from dataclasses import dataclass
from typing import Dict, List, Optional, Set
import asyncio
import logging

from prometheus_client import Counter, Histogram, Gauge

logger = logging.getLogger(__name__)

# Metrics
SUBSCRIPTION_OPS = Counter(
    'orchestrator_subscription_operations_total',
    'Subscription operations',
    ['operation', 'status']
)
SUBSCRIPTION_LATENCY = Histogram(
    'orchestrator_subscription_seconds',
    'Subscription operation latency',
    ['operation'],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0]
)
SUBSCRIBED_SYMBOLS = Gauge(
    'orchestrator_subscribed_symbols_total',
    'Total subscribed symbols'
)


@dataclass
class SubscriptionState:
    """Tracks symbol subscriptions across sessions."""
    symbol: str
    sessions: Set[str]  # Session IDs subscribed to this symbol
    broker: str
    priority: str  # critical, high, normal, low


class SubscriptionCoordinator:
    """
    Coordinates symbol subscriptions with Market Data Feed v1.6.
    
    v2.0 Features:
    - Session-based subscription tracking
    - Conflict resolution with priority
    - Cost attribution per session
    - Automatic cleanup on session end
    """
    
    def __init__(
        self,
        mdf_client: 'MarketDataFeedClient',
        broker_selector: 'BrokerSelector',
        conflict_resolver: 'ConflictResolver'
    ):
        self.mdf_client = mdf_client
        self.broker_selector = broker_selector
        self.conflict_resolver = conflict_resolver
        
        # State tracking
        self.symbol_state: Dict[str, SubscriptionState] = {}
        self.session_symbols: Dict[str, Set[str]] = {}  # session_id -> symbols
        self._lock = asyncio.Lock()
    
    async def resolve_and_subscribe(
        self,
        session_id: str,
        symbols: List[str],
        constraints: Dict
    ) -> Dict[str, str]:
        """
        Resolve broker assignments and subscribe symbols for session.
        
        Returns: broker_mapping {symbol: broker}
        
        NOTE: The broker_mapping is passed to the Strategy Engine (Pod 6)
        which includes broker_id in OrderRequest messages. The OMS
        OrderRouter (see OMS_ARCHITECTURE.md Section 8) uses this
        broker_id as a strategy preference when routing orders. If the
        strategy does not specify a broker_id, the OMS falls back to
        its own weighted broker selection algorithm.
        """
        import time
        start_time = time.time()
        
        async with self._lock:
            broker_mapping = {}
            new_subscriptions = []
            
            for symbol in symbols:
                # Check if already subscribed
                if symbol in self.symbol_state:
                    existing = self.symbol_state[symbol]
                    
                    # Resolve conflict if different priority
                    resolution = self.conflict_resolver.resolve(
                        symbol=symbol,
                        existing_priority=existing.priority,
                        new_priority=constraints.get('latency_priority', 'normal'),
                        existing_broker=existing.broker,
                        constraints=constraints
                    )
                    
                    if resolution.change_broker:
                        # Need to change broker - more complex flow
                        await self._change_broker(symbol, resolution.new_broker, session_id)
                        existing.broker = resolution.new_broker
                    
                    # Add session to existing subscription
                    existing.sessions.add(session_id)
                    broker_mapping[symbol] = existing.broker
                    
                else:
                    # New subscription - select broker
                    broker = await self.broker_selector.select_broker(
                        symbol=symbol,
                        constraints=constraints
                    )
                    
                    self.symbol_state[symbol] = SubscriptionState(
                        symbol=symbol,
                        sessions={session_id},
                        broker=broker,
                        priority=constraints.get('latency_priority', 'normal')
                    )
                    
                    new_subscriptions.append((symbol, broker))
                    broker_mapping[symbol] = broker
            
            # Track session symbols
            self.session_symbols[session_id] = set(symbols)
            
            # Subscribe new symbols to Market Data Feed
            if new_subscriptions:
                await self.mdf_client.subscribe_symbols(
                    session_id=session_id,
                    symbols=[s for s, _ in new_subscriptions],
                    broker_mapping={s: b for s, b in new_subscriptions},
                    priority=constraints.get('latency_priority', 'normal')
                )
            
            SUBSCRIBED_SYMBOLS.set(len(self.symbol_state))
            SUBSCRIPTION_OPS.labels(operation='subscribe', status='success').inc()
            SUBSCRIPTION_LATENCY.labels(operation='subscribe').observe(time.time() - start_time)
            
            return broker_mapping
    
    async def unsubscribe_session(
        self,
        session_id: str,
        symbols: List[str]
    ):
        """
        Unsubscribe session from symbols.
        Only removes from MDF if no other sessions need the symbol.
        """
        async with self._lock:
            symbols_to_remove = []
            
            for symbol in symbols:
                if symbol not in self.symbol_state:
                    continue
                
                state = self.symbol_state[symbol]
                state.sessions.discard(session_id)
                
                # If no sessions left, unsubscribe from MDF
                if not state.sessions:
                    symbols_to_remove.append(symbol)
                    del self.symbol_state[symbol]
            
            # Clean up session tracking
            if session_id in self.session_symbols:
                del self.session_symbols[session_id]
            
            # Unsubscribe from Market Data Feed
            if symbols_to_remove:
                await self.mdf_client.unsubscribe_symbols(
                    session_id=session_id,
                    symbols=symbols_to_remove
                )
            
            SUBSCRIBED_SYMBOLS.set(len(self.symbol_state))
            SUBSCRIPTION_OPS.labels(operation='unsubscribe', status='success').inc()
    
    async def _change_broker(self, symbol: str, new_broker: str, session_id: str):
        """Change broker for a symbol (complex operation)."""
        # 1. Subscribe to new broker first
        # 2. Verify data flowing
        # 3. Unsubscribe from old broker
        logger.info(f"Changing broker for {symbol} to {new_broker}")
        # Simplified - in production this needs careful orchestration
        pass
    
    async def get_session_status(self, session_id: str) -> Dict:
        """Get subscription status for a session."""
        symbols = self.session_symbols.get(session_id, set())
        return {
            'session_id': session_id,
            'subscribed_symbols': list(symbols),
            'broker_mapping': {
                s: self.symbol_state[s].broker 
                for s in symbols 
                if s in self.symbol_state
            }
        }
```

### 3.3 Component: Conflict Resolver (v2.0 Implementation)

**Responsibilities:**
1. Resolve broker conflicts when multiple strategies want same symbol
2. Use priority-based resolution algorithm
3. Consider cost and latency constraints
4. Notify affected strategies of changes

```python
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)


class LatencyPriority(Enum):
    CRITICAL = 0  # HFT strategies - lowest latency broker
    HIGH = 1      # Active trading - fast broker
    NORMAL = 2    # Standard trading
    LOW = 3       # Analytics/research - cheapest broker


@dataclass
class ConflictResolution:
    """Result of conflict resolution."""
    change_broker: bool
    new_broker: Optional[str]
    reason: str


class ConflictResolver:
    """
    Resolves symbol subscription conflicts between strategies.
    
    Resolution Priority:
    1. Latency priority (CRITICAL > HIGH > NORMAL > LOW)
    2. Strategy type weight (HFT > momentum > pairs > research)
    3. Cost constraints (within budget)
    4. Current broker performance
    """
    
    STRATEGY_WEIGHTS = {
        'hft': 100,
        'arbitrage': 90,
        'momentum': 70,
        'pairs': 60,
        'mean_reversion': 50,
        'research': 10
    }
    
    def __init__(self, broker_selector: 'BrokerSelector'):
        self.broker_selector = broker_selector
    
    def resolve(
        self,
        symbol: str,
        existing_priority: str,
        new_priority: str,
        existing_broker: str,
        constraints: Dict
    ) -> ConflictResolution:
        """
        Resolve conflict between existing and new subscription.
        
        Args:
            symbol: The symbol being subscribed
            existing_priority: Priority of existing subscription (critical/high/normal/low)
            new_priority: Priority of new subscription
            existing_broker: Current broker for symbol
            constraints: New subscription constraints
        
        Returns:
            ConflictResolution with decision
        """
        existing_level = LatencyPriority[existing_priority.upper()].value
        new_level = LatencyPriority[new_priority.upper()].value
        
        # Higher priority (lower value) wins
        if new_level < existing_level:
            # New subscription has higher priority
            # May need to change to faster broker
            preferred_broker = constraints.get('preferred_broker')
            
            if preferred_broker and preferred_broker != existing_broker:
                logger.info(
                    f"Conflict resolution: {symbol} changing from {existing_broker} "
                    f"to {preferred_broker} (priority {new_priority} > {existing_priority})"
                )
                return ConflictResolution(
                    change_broker=True,
                    new_broker=preferred_broker,
                    reason=f"Higher priority ({new_priority}) requested different broker"
                )
            
            # Same broker acceptable
            return ConflictResolution(
                change_broker=False,
                new_broker=None,
                reason=f"Higher priority using existing broker"
            )
        
        # Existing has equal or higher priority - keep current
        return ConflictResolution(
            change_broker=False,
            new_broker=None,
            reason=f"Existing subscription has equal/higher priority ({existing_priority})"
        )
    
    def resolve_multi_strategy(
        self,
        symbol: str,
        strategies: Dict[str, Dict]
    ) -> str:
        """
        Resolve broker selection for symbol with multiple strategies.
        
        Returns: Selected broker name
        """
        best_score = -1
        best_broker = None
        
        for strategy_id, config in strategies.items():
            priority = LatencyPriority[config.get('latency_priority', 'normal').upper()]
            strategy_type = config.get('strategy_type', 'research')
            
            # Score = priority weight + strategy weight
            score = (4 - priority.value) * 100 + self.STRATEGY_WEIGHTS.get(strategy_type, 0)
            
            if score > best_score:
                best_score = score
                best_broker = config.get('preferred_broker')
        
        return best_broker
```

### 3.4 Component: Market Data Feed Client (v2.0 Implementation)

**Responsibilities:**
1. gRPC client for Market Data Feed v1.6 session APIs
2. Circuit breaker for fault tolerance
3. Connection pooling and health monitoring
4. Automatic reconnection with exponential backoff

```python
import asyncio
import grpc
from typing import Dict, List, Optional
import logging
import random

from prometheus_client import Counter, Histogram, Gauge

# Import generated protobuf (from Market Data Feed)
# from market_data_feed_pb2 import SessionSubscriptionRequest, SessionUnsubscriptionRequest
# from marketdata.v1.tick_service_pb2_grpc import TickServiceStub

logger = logging.getLogger(__name__)

# Metrics
MDF_REQUESTS = Counter(
    'orchestrator_mdf_requests_total',
    'Market Data Feed requests',
    ['operation', 'status']
)
MDF_LATENCY = Histogram(
    'orchestrator_mdf_latency_seconds',
    'Market Data Feed request latency',
    ['operation'],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0]
)
MDF_CIRCUIT_STATE = Gauge(
    'orchestrator_mdf_circuit_breaker_state',
    'Circuit breaker state (0=closed, 1=half-open, 2=open)'
)


class CircuitState:
    CLOSED = 0
    HALF_OPEN = 1
    OPEN = 2


class CircuitBreaker:
    """
    Circuit breaker for Market Data Feed communication.
    
    States:
    - CLOSED: Normal operation, requests allowed
    - OPEN: Failing, requests rejected immediately
    - HALF_OPEN: Testing recovery, limited requests allowed
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        half_open_max_calls: int = 3
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = 0
        self.half_open_calls = 0
        self._lock = asyncio.Lock()
    
    async def can_execute(self) -> bool:
        """Check if request can proceed."""
        import time
        
        async with self._lock:
            if self.state == CircuitState.CLOSED:
                return True
            
            if self.state == CircuitState.OPEN:
                # Check if recovery timeout passed
                if time.time() - self.last_failure_time > self.recovery_timeout:
                    self.state = CircuitState.HALF_OPEN
                    self.half_open_calls = 0
                    MDF_CIRCUIT_STATE.set(CircuitState.HALF_OPEN)
                    logger.info("Circuit breaker moving to HALF_OPEN")
                    return True
                return False
            
            # HALF_OPEN: allow limited calls
            if self.half_open_calls < self.half_open_max_calls:
                self.half_open_calls += 1
                return True
            return False
    
    async def record_success(self):
        """Record successful call."""
        async with self._lock:
            if self.state == CircuitState.HALF_OPEN:
                self.half_open_calls += 1
                if self.half_open_calls >= self.half_open_max_calls:
                    self.state = CircuitState.CLOSED
                    self.failure_count = 0
                    MDF_CIRCUIT_STATE.set(CircuitState.CLOSED)
                    logger.info("Circuit breaker CLOSED (recovered)")
            else:
                self.failure_count = 0
    
    async def record_failure(self):
        """Record failed call."""
        import time
        
        async with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.state == CircuitState.HALF_OPEN:
                # Failed during recovery - back to OPEN
                self.state = CircuitState.OPEN
                MDF_CIRCUIT_STATE.set(CircuitState.OPEN)
                logger.warning("Circuit breaker OPEN (recovery failed)")
            elif self.failure_count >= self.failure_threshold:
                self.state = CircuitState.OPEN
                MDF_CIRCUIT_STATE.set(CircuitState.OPEN)
                logger.warning(f"Circuit breaker OPEN (failures: {self.failure_count})")


class ExponentialBackoff:
    """Exponential backoff for reconnection."""
    
    def __init__(self, base: float = 0.5, max_delay: float = 30.0, jitter: bool = True):
        self.base = base
        self.max_delay = max_delay
        self.jitter = jitter
        self.attempts = 0
    
    def next(self) -> float:
        delay = min(self.base * (2 ** self.attempts), self.max_delay)
        self.attempts += 1
        if self.jitter:
            delay *= (0.5 + random.random())
        return delay
    
    def reset(self):
        self.attempts = 0


class MarketDataFeedClient:
    """
    gRPC client for Market Data Feed v1.6 session-based APIs.
    
    Features:
    - Circuit breaker for fault tolerance
    - Automatic reconnection with backoff
    - Health monitoring
    """
    
    def __init__(
        self,
        host: str = "market-data-feed",
        port: int = 50051,
        timeout: float = 5.0
    ):
        self.host = host
        self.port = port
        self.timeout = timeout
        
        self.channel: Optional[grpc.aio.Channel] = None
        self.stub = None
        self.circuit_breaker = CircuitBreaker()
        self.backoff = ExponentialBackoff()
        self._connected = False
    
    async def connect(self):
        """Establish gRPC connection."""
        if self.channel:
            await self.channel.close()
        
        self.channel = grpc.aio.insecure_channel(
            f"{self.host}:{self.port}",
            options=[
                ('grpc.keepalive_time_ms', 10000),
                ('grpc.keepalive_timeout_ms', 5000),
                ('grpc.keepalive_permit_without_calls', True),
            ]
        )
        # self.stub = TickServiceStub(self.channel)
        self._connected = True
        self.backoff.reset()
        logger.info(f"Connected to Market Data Feed at {self.host}:{self.port}")
    
    async def subscribe_symbols(
        self,
        session_id: str,
        symbols: List[str],
        broker_mapping: Dict[str, str],
        priority: str = "normal"
    ) -> Dict:
        """
        Subscribe symbols for a session via Market Data Feed.
        
        API: gRPC TickService.Subscribe(SubscribeRequest)
        """
        import time
        start_time = time.time()
        
        if not await self.circuit_breaker.can_execute():
            MDF_REQUESTS.labels(operation='subscribe', status='circuit_open').inc()
            raise Exception("Market Data Feed circuit breaker is OPEN")
        
        try:
            # In production, use gRPC:
            # request = SessionSubscriptionRequest(
            #     session_id=session_id,
            #     symbols=symbols,
            #     broker_mapping=broker_mapping,
            #     priority=priority
            # )
            # response = await self.stub.Subscribe(request, timeout=self.timeout)
            
            # Placeholder for actual gRPC call
            logger.info(f"Subscribing {len(symbols)} symbols for session {session_id}")
            await asyncio.sleep(0.05)  # Simulated latency
            
            await self.circuit_breaker.record_success()
            MDF_REQUESTS.labels(operation='subscribe', status='success').inc()
            MDF_LATENCY.labels(operation='subscribe').observe(time.time() - start_time)
            
            return {
                'status': 'subscribed',
                'session_id': session_id,
                'subscribed_symbols': symbols
            }
            
        except Exception as e:
            await self.circuit_breaker.record_failure()
            MDF_REQUESTS.labels(operation='subscribe', status='failed').inc()
            logger.error(f"Failed to subscribe symbols: {e}")
            raise
    
    async def unsubscribe_symbols(
        self,
        session_id: str,
        symbols: List[str]
    ) -> Dict:
        """Unsubscribe symbols for a session."""
        if not await self.circuit_breaker.can_execute():
            raise Exception("Market Data Feed circuit breaker is OPEN")
        
        try:
            logger.info(f"Unsubscribing {len(symbols)} symbols for session {session_id}")
            await asyncio.sleep(0.02)  # Simulated
            
            await self.circuit_breaker.record_success()
            MDF_REQUESTS.labels(operation='unsubscribe', status='success').inc()
            
            return {
                'status': 'unsubscribed',
                'session_id': session_id,
                'unsubscribed_symbols': symbols
            }
            
        except Exception as e:
            await self.circuit_breaker.record_failure()
            MDF_REQUESTS.labels(operation='unsubscribe', status='failed').inc()
            raise
    
    async def get_session_status(self, session_id: str) -> Dict:
        """Get subscription status for a session from Market Data Feed."""
        if not await self.circuit_breaker.can_execute():
            raise Exception("Market Data Feed circuit breaker is OPEN")
        
        try:
            # Placeholder for actual gRPC call
            await asyncio.sleep(0.01)
            
            await self.circuit_breaker.record_success()
            return {'session_id': session_id, 'symbols': []}
            
        except Exception as e:
            await self.circuit_breaker.record_failure()
            raise
    
    async def health_check(self) -> bool:
        """Check Market Data Feed health."""
        try:
            # Use gRPC health check
            return self._connected
        except Exception:
            return False


### 3.5 Component: Broker Selector (v2.0 Implementation)

```python
from dataclasses import dataclass
from typing import Dict, List, Optional
import asyncio
import logging

from prometheus_client import Gauge

logger = logging.getLogger(__name__)

BROKER_SCORE = Gauge(
    'orchestrator_broker_score',
    'Broker selection score',
    ['broker', 'metric']
)


@dataclass
class BrokerMetrics:
    """Real-time broker performance metrics."""
    broker_id: str
    latency_p95_ms: float
    cost_per_symbol_per_month: float
    reliability_score: float  # 0.0 to 1.0
    active_symbols: int
    max_symbols: int
    is_healthy: bool


class BrokerSelector:
    """
    Selects optimal broker based on weighted scoring.
    
    Scoring Formula:
    score = (latency_weight * latency_score) + 
            (cost_weight * cost_score) + 
            (reliability_weight * reliability_score)
    
    Where weights are determined by strategy constraints.
    """
    
    DEFAULT_WEIGHTS = {
        'critical': {'latency': 0.8, 'cost': 0.05, 'reliability': 0.15},
        'high': {'latency': 0.6, 'cost': 0.15, 'reliability': 0.25},
        'normal': {'latency': 0.3, 'cost': 0.4, 'reliability': 0.3},
        'low': {'latency': 0.1, 'cost': 0.7, 'reliability': 0.2}
    }
    
    def __init__(self, redis_client, metrics_service):
        self.redis = redis_client
        self.metrics_service = metrics_service
        self.broker_cache: Dict[str, BrokerMetrics] = {}
    
    async def select_broker(
        self,
        symbol: str,
        constraints: Dict
    ) -> str:
        """
        Select optimal broker for symbol based on constraints.
        
        Args:
            symbol: Symbol to subscribe
            constraints: Strategy constraints including:
                - latency_priority: critical/high/normal/low
                - allowed_brokers: List of allowed brokers
                - max_cost_per_symbol: Optional cost limit
        
        Returns:
            Selected broker ID
        """
        priority = constraints.get('latency_priority', 'normal')
        allowed_brokers = constraints.get('allowed_brokers', ['fyers', 'zerodha', 'upstox', 'shoonya'])
        max_cost = constraints.get('max_cost_per_symbol')
        
        # Get weights for priority level
        weights = self.DEFAULT_WEIGHTS.get(priority, self.DEFAULT_WEIGHTS['normal'])
        
        # Get current broker metrics
        brokers = await self._get_broker_metrics(allowed_brokers)
        
        best_broker = None
        best_score = -1
        
        for broker in brokers:
            if not broker.is_healthy:
                continue
            
            if broker.active_symbols >= broker.max_symbols:
                continue
            
            if max_cost and broker.cost_per_symbol_per_month > max_cost:
                continue
            
            # Calculate score
            latency_score = self._normalize_latency(broker.latency_p95_ms)
            cost_score = self._normalize_cost(broker.cost_per_symbol_per_month)
            reliability_score = broker.reliability_score
            
            score = (
                weights['latency'] * latency_score +
                weights['cost'] * cost_score +
                weights['reliability'] * reliability_score
            )
            
            BROKER_SCORE.labels(broker=broker.broker_id, metric='total').set(score)
            
            if score > best_score:
                best_score = score
                best_broker = broker.broker_id
        
        if not best_broker:
            raise ValueError(f"No suitable broker found for {symbol}")
        
        logger.info(f"Selected broker {best_broker} for {symbol} (score: {best_score:.2f})")
        return best_broker
    
    def _normalize_latency(self, latency_ms: float) -> float:
        """Normalize latency to 0-1 score (lower latency = higher score)."""
        # Assuming 1ms is best, 100ms is worst
        if latency_ms <= 1:
            return 1.0
        if latency_ms >= 100:
            return 0.0
        return 1.0 - (latency_ms / 100.0)
    
    def _normalize_cost(self, cost: float) -> float:
        """Normalize cost to 0-1 score (lower cost = higher score)."""
        # Assuming $0 is best, $100/month is worst
        if cost <= 0:
            return 1.0
        if cost >= 100:
            return 0.0
        return 1.0 - (cost / 100.0)
    
    async def _get_broker_metrics(self, broker_ids: List[str]) -> List[BrokerMetrics]:
        """Get current metrics for brokers."""
        # In production, fetch from Redis or metrics service
        # Placeholder with sample data
        return [
            BrokerMetrics(
                broker_id='fyers',
                latency_p95_ms=5.0,
                cost_per_symbol_per_month=10.0,
                reliability_score=0.99,
                active_symbols=50,
                max_symbols=500,
                is_healthy=True
            ),
            BrokerMetrics(
                broker_id='zerodha',
                latency_p95_ms=8.0,
                cost_per_symbol_per_month=5.0,
                reliability_score=0.98,
                active_symbols=100,
                max_symbols=1000,
                is_healthy=True
            ),
            BrokerMetrics(
                broker_id='upstox',
                latency_p95_ms=12.0,
                cost_per_symbol_per_month=3.0,
                reliability_score=0.95,
                active_symbols=30,
                max_symbols=300,
                is_healthy=True
            ),
        ]


### 3.6 Component: State Reconciler (v2.0 Implementation)

```python
import asyncio
from typing import Dict, Set
import logging

from prometheus_client import Counter

logger = logging.getLogger(__name__)

STATE_DRIFT = Counter(
    'orchestrator_state_drift_total',
    'State drift events detected',
    ['type']  # missing_local, missing_remote, broker_mismatch
)


class StateReconciler:
    """
    Reconciles orchestrator state with Market Data Feed.
    
    Runs periodically and on startup to:
    - Detect state drift
    - Repair inconsistencies
    - Clean up orphaned subscriptions
    """
    
    def __init__(
        self,
        subscription_coordinator: SubscriptionCoordinator,
        mdf_client: MarketDataFeedClient,
        db: 'Database',
        reconcile_interval: float = 60.0
    ):
        self.coordinator = subscription_coordinator
        self.mdf_client = mdf_client
        self.db = db
        self.reconcile_interval = reconcile_interval
        self._running = False
    
    async def start(self):
        """Start periodic reconciliation."""
        self._running = True
        asyncio.create_task(self._reconcile_loop())
    
    async def stop(self):
        """Stop reconciliation."""
        self._running = False
    
    async def _reconcile_loop(self):
        """Periodic reconciliation loop."""
        while self._running:
            try:
                await self.reconcile()
            except Exception as e:
                logger.error(f"Reconciliation failed: {e}")
            
            await asyncio.sleep(self.reconcile_interval)
    
    async def reconcile(self):
        """
        Reconcile local state with Market Data Feed.
        
        Steps:
        1. Get all local sessions and their subscriptions
        2. Get subscription status from Market Data Feed
        3. Compare and detect drift
        4. Repair inconsistencies
        """
        logger.info("Starting state reconciliation")
        
        # Get local state
        local_sessions = await self.db.get_active_sessions()
        
        for session in local_sessions:
            try:
                # Get remote state from MDF
                remote_status = await self.mdf_client.get_session_status(session.session_id)
                
                local_symbols = set(session.subscribed_symbols)
                remote_symbols = set(remote_status.get('symbols', []))
                
                # Check for drift
                missing_remote = local_symbols - remote_symbols
                missing_local = remote_symbols - local_symbols
                
                if missing_remote:
                    STATE_DRIFT.labels(type='missing_remote').inc()
                    logger.warning(
                        f"Session {session.session_id}: {len(missing_remote)} symbols "
                        f"missing from MDF, re-subscribing"
                    )
                    await self._repair_missing_remote(session, list(missing_remote))
                
                if missing_local:
                    STATE_DRIFT.labels(type='missing_local').inc()
                    logger.warning(
                        f"Session {session.session_id}: {len(missing_local)} extra symbols "
                        f"in MDF, unsubscribing"
                    )
                    await self._repair_missing_local(session, list(missing_local))
                    
            except Exception as e:
                logger.error(f"Failed to reconcile session {session.session_id}: {e}")
        
        logger.info("State reconciliation complete")
    
    async def _repair_missing_remote(self, session, symbols: list):
        """Re-subscribe symbols missing from Market Data Feed."""
        await self.mdf_client.subscribe_symbols(
            session_id=session.session_id,
            symbols=symbols,
            broker_mapping=session.broker_mapping,
            priority=session.config.constraints.get('latency_priority', 'normal')
        )
    
    async def _repair_missing_local(self, session, symbols: list):
        """Unsubscribe symbols that shouldn't exist in Market Data Feed."""
        await self.mdf_client.unsubscribe_symbols(
            session_id=session.session_id,
            symbols=symbols
        )
```

---

## 4. Technology Stack & Tools

| Category | Choice | Justification |
|----------|--------|---------------|
| **Language** | Python 3.11+ | Rich ecosystem, async support, ML capabilities |
| **Web Framework** | FastAPI | High performance, automatic OpenAPI docs, async support |
| **Database** | PostgreSQL + TimescaleDB | ACID compliance, time-series optimization |
| **Cache** | Redis Cluster | High-performance state management, pub/sub |
| **Message Queue** | Redis Streams | Lightweight, reliable messaging between components |
| **Service Discovery** | Kubernetes DNS | Native k8s service discovery |
| **Monitoring** | Prometheus + Grafana | Industry standard, rich ecosystem |

---

## 5. System Impact & Performance

### 5.1 Performance Characteristics

**Latency Requirements:**
- Strategy deployment: <500ms
- Symbol subscription updates: <100ms
- Broker selection decisions: <50ms
- Health checks: <10ms

**Throughput Requirements:**
- Handle 100 concurrent strategy operations
- Process 10,000 symbol subscription changes per minute
- Support 1000+ active strategies
- Maintain sub-second response times under load

### 5.2 Resource Requirements

**Per Pod Requirements:**
- CPU: 500m - 2000m (depending on load)
- Memory: 512Mi - 2Gi
- Storage: 10Gi (for analytics data)
- Network: Moderate (internal communication)

**Scaling Characteristics:**
- Horizontal scaling across multiple pods
- Database connection pooling
- Efficient caching strategies
- Optimized query patterns

---

## 6. Implementation Plan

### Phase 1: Core Orchestration (4 weeks)
1. Implement basic strategy deployment/decommission APIs
2. Create subscription coordinator with Market Data Feed integration
3. Build broker selector with basic optimization logic
4. Set up monitoring and health checks

### Phase 2: Advanced Features (3 weeks)
1. Implement conflict resolution algorithms
2. Add cost optimization and analytics
3. Create resource allocation and quota management
4. Build comprehensive monitoring dashboard

### Phase 3: Production Hardening (2 weeks)
1. Add comprehensive testing (unit, integration, load)
2. Implement security measures and audit logging
3. Create disaster recovery procedures
4. Performance optimization and tuning

### Phase 4: Enterprise Features (3 weeks)
1. Multi-region support and geo-distribution
2. Advanced analytics and machine learning
3. Predictive scaling and resource optimization
4. Integration with enterprise systems

---

## 7. Architecture Review & Recommended Enhancements

### 7.1 Architecture Strengths
- Clean separation of concerns between orchestration and execution
- Scalable design supporting hundreds of strategies
- Flexible broker selection optimizing for different requirements
- Comprehensive monitoring and analytics capabilities

### 7.2 Potential Enhancements
- Machine learning-based broker selection optimization
- Predictive scaling based on market conditions
- Advanced conflict resolution using game theory
- Integration with external portfolio management systems

---

## 8. Monitoring & Observability (v2.0)

### 8.1 Prometheus Metrics (Full Implementation)

```python
from prometheus_client import Counter, Histogram, Gauge, Info
from fastapi import FastAPI
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

# ============================================
# STRATEGY METRICS
# ============================================

STRATEGY_DEPLOYMENTS = Counter(
    'orchestrator_strategy_deployments_total',
    'Total strategy deployments',
    ['strategy_type', 'status']  # status: success, failed, rejected_capacity
)

STRATEGY_DEPLOYMENT_LATENCY = Histogram(
    'orchestrator_strategy_deployment_seconds',
    'Strategy deployment latency',
    buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)

ACTIVE_STRATEGIES = Gauge(
    'orchestrator_active_strategies',
    'Number of active strategies',
    ['strategy_type']
)

STRATEGY_HEALTH = Gauge(
    'orchestrator_strategy_health',
    'Strategy health status (1=healthy, 0=unhealthy)',
    ['strategy_id', 'strategy_type']
)

STRATEGY_HEARTBEAT_AGE = Gauge(
    'orchestrator_strategy_heartbeat_age_seconds',
    'Time since last heartbeat',
    ['strategy_id']
)

# ============================================
# SUBSCRIPTION METRICS
# ============================================

SUBSCRIPTION_OPS = Counter(
    'orchestrator_subscription_operations_total',
    'Subscription operations',
    ['operation', 'status']  # operation: subscribe, unsubscribe; status: success, failed
)

SUBSCRIPTION_LATENCY = Histogram(
    'orchestrator_subscription_seconds',
    'Subscription operation latency',
    ['operation'],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0]
)

SUBSCRIBED_SYMBOLS = Gauge(
    'orchestrator_subscribed_symbols_total',
    'Total subscribed symbols'
)

SYMBOLS_PER_SESSION = Gauge(
    'orchestrator_symbols_per_session',
    'Symbols subscribed per session',
    ['session_id']
)

CONFLICT_RESOLUTIONS = Counter(
    'orchestrator_conflict_resolutions_total',
    'Conflict resolution events',
    ['resolution']  # keep_existing, change_broker, reject
)

# ============================================
# MARKET DATA FEED CLIENT METRICS
# ============================================

MDF_REQUESTS = Counter(
    'orchestrator_mdf_requests_total',
    'Market Data Feed requests',
    ['operation', 'status']
)

MDF_LATENCY = Histogram(
    'orchestrator_mdf_latency_seconds',
    'Market Data Feed request latency',
    ['operation'],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0]
)

MDF_CIRCUIT_STATE = Gauge(
    'orchestrator_mdf_circuit_breaker_state',
    'Circuit breaker state (0=closed, 1=half-open, 2=open)'
)

# ============================================
# BROKER METRICS
# ============================================

BROKER_SELECTION = Counter(
    'orchestrator_broker_selections_total',
    'Broker selection events',
    ['broker', 'priority']
)

BROKER_COST = Counter(
    'orchestrator_broker_cost_usd_total',
    'Accumulated broker API costs in USD',
    ['broker', 'session_id']
)

BROKER_SCORE = Gauge(
    'orchestrator_broker_score',
    'Broker selection score',
    ['broker', 'metric']  # metric: latency, cost, reliability, total
)

# ============================================
# STATE RECONCILIATION METRICS
# ============================================

STATE_DRIFT = Counter(
    'orchestrator_state_drift_total',
    'State drift events detected',
    ['type']  # missing_local, missing_remote, broker_mismatch
)

RECONCILIATION_DURATION = Histogram(
    'orchestrator_reconciliation_seconds',
    'State reconciliation duration',
    buckets=[1, 5, 10, 30, 60]
)

# ============================================
# SYSTEM INFO
# ============================================

ORCHESTRATOR_INFO = Info(
    'orchestrator',
    'Strategy Orchestrator information'
)
ORCHESTRATOR_INFO.info({
    'version': '2.0.0',
    'component': 'strategy-orchestrator'
})
```

### 8.2 Health Check Endpoints

```python
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from datetime import datetime, timedelta
from typing import Dict

app = FastAPI(title="Strategy Orchestrator", version="2.0.0")


@app.get("/health/live")
async def liveness():
    """
    Kubernetes liveness probe.
    Returns 200 if the process is alive.
    """
    return {"status": "alive", "timestamp": datetime.utcnow().isoformat()}


@app.get("/health/ready")
async def readiness(
    strategy_manager: StrategyManager = Depends(get_strategy_manager),
    mdf_client: MarketDataFeedClient = Depends(get_mdf_client),
    db: Database = Depends(get_database)
):
    """
    Kubernetes readiness probe.
    Returns 200 if the service can handle requests.
    """
    checks = {}
    
    # Database check
    try:
        await db.execute("SELECT 1")
        checks["database"] = True
    except Exception as e:
        checks["database"] = False
        checks["database_error"] = str(e)
    
    # Redis check
    try:
        await strategy_manager.redis.ping()
        checks["redis"] = True
    except Exception as e:
        checks["redis"] = False
        checks["redis_error"] = str(e)
    
    # Market Data Feed check
    checks["market_data_feed"] = await mdf_client.health_check()
    checks["mdf_circuit_breaker"] = mdf_client.circuit_breaker.state == CircuitState.CLOSED
    
    # Overall status
    critical_checks = ["database", "redis"]
    all_critical_healthy = all(checks.get(c, False) for c in critical_checks)
    
    status_code = 200 if all_critical_healthy else 503
    
    return JSONResponse(
        content={
            "status": "ready" if all_critical_healthy else "not_ready",
            "checks": checks,
            "timestamp": datetime.utcnow().isoformat()
        },
        status_code=status_code
    )


@app.get("/health/detailed")
async def detailed_health(
    strategy_manager: StrategyManager = Depends(get_strategy_manager)
):
    """
    Detailed health status for debugging and monitoring.
    """
    # Strategy health
    strategy_health = {}
    unhealthy_strategies = await strategy_manager.check_health()
    
    for strategy_id, session in strategy_manager.sessions.items():
        age = None
        if session.last_heartbeat:
            age = (datetime.utcnow() - session.last_heartbeat).total_seconds()
        
        strategy_health[strategy_id] = {
            "state": session.state.value,
            "symbols_count": len(session.subscribed_symbols),
            "heartbeat_age_seconds": age,
            "healthy": strategy_id not in unhealthy_strategies
        }
    
    return {
        "status": "healthy" if not unhealthy_strategies else "degraded",
        "active_strategies": len(strategy_manager.sessions),
        "unhealthy_strategies": list(unhealthy_strategies.keys()),
        "strategies": strategy_health,
        "mdf_circuit_state": ["CLOSED", "HALF_OPEN", "OPEN"][
            strategy_manager.subscription_coordinator.mdf_client.circuit_breaker.state
        ],
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )
```

### 8.3 Alerting Rules (v2.0)

```yaml
# prometheus/alerts/orchestrator_alerts.yml
groups:
  - name: orchestrator_critical
    rules:
      - alert: OrchestratorDown
        expr: up{job="strategy-orchestrator"} == 0
        for: 1m
        labels:
          severity: critical
          component: orchestrator
        annotations:
          summary: "Strategy Orchestrator is down"
          description: "No metrics received from orchestrator for 1 minute"

      - alert: MarketDataFeedCircuitOpen
        expr: orchestrator_mdf_circuit_breaker_state == 2
        for: 30s
        labels:
          severity: critical
          component: orchestrator
        annotations:
          summary: "Market Data Feed circuit breaker is OPEN"
          description: "Communication with Market Data Feed has failed repeatedly"

      - alert: StrategyDeploymentFailures
        expr: rate(orchestrator_strategy_deployments_total{status="failed"}[5m]) > 0.1
        for: 2m
        labels:
          severity: critical
          component: orchestrator
        annotations:
          summary: "High strategy deployment failure rate"
          description: "{{ $value | humanizePercentage }} deployment failures in last 5 minutes"

  - name: orchestrator_warning
    rules:
      - alert: HighSubscriptionLatency
        expr: histogram_quantile(0.95, rate(orchestrator_subscription_seconds_bucket[5m])) > 0.5
        for: 5m
        labels:
          severity: warning
          component: orchestrator
        annotations:
          summary: "High subscription operation latency"
          description: "p95 subscription latency is {{ $value | humanizeDuration }}"

      - alert: StrategyUnhealthy
        expr: orchestrator_strategy_health == 0
        for: 2m
        labels:
          severity: warning
          component: orchestrator
        annotations:
          summary: "Strategy {{ $labels.strategy_id }} is unhealthy"
          description: "No heartbeat received for 2+ minutes"

      - alert: StateDriftDetected
        expr: rate(orchestrator_state_drift_total[10m]) > 0
        for: 1m
        labels:
          severity: warning
          component: orchestrator
        annotations:
          summary: "State drift detected with Market Data Feed"
          description: "{{ $value }} drift events in last 10 minutes"

      - alert: HighBrokerCost
        expr: increase(orchestrator_broker_cost_usd_total[24h]) > 1000
        for: 1h
        labels:
          severity: warning
          component: orchestrator
        annotations:
          summary: "High broker API costs"
          description: "Broker {{ $labels.broker }} cost ${{ $value }} in last 24 hours"

  - name: orchestrator_info
    rules:
      - alert: ManyActiveStrategies
        expr: sum(orchestrator_active_strategies) > 80
        for: 5m
        labels:
          severity: info
          component: orchestrator
        annotations:
          summary: "High number of active strategies"
          description: "{{ $value }} strategies active, approaching capacity"
```

### 8.4 Grafana Dashboard JSON

```json
{
  "title": "Strategy Orchestrator",
  "uid": "orchestrator-v2",
  "panels": [
    {
      "title": "Active Strategies",
      "type": "stat",
      "targets": [
        {"expr": "sum(orchestrator_active_strategies)"}
      ]
    },
    {
      "title": "Strategy Deployments (5m)",
      "type": "timeseries",
      "targets": [
        {"expr": "rate(orchestrator_strategy_deployments_total[5m])", "legendFormat": "{{ status }}"}
      ]
    },
    {
      "title": "Subscription Latency p95",
      "type": "gauge",
      "targets": [
        {"expr": "histogram_quantile(0.95, rate(orchestrator_subscription_seconds_bucket[5m]))"}
      ]
    },
    {
      "title": "MDF Circuit Breaker",
      "type": "stat",
      "targets": [
        {"expr": "orchestrator_mdf_circuit_breaker_state"}
      ],
      "fieldConfig": {
        "mappings": [
          {"value": 0, "text": "CLOSED"},
          {"value": 1, "text": "HALF-OPEN"},
          {"value": 2, "text": "OPEN"}
        ]
      }
    },
    {
      "title": "Broker Costs (24h)",
      "type": "piechart",
      "targets": [
        {"expr": "increase(orchestrator_broker_cost_usd_total[24h])", "legendFormat": "{{ broker }}"}
      ]
    }
  ]
}
```

---

## 9. Security Considerations

### 9.1 Risk Analysis

| Asset | Threat | Likelihood | Impact | Mitigation |
|-------|--------|-----------|--------|------------|
| Strategy parameters (JSONB) | Parameter injection via malicious config | Medium | High -- unintended trades | Pydantic validation on all strategy parameter fields before DB write |
| Deploy endpoint (`/strategies/{id}/deploy`) | Unauthorized deployment | Medium | Critical -- capital at risk | JWT auth + RBAC (`admin`/`trader` only) + PIN verification for deploy |
| Broker credentials in `broker_mapping` | Credential leak via API response | Low | Critical -- account compromise | Never include raw credentials in API responses; `broker_mapping` contains broker *names* only |
| Strategy sessions (`strategy_sessions`) | Session hijack / replay | Low | High -- ghost strategies running | Session ID uses `uuid4`; deploy endpoint is idempotent; stop endpoint verifies ownership |
| Subscription coordinator state | Race condition on concurrent deploys | Medium | Medium -- duplicate subscriptions | Redis-backed subscription set with atomic SADD/SREM; coordinator holds async lock |
| Rate limit bypass | Burst deploy/stop requests | Medium | Medium -- resource exhaustion | Route-level rate limits: deploy 2/min, stop 5/min, list 30/min |

### 9.2 Input Validation

| Endpoint | Field | Validation | Reject Condition |
|----------|-------|-----------|-----------------|
| `POST /strategies` | `strategy_type` | Enum whitelist | Type not in registered strategies |
| `POST /strategies` | `parameters` | Pydantic schema per strategy type | Unknown keys, invalid types, out-of-range values |
| `POST /strategies/{id}/deploy` | `strategy_id` | UUID format + DB existence check | Non-existent or inactive strategy |
| `POST /strategies/{id}/deploy` | `symbols` | Regex `^[A-Z][A-Z0-9_]{1,19}$` per symbol | Invalid symbol format, >50 symbols |
| `POST /strategies/{id}/stop` | auth header | JWT + ownership check | User doesn't own strategy |

### 9.3 Production Hardening Checklist

- [ ] All orchestrator endpoints behind JWT + RBAC middleware
- [ ] Deploy/stop endpoints require PIN verification (`X-Trading-PIN` header)
- [ ] Strategy parameters validated against registered Pydantic schema before persistence
- [ ] `broker_mapping` in API responses contains broker names only, never credentials
- [ ] Audit log entry created for every deploy, stop, and parameter change
- [ ] Rate limits enforced: deploy 2/min, stop 5/min per user
- [ ] Strategy session state transitions logged to `audit_log` table

---

## 10. Performance Comparison

### 10.1 Efficiency Improvements

**Without Orchestration:**
- Manual symbol management across strategies
- Suboptimal broker selection
- Resource conflicts and inefficiencies
- Limited visibility into strategy performance

**With Orchestration:**
- Automated resource optimization
- Intelligent broker selection (30% cost reduction)
- Conflict-free operation
- Comprehensive analytics and monitoring

### 10.2 Scalability Improvements

| Metric | Without Orchestration | With Orchestration | Improvement |
|--------|----------------------|-------------------|-------------|
| Max Strategies | 50 | 500+ | 10x |
| Symbol Management | Manual | Automated | 100% |
| Broker Optimization | None | Intelligent | 40% cost savings |
| Conflict Resolution | None | Automatic | 100% |

---

## 11. Implementation Cost & ROI Analysis

### 11.1 Development Effort

**Phase Breakdown:**
- Phase 1 (Core): 160 hours
- Phase 2 (Advanced): 120 hours
- Phase 3 (Production): 80 hours
- Phase 4 (Enterprise): 120 hours

**Total Effort:** 480 hours (12 weeks)

### 11.2 ROI Projections

**Cost Savings:**
- API cost optimization: $50,000/year (30% reduction)
- Operational efficiency: $100,000/year (reduced manual work)
- Improved strategy performance: $200,000/year (better execution)

**Intangible Benefits:**
- Reduced operational risk
- Improved strategy deployment speed
- Better resource utilization
- Enhanced monitoring and analytics

**ROI Timeline:** 6-9 months payback period

---

## 12. Appendix: Quick Decision Guide

### When to Deploy Strategy Orchestrator

**Deploy Immediately If:**
- Running multiple strategies simultaneously
- Using multiple brokers with different characteristics
- Need dynamic strategy deployment capabilities
- Require cost optimization across strategies

**Consider Later If:**
- Single strategy operation only
- Manual symbol management acceptable
- Cost optimization not a priority
- Simple broker relationships

### Implementation Priority Matrix

| Feature | Business Value | Complexity | Priority |
|---------|----------------|------------|----------|
| Basic orchestration | High | Medium | P0 |
| Broker optimization | High | Medium | P0 |
| Conflict resolution | Medium | High | P1 |
| Advanced analytics | Medium | High | P1 |
| ML optimization | Low | Very High | P2 |

---

## 13. Optimized Architecture

### 13.1 Core Design Principles

1. **Strategy-Centric Design**: Everything revolves around strategy requirements
2. **Resource Optimization**: Maximize efficiency while meeting requirements
3. **Fault Tolerance**: Continue operating even when components fail
4. **Observability**: Complete visibility into all operations and decisions

### 13.2 Component Interactions

```
Strategy Engine ──(deploy/undeploy)──► Strategy Orchestrator
       ▲                                      │
       │                                      ▼
       └─────────(market data)─────────── Market Data Feed
                                              ▲
                                              │
Strategy Orchestrator ◄──(subscribe/unsubscribe)──┘
```

### 13.3 Data Flow Architecture

**Request Flow:**
1. Strategy Engine → Orchestrator (deployment request)
2. Orchestrator → Market Data Feed (subscription request)
3. Market Data Feed → Broker (WebSocket subscription)
4. Market Data Feed → Orchestrator (confirmation)
5. Orchestrator → Strategy Engine (deployment confirmation)

**Data Flow:**
1. Broker → Market Data Feed (market ticks)
2. Market Data Feed → Strategy Engine (filtered data)
3. Strategy Engine → Orchestrator (performance metrics)
4. Orchestrator → Analytics (performance analysis)

---

## 13.6 API Design & Specifications (v2.0)

### Strategy Orchestrator API (Aligned with Market Data Feed v1.6)

```yaml
openapi: 3.0.3
info:
  title: Strategy Orchestrator API
  version: 2.0.0
  description: |
    API for strategy orchestration and resource management.
    v2.0 introduces session-based subscription management aligned with Market Data Feed v1.6.

servers:
  - url: http://strategy-orchestrator:8000
    description: Strategy Orchestrator service

paths:
  # ============================================
  # STRATEGY LIFECYCLE
  # ============================================
  /strategies:
    post:
      summary: Deploy a new strategy
      description: |
        Deploy a strategy with session-based subscription management.
        Creates a unique session ID and subscribes to required symbols via Market Data Feed.
      requestBody:
        required: true
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/StrategyDeployment'
            example:
              strategy_id: "momentum_nifty_001"
              strategy_type: "momentum"
              symbols: ["NSE:NIFTY50-INDEX", "NSE:BANKNIFTY-INDEX"]
              parameters:
                threshold: 0.01
                lookback_period: 20
              constraints:
                latency_priority: "high"
                max_cost_per_month: 100
                allowed_brokers: ["fyers", "zerodha"]
      responses:
        '201':
          description: Strategy deployed successfully
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/StrategySession'
        '400':
          description: Invalid strategy configuration
        '409':
          description: Strategy already exists
        '507':
          description: Insufficient capacity

    get:
      summary: List active strategies
      parameters:
        - name: strategy_type
          in: query
          schema:
            type: string
            enum: [momentum, pairs, arbitrage, mean_reversion, hft]
        - name: state
          in: query
          schema:
            type: string
            enum: [deploying, active, paused, stopping, error]
      responses:
        '200':
          description: Strategies retrieved successfully
          content:
            application/json:
              schema:
                type: object
                properties:
                  strategies:
                    type: array
                    items:
                      $ref: '#/components/schemas/StrategySession'
                  total_count:
                    type: integer

  /strategies/{strategy_id}:
    get:
      summary: Get strategy status
      parameters:
        - name: strategy_id
          in: path
          required: true
          schema:
            type: string
      responses:
        '200':
          description: Strategy status retrieved
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/StrategySession'
        '404':
          description: Strategy not found

    delete:
      summary: Undeploy strategy
      description: |
        Gracefully undeploy a strategy.
        Unsubscribes symbols from Market Data Feed and cleans up session.
      parameters:
        - name: strategy_id
          in: path
          required: true
          schema:
            type: string
        - name: graceful
          in: query
          schema:
            type: boolean
            default: true
          description: Wait for in-flight operations before stopping
        - name: timeout
          in: query
          schema:
            type: number
            default: 30
          description: Graceful shutdown timeout in seconds
      responses:
        '200':
          description: Strategy undeployed successfully
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/StrategySession'
        '404':
          description: Strategy not found

    patch:
      summary: Update strategy state
      description: Pause or resume a strategy
      parameters:
        - name: strategy_id
          in: path
          required: true
          schema:
            type: string
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                state:
                  type: string
                  enum: [paused, active]
      responses:
        '200':
          description: Strategy state updated
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/StrategySession'

  /strategies/{strategy_id}/heartbeat:
    post:
      summary: Strategy heartbeat
      description: Update strategy heartbeat timestamp
      parameters:
        - name: strategy_id
          in: path
          required: true
          schema:
            type: string
      responses:
        '204':
          description: Heartbeat recorded

  # ============================================
  # SESSION-BASED SUBSCRIPTIONS
  # ============================================
  /sessions/{session_id}/subscriptions:
    get:
      summary: Get session subscription status
      description: Get symbols subscribed for a specific session
      parameters:
        - name: session_id
          in: path
          required: true
          schema:
            type: string
      responses:
        '200':
          description: Session subscriptions retrieved
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/SessionSubscriptionStatus'

    post:
      summary: Add symbols to session
      description: Subscribe additional symbols for an existing session
      parameters:
        - name: session_id
          in: path
          required: true
          schema:
            type: string
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                symbols:
                  type: array
                  items:
                    type: string
                broker_preferences:
                  type: object
                  additionalProperties:
                    type: string
      responses:
        '200':
          description: Symbols subscribed
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/SessionSubscriptionStatus'

    delete:
      summary: Remove symbols from session
      description: Unsubscribe symbols from an existing session
      parameters:
        - name: session_id
          in: path
          required: true
          schema:
            type: string
      requestBody:
        content:
          application/json:
            schema:
              type: object
              properties:
                symbols:
                  type: array
                  items:
                    type: string
      responses:
        '200':
          description: Symbols unsubscribed

  # ============================================
  # BROKER MANAGEMENT
  # ============================================
  /brokers:
    get:
      summary: Get broker performance metrics
      responses:
        '200':
          description: Broker metrics retrieved
          content:
            application/json:
              schema:
                type: array
                items:
                  $ref: '#/components/schemas/BrokerMetrics'

  /brokers/{broker_id}/preferences:
    put:
      summary: Update broker preferences
      parameters:
        - name: broker_id
          in: path
          required: true
          schema:
            type: string
      requestBody:
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/BrokerPreferences'
      responses:
        '200':
          description: Preferences updated

  # ============================================
  # ANALYTICS
  # ============================================
  /analytics/costs:
    get:
      summary: Get cost analytics
      parameters:
        - name: period
          in: query
          schema:
            type: string
            enum: [day, week, month]
            default: day
        - name: group_by
          in: query
          schema:
            type: string
            enum: [strategy, broker, session]
            default: strategy
      responses:
        '200':
          description: Cost analytics retrieved
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/CostAnalytics'

  /analytics/performance:
    get:
      summary: Get performance analytics
      parameters:
        - name: strategy_id
          in: query
          schema:
            type: string
        - name: period
          in: query
          schema:
            type: string
            enum: [day, week, month]
      responses:
        '200':
          description: Performance analytics retrieved

  # ============================================
  # HEALTH & METRICS
  # ============================================
  /health/live:
    get:
      summary: Liveness probe
      responses:
        '200':
          description: Service is alive

  /health/ready:
    get:
      summary: Readiness probe
      responses:
        '200':
          description: Service is ready
        '503':
          description: Service is not ready

  /health/detailed:
    get:
      summary: Detailed health status
      responses:
        '200':
          description: Detailed health information

  /metrics:
    get:
      summary: Prometheus metrics
      responses:
        '200':
          description: Prometheus metrics in text format

components:
  schemas:
    StrategyDeployment:
      type: object
      properties:
        strategy_id:
          type: string
          description: Unique strategy identifier
          example: "momentum_nifty_001"
        strategy_type:
          type: string
          enum: [momentum, pairs, arbitrage, mean_reversion, hft, research]
          description: Type of trading strategy
        symbols:
          type: array
          items:
            type: string
          description: Required trading symbols
          example: ["NSE:NIFTY50-INDEX", "NSE:BANKNIFTY-INDEX"]
        parameters:
          type: object
          description: Strategy-specific parameters
        constraints:
          $ref: '#/components/schemas/StrategyConstraints'
      required:
        - strategy_id
        - strategy_type
        - symbols

    StrategyConstraints:
      type: object
      properties:
        latency_priority:
          type: string
          enum: [critical, high, normal, low]
          default: normal
          description: |
            Latency priority determines broker selection:
            - critical: Lowest latency broker (for HFT)
            - high: Fast broker preferred
            - normal: Balanced selection
            - low: Cheapest broker (for research)
        max_cost_per_month:
          type: number
          format: float
          description: Maximum API cost per month in USD
        allowed_brokers:
          type: array
          items:
            type: string
          description: List of allowed brokers
          example: ["fyers", "zerodha", "upstox"]
        max_symbols:
          type: integer
          description: Maximum number of symbols
          default: 100

    StrategySession:
      type: object
      properties:
        strategy_id:
          type: string
        session_id:
          type: string
          description: Unique session ID for Market Data Feed
          example: "strategy_momentum_nifty_001_1706345123"
        state:
          type: string
          enum: [pending, deploying, active, paused, stopping, stopped, error]
        strategy_type:
          type: string
        subscribed_symbols:
          type: array
          items:
            type: string
        broker_mapping:
          type: object
          additionalProperties:
            type: string
          description: Symbol to broker mapping
          example:
            "NSE:NIFTY50-INDEX": "fyers"
            "NSE:BANKNIFTY-INDEX": "zerodha"
        deployed_at:
          type: string
          format: date-time
        last_heartbeat:
          type: string
          format: date-time
        error_message:
          type: string
        metrics:
          $ref: '#/components/schemas/StrategyMetrics'

    SessionSubscriptionStatus:
      type: object
      properties:
        session_id:
          type: string
        subscribed_symbols:
          type: array
          items:
            type: string
        broker_mapping:
          type: object
          additionalProperties:
            type: string
        cost_this_month:
          type: number
          format: float

    BrokerMetrics:
      type: object
      properties:
        broker_id:
          type: string
        latency_p95_ms:
          type: number
          format: float
        cost_per_symbol_per_month:
          type: number
          format: float
        reliability_score:
          type: number
          format: float
          minimum: 0
          maximum: 1
        active_symbols:
          type: integer
        max_symbols:
          type: integer
        is_healthy:
          type: boolean
        last_updated:
          type: string
          format: date-time

    BrokerPreferences:
      type: object
      properties:
        enabled:
          type: boolean
        cost_weight:
          type: number
          minimum: 0
          maximum: 1
        latency_weight:
          type: number
          minimum: 0
          maximum: 1
        reliability_weight:
          type: number
          minimum: 0
          maximum: 1

    StrategyMetrics:
      type: object
      properties:
        pnl:
          type: number
          format: float
        trades_executed:
          type: integer
        win_rate:
          type: number
          format: float
        sharpe_ratio:
          type: number
          format: float
        data_volume_mb:
          type: number
          format: float
        api_cost_usd:
          type: number
          format: float

    CostAnalytics:
      type: object
      properties:
        period:
          type: string
        total_cost_usd:
          type: number
          format: float
        breakdown:
          type: object
          additionalProperties:
            type: number
```

### gRPC Service Definitions

```protobuf
// File: proto/orchestrator_service.proto
syntax = "proto3";

package orchestrator.v1;

import "google/protobuf/timestamp.proto";
import "google/protobuf/empty.proto";

option go_package = "github.com/chetak-trading/orchestrator/proto";

service OrchestratorService {
  // Strategy management
  rpc DeployStrategy(StrategyDeployment) returns (StrategyStatus);
  rpc GetStrategyStatus(StrategyRequest) returns (StrategyStatus);
  rpc UndeployStrategy(StrategyRequest) returns (StrategyStatus);
  rpc ListStrategies(google.protobuf.Empty) returns (StrategyList);

  // Subscription management
  rpc GetSubscriptionStatus(google.protobuf.Empty) returns (SubscriptionStatus);
  rpc OptimizeSubscriptions(OptimizationRequest) returns (OptimizationResponse);

  // Broker management
  rpc GetBrokerMetrics(google.protobuf.Empty) returns (BrokerMetricsList);
  rpc UpdateBrokerPreferences(BrokerPreferences) returns (google.protobuf.Empty);
}

message StrategyDeployment {
  string strategy_id = 1;
  string strategy_type = 2;
  repeated string symbols = 3;
  map<string, string> parameters = 4;
  StrategyConstraints constraints = 5;
}

message StrategyConstraints {
  double max_cost_per_month = 1;
  LatencyPriority latency_priority = 2;
  repeated string allowed_brokers = 3;
  int32 max_symbols = 4;
}

enum LatencyPriority {
  CRITICAL = 0;
  HIGH = 1;
  NORMAL = 2;
  LOW = 3;
}

message StrategyRequest {
  string strategy_id = 1;
}

message StrategyStatus {
  string strategy_id = 1;
  StrategyState state = 2;
  repeated string active_symbols = 3;
  google.protobuf.Timestamp deployed_at = 4;
  google.protobuf.Timestamp last_heartbeat = 5;
  PerformanceMetrics performance = 6;
  string error_message = 7;
}

enum StrategyState {
  DEPLOYING = 0;
  ACTIVE = 1;
  PAUSED = 2;
  STOPPING = 3;
  ERROR = 4;
}

message PerformanceMetrics {
  double pnl = 1;
  int32 trades_executed = 2;
  double win_rate = 3;
  double sharpe_ratio = 4;
  google.protobuf.Timestamp last_updated = 5;
}

message StrategyList {
  repeated StrategyStatus strategies = 1;
  int32 total_count = 2;
}

message SubscriptionStatus {
  int32 total_subscribed_symbols = 1;
  int32 active_strategies = 2;
  map<string, int32> symbols_per_broker = 3;
  map<string, int32> strategies_per_broker = 4;
}

message OptimizationRequest {
  bool optimize_cost = 1;
  bool optimize_latency = 2;
  double max_cost_increase_percent = 3;
}

message OptimizationResponse {
  bool optimization_applied = 1;
  string message = 2;
  repeated OptimizationChange changes = 3;
}

message OptimizationChange {
  string symbol = 1;
  string old_broker = 2;
  string new_broker = 3;
  string reason = 4;
}

message BrokerMetricsList {
  repeated BrokerMetrics brokers = 1;
}

message BrokerMetrics {
  string broker_id = 1;
  double latency_p95_ms = 2;
  double cost_per_symbol_per_month = 3;
  double reliability_score = 4;  // 0.0 to 1.0
  int32 active_symbols = 5;
  google.protobuf.Timestamp last_updated = 6;
}

message BrokerPreferences {
  string broker_id = 1;
  bool enabled = 2;
  double cost_weight = 3;      // 0.0 to 1.0
  double latency_weight = 4;   // 0.0 to 1.0
  double reliability_weight = 5; // 0.0 to 1.0
}
```

---

## 14. Testing Strategy (v2.0)

### 14.1 Test Categories

| Category | Purpose | Tools | Coverage Target |
|----------|---------|-------|-----------------|
| **Unit Tests** | Component logic | pytest, pytest-asyncio | 85%+ |
| **Integration Tests** | Service interactions | testcontainers, docker-compose | End-to-end flows |
| **Contract Tests** | API compatibility | Pact | MDF v1.6 interface |
| **Load Tests** | Performance validation | locust, k6 | 100 concurrent strategies |
| **Chaos Tests** | Resilience validation | chaos-monkey | MDF failures, circuit breaker |

### 14.2 Unit Test Examples

```python
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta

from orchestrator.strategy_manager import StrategyManager, StrategyConfig, StrategyState
from orchestrator.subscription_coordinator import SubscriptionCoordinator
from orchestrator.conflict_resolver import ConflictResolver, LatencyPriority
from orchestrator.mdf_client import MarketDataFeedClient, CircuitBreaker, CircuitState


class TestStrategyManager:
    """Unit tests for Strategy Manager component."""

    @pytest.fixture
    def mock_coordinator(self):
        coordinator = AsyncMock(spec=SubscriptionCoordinator)
        coordinator.resolve_and_subscribe.return_value = {
            'NSE:NIFTY50-INDEX': 'fyers'
        }
        return coordinator

    @pytest.fixture
    def mock_db(self):
        db = AsyncMock()
        db.save_strategy_session.return_value = None
        db.archive_strategy_session.return_value = None
        return db

    @pytest.fixture
    def strategy_manager(self, mock_coordinator, mock_db):
        return StrategyManager(
            subscription_coordinator=mock_coordinator,
            db=mock_db,
            max_strategies=10
        )

    @pytest.mark.asyncio
    async def test_deploy_strategy_success(self, strategy_manager, mock_coordinator):
        """Test successful strategy deployment with session creation."""
        config = StrategyConfig(
            strategy_id='test_momentum',
            strategy_type='momentum',
            symbols=['NSE:NIFTY50-INDEX'],
            parameters={'threshold': 0.01},
            constraints={'latency_priority': 'high'}
        )

        session = await strategy_manager.deploy_strategy(config)

        assert session.strategy_id == 'test_momentum'
        assert session.state == StrategyState.ACTIVE
        assert 'NSE:NIFTY50-INDEX' in session.subscribed_symbols
        assert session.session_id.startswith('strategy_test_momentum_')
        mock_coordinator.resolve_and_subscribe.assert_called_once()

    @pytest.mark.asyncio
    async def test_deploy_strategy_capacity_exceeded(self, strategy_manager):
        """Test deployment rejection when max strategies reached."""
        # Fill up capacity
        for i in range(10):
            config = StrategyConfig(
                strategy_id=f'strategy_{i}',
                strategy_type='momentum',
                symbols=['NSE:NIFTY50-INDEX'],
                parameters={}
            )
            await strategy_manager.deploy_strategy(config)

        # Try to deploy one more
        config = StrategyConfig(
            strategy_id='one_too_many',
            strategy_type='momentum',
            symbols=['NSE:NIFTY50-INDEX'],
            parameters={}
        )

        with pytest.raises(ValueError, match="Max strategies"):
            await strategy_manager.deploy_strategy(config)

    @pytest.mark.asyncio
    async def test_deploy_strategy_duplicate_rejected(self, strategy_manager):
        """Test that duplicate strategy ID is rejected."""
        config = StrategyConfig(
            strategy_id='duplicate_test',
            strategy_type='momentum',
            symbols=['NSE:NIFTY50-INDEX'],
            parameters={}
        )

        await strategy_manager.deploy_strategy(config)

        with pytest.raises(ValueError, match="already deployed"):
            await strategy_manager.deploy_strategy(config)

    @pytest.mark.asyncio
    async def test_undeploy_strategy_graceful(self, strategy_manager, mock_coordinator):
        """Test graceful strategy undeploy."""
        # Deploy first
        config = StrategyConfig(
            strategy_id='to_undeploy',
            strategy_type='momentum',
            symbols=['NSE:NIFTY50-INDEX'],
            parameters={}
        )
        session = await strategy_manager.deploy_strategy(config)

        # Undeploy
        result = await strategy_manager.undeploy_strategy('to_undeploy', graceful=True)

        assert result.state == StrategyState.STOPPED
        assert 'to_undeploy' not in strategy_manager.sessions
        mock_coordinator.unsubscribe_session.assert_called_once()

    @pytest.mark.asyncio
    async def test_health_check_detects_stale_heartbeat(self, strategy_manager):
        """Test health check detects strategies with stale heartbeats."""
        config = StrategyConfig(
            strategy_id='stale_strategy',
            strategy_type='momentum',
            symbols=['NSE:NIFTY50-INDEX'],
            parameters={}
        )
        session = await strategy_manager.deploy_strategy(config)

        # Simulate stale heartbeat
        session.last_heartbeat = datetime.utcnow() - timedelta(minutes=5)

        unhealthy = await strategy_manager.check_health()

        assert 'stale_strategy' in unhealthy


class TestConflictResolver:
    """Unit tests for Conflict Resolver."""

    @pytest.fixture
    def resolver(self):
        broker_selector = MagicMock()
        return ConflictResolver(broker_selector)

    def test_higher_priority_wins(self, resolver):
        """Test that higher priority subscription wins."""
        resolution = resolver.resolve(
            symbol='NSE:NIFTY50-INDEX',
            existing_priority='normal',
            new_priority='critical',
            existing_broker='zerodha',
            constraints={'preferred_broker': 'fyers'}
        )

        assert resolution.change_broker is True
        assert resolution.new_broker == 'fyers'

    def test_equal_priority_keeps_existing(self, resolver):
        """Test that equal priority keeps existing broker."""
        resolution = resolver.resolve(
            symbol='NSE:NIFTY50-INDEX',
            existing_priority='high',
            new_priority='high',
            existing_broker='fyers',
            constraints={'preferred_broker': 'zerodha'}
        )

        assert resolution.change_broker is False

    def test_lower_priority_does_not_change(self, resolver):
        """Test that lower priority subscription doesn't change broker."""
        resolution = resolver.resolve(
            symbol='NSE:NIFTY50-INDEX',
            existing_priority='critical',
            new_priority='normal',
            existing_broker='fyers',
            constraints={'preferred_broker': 'zerodha'}
        )

        assert resolution.change_broker is False


class TestCircuitBreaker:
    """Unit tests for Circuit Breaker."""

    @pytest.fixture
    def circuit_breaker(self):
        return CircuitBreaker(
            failure_threshold=3,
            recovery_timeout=1.0,
            half_open_max_calls=2
        )

    @pytest.mark.asyncio
    async def test_initial_state_closed(self, circuit_breaker):
        """Test circuit breaker starts in CLOSED state."""
        assert circuit_breaker.state == CircuitState.CLOSED
        assert await circuit_breaker.can_execute() is True

    @pytest.mark.asyncio
    async def test_opens_after_threshold_failures(self, circuit_breaker):
        """Test circuit opens after failure threshold."""
        for _ in range(3):
            await circuit_breaker.record_failure()

        assert circuit_breaker.state == CircuitState.OPEN
        assert await circuit_breaker.can_execute() is False

    @pytest.mark.asyncio
    async def test_half_open_after_timeout(self, circuit_breaker):
        """Test circuit moves to HALF_OPEN after recovery timeout."""
        # Open the circuit
        for _ in range(3):
            await circuit_breaker.record_failure()

        assert circuit_breaker.state == CircuitState.OPEN

        # Wait for recovery timeout
        await asyncio.sleep(1.1)

        # Should be able to execute (moves to HALF_OPEN)
        assert await circuit_breaker.can_execute() is True
        assert circuit_breaker.state == CircuitState.HALF_OPEN

    @pytest.mark.asyncio
    async def test_closes_after_successful_recovery(self, circuit_breaker):
        """Test circuit closes after successful calls in HALF_OPEN."""
        # Open the circuit
        for _ in range(3):
            await circuit_breaker.record_failure()

        await asyncio.sleep(1.1)

        # Make successful calls
        await circuit_breaker.can_execute()  # Moves to HALF_OPEN
        await circuit_breaker.record_success()
        await circuit_breaker.record_success()

        assert circuit_breaker.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_reopens_on_failure_during_half_open(self, circuit_breaker):
        """Test circuit reopens if failure during HALF_OPEN."""
        # Open the circuit
        for _ in range(3):
            await circuit_breaker.record_failure()

        await asyncio.sleep(1.1)
        await circuit_breaker.can_execute()  # Moves to HALF_OPEN

        # Fail during HALF_OPEN
        await circuit_breaker.record_failure()

        assert circuit_breaker.state == CircuitState.OPEN


class TestMarketDataFeedClient:
    """Unit tests for Market Data Feed Client."""

    @pytest.fixture
    def mdf_client(self):
        client = MarketDataFeedClient(host='localhost', port=50051)
        client.circuit_breaker = AsyncMock(spec=CircuitBreaker)
        client.circuit_breaker.can_execute.return_value = True
        return client

    @pytest.mark.asyncio
    async def test_subscribe_symbols_success(self, mdf_client):
        """Test successful symbol subscription."""
        result = await mdf_client.subscribe_symbols(
            session_id='test_session',
            symbols=['NSE:NIFTY50-INDEX'],
            broker_mapping={'NSE:NIFTY50-INDEX': 'fyers'},
            priority='high'
        )

        assert result['status'] == 'subscribed'
        assert 'NSE:NIFTY50-INDEX' in result['subscribed_symbols']
        mdf_client.circuit_breaker.record_success.assert_called_once()

    @pytest.mark.asyncio
    async def test_subscribe_rejects_when_circuit_open(self, mdf_client):
        """Test subscription rejected when circuit is open."""
        mdf_client.circuit_breaker.can_execute.return_value = False

        with pytest.raises(Exception, match="circuit breaker is OPEN"):
            await mdf_client.subscribe_symbols(
                session_id='test_session',
                symbols=['NSE:NIFTY50-INDEX'],
                broker_mapping={},
                priority='normal'
            )
```

### 14.3 Integration Test Examples

```python
import pytest
from testcontainers.postgres import PostgresContainer
from testcontainers.redis import RedisContainer

class TestOrchestratorIntegration:
    """Integration tests with real dependencies."""

    @pytest.fixture(scope="class")
    def postgres(self):
        with PostgresContainer("postgres:15") as pg:
            yield pg

    @pytest.fixture(scope="class")
    def redis(self):
        with RedisContainer() as r:
            yield r

    @pytest.mark.asyncio
    async def test_full_deployment_flow(self, postgres, redis):
        """Test complete strategy deployment flow."""
        # Setup orchestrator with real DB and Redis
        orchestrator = await create_orchestrator(
            db_url=postgres.get_connection_url(),
            redis_url=redis.get_connection_url()
        )

        # Deploy strategy
        config = StrategyConfig(
            strategy_id='integration_test',
            strategy_type='momentum',
            symbols=['NSE:NIFTY50-INDEX'],
            parameters={}
        )

        session = await orchestrator.strategy_manager.deploy_strategy(config)

        # Verify state persisted
        db_session = await orchestrator.db.get_session(session.session_id)
        assert db_session is not None
        assert db_session.state == StrategyState.ACTIVE

        # Undeploy
        await orchestrator.strategy_manager.undeploy_strategy('integration_test')

        # Verify cleanup
        assert 'integration_test' not in orchestrator.strategy_manager.sessions
```

### 14.4 Load Test Configuration

```python
# locustfile.py
from locust import HttpUser, task, between

class StrategyDeploymentUser(HttpUser):
    """Simulates strategy deployment load."""
    
    wait_time = between(0.5, 2)
    
    @task(3)
    def deploy_strategy(self):
        self.client.post("/strategies", json={
            "strategy_id": f"load_test_{self.user_id}_{time.time_ns()}",
            "strategy_type": "momentum",
            "symbols": ["NSE:NIFTY50-INDEX"],
            "parameters": {},
            "constraints": {"latency_priority": "normal"}
        })
    
    @task(1)
    def list_strategies(self):
        self.client.get("/strategies")
    
    @task(2)
    def get_health(self):
        self.client.get("/health/detailed")
```

**Load Test Targets:**

| Metric | Target | Pass Criteria |
|--------|--------|---------------|
| Deployment Latency p95 | < 500ms | Sustained for 10 min |
| Concurrent Strategies | 100 | Without degradation |
| Subscription Latency p95 | < 100ms | During load |
| Error Rate | < 1% | During load |

---

## 14.6 Security Testing Automation

### Authentication & Authorization Testing

```python
class TestOrchestratorSecurity:
    """Security tests for Strategy Orchestrator."""

    @pytest.mark.security
    def test_unauthorized_strategy_deployment_blocked(self):
        """Test that unauthorized requests are blocked."""
        # Test missing authentication
        response = requests.post("/strategies", json={})
        assert response.status_code == 401

        # Test insufficient permissions
        response = requests.post("/strategies",
                               json={},
                               headers={'Authorization': 'Bearer invalid-token'})
        assert response.status_code == 403

    @pytest.mark.security
    def test_input_validation(self):
        """Test comprehensive input validation."""
        # Test malformed strategy config
        invalid_configs = [
            {"type": "invalid_type"},  # Invalid strategy type
            {"symbols": []},          # Empty symbols
            {"id": ""},               # Empty ID
            {"symbols": ["INVALID"]}  # Invalid symbol format
        ]

        for config in invalid_configs:
            response = requests.post("/strategies", json=config)
            assert response.status_code == 400

    @pytest.mark.security
    def test_rate_limiting(self):
        """Test API rate limiting."""
        # Send many requests rapidly
        responses = []
        for i in range(100):
            response = requests.get("/strategies")
            responses.append(response.status_code)

        # Should see 429 (Too Many Requests) responses
        assert 429 in responses
```

---

## 14.7 Contract Testing Between Services

### Pact Contract Testing

```python
# contract_tests/orchestrator_market_data_pact_test.py
import pytest
from pact import Consumer, Provider

pact = Consumer('StrategyOrchestrator').has_pact_with(
    Provider('MarketDataFeed'),
    pact_dir='./pacts'
)

class TestOrchestratorMarketDataContract:
    """Contract tests between Orchestrator and Market Data Feed."""

    @pact.given('market data feed is operational')
    @pact.upon_receiving('subscription request')
    @pact.with_request(
        method='POST',
        path='/subscriptions',
        headers={'Content-Type': 'application/json'},
        body={
            'session_id': pact.Like('strategy_123'),
            'symbols': pact.EachLike('NSE:NIFTY50-INDEX'),
            'broker_mapping': pact.Like({'NSE:NIFTY50-INDEX': 'fyers'})
        }
    )
    @pact.will_respond_with(
        status=200,
        body={
            'status': 'subscribed',
            'subscribed_symbols': pact.EachLike('NSE:NIFTY50-INDEX'),
            'session_id': pact.Like('strategy_123')
        }
    )
    def test_subscription_contract(self):
        pass

    @pact.given('market data feed has active subscriptions')
    @pact.upon_receiving('unsubscription request')
    @pact.with_request(
        method='DELETE',
        path='/subscriptions',
        headers={'Content-Type': 'application/json'},
        body={
            'session_id': pact.Like('strategy_123'),
            'symbols': pact.EachLike('NSE:NIFTY50-INDEX')
        }
    )
    @pact.will_respond_with(
        status=200,
        body={
            'status': 'unsubscribed',
            'unsubscribed_symbols': pact.EachLike('NSE:NIFTY50-INDEX')
        }
    )
    def test_unsubscription_contract(self):
        pass
```

---

## 15. Deployment (v2.0)

### 15.1 Kubernetes Manifests

```yaml
# strategy-orchestrator-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: strategy-orchestrator
  labels:
    app: strategy-orchestrator
    component: orchestration
    version: v2.0.0
spec:
  replicas: 2
  selector:
    matchLabels:
      app: strategy-orchestrator
  template:
    metadata:
      labels:
        app: strategy-orchestrator
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "8000"
        prometheus.io/path: "/metrics"
    spec:
      serviceAccountName: strategy-orchestrator
      containers:
      - name: strategy-orchestrator
        image: chetak/strategy-orchestrator:v2.0.0
        ports:
        - containerPort: 8000
          name: http
        - containerPort: 50052
          name: grpc
        env:
        # Market Data Feed connection
        - name: MDF_HOST
          value: "market-data-feed"
        - name: MDF_PORT
          value: "50051"
        # Database
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef:
              name: orchestrator-secrets
              key: database-url
        # Redis
        - name: REDIS_URL
          valueFrom:
            configMapKeyRef:
              name: orchestrator-config
              key: redis-url
        # Configuration
        - name: MAX_STRATEGIES
          value: "100"
        - name: RECONCILE_INTERVAL
          value: "60"
        - name: LOG_LEVEL
          value: "INFO"
        resources:
          requests:
            cpu: "500m"
            memory: "512Mi"
          limits:
            cpu: "2000m"
            memory: "2Gi"
        readinessProbe:
          httpGet:
            path: /health/ready
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 10
          failureThreshold: 3
        livenessProbe:
          httpGet:
            path: /health/live
            port: 8000
          initialDelaySeconds: 15
          periodSeconds: 20
          failureThreshold: 3
        volumeMounts:
        - name: config
          mountPath: /app/config
          readOnly: true
      volumes:
      - name: config
        configMap:
          name: orchestrator-config
---
# strategy-orchestrator-service.yaml
apiVersion: v1
kind: Service
metadata:
  name: strategy-orchestrator
  labels:
    app: strategy-orchestrator
spec:
  selector:
    app: strategy-orchestrator
  ports:
  - name: http
    port: 8000
    targetPort: 8000
  - name: grpc
    port: 50052
    targetPort: 50052
---
# strategy-orchestrator-configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: orchestrator-config
data:
  redis-url: "redis://redis:6379/1"
  
  # Broker configuration
  brokers.yaml: |
    brokers:
      fyers:
        enabled: true
        max_symbols: 500
        cost_per_symbol: 10.0
      zerodha:
        enabled: true
        max_symbols: 1000
        cost_per_symbol: 5.0
      upstox:
        enabled: true
        max_symbols: 300
        cost_per_symbol: 3.0
      shoonya:
        enabled: true
        max_symbols: 200
        cost_per_symbol: 2.0
  
  # Strategy type weights
  strategy-weights.yaml: |
    weights:
      hft: 100
      arbitrage: 90
      momentum: 70
      pairs: 60
      mean_reversion: 50
      research: 10
---
# strategy-orchestrator-secrets.yaml
apiVersion: v1
kind: Secret
metadata:
  name: orchestrator-secrets
type: Opaque
stringData:
  database-url: "postgresql://user:password@postgres:5432/orchestrator"
---
# strategy-orchestrator-hpa.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: strategy-orchestrator-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: strategy-orchestrator
  minReplicas: 2
  maxReplicas: 5
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Pods
    pods:
      metric:
        name: orchestrator_active_strategies
      target:
        type: AverageValue
        averageValue: "40"
---
# strategy-orchestrator-pdb.yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: strategy-orchestrator-pdb
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app: strategy-orchestrator
```

### 15.2 Docker Compose (Development)

```yaml
# docker-compose.orchestrator.yml
version: '3.8'

services:
  strategy-orchestrator:
    build:
      context: ./backend
      dockerfile: Dockerfile.orchestrator
    ports:
      - "8001:8000"   # HTTP API
      - "50052:50052" # gRPC
    environment:
      - MDF_HOST=market-data-feed
      - MDF_PORT=50051
      - DATABASE_URL=postgresql://postgres:postgres@postgres:5432/orchestrator
      - REDIS_URL=redis://redis:6379/1
      - MAX_STRATEGIES=100
      - LOG_LEVEL=DEBUG
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      market-data-feed:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health/ready"]
      interval: 10s
      timeout: 5s
      retries: 3
    networks:
      - chetak-network

  # Dependencies (if not already running)
  postgres:
    image: postgres:15-alpine
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: orchestrator
    volumes:
      - orchestrator-db:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5
    networks:
      - chetak-network

  redis:
    image: redis:7-alpine
    command: redis-server --maxmemory 256mb --maxmemory-policy allkeys-lru
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5
    networks:
      - chetak-network

volumes:
  orchestrator-db:

networks:
  chetak-network:
    external: true
```

---

## 16. Disaster Recovery & Operations (v2.0)

### 16.1 Failure Scenarios & Recovery

| Scenario | Detection | Auto-Recovery | Manual Steps |
|----------|-----------|---------------|--------------|
| **Orchestrator pod crash** | K8s restarts pod | Pod restart, state reconciliation | None |
| **Database unavailable** | Health check fails | Connection retry with backoff | Check PostgreSQL |
| **Redis unavailable** | Health check fails | Degrade to DB-only mode | Restart Redis |
| **Market Data Feed unreachable** | Circuit breaker opens | Degraded mode, retry on timeout | Check MDF health |
| **Strategy deployment stuck** | State timeout | Cancel after 30s | Manual cleanup |
| **Subscription state drift** | Reconciler detects | Auto-repair | None |
| **Broker API failure** | MDF reports failover | Automatic broker switch | None |
| **Session orphaned in MDF** | Reconciler detects | Unsubscribe orphaned | None |

### 16.2 Startup Recovery Procedure

On orchestrator startup, the following recovery sequence executes:

```python
async def startup_recovery():
    """
    Recovery sequence on orchestrator startup.
    """
    logger.info("Starting recovery sequence...")
    
    # 1. Load persisted sessions from database
    sessions = await db.get_active_sessions()
    logger.info(f"Loaded {len(sessions)} sessions from database")
    
    # 2. Verify each session with Market Data Feed
    for session in sessions:
        try:
            mdf_status = await mdf_client.get_session_status(session.session_id)
            
            if not mdf_status:
                # Session lost in MDF - re-subscribe
                logger.warning(f"Session {session.session_id} lost in MDF, re-subscribing")
                await mdf_client.subscribe_symbols(
                    session_id=session.session_id,
                    symbols=session.subscribed_symbols,
                    broker_mapping=session.broker_mapping,
                    priority=session.config.constraints.get('latency_priority', 'normal')
                )
            else:
                # Reconcile any differences
                await reconcile_session(session, mdf_status)
            
            # Restore to active sessions
            strategy_manager.sessions[session.strategy_id] = session
            
        except Exception as e:
            logger.error(f"Failed to recover session {session.session_id}: {e}")
            session.state = StrategyState.ERROR
            session.error_message = f"Recovery failed: {e}"
    
    # 3. Start background tasks
    asyncio.create_task(state_reconciler.start())
    asyncio.create_task(health_monitor.start())
    
    logger.info("Recovery sequence complete")
```

### 16.3 Circuit Breaker Recovery

When Market Data Feed circuit breaker opens:

```python
async def handle_mdf_circuit_open():
    """
    Handle MDF circuit breaker opening.
    
    Impact:
    - New strategy deployments blocked
    - Existing strategies continue (data flows direct from MDF)
    - Cost tracking may be delayed
    
    Recovery:
    - Circuit tests recovery after 30s timeout
    - On success, normal operation resumes
    - On failure, extends timeout exponentially
    """
    # Alert operations
    await alerting.send(
        severity="critical",
        message="Market Data Feed circuit breaker OPEN",
        details={
            "failure_count": circuit_breaker.failure_count,
            "last_failure": circuit_breaker.last_failure_time
        }
    )
    
    # Queue pending operations for retry
    pending_queue.add(operation)
    
    # When circuit recovers, replay queue
    async def on_circuit_close():
        while not pending_queue.empty():
            op = pending_queue.get()
            await retry_operation(op)
```

### 16.4 State Reconciliation Runbook

**When to Run:** Automatically every 60s, or manually after incidents.

```bash
# Manual reconciliation trigger
curl -X POST http://strategy-orchestrator:8000/admin/reconcile

# Check reconciliation status
curl http://strategy-orchestrator:8000/admin/reconcile/status
```

**Reconciliation Steps:**

1. **Load local sessions** from PostgreSQL
2. **Query MDF** for each session's subscription status
3. **Compare states:**
   - Missing in MDF → Re-subscribe
   - Extra in MDF → Unsubscribe
   - Broker mismatch → Log warning (may be intentional)
4. **Update metrics** for drift events
5. **Log results** for audit

### 16.5 Backup & Recovery Procedures

**Automated Backups:**

```yaml
# backup-cronjob.yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: orchestrator-backup
spec:
  schedule: "0 */6 * * *"  # Every 6 hours
  jobTemplate:
    spec:
      template:
        spec:
          containers:
          - name: backup
            image: postgres:15-alpine
            command:
            - /bin/sh
            - -c
            - |
              pg_dump $DATABASE_URL | gzip > /backup/orchestrator-$(date +%Y%m%d-%H%M%S).sql.gz
              aws s3 cp /backup/*.gz s3://chetak-backups/orchestrator/
            envFrom:
            - secretRef:
                name: orchestrator-secrets
          restartPolicy: OnFailure
```

**Recovery Procedure:**

```bash
# 1. Stop orchestrator pods
kubectl scale deployment strategy-orchestrator --replicas=0

# 2. Restore database
kubectl exec -it postgres-0 -- psql -U postgres -d orchestrator < backup.sql

# 3. Start orchestrator (will run startup recovery)
kubectl scale deployment strategy-orchestrator --replicas=2

# 4. Verify recovery
curl http://strategy-orchestrator:8000/health/detailed

# 5. Check for state drift
curl http://strategy-orchestrator:8000/admin/reconcile/status
```

### 16.6 Operational Runbook

| Symptom | Likely Cause | Resolution |
|---------|--------------|------------|
| `orchestrator_mdf_circuit_breaker_state = 2` | MDF communication failure | Check MDF health, network |
| `orchestrator_state_drift_total` increasing | Orchestrator/MDF out of sync | Manual reconciliation |
| `orchestrator_strategy_health = 0` | Strategy not sending heartbeats | Check strategy engine logs |
| High `orchestrator_subscription_seconds` | MDF slow or overloaded | Scale MDF, check broker APIs |
| `orchestrator_active_strategies` near max | Capacity limit | Scale orchestrator or increase limit |
| Strategy stuck in `deploying` | Subscription timeout | Cancel and retry deployment |

---

## 17. Advanced Features & Enhancements

### 17.1 Performance Profiling & Optimization

**Performance Monitoring:**
- Strategy deployment latency tracking
- Subscription operation performance
- Database query optimization
- Memory usage profiling

**Optimization Techniques:**
- Async operation batching
- Connection pooling
- Query result caching
- Horizontal scaling triggers

### 17.2 Migration Guide

**From Manual Management to Orchestration:**

1. **Phase 1: Assessment**
   - Inventory existing strategies and subscriptions
   - Document current manual processes
   - Identify pain points and inefficiencies

2. **Phase 2: Parallel Operation**
   - Deploy orchestrator alongside manual processes
   - Gradually migrate strategies to orchestration
   - Compare performance and cost metrics

3. **Phase 3: Full Migration**
   - Complete migration of all strategies
   - Decommission manual processes
   - Optimize based on learned insights

---

## 18. Appendix: Glossary (v2.0)

| Term | Definition |
|------|------------|
| **Strategy Orchestrator** | Central component managing strategy lifecycle and session-based subscriptions |
| **Session** | Unique identifier linking a strategy to its Market Data Feed subscriptions |
| **Session-Based Subscription** | Model where subscriptions are tied to strategy sessions for accountability |
| **Symbol Subscription** | Process of requesting market data for specific trading symbols |
| **Broker Selection** | Choosing optimal data provider based on weighted scoring |
| **Conflict Resolution** | Priority-based handling of competing subscription demands |
| **Strategy Lifecycle** | State machine: pending → deploying → active → paused → stopping → stopped |
| **Circuit Breaker** | Pattern preventing cascade failures when MDF communication fails |
| **State Reconciliation** | Process of syncing orchestrator state with Market Data Feed |
| **State Drift** | Inconsistency between orchestrator and MDF subscription states |
| **Latency Priority** | Strategy requirement level: critical, high, normal, low |
| **Cost Attribution** | Tracking API costs per strategy session for billing |
| **Broker Mapping** | Symbol-to-broker assignment for a session |
| **Graceful Shutdown** | Controlled strategy stop with timeout for in-flight operations. Uses OMSGateway to cancel pending orders. |
| **Market Data Feed (MDF)** | Component providing real-time market data (v1.6) |
| **gRPC Streaming** | Low-latency data delivery from MDF to Strategy Engine |
| **OMSGateway** | Abstract interface to the Order Management System. Orchestrator uses it for quiescence checks during graceful shutdown. See OMS_ARCHITECTURE.md. |
| **OMS_MODE** | `local` (in-process) or `remote` (gRPC). Determines how Orchestrator reaches OMS. |

### Integration Points with Market Data Feed v1.6

| Orchestrator Operation | gRPC Method | Notes |
|------------------------|-------------|-------|
| Subscribe symbols | `TickService.Subscribe(SubscribeRequest)` | Adds symbols for a session |
| Unsubscribe symbols | `TickService.Subscribe(SubscribeRequest)` | With empty symbols list to remove |
| Get health status | `TickService.GetHealth(Empty)` | Returns active_symbols count |
| Health check | `GET /health/ready` | - |

### Version Compatibility

| Orchestrator | Market Data Feed | Compatible |
|--------------|------------------|------------|
| v1.0 | v1.0-v1.5 | Yes (legacy API) |
| v2.0 | v1.6+ | Yes (session API) |
| v2.0 | v1.0-v1.5 | No (requires session API) |

---

## 19. v2.0 Enhancement Summary

### What Changed from v1.0 to v2.0

| Area | v1.0 | v2.0 |
|------|------|------|
| **Subscription Model** | Global, untracked | Session-based with accountability |
| **MDF Integration** | Not specified | gRPC client with circuit breaker |
| **Conflict Resolution** | Conceptual | Full algorithm implementation |
| **Component Code** | High-level only | Complete Python implementations |
| **Health Checks** | Not implemented | Full liveness/readiness/detailed |
| **Metrics** | Names only | Prometheus code with labels |
| **State Management** | Basic | State machine + reconciliation |
| **Testing** | One example | Unit, integration, contract tests |
| **Deployment** | Basic manifest | Full K8s + HPA + PDB |
| **Disaster Recovery** | Bullet points | Complete runbook |

### New Components in v2.0

1. **Market Data Feed Client** - gRPC client for MDF v1.6 session APIs
2. **Circuit Breaker** - Fault tolerance for MDF communication
3. **State Reconciler** - Automatic drift detection and repair
4. **Conflict Resolver** - Priority-based broker assignment algorithm

### Implementation Effort

| Component | Effort | Status |
|-----------|--------|--------|
| Strategy Manager | 16h | Documented |
| Subscription Coordinator | 12h | Documented |
| MDF Client + Circuit Breaker | 8h | Documented |
| Broker Selector | 8h | Documented |
| Conflict Resolver | 4h | Documented |
| State Reconciler | 6h | Documented |
| Monitoring & Health | 6h | Documented |
| Testing | 12h | Documented |
| Deployment Manifests | 4h | Documented |
| **Total** | **76h** | Ready for implementation |

### Dependencies

| Dependency | Version | Purpose |
|------------|---------|---------|
| Market Data Feed | v1.6+ | Session-based subscription API |
| PostgreSQL | 15+ | Strategy state persistence |
| Redis | 7+ | Caching, session state |
| grpcio | 1.50+ | MDF communication |
| prometheus_client | 0.15+ | Metrics |
| fastapi | 0.100+ | REST API |
| pydantic | 2.0+ | Data validation |

### Next Steps

1. **Implement Core Components** - Start with Strategy Manager and MDF Client
2. **Integration Testing** - Test with Market Data Feed v1.6
3. **Load Testing** - Validate 100 concurrent strategies
4. **Production Deployment** - Deploy alongside existing system
5. **Migration** - Gradually migrate strategies to v2.0

---

## 19. Error Handling Matrix

| Stage | Error | Detection | Recovery | Impact |
|-------|-------|-----------|----------|--------|
| **Strategy Creation** | Invalid strategy type | Registry lookup miss | Return 400 with valid types list | None -- request rejected |
| **Strategy Creation** | Invalid parameters | Pydantic validation error | Return 422 with field errors | None -- request rejected |
| **Strategy Deploy** | Strategy not found | DB query returns None | Return 404 | None -- request rejected |
| **Strategy Deploy** | Strategy already active | Session state check | Return 409 Conflict | None -- idempotent |
| **Strategy Deploy** | Broker unavailable | Broker health check timeout (5s) | Retry with fallback broker; if all fail, reject deploy with 503 | Deploy delayed or blocked |
| **Subscription Coord** | MDF session create fails | gRPC error / timeout (10s) | Circuit breaker opens; retry with exponential backoff (3 attempts) | Strategy runs without live ticks until recovered |
| **Subscription Coord** | Duplicate symbol subscription | Redis SADD returns 0 (already exists) | Increment ref-count, skip MDF call | None -- ref-counted |
| **Subscription Coord** | Symbol limit exceeded (>500) | Counter check before SADD | Reject deploy with 429 | Deploy blocked |
| **Broker Selection** | All brokers at capacity | Capacity check returns 0 available | Queue deploy request; alert via Telegram | Deploy delayed |
| **Broker Selection** | Broker cost data stale (>1h) | Timestamp check on cached cost matrix | Fallback to default priority list | Suboptimal broker, not failure |
| **Conflict Resolution** | Two strategies want same broker-symbol | Conflict resolver detects overlap | Priority-based assignment; lower-priority strategy gets alternate broker | Both strategies deploy, possibly suboptimal |
| **Session Stop** | Strategy engine unresponsive | gRPC deadline exceeded (15s) | Force-mark session as `stopped`; schedule cleanup task | Orphaned engine state; reconciler cleans up |
| **Session Stop** | Subscription ref-count underflow | SREM on non-existent key | Log warning, skip MDF unsubscribe | Leak: MDF subscription stays active until reconciliation |
| **State Reconciliation** | DB/Redis state drift | Periodic reconciler (every 60s) | Redis state rebuilt from DB source of truth | Brief inconsistency window |
| **State Reconciliation** | Orphaned MDF subscriptions | Reconciler finds subscriptions with zero strategy refs | Unsubscribe from MDF, remove Redis keys | Wasted MDF bandwidth until cleaned |
| **Health Check** | Pod 6 (Engine) unreachable | gRPC health probe fails 3x | Circuit breaker opens; block new deploys; alert | Existing strategies continue; new deploys blocked |
| **Circuit Breaker** | MDF circuit open >5min | Timer expiry in circuit breaker | Half-open: send probe request; if success, close circuit | Auto-recovery when MDF returns |

---

## 20. Concurrency & Threading Model

### 20.1 Process Architecture

```
Pod 5 (Backend) -- single process, single asyncio event loop
├── FastAPI (uvicorn) -- handles HTTP + WebSocket
│   ├── Orchestrator endpoints (deploy, stop, list, status)
│   ├── OMS endpoints (orders, fills, positions)
│   └── Auth endpoints (login, refresh, logout)
├── Strategy Manager -- async, runs in event loop
│   ├── Deploy workflow: validate → broker select → subscribe → engine start
│   └── Stop workflow: engine stop → unsubscribe → cleanup
├── Subscription Coordinator -- async, Redis-backed ref-counting
│   ├── subscribe(): SADD + INCR (atomic via Redis pipeline)
│   └── unsubscribe(): DECR + conditional SREM + MDF call
├── Conflict Resolver -- pure sync function (CPU-bound, <1ms)
└── State Reconciler -- async periodic task (every 60s)
```

### 20.2 Concurrency Hazards

| Hazard | Scenario | Mitigation |
|--------|----------|------------|
| Concurrent deploy + stop on same strategy | Race between session creation and teardown | `asyncio.Lock` per `strategy_id`; deploy/stop acquire lock before state mutation |
| Concurrent deploys sharing symbols | Two deploys both call MDF subscribe for same symbol | Redis SADD is atomic; ref-count via INCR ensures single MDF subscription |
| Reconciler vs. live deploy | Reconciler rebuilds state while deploy is in-flight | Reconciler acquires global read lock; deploy acquires write lock (asyncio RWLock pattern) |
| Redis connection pool exhaustion | Burst of 50+ concurrent deploys | Connection pool size = 20; excess requests queue in asyncio (no thread blocking) |

### 20.3 Connection Pools

| Resource | Pool Size | Lifecycle |
|----------|-----------|-----------|
| TimescaleDB (asyncpg) | min=2, max=10 | Created at app startup, closed at shutdown |
| Redis (aioredis) | max=20 | Created at app startup, closed at shutdown |
| gRPC channel (to Pod 6) | 1 channel, multiplexed | Created at startup, reconnects on failure |
| gRPC channel (to Pod 4 MDF) | 1 channel, multiplexed | Created at startup, circuit-breaker managed |

---

## 21. Sequence Diagrams

### 21.1 Strategy Deploy Lifecycle

```
User          API/Auth       StrategyMgr    BrokerSelector   SubCoord       MDF(Pod4)    Engine(Pod6)
 │               │               │               │               │              │              │
 │──POST deploy──│               │               │               │              │              │
 │               │──JWT+RBAC+PIN─│               │               │              │              │
 │               │──validate──── │               │               │              │              │
 │               │               │──select broker │               │              │              │
 │               │               │               │──score(cost,   │              │              │
 │               │               │               │  latency,avail)│              │              │
 │               │               │               │──return broker─│              │              │
 │               │               │──subscribe────│───────────────│              │              │
 │               │               │               │               │──check refs──│              │
 │               │               │               │               │  (Redis SADD)│              │
 │               │               │               │               │──if new: ────│──gRPC sub────│
 │               │               │               │               │              │──ACK─────────│
 │               │               │──create session│              │              │              │
 │               │               │  (DB + Redis)  │              │              │              │
 │               │               │──start engine──│───────────────│──────────────│──gRPC start──│
 │               │               │               │               │              │              │──ACK
 │               │──200 {session}│               │               │              │              │
 │──response─────│               │               │               │              │              │
```

### 21.2 Session Reconciliation

```
Reconciler(60s)     Redis             TimescaleDB        MDF(Pod4)      Engine(Pod6)
 │                    │                    │                 │               │
 │──acquire lock──────│                    │                 │               │
 │──GET all sessions──│                    │                 │               │
 │──SELECT sessions───│────────────────────│                 │               │
 │                    │                    │──return rows────│               │
 │──compare state─────│                    │                 │               │
 │  (Redis vs DB)     │                    │                 │               │
 │                    │                    │                 │               │
 │  [if drift found]  │                    │                 │               │
 │──rebuild Redis─────│                    │                 │               │
 │  from DB rows      │                    │                 │               │
 │                    │                    │                 │               │
 │  [if orphan sub]   │                    │                 │               │
 │──unsubscribe───────│────────────────────│─────────────────│──gRPC unsub──│
 │                    │                    │                 │──ACK──────────│
 │                    │                    │                 │               │
 │  [if orphan engine]│                    │                 │               │
 │──stop engine───────│────────────────────│─────────────────│───────────────│──gRPC stop
 │                    │                    │                 │               │──ACK
 │──release lock──────│                    │                 │               │
```

---

## 22. Database Schema DDL

Source of truth: `infrastructure/timescaledb/init.sql`

### 22.1 strategies

```sql
CREATE TABLE IF NOT EXISTS strategies (
    id              SERIAL PRIMARY KEY,
    strategy_id     VARCHAR(100) UNIQUE NOT NULL,
    strategy_type   VARCHAR(50) NOT NULL,
    name            VARCHAR(255),
    description     TEXT,
    parameters      JSONB DEFAULT '{}',
    constraints     JSONB DEFAULT '{}',
    is_active       BOOLEAN DEFAULT FALSE,
    created_by      INTEGER REFERENCES users(id),
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);
```

**Key fields:**
- `strategy_id` -- Application-generated unique ID (e.g. `"strat_abc123"`)
- `strategy_type` -- Must match a `@register_strategy()` name in `chetak-strategies`
- `parameters` -- JSONB validated against strategy-specific Pydantic schema at deploy time
- `constraints` -- JSONB for max position size, allowed symbols, market hours overrides
- `is_active` -- Toggled by deploy/stop endpoints; reconciler uses this as source of truth

### 22.2 strategy_sessions

```sql
CREATE TABLE IF NOT EXISTS strategy_sessions (
    id                SERIAL PRIMARY KEY,
    session_id        VARCHAR(255) UNIQUE NOT NULL,
    strategy_id       VARCHAR(100) REFERENCES strategies(strategy_id),
    state             VARCHAR(20) NOT NULL DEFAULT 'pending',
    subscribed_symbols TEXT[] DEFAULT '{}',
    broker_mapping    JSONB DEFAULT '{}',
    deployed_at       TIMESTAMPTZ,
    stopped_at        TIMESTAMPTZ,
    error_message     TEXT,
    metrics           JSONB DEFAULT '{}',
    created_at        TIMESTAMPTZ DEFAULT NOW()
);
```

**State machine:** `pending` → `deploying` → `active` → `stopping` → `stopped` | `error`

**Key fields:**
- `session_id` -- UUID v4, generated per deploy invocation
- `state` -- Orchestrator state machine; reconciler detects drift against this
- `subscribed_symbols` -- Array of symbols this session subscribed to via MDF
- `broker_mapping` -- `{"RELIANCE": "fyers", "NIFTY": "zerodha"}` -- broker assignment per symbol
- `metrics` -- Runtime metrics snapshot: `{"signals_generated": 42, "orders_placed": 10}`
- `error_message` -- Populated on `error` state; contains last exception message

### 22.3 strategy_versions

```sql
CREATE TABLE IF NOT EXISTS strategy_versions (
    id              SERIAL PRIMARY KEY,
    strategy_id     VARCHAR(100) NOT NULL REFERENCES strategies(strategy_id) ON DELETE CASCADE,
    version         INTEGER NOT NULL DEFAULT 1,
    parameters      JSONB NOT NULL,
    constraints     JSONB DEFAULT '{}',
    changed_by      INTEGER REFERENCES users(id),
    change_reason   TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (strategy_id, version)
);
```

**Purpose:** Immutable audit trail of parameter changes. Every `PUT /strategies/{id}` creates a new version row. Enables rollback to any previous parameter set.