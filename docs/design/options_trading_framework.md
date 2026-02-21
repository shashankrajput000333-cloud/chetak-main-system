# Deep Design: Institutional Options Trading Framework

To safely and effectively trade options, a trading platform cannot treat `NIFTY24APR22000CE` the same way it treats `RELIANCE-EQ`. Options are non-linear, time-decaying derivatives. Applying standard equity risk checks (like static 5% limit deviations from Last Traded Price) to them will result in broken execution, false rejections, and margin blowouts.

This document details how Chetak is being designed to handle options trading, heavily borrowing from institutional and HFT frameworks.

---

## 1. The Fundamental Problem: Signal vs. Execution Disconnect

**The Equity Way:** A strategy subscribes to `RELIANCE-EQ`, calculates the Relative Strength Index (RSI), and when RSI < 30, it buys `RELIANCE-EQ`.
**The Options Way:** You **cannot** run an RSI on `NIFTY24APR...CE`. Because options suffer from *Theta Decay* (time value erosion), a "sideways" moving underlying index will result in a downward trending Option price chart. This throws off all native trend and momentum indicators.

### The Solution: The `UnderlyingMapper` Pattern
In Chetak's architecture, options strategies must structurally decouple the **Analysis Symbol** from the **Execution Symbol**.

1. **Analysis Phase**: The strategy subscribes to the underlying cash/spot index (`NSE:NIFTY50-INDEX` or `NSE:BANKNIFTY-INDEX`). All EMA, MACD, and Volume profiles are run on the raw index.
2. **Signal Generation**: The strategy decides "I am bullish on the Index right now."
3. **Execution Mapping**: Before emitting the `OrderRequest`, the Strategy calls an `OptionSelector` component (which is synced daily via the `InstrumentSyncer` MDaaS pipeline we built in Phase 5). 
4. **Target Selection**: The `OptionSelector` finds the nearest Weekly Expiry and selects the At-The-Money (ATM) Call strike. The Order is dispatched for the chosen derivative, NOT the index.

---

## 2. Institutional Pre-Trade Risk Layering

How do large trading firms prevent "fat-finger" trades and API glitches when an option's price can legitimately jump 200% in a single second?

### A. Deprecating `LTP` in favor of `NBBO`
For illiquid options (e.g., Deep OTM), the Last Traded Price (LTP) might be an hour old. 
If LTP is ₹2.00, but the current market order book is Bid ₹5.00 / Ask ₹6.00, placing a limit order at ₹5.50 represents a massive **175% deviation** from the LTP. Our standard engine drops this immediately.

**The Fix:** 
The `PreTradeValidator` must use the **National Best Bid and Offer (NBBO)** mid-point as the reference hook, NOT the LTP. The deviation limit checks if the order limit price is crossing the opposing book side aggressively, ignoring stale historical prints.

### B. The Hybrid Absolute-Percentage Spline
Institutional risk checks do not use static percentages. They use a curve:
- **High-Premium Options (Price > ₹50):** Percentage deviation limits apply. A ₹50 option jumping to ₹150 (200%) is anomalous and should be rejected to protect capital. The limit might be `30%`.
- **Low-Premium Options (Price < ₹5):** Absolute deviation limits apply. A ₹1.00 option jumping to ₹3.00 is a 200% move, but monetarily it is only a ₹2.00 difference per unit (₹100 risk on a 50-lot). This is normal. The limit might be `max(30%, ₹2.00)`.

```mermaid
graph TD
    A[PreTradeValidator: Price Check] --> B{"Asset Class?"}
    B -->|EQUITY| EqC[Strict 5% Deviation cap]
    
    B -->|OPTION| OptC[Fetch NBBO Midpoint]
    OptC --> D{"Midpoint > INR 20?"}
    
    D -->|Yes| HighP[Apply 30% Deviation limit]
    D -->|No| LowP[Apply Absolute INR 5 limit cap]
    
    LowP --> Final[Evaluate Order Request]
    HighP --> Final
    EqC --> Final
```

---

## 3. Position Sizing & Delta-Neutrality

### The Lot-Size Reshuffle Danger
Exchanges periodically change lot sizes. Nifty was 75, then 50, now 25. BankNifty went from 25 to 15. 
If a strategy defines a hardcoded risk constraint like `max_position_size = 1000`, a lot size halving effectively halves the strategy's exposure without the developer realizing it.

**The Fix:**
Risk rules for derivatives must mandate **Notional Value Exposure** (`Qty * Lot Size * Price`) instead of unit limits. The `PreTradeValidator` enforces `max_exposure_inr`, converting all positions back to their gross cash equivalent.

### TrueData Option Chain & Native Greeks Integration
Traditionally, calculating real-time Option Greeks (Delta, Gamma, Theta, Vega) requires a complex internal C++ pricing engine. However, our architecture leverages **TrueData's Native Option Chain** endpoints.

Instead of subscribing to thousands of individual options, the Feed Processor can subscribe to the TrueData `OptionChain` object for a given underlying (e.g., `NIFTY`). This single subscription provides:
1. Aggregated Bid/Ask liquidity across the entire chain.
2. Real-time implied volatility (IV) and computed Greeks provided natively by the TrueData feed.
3. Open Interest (OI) changes.

By streaming this rich Option Chain directly to the Strategy Engine via gRPC, the `PositionManager` can track portfolio risk not just in raw INR, but in **Beta-Weighted Delta**. This ensures that if the strategy holds 10 ITM options and 50 OTM options, Risk realizes the actual net directional exposure to the index using TrueData's instantaneous Greeks, completely avoiding the overhead of an internal theoretical pricing engine.

---

## 4. The 0-DTE Expiry Waterfall (Safety Catch)

0-Day to Expiry (Thursday in India) requires special behavioral overlays in the Engine.
At 15:15 IST on Expiry day, an Out-of-the-Money (OTM) option's extrinsic value collapses violently to zero.

If a strategy has an active generic percentage-based Trailing Stop Loss (e.g., Trail by 10%), this collapse immediately triggers false-positive mass sell-offs that incur high broker transaction costs to exit worthless contracts.

**The Fix:** 
The Daily Orchestrator dynamically signals the `PositionManager` to suspend percentage-based trailing stops for options if `DaysToExpiry == 0` and `Time > 15:00:00`. The system is programmed to abandon worthless strikes to expire natively.
