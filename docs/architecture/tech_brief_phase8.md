# Technical Brief: Phase 8 Implementation

This brief serves as the execution roadmap for any agent or engineer tasked with implementing the Phase 8 Platform Enhancements inside Chetak.

---

## 1. Feature: L1/L2 Subscription Toggles (Bandwidth Optimization)

Currently, the Feed Processor statically requests L2 Market Depth for all symbols. We need to expose an L1 (Trades/Quotes only) toggle to save 70% bandwidth for low-frequency ML models.

### Step 1: Protobuf Update
Modify `packages/chetak-stubs/src/chetak_stubs/marketdata/v1/tick_service.proto`:
```protobuf
// Add Enum
enum SubscriptionMode {
  MODE_L1_QUOTE = 0;
  MODE_L2_FULL = 1;
}

// Modify Request
message SubscribeRequest {
  repeated string symbols = 1;
  string session_id = 2;
  SubscriptionMode mode = 3;  // <--- NEW FIELD
}
```
**Action**: After modifying, run the `protoc` generation script via terminal to update the python stubs.

### Step 2: Feed Processor Parsing
Modify `services/feed-processor/src/grpc/grpc_service.py` -> `Subscribe()`.
Extract the `request.mode` and pass it down into the `_subscription_queue` or directly to `self._connection_manager.subscribe(symbols, mode=request.mode)`.

### Step 3: Broker Adapter Execution
Modify `services/feed-processor/src/broker_adapters/zerodha_adapter.py` -> `subscribe()`
Currently it does: 
`self._kws.set_mode(self._kws.MODE_FULL, tokens)`

Change it to:
```python
def subscribe(self, symbols: list[str], mode: str = "L2_FULL") -> None:
    tokens = self._resolve_tokens(symbols)
    if tokens:
        self._kws.subscribe(tokens)
        
        # dynamic assignment based on requested bandwidth tier
        if mode == "L1_QUOTE":
            self._kws.set_mode(self._kws.MODE_QUOTE, tokens)
        else:
            self._kws.set_mode(self._kws.MODE_FULL, tokens)
```

---

## 2. Feature: Wash Trade Prevention (Self-Matching)

SEBI prohibits Wash Trading (self-matching). Since Chetak runs multiple independent micro-strategies, Strategy A might place a Buy Limit at ₹100 while Strategy B places a Sell Limit at ₹100.

### Step 1: Shared Limit Book
Modify `services/strategy-engine/src/risk/pre_trade_validator.py`.
The `PreTradeValidator` class needs a class-level or instance-level shared book to track active unexecuted limit orders across all strategies:
```python
# Shared dictionary tracking active limit orders across the whole Pod
# Format: {symbol: {"buy": [ (price, strategy_id) ], "sell": [ (price, strategy_id) ]}}
self._internal_order_book: dict[str, dict[str, list[tuple[float, str]]]] = defaultdict(lambda: {"buy": [], "sell": []})
```

### Step 2: Wash Trade Guard
Add a new risk check method in `PreTradeValidator`:
```python
def _check_wash_trade(self, order: OrderRequest) -> RiskCheckResult:
    if order.order_type != OrderType.LIMIT:
        return RiskCheckResult(approved=True, check_name="wash_trade")
        
    book = self._internal_order_book.get(order.symbol, {"buy": [], "sell": []})
    
    if order.side == OrderSide.BUY:
        # Check if there is an active internal SELL order at or below our BUY price
        for sell_price, strat_id in book["sell"]:
            if order.price >= sell_price and strat_id != order.strategy_id:
                return RiskCheckResult(
                    approved=False,
                    check_name="wash_trade",
                    reason=f"Wash trade detected against strategy {strat_id} at {sell_price}"
                )
    else:
        # Check if there is an active internal BUY order at or above our SELL price
        for buy_price, strat_id in book["buy"]:
            if order.price <= buy_price and strat_id != order.strategy_id:
                return RiskCheckResult(
                    approved=False,
                    check_name="wash_trade",
                    reason=f"Wash trade detected against strategy {strat_id} at {buy_price}"
                )
                
    return RiskCheckResult(approved=True, check_name="wash_trade")
```

### Step 3: Lifecycle Integration
The `PreTradeValidator` will approve the order and insert it into `_internal_order_book`. 
The `ExecutionEngine` / `OrderManager` must subsequently remove the limit order from `_internal_order_book` when the order transitions to `FILLED`, `CANCELED`, or `REJECTED`.
