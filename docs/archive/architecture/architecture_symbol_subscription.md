# Deep Architecture: Symbol Subscription Lifecycle & Broker Roles

In an automated trading system, determining *what* market data endpoints to open is a highly dynamic problem. Strategy A might need `NIFTY` and `RELIANCE` on Monday, but on Tuesday Strategy B might need `BANKNIFTY` and `TCS`.

Chetak solves this using a **Ref-Counted, Multi-Tiered Aggregation Architecture**. This document details the complete end-to-end lifecycle of a symbol subscription, how broker boundaries are enforced, and how the system dynamically handles edge-case errors without crashing.

---

## 1. The Subscription Lifecycle (Bottom-Up)

The process begins at the lowest level (the Strategy) and works its way up to the highest level (the Broker WebSocket).

### Tier 1: The Request (Strategy Engine / Frontend)
- **Strategies**: Every trading algorithm written in Chetak implements a `get_active_symbols()` hook. At `09:10 IST` (Pre-Open), the `DailyOrchestrator` sweeps through all 100+ deployed strategies and collects every requested symbol (e.g., `["NSE:RELIANCE-EQ", "NSE:TCS-EQ"]`).
- **UI Widgets**: A user opening a chart on the frontend triggers an API call stating: "Widget 4022 needs `NSE:RELIANCE-EQ`."

### Tier 2: The Aggregator (SubscriptionCoordinator)
If 5 strategies and 3 UI widgets all request `RELIANCE`, we must not send 8 identical WebSocket subscriptions to the broker. 
The backend uses a `SubscriptionCoordinator` built on a **Redis pipeline**:
- It uses `SADD sub:sym:NSE:RELIANCE-EQ strategy_id_1` to add a reference count.
- If the Redis cardinality (`SCARD`) jumps from `0 -> 1`, it recognizes a *net-new* subscription intent.
- It batches this net-new intent and sends a gRPC `Subscribe()` call to the Feed Processor (Pod 4).
- *Safety Feature*: If Widget 4022 closes, the coordinator performs an `SREM` (remove). Only when the reference count hits exactly `0` does it send an `Unsubscribe()` to Pod 4, ensuring the active strategies are not starved of data.

### Tier 3: The Load Balancer (BrokerConnectionManager)
Pod 4 (The Scout Engine) receives a gRPC request: `Subscribe(["NSE:RELIANCE-EQ", "NSE:INFY-EQ"])`.

It passes this immediately to the **ConnectionManager**, which possesses the system's most powerful networking feature: **Broker Load Balancing**.
- If Zerodha accepts a maximum of 3000 symbols per WebSocket, but the system needs 4500 symbols:
- The ConnectionManager calculates the active health of all registered adapters (e.g., Zerodha, Upstox, Fyers).
- It `chunks` the canonical symbol list iteratively, dispatching sub-lists to healthy brokers in a round-robin format, ensuring no single broker's WebSocket constraints are breached.

### Tier 4: The Translation Boundary (BrokerAdapters)
When the `ZerodhaAdapter` is handed its chunk of the list:
- It looks up the master MDaaS Redis pipeline (populated at 06:00 AM).
- It translates `NSE:RELIANCE-EQ` to `738561`.
- It builds a JSON payload and transmits it over the TCP socket to the broker servers.

```mermaid
graph TD
    S1[Strategy A: Needs RELIANCE] --> Agg(SubscriptionCoordinator \n Redis Ref-Count)
    S2[Strategy B: Needs RELIANCE] --> Agg
    UB[UI Chart: Needs RELIANCE] --> Agg
    
    Agg -->|Ref Count > 0| gRPC[gRPC Subscribe: NSE:RELIANCE-EQ]
    gRPC --> Scout(Feed Processor)
    
    Scout --> CM[Broker Connection Manager]
    CM --> ZA[Zerodha Adapter]
    CM -.-> UA[Upstox Adapter]
    
    ZA -->|Lookup MDaaS| Token{Token: 738561}
    Token --> Broker[Zerodha WebSocket API]
```

---

## 2. Broker Error Scenarios & System Resilience

When pushing limits across remote broker connections, several networking and validation errors organically occur. Chetak abstracts these forcefully to keep the engine healthy.

### Scenario A: `max_subscriptions_exceeded`
- **Broker Rule**: Some brokers violently kill the WebSocket connection if you subscribe to 3001 symbols when the limit is 3000.
- **System Defense**: The `BrokerConnectionManager` statically knows the `MAX_TOKENS` per provider. Once a provider hits capacity, the CM bypasses it and routes the spillover symbols to the next configured broker API.

### Scenario B: `invalid_token` / Stale Symbols
- **Trigger**: Strategy requests an option contract that expired yesterday.
- **Broker Response**: The broker WS silently drops the single bad token, but accepts the rest.
- **System Defense**: The Broker Adapter layer logs `[zerodha] No instrument token for NIFTY24APR22000CE`. The tick stream is undisturbed. The Strategy Engine, however, expects data. After a 60-second `heartbeat` timeout, the Engine's Tick Consumer will flag the symbol as `STALE`, raising an alert for the strategy developer that their expected data is failing to arrive.

### Scenario C: Unplanned API Disconnect / Rate Limit
- **Trigger**: Zerodha kills the API connection mid-day due to a server crash.
- **System Defense**: `BrokerConnectionManager._on_close()` executes. It marks Zerodha as `DISCONNECTED`. It takes the entire master list of symbols that Zerodha was responsible for, and immediately resubmits them to the `UpstoxAdapter` using the exact same canonical strings. The failover is hitless (sub-second) due to the MDaaS token caching.

---

## 3. Platform Capabilities & Identified Feature Gaps

The current Chetak framework provides a robust **L1 (Market Data)** abstraction layer, capable of zero-downtime multi-broker ingestion.

However, based on deep institutional research, **three significant capability gaps exist in the current architecture** that should be roadmap targets:

### Gap 1: Depth / L2 State Subscriptions
Currently, `Zerodha.set_mode(MODE_FULL)` requests Order Book depth alongside trades. However, if a strategy only needs 1-minute basic candles (LTP), requesting `MODE_FULL` wastes 70% of network bandwidth. 
**Missing Feature**: The `Subscribe()` gRPC interface needs an enum parameter: `L1_TRADES_ONLY` vs `L2_ORDERBOOK`, allowing the `SubscriptionCoordinator` to negotiate lower bandwidth modes with brokers dynamically.

### Gap 2: Snapshot vs. Streaming Reconciliation
If a connection drops at 14:00 and reconnects at 14:01, `Sequence Gaps` occur. The Feed Processor detects this, but it currently relies solely on waiting for the *next* tick. 
**Missing Feature**: The adapters require an out-of-band REST `HTTP GET /quote` method to fetch an immediate snapshot block of the dropped minute to reconcile the in-memory candlestick builders before relying purely on the WS stream again.

### Gap 3: Broker Market-Making Restrictions (Self-Trade)
If Strategy A (Zerodha account) places a Limit Buy at ₹100, and Strategy B (Upstox account) places a Limit Sell at ₹100, they might cross the spread. SEBI prohibits Self-Matching (Wash Trading). We do not have OMS-level cross-account self-match prevention enabled.
**Missing Feature**: The `PreTradeValidator` requires an in-memory Order Book replica of all *internal* unexecuted limit orders across all strategies to actively reject self-crossing orders before they hit the exchange.
