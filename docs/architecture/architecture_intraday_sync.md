# Phase 11: 3-Tier Intraday Position Sync Architecture

To ensure 100% accurate in-memory Position Manager synchronization across the trading day without exhausting broker API rate limits, the system operates a **3-Tier Intraday Position Sync** architecture. 

If network packets drop during a live execution, this cascading sequence of fallbacks guarantees self-healing.

## Tier 1 (Primary): WebSocket Order Streams
**Latency: < 10ms | API Cost: Zero requests (Push-based)**

The primary path for order execution updates relies on the established, permanently-open WebSocket connection within the Feed Processor Pod.
- **Mechanism:** As execution engines (Strategy A, Strategy B) place orders, the broker instantly pushes JSON updates regarding order statuses (New, Filled, Cancelled, Rejected) back down the WebSocket.
- **Handling:** `broker_adapters` (e.g., `ZerodhaAdapter._on_order_update`) parse these push messages, normalizing them into `OrderUpdate` events.
- **Bridge:** These are pushed to Redis Pub/Sub channel `orders:updates`.
- **Target:** The `LocalOMSGateway` subscribes to this channel. Upon receiving an update, it triggers the `OrderLifecycle` state machine and calls `FillTracker.record_fill()`. 

## Tier 2 (Secondary Backup): Broker Webhooks (Postbacks)
**Latency: < 50ms | API Cost: Zero requests (Push-based)**

If the WebSocket Drops or aggressively resyncs at the exact millisecond a trade fills, the event may be lost in Tier 1.
- **Mechanism:** The broker is configured to instantly fire an HTTP POST request to our Backend API (`/api/v1/trading/webhooks/{broker}/orders`) whenever an order state changes on the exchange.
- **Event Flow:** The FastAPI endpoint parses the webhook payload, extracts `broker_order_id`, `status`, and `fill_qty`. It securely normalizes the payload and pushes it to `orders:updates` (identically to Tier 1).
- **Idempotency Guard:** Because Webhooks arrive in parallel to WebSockets, the `LocalOMSGateway` is protected by an **Idempotency Map** based on `broker_fill_id` + `status_timestamp`. If Tier 1 already successfully processed the fill, the Tier 2 webhook is seamlessly discarded as a duplicate.

## Tier 3 (Tertiary Backup/Safety Net): Intraday Polling Loop
**Latency: Up to 15 minutes | API Cost: 1 Request per 15 minutes**

If external networking issues completely block inbound routing (both WebSocket streams and Webhook POSTs fail to reach the server), the Strategy Engine still protects itself from "Split Brain" scenarios.
- **Mechanism:** The `DailyOrchestrator` runs an `asyncio` background task (`_intraday_rectifier_loop()`) sleeping continuously.
- **Execution:** Every 15 minutes during `MarketPhase.MARKET_OPEN`, it awakens and executes `await self._rectifier.check_and_correct("all")`.
- **Correction:** The `PositionRectifier` makes a single safe REST API call to `broker.positions()`. It compares the pristine broker data with the Strategy Engine's internal RAM arrays. If the in-memory state is drifted, it injects a synthetic `OrderFill` to instantly warp the internal state back to absolute reality.

---

## Conclusion
This 3-Tier mechanism provides enterprise-grade safety nets identical to high-frequency systems but remains bound strictly to zero-cost, API-friendly Python implementations.
