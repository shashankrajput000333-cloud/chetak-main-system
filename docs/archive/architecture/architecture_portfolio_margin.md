# Phase 12 Architecture: Pre-Trade Margin & Greek Portfolio Simulation

## 1. Deep Research: Institutional Risk Models vs. Retail Margin

### 1.1 The Retail Model (Naked Sizing)
Retail trading platforms typically evaluate risk on a per-order basis. If an algorithm wants to buy 100 shares of Reliance at ₹2500, the system checks if `Available Cash >= 2,50,000`. If it wants to short a Call Option, the broker demands a fixed upfront margin (e.g., ₹1,00,000 per lot).
**Flaw:** If the algorithm simultaneously buys a higher strike Call Option to hedge the short Call (a Bull Call Spread), the broker's actual risk drops to the maximum spread width (e.g., ₹5,000 max loss). However, primitive algorithmic systems cannot simulate this offset in real-time, meaning the algorithm is artificially starved of capital and cannot scale.

### 1.2 The Institutional Model (SPAN & Greek Portfolio Simulation)
Quantitative hedge funds and prime brokers evaluate risk on a **Portfolio-Level Margin** model. They calculate margin requirements continuously through two vectors:

1. **Exchange SPAN (Standard Portfolio Analysis of Risk):** A grid-based simulation evaluating 16 different price and volatility shock scenarios. Margin is the max loss across all 16 scenarios, applying offsets for opposite legs.
2. **Greek-Based Risk Limits (The Greeks):** Real-time monitoring of Portfolio Delta (directional exposure), Gamma (acceleration risk), Theta (time decay), and Vega (volatility exposure). 

Instead of asking *"Do I have enough cash for this single order?"*, an institutional Pre-Trade OMS asks: *"If I inject this synthetic order into my current portfolio, what is the new net Delta, and does the new net SPAN margin exceed my available capital?"*

---

## 2. Gap Analysis of Chetak Platform

### Current State
*   **Location:** OMS Pre-Trade Validation (`LocalOMSGateway`).
*   **Logic:** Simple scalar checks. `PreTradeValidator` checks `max_order_value_inr` and `max_position_size`. 
*   **Gap 1:** The OMS does not know the difference between a Naked Option Sale (infinite risk) and an Iron Condor (strictly bounded risk).
*   **Gap 2:** The system cannot compute live Greeks for active positions to limit directional delta exposure.
*   **Gap 3:** Strategy Engine `PortfolioManager` tracks PnL but lacks a comprehensive margin utilization engine.

---

## 3. Architecture Proposal: The Margin Simulation Engine

To bridge the gap between retail algorithm limitations and true quantitative prime brokerage, we will integrate a `MarginSimulator` directly into the hot path of the `LocalOMSGateway`.

### 3.1 Component Architecture

#### A. `GreekCalculator` (utilizing `py_vollib_vectorized` from Phase 9)
*   **Function:** An independent micro-library that consumes the underlying LTP, Option Strike, Implied Volatility (from our Phase 9 Volatility Surface), and Days to Expiry (DTE).
*   **Output:** Returns vectorized `[Delta, Gamma, Vega, Theta]` for the specific instrument.

#### B. `PortfolioMarginSimulator`
*   **Location:** Resides alongside `OrderLifecycle` inside the OMS Backend.
*   **Function:** Maintains a synthetic shadow-book of all cross-strategy open options and equity positions.
*   **Offset Engine:** Implements the core exchange offset rules:
    *   *Calendar Spread:* Buys/Sells of the same underlying across different expiries.
    *   *Vertical Spread:* Buys/Sells of the same underlying, same expiry, different strikes.
    *   *Iron Condor / Butterfly:* Multi-leg risk reduction recognition.
*   **Output:** Calculates the True SPAN Margin requirement dynamically.

#### C. `PreTradeValidator` Upgrades
*   **Current Check:** `if order_value > cash: reject`
*   **New Check (The Simulation Path):**
    1. Receive new Draft Order from Strategy Phase.
    2. Deep copy the current `PortfolioMarginSimulator` state.
    3. Inject the Draft Order into the clone to create an "Imagined Future State".
    4. Compute `Imagined SPAN Margin` and `Imagined Net Delta`.
    5. Check against Global Policy:
       * `if Imagined_Margin > Max_Allowed_Margin: REJECT (Insufficient Portfolio Margin)`
       * `if Imagined_Portfolio_Delta > Max_Delta_Limit: REJECT (Excessive Directional Risk)`
    6. If safe, approve and route to Broker.

---

## 4. Technical Specifications & Data Structures

### 4.1 Interface Definitions

```python
@dataclass
class PortfolioGreeks:
    net_delta: float
    net_gamma: float
    net_theta: float
    net_vega: float
    margin_span: float
    margin_exposure: float

class MarginSimulator:
    def __init__(self, volatility_surface: VolatilitySurfaceProvider):
        self._positions: dict[str, InstrumentPosition] = {}
        
    def simulate_trade(self, draft_order: OMSOrderRequest) -> PortfolioGreeks:
        """Inject order into shadow state and recalculate entirely in <2ms."""
        pass
        
    def _apply_spread_offsets(self) -> float:
        """Pair up matching legs to reduce calculated SPAN margin."""
        pass
```

### 4.2 Integration into OMS (`gateway.py`)

```python
# Inside submit_order
async def submit_order(self, request: PlaceOrderRequest) -> ManagedOrder:
    # 1. Standard checks
    self._run_pre_trade_hooks(request)
    self._check_wash_trade(request)
    
    # 2. Portfolio Margin Simulation [NEW]
    simulated_impact = await self.margin_simulator.simulate_trade(request)
    
    if simulated_impact.margin_span > self.available_global_cash:
        raise OrderValidationError("Insufficient simulated portfolio margin")
        
    if abs(simulated_impact.net_delta) > self.risk_policy.max_portfolio_delta:
        raise OrderValidationError(f"Trade exceeds delta limits. Projected Delta: {simulated_impact.net_delta}")
        
    # 3. Route to broker
    ...
```

---

## 5. Performance Considerations (Latency)
A Python loop calculating Greeks individually for a 500-leg portfolio would take 50ms+ (unacceptable for an OMS gateway).
*   **Optimization Strategy:** The `MarginSimulator` will pre-compute and cache the Greek values of the *existing* portfolio upon every LTP tick asynchronously. 
*   When a new order arrives, it only needs to calculate the Greeks for the **single new leg** and perform a fast vector addition against the cached portfolio values.
*   **Expected Hot-Path Latency Penalty:** < 0.5 ms.

## 6. Implementation Roadmap

1. **Step 1:** Stand up the `MarginSimulator` class with mocked Volatility and basic Grid-Shock math.
2. **Step 2:** Write `test_margin_simulator.py` covering Spread offsets (e.g. naked short requires 100k, hedging with a long strike reduces it to 5k).
3. **Step 3:** Wire `MarginSimulator` into the `LocalOMSGateway` execution path.
4. **Step 4:** Integrate `chetak_analytics_common.fill_math` or VolLib for live Greek computations.
