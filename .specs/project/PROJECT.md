# Chetak Trading Platform

**Vision:** Automated Indian equities/derivatives trading system with real-time market data, multi-strategy execution, risk management, and SEBI compliance — running as a self-hosted Docker stack.
**For:** Solo algo trader (Shashank) trading NSE equities and index options via Indian brokers (Fyers primary).
**Solves:** Manual trading replaced by systematic strategy execution with kill switches, position limits, and audit trails.

## Goals

- Run 11 registered strategies simultaneously with sub-second tick-to-order latency
- Enforce SEBI algo_id compliance on every order with OTR < 50 monitoring
- Survive broker disconnects, Kafka outages, and DB failures without data loss
- Paper-trade profitably before going live with real capital

## Tech Stack

**Core:** Python 3.12 (FastAPI, Celery) + TypeScript 5 (React 19, Vite 6) + TimescaleDB + Redis + Kafka

**Key dependencies:** asyncpg, aiokafka, grpcio, fyers-apiv3, prometheus-client, OpenTelemetry

## Scope

**v1 includes:**

- Docker-based deployment (15 containers, single host)
- Fyers broker integration (market data + order execution)
- 8 built-in strategies (RSI, MACD, Bollinger, VWAP, Supertrend, Stochastic + 2)
- OMS with 10-step guard chain (kill switch, risk, rate limiting, margin sim)
- Real-time monitoring (Prometheus + Grafana dashboards)
- React dashboard (positions, PnL, order history)
- Paper trading mode with simulated fills

**Explicitly out of scope:**

- Multi-host / Kubernetes deployment
- Additional brokers beyond Fyers (Zerodha, Upstox, Shoonya adapters exist but deferred)
- Options strategy implementations (OptionsStrategy base class exists, no concrete impls)
- ML model training pipeline (inference wired, training is manual)
- Multi-user / SaaS mode

## Constraints

- **Regulatory:** SEBI algo_id mandatory on all orders; OTR monitoring required
- **Market hours:** IST 09:15-15:30; all positions must square off by 15:30
- **Technical:** Single-host Docker Compose; no cloud dependencies for core trading
- **Broker:** Fyers API rate limits (10 orders/sec per app)
