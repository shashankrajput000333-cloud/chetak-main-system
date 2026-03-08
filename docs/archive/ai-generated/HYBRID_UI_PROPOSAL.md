> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Hybrid UI Proposal - Chetak HFT Trading Platform

## Executive Summary

This document proposes a hybrid UI design for the Chetak HFT Trading Platform, combining the best features from leading Indian algo trading platforms:

- **Zerodha Kite** - Clean, minimalist design
- **Zerodha Streak** - No-code strategy builder
- **Tradetron** - Social trading & marketplace
- **AlgoBulls** - AI-powered strategy creation
- **Dhan** - Modern UI with ScanX screener
- **Sensibull** - Options strategy builder
- **Upstox Pro** - Customizable workspaces
- **Fyers** - Advanced market depth & scalper terminal

---

## 1. Dashboard Layout (Inspired by Upstox Pro + Fyers)

### 1.1 Workspace System
```
┌─────────────────────────────────────────────────────────────────────────────┐
│ [📊 Trading] [🤖 Bots] [📈 Charts] [⚙️ Strategies] [📋 Reports]  + New     │
├─────────────────────────────────────────────────────────────────────────────┤
│                              WORKSPACE TABS                                  │
│  - Up to 5 customizable workspaces (like browser tabs)                      │
│  - Each workspace saves its own widget layout                               │
│  - Drag-and-drop widget arrangement                                         │
│  - Sync settings across devices                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Main Dashboard Grid
```
┌────────────────────────────────────────────────────────────────────────────────┐
│  HEADER: Logo | Search | Alerts 🔔 | Profile | Settings                        │
├────────────────────────────────────────────────────────────────────────────────┤
│                                                                                │
│  ┌─────────────────┐  ┌─────────────────────────────────────────────────────┐ │
│  │ MARKET WATCH    │  │  PORTFOLIO SUMMARY (from Zerodha Kite)              │ │
│  │ (Kite-style)    │  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐ │ │
│  │                 │  │  │ Capital  │ │ Day P&L  │ │ Open P&L │ │ Margin │ │ │
│  │ • Sticky pins   │  │  │ ₹5,00,000│ │ +₹12,450 │ │ +₹8,200  │ │ 45%    │ │ │
│  │ • 40 scripts    │  │  │          │ │ +2.49%   │ │ +1.64%   │ │ Used   │ │ │
│  │ • Volume bars   │  │  └──────────┘ └──────────┘ └──────────┘ └────────┘ │ │
│  │ • 52-week spark │  └─────────────────────────────────────────────────────┘ │
│  │                 │                                                          │
│  │ NIFTY 50       │  ┌─────────────────────────────────────────────────────┐ │
│  │ 22,150 ▲ +1.2% │  │  ACTIVE BOTS (from AlgoBulls Dashboard)             │ │
│  │ ████████░░░░░░░│  │  ┌─────────────────────────────────────────────────┐│ │
│  │                 │  │  │ Bot Name     │ Status │ P&L    │ Trades │ Win% ││ │
│  │ RELIANCE       │  │  │──────────────│────────│────────│────────│──────││ │
│  │ 2,850 ▼ -0.5%  │  │  │ MA Crossover │ 🟢 RUN │ +₹5200 │   24   │ 67%  ││ │
│  │ ░░░░░░░░░░░░░░░│  │  │ RSI Scanner  │ 🟡 WAIT│ +₹1200 │   12   │ 58%  ││ │
│  │                 │  │  │ Breakout Pro │ 🔴 STOP│ -₹800  │    8   │ 38%  ││ │
│  │ [+ Add Symbol] │  │  └─────────────────────────────────────────────────┘│ │
│  └─────────────────┘  │  [Start All] [Stop All] [+ New Bot]                 │ │
│                       └─────────────────────────────────────────────────────┘ │
│                                                                                │
│  ┌────────────────────────────────────────────────────────────────────────┐   │
│  │  LIVE CHART (TradingView-style from Fyers/Dhan)                        │   │
│  │  ┌──────────────────────────────────────────────────────────────────┐  │   │
│  │  │                                                                  │  │   │
│  │  │     📈 Interactive Chart with:                                   │  │   │
│  │  │     • 100+ indicators                                           │  │   │
│  │  │     • Multi-chart layout (2x2, 3x1, etc.)                       │  │   │
│  │  │     • Trade directly from chart (drag & drop orders)            │  │   │
│  │  │     • Market depth overlay                                      │  │   │
│  │  │     • Bot signals visualization                                 │  │   │
│  │  │                                                                  │  │   │
│  │  └──────────────────────────────────────────────────────────────────┘  │   │
│  │  [1m] [5m] [15m] [1H] [1D] | Candle ▼ | Indicators ▼ | Draw ▼          │   │
│  └────────────────────────────────────────────────────────────────────────┘   │
│                                                                                │
└────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Strategy Builder (Inspired by Streak + AlgoBulls)

### 2.1 Multi-Mode Strategy Creation
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  CREATE STRATEGY                                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐       │
│  │ 🪄 AI BUILD  │ │ 🧱 NO-CODE   │ │ 💻 PYTHON    │ │ 📋 TEMPLATES │       │
│  │              │ │              │ │              │ │              │       │
│  │ Describe in  │ │ Visual drag  │ │ Full code    │ │ Pre-built    │       │
│  │ plain English│ │ & drop blocks│ │ control      │ │ strategies   │       │
│  └──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘       │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 No-Code Builder (Streak-style)
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  NO-CODE STRATEGY BUILDER                                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ENTRY CONDITIONS                          INDICATORS (80+)                  │
│  ┌──────────────────────────────────────┐  ┌────────────────────────────┐   │
│  │ WHEN                                 │  │ Moving Averages            │   │
│  │ ┌────────────┐   ┌────────────────┐  │  │  • SMA, EMA, WMA, VWAP     │   │
│  │ │ RSI(14)    │ > │ 70             │  │  │ Momentum                   │   │
│  │ └────────────┘   └────────────────┘  │  │  • RSI, MACD, Stochastic   │   │
│  │       AND                            │  │ Volatility                 │   │
│  │ ┌────────────┐   ┌────────────────┐  │  │  • Bollinger, ATR, ADX     │   │
│  │ │ Price      │ > │ SMA(20)        │  │  │ Volume                     │   │
│  │ └────────────┘   └────────────────┘  │  │  • OBV, Volume Profile     │   │
│  │                                      │  │ Patterns (Candlestick)     │   │
│  │ [+ Add Condition]                    │  │  • Doji, Hammer, Engulf    │   │
│  └──────────────────────────────────────┘  └────────────────────────────┘   │
│                                                                              │
│  EXIT CONDITIONS                           POSITION SIZING                   │
│  ┌──────────────────────────────────────┐  ┌────────────────────────────┐   │
│  │ Target Profit: ┌────┐ %  or  ₹       │  │ Capital per trade: ₹10,000 │   │
│  │                │ 2  │                │  │ Max positions: 5           │   │
│  │ Stop Loss:     └────┘                │  │ Position sizing: Fixed %   │   │
│  │                ┌────┐                │  │ Risk per trade: 1%         │   │
│  │                │ 1  │ %              │  └────────────────────────────┘   │
│  │ Trailing Stop: └────┘                │                                   │
│  │                ┌────┐                │  TIME FILTERS                     │
│  │ Max Hold Time: │ 60 │ mins           │  ┌────────────────────────────┐   │
│  │                └────┘                │  │ Entry: 09:30 - 15:00       │   │
│  └──────────────────────────────────────┘  │ Exit by: 15:15             │   │
│                                            │ Days: Mon-Fri              │   │
│                                            └────────────────────────────┘   │
│                                                                              │
│  [💾 Save Draft] [🧪 Backtest] [📄 Paper Trade] [🚀 Deploy Live]            │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2.3 AI Strategy Builder (AlgoBulls Copilot-style)
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  🪄 AI STRATEGY BUILDER                                                      │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  Describe your strategy in plain English:                                    │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │ "Buy when RSI crosses above 30 and price is above 20-day SMA.          ││
│  │  Sell when RSI crosses below 70 or price falls 2% below entry.         ││
│  │  Trade only NIFTY 50 stocks with daily volume > 1 million."            ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  [🪄 Generate Strategy]                                                      │
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │ AI Generated Strategy:                                                  ││
│  │                                                                         ││
│  │ Entry Conditions:                                                       ││
│  │   ✓ RSI(14) crosses above 30                                           ││
│  │   ✓ Close > SMA(20)                                                    ││
│  │   ✓ Volume > 1,000,000                                                 ││
│  │                                                                         ││
│  │ Exit Conditions:                                                        ││
│  │   ✓ RSI(14) crosses below 70                                           ││
│  │   ✓ Stop Loss: 2%                                                      ││
│  │                                                                         ││
│  │ Universe: NIFTY 50 stocks                                              ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  [✏️ Edit] [🧪 Backtest] [✓ Accept & Deploy]                                │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Market Depth & Scalper Mode (Inspired by Fyers)

### 3.1 50-Level Market Depth
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  MARKET DEPTH - RELIANCE (50 Levels)                                         │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  BID (Buy Orders)              │  ASK (Sell Orders)                         │
│  ──────────────────────────────│────────────────────────────────────────    │
│  Qty      Price    Orders      │     Price      Qty     Orders              │
│  ──────────────────────────────│────────────────────────────────────────    │
│  ████████████ 2,848.50   12    │  2,849.00 ███████████  15                  │
│  ██████████   2,848.00   8     │  2,849.50 █████████    11                  │
│  ████████     2,847.50   6     │  2,850.00 ████████████████  22             │
│  ███████      2,847.00   5     │  2,850.50 ██████       7                   │
│  ██████       2,846.50   4     │  2,851.00 ████████     9                   │
│  ...                           │  ...                                        │
│  ──────────────────────────────│────────────────────────────────────────    │
│  Total: 1,25,000               │  Total: 1,42,000                           │
│                                                                              │
│  [Click any price level to place order]                                      │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Scalper Terminal (Fyers-style)
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  ⚡ SCALPER MODE - Quick Trade Terminal                                      │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐                │
│  │   SPOT CHART    │ │   CE OPTION     │ │   PE OPTION     │                │
│  │   NIFTY 22,150  │ │   22150 CE      │ │   22150 PE      │                │
│  │   ▲ +120 pts    │ │   ₹185 ▲ +12   │ │   ₹145 ▼ -8     │                │
│  │                 │ │                 │ │                 │                │
│  │   [Chart Area]  │ │   [Chart Area]  │ │   [Chart Area]  │                │
│  │                 │ │                 │ │                 │                │
│  └─────────────────┘ └─────────────────┘ └─────────────────┘                │
│                                                                              │
│  QUICK ORDER PAD                                                             │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │ Qty: [25] [50] [75] [100]  │  [BUY] [SELL]  │  [Square Off All]         ││
│  │ Type: [Market] [Limit]     │  Hotkeys: B/S   │  Keyboard: Ctrl+X        ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  OPEN POSITIONS                                                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │ Symbol      Qty   Avg   LTP    P&L      │ Actions                       ││
│  │ NIFTY CE    +50   180   185   +₹250    │ [Exit] [SL] [Target]          ││
│  │ RELIANCE    -25   2850  2848  +₹50     │ [Exit] [SL] [Target]          ││
│  └─────────────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Options Strategy Builder (Inspired by Sensibull)

### 4.1 Option Chain with Greeks
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  OPTION CHAIN - NIFTY (25 Jan 2026)                    Spot: 22,150        │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  CALLS                           Strike    PUTS                              │
│  ─────────────────────────────── ────── ───────────────────────────────     │
│  OI      IV   Delta  LTP  Chg    Price   Chg   LTP  Delta   IV    OI        │
│  ─────────────────────────────── ────── ───────────────────────────────     │
│  1.2M   18%   0.85  320  +15    21800   -8    45   -0.15  16%   0.8M       │
│  2.1M   17%   0.72  245  +12    21900   -6    65   -0.28  17%   1.1M       │
│  3.5M   16%   0.58  185  +10    22000   -5    95   -0.42  17%   2.2M  ← ATM│
│  2.8M   17%   0.45  130   +8    22100   -4   125   -0.55  18%   1.8M       │
│  1.9M   18%   0.32   85   +5    22200   -3   165   -0.68  19%   1.2M       │
│  ─────────────────────────────── ────── ───────────────────────────────     │
│                                                                              │
│  [Add to Strategy] [Buy] [Sell]                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Multi-Leg Strategy Builder
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  STRATEGY BUILDER - Iron Condor                                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  LEGS                                                                        │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │ Leg │ Type │ Strike │ B/S  │  Qty  │  LTP  │  Premium  │  Action       ││
│  │──────────────────────────────────────────────────────────────────────────
│  │  1  │ PE   │ 21800  │ SELL │  50   │  45   │  +₹2,250  │  [Remove]     ││
│  │  2  │ PE   │ 21700  │ BUY  │  50   │  28   │  -₹1,400  │  [Remove]     ││
│  │  3  │ CE   │ 22300  │ SELL │  50   │  55   │  +₹2,750  │  [Remove]     ││
│  │  4  │ CE   │ 22400  │ BUY  │  50   │  32   │  -₹1,600  │  [Remove]     ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  PAYOFF DIAGRAM                                                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │            Max Profit: ₹2,000                                           ││
│  │     _______________╱╲_______________                                    ││
│  │    ╱               ╲╱               ╲                                   ││
│  │ ──╱─────────────────────────────────╲──  Breakeven                     ││
│  │                                                                         ││
│  │   21700   21800   22000   22300   22400                                ││
│  │            Max Loss: -₹3,000                                            ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  Summary: Net Credit: ₹2,000 | Max Profit: ₹2,000 | Max Loss: ₹3,000       │
│  Margin Required: ₹85,000 | ROI: 2.35%                                      │
│                                                                              │
│  [📋 Save Strategy] [🧪 Backtest] [📄 Paper Trade] [🛒 Execute Basket]      │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 5. Strategy Marketplace (Inspired by Tradetron)

### 5.1 Marketplace Dashboard
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  📦 STRATEGY MARKETPLACE                                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  [🔍 Search strategies...]  Filter: [All ▼] [Equity ▼] [Options ▼]          │
│                                                                              │
│  ┌─────────────────────┐ ┌─────────────────────┐ ┌─────────────────────┐   │
│  │ 🏆 TOP PERFORMER    │ │ 🔥 TRENDING         │ │ ⭐ HIGHEST RATED    │   │
│  │                     │ │                     │ │                     │   │
│  │ Momentum Master     │ │ NIFTY Scalper Pro   │ │ Safe Income Gen     │   │
│  │ by @TraderRaj       │ │ by @OptionsKing     │ │ by @ValuePro        │   │
│  │                     │ │                     │ │                     │   │
│  │ Returns: +45% YTD   │ │ Returns: +32% MTD   │ │ Returns: +18% YTD   │   │
│  │ Drawdown: 8%        │ │ Drawdown: 12%       │ │ Drawdown: 3%        │   │
│  │ Sharpe: 2.4         │ │ Sharpe: 1.8         │ │ Sharpe: 3.1         │   │
│  │ Subscribers: 1,250  │ │ Subscribers: 890    │ │ Subscribers: 2,100  │   │
│  │                     │ │                     │ │                     │   │
│  │ ⭐⭐⭐⭐⭐ (4.8)     │ │ ⭐⭐⭐⭐☆ (4.2)     │ │ ⭐⭐⭐⭐⭐ (4.9)     │   │
│  │ ₹999/month          │ │ ₹1,499/month        │ │ ₹599/month          │   │
│  │                     │ │                     │ │                     │   │
│  │ [View] [Subscribe]  │ │ [View] [Subscribe]  │ │ [View] [Subscribe]  │   │
│  └─────────────────────┘ └─────────────────────┘ └─────────────────────┘   │
│                                                                              │
│  CATEGORIES                                                                  │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐         │
│  │ Momentum │ │ Mean     │ │ Options  │ │ Intraday │ │ Swing    │         │
│  │ (45)     │ │ Revert   │ │ Selling  │ │ Scalping │ │ Trading  │         │
│  │          │ │ (32)     │ │ (28)     │ │ (56)     │ │ (41)     │         │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └──────────┘         │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 5.2 Strategy Detail Page
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  📊 MOMENTUM MASTER STRATEGY                                    [Subscribe] │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  Created by: @TraderRaj (Verified) ✓    |    Since: Jan 2024               │
│                                                                              │
│  PERFORMANCE CHART                                                          │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │         📈 Equity Curve                                                 ││
│  │                                                              ___/       ││
│  │                                                    ___/‾‾‾‾‾           ││
│  │                                          ___/‾‾‾‾‾                     ││
│  │                               ___/‾‾‾‾‾‾                               ││
│  │                    ___/‾‾‾‾‾‾                                          ││
│  │         ___/‾‾‾‾‾‾                                                     ││
│  │   ‾‾‾‾‾                                                                ││
│  │   Jan    Feb    Mar    Apr    May    Jun    Jul    Aug                 ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  KEY METRICS                                                                 │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌──────────┐ │
│  │ Total Ret  │ │ Max DD     │ │ Sharpe     │ │ Win Rate   │ │ Trades   │ │
│  │   +45%     │ │   -8%      │ │   2.4      │ │   68%      │ │   324    │ │
│  └────────────┘ └────────────┘ └────────────┘ └────────────┘ └──────────┘ │
│                                                                              │
│  DESCRIPTION                                                                 │
│  This strategy uses momentum-based signals with RSI and MACD confirmation.  │
│  It trades NIFTY 50 stocks with strict risk management (2% SL per trade).   │
│                                                                              │
│  RECENT TRADES (Last 10)                                                    │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │ Date       │ Symbol    │ Side │ Entry  │ Exit   │ P&L    │ Duration   ││
│  │ 25 Jan     │ RELIANCE  │ BUY  │ 2,820  │ 2,850  │ +1.06% │ 2h 15m     ││
│  │ 24 Jan     │ TCS       │ BUY  │ 4,050  │ 4,120  │ +1.73% │ 1d 4h      ││
│  │ 23 Jan     │ INFY      │ SELL │ 1,520  │ 1,495  │ +1.64% │ 3h 45m     ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  REVIEWS                                                                     │
│  ⭐⭐⭐⭐⭐ "Excellent strategy, consistent returns" - @investor123         │
│  ⭐⭐⭐⭐☆ "Good but needs patience during drawdowns" - @traderpro          │
│                                                                              │
│  PRICING: ₹999/month  |  ₹9,999/year (Save 17%)                            │
│                                                                              │
│  [📄 Paper Trade First] [🚀 Subscribe & Deploy]                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 6. Stock Scanner (Inspired by Dhan ScanX)

### 6.1 Scanner Dashboard
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  🔍 SCANX - STOCK SCREENER                                                   │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  QUICK SCANS (50+ Pre-built)                                                │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌──────────┐ │
│  │ 📈 52W High│ │ 📉 52W Low │ │ 🔥 Volume  │ │ 💹 Momentum│ │ 📊 RSI   │ │
│  │ Breakout   │ │ Bounce     │ │ Spike      │ │ Leaders    │ │ Oversold │ │
│  │   (12)     │ │   (8)      │ │   (24)     │ │   (15)     │ │   (9)    │ │
│  └────────────┘ └────────────┘ └────────────┘ └────────────┘ └──────────┘ │
│                                                                              │
│  SCAN RESULTS - Volume Spike (24 stocks found)                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │ Symbol    │ LTP      │ Chg%   │ Volume  │ Avg Vol │ Signal    │ Trade  ││
│  │───────────│──────────│────────│─────────│─────────│───────────│────────││
│  │ TATASTEEL │ ₹142.50  │ +4.2%  │ 12.5M   │ 3.2M    │ 🟢 STRONG │ [BUY]  ││
│  │ HINDALCO  │ ₹485.20  │ +3.8%  │ 8.2M    │ 2.1M    │ 🟢 STRONG │ [BUY]  ││
│  │ JSWSTEEL  │ ₹825.00  │ +3.5%  │ 5.6M    │ 1.8M    │ 🟡 MEDIUM │ [BUY]  ││
│  │ VEDL      │ ₹312.80  │ +2.9%  │ 7.8M    │ 2.5M    │ 🟡 MEDIUM │ [BUY]  ││
│  │ COALINDIA │ ₹425.60  │ +2.1%  │ 4.2M    │ 1.4M    │ 🟢 STRONG │ [BUY]  ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  [🔄 Refresh] [📧 Alert Me] [📋 Add to Watchlist] [🤖 Send to Bot]          │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 7. Backtest & Analytics (Inspired by Streak + AlgoBulls)

### 7.1 Backtest Results
```
┌─────────────────────────────────────────────────────────────────────────────┐
│  📊 BACKTEST RESULTS - MA Crossover Strategy                                 │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  Period: 01 Jan 2024 - 25 Jan 2026  |  Universe: NIFTY 50  |  Capital: ₹5L │
│                                                                              │
│  EQUITY CURVE                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │  ₹7.5L │                                                    ___/‾      ││
│  │  ₹7.0L │                                           ___/‾‾‾‾           ││
│  │  ₹6.5L │                                  ___/‾‾‾‾                    ││
│  │  ₹6.0L │                        ___/‾‾‾‾‾                             ││
│  │  ₹5.5L │              ___/‾‾‾‾‾                                       ││
│  │  ₹5.0L │  ‾‾‾‾‾‾‾‾‾‾‾                                                ││
│  │        └──────────────────────────────────────────────────────────────││
│  │          Jan'24    Jul'24    Jan'25    Jul'25    Jan'26               ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  PERFORMANCE METRICS                                                         │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐       │
│  │ Total Return │ │ CAGR         │ │ Max Drawdown │ │ Sharpe Ratio │       │
│  │    +48.5%    │ │    22.8%     │ │    -12.4%    │ │     1.85     │       │
│  └──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘       │
│                                                                              │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐       │
│  │ Win Rate     │ │ Profit Factor│ │ Avg Win      │ │ Avg Loss     │       │
│  │    62.5%     │ │     2.1      │ │   +₹4,250    │ │   -₹2,100    │       │
│  └──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘       │
│                                                                              │
│  MONTHLY RETURNS HEATMAP                                                     │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │      │ Jan  │ Feb  │ Mar  │ Apr  │ May  │ Jun  │ Jul  │ Aug  │ ... │   ││
│  │ 2024 │ +2.1 │ +3.5 │ -1.2 │ +4.2 │ +1.8 │ -0.5 │ +3.1 │ +2.8 │     │   ││
│  │ 2025 │ +1.9 │ +4.1 │ +2.5 │ +3.8 │ -2.1 │ +5.2 │ +2.1 │ +1.5 │     │   ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  [📥 Download Report] [📄 Paper Trade] [🚀 Deploy Live]                     │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 8. Mobile-First Responsive Design

### 8.1 Mobile Dashboard
```
┌─────────────────────────────┐
│ ☰  CHETAK       🔔  👤      │
├─────────────────────────────┤
│                             │
│  Portfolio Value            │
│  ₹5,42,350                  │
│  +₹12,450 (+2.35%) Today    │
│                             │
├─────────────────────────────┤
│  ┌───────┐ ┌───────┐        │
│  │Running│ │ P&L   │        │
│  │  3    │ │+₹8.2K │        │
│  │ Bots  │ │ Today │        │
│  └───────┘ └───────┘        │
├─────────────────────────────┤
│  ACTIVE BOTS                │
│  ┌─────────────────────────┐│
│  │ MA Crossover    🟢 +5.2K││
│  │ RSI Scanner     🟡 +1.2K││
│  │ Breakout Pro    🔴 -0.8K││
│  └─────────────────────────┘│
├─────────────────────────────┤
│  WATCHLIST                  │
│  ┌─────────────────────────┐│
│  │ RELIANCE  2,850  +1.2%  ││
│  │ TCS       4,120  +0.8%  ││
│  │ INFY      1,520  -0.3%  ││
│  └─────────────────────────┘│
├─────────────────────────────┤
│  [📊] [🤖] [📈] [⚙️] [📋]  │
│  Home  Bots Chart Set  More │
└─────────────────────────────┘
```

---

## 9. Color Scheme & Design System

### 9.1 Light Theme
```css
/* Primary Colors */
--primary-blue: #2962FF;     /* Actions, CTAs */
--success-green: #00C853;    /* Profit, Buy, Success */
--danger-red: #FF1744;       /* Loss, Sell, Danger */
--warning-amber: #FFD600;    /* Warnings, Pending */

/* Background */
--bg-primary: #FFFFFF;
--bg-secondary: #F5F5F5;
--bg-card: #FFFFFF;

/* Text */
--text-primary: #212121;
--text-secondary: #757575;
```

### 9.2 Dark Theme (Preferred for Trading)
```css
/* Primary Colors */
--primary-blue: #448AFF;
--success-green: #69F0AE;
--danger-red: #FF5252;
--warning-amber: #FFD740;

/* Background */
--bg-primary: #121212;
--bg-secondary: #1E1E1E;
--bg-card: #252525;

/* Text */
--text-primary: #FFFFFF;
--text-secondary: #B0B0B0;
```

---

## 10. Key Differentiators from Competition

| Feature | Zerodha | Tradetron | AlgoBulls | **Chetak (Proposed)** |
|---------|---------|-----------|-----------|----------------------|
| AI Strategy Builder | ❌ | ❌ | ✅ | ✅ Enhanced |
| No-Code Builder | ✅ | ✅ | ✅ | ✅ Advanced |
| Python Coding | ❌ | ✅ | ✅ | ✅ |
| 50-Level Market Depth | ❌ | ❌ | ❌ | ✅ |
| Scalper Terminal | ❌ | ❌ | ❌ | ✅ |
| Options Payoff | ❌ | ✅ | ❌ | ✅ Enhanced |
| Strategy Marketplace | ❌ | ✅ | ✅ | ✅ |
| Multi-Broker Support | ❌ | ✅ | ✅ | ✅ |
| HFT Capable | ❌ | ❌ | ❌ | ✅ Rust Engine |
| Workspaces | ❌ | ❌ | ❌ | ✅ |
| WhatsApp Alerts | ❌ | ❌ | ❌ | ✅ |

---

## 11. Implementation Priority

### Phase 1 (Immediate - 2 weeks)
1. ✅ Workspace system with drag-drop widgets
2. ✅ Enhanced Market Watch (40 scripts, sparklines)
3. ✅ Quick Order Panel with keyboard shortcuts
4. ✅ Dark theme optimization

### Phase 2 (Short-term - 1 month)
1. 📋 No-Code Strategy Builder
2. 📋 Backtest Results Dashboard
3. 📋 Options Chain with Greeks
4. 📋 Stock Scanner (ScanX-style)

### Phase 3 (Medium-term - 2 months)
1. 📋 AI Strategy Builder (NLP)
2. 📋 Strategy Marketplace
3. 📋 50-Level Market Depth
4. 📋 Scalper Terminal

### Phase 4 (Long-term - 3 months)
1. 📋 Multi-Leg Options Builder
2. 📋 Social Trading Features
3. 📋 Mobile App
4. 📋 WhatsApp Integration

---

## 12. Conclusion

This hybrid UI proposal combines the best elements from India's leading trading platforms:

- **Clean, Minimalist Design** (Zerodha)
- **Powerful Strategy Building** (Streak + AlgoBulls)
- **Social/Marketplace Features** (Tradetron)
- **Professional Trading Tools** (Fyers + Upstox Pro)
- **Options Excellence** (Sensibull)
- **Modern UX** (Dhan)

The result is a comprehensive platform that serves both beginners (no-code, AI) and professionals (Python, HFT), while maintaining the performance and reliability expected of a high-frequency trading system.

---

*Document Version: 1.0*
*Created: January 25, 2026*
*Author: Chetak Development Team*
