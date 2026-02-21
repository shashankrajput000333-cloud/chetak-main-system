# Architecture: Market Data Feed & Failover (Pod 4)

This document details how the **Feed Processor (`scout`)** handles market data ingestion, broker connectivity, resilience, and failover in the Chetak Trading Platform.

---

## 1. Multi-Broker Routing & Sync

The Feed Processor supports connecting to multiple Indian brokers simultaneously (Zerodha, Fyers, Upstox). This serves two purposes:
1. **Load Balancing**: Distributing symbol subscriptions across brokers to stay under Websocket limits (e.g., Zerodha allows up to 3000 symbols per connection).
2. **Redundancy**: If one broker goes down, we have code paths to failover.

### Connection Manager Architecture

The `BrokerConnectionManager` acts as the unified ingestion point. It spins up an adapter for each enabled broker (via `FEED_ZERODHA_ENABLED`, etc.) and injects a **single, shared `asyncio.Queue`** into all of them.

```mermaid
graph TD
    subgraph Brokers
        Z["Zerodha WebSocket"]
        F["Fyers WebSocket"]
        U["Upstox WebSocket"]
    end

    subgraph Feed Processor
        ZA["ZerodhaAdapter"]
        FA["FyersAdapter"]
        UA["UpstoxAdapter"]
        
        Q[("Unified tick_queue (Max: 10,000)")]
        
        Z -->|Proprietary Binary| ZA
        F -->|JSON Stream| FA
        U -->|Protobuf| UA
        
        ZA -->|NormalizedTick| Q
        FA -->|NormalizedTick| Q
        UA -->|NormalizedTick| Q
    end
    
    Q -->|Consume| Engine["OptimizedFeedProcessor (Validation)"]
```

### Symbol Subscription (Round Robin)

When the Strategy Engine requests a tick subscription (e.g., 200 symbols), the Connection Manager splits them evenly across all connected adapters in a round-robin fashion. This prevents any single broker from being overwhelmed.

---

## 2. In-Memory Validation & Sequence Tracking Ensure Quality

Raw ticks are dirty. Before a tick is dispatched to the Engine, it passes through the `OptimizedFeedProcessor` tick loop validators.

```mermaid
flowchart TD
    A[Tick pulled from Queue] --> B{Valid Price?}
    B -->|Price <= 0| Drop1[Drop & Log]
    B -->|Yes| C{Out of Order?}
    
    C -->|seq <= last_seq| Drop2[Drop Duplicate]
    C -->|seq == last_seq + 1| D[Accept]
    C -->|seq > last_seq + 1| E["Gap Detected!"]
    
    E --> F[Trigger Gap Recovery]
    F --> D
    
    D --> G{"Price Deviation > 20%?"}
    G -->|Yes| Drop3[Drop (Bad Print/Glitch)]
    G -->|No| H[Dispatch to Strategy Engine]
```

### Handled Edge Cases:
* **Out-of-Order Packets**: Network jitter causes T1 and T2 to arrive as T2, then T1. T1 is dropped as a duplicate because its sequence ID is older than T2.
* **Bad Prints / Glitches**: If a broker sends a 0 price, or a price that suddenly deviates by >20% from the last tick (impossible outside of circuit limits), the feed processor treats it as a glitch and drops it.
* **Sequence Gaps**: If we jump from sequence 10 to 15, we missed 4 ticks. `GAP_RECOVERY` is triggered to fetch the missing historical candles to ensure indicator MACD/EMA aren't corrupted by missing volume data.

---

## 3. Disconnects & System Fallbacks

The system handles both internal and external connectivity failures automatically.

### A. Broker Disconnects (Broker → Feed Processor)

If Zerodha's WebSocket unexpectedly closes:
1. The `ZerodhaAdapter`'s background reconnect loop kicks in immediately with exponential backoff.
2. Prior to reconnecting, it requests a fresh token from the `IdentityService` via its injected `credential_refresher`.
3. Once connected, the adapter auto-resubscribes to its assigned portion of the symbols.
4. **Data Loss**: Ticks are missed during the ~2 second disconnect. When the new feed resumes, it will trigger the Sequence Gap Recovery mentioned above to patch the missing data using historical REST APIs.

### B. Feed Processor Death (Feed Processor → Engine)

The Strategy Engine (Pod 6) consumes ticks via a persistent gRPC stream. If the Feed Processor itself crashes or takes too long to process (e.g., network partition):

1. **Heartbeat Watchdog**: The Engine expects a tick or a synthetic heartbeat ping every 5 seconds.
2. **Detection**: If `last_tick_age_ms > 5000`, the Engine's watchdog identifies a "Silent Feed Failure".
3. **Recovery**: 
   - The Engine drops the dead gRPC channel.
   - Puts strategies into *Safe Mode* (no new trades).
   - Loops a reconnect attempt to the Feed Processor.
   - Upon reconnection, triggers a full local indicator warmup to patch any missing market data.

```mermaid
sequenceDiagram
    participant Broker
    participant Scout as Feed Processor
    participant Brain as Strategy Engine
    participant Risk as PositionManager

    Scout->>Brain: gRPC tick stream
    Note over Broker,Scout: Broker WebSocket Dies
    Scout->>Scout: Reconnect loop triggered
    Note over Scout,Brain: Stream silent for 5 seconds
    Brain->>Brain: Watchdog triggers!
    Brain->>Risk: Strategies -> SAFE_MODE
    Broker-->>Scout: Reconnected
    Scout->>Brain: Ticks resume
    Brain->>Brain: Patch sequence gaps via API
    Brain->>Risk: Strategies -> ACTIVE
```

---

## 4. Multi-Path Dispatch (Why we send data 3 ways)

Once a tick is validated, it relies on `TieredDispatcher` to send the tick out. We use 3 separate protocols simultaneously for different consumers:

1. **gRPC (The Fast Path)**: Direct stream to the Strategy Engine. Low latency (~0.5ms). Used strictly for live strategy evaluation.
2. **Redis Pub/Sub (The Fanout Path)**: Broadcasts `tick:{symbol}`. Consumed by the Frontend Dashboard via websockets for live-updating UI charts.
3. **Kafka (The Audit Path)**: Writes to `market-data.ticks`. Slightly slower, but highly durable. Consumed by ML Workers for training, and Compliance Workers to maintain SEBI-compliant tick-level audit trails of market data at the time an order was placed.
