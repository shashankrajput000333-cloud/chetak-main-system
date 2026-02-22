# Options Volatility & Edge Cases Analysis

Our recent update to the Feed Processor (allowing up to 200% intra-tick deviations for CE/PE contracts) solves the Market Data ingestion problem, but it uncovers strict static limits downstream in the platform's Risk and execution layers that will cause options orders to be instantly rejected.

## 1. Current Risk Guards (The Problem)

Even if the Feed Processor allows a volatile options tick to pass, the execution layers will block the trade.

### A. Strategy Engine: Pre-Trade Validator (Pod 6)
Located in `pre_trade_validator.py`, the engine intercepts every `OrderRequest` before transmitting to the OMS.
- **Guard**: `_check_price_deviation(order, ltp)`
- **Flaw**: It strictly enforces `max_price_deviation_pct` (default: `5.0%`). If a strategy tries to place a limit order at ₹12 on an option whose last traded price (LTP) is ₹10 (a 20% difference, perfectly normal for options), the order is instantly killed with: `Risk REJECT: ... reason=Deviation 20.0% exceeds max 5.0%`.

### B. Global Risk Policy / OMS Layer 3 (Pod 5)
Located in `chetak-risk-common/policy.py` and evaluated in the OMS Gateway `_check_risk_layer3`.
- **Flaw**: There is another layer of generic `max_price_deviation_pct` enforced gobally per account/strategy. This means even if Pod 6 allows it, Pod 5 will reject it.

---

## 2. Proposed Solution (Dynamic Risk Layering)

To verify and implement options trading safely, we must upgrade the risk primitives from static percentages to **Asset-Class Aware Checks**.

### Modification Plan:
1. **Update `PreTradeValidator` & `Policy`**: Introduce a `symbol_type` parser (or regex match for `CE`/`PE`/`OPT`). 
2. **Dynamic Thresholds**:
   - `EQUITY`: max deviation = 5% 
   - `INDEX_OPTION`: max deviation = 50%
   - `STOCK_OPTION`: max deviation = 100%
3. **Fallback to Absolute Checks**: Instead of purely percentage-based checks, options under ₹5.00 should use an absolute tick deviation (e.g., max deviation = ₹2.00) because a move from ₹1.00 to ₹3.00 is 200% but monetarily insignificant per unit.

---

## 3. Four Hidden Edge Cases in Options

Beyond pure price deviation, our engine architecture must account for the following if we trade options:

### Edge Case 1: The Zero-Liquidity / Far-OTM Spread
- **Scenario**: A far Out-Of-The-Money (OTM) option might have a Bid of ₹0.05 and an Ask of ₹5.00. The Last Traded Price (LTP) might literally be a stale print from 2 hours ago at ₹2.00. 
- **Risk**: Our system heavily uses LTP to validate order limits. If the order asks to buy at Ask (₹5.00), the system sees 150% deviation from the stale LTP and kills the order.
- **Design Fix**: Risk validation for options must use `Snapshot.Ask` or `Snapshot.Bid` instead of `LTP` when calculating deviation constraints.

### Edge Case 2: Expiry Day Waterfall (Zeroing)
- **Scenario**: At 15:15 on Thursday (Expiry), an OTM option will violently collapse to ₹0.05. 
- **Risk**: If a Trailing Stop Loss uses percentage metrics (e.g., Trail by 5%), an option oscillating between ₹0.10 and ₹0.05 represents a 50% drop, triggering false stop-losses.
- **Design Fix**: Stop-loss logic for options must switch to Absolute Points rather than percentages, or dynamically scale down as Time To Expiry approaches zero.

### Edge Case 3: Lot Size Re-balancing
- **Scenario**: NSE occasionally changes Lot Sizes for stock options (e.g., 1000 to 500 units) to maintain contract values around ₹5 Lakhs.
- **Risk**: The current `PreTradeValidator._check_position_size(max_position_size=1000)` relies on raw unit counts. 1000 units of a ₹100 lot is wildly different exposure than 1000 units of a ₹500 lot.
- **Design Fix**: We must deprecate `max_position_size` in favor of `max_exposure_inr` (Value = Qty * Lot_Size * Price) which is already partially implemented but not fully prioritized in Risk Layer 1.

### Edge Case 4: Indicator Correlation
- **Scenario**: Running a Bollinger Band or MACD indicator natively on an Option's price stream.
- **Risk**: Option prices decay non-linearly due to Theta (time). An option moving sideways is actually losing money. Technical indicators based entirely on moving average prices will generate false entries.
- **Design Fix**: We need an `UnderlyingMapper` component. Strategies must subscribe to `NIFTY50-INDEX` ticks to calculate signals/alpha, but execute the resulting `OrderRequest` onto the `NIFTY24APR22000CE` symbol. Our Strategy framework (`strategy.on_tick`) currently binds the tick symbol tight to the execution symbol.
