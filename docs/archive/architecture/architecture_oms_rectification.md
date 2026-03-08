# Architecture: OMS, Order Glitches & Position Rectification

This document details how the **Backend OMS (`forge`)** and the **Strategy Engine (`brain`)** handle order state, gracefully manage broker rejections, and automatically correct desyncs between our system and the exchange.

---

## 1. OMS Order Flow & Glitch Protection

When a strategy fires a "BUY" signal, it travels over Redis to the OMS Gateway. The OMS is designed defensively—it assumes the network will drop packets and the broker will randomly reject orders.

```mermaid
sequenceDiagram
    participant SE as Strategy Engine
    participant OMS as OMS Gateway
    participant Map as Idempotency TTL Map
    participant BK as Broker API

    SE->>OMS: Redis LPUSH (OrderRequest)
    Note left of SE: Retry loop active
    OMS->>Map: Check idempotency_key
    
    alt is duplicate network retry?
        Map-->>OMS: Key Exists
        OMS-->>SE: OrderAck (Duplicate)
    else is new order?
        Map-->>OMS: Key New
        OMS->>OMSDatabase: Persist PENDING
        OMS->>BK: Place Order via REST API
        
        alt Broker Timeout/Glitch
            BK-->>OMS: HTTP 502 / Error
            OMS->>OMSDatabase: Mark Status = REJECTED
            OMS-->>SE: OrderAck (Broker Error)
            SE->>SE: Log & abandon trade
        else Broker Accepts
            BK-->>OMS: Order ID: 12345
            OMS->>OMSDatabase: Mark Status = OPEN
            OMS-->>SE: OrderAck (Accepted)
        end
    end
```

### Idempotency (The "Double Buy" Preventer)
If the Strategy Engine pushes an order to Redis but the network blips before it gets an Ack, the Engine will automatically retry.
The OMS uses an `OrderedDict` TTL Map (24-hour eviction) keyed by a unique UUID attached to the order. If it sees the same UUID twice, it drops the second request, preventing us from buying 2x the intended quantity during a network glitch.

### Broker Rejections & Rate Limits
If the broker rejects the order (e.g., Margin Exceeded, API Rate Limit hit, Exchange Closed):
1. The OMS catches the error string from the Broker SDK.
2. It persists the order as `REJECTED` in PostgreSQL (vital for SEBI audit logging).
3. It replies to the Engine via the Redis `OrderAck` queue.
4. The Engine's order publisher sees the rejection, alerts the UI, and the Strategy drops the intent.

---

## 2. Fill Processing & Missing Fills (DLQ)

Once an order is OPEN, we wait for the broker to send execution reports via their WebSocket.

1. The OMS listens for Fills.
2. It calculates slippage and average price.
3. It pushes an `OrderFill` event to Redis.
4. The Strategy Engine's `PositionManager` intercepts this and updates its internal math (via safe `Decimal` operations).

**What if the Engine crashes exactly as the fill arrives?**
The Engine's `fill_queue` consumer uses Dead-Letter Queuing (DLQ). If a fill throws an exception during processing, it is pushed to the `engine:fill_dlq` Redis stream. It is never silently dropped. An admin can replay the DLQ later.

---

## 3. Position Auto-Rectification (The Ultimate Safety Net)

Despite all protections, distributed systems fail. The Broker might execute a trade but fail to send the WebSocket fill notification. Now we have a **Split Brain**:
- Broker sees: +100 Reliance
- Our System sees: 0 Reliance

If left uncorrected, the strategy might buy 100 *again*, over-leveraging the account.

This is solved by `auto_rectifier.py`.

### How it Works

The `DailyOrchestrator` schedules reconciliation. Additionally, it runs anytime the Engine recovers from a crash. 

```mermaid
flowchart TD
    A[Start Rectification Job] --> B[Fetch Internal Positions]
    B --> C[Fetch Broker Net Positions via OMS API]
    C --> D{Compare Quantities}
    
    D -->|Match| E[All Good. Log success.]
    D -->|Mismatch found!| F[Lock Strategy: SAFE_MODE]
    
    F --> G[Calculate Difference]
    G --> H[Inject Synthetic Fill into PositionManager]
    H --> I[Log complete audit to 'rectification_log' stream]
    I --> J[Unlock Strategy: ACTIVE]
```

### Example Rectification Matrix

| Scenario | Broker Qty | Internal Qty | Diff | Rectifier Action |
|---|---|---|---|---|
| Missed Entry Fill | 100 | 0 | +100 | Synthesizes a BUY fill of 100 to match broker. Logs missing sequence gap. |
| Missed Exit Fill | 0 | 100 | -100 | Synthesizes a SELL fill of 100. PnL is realized locally. |
| Over-fill Glitch | 150 | 100 | +50 | Synthesizes a BUY of 50. Strategy is paused temporarily. |

### Why Synthetic Fills?
Instead of manually editing the database, we inject a "fake" `OrderFill` directly into the live `PositionManager`. Because the PositionManager is event-sourced, injecting the fill forces the engine to recalculate its average price, unrealized PnL, and maximum exposure limits utilizing the exact same code paths as a real live fill.

All synthetic fills are tagged with a unique rectification ID and logged to the `engine:rectification_log` (Redis Stream) for accounting teams to review the next morning.
