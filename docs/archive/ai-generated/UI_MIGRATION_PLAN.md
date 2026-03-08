> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# UI Migration Plan: shadcn/ui + AI-Native Development

## Executive Summary

This document outlines the migration plan from the current MUI-based UI to a modern **shadcn/ui + Tailwind CSS** stack with AI-native development capabilities via **Vercel v0**.

## Current State

| Aspect | Current | Target |
|--------|---------|--------|
| **Component Library** | Material UI (MUI) | shadcn/ui + Radix UI |
| **Styling** | MUI sx prop + CSS | Tailwind CSS |
| **Charts** | Recharts | TradingView Lightweight Charts |
| **Data Tables** | MUI DataGrid | TanStack Table |
| **AI Development** | Manual coding | v0.dev AI generation |
| **Design System** | Ad-hoc | Unified theme tokens |

## Why Migrate?

### 1. AI-Native Development
- **v0.dev** generates production-ready React + Tailwind components from natural language
- Faster iteration: "Create a dark mode order book component" → working code
- Consistent with shadcn/ui patterns

### 2. Performance
- shadcn/ui: Copy-paste, no runtime overhead (vs MUI's JS-in-CSS)
- TradingView Charts: Hardware-accelerated, handles millions of data points
- TanStack Table: Virtual scrolling, handles 100k+ rows

### 3. Customization
- Full control over components (copy-paste, not npm package)
- Tailwind utilities for rapid styling
- Theme tokens for consistent branding

### 4. Trading-Specific Needs
- TradingView Charts: Industry standard for financial charts
- Real-time WebSocket optimization
- Dark mode by default (trader preference)

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           UI COMPONENT ARCHITECTURE                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │                    DESIGN SYSTEM (Tailwind + CSS Variables)              ││
│  │  • Theme tokens (colors, spacing, typography)                            ││
│  │  • Dark/Light mode support                                               ││
│  │  • Responsive breakpoints                                                ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  ┌──────────────────────┐  ┌──────────────────────┐  ┌────────────────────┐ │
│  │  BASE COMPONENTS     │  │  TRADING COMPONENTS  │  │  AI COMPONENTS     │ │
│  │  (shadcn/ui)         │  │  (Custom)            │  │  (Vercel AI SDK)   │ │
│  │                      │  │                      │  │                    │ │
│  │  • Button            │  │  • OrderBook         │  │  • ChatInterface   │ │
│  │  • Card              │  │  • CandlestickChart  │  │  • AICompletion    │ │
│  │  • Dialog            │  │  • PositionTable     │  │  • ToolCallUI      │ │
│  │  • Form              │  │  • TradeHistory      │  │  • StreamingText   │ │
│  │  • Table             │  │  • QuoteCard         │  │  • VoiceInput      │ │
│  │  • Tabs              │  │  • OrderForm         │  │                    │ │
│  │  • Toast             │  │  • AlertPanel        │  │                    │ │
│  │  • Dropdown          │  │  • PnLDisplay        │  │                    │ │
│  └──────────────────────┘  └──────────────────────┘  └────────────────────┘ │
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │                    CHARTING (TradingView Lightweight Charts)             ││
│  │  • Candlestick, Line, Area charts                                        ││
│  │  • Technical indicators (SMA, EMA, RSI, MACD, Bollinger)                 ││
│  │  • Real-time WebSocket updates                                           ││
│  │  • Drawing tools, crosshair, zoom                                        ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────────────────┐│
│  │                    DATA TABLES (TanStack Table v8)                       ││
│  │  • Virtual scrolling (100k+ rows)                                        ││
│  │  • Sorting, filtering, pagination                                        ││
│  │  • Column resizing, pinning                                              ││
│  │  • Row selection, grouping                                               ││
│  └─────────────────────────────────────────────────────────────────────────┘│
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Migration Phases

### Phase 1: Setup Foundation (Week 1)

#### 1.1 Install Dependencies

```bash
# Tailwind CSS
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p

# shadcn/ui CLI
npx shadcn@latest init

# Charts
npm install lightweight-charts

# Tables
npm install @tanstack/react-table

# AI SDK (for chat agent)
npm install ai @ai-sdk/anthropic
```

#### 1.2 Configure Tailwind

```js
// tailwind.config.js
module.exports = {
  darkMode: 'class',
  content: ['./src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // Trading-specific colors
        profit: '#00c853',
        loss: '#ff1744',
        buy: '#2196f3',
        sell: '#f44336',
        // Brand colors
        primary: {...},
        secondary: {...},
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [require('tailwindcss-animate')],
}
```

#### 1.3 Add shadcn/ui Base Components

```bash
# Core components
npx shadcn@latest add button card dialog dropdown-menu
npx shadcn@latest add form input label select textarea
npx shadcn@latest add table tabs toast tooltip
npx shadcn@latest add alert badge separator skeleton
```

---

### Phase 2: Trading Components (Week 2-3)

#### 2.1 TradingView Chart Component

```tsx
// components/trading/CandlestickChart.tsx
import { createChart, IChartApi, ISeriesApi } from 'lightweight-charts';
import { useEffect, useRef } from 'react';

interface CandlestickChartProps {
  data: { time: string; open: number; high: number; low: number; close: number }[];
  onCrosshairMove?: (price: number, time: string) => void;
}

export function CandlestickChart({ data, onCrosshairMove }: CandlestickChartProps) {
  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);

  useEffect(() => {
    if (!chartContainerRef.current) return;

    const chart = createChart(chartContainerRef.current, {
      layout: {
        background: { color: '#0a0a0a' },
        textColor: '#d1d5db',
      },
      grid: {
        vertLines: { color: '#1f2937' },
        horzLines: { color: '#1f2937' },
      },
      crosshair: {
        mode: 1, // Magnet mode
      },
      rightPriceScale: {
        borderColor: '#374151',
      },
      timeScale: {
        borderColor: '#374151',
        timeVisible: true,
      },
    });

    const candleSeries = chart.addCandlestickSeries({
      upColor: '#00c853',
      downColor: '#ff1744',
      borderUpColor: '#00c853',
      borderDownColor: '#ff1744',
      wickUpColor: '#00c853',
      wickDownColor: '#ff1744',
    });

    candleSeries.setData(data);
    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;

    // Auto-resize
    const handleResize = () => {
      chart.applyOptions({
        width: chartContainerRef.current?.clientWidth,
      });
    };
    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      chart.remove();
    };
  }, []);

  // Update data when props change
  useEffect(() => {
    if (candleSeriesRef.current && data.length > 0) {
      candleSeriesRef.current.setData(data);
    }
  }, [data]);

  return (
    <div 
      ref={chartContainerRef} 
      className="w-full h-full min-h-[400px] bg-gray-950 rounded-lg"
    />
  );
}
```

#### 2.2 Order Book Component

```tsx
// components/trading/OrderBook.tsx
import { cn } from '@/lib/utils';

interface OrderBookProps {
  bids: { price: number; quantity: number; total: number }[];
  asks: { price: number; quantity: number; total: number }[];
  lastPrice: number;
  spread: number;
}

export function OrderBook({ bids, asks, lastPrice, spread }: OrderBookProps) {
  const maxTotal = Math.max(
    ...bids.map(b => b.total),
    ...asks.map(a => a.total)
  );

  return (
    <div className="bg-gray-950 rounded-lg p-4 font-mono text-sm">
      <div className="flex justify-between mb-4">
        <h3 className="text-gray-400">Order Book</h3>
        <span className="text-gray-500">Spread: {spread.toFixed(2)}</span>
      </div>

      {/* Header */}
      <div className="grid grid-cols-3 text-gray-500 text-xs mb-2">
        <span>Price</span>
        <span className="text-right">Qty</span>
        <span className="text-right">Total</span>
      </div>

      {/* Asks (reversed) */}
      <div className="space-y-0.5 mb-2">
        {asks.slice(0, 10).reverse().map((ask, i) => (
          <div key={i} className="grid grid-cols-3 relative">
            <div 
              className="absolute inset-0 bg-red-500/10"
              style={{ width: `${(ask.total / maxTotal) * 100}%` }}
            />
            <span className="text-red-400 relative">{ask.price.toFixed(2)}</span>
            <span className="text-right relative">{ask.quantity}</span>
            <span className="text-right text-gray-500 relative">{ask.total}</span>
          </div>
        ))}
      </div>

      {/* Last Price */}
      <div className="py-2 border-y border-gray-800 text-center">
        <span className={cn(
          "text-lg font-bold",
          lastPrice > 0 ? "text-green-400" : "text-red-400"
        )}>
          ₹{lastPrice.toFixed(2)}
        </span>
      </div>

      {/* Bids */}
      <div className="space-y-0.5 mt-2">
        {bids.slice(0, 10).map((bid, i) => (
          <div key={i} className="grid grid-cols-3 relative">
            <div 
              className="absolute inset-0 bg-green-500/10"
              style={{ width: `${(bid.total / maxTotal) * 100}%` }}
            />
            <span className="text-green-400 relative">{bid.price.toFixed(2)}</span>
            <span className="text-right relative">{bid.quantity}</span>
            <span className="text-right text-gray-500 relative">{bid.total}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
```

---

### Phase 3: AI Chat Agent (Week 4)

#### 3.1 Chat Interface Component

```tsx
// components/ai/TradingAssistant.tsx
'use client';

import { useChat } from 'ai/react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Bot, User, Send, Loader2 } from 'lucide-react';
import { cn } from '@/lib/utils';

export function TradingAssistant() {
  const { messages, input, handleInputChange, handleSubmit, isLoading } = useChat({
    api: '/api/chat',
    onToolCall: async ({ toolCall }) => {
      // Handle tool calls from FastMCP
      console.log('Tool called:', toolCall.toolName, toolCall.args);
    },
  });

  return (
    <div className="flex flex-col h-full bg-gray-950 rounded-lg border border-gray-800">
      {/* Header */}
      <div className="p-4 border-b border-gray-800">
        <div className="flex items-center gap-2">
          <Bot className="w-5 h-5 text-blue-400" />
          <h2 className="font-semibold text-white">Trading Assistant</h2>
        </div>
        <p className="text-xs text-gray-500 mt-1">
          Ask about trades, start bots, analyze stocks
        </p>
      </div>

      {/* Messages */}
      <ScrollArea className="flex-1 p-4">
        <div className="space-y-4">
          {messages.map((message) => (
            <div
              key={message.id}
              className={cn(
                "flex gap-3",
                message.role === 'user' ? "justify-end" : "justify-start"
              )}
            >
              {message.role !== 'user' && (
                <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center">
                  <Bot className="w-4 h-4 text-white" />
                </div>
              )}
              
              <div
                className={cn(
                  "max-w-[80%] rounded-lg p-3",
                  message.role === 'user'
                    ? "bg-blue-600 text-white"
                    : "bg-gray-800 text-gray-100"
                )}
              >
                <p className="text-sm whitespace-pre-wrap">{message.content}</p>
                
                {/* Tool Results */}
                {message.toolInvocations?.map((tool, i) => (
                  <div key={i} className="mt-2 p-2 bg-gray-900 rounded text-xs">
                    <div className="text-gray-400 mb-1">
                      🔧 {tool.toolName}
                    </div>
                    <pre className="text-green-400 overflow-x-auto">
                      {JSON.stringify(tool.result, null, 2)}
                    </pre>
                  </div>
                ))}
              </div>

              {message.role === 'user' && (
                <div className="w-8 h-8 rounded-full bg-gray-700 flex items-center justify-center">
                  <User className="w-4 h-4 text-white" />
                </div>
              )}
            </div>
          ))}
          
          {isLoading && (
            <div className="flex gap-3">
              <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center">
                <Bot className="w-4 h-4 text-white" />
              </div>
              <div className="bg-gray-800 rounded-lg p-3">
                <Loader2 className="w-4 h-4 animate-spin text-blue-400" />
              </div>
            </div>
          )}
        </div>
      </ScrollArea>

      {/* Input */}
      <form onSubmit={handleSubmit} className="p-4 border-t border-gray-800">
        <div className="flex gap-2">
          <Input
            value={input}
            onChange={handleInputChange}
            placeholder="Ask about trades, start bots, analyze stocks..."
            className="flex-1 bg-gray-800 border-gray-700 text-white"
          />
          <Button type="submit" disabled={isLoading} size="icon">
            {isLoading ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Send className="w-4 h-4" />
            )}
          </Button>
        </div>
      </form>
    </div>
  );
}
```

---

### Phase 4: Page Migration (Week 5-6)

#### Component Mapping (MUI → shadcn/ui)

| MUI Component | shadcn/ui Equivalent |
|---------------|---------------------|
| `<Button>` | `<Button>` |
| `<TextField>` | `<Input>` + `<Label>` |
| `<Select>` | `<Select>` |
| `<Dialog>` | `<Dialog>` |
| `<Table>` | TanStack Table + `<Table>` |
| `<Tabs>` | `<Tabs>` |
| `<Card>` | `<Card>` |
| `<Alert>` | `<Alert>` |
| `<Chip>` | `<Badge>` |
| `<Tooltip>` | `<Tooltip>` |
| `<Paper>` | `<Card>` with variant |
| `<Snackbar>` | `<Toast>` (Sonner) |
| `<DataGrid>` | TanStack Table |

#### Migration Order (by importance)

1. **Trading Dashboard** - Main view, most used
2. **Order Form** - Critical trading function
3. **Position Table** - Real-time updates
4. **Charts** - TradingView migration
5. **Settings** - Less critical
6. **Auth Pages** - Simpler components

---

## File Structure

```
frontend/src/
├── components/
│   ├── ui/                    # shadcn/ui base components
│   │   ├── button.tsx
│   │   ├── card.tsx
│   │   ├── dialog.tsx
│   │   └── ...
│   ├── trading/               # Trading-specific components
│   │   ├── CandlestickChart.tsx
│   │   ├── OrderBook.tsx
│   │   ├── OrderForm.tsx
│   │   ├── PositionTable.tsx
│   │   ├── QuoteCard.tsx
│   │   └── TradeHistory.tsx
│   ├── ai/                    # AI chat components
│   │   ├── TradingAssistant.tsx
│   │   ├── ToolCallDisplay.tsx
│   │   └── StreamingText.tsx
│   └── layout/                # Layout components
│       ├── Header.tsx
│       ├── Sidebar.tsx
│       └── DashboardLayout.tsx
├── lib/
│   └── utils.ts               # cn() utility from shadcn
├── styles/
│   └── globals.css            # Tailwind base + custom CSS
└── hooks/
    ├── useWebSocket.ts
    └── useChart.ts
```

---

## v0.dev Workflow

### Using AI to Generate Components

1. **Open v0.dev**: https://v0.dev
2. **Describe Component**: "Create a dark mode trading order form with symbol input, buy/sell toggle, quantity, order type dropdown (market/limit), and submit button"
3. **Iterate**: "Add limit price input that only shows for limit orders"
4. **Export**: Copy code directly into project

### Example Prompts for Trading UI

```
"Create a real-time position table with columns for symbol, quantity, 
avg price, LTP, P&L, P&L%. Green for profit, red for loss. Dark theme."

"Create an order book component showing 10 bid/ask levels with 
depth visualization bars. Include spread display."

"Create a trading alert panel that shows recent signals with 
timestamp, symbol, action (BUY/SELL), and price. Dismissable."

"Create a portfolio pie chart showing allocation by sector 
with hover tooltips showing percentage and value."
```

---

## Estimated Timeline

| Phase | Duration | Deliverable |
|-------|----------|-------------|
| 1. Foundation | 1 week | Tailwind, shadcn/ui setup |
| 2. Trading Components | 2 weeks | Charts, OrderBook, Tables |
| 3. AI Chat Agent | 1 week | FastMCP + Chat UI |
| 4. Page Migration | 2 weeks | All pages migrated |
| 5. Testing & Polish | 1 week | Bug fixes, performance |
| **Total** | **7 weeks** | |

---

## Dependencies to Add

```json
{
  "dependencies": {
    "@radix-ui/react-dialog": "^1.0.5",
    "@radix-ui/react-dropdown-menu": "^2.0.6",
    "@radix-ui/react-select": "^2.0.0",
    "@radix-ui/react-tabs": "^1.0.4",
    "@radix-ui/react-tooltip": "^1.0.7",
    "@tanstack/react-table": "^8.10.7",
    "ai": "^3.0.0",
    "class-variance-authority": "^0.7.0",
    "clsx": "^2.1.0",
    "lightweight-charts": "^4.1.0",
    "lucide-react": "^0.294.0",
    "sonner": "^1.2.4",
    "tailwind-merge": "^2.2.0",
    "tailwindcss-animate": "^1.0.7"
  },
  "devDependencies": {
    "tailwindcss": "^3.4.0",
    "postcss": "^8.4.32",
    "autoprefixer": "^10.4.16"
  }
}
```

---

## Success Metrics

- [ ] Bundle size reduced by 30%+ (vs MUI)
- [ ] First Contentful Paint < 1.5s
- [ ] Chart renders 10k candles smoothly
- [ ] Table handles 10k rows with virtualization
- [ ] AI chat responds in < 2s
- [ ] All existing functionality preserved
- [ ] Dark mode consistent across all components

---

## Next Steps

1. **Review this plan** and provide feedback
2. **Approve Phase 1** setup to begin
3. **Set up v0.dev account** for AI generation
4. **Create design tokens** for consistent theming

---

*Document created: January 2026*
*Last updated: January 25, 2026*
