# End-to-End Functional Correctness Audit

- [x] Understand Architecture and Tick to PnL Flow
- [x] Audit Market Data Feed (tick ingestion and processing)
- [x] Audit Strategy Engine (signal generation and alpha)
- [x] Audit Order Management System (execution and state)
- [x] Audit Risk Management and PnL calculation
- [x] Run Simulations / Tests to verify correctness and note errors
- [x] Document findings and corrective actions
- [x] Deep Dive Audit Phase 2:
    - [x] Signal Pipeline & Shared Indicators
    - [x] ML Adaptive Sizer & Safety Guards (Drift/Anomaly)
    - [x] Broker Normalization (Zerodha/Fyers/Upstox)
    - [x] Database Performance & TimescaleDB Optimization
    - [x] Strategic Recommendations (Architecture & Governance)
- [x] Design Enhancement Audit (Phase 3):
    - [x] Data Reconciliation & Gap Filling (Post-Market Jobs)
    - [x] Multi-Pod Broker Session Management (Centralized Auth)
    - [x] Smart/AI Subscription Management for Market Data
    - [x] Kafka Message Bus Hardening (Performance & Self-Healing)
    - [x] International & Crypto Extensibility (Market Calendar Abstraction)
    - [x] Precision Financial Math & gRPC Pooling
    - [x] Automated Symbol/Lot-Size Update Infrastructure

- [x] Phase 4: Implementation of Critical Stability Fixes
    - [x] Fix Broker Timestamp Inconsistency (Zerodha/Upstox)
    - [x] Resolve Projection Atomicity (Kafka Double-Posting)
    - [x] Unblock Auth Refresher (Async conversion)
    - [x] Fix Sizer Numerical Instability
    - [x] Patch Default Strategy Fallback & Warmup Corruptions

- [x] Phase 4b: Logic Flaw Fixes (#1–#20)
    - [x] Batch 1: Critical Engine Fixes
        - [x] #7 Load Shedding Skips MTM
        - [x] #8 Exit + Re-entry Same Tick
        - [x] #10 Emergency Squareoff Timeout
        - [x] #11 Fill Discard Without DLQ
    - [x] Batch 2: High-Severity Engine Fixes
        - [x] #12 Kill Switch Auto-Reset
        - [x] #13 Drawdown Ignores Unrealized PnL
        - [x] #20 Shutdown Fill Race
    - [x] Batch 3: Backend OMS Fixes
        - [x] #9 Idempotency Map Memory Leak
        - [x] #14 Empty OMS Reconciliation
    - [x] Batch 4: Orchestrator & Config Fixes
        - [x] #17 gRPC Consumer Leak (confirmed already handled)
        - [x] #19 Config Hot Reload No Validation

- [x] Phase 5: Implementation of Design Enhancements
    - [x] Deploy Centralized Identity & Session Service
    - [x] Implement MarketCalendar Abstraction (ABC + US + Crypto)
    - [x] Build Master Data Orchestrator (Instrument Sync)
    - [x] Harden Kafka Bus & gRPC Subscriptions
    - [x] Implement Decimal Precision Guards
    - [x] Build Position Auto-Rectifier
    - [x] Add gRPC Heartbeat Watchdog

- [x] Phase 6: Final Verification & System Hardening
    - [x] Wire all new module exports
    - [x] SEBI Compliance Audit (algo_id validation)
    - [x] Documentation of Final State (Walkthrough)

- [x] Phase 7: Wire New Modules Into System
    - [x] Wire IdentityService into engine boot + broker adapter reconnection
    - [x] Wire InstrumentSyncer into daily orchestrator pre-market
    - [x] Wire PositionRectifier into engine reconciliation loop
    - [x] Wire MarketCalendar ABC into daily orchestrator (replace hardcoded IST)
    - [x] Wire kafka_config into Kafka producer initialization
    - [x] Wire precision.py into position manager PnL calculations

- [x] Phase 8: Advanced Market Data & Risk Enhancements
    - [x] Gap 1: L1/L2 Subscription Toggles (Bandwidth Optimization)
        - [x] Update `tick_service.proto` to support SubscriptionMode enum (L1/L2)
        - [x] Update Feed Processor gRPC server to parse mode
        - [x] Update `BrokerConnectionManager` and `ZerodhaAdapter` to respect mode (`MODE_QUOTE` vs `MODE_FULL`)
    - [x] Gap 3: Broker Market-Making Restrictions (Self-Trade Prevention)
        - [x] Implement Wash Trade protection in `PreTradeValidator` mapping cross-strategy limit order books
    - [x] Capture Session Learnings & Update Project AI configs

- [x] Phase 9: Options Trading & Volatility Framework
    - [x] Setup `py_vollib_vectorized` to compute Black-Scholes Greeks (Delta, Gamma, Theta, Vega)
    - [x] Implement `VolatilitySurface` generator to track IV skew
    - [x] Define `OptionsStrategy` interface for delta-neutral and theta-decay management

- [x] Phase 10: Scalability & Reliability Features
    - [x] Implement Centralized Symbol Dictionary (Broker-Agnostic mapping)

- [x] Phase 11: Intraday Position Sync Resiliency
    - [x] Method 3: WebSocket Order Streams (Parse order updates from WS feed)
    - [x] Method 2: Broker Webhooks / Postbacks (Add callback endpoints in OMS API)
    - [x] Method 1: Python Intraday Polling (15-min `asyncio` sync loop in `DailyOrchestrator`)
    - [x] Sync technical documentation and architectures

- [ ] Phase 12: Pre-Trade Margin & Greek Portfolio Simulation
    - [x] Deep Research & Architectural Design for Portfolio Margin
    - [x] Audit OMS risk integration
    - [x] Draft Technical Specification Document
    - [x] Implement Greek/Span simulation validators
    - [x] Wiring and testing
