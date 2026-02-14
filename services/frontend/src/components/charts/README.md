# Chart Components

Professional charting components for the Chetak Trading Platform using Lightweight Charts library.

## Components

### CandlestickChart

Real-time candlestick chart with live updates from market data.

```tsx
import { CandlestickChart } from "@/components/charts";

<CandlestickChart 
  symbol="NIFTY" 
  height={400}
/>
```

**Props:**
- `symbol: string` - Symbol to display (e.g., "NIFTY", "BANKNIFTY")
- `initialData?: CandleData[]` - Optional initial candle data
- `height?: number` - Chart height in pixels (default: 400)

### VolumeChart

Volume histogram chart with color-coded bars (green for up, red for down).

```tsx
import { VolumeChart } from "@/components/charts";

<VolumeChart 
  symbol="NIFTY" 
  height={150}
/>
```

**Props:**
- `symbol: string` - Symbol to display
- `height?: number` - Chart height in pixels (default: 150)

### EquityCurve

Static equity curve chart for backtest results.

```tsx
import { EquityCurve } from "@/components/charts";

const equityData = [
  { time: "2024-01-01", value: 100000 },
  { time: "2024-01-02", value: 102000 },
  // ... more data points
];

<EquityCurve 
  data={equityData}
  height={300}
/>
```

**Props:**
- `data: { time: string, value: number }[]` - Equity curve data points
- `height?: number` - Chart height in pixels (default: 300)

## Market Store

The charts use a Zustand store for live market data updates.

```tsx
import { useMarketStore } from "@/stores/marketStore";

// Update tick data
useMarketStore.getState().updateTick({
  symbol: "NIFTY",
  ltp: 2150000, // in paisa (21,500.00)
  volume: 1000000,
  timestamp: Date.now()
});

// Update candle data
useMarketStore.getState().updateCandle("NIFTY", {
  time: Math.floor(Date.now() / 1000), // Unix timestamp in seconds
  open: 2150000,
  high: 2152000,
  low: 2148000,
  close: 2151000,
  volume: 500000
});

// Set bulk candle data
useMarketStore.getState().setCandles("NIFTY", [
  { time: 1704067200, open: 2150000, high: 2152000, low: 2148000, close: 2151000 },
  // ... more candles
]);
```

## Price Utilities

Utility functions for price formatting and conversions.

```tsx
import { paisaToRupee, formatINR, formatChange } from "@/utils/price";

// Convert paisa to rupees
const rupees = paisaToRupee(2150000); // 21500

// Format as INR currency
const formatted = formatINR(2150000); // "₹21,500.00"

// Calculate change
const change = formatChange(2151000, 2150000);
// { value: "+10.00", isPositive: true, percentage: "+0.05%" }
```

## Integration Example

Replace `ChartPlaceholder` in `DashboardPage.tsx`:

```tsx
import { CandlestickChart, VolumeChart } from "@/components/charts";

// In your component:
<div className="space-y-2">
  <Card title="Price Chart">
    <CandlestickChart symbol="NIFTY" height={400} />
  </Card>
  <Card title="Volume">
    <VolumeChart symbol="NIFTY" height={150} />
  </Card>
</div>
```

## Features

- **Dark Theme**: Matches Tailwind's slate-800 color scheme
- **Responsive**: Auto-resizes using ResizeObserver
- **Live Updates**: Imperative updates via Zustand subscribe (no re-renders)
- **Performance**: Optimized with useRef for chart instances
- **Proper Cleanup**: Unsubscribes, removes charts, nulls refs
- **TypeScript**: Fully typed with comprehensive interfaces

## Color Scheme

- Background: `#0f172a` (slate-900)
- Text: `#e2e8f0` (slate-200)
- Grid: `#1e293b` (slate-800)
- Profit/Up: `#10b981` (green-500)
- Loss/Down: `#ef4444` (red-500)
- Crosshair: `#64748b` (slate-500)
