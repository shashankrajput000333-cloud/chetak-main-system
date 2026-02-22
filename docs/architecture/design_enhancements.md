# Chetak Trading Platform: Design Enhancement Proposals

This document outlines architectural and design enhancements for the Chetak Trading Platform, addressing critical gaps identified during the Phase 1 and 2 audits. These changes focus on scalability, global market extensibility, and system hardening.

## 1. Centralized Identity & Session Service
**Problem**: Each pod/broker-adapter manages its own authentication, leading to redundant logins, "unbalanced" session tokens, and potential rate-limiting by brokers.

**Proposed Solution**: Implement a dedicated **Identity-Service** that acts as the single source of truth for all broker credentials and active sessions.

```mermaid
graph TD
    subgraph "Infrastructure"
        DB[(PostgreSQL)]
        RD[(Redis)]
    end
    subgraph "Identity-Service"
        Auth[Auth Handler]
        Refresher[Token Refresher]
    end
    Pod1[Feed Processor]
    Pod5[OMS]
    
    Auth --> DB
    Refresher --> Auth
    Auth --> RD
    Pod1 -- Fetch/Lease Token --> Auth
    Pod5 -- Fetch/Lease Token --> Auth
```

*   **Leasing Mechanism**: Components "lease" a token for a specific duration. The service handles proactive refreshing (60 mins before expiry) via a background worker.
*   **Rate Limit Protection**: Centralized orchestration prevents multiple pods from slamming the broker's login API simultaneously during a system-wide reboot.

## 2. Master Data & Instrument Orchestrator
**Problem**: Instrument metadata (lot sizes, tick sizes, tokens) is currently fragmented or missing a central management utility.

**Proposed Solution**: Create a **Master-Data-as-a-Service (MDaaS)** pipeline that runs daily at 08:30 IST.

*   **Pipeline**:
    1.  **Ingestion**: Fetch CSV/JSON from NSE/BSE and Broker APIs (Zerodha, Fyers).
    2.  **Normalization**: Map varied symbols (e.g., `NSE:NIFTY24FEB21500CE`) to a canonical format.
    3.  **Persistence**: Update `market_data.instruments` table and sync to a Redis Hash for O(1) lookup by all pods.
*   **Adaptive Sync**: The Feed Processor should subscribe to a Redis Pub/Sub channel to receive dynamic lot-size or tick-size updates during market hours without requiring a restart.

## 3. Global Market & Crypto Extensibility
**Problem**: Hardcoded `IST` (UTC+5:30) and hardcoded market hours (09:15-15:30) prevent deployment in international markets (NYSE/NASDAQ) or Crypto (24/7).

**Proposed Solution**: Abstract the **MarketCalendar** as a pluggable component.

*   **Calendar API**:
    ```python
    class MarketCalendar:
        def is_open(self, timestamp: datetime) -> bool: ...
        def get_session_end(self, timestamp: datetime) -> datetime: ...
        def get_timezone(self) -> ZoneInfo: ...
    ```
*   **Implementation**: Create classes for `NSECalendar`, `NYSECalendar`, and `CryptoCalendar` (which always returns `True`). The `DailyOrchestrator` will load the calendar based on the strategy's market configuration.

## 4. Kafka Bus Hardening (Quant-Ready)
**Proposed Configuration for `aiokafka`**:

| Setting | Recommendation | Rationale |
| :--- | :--- | :--- |
| `acks` | `all` (Orders) / `1` (Ticks) | Balance durability for fills vs latency for market data. |
| `partitioner` | `Symbol-based` | (Already partially implemented) Ensures per-instrument ordering. |
| `compression` | `LZ4` | Best performance-to-compression ratio for small tick packets. |
| `enable.idempotence`| `True` | Prevents double-counting of fills during network retries. |

*   **AI Adaptive Buffering**: The `TieredDispatcher` should monitor Kafka `linger_ms` and automatically reduce it if tick spikes are detected, prioritizing latency over batch efficiency during volatile periods.

## 5. gRPC Connection Pooling & LifeCycle
**Problem**: The Strategy Engine recreates gRPC channels on symbol updates, causing "soft reconnect" overhead.

**Proposed Enhancement**:
*   **Dynamic Stream Management**: Update the `TickService` gRPC definition to include a bi-directional stream or a separate `UpdateSubscription` RPC call. This allows adding/removing symbols without tearing down the underlying TCP connection and SSL handshake.
*   **Deadman Switch**: Implement a persistent gRPC "heartbeat" tick that flows even if no market data is active, allowing the Strategy Engine to detect "Silent Feed Failure" within <500ms.

## 6. Precision Financial Math (System-Wide)
*   **Rule**: **Zero Floats for Money**.
*   **Implementation**: Use `Decimal` for all PnL, Drawdown, and Margin requirements.
*   **Indicator Engine**: Transition heavy `numpy` calculations (like OBV/VWAP) to fixed-point integer math where possible or ensure `float64` is strictly enforced to prevent rounding drifts over millions of ticks.

## 7. Position Manager: Automated Rectification
**Proposed Enhancement**:
*   Instead of just logging a "discrepancy" in a 5-minute poll, implement an **Auto-Correction Workflow**.
*   If a position discrepancy is found:
    1.  Place the strategy in `SAFE_MODE`.
    2.  Query full trade history for the day to find the missing fill.
    3.  "Synthetic Fill" injection into the local DB to match broker truth.
    4.  Resume strategy.
