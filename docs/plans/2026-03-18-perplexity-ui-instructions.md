# Perplexity UI Implementation Instructions — Alpha Pyramid Components (v2)

> **Updated**: 2026-03-22. All API endpoints verified against running backend.
> **Context**: Implement frontend UI components for the Alpha Generation Pyramid. All backend endpoints listed below are LIVE and returning data. Implement ONLY the frontend using the existing React + TypeScript + shadcn/ui stack.
> **Auth**: ALL endpoints require JWT Bearer token. Header: `Authorization: Bearer <access_token>`. Obtain via `POST /api/v1/auth/login`.
> **Base URL**: `http://localhost:8000/api/v1` (dev) or `https://<domain>/api/v1` (prod)

---

## Existing Stack (DO NOT change)

- React 19, TypeScript 5.x, Vite 6, Tailwind CSS v4
- shadcn/ui (Radix UI), Zustand 5, TanStack Query 5, Axios
- recharts (analytics), lightweight-charts v5 (candlestick), react-grid-layout (dashboard)
- motion (animations), Zod (validation)
- Dark theme: `#0a0e17` background, `#20808D` teal accent
- `formatINR()`, `formatISTTime()` from `lib/formatters.ts`
- API client: `src/api/endpoints/` (19 endpoint modules)
- Existing pages: 65 pages (including IntelligenceCenterPage, MlDashboardPage, AnalyticsPage)
- Widget registry: `src/pages/dashboard/widget-registry.ts` (24+ widgets)

---

## API Namespace

**All Alpha Pyramid endpoints live under ONE prefix**: `/api/v1/alpha-pyramid/`

This is the ONLY namespace for new pyramid components. Do NOT scatter across `/intelligence/`, `/analytics/`, `/market-data/`.

Rate limit: 30 requests/minute per client IP.

---

## Components to Build (11 total)

### 1. Universe Rankings Board (P0)

**Location**: `src/pages/alpha-pyramid/UniverseRankingsPage.tsx`

**Endpoint**: `GET /api/v1/alpha-pyramid/universe?limit=200`

**Response** (Pydantic-validated):
```json
{
  "rankings": [
    {
      "rank": 1,
      "symbol": "NSE:RELIANCE",
      "predicted_return": 0.82,
      "sector": "Oil & Gas",
      "confidence": 0.65,
      "selected": true
    }
  ],
  "selected_count": 20
}
```

**Visual Design**:
- Data table with 200 rows, sortable by any column
- Top N rows (where `selected: true`) highlighted with teal left-border accent
- `predicted_return` shown as horizontal progress bar (0-1 scale)
- Sector column with colored badge
- Auto-refresh every 15 min via TanStack Query `refetchInterval: 900_000`

### 2. Alpha Layer Attribution (P0)

**Location**: `src/pages/alpha-pyramid/LayerAttributionPage.tsx`

**Endpoint**: `GET /api/v1/alpha-pyramid/layers`

**Response**:
```json
{
  "layers": [
    {"layer": "Single-TF Technicals", "sharpe_contribution": 0.45, "feature_count": 42},
    {"layer": "Regime Adaptation", "sharpe_contribution": 0.35, "feature_count": 5},
    {"layer": "Multi-Timeframe", "sharpe_contribution": 0.28, "feature_count": 40},
    {"layer": "Cross-Sectional", "sharpe_contribution": 0.32, "feature_count": 30},
    {"layer": "Alternative Data", "sharpe_contribution": 0.18, "feature_count": 8},
    {"layer": "Order Flow", "sharpe_contribution": 0.12, "feature_count": 6}
  ],
  "total_sharpe": 1.70
}
```

**Visual Design**:
- Stacked pyramid chart (custom SVG or recharts AreaChart inverted)
- Each layer is a horizontal band, width proportional to `sharpe_contribution`
- Color gradient: bottom = slate, top = teal
- KPI cards above: Total Sharpe, feature_count sum, layer count

### 3. Feature Store Status (P1)

**Location**: `src/pages/alpha-pyramid/FeatureStorePage.tsx`

**Endpoints** (3 tabs):

Tab 1 — Status: `GET /api/v1/alpha-pyramid/features/status`
```json
{
  "total_vectors": 5760000,
  "symbols_covered": 198,
  "latest": "2026-03-22T10:25:00+00:00",
  "version": "v3_126d"
}
```

Tab 2 — Importance: `GET /api/v1/alpha-pyramid/features/importance?model_version=latest`
```json
[
  {"feature": "rsi_14", "importance": 0.15},
  {"feature": "sector_momentum_rank", "importance": 0.12},
  {"feature": "delivery_zscore", "importance": 0.09}
]
```

Tab 3 — Freshness: `GET /api/v1/alpha-pyramid/features/freshness`
```json
{
  "symbols": [
    {"symbol": "NSE:RELIANCE", "latest": "2026-03-22T10:24:00", "age_minutes": 1.2, "stale": false},
    {"symbol": "NSE:TCS", "latest": null, "age_minutes": 999.0, "stale": true}
  ],
  "stale_count": 2
}
```

**Visual Design**:
- 3-tab layout (Status / Importance / Freshness)
- Status: KPI cards (vectors, symbols, latest update, version)
- Importance: Horizontal bar chart (SHAP waterfall), sorted by |importance|, teal = positive
- Freshness: Table with stale/fresh badges, sortable by age

### 4. Model Comparison (P1)

**Location**: `src/pages/alpha-pyramid/ModelComparisonPage.tsx`

**Endpoint**: `GET /api/v1/alpha-pyramid/models`

**Response**:
```json
[
  {
    "symbol": "NSE:RELIANCE",
    "model_type": "lightgbm",
    "version": "v3_20260322",
    "cv_log_loss": 0.42,
    "created_at": "2026-03-22T06:00:00"
  }
]
```

**Visual Design**: Table with model type badges, log loss bar chart, created_at timestamps.

### 5. Reconciliation Dashboard (P1)

**Location**: `src/pages/alpha-pyramid/ReconciliationPage.tsx`

**Endpoints** (2 panels):

Panel 1 — Learning Log: `GET /api/v1/alpha-pyramid/reconciliation?days=30`
```json
{
  "entries": [
    {"date": "2026-03-21", "accuracy": 0.58, "profit_factor": 1.2, "sharpe_estimate": 0.85}
  ],
  "overall_accuracy": 0.56,
  "period_days": 30
}
```

Panel 2 — Backtest Gap: `GET /api/v1/alpha-pyramid/backtest-comparison`
```json
{
  "backtest_sharpe": 1.45,
  "live_sharpe": 1.12,
  "gap": -0.33
}
```

**Visual Design**:
- Panel 1: Line chart (accuracy over time) + table of daily entries
- Panel 2: Two KPI cards (backtest vs live Sharpe) with gap indicator (red if |gap| > 0.3)

### 6. Alpha Decay Analysis (P2)

**Location**: `src/pages/alpha-pyramid/AlphaDecayPage.tsx`

**Endpoint**: `GET /api/v1/alpha-pyramid/alpha-decay?strategy_id=ema_crossover`

**Response**:
```json
{
  "decay_half_life_min": 45,
  "decay_curve": [
    {"minutes_after_signal": 1, "remaining_alpha_pct": 95},
    {"minutes_after_signal": 15, "remaining_alpha_pct": 72},
    {"minutes_after_signal": 45, "remaining_alpha_pct": 50}
  ]
}
```

**Visual Design**: Area chart showing alpha decay over time. Half-life marker line. Strategy selector dropdown.

### 7. Sector Heatmap (P2)

**Location**: `src/pages/alpha-pyramid/SectorHeatmapPage.tsx`

**Endpoint**: `GET /api/v1/alpha-pyramid/sectors`

**Response**:
```json
{
  "sectors": [
    {"sector": "Banking", "avg_alpha": 0.78, "stock_count": 35, "top_stock": "HDFCBANK"},
    {"sector": "IT", "avg_alpha": 0.45, "stock_count": 28, "top_stock": "TCS"}
  ],
  "date": "2026-03-22"
}
```

**Visual Design**: Treemap or grid of sector cards. Size = stock_count, color = avg_alpha (green = high). Top stock badge on each sector tile.

### 8. Signal Pipeline Monitor (P2)

**Location**: `src/pages/alpha-pyramid/PipelinePage.tsx`

**Endpoint**: `GET /api/v1/alpha-pyramid/pipeline`

**Response**:
```json
{
  "active_symbols": 198,
  "signals_today": 42,
  "avg_latency_ms": 12.5
}
```

**Visual Design**: 3 KPI cards. Symbol count with gauge, signals with sparkline, latency with color indicator (green < 50ms, amber < 200ms, red > 200ms).

---

## Existing Endpoints (Already Have UI — Extend, Don't Rebuild)

These endpoints already have frontend pages. New Alpha Pyramid components should LINK to these, not duplicate them.

| Existing Page | Endpoint | What to Add |
|---------------|----------|-------------|
| IntelligenceCenterPage | `/intelligence/leaderboard` | Link from Universe Rankings |
| MlDashboardPage | `/ml/status`, `/ml/drift/*`, `/ml/anomaly-state` | Link from Feature Store |
| AnalyticsPage | `/analytics/attribution`, `/analytics/drawdown` | Link from Layer Attribution |
| RiskDashboardPage | `/risk/regime`, `/risk/otr` | Link from Pipeline Monitor |

---

## DEFERRED Components (Backend Endpoints NOT Built)

These 3 components from the original spec require backend endpoints that DO NOT EXIST yet. Do NOT build frontend for these until endpoints are ready.

| Component | Missing Endpoint | Status |
|-----------|-----------------|--------|
| VPIN Gauge | `GET /market-data/vpin/{symbol}` | Metric exists internally, no API |
| India VIX Gauge | `GET /market-data/vix` | Not implemented |
| Put-Call Ratio | `GET /market-data/pcr` | Not implemented |

---

## Integration Notes

### Auth
```typescript
// All requests need JWT
const api = axios.create({
  baseURL: "/api/v1",
  headers: { Authorization: `Bearer ${token}` }
});
```

### TanStack Query Pattern
```typescript
const { data } = useQuery({
  queryKey: ["alpha-pyramid", "universe"],
  queryFn: () => api.get("/alpha-pyramid/universe?limit=200").then(r => r.data),
  refetchInterval: 900_000, // 15 min
});
```

### Widget Registry
Register new widgets in `src/pages/dashboard/widget-registry.ts`:
```typescript
registry.set("alpha-universe", { component: lazy(() => import("../alpha-pyramid/UniverseWidget")), ... });
registry.set("alpha-layers", { component: lazy(() => import("../alpha-pyramid/LayersWidget")), ... });
```

### Routing
Add routes to `App.tsx` under `/alpha-pyramid/*`:
```typescript
<Route path="/alpha-pyramid" element={<AlphaPyramidLayout />}>
  <Route index element={<UniverseRankingsPage />} />
  <Route path="layers" element={<LayerAttributionPage />} />
  <Route path="features" element={<FeatureStorePage />} />
  <Route path="models" element={<ModelComparisonPage />} />
  <Route path="reconciliation" element={<ReconciliationPage />} />
  <Route path="decay" element={<AlphaDecayPage />} />
  <Route path="sectors" element={<SectorHeatmapPage />} />
  <Route path="pipeline" element={<PipelinePage />} />
</Route>
```

### Testing
Follow existing pattern: Vitest + RTL + MSW mocking. Mock `/alpha-pyramid/*` endpoints in MSW handlers.
