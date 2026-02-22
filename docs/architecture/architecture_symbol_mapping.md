# Master Data & Canonical Symbol Mapping

In a multi-broker trading system, the biggest hurdle is that every broker identifies the same asset differently.
- **Zerodha**: Identifies Reliance via an integer `instrument_token` (`738561`).
- **Fyers**: Identifies it via a string symbol (`NSE:RELIANCE-EQ`).
- **Upstox**: Identifies it via a complex instrument key (`NSE_EQ|INE002A01018`).

If the Strategy Engine had to understand these nuances, it would become tightly coupled to the broker SDKs. Chetak solves this using a **Master Data as a Service (MDaaS)** pipeline driven by `instrument_sync.py`.

---

## 1. The Daily Sync Pipeline (Pre-Market)

Every morning at 06:00 IST (during the `_pre_market` phase of the `DailyOrchestrator`), the system runs a full master data synchronization.

1. `InstrumentSyncer` connects to every active broker API.
2. It downloads the complete list of tradable instruments for the day (often 100,000+ contracts).
3. It **normalizes** them into a canonical `Instrument` dataclass.
4. **The Merge**: It merges the different identifiers into a `broker_tokens` dictionary on the canonical object.
5. It saves the resulting master list to a dedicated Redis Database (DB 3) for `O(1)` memory lookup.

### Example Canonical Redis Record
**Key**: `instruments:NSE:RELIANCE-EQ`
```json
{
    "symbol": "RELIANCE-EQ",
    "exchange": "NSE",
    "instrument_type": "EQ",
    "lot_size": "1",
    "tick_size": "0.05",
    "broker_tokens": {
        "zerodha": "738561",
        "upstox": "NSE_EQ|INE002A01018",
        "fyers": "NSE:RELIANCE-EQ"
    }
}
```

---

## 2. Real-Time Translation (The Feed Processor)

The real magic happens in the Feed Processor (Pod 4), specifically inside the adapter classes (e.g., `ZerodhaAdapter`).

When the Strategy Engine says: *"I want to subscribe to NSE:RELIANCE-EQ"*, here is how it flows:

```mermaid
sequenceDiagram
    participant Engine as Strategy Engine
    participant Scout as Feed Processor
    participant ZAdapter as Zerodha Adapter
    participant Broker as Zerodha WebSockets
    participant Redis as Redis (DB 3)

    Engine->>Scout: Subscribe(["NSE:RELIANCE-EQ"])
    Scout->>Redis: HGET instruments:NSE:RELIANCE-EQ broker_tokens
    Redis-->>Scout: {"zerodha": "738561"}
    
    Scout->>ZAdapter: set_instrument_map({"NSE:RELIANCE-EQ": 738561})
    Note right of ZAdapter: Adapter stores bi-directional map
    Scout->>ZAdapter: subscribe(["NSE:RELIANCE-EQ"])
    ZAdapter->>Broker: WS Subscribe message: [738561]
```

### 3. Ingesting Raw Ticks

When the broker sends a real-time tick back over the WebSocket, it strictly uses its own internal format to save bandwidth. Zerodha sends a binary payload that decodes to:
`{ "instrument_token": 738561, "last_price": 2900.50 }`

The `ZerodhaAdapter` intercepts this before it ever reaches the Strategy Engine:

1. It intercepts `738561`.
2. It looks up `738561` in its local, in-memory `_token_to_symbol` dictionary (populated during the subscribe phase).
3. It resolves the string `NSE:RELIANCE-EQ`.
4. It crafts a `NormalizedTick(symbol="NSE:RELIANCE-EQ", price=2900.50)` and pushes it to the unified queue.

```mermaid
flowchart TD
    Raw[Broker sends tick: token 738561] --> Adapter[ZerodhaAdapter._on_ticks]
    Adapter --> Lookup{Lookup token map}
    
    Lookup -->|Found 738561| Match["Match = NSE:RELIANCE-EQ"]
    Lookup -->|Not Found| Miss[Drop Tick / Log Warning]
    
    Match --> Build[Construct NormalizedTick]
    Build --> Queue[(Unified Tick Queue)]
    Queue --> Engine[Strategy Engine]
```

---

## 4. Zero-Latency Execution (The OMS Hot Path)

While the Feed Processor handles the ingestion side, the **OMS Gateway** (which submits live orders to the exchange) cannot afford a 2ms Redis network hop for every order it routes.

1. The Backend OMS initializes a `CanonicalSymbolMapper` on startup.
2. It fetches the **entire** dictionary of symbol mappings from Redis into local RAM (an `O(1)` Python Dictionary `_local_map`).
3. A background `asyncio` task listens to the Redis Pub/Sub channel `instruments:updated`.
4. If a master data sync occurs mid-day, the background task receives the broadcast, rebuilds the mapping, and **atomically hot-swaps** the Python dictionary pointer without locking the GIL or blocking the main event loop.

```python
# Real-time O(1) zero-latency lookup!
broker_symbol = self._symbol_mapper.get_broker_symbol("NSE:RELIANCE-EQ", "zerodha") 
```

---

## Conclusion
Because of this architecture:
- **Broker Abstraction**: The Strategy Engine, the ML Models, and the OMS Gateway NEVER see `738561`. They operate purely in the canonical `EXCHANGE:SYMBOL` realm.
- **Failover Safe**: If Zerodha goes down, the Connection Manager can instantly resubscribe to the exact same asset on Upstox by simply plucking the `upstox` string out of the Redis `broker_tokens` dict and passing it to the `UpstoxAdapter` without changing a single line of business logic.
- **Zero Latency Hot-Path**: The Python dictionary caching mechanism ensures we don't bleed microseconds making network calls during mission-critical order submissions.
