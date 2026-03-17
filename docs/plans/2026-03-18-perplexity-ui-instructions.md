# Perplexity UI Implementation Instructions — Alpha Pyramid Components

> **Context**: This document provides instructions for Perplexity to implement UI components for the Alpha Generation Pyramid. The backend endpoints listed below will be built by Claude Code. Perplexity should implement ONLY the frontend components using the existing React + TypeScript + shadcn/ui stack.
>
> **Reference**: Read `C:\Users\shash\Downloads\Chetak_v4_UI_Architecture_Specification (1).pdf` for the full UI spec (55 pages). This document covers ONLY the new components needed for the Alpha Pyramid that are NOT in the PDF or need modifications.

---

## Existing Stack (DO NOT change)

- React 19, TypeScript 5.x, Vite 6, Tailwind CSS v4
- shadcn/ui (Radix UI), Zustand 5, TanStack Query 5, Axios
- recharts (analytics), lightweight-charts v5 (candlestick), react-grid-layout (dashboard)
- motion (animations), Zod (validation)
- Dark theme: `#0a0e17` background, `#20808D` teal accent
- `formatINR()`, `formatISTTime()` from `lib/formatters.ts`
- API client: `lib/api.ts` barrel exports

---

## New Components to Build

### 1. Universe Rankings Board (P0)

**Location**: `src/pages/intelligence/UniverseRankingsPage.tsx`
**Zone**: Zone 3 — INTELLIGENCE

**Data Source**: `GET /intelligence/universe-rankings`
```json
{
  "rankings": [
    {
      "symbol": "NSE:RELIANCE",
      "alpha_score": 0.82,
      "rank": 1,
      "sector": "Oil & Gas",
      "sentiment_score": 0.65,
      "delivery_pct": 42.3,
      "relative_strength_5d": 0.91,
      "regime": "trending",
      "in_top20": true
    }
  ],
  "updated_at": "2026-03-18T10:30:00+05:30",
  "model_version": "20260318T083000"
}
```

**Visual Design**:
- AG Grid table with 200 rows, sortable by any column
- Top 20 rows highlighted with teal left-border accent
- alpha_score shown as horizontal progress bar (0-1 scale)
- Sector column with colored badge (consistent sector colors)
- sentiment_score as red/neutral/green indicator
- Auto-refresh every 15 min via TanStack Query `refetchInterval`

### 2. Alpha Pyramid Visualization (P1)

**Location**: `src/pages/analytics/AlphaAttributionPage.tsx`
**Zone**: Zone 2 — PERFORMANCE

**Data Source**: `GET /analytics/alpha-attribution`
```json
{
  "layers": [
    {"name": "Single-TF Technicals", "sharpe_contribution": 0.45, "status": "active"},
    {"name": "Regime Adaptation", "sharpe_contribution": 0.35, "status": "active"},
    {"name": "Multi-Timeframe", "sharpe_contribution": 0.28, "status": "active"},
    {"name": "Cross-Sectional", "sharpe_contribution": 0.32, "status": "active"},
    {"name": "Alternative Data", "sharpe_contribution": 0.18, "status": "active"},
    {"name": "Order Flow", "sharpe_contribution": 0.12, "status": "active"}
  ],
  "total_sharpe": 1.70,
  "baseline_sharpe": 0.45,
  "measurement_period": "2026-01-01 to 2026-03-18"
}
```

**Visual Design**:
- Stacked pyramid chart (custom SVG or recharts AreaChart inverted)
- Each layer is a horizontal band, width proportional to sharpe_contribution
- Color gradient: bottom = slate, top = teal (more alpha = more teal)
- Click on layer → expand to show per-strategy contribution within that layer
- KPI cards above: Total Sharpe, Baseline Sharpe, Alpha Added

### 3. VPIN Gauge (P1)

**Location**: `src/components/trading/VPINGauge.tsx`
**Zone**: Zone 1 — MONITOR (widget)

**Data Source**: `GET /analytics/vpin/{symbol}`
```json
{
  "symbol": "NSE:RELIANCE",
  "vpin": 0.42,
  "history": [0.38, 0.41, 0.43, 0.42],
  "threshold_amber": 0.5,
  "threshold_red": 0.7,
  "updated_at": "2026-03-18T10:30:00+05:30"
}
```

**Visual Design**:
- Radial gauge (like India VIX gauge in PDF Section 6.9)
- Green zone: 0-0.5, Amber zone: 0.5-0.7, Red zone: 0.7-1.0
- Needle shows current VPIN value
- Sparkline below gauge shows 30-min history
- Flash animation on threshold breach

### 4. India VIX Gauge (P1)

**Location**: `src/components/trading/IndiaVIXGauge.tsx`
**Zone**: Zone 1 — MONITOR (widget)

**Data Source**: `GET /market-data/vix`
```json
{
  "current": 14.5,
  "change_pct": -2.3,
  "percentile_60d": 0.25,
  "zones": {"low": 15, "normal": 25, "high": 40}
}
```

**Visual Design**: Per PDF Section 6.9 — radial gauge with green (<15), yellow (15-25), red (>25) zones.

### 5. Feature Importance SHAP (P2)

**Location**: `src/pages/ml/FeatureImportancePage.tsx`
**Zone**: Zone 3 — INTELLIGENCE

**Data Source**: `GET /ml/feature-importance/{symbol}`
```json
{
  "symbol": "NSE:RELIANCE",
  "shap_values": [
    {"feature": "rsi_14", "importance": 0.15, "direction": "positive"},
    {"feature": "sector_momentum_rank", "importance": 0.12, "direction": "negative"},
    {"feature": "delivery_zscore", "importance": 0.09, "direction": "positive"}
  ],
  "base_value": 0.33,
  "prediction": 0.72,
  "model_type": "lightgbm"
}
```

**Visual Design**: Per PDF Section 8.7 — SHAP waterfall chart (recharts horizontal bar chart), features sorted by |importance|, red bars = negative direction, teal bars = positive.

### 6. Cross-Sectional Heatmap (P2)

**Location**: `src/pages/intelligence/CrossSectionalHeatmap.tsx`
**Zone**: Zone 3 — INTELLIGENCE

**Data Source**: `GET /intelligence/cross-sectional-heatmap`
```json
{
  "sectors": ["Banking", "IT", "Oil & Gas", "Pharma", "Auto", "FMCG"],
  "metrics": ["relative_strength", "sentiment", "delivery_pct", "momentum"],
  "data": [
    {"sector": "Banking", "relative_strength": 0.78, "sentiment": 0.6, "delivery_pct": 38, "momentum": 0.65},
    {"sector": "IT", "relative_strength": 0.45, "sentiment": 0.3, "delivery_pct": 32, "momentum": 0.40}
  ]
}
```

**Visual Design**: Nivo heatmap (sector rows × metric columns), cell color intensity = value. Green = positive, Red = negative. Hover shows exact value + rank.

### 7. Institutional Flow Chart (P2)

**Location**: `src/pages/market/InstitutionalFlowPage.tsx`
**Zone**: Zone 1 — MONITOR

**Data Source**: `GET /market-data/institutional-flow`
```json
{
  "daily": [
    {"date": "2026-03-17", "fii_net": -1234.5, "dii_net": 987.2},
    {"date": "2026-03-18", "fii_net": 456.7, "dii_net": -234.1}
  ],
  "cumulative_30d": {"fii_net": -5678.9, "dii_net": 4321.0}
}
```

**Visual Design**: Dual-axis bar chart (recharts). FII bars above/below zero line (teal=buy, red=sell). DII bars overlaid with different opacity. Cumulative line overlay for 30-day trend.

### 8. Feature Store Health Panel (P3)

**Location**: `src/pages/system/FeatureStoreHealth.tsx`
**Zone**: Zone 4 — SYSTEM

**Data Source**: `GET /system/feature-store-health`
```json
{
  "online_store": {"symbols_cached": 198, "total_symbols": 200, "avg_staleness_seconds": 45, "cache_hit_rate": 0.97},
  "offline_store": {"total_rows": 5760000, "latest_ts": "2026-03-18T10:25:00", "disk_usage_mb": 450},
  "precompute": {"last_run": "2026-03-18T10:25:00", "duration_seconds": 12, "status": "ok"}
}
```

**Visual Design**: 3 status cards (Online Store, Offline Store, Precompute). Each with health badge (green/amber/red), key metrics, last-run timestamp. Progress bars for cache hit rate and symbol coverage.

---

### 9. Alpha Report Viewer (P1)

**Location**: `src/pages/analytics/AlphaReportPage.tsx`
**Zone**: Zone 2 — PERFORMANCE

**Data Source**: `GET /analytics/alpha-report`
```json
{
  "report_date": "2026-03-18",
  "layers": [
    {"name": "Baseline (42 1m features)", "sharpe": 0.45, "max_drawdown": -3.2, "win_rate": 0.52},
    {"name": "+ Multi-Timeframe (82)", "sharpe": 0.68, "max_drawdown": -2.8, "win_rate": 0.55, "delta": 0.23},
    {"name": "+ Cross-Sectional (Universe)", "sharpe": 0.95, "max_drawdown": -2.1, "win_rate": 0.58, "delta": 0.27},
    {"name": "+ Alt Data + Order Flow", "sharpe": 1.12, "max_drawdown": -1.9, "win_rate": 0.60, "delta": 0.17}
  ],
  "total_alpha_added": 0.67,
  "measurement_method": "walk-forward (3-month train, 1-month test, rolling)"
}
```

**Visual Design**:
- Stacked bar chart: each layer shows its Sharpe delta contribution
- Cumulative Sharpe line overlay rising from baseline to final
- Table below with all metrics per layer
- "Last Updated" badge with report_date
- NOTE: This is a REPORT, not real-time. Generated weekly by alpha verification task.

---

### 10. Put-Call Ratio Gauge (P1)

**Location**: `src/components/trading/PCRGauge.tsx`
**Zone**: Zone 1 — MONITOR (widget)

**Data Source**: `GET /market-data/pcr`
```json
{
  "nifty_pcr": 1.15,
  "change_pct": 3.2,
  "interpretation": "moderately_bullish",
  "history_30d": [0.9, 1.0, 1.1, 1.15],
  "updated_at": "2026-03-18T10:45:00+05:30"
}
```

**Visual Design**: Radial gauge — green zone (>1.2 bullish), amber (0.8-1.2 neutral), red (<0.8 bearish). Sparkline of 30-day PCR trend below.

### 11. Backtest-to-Live Reconciliation Dashboard (P2)

**Location**: `src/pages/analytics/ReconciliationPage.tsx`
**Zone**: Zone 2 — PERFORMANCE

**Data Source**: `GET /analytics/backtest-live-gap`
```json
{
  "daily_gaps": [
    {"date": "2026-03-17", "backtest_sharpe": 1.45, "live_sharpe": 1.12, "gap": -0.33},
    {"date": "2026-03-18", "backtest_sharpe": 1.50, "live_sharpe": 1.35, "gap": -0.15}
  ],
  "alert_active": false,
  "avg_gap_7d": -0.18,
  "primary_cause": "slippage on illiquid symbols"
}
```

**Visual Design**: Dual-line chart (backtest Sharpe vs live Sharpe). Gap area shaded red when |gap| > 0.3. Alert badge when alert_active=true. Table of daily breakdown below.

---

## Integration Notes

- All new endpoints use existing auth: `Depends(require_roles("admin", "trader"))`
- Use existing `tradingApi` / `analyticsApi` pattern in `lib/api.ts`
- Register new widgets in `widget-registry.ts` for dashboard drag-and-drop
- Add routes to `App.tsx` router under appropriate zone paths
- Follow existing test patterns: Vitest + RTL + MSW mocking
