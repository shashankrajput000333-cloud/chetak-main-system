# Designing Chetak: An Institutional-Grade Algorithmic Trading Platform UI for Indian Equities

## Executive Summary

Building an institutional-grade trading platform UI requires synthesizing design patterns from three distinct domains: high-frequency trading terminal architectures (Bloomberg, Refinitiv), India-specific market conventions (NSE circuit limits, FII/DII tracking, lakh formatting), and glass-cockpit information density standards from aviation and control systems. This research consolidates best practices from contemporary trading platforms, modern React performance optimization techniques, and purpose-built financial UI libraries to provide actionable architectural guidance for Chetak. The core recommendation is a **Glass Cockpit Information Hierarchy** combined with a **Dark Theme Financial Color System** using Tailwind CSS custom properties, underpinned by **Virtualized Streaming Data Patterns** for React 19 to handle 100+ ticks per second without jank. The architecture emphasizes **read-only dashboard philosophy** paired with **AI-Chat-gated mutations** through a three-tier safety model, consistent with control room design best practices that prioritize deliberate state transitions over immediate interaction.

---

## Section 1: Institutional Quant Terminal Design Language

### Bloomberg Terminal and Refinitiv Eikon as Foundational References

The design language of institutional trading platforms diverges fundamentally from consumer fintech applications[1]. Bloomberg Terminal, despite its reputation for opacity, employs a philosophy of **information density over discoverability**—every pixel carries market intelligence, arranged in non-hierarchical grids where order matters more than visual prominence. Refinitiv Data Platform's newer dashboards, shown through financial application examples[2], demonstrate a shift toward **semantic clarity**: each widget has a single, unambiguous purpose, and the layout enforces that purpose through visual containment and restricted interactivity patterns.

The core principle underlying these systems is **strict separation between monitoring and action**. The dashboard presents state; modifications occur through deliberate command sequences, often multi-step confirmations. This mirrors the design of critical systems beyond finance—nuclear control rooms segregate display surfaces from control surfaces, and NASA Mission Control centers enforce spatial and cognitive separation between monitoring (large public displays) and execution (consoles with physical switches).

### Typography for Institutional Trading

Institutional terminals employ **monospaced typography exclusively for quantitative data** (prices, volumes, percentages, timestamps) and **proportional sans-serif for UI labels and narrative content**. This distinction is deliberate: monospaced fonts—particularly those with slashed zeros and distinct similar-character glyphs—reduce misreading of critical numbers during rapid scanning. A trader scanning 20 positions on-screen must instantly distinguish \(0\) (zero) from \(O\) (letter O) and \(1\) (one) from \(l\) (lowercase L).

**Specific Tailwind + shadcn/ui implementation for Chetak:**

```css
/* tailwind.config.ts */
const config: Config = {
  theme: {
    fontFamily: {
      'mono-price': ['Inconsolata', 'Roboto Mono', 'monospace'],
      'mono-code': ['Source Code Pro', 'monospace'],
      'sans': ['Inter', 'Helvetica Neue', 'sans-serif'],
    },
  },
};

/* Use in component */
<span className="font-mono-price text-sm tracking-tight">
  ₹{formatIndianNumber(price)}
</span>

/* Avoid proportional serif for prices */
// ❌ DON'T: <span className="font-sans">₹1000</span>
```

The **lakh-based Indian number system** (₹1,23,45,678 rather than ₹12,345,678) requires explicit custom formatting. Tailwind's letter-spacing (tracking) should be set to `tight` or negative to prevent gaps in monospaced sequences, which breaks visual cohesion during rapid eye movement.

### Institutional Color Hierarchy

Bloomberg Terminal famously uses **minimal color**—primarily green and white on dark backgrounds, with red reserved for alarms or losses. Refinitiv Eikon adds marginal color variation but maintains strict meaning: colors are **status indicators, not aesthetic choices**[29]. Modern platforms recognize colorblind accessibility constraints and layer color with pattern, symbol, or text reinforcement.

**For Chetak's dark-only theme:**

- **Price state:** Green (uptick), Red (downtick), Gray (unchanged). Supplemented by directional arrows (↑↓) and percentage change magnitude
- **Order status:** Filled (subtle green tint), Pending (amber/yellow animated pulse), Cancelled (crossed out), Rejected (red with error icon)
- **Service health:** Green (operational), Amber (degraded latency >100ms), Red (down). Paired with status ring animation
- **Market regime:** TRENDING (blue gradient), MEAN_REVERTING (purple), VOLATILE (orange), RANDOM_WALK (gray). Visualized as background accent bars on regime indicator widget

**Practical Tailwind configuration:**

```typescript
/* tailwind.config.ts - Financial color tokens */
const config: Config = {
  theme: {
    colors: {
      // Price action (must work in dark-only mode)
      'price-up': 'rgb(34, 197, 94)',     // green-500, high contrast on black
      'price-down': 'rgb(239, 68, 68)',    // red-500
      'price-neutral': 'rgb(107, 114, 128)', // gray-500
      
      // Order states
      'order-filled': 'rgba(34, 197, 94, 0.2)',  // soft green background
      'order-pending': 'rgba(217, 119, 6, 0.3)', // amber with pulse
      'order-cancelled': 'rgba(107, 114, 128, 0.3)',
      'order-rejected': 'rgba(239, 68, 68, 0.2)',
      
      // Service health (also works in grayscale for accessibility)
      'service-healthy': 'rgb(34, 197, 94)',
      'service-degraded': 'rgb(217, 119, 6)',
      'service-down': 'rgb(239, 68, 68)',
      
      // Regime states (soft backgrounds, not primary colors)
      'regime-trending': 'rgba(59, 130, 246, 0.15)', // blue-500
      'regime-mean-reverting': 'rgba(168, 85, 247, 0.15)', // purple-500
      'regime-volatile': 'rgba(249, 115, 22, 0.15)', // orange-500
      'regime-random': 'rgba(107, 114, 128, 0.15)',  // gray
      
      // Data density backgrounds
      'row-hover': 'rgba(255, 255, 255, 0.03)',
      'row-selected': 'rgba(59, 130, 246, 0.08)',
    },
  },
};
```

This palette is **fundamentally different from consumer design systems**. Notice the use of `rgba()` with low alpha values (10-20%) for backgrounds—this prevents color from dominating and reduces eye strain during 8-hour trading sessions. Green-on-black and red-on-black are high-contrast enough that subtle background tints suffice.

### Information Density Patterns

Institutional terminals pack information ruthlessly[1][16]. A single row in a positions table might display: symbol, quantity, entry price, current price, P&L (absolute and %), unrealized change since open, % of portfolio, margin utilization, T1 liquidity (bid-ask spread), circuit limit band, FII holding %. This is **not excessive**—each field answers a specific trading decision question. Chetak's sortable tables with SEBI context expansion directly parallel this: base row shows essential data; expansion reveals decision context (signal confidence, regime, ML penalty, sizing method).

**Specific architectural pattern:**

```typescript
/* components/PositionsTable.tsx */
interface Position {
  symbol: string;
  qty: number;
  entryPrice: number;
  currentPrice: number;
  pnlAbsolute: number;
  pnlPercent: number;
  changeToday: number;
  portfolioPercent: number;
  marginUtil: number;
  spread: number; // tick spread
  circuitBand: 'none' | '2%' | '5%' | '10%' | '20%';
  fiiHolding: number;
  
  // SEBI expansion data
  acquiredDate?: Date;
  holdingType?: 'MTF' | 'CNC';
  settlementDate?: Date;
}

export function PositionRow({ position }: { position: Position }) {
  const [expanded, setExpanded] = useState(false);
  
  return (
    <>
      <tr 
        className="hover:bg-row-hover cursor-pointer"
        onClick={() => setExpanded(!expanded)}
      >
        {/* Compact view: symbol, qty, entry, current, P&L, % of portfolio */}
        <td className="px-3 py-2 font-mono-price text-sm">{position.symbol}</td>
        <td className="px-3 py-2 font-mono-price text-sm text-right">{position.qty}</td>
        <td className="px-3 py-2 font-mono-price text-xs text-gray-400">
          ₹{formatPrice(position.entryPrice)}
        </td>
        <td className="px-3 py-2 font-mono-price text-sm">
          <span className={position.currentPrice > position.entryPrice ? 'text-price-up' : 'text-price-down'}>
            ₹{formatPrice(position.currentPrice)}
          </span>
        </td>
        <td className={`px-3 py-2 font-mono-price text-sm ${position.pnlAbsolute > 0 ? 'text-price-up' : 'text-price-down'}`}>
          ₹{formatIndianNumber(position.pnlAbsolute)}
        </td>
        <td className="px-3 py-2 font-mono-price text-sm">
          <span className={position.pnlPercent > 0 ? 'text-price-up' : 'text-price-down'}>
            {position.pnlPercent > 0 ? '↑' : '↓'} {Math.abs(position.pnlPercent).toFixed(2)}%
          </span>
        </td>
      </tr>
      
      {/* Expanded: additional institutional context */}
      {expanded && (
        <tr className="bg-row-selected">
          <td colSpan={6} className="px-3 py-3">
            <div className="grid grid-cols-4 gap-4 text-xs">
              <div>
                <div className="text-gray-500">Margin Util</div>
                <div className="font-mono-price">{position.marginUtil.toFixed(2)}%</div>
              </div>
              <div>
                <div className="text-gray-500">Spread (ticks)</div>
                <div className="font-mono-price">{position.spread}</div>
              </div>
              <div>
                <div className="text-gray-500">Circuit Band</div>
                <div className="font-mono-price">{position.circuitBand}</div>
              </div>
              <div>
                <div className="text-gray-500">FII Holding</div>
                <div className="font-mono-price">{position.fiiHolding.toFixed(2)}%</div>
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
```

This pattern balances **progressive disclosure**—new traders see essential data; experienced traders access full context with one click. It avoids information overload while respecting institutional expectations.

---

## Section 2: Indian Trading Platform UI Patterns and Market-Specific Conventions

### NSE-Specific Visual Language

Zerodha Kite and Upstox Pro, the dominant Indian equity trading platforms[9][10], establish UX patterns that Chetak must respect to feel native to Indian traders. These platforms visually separate equity and derivatives trading, display circuit limits prominently (critical for Indian markets where ₹1 crore+ positions can hit 10% or 20% circuit bands), and integrate FII/DII data as first-class information, not secondary analytics.

**NSE Circuit Limit Display Pattern:**

Indian exchanges use dynamic circuit limits: if a stock's upper or lower circuit limit is reached, subsequent trading is restricted and a cooldown period applies before the limit band widens[47]. This is visually different from global markets' circuit breakers (momentary halt). Chetak must display circuit band status on every position and watchlist entry.

```typescript
/* components/CircuitLimitBand.tsx */
interface CircuitBandProps {
  current: number;
  upper: number;
  lower: number;
  limitPercent: '2%' | '5%' | '10%' | '20%';
  status: 'normal' | 'upper_hit' | 'lower_hit' | 'cooldown';
}

export function CircuitLimitBand({ current, upper, lower, limitPercent, status }: CircuitBandProps) {
  const percentage = ((current - lower) / (upper - lower)) * 100;
  
  const statusConfig = {
    normal: { bg: 'bg-gray-700', borderColor: 'border-gray-600' },
    upper_hit: { bg: 'bg-red-900', borderColor: 'border-red-600' },
    lower_hit: { bg: 'bg-green-900', borderColor: 'border-green-600' },
    cooldown: { bg: 'bg-yellow-900', borderColor: 'border-yellow-600' },
  };
  
  const config = statusConfig[status];
  
  return (
    <div className={`relative h-8 ${config.bg} border ${config.borderColor} rounded`}>
      {/* Lower limit line */}
      <div className="absolute left-0 top-0 bottom-0 w-0.5 bg-gray-500" />
      
      {/* Upper limit line */}
      <div className="absolute right-0 top-0 bottom-0 w-0.5 bg-gray-500" />
      
      {/* Current price position */}
      <div
        className="absolute top-0 bottom-0 w-1 bg-white"
        style={{ left: `${percentage}%` }}
      >
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 text-xs font-mono-price whitespace-nowrap">
          {percentage.toFixed(0)}%
        </div>
      </div>
      
      {/* Label */}
      <div className="absolute bottom-full left-0 text-xs text-gray-400 mb-1">
        {limitPercent} Band • {status === 'cooldown' ? '🟡 Cooldown' : 'Normal'}
      </div>
    </div>
  );
}
```

This widget visualizes the probability of hitting circuit limits, helping traders size positions appropriately. It's mandatory for Indian equities but absent from global platforms.

### FII/DII Flow and Market Depth

Indian traders obsessively monitor FII (Foreign Institutional Investor) and DII (Domestic Institutional Investor) flows. Groww and major brokers display this in real-time dashboards. The table structure shown in search result [13] reveals the standard format: Date, Gross Buy, Gross Sell, Net Buy/Sell for both FII and DII.

**Chetak dashboard widget pattern:**

```typescript
/* components/FIIDIIFlowWidget.tsx */
interface FlowData {
  date: Date;
  fiiGrossBuy: number;
  fiiGrossSell: number;
  diiGrossBuy: number;
  diiGrossSell: number;
}

export function FIIDIIFlowWidget({ flows }: { flows: FlowData[] }) {
  const latest = flows[flows.length - 1];
  const fiiNet = latest.fiiGrossBuy - latest.fiiGrossSell;
  const diiNet = latest.diiGrossBuy - latest.diiGrossSell;
  
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-4">
        {/* FII */}
        <div className="bg-gray-900 border border-gray-800 rounded p-3">
          <div className="text-xs text-gray-500 mb-2">FII Net Activity</div>
          <div className={`font-mono-price text-lg ${fiiNet > 0 ? 'text-price-up' : 'text-price-down'}`}>
            ₹{formatIndianNumber(fiiNet)} Cr
          </div>
          <div className="text-xs text-gray-400 mt-1">
            Buy: ₹{formatIndianNumber(latest.fiiGrossBuy)} | 
            Sell: ₹{formatIndianNumber(latest.fiiGrossSell)}
          </div>
        </div>
        
        {/* DII */}
        <div className="bg-gray-900 border border-gray-800 rounded p-3">
          <div className="text-xs text-gray-500 mb-2">DII Net Activity</div>
          <div className={`font-mono-price text-lg ${diiNet > 0 ? 'text-price-up' : 'text-price-down'}`}>
            ₹{formatIndianNumber(diiNet)} Cr
          </div>
          <div className="text-xs text-gray-400 mt-1">
            Buy: ₹{formatIndianNumber(latest.diiGrossBuy)} | 
            Sell: ₹{formatIndianNumber(latest.diiGrossSell)}
          </div>
        </div>
      </div>
      
      {/* Mini chart showing trend */}
      <AreaChart data={flows} margin={{ top: 5, right: 5, left: 5, bottom: 5 }}>
        <XAxis dataKey="date" style={{ fontSize: '10px' }} />
        <YAxis style={{ fontSize: '10px' }} />
        <Area dataKey={(d) => d.fiiGrossBuy - d.fiiGrossSell} stroke="rgb(34, 197, 94)" fill="rgba(34, 197, 94, 0.1)" />
      </AreaChart>
    </div>
  );
}
```

Positioning this widget prominently—likely on the default trading workspace—signals to Indian institutional traders that Chetak understands their market context. This is a **native pattern** that cannot be borrowed from global platforms.

### Market Depth (L2) and Bulk/Block Deals

Level 2 market data (bid-ask ladder) displayed with 5-level depth is standard in Zerodha Kite. More importantly, block deal indicators (trades ≥₹1 crore) appear on charts and order books[49]. This requires real-time integration with NSE block deal feeds.

**Lightweight-charts integration with depth-of-market overlay:**

```typescript
/* components/ChartWithDOM.tsx */
import { createChart } from 'lightweight-charts';

export function ChartWithDOM() {
  const chartRef = useRef<HTMLDivElement>(null);
  const [depth, setDepth] = useState<{ bid: Array<[number, number]>; ask: Array<[number, number]> }>({ bid: [], ask: [] });
  
  useEffect(() => {
    const chart = createChart(chartRef.current!, {
      layout: { background: { color: '#000' } },
      timeScale: { timeVisible: true },
      height: 400,
    });
    
    const candlestickSeries = chart.addCandlestickSeries({
      upColor: '#22c55e',
      downColor: '#ef4444',
      borderUpColor: '#22c55e',
      borderDownColor: '#ef4444',
    });
    
    // Subscribe to DOM updates
    domStream.subscribe((domData) => {
      setDepth(domData);
    });
    
    return () => chart.remove();
  }, []);
  
  return (
    <div className="relative">
      <div ref={chartRef} />
      
      {/* Depth overlay: bid (green) on left, ask (red) on right */}
      <div className="absolute top-0 right-0 w-32 bg-black bg-opacity-50 p-2 text-xs font-mono-price">
        <div className="text-gray-500 mb-1">ASK</div>
        {depth.ask.slice(0, 5).map(([price, qty], i) => (
          <div key={i} className="flex justify-between text-price-down mb-0.5">
            <span>₹{formatPrice(price)}</span>
            <span>{qty}</span>
          </div>
        ))}
      </div>
      
      <div className="absolute top-0 left-0 w-32 bg-black bg-opacity-50 p-2 text-xs font-mono-price">
        <div className="text-gray-500 mb-1">BID</div>
        {depth.bid.slice(0, 5).reverse().map(([price, qty], i) => (
          <div key={i} className="flex justify-between text-price-up mb-0.5">
            <span>{qty}</span>
            <span>₹{formatPrice(price)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
```

---

## Section 3: Algo-Specific Dashboard Widgets and Systematic Trader Visualizations

### Beyond Consumer Fintech: Quant-Grade Visualizations

Systematic traders require visualizations that reveal **strategy behavior, not just P&L**. Bloomberg Terminal and QuantConnect's backtesting dashboards show:

- **Equity curves with underwater (drawdown) plots:** Two linked visualizations showing cumulative profit over time (top) and the percentage below peak (bottom)[17][40]. This reveals psychological risk—a 30% drawdown feels different than a 2% drawdown, even if final P&L is identical.
- **Win rate vs average win/loss ratio scatter:** Positioned in a 2D space where X-axis is win rate (0-100%) and Y-axis is ratio of average profitable trade to average loss. Regimes cluster visually—mean-reversion systems move right (high win rate, lower ratio); momentum systems move up (lower win rate, higher ratio).
- **Rolling Sharpe and Sortino ratios:** Time-series visualization showing performance decay[19][21]. A strategy with rolling Sharpe degrading from 2.0 to 0.5 signals regime change or parameter drift.
- **Trade clustering and time-of-day heatmaps:** P&L visualization by hour of NSE trading day (9:15-15:30 IST). Reveals if strategy has time-of-day bias (e.g., strong at open, weak at close).

**Implementation pattern for Chetak:**

```typescript
/* widgets/StrategyAnalyticsWidget.tsx */
interface StrategyMetrics {
  equityCurve: Array<{ date: Date; value: number }>;
  trades: Array<{
    entryTime: Date;
    exitTime: Date;
    pnl: number;
    winRate: number;
  }>;
  rollingMetrics: Array<{
    date: Date;
    sharpe: number;
    sortino: number;
    maxDD: number;
  }>;
}

export function StrategyAnalyticsWidget({ strategy }: { strategy: StrategyMetrics }) {
  // 1. Equity curve + underwater drawdown
  const underwaterData = strategy.equityCurve.map((point, i) => {
    const peak = Math.max(...strategy.equityCurve.slice(0, i + 1).map(p => p.value));
    return {
      ...point,
      drawdown: ((point.value - peak) / peak) * 100,
    };
  });
  
  return (
    <div className="space-y-4">
      {/* Equity Curve */}
      <div>
        <h4 className="text-xs text-gray-500 mb-2 uppercase">Equity Curve</h4>
        <LineChart data={strategy.equityCurve} margin={{ top: 10, right: 10, left: 10, bottom: 10 }}>
          <XAxis dataKey="date" style={{ fontSize: '10px' }} />
          <YAxis style={{ fontSize: '10px' }} />
          <Line dataKey="value" stroke="rgb(59, 130, 246)" dot={false} />
        </LineChart>
      </div>
      
      {/* Underwater (Drawdown) */}
      <div>
        <h4 className="text-xs text-gray-500 mb-2 uppercase">Drawdown %</h4>
        <AreaChart data={underwaterData}>
          <Area dataKey="drawdown" fill="rgba(239, 68, 68, 0.3)" stroke="rgb(239, 68, 68)" />
        </AreaChart>
      </div>
      
      {/* Rolling Sharpe/Sortino */}
      <div>
        <h4 className="text-xs text-gray-500 mb-2 uppercase">Rolling Sharpe Ratio</h4>
        <LineChart data={strategy.rollingMetrics}>
          <Line dataKey="sharpe" stroke="rgb(34, 197, 94)" />
          <ReferenceLine y={1} stroke="rgba(107, 114, 128, 0.5)" strokeDasharray="3,3" />
        </LineChart>
      </div>
      
      {/* Time-of-day heatmap */}
      <TimeOfDayHeatmap trades={strategy.trades} />
    </div>
  );
}

/* Heatmap showing P&L by hour */
function TimeOfDayHeatmap({ trades }: { trades: StrategyMetrics['trades'] }) {
  const hourlyPnL = Array(7).fill(0); // 9:15-16:00 NSE hours
  trades.forEach((trade) => {
    const hour = trade.entryTime.getHours();
    const idx = hour - 9; // NSE opens at 09:15
    if (idx >= 0 && idx < 7) {
      hourlyPnL[idx] += trade.pnl;
    }
  });
  
  return (
    <div className="flex gap-1">
      {hourlyPnL.map((pnl, i) => {
        const isPositive = pnl > 0;
        const intensity = Math.min(Math.abs(pnl) / 10000, 1); // Normalize
        return (
          <div
            key={i}
            className="flex-1 h-16 rounded"
            style={{
              backgroundColor: isPositive
                ? `rgba(34, 197, 94, ${intensity})`
                : `rgba(239, 68, 68, ${intensity})`,
            }}
            title={`${9 + i}:00 - P&L: ₹${pnl.toFixed(0)}`}
          />
        );
      })}
    </div>
  );
}
```

### Strategy Correlation and Regime Transitions

For traders running multiple strategies, a **correlation matrix heatmap** reveals which strategies move together (dangerous for risk concentration) and which provide diversification benefits. Libraries like Nivo or custom Canvas rendering can create interactive heatmaps.

**Regime transition diagram:**

```typescript
/* components/RegimeTransitionDiagram.tsx */
interface Regime {
  name: 'TRENDING' | 'MEAN_REVERTING' | 'VOLATILE' | 'RANDOM_WALK';
  probability: number;
  strategies: {
    name: string;
    sharpe: number;
    status: 'active' | 'paused' | 'warming';
  }[];
}

export function RegimeTransitionDiagram({ current, previous }: { current: Regime; previous: Regime }) {
  const regimeColors = {
    TRENDING: 'bg-blue-900',
    MEAN_REVERTING: 'bg-purple-900',
    VOLATILE: 'bg-orange-900',
    RANDOM_WALK: 'bg-gray-900',
  };
  
  return (
    <div className="space-y-4">
      {/* Current regime */}
      <div className={`p-4 rounded border ${regimeColors[current.name]} border-gray-700`}>
        <div className="flex justify-between items-center mb-3">
          <div>
            <h4 className="text-sm font-semibold">{current.name}</h4>
            <div className="text-xs text-gray-400">Confidence: {(current.probability * 100).toFixed(0)}%</div>
          </div>
          <div className="w-20 h-20 rounded-full border-4 border-current flex items-center justify-center text-lg font-mono-price">
            {(current.probability * 100).toFixed(0)}%
          </div>
        </div>
        
        {/* Strategies in this regime */}
        <div className="space-y-1">
          {current.strategies.map((strategy) => (
            <div key={strategy.name} className="flex justify-between text-xs">
              <span>{strategy.name}</span>
              <div className="flex gap-2">
                <span className="text-gray-500">Sharpe: {strategy.sharpe.toFixed(2)}</span>
                <span className={`px-1.5 py-0.5 rounded text-xs ${
                  strategy.status === 'active' ? 'bg-green-900' :
                  strategy.status === 'paused' ? 'bg-yellow-900' : 'bg-blue-900'
                }`}>
                  {strategy.status}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
      
      {/* Transition arrow */}
      {previous.name !== current.name && (
        <div className="text-center text-xs text-gray-500">
          ↓ Regime change from {previous.name} ↓
        </div>
      )}
    </div>
  );
}
```

---

## Section 4: Glass Cockpit UX Architecture for Read-Only Dashboards

### Design Philosophy: Monitoring vs. Control Separation

Aviation glass cockpits (Airbus A380, Boeing 787) and nuclear control rooms enforce **strict spatial separation between information displays and control surfaces**. Pilots do not push buttons in the middle of the instrument panel; controls are concentrated in a dedicated area below or to the side. This reduces accidental commands and clarifies cognitive workflow: first understand state, then decide action, then execute deliberately.

Chetak's glass cockpit philosophy directly parallels this: **the dashboard is read-only; all mutations occur through the AI Chat layer with multi-tier PIN verification**. This is not a limitation—it is a feature that prevents catastrophic "fat-finger" errors.

### Information Architecture Hierarchy

NASA Mission Control organizes dense real-time data through **functional domains with clear visual boundaries**. Ground controllers for life support systems sit at one console; flight dynamics officers at another. Data is never visually mixed. Each console shows:

1. **Current state** (large, high-contrast)
2. **Relevant history** (small, reference data)
3. **Alerts** (flashing, bold color)
4. **Decision support** (computed values, recommendations)

**Applying to Chetak dashboard:**

```typescript
/* layouts/DashboardGlassCockpit.tsx */
export function DashboardGlassCockpit() {
  return (
    <div className="grid grid-cols-24 gap-2 h-screen overflow-hidden bg-black">
      {/* Header: Critical system state (1 row, always visible) */}
      <div className="col-span-24 bg-gradient-to-r from-gray-900 to-gray-800 border-b border-gray-700 px-4 py-3">
        <AuroraHeader /> {/* Day P&L, system status, IST clock */}
      </div>
      
      {/* Main content grid */}
      <div className="col-span-24 grid grid-cols-24 gap-2 overflow-y-auto flex-1">
        {/* Left sidebar: Active positions (smallest first: symbol, qty, entry, current, P&L %) */}
        <div className="col-span-6">
          <PositionsWidget />
        </div>
        
        {/* Center-left: Live chart + market depth */}
        <div className="col-span-9">
          <ChartWithDOM />
        </div>
        
        {/* Center-right: Active orders + recent fills */}
        <div className="col-span-4">
          <OrdersRecentWidget />
        </div>
        
        {/* Right sidebar: Risk monitor (margin, daily loss limit, VaR) */}
        <div className="col-span-5">
          <RiskMonitorWidget />
        </div>
      </div>
      
      {/* Secondary row: Strategies, signals, P&L calendar */}
      <div className="col-span-24 grid grid-cols-24 gap-2 h-1/3">
        <div className="col-span-8">
          <StrategiesWidget />
        </div>
        <div className="col-span-8">
          <SignalsWidget />
        </div>
        <div className="col-span-8">
          <PnLCalendarWidget />
        </div>
      </div>
      
      {/* Footer: Service health + session timer */}
      <div className="col-span-24 bg-gray-900 border-t border-gray-700 px-4 py-2 flex justify-between items-center">
        <ServiceHealthFooter />
        <SessionTimer />
      </div>
    </div>
  );
}
```

**Key architectural decisions:**

1. **Positions (left):** Smallest visual width but highest eye-movement priority. Positioned where eyes naturally scan first.
2. **Chart (center):** Largest space, but annotated with depth-of-market (read-only) and entry/exit levels (historical, not interactive).
3. **Orders (right):** Secondary but critical. Shows state of submitted commands, not for placing new orders.
4. **Risk (far right):** Alarms-first design. If margin exceeds 80%, background flashes red. If daily loss limit is 70% consumed, a warning badge appears.
5. **Strategies, signals, calendar (bottom):** Context and analytics, lower priority than active risk monitoring.

### Preventing Accidental Commands

The read-only dashboard prevents the most dangerous mistakes: clicking a "sell all" button by accident. However, the AI Chat layer must have **confirmation barriers** for T2 (Financial) and T3 (Emergency) commands[45].

```typescript
/* components/AIChat/CommandExecutor.tsx */
type SafetyTier = 'T0' | 'T1' | 'T2' | 'T3';

interface Command {
  tier: SafetyTier;
  action: string;
  params: Record<string, any>;
}

export function CommandExecutor({ command }: { command: Command }) {
  const [pinEntered, setPinEntered] = useState('');
  const [confirmDialogOpen, setConfirmDialogOpen] = useState(true);
  
  const requiresPIN = ['T2', 'T3'].includes(command.tier);
  const requiresConfirmation = command.tier === 'T3';
  
  if (requiresConfirmation && confirmDialogOpen) {
    return (
      <AlertDialog open={confirmDialogOpen}>
        <AlertDialogContent className="border-red-900 bg-red-950">
          <AlertDialogTitle className="text-red-400">Tier {command.tier} Command Confirmation</AlertDialogTitle>
          <AlertDialogDescription className="text-red-200">
            You are about to execute: <strong>{command.action}</strong>
            <br />
            This action <strong>cannot be undone</strong>. Review carefully.
          </AlertDialogDescription>
          <div className="my-4 p-3 bg-red-900 border border-red-700 rounded text-sm font-mono-code text-red-100">
            {JSON.stringify(command.params, null, 2)}
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction 
              onClick={() => setConfirmDialogOpen(false)}
              className="bg-red-700 hover:bg-red-800"
            >
              I understand the risk. Continue.
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    );
  }
  
  if (requiresPIN) {
    return (
      <div className="space-y-4">
        <div className="text-xs text-gray-500">Enter PIN to execute Tier {command.tier} command</div>
        <div className="flex gap-2">
          <input
            type="password"
            value={pinEntered}
            onChange={(e) => setPinEntered(e.target.value)}
            className="flex-1 bg-gray-900 border border-gray-700 rounded px-3 py-2 font-mono-code text-sm"
            placeholder="••••"
          />
          <button
            onClick={() => executeCommand(pinEntered)}
            className="px-4 py-2 bg-blue-900 hover:bg-blue-800 rounded text-sm"
          >
            Execute
          </button>
        </div>
      </div>
    );
  }
  
  // T0/T1: Execute immediately
  return (
    <div className="text-xs text-green-400">
      ✓ Executed: {command.action}
    </div>
  );
}
```

This three-tier safety model prevents accidental T2/T3 commands while allowing fast T0/T1 execution (read operations, configuration changes).

---

## Section 5: High-Performance React Patterns for Streaming Financial Data

### Handling 100+ Ticks Per Second Without Jank

The fundamental challenge: NSE can emit 100+ ticks per second for liquid instruments (NIFTY 50 components). Each tick updates prices, bid/ask spreads, volumes, and potentially P&L. Naive React state updates (re-rendering the entire position table) causes frame drops and sluggish UI.

**The solution spans multiple layers:**

#### Layer 1: Zustand Selector Optimization

Zustand 5 supports granular subscriptions[26]. A component subscribes only to the data it renders, preventing unnecessary re-renders.

```typescript
/* store/marketData.ts */
import { create } from 'zustand';
import { subscribeWithSelector } from 'zustand/react';

interface Tick {
  symbol: string;
  price: number;
  bid: number;
  ask: number;
  volume: number;
  timestamp: number;
}

interface MarketDataStore {
  ticks: Record<string, Tick>;
  updateTick: (tick: Tick) => void;
}

export const useMarketDataStore = create<MarketDataStore>()(
  subscribeWithSelector((set) => ({
    ticks: {},
    updateTick: (tick) =>
      set((state) => ({
        ticks: {
          ...state.ticks,
          [tick.symbol]: tick,
        },
      })),
  }))
);

// ✅ Component only re-renders when THIS symbol's tick changes
export function PriceCell({ symbol }: { symbol: string }) {
  const tick = useMarketDataStore(
    (state) => state.ticks[symbol],
    (a, b) => a?.price === b?.price && a?.bid === b?.bid // shallow equality
  );
  
  return <span className="font-mono-price">{tick?.price.toFixed(2)}</span>;
}
```

This single change reduces re-render count from 100+ per second to exactly 1 per symbol per tick. **Critical.**

#### Layer 2: Virtual Scrolling for Order Books and Position Tables

Order book with 5-level depth might display 1000+ rows when multiplied across 100 watched symbols. Virtual scrolling (rendering only visible rows) reduces DOM nodes from 5000 to ~50[23].

```typescript
/* components/VirtualizedOrderBook.tsx */
import { FixedSizeList } from 'react-window';

export function VirtualizedOrderBook({ symbol }: { symbol: string }) {
  const [depth, setDepth] = useState<{ bid: [number, number][]; ask: [number, number][] }>({ bid: [], ask: [] });
  
  // Subscribe to depth updates for this symbol
  useEffect(() => {
    const unsubscribe = depthStream.subscribe(symbol, (newDepth) => {
      setDepth(newDepth);
    });
    return unsubscribe;
  }, [symbol]);
  
  const items = [
    ...depth.ask.slice().reverse(), // Ask levels (highest first)
    { separator: true },
    ...depth.bid, // Bid levels
  ];
  
  return (
    <FixedSizeList
      height={400}
      itemCount={items.length}
      itemSize={24}
      width="100%"
    >
      {({ index, style }) => {
        const item = items[index];
        if (item.separator) {
          return <div style={style} className="border-t border-gray-700" />;
        }
        return (
          <div style={style} className="flex justify-between px-2 font-mono-price text-xs">
            <span className={item.level > 0 ? 'text-price-down' : 'text-price-up'}>
              ₹{item.level.toFixed(2)}
            </span>
            <span className="text-gray-400">{item.quantity}</span>
          </div>
        );
      }}
    </FixedSizeList>
  );
}
```

#### Layer 3: Web Workers for Data Processing

Expensive computations (rolling averages, regime detection, P&L calculations) run off the main thread in a Web Worker. The worker processes raw ticks, emits only changes, and the main thread receives computed updates.

```typescript
/* workers/marketDataProcessor.ts */
self.onmessage = (event: MessageEvent<Tick>) => {
  const tick = event.data;
  
  // Compute rolling 20-tick average
  const avg = computeRollingAverage(tick);
  
  // Detect regime change
  const regime = detectRegime(avg);
  
  // Emit only meaningful updates
  if (regime !== previousRegime) {
    self.postMessage({ type: 'REGIME_CHANGE', payload: { symbol: tick.symbol, regime } });
  }
  
  if (Math.abs(tick.price - previousPrice) > MIN_PRICE_CHANGE) {
    self.postMessage({ type: 'PRICE_UPDATE', payload: tick });
  }
};

/* Main thread */
const worker = new Worker(new URL('./workers/marketDataProcessor', import.meta.url), { type: 'module' });

websocket.on('tick', (tick) => {
  worker.postMessage(tick);
});

worker.onmessage = (event) => {
  if (event.data.type === 'REGIME_CHANGE') {
    useStrategyStore.setState({ regime: event.data.payload.regime });
  }
  if (event.data.type === 'PRICE_UPDATE') {
    useMarketDataStore.getState().updateTick(event.data.payload);
  }
};
```

#### Layer 4: Canvas-Based Rendering for High-Frequency Updates

For animated elements (moving price tickers, heatmaps with 100+ cells updating per second), Canvas outperforms DOM by 10x+ due to elimination of layout thrashing[24].

```typescript
/* components/TickerCanvas.tsx */
export function TickerCanvas({ positions }: { positions: Position[] }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number>();
  
  useEffect(() => {
    const canvas = canvasRef.current!;
    const ctx = canvas.getContext('2d')!;
    
    const animate = () => {
      ctx.fillStyle = '#000';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      
      ctx.font = 'monospace 12px';
      ctx.fillStyle = '#22c55e';
      
      positions.forEach((pos, i) => {
        const y = i * 20;
        ctx.fillText(
          `${pos.symbol} ${pos.pnlPercent > 0 ? '↑' : '↓'} ${Math.abs(pos.pnlPercent).toFixed(2)}%`,
          10,
          y + 15
        );
      });
      
      animationRef.current = requestAnimationFrame(animate);
    };
    
    animate();
    return () => cancelAnimationFrame(animationRef.current!);
  }, [positions]);
  
  return <canvas ref={canvasRef} width={300} height={positions.length * 20} />;
}
```

#### Layer 5: requestAnimationFrame Batching

Instead of updating state on every tick, batch updates to the next animation frame (~16.67ms for 60 FPS). Zustand can implement this pattern:

```typescript
/* store/marketDataBatched.ts */
let pendingUpdates: Record<string, Tick> = {};
let rafId: number | null = null;

const flushUpdates = () => {
  useMarketDataStore.setState((state) => ({
    ticks: { ...state.ticks, ...pendingUpdates },
  }));
  pendingUpdates = {};
  rafId = null;
};

export const updateTickBatched = (tick: Tick) => {
  pendingUpdates[tick.symbol] = tick;
  
  if (!rafId) {
    rafId = requestAnimationFrame(flushUpdates);
  }
};

// WebSocket handler
websocket.on('tick', (tick) => {
  updateTickBatched(tick);
});
```

**Combined effect:** Batching + virtual scrolling + Zustand selectors + Web Workers reduces a 60+ FPS jank scenario to stable 59-60 FPS with 100+ ticks per second.

---

## Section 6: Dark Theme Color System for Indian Market Trading and Colorblind Accessibility

### Core Palette Design

An 8+ hour trading day (9:15 AM - 4:00 PM IST) requires a color palette that prevents eye strain while maintaining high contrast for critical data. Pure black backgrounds are harsh; off-black is better[29].

```css
/* tailwind.config.ts - Dark theme base */
const config: Config = {
  theme: {
    colors: {
      // Backgrounds: gradient from off-black to very dark gray
      'bg-primary': '#0a0a0a',    // ~99% black
      'bg-secondary': '#111111',  // container backgrounds
      'bg-tertiary': '#1a1a1a',   // card/widget backgrounds
      'bg-hover': 'rgba(255, 255, 255, 0.03)',
      'bg-selected': 'rgba(59, 130, 246, 0.08)',
      
      // Text
      'text-primary': '#f0f0f0',    // ~95% white, not pure white
      'text-secondary': '#a0a0a0',  // ~60% gray, for labels
      'text-tertiary': '#606060',   // ~35% gray, for hints
      
      // Prices and values
      'profit': '#22c55e',  // green-500, WCAG AAA contrast on black
      'loss': '#ef4444',    // red-500
      'neutral': '#6b7280', // gray-500
      
      // Interactive states
      'interactive-hover': 'rgba(59, 130, 246, 0.1)',
      'interactive-active': 'rgba(59, 130, 246, 0.2)',
      'interactive-focus': 'rgba(59, 130, 246, 0.3)',
    },
  },
};
```

**Why these specific values?**

- **RGB(34, 197, 94)** for green has a contrast ratio of 9.7:1 against black—exceeds WCAG AAA
- **RGB(239, 68, 68)** for red has 7.2:1 contrast—exceeds WCAG AA
- **Off-black (#0a0a0a vs #000000)** reduces eye strain without losing contrast[29]
- **Text as ~95% white** (not #ffffff) mimics paper rather than emitting harsh light

### Colorblind-Safe Palette

Approximately 8% of males have color blindness (protanopia, deuteranopia, tritanopia). A trading platform must function in grayscale and for all three types.

**Testing with Coblis simulator:**

- **Protanopia** (red-blind): Use red + blue or red + cyan combinations. Do NOT use red + green alone.
- **Deuteranopia** (green-blind): Use blue + yellow or blue + magenta. Do NOT rely on green for distinction.
- **Tritanopia** (blue-yellow blind): Rare; use red/green combinations.

**Implementation:**

```typescript
/* hooks/useColorblindMode.ts */
type ColorblindType = 'normal' | 'protanopia' | 'deuteranopia' | 'tritanopia';

export const colorblindPalettes: Record<ColorblindType, Record<string, string>> = {
  normal: {
    profit: '#22c55e', // green
    loss: '#ef4444',   // red
    neutral: '#6b7280',
  },
  protanopia: {
    // Red-blind: use blue + yellow
    profit: '#3b82f6', // blue
    loss: '#fbbf24',   // amber/yellow
    neutral: '#6b7280',
  },
  deuteranopia: {
    // Green-blind: use blue + magenta
    profit: '#3b82f6',   // blue
    loss: '#d946ef',     // magenta/fuchsia
    neutral: '#6b7280',
  },
  tritanopia: {
    // Blue-yellow blind (rare): use red + green
    profit: '#22c55e',
    loss: '#ef4444',
    neutral: '#6b7280',
  },
};

export function useColorblindPalette(type: ColorblindType = 'normal') {
  return colorblindPalettes[type];
}

/* Component usage */
export function PnLDisplay({ pnl }: { pnl: number }) {
  const { colorblind } = useSettingsStore();
  const palette = useColorblindPalette(colorblind);
  
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-gray-500">P&L:</span>
      <span 
        className="font-mono-price font-semibold"
        style={{ color: pnl > 0 ? palette.profit : palette.loss }}
      >
        {pnl > 0 ? '↑' : '↓'} ₹{Math.abs(pnl).toFixed(2)}
      </span>
    </div>
  );
}
```

Additionally, **always pair color with symbols or text**. Never rely on color alone to convey meaning.

### Status Color Matrix for Trading Context

Different information types require different color semantics. The mapping must be **consistent across the platform** and **semantically accurate** (green = good, red = bad applies universally).

| Element | Good/Active | Caution/Pending | Bad/Error | Neutral |
|---------|------------|-----------------|-----------|---------|
| **Order Status** | Filled (✓ green) | Pending (⏳ amber) | Rejected (✗ red) | New (gray) |
| **Strategy Status** | Active (🟢 green) | Warming (🟡 amber) | Halted (🔴 red) | Paused (⚪ gray) |
| **Service Health** | OK (green) | Degraded (amber) | Down (red) | — |
| **Market Regime** | Aligned (blue) | Transitioning (amber) | Hostile (red) | Neutral (gray) |
| **Margin Utilization** | <60% (green) | 60-80% (amber) | >80% (red) | — |

---

## Section 7: Modern Financial UI Libraries for React (2025-2026 Landscape)

### Chart Libraries for Institutional Trading

#### Lightweight-Charts (TradingView)

Lightweight-charts v5 is purpose-built for candlestick charts with minimal overhead. Renders via Canvas, supports real-time updates, and includes native support for volume bars and moving averages.

```bash
npm install lightweight-charts
```

**Advantages:**
- Financial-specific (candlestick, OHLC, Renko, Heikin-Ashi natively)
- Canvas rendering = fast (60 FPS at 4K resolution)
- Real-time tick updates without full re-render
- Time scale handles NSE sessions natively

**Disadvantages:**
- Less flexible for custom visualizations
- No built-in annotations (though possible via plugins)

#### AG Charts (AG Grid)

AG Charts v13+ (2025 release) optimized for high-frequency data. Supports 30+ chart types, including heatmaps and scatter plots for algorithmic trader analytics[33].

```bash
npm install ag-charts-react
```

**Advantages:**
- Financial charts + analytics charts in one library
- Real-time series updates with minimal re-render
- TypeScript-first API
- Enterprise-grade performance

**Disadvantages:**
- Commercial license (though free tier available)
- Heavier bundle than lightweight-charts

#### Recharts (React component wrapper)

If building all-purpose dashboard widgets (P&L calendar, FII/DII flows, rolling metrics), Recharts provides composable React components with good defaults[36].

```bash
npm install recharts
```

**Key optimization for Chetak:** Recharts' default behavior causes re-renders on every prop change. Isolate data-heavy charts into memoized components:

```typescript
/* Avoid: This component re-renders unnecessarily */
function BadChart({ allMarketData }) {
  return <LineChart data={allMarketData.equityCurve}>{/* ... */}</LineChart>;
}

/* Good: Memoize with only required data */
const EquityCurveChart = React.memo(function EquityCurveChart({ data }) {
  return <LineChart data={data}>{/* ... */}</LineChart>;
}, (prevProps, nextProps) => prevProps.data === nextProps.data);
```

#### SciChart.js (Specialized Time Series)

For ultra-high-frequency scenarios (1000+ data points updating every millisecond), SciChart uses native Canvas WebGL acceleration.

```bash
npm install scichart
```

**Use case:** Real-time order book heatmap where 50 price levels × 60 updates/second = 3000 DOM mutations. Canvas-based rendering handles this with 1ms latency.

### Component Libraries and Design Systems

#### shadcn/ui + Tailwind CSS

Chetak's chosen stack. shadcn/ui provides **unstyled, accessible Radix components** that integrate seamlessly with Tailwind. The modifier-based approach (dark:bg-gray-900) enables dark-theme-first design[30].

**Extensions for trading:**

1. **Command Palette** (Cmd+K): Implement with shadcn's Dialog + custom filtering logic for strategy names, instruments, commands.

```typescript
import { Command, CommandDialog, CommandInput, CommandItem, CommandList } from "@/components/ui/command";

export function TradingCommandPalette() {
  const [open, setOpen] = useState(false);
  
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.key === 'k' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen(open => !open);
      }
    };
    document.addEventListener('keydown', down);
    return () => document.removeEventListener('keydown', down);
  }, []);
  
  return (
    <CommandDialog open={open} onOpenChange={setOpen}>
      <CommandInput placeholder="Strategy, symbol, command..." />
      <CommandList>
        <CommandItem onSelect={() => activateStrategy('momentum')}>
          Activate Momentum Strategy
        </CommandItem>
        <CommandItem onSelect={() => navigateToChart('NIFTY')}>
          View NIFTY 50 Chart
        </CommandItem>
      </CommandList>
    </CommandDialog>
  );
}
```

2. **Tabs** for workspace switching (Default/Trading/Analytics/Compact):

```typescript
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export function WorkspaceTabs() {
  const { workspace, setWorkspace } = useWorkspaceStore();
  
  return (
    <Tabs value={workspace} onValueChange={setWorkspace} className="w-full">
      <TabsList className="grid w-full grid-cols-4">
        <TabsTrigger value="default">Default</TabsTrigger>
        <TabsTrigger value="trading">Trading</TabsTrigger>
        <TabsTrigger value="analytics">Analytics</TabsTrigger>
        <TabsTrigger value="compact">Compact</TabsTrigger>
      </TabsList>
      <TabsContent value={workspace}>
        <RenderWorkspace preset={workspace} />
      </TabsContent>
    </Tabs>
  );
}
```

#### Tremor (Dashboard Components)

Tremor provides high-level dashboard components (metric cards, sparklines, progress indicators) with dark-theme support. Useful for widgets that are not chart-heavy[34].

```bash
npm install @tremor/react
```

**Use in Chetak:**

```typescript
import { Card, Metric, ProgressBar, SparkAreaChart } from "@tremor/react";

export function RiskMonitorCard({ margin, dailyLossLimit, equity }) {
  const marginPercent = (margin / equity) * 100;
  
  return (
    <Card>
      <Metric>₹{equity.toFixed(0)}</Metric>
      <p className="text-sm text-gray-500">Account Equity</p>
      
      <ProgressBar value={marginPercent} color={marginPercent > 80 ? 'rose' : 'green'} />
      <p className="text-xs text-gray-500 mt-1">{marginPercent.toFixed(1)}% Margin Used</p>
    </Card>
  );
}
```

### Form Validation and Data Schemas

Zod provides compile-time type safety for form inputs and API responses. Essential for PIN entry, strategy parameter configuration, and risk settings.

```typescript
/* schemas/trading.ts */
import { z } from 'zod';

const PINSchema = z.string().regex(/^\d{4,6}$/, 'PIN must be 4-6 digits');

const ExecuteOrderSchema = z.object({
  symbol: z.string().min(1),
  quantity: z.number().int().positive(),
  price: z.number().positive().optional(),
  orderType: z.enum(['MARKET', 'LIMIT', 'STOP_LOSS']),
});

/* Usage in form */
export function ExecuteOrderForm() {
  const [formData, setFormData] = useState({ symbol: '', quantity: 0, orderType: 'MARKET' });
  const [errors, setErrors] = useState<Record<string, string>>({});
  
  const handleSubmit = () => {
    const result = ExecuteOrderSchema.safeParse(formData);
    if (!result.success) {
      setErrors(result.error.flatten().fieldErrors);
    } else {
      submitOrder(result.data);
    }
  };
  
  return (
    <form onSubmit={handleSubmit}>
      {/* Form fields with error display */}
    </form>
  );
}
```

---

## Section 8: Micro-Interactions, Animations, and Polish for Premium Feel

### Price Flash Animations

When a price updates, a **brief color flash** (green for up, red for down) provides visual feedback without requiring eye movement[37][43].

```typescript
/* hooks/usePriceFlash.ts */
export function usePriceFlash(price: number) {
  const [flash, setFlash] = useState<'up' | 'down' | null>(null);
  const prevPriceRef = useRef(price);
  
  useEffect(() => {
    if (price > prevPriceRef.current) {
      setFlash('up');
    } else if (price < prevPriceRef.current) {
      setFlash('down');
    }
    prevPriceRef.current = price;
    
    // Clear flash after 200ms
    const timeout = setTimeout(() => setFlash(null), 200);
    return () => clearTimeout(timeout);
  }, [price]);
  
  return flash;
}

/* Component */
import { motion } from 'framer-motion';

export function PriceWithFlash({ symbol, price }: { symbol: string; price: number }) {
  const flash = usePriceFlash(price);
  
  return (
    <motion.span
      className={`font-mono-price font-semibold ${
        flash === 'up' ? 'text-price-up' : flash === 'down' ? 'text-price-down' : 'text-text-primary'
      }`}
      animate={{
        opacity: flash ? [1, 0.6, 1] : 1,
        scale: flash ? [1, 1.05, 1] : 1,
      }}
      transition={{ duration: 0.2 }}
    >
      ₹{price.toFixed(2)}
    </motion.span>
  );
}
```

### Order Status Transitions

When an order transitions from Pending → Filled, a subtle animation reinforces the state change[38][39].

```typescript
/* components/OrderStatusBadge.tsx */
import { motion, AnimatePresence } from 'framer-motion';

export function OrderStatusBadge({ status }: { status: 'new' | 'pending' | 'filled' | 'rejected' }) {
  const statusConfig = {
    new: { color: 'bg-gray-700', icon: '⏹️' },
    pending: { color: 'bg-yellow-900', icon: '⏳' },
    filled: { color: 'bg-green-900', icon: '✓' },
    rejected: { color: 'bg-red-900', icon: '✗' },
  };
  
  const config = statusConfig[status];
  
  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={status}
        className={`px-2 py-1 rounded text-xs font-semibold flex items-center gap-1 ${config.color}`}
        initial={{ opacity: 0, scale: 0.8, y: -5 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.8, y: 5 }}
        transition={{ duration: 0.15, ease: 'easeOut' }}
      >
        {config.icon} {status.toUpperCase()}
      </motion.div>
    </AnimatePresence>
  );
}
```

### Loading Skeletons for Financial Data

Skeleton screens provide perceived performance improvements. For Chetak, skeletons should mimic the final layout (rounded monospace blocks for prices)[41].

```typescript
/* components/PositionsTableSkeleton.tsx */
export function PositionsTableSkeleton({ count = 5 }) {
  return (
    <div className="space-y-2">
      {Array(count).fill(0).map((_, i) => (
        <motion.div
          key={i}
          className="h-10 bg-gray-800 rounded"
          animate={{ opacity: [0.6, 1, 0.6] }}
          transition={{ duration: 1.5, repeat: Infinity }}
        />
      ))}
    </div>
  );
}
```

### P&L Counter Animation

When daily P&L updates, animate the number from the previous value to the new value.

```typescript
/* components/AnimatedPnLCounter.tsx */
import { motion } from 'framer-motion';

export function AnimatedPnLCounter({ value }: { value: number }) {
  const prevValue = useRef(value);
  const [displayValue, setDisplayValue] = useState(value);
  
  useEffect(() => {
    if (value !== prevValue.current) {
      // Animate from prevValue to value over 500ms
      const start = Date.now();
      const diff = value - prevValue.current;
      
      const animate = () => {
        const elapsed = Date.now() - start;
        const progress = Math.min(elapsed / 500, 1);
        setDisplayValue(prevValue.current + diff * progress);
        
        if (progress < 1) {
          requestAnimationFrame(animate);
        }
      };
      
      requestAnimationFrame(animate);
      prevValue.current = value;
    }
  }, [value]);
  
  return (
    <span className={`font-mono-price text-lg ${value > 0 ? 'text-price-up' : 'text-price-down'}`}>
      ₹{displayValue.toFixed(2)}
    </span>
  );
}
```

### Micro-Interaction Best Practices for Trading[37][38][39]

1. **Hover states:** Subtle background color change (rgba(255,255,255,0.03)) with no animation to avoid distraction.
2. **Focus states:** Ring outline (3px, subtle blue) for keyboard navigation support.
3. **Active/press states:** Slightly darker background, no color animation.
4. **Transitions:** Keep all animations <200ms. Faster for UI feedback, slower (300-500ms) for state transitions.
5. **Easing:** Use easeOut for entrance (snappy), easeInOut for continuous (smooth).

```typescript
/* Tailwind utilities for trading UI */
const globalStyles = css`
  @layer components {
    .trading-button {
      @apply px-3 py-2 rounded text-sm font-semibold transition-colors duration-150;
      @apply hover:bg-interactive-hover active:bg-interactive-active;
      @apply focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500;
    }
    
    .trading-table-row {
      @apply hover:bg-row-hover transition-colors duration-100;
      @apply cursor-pointer;
    }
    
    .trading-input {
      @apply bg-bg-secondary border border-gray-700 rounded px-3 py-2 text-sm;
      @apply focus:border-blue-500 focus:ring-1 focus:ring-blue-500 transition-colors duration-150;
    }
  }
`;
```

---

## Section 9: Implementing Chetak's Complete Design System

### Final Tailwind Configuration

```typescript
/* tailwind.config.ts - Complete institutional-grade config */
import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: ['./src/**/*.{ts,tsx}'],
  
  theme: {
    extend: {
      colors: {
        // Base palette
        'black': '#000000',
        'off-black': '#0a0a0a',
        'gray': {
          50: '#fafafa',
          100: '#f5f5f5',
          // ... standard grays
          950: '#0a0a0a',
        },
        
        // Custom financial palette
        'price-up': 'rgb(34, 197, 94)',      // green, WCAG AAA
        'price-down': 'rgb(239, 68, 68)',    // red, WCAG AA
        'price-neutral': 'rgb(107, 114, 128)', // gray
        
        'profit': 'rgb(34, 197, 94)',
        'loss': 'rgb(239, 68, 68)',
        
        'bg-primary': '#0a0a0a',
        'bg-secondary': '#111111',
        'bg-tertiary': '#1a1a1a',
        'bg-hover': 'rgba(255, 255, 255, 0.03)',
        'bg-selected': 'rgba(59, 130, 246, 0.08)',
        
        'text-primary': '#f0f0f0',
        'text-secondary': '#a0a0a0',
        'text-tertiary': '#606060',
      },
      
      fontFamily: {
        'mono-price': ['Inconsolata', 'Roboto Mono', 'monospace'],
        'mono-code': ['Source Code Pro', 'monospace'],
        'sans': ['Inter', 'Helvetica Neue', 'sans-serif'],
      },
      
      spacing: {
        // 8pt grid
        'xs': '4px',
        'sm': '8px',
        'md': '16px',
        'lg': '24px',
        'xl': '32px',
      },
      
      fontSize: {
        // Hierarchical sizing
        'xs': ['12px', { lineHeight: '16px' }],
        'sm': ['14px', { lineHeight: '20px' }],
        'base': ['16px', { lineHeight: '24px' }],
        'lg': ['18px', { lineHeight: '28px' }],
        'xl': ['20px', { lineHeight: '28px' }],
      },
    },
  },
  
  plugins: [
    require('@tailwindcss/forms'),
  ],
};

export default config;
```

### Complete Component Architecture Example: Risk Monitor Widget

```typescript
/* components/RiskMonitorWidget.tsx */
import React, { useMemo } from 'react';
import { motion } from 'framer-motion';
import { useRiskStore } from '@/store/risk';
import { Card } from '@/components/ui/card';
import { Alert, AlertDescription } from '@/components/ui/alert';

interface RiskMetrics {
  equity: number;
  marginUsed: number;
  marginAvailable: number;
  dayPnL: number;
  dailyLossLimit: number;
  var95: number; // Value at Risk
  exposurePercent: number;
}

export function RiskMonitorWidget() {
  const risk = useRiskStore();
  const metrics = useMemo(() => ({
    equity: risk.equity,
    marginUsed: risk.marginUsed,
    marginAvailable: risk.marginAvailable,
    dayPnL: risk.dayPnL,
    dailyLossLimit: risk.dailyLossLimit,
    var95: risk.calculateVar95(),
    exposurePercent: risk.calculateExposure(),
  }), [risk]);
  
  const marginPercent = (metrics.marginUsed / (metrics.marginUsed + metrics.marginAvailable)) * 100;
  const dailyLossPercent = (Math.abs(metrics.dayPnL) / metrics.dailyLossLimit) * 100;
  const isMarginCritical = marginPercent > 80;
  const isDailyLimitCritical = dailyLossPercent > 70;
  
  return (
    <div className="space-y-3">
      {/* Critical alerts */}
      <AnimatePresence>
        {isMarginCritical && (
          <motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
          >
            <Alert className="bg-red-950 border-red-900">
              <AlertDescription className="text-red-200">
                ⚠️ Margin utilization at {marginPercent.toFixed(0)}%
              </AlertDescription>
            </Alert>
          </motion.div>
        )}
      </AnimatePresence>
      
      {/* Equity */}
      <Card className="bg-bg-tertiary border-gray-800 p-3">
        <div className="text-xs text-text-secondary mb-1">EQUITY</div>
        <motion.div
          className="font-mono-price text-xl font-semibold text-text-primary"
          animate={{ opacity: [1, 1.05, 1] }}
          transition={{ duration: 0.3 }}
        >
          ₹{metrics.equity.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
        </motion.div>
      </Card>
      
      {/* Margin utilization */}
      <Card className="bg-bg-tertiary border-gray-800 p-3">
        <div className="text-xs text-text-secondary mb-2">MARGIN UTILIZATION</div>
        <div className="w-full h-6 bg-gray-900 rounded overflow-hidden">
          <motion.div
            className={`h-full ${isMarginCritical ? 'bg-price-down' : 'bg-price-up'}`}
            initial={{ width: 0 }}
            animate={{ width: `${marginPercent}%` }}
            transition={{ type: 'spring', stiffness: 50 }}
          />
        </div>
        <div className="flex justify-between mt-1 text-xs text-text-tertiary">
          <span>Used: ₹{metrics.marginUsed.toLocaleString('en-IN')}</span>
          <span>{marginPercent.toFixed(1)}%</span>
        </div>
      </Card>
      
      {/* Day P&L with daily loss limit */}
      <Card className="bg-bg-tertiary border-gray-800 p-3">
        <div className="text-xs text-text-secondary mb-2">DAY P&L vs LIMIT</div>
        <div className={`font-mono-price text-lg ${metrics.dayPnL > 0 ? 'text-price-up' : 'text-price-down'}`}>
          {metrics.dayPnL > 0 ? '↑' : '↓'} ₹{Math.abs(metrics.dayPnL).toFixed(0)}
        </div>
        <div className="text-xs text-text-tertiary mt-1">
          Limit: ₹{metrics.dailyLossLimit.toFixed(0)} ({dailyLossPercent.toFixed(0)}% consumed)
        </div>
      </Card>
      
      {/* VaR 95 */}
      <Card className="bg-bg-tertiary border-gray-800 p-3">
        <div className="text-xs text-text-secondary mb-1">VAR 95%</div>
        <div className="font-mono-price text-sm text-text-primary">
          ₹{metrics.var95.toFixed(0)}
        </div>
        <div className="text-xs text-text-tertiary mt-1">Max expected loss (95% confidence)</div>
      </Card>
      
      {/* Exposure */}
      <Card className="bg-bg-tertiary border-gray-800 p-3">
        <div className="text-xs text-text-secondary mb-1">NET EXPOSURE</div>
        <div className="font-mono-price text-sm text-text-primary">
          {metrics.exposurePercent.toFixed(1)}% of equity
        </div>
      </Card>
    </div>
  );
}
```

### Integration with AI Chat Safety Tier System

```typescript
/* components/AIChat/SafetyTier.tsx */
export function AICommandWithSafety({ command }: { command: ParsedCommand }) {
  const { user } = useAuthStore();
  const [tier, setTier] = useState<SafetyTier>('T0');
  const [pinEntered, setPinEntered] = useState('');
  const [confirmOpen, setConfirmOpen] = useState(false);
  
  useEffect(() => {
    // Determine tier based on command
    if (command.type === 'READ') setTier('T0');
    else if (command.type === 'CONFIG') setTier('T1');
    else if (command.type === 'TRADE') setTier('T2');
    else if (command.type === 'EMERGENCY') setTier('T3');
  }, [command]);
  
  const requiresConfirmation = tier === 'T3';
  const requiresPIN = tier === 'T2' || tier === 'T3';
  
  const handleExecute = async () => {
    if (requiresConfirmation && !confirmOpen) {
      setConfirmOpen(true);
      return;
    }
    
    if (requiresPIN && !pinEntered) {
      // Show PIN input
      return;
    }
    
    // Execute command
    const result = await executeCommand(command, user.id, pinEntered);
    
    // Log to audit trail
    auditLog.record({
      timestamp: new Date(),
      userId: user.id,
      command: command.action,
      tier,
      result: result.success ? 'SUCCESS' : 'FAILED',
    });
  };
  
  return (
    <div className="space-y-3">
      <div className={`p-2 rounded text-xs ${
        tier === 'T3' ? 'bg-red-950 border border-red-900' :
        tier === 'T2' ? 'bg-yellow-950 border border-yellow-900' :
        tier === 'T1' ? 'bg-blue-950 border border-blue-900' :
        'bg-green-950 border border-green-900'
      }`}>
        Tier {tier}: {command.description}
      </div>
      
      {tier === 'T3' && !confirmOpen && (
        <button
          onClick={() => setConfirmOpen(true)}
          className="w-full px-3 py-2 bg-red-900 hover:bg-red-800 rounded text-sm font-semibold"
        >
          Execute Tier {tier} Command (Requires Confirmation)
        </button>
      )}
      
      {tier === 'T3' && confirmOpen && (
        <AlertDialog open={true}>
          <AlertDialogContent className="border-red-900 bg-red-950">
            <AlertDialogTitle className="text-red-400">⚠️ CRITICAL ACTION</AlertDialogTitle>
            <AlertDialogDescription className="text-red-200">
              {command.description}
              <br /><br />
              This action <strong>cannot be undone</strong> and may result in <strong>immediate financial loss</strong>.
            </AlertDialogDescription>
            <AlertDialogFooter>
              <AlertDialogCancel onClick={() => setConfirmOpen(false)}>Cancel</AlertDialogCancel>
              <AlertDialogAction className="bg-red-700">I Understand. Execute.</AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      )}
      
      {requiresPIN && (
        <input
          type="password"
          value={pinEntered}
          onChange={(e) => setPinEntered(e.target.value)}
          placeholder="Enter 4-6 digit PIN"
          className="w-full px-3 py-2 bg-bg-secondary border border-gray-700 rounded text-sm"
        />
      )}
      
      {!requiresConfirmation && (
        <button
          onClick={handleExecute}
          disabled={requiresPIN && pinEntered.length === 0}
          className="w-full px-3 py-2 bg-blue-900 hover:bg-blue-800 rounded text-sm font-semibold disabled:opacity-50"
        >
          Execute {tier}
        </button>
      )}
    </div>
  );
}
```

---

## Conclusion: Recommended Implementation Roadmap

Building Chetak's institutional-grade UI requires synthesizing technical excellence with domain-specific expertise. The key recommendations are:

1. **Typography & Information Density:** Monospace for all prices/quantities using Inconsolata, proportional for labels. Embrace institutional density patterns from Bloomberg Terminal.

2. **Color System:** Off-black backgrounds (#0a0a0a), with a carefully chosen palette (green #22c55e, red #ef4444) that satisfies WCAG contrast while supporting colorblind traders. Always pair color with symbols.

3. **Glass Cockpit Architecture:** Read-only dashboard with mutations exclusively through AI Chat + three-tier PIN safety model. Prevents fat-finger disasters while maintaining fast decision-making for non-critical reads (T0/T1).

4. **Performance:** Zustand selector optimization + Web Workers for computation + virtual scrolling for tables + Canvas rendering for high-frequency widgets + requestAnimationFrame batching = stable 60 FPS with 100+ ticks/second.

5. **Chart Libraries:** Use Lightweight-charts for candlestick charts (native financial format, Canvas-fast), AG Charts for multi-type visualizations (heatmaps, scatter plots, analytics), Recharts for dashboard widgets (P&L calendar, FII/DII flows).

6. **Indian Market Integration:** Display circuit limit bands, FII/DII flows, NSE market hours (9:15-15:30 IST), lakh-based formatting (₹1,23,45,678), and block deal indicators. These are non-negotiable for Indian trader adoption.

7. **Polish & Micro-interactions:** Price flash animations (200ms), order status transitions (150ms), P&L counter animations (500ms), hover states with <50ms response time. Use Motion (Framer Motion) for declarative animations.

8. **Component Architecture:** shadcn/ui + Tailwind CSS for consistency, Zod for form validation, React 19 + TanStack Query for data management. Implement workspace presets (Default/Trading/Analytics/Compact) with localStorage persistence.

9. **Accessibility:** Dark-theme-only is acceptable for professional traders, but ensure:
   - Colorblind-safe palettes (provide 3 alternates)
   - Keyboard navigation throughout (Ctrl+K for command palette, Ctrl+1-4 for workspaces)
   - Screen reader support for critical alerts
   - WCAG AAA contrast ratios for text and status colors

10. **Monitoring & Auditing:** Log all T2/T3 commands to immutable audit trail (Kafka event store). Display service health (scout/forge/brain/rider/visor/vault/pulse/herald) in footer. Implement circuit breakers and kill switches at the OMS level, with clear UI indicators.

This comprehensive research provides the foundation for Chetak to achieve institutional parity with Bloomberg Terminal while respecting Indian market conventions and maintaining the safety-first philosophy that separates serious trading platforms from consumer fintech.

Citations:
[1] https://webdesignerdepot.com/density-vs-clarity-the-core-tension-in-modern-ui-design/
[2] https://developers.lseg.com/en/article-catalog/article/easy-financial-dashboard-using-refinitiv-data-platform-library
[3] https://www.quantconnect.com/docs/v2/local-platform
[4] https://docs.alpaca.markets/docs/alpaca-api-platform
[5] https://www.sigmacomputing.com/blog/making-sigma-click-introducing-our-refreshed-interface
[6] https://www.getstud.io/terminal-in-typography/
[7] https://dribbble.com/search/finance-dark-theme
[8] https://www.youtube.com/watch?v=iwRaNYa8yTw
[9] https://zerodha.com/z-connect/featured/introducing-new-marketwatch-on-kite
[10] https://community.upstox.com/t/upstox-has-the-best-ui/511
[11] https://smartapi.angelbroking.com
[12] https://in.tradingview.com/scripts/depthofmarket/
[13] https://groww.in/fii-dii-data
[14] https://verifiedinvesting.com/pages/stock-heat-map
[15] https://www.fidelity.com/learning-center/trading-investing/advance-decline
[16] https://genesis.global/platform/marketplace/algorithmic-order-execution-dashboard/
[17] https://extradash.com/en/learn/performance-stats/equity-curve/
[18] https://www.quantstart.com/articles/market-regime-detection-using-hidden-markov-models-in-qstrader/
[19] https://www.marketcalls.in/quant-trading/rolling-sharpe-and-sortino-ratios-python-code.html
[20] https://bookmap.com/blog/heatmap-in-trading-the-complete-guide-to-market-depth-visualization
[21] https://alphaarchitect.com/information-decay/
[22] https://schochman.com/2025/09/22/2-an-18-year-journey-of-experience-toward-building-a-glass-cockpit/
[23] https://www.syncfusion.com/blogs/post/render-large-datasets-in-react
[24] https://gsap.com/community/forums/topic/10487-performance-difference-between-dom-vs-canvas-using-greensock/
[25] https://www.tradingview.com
[26] https://github.com/pmndrs/zustand/discussions/2642
[27] https://www.sitepoint.com/streaming-backends-react-controlling-re-render-chaos/
[28] https://medium.databento.com/how-to-build-an-order-book-dom-visualization-using-databento-react-and-rust-9eac46d36cf6
[29] https://pineify.app/resources/blog/tradingview-color-schemes-the-complete-guide-to-themes-palettes-and-readability
[30] https://flowbite.com/docs/customize/dark-mode/
[31] https://github.com/shadcn-ui/ui/discussions/9791
[32] https://strapi.io/blog/chart-libraries
[33] https://www.ag-grid.com/charts/react-charts/
[34] https://tremor.so
[35] https://observablehq.com/collection/@spattana/cap-5738-2021
[36] https://www.syncfusion.com/blogs/post/top-5-react-stock-charts-in-2026
[37] https://www.uxinmotion.com/micro-interactions-dashboard-animations-ui-animation-motion-standards-bundle
[38] https://motion.dev/docs/react-reorder
[39] https://motion.dev/docs/react-animation
[40] https://www.tradesviz.com/pnl-calendar/
[41] https://dribbble.com/shots/12105359-Skeleton-Loading-for-a-Finance-App
[42] https://uxdesign.cc/microinteractions-101-essential-tips-for-powerful-microinteractions-f1f52089a801
[43] https://www.youtube.com/watch?v=GSOgbZ396MI
[44] https://www.nseindia.com/static/market-data/market-timings
[45] https://www.sebi.gov.in/sebi_data/commondocs/jul-2021/Chapter%202%20-%20Trading%20Software%20and%20Technology_p.pdf
[46] https://www.youtube.com/watch?v=yg7uEKj8Szk
[47] https://www.tradingview.com/script/ipv3rgIO-Circuit-Marker-w-Mirrored-Arrows/
[48] https://www.investing.com/indices/bank-nifty
[49] https://www.truedata.in/blog/levels-real-time-data-nse-bse-mcx
[50] https://www.nseindia.com/static/products-services/indices-sectoral
