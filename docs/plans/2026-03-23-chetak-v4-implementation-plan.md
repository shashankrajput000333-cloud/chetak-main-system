# Chetak v4 Autonomous Trading Intelligence — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a complete autonomous supervision terminal (13 screens, 54 widgets) with AI Chat control plane, wired to existing FastAPI backend with 28 strategies, 7 ML models, and 8 autonomous managers.

**Architecture:** Vite 6 + React 19 + TypeScript + shadcn/ui + TanStack Query/Table + Zustand. Charts via Recharts (analytics), Lightweight Charts (candlestick), Plotly (advanced), D3 (statistical). Backend: 7 new FastAPI endpoints + 4 stub completions. Widget registry + workspace presets + density system.

**Tech Stack:** Vite 6, React 19, TypeScript 5.x, shadcn/ui, Tailwind CSS 4, TanStack Query v5, Zustand, Recharts, Plotly.js, D3.js, TradingView Lightweight Charts v5, React Flow v12, TanStack Table v8, Lucide React, motion v11, Vitest

**Design Doc:** `docs/plans/2026-03-23-chetak-v4-autonomous-ui-design.md`

**Constraints:**
- ALL user modifications go through AI Chat (except kill switch/halt emergency buttons)
- UI is read-only supervision — "Observe, Don't Operate"
- Dark theme (#0a0a0f bg, #6366f1 primary, Inter + JetBrains Mono)
- Widget registry pattern: register in registry + add to layout (TWO-step wiring)
- Every chart maps to a REAL backend data source (no mock data in production)
- TDD: write failing test first, then implement
- Backend uses DI exclusively (Depends(), no app.state)

---

## Work Package Overview

| WP | Name | Scope | Depends On | Est. Tasks |
|----|------|-------|-----------|------------|
| WP-0 | Scaffold + Design System | Vite project, deps, tokens, shell | Nothing | 8 |
| WP-1 | Core Infrastructure | API client, WS manager, widget registry, stores | WP-0 | 10 |
| WP-2 | Dashboard Screen | 8 widgets, KPI cards, equity curve, positions, orders | WP-1 | 12 |
| WP-3 | Strategies Grid + Detail | 28 strategy cards, candlestick, regime equity, heatmap | WP-1 | 14 |
| WP-4 | Risk Dashboard | VaR gauge, correlation heatmap, treemap, OTR monitor | WP-1 | 10 |
| WP-5 | Analytics / Tearsheet | 9 widgets, Q-Q plot, violin, waterfall, Sankey | WP-1 + BE-1 | 12 |
| WP-6 | ML Pipeline | Model comparison, drift heatmap, anomaly, 3D surface | WP-1 | 8 |
| WP-7 | Pipeline Observatory | React Flow DAG, task status, execution feed | WP-1 + BE-2 | 8 |
| WP-8 | AI Chat Panel | SSE streaming, tool dispatch, T0-T3 tiers, PIN gate | WP-1 | 8 |
| WP-9 | Strategy Builder | NL mode + Visual mode (React Flow), preview card | WP-8 | 10 |
| WP-10 | Simulation Lab | 12 backtest widgets, MC bands, multi-TF matrix, DSR | WP-1 + BE-3 | 10 |
| WP-11 | Operations Screens | BackOffice, Brokers, Settings | WP-1 | 6 |
| WP-12 | Polish + Deploy | Testing, a11y, performance, Docker, docs | All | 8 |
| BE-1 | Backend: Analytics Endpoints | regime-equity, tearsheet, qq-plot, yearly, funnel | Nothing | 6 |
| BE-2 | Backend: System Endpoints | pipeline-status, task recorder, decision-audit | Nothing | 5 |
| BE-3 | Backend: Backtest Batch | POST /backtest/batch, PBO/MinBTL computation | Nothing | 4 |
| BE-4 | Backend: Stub Completions | paper→live gates, signal-level audit, LLM chat upgrade | Nothing | 5 |

**Total: ~144 tasks across 17 work packages**

---

## WP-0: Scaffold + Design System

### Task 0.1: Create Vite Project

**Files:**
- Create: `services/frontend/` (entire directory)

**Step 1: Scaffold**
```bash
cd services
npm create vite@latest frontend -- --template react-ts
cd frontend
```

**Step 2: Verify**
```bash
npm run dev
# Should show Vite default page on http://localhost:5173
```

**Step 3: Commit**
```bash
git add services/frontend/
git commit -m "feat(visor): scaffold Vite 6 + React 19 + TypeScript"
```

### Task 0.2: Install All Dependencies

**Files:**
- Modify: `services/frontend/package.json`

**Step 1: Install production deps**
```bash
cd services/frontend
npm install @tanstack/react-query @tanstack/react-table zustand lucide-react recharts react-plotly.js plotly.js d3 @types/d3 lightweight-charts reactflow motion clsx tailwind-merge class-variance-authority
```

**Step 2: Install shadcn/ui**
```bash
npx shadcn@latest init
# Select: TypeScript, Tailwind CSS, globals.css, CSS variables, --
npx shadcn@latest add button card badge dialog dropdown-menu input label select separator sheet skeleton table tabs toast tooltip progress scroll-area
```

**Step 3: Install dev deps**
```bash
npm install -D vitest @testing-library/react @testing-library/jest-dom @testing-library/user-event jsdom @vitejs/plugin-react
```

**Step 4: Commit**
```bash
git add -A
git commit -m "feat(visor): install all dependencies — shadcn, charts, state, testing"
```

### Task 0.3: Configure Design System Tokens

**Files:**
- Create: `services/frontend/src/styles/globals.css`
- Modify: `services/frontend/tailwind.config.ts`

**Step 1: Write CSS tokens** (from Perplexity prototype + UX Pro Max validation)
```css
@tailwind base;
@tailwind components;
@tailwind utilities;

@layer base {
  :root {
    --bg: 240 15% 3.9%;           /* #0a0a0f */
    --surface-1: 240 15% 6.7%;    /* #111118 */
    --surface-2: 240 13% 11.8%;   /* #1a1a24 */
    --surface-3: 240 15% 16.9%;   /* #222233 */
    --border: 240 13% 19.2%;      /* #2a2a38 */
    --primary: 239 84% 67%;       /* #6366f1 */
    --profit: 152 100% 39%;       /* #00c853 */
    --loss: 348 100% 55%;         /* #ff1744 */
    --warning: 38 92% 50%;        /* #f59e0b */
    --info: 199 89% 48%;          /* #0ea5e9 */
    --text-primary: 240 20% 92%;  /* #e4e4ef */
    --text-secondary: 240 8% 58%; /* #8888a0 */
    --text-muted: 240 10% 37%;    /* #55556a */
    --radius: 0.5rem;
    --sidebar-w: 56px;
    --topbar-h: 42px;
    --statusbar-h: 28px;
    --font-ui: 'Inter', system-ui, sans-serif;
    --font-mono: 'JetBrains Mono', monospace;
  }
}
```

**Step 2: Configure Tailwind** to use tokens

**Step 3: Commit**

### Task 0.4: Configure Vitest

**Files:**
- Create: `services/frontend/vitest.config.ts`
- Create: `services/frontend/src/test/setup.ts`

### Task 0.5: Create CLAUDE.md for Frontend

**Files:**
- Create: `services/frontend/CLAUDE.md`

Document: stack, file patterns, widget registry pattern, design tokens, testing patterns, gotchas.

### Task 0.6: Build Global Shell Layout

**Files:**
- Create: `services/frontend/src/components/layout/AppShell.tsx`
- Create: `services/frontend/src/components/layout/Sidebar.tsx`
- Create: `services/frontend/src/components/layout/TopBar.tsx`
- Create: `services/frontend/src/components/layout/StatusBar.tsx`
- Create: `services/frontend/src/components/layout/ChatPanel.tsx` (placeholder)
- Test: `services/frontend/src/components/layout/__tests__/AppShell.test.tsx`

The shell: sidebar (56px) + topbar (42px) + main content area + status bar (28px) + collapsible chat panel (right side, 20% width).

### Task 0.7: Build Emergency Controls

**Files:**
- Create: `services/frontend/src/components/controls/KillSwitch.tsx`
- Create: `services/frontend/src/components/controls/HaltAll.tsx`
- Test: `services/frontend/src/components/controls/__tests__/KillSwitch.test.tsx`

Kill switch (red) and Halt All (amber) buttons in sidebar bottom. Always visible. Click → confirmation dialog → API call.

### Task 0.8: Set Up React Router + Page Stubs

**Files:**
- Create: `services/frontend/src/pages/` (13 page stubs)
- Create: `services/frontend/src/router.tsx`

All 13 screens as empty page components with sidebar navigation wired.

---

## WP-1: Core Infrastructure

### Task 1.1: API Client (Axios + interceptors)

**Files:**
- Create: `services/frontend/src/lib/api.ts`
- Test: `services/frontend/src/lib/__tests__/api.test.ts`

Axios instance pointed at FastAPI (configurable base URL). JWT auth interceptor. Error handling. Indian currency formatter.

### Task 1.2: WebSocket Manager

**Files:**
- Create: `services/frontend/src/lib/ws.ts`
- Test: `services/frontend/src/lib/__tests__/ws.test.ts`

WebSocket connection to `/ws` with JWT auth in first message. Auto-reconnect with exponential backoff. Channel subscription: `orders`, `positions`, `ticks:{symbol}`, `decisions`. Event emitter pattern for React hooks.

### Task 1.3: TanStack Query Config + Hooks

**Files:**
- Create: `services/frontend/src/hooks/useApi.ts` (generic query/mutation hooks)
- Create: `services/frontend/src/hooks/queries/` (per-endpoint query hooks)

Hooks for every API endpoint. Polling intervals: KPIs (5s), positions (WS), orders (WS), strategies (30s).

### Task 1.4: Zustand Stores

**Files:**
- Create: `services/frontend/src/stores/auth-store.ts`
- Create: `services/frontend/src/stores/layout-store.ts`
- Create: `services/frontend/src/stores/ws-store.ts`
- Create: `services/frontend/src/stores/chat-store.ts`

Auth (JWT token, user), Layout (sidebar collapsed, density, active workspace), WS (connection state, subscriptions), Chat (messages, pending tools, PIN state).

### Task 1.5: Widget Registry + Layout Persistence

**Files:**
- Create: `services/frontend/src/widgets/widget-registry.ts`
- Create: `services/frontend/src/widgets/useLayoutPersist.ts`
- Create: `services/frontend/src/widgets/WidgetGrid.tsx`
- Test: `services/frontend/src/widgets/__tests__/widget-registry.test.ts`

TWO-STEP wiring: (1) register widget with lazy import in registry, (2) add widget ID to workspace layout. react-grid-layout v2 with ResponsiveGridLayout + useContainerWidth().

### Task 1.6: Workspace Presets

**Files:**
- Create: `services/frontend/src/widgets/WorkspacePresetProvider.tsx`
- Create: `services/frontend/src/widgets/presets/` (6 presets)

Presets: Trading, Analytics, Risk, ML, Operations, Custom. Ctrl+1-6 keyboard shortcuts.

### Task 1.7: Density System

**Files:**
- Create: `services/frontend/src/providers/DensityProvider.tsx`
- Create: `services/frontend/src/hooks/useDensity.ts`

Compact/Comfortable/Spacious toggle affecting padding, font sizes, row heights globally via CSS classes.

### Task 1.8: Formatters + Indian Currency Utils

**Files:**
- Create: `services/frontend/src/lib/formatters.ts`
- Test: `services/frontend/src/lib/__tests__/formatters.test.ts`

`formatINR(amount)` → "₹12,345" or "₹1.23L". `formatPnL(amount)` → "+₹234" (green) / "-₹56" (red). `formatPercent()`, `formatSharpe()`, `formatTimestamp()` (IST).

### Task 1.9: Common Chart Wrappers

**Files:**
- Create: `services/frontend/src/components/charts/EquityCurve.tsx`
- Create: `services/frontend/src/components/charts/RegimeShadedChart.tsx`
- Create: `services/frontend/src/components/charts/HeatmapChart.tsx`
- Create: `services/frontend/src/components/charts/GaugeChart.tsx`

Reusable chart wrappers with consistent styling, loading skeletons, error states, empty states (per UX Pro Max checklist).

### Task 1.10: Price Flash Animation Component

**Files:**
- Create: `services/frontend/src/components/trading/PriceFlash.tsx`

Green flash on price increase, red flash on decrease. Uses motion v11. Matches v2 pattern.

---

## WP-2: Dashboard Screen (8 Widgets)

### Task 2.1-2.8: One task per widget

Each widget follows the same pattern:
1. Write test (renders, handles loading, handles error, handles empty)
2. Implement widget component
3. Register in widget-registry.ts
4. Add to Trading workspace preset
5. Wire API hook (TanStack Query or WebSocket)

**Widgets:**
- 2.1: KPI Cards (daily P&L, equity, win rate, Sharpe) — polls `GET /dashboard/summary` every 5s
- 2.2: Equity Curve 30d (regime-shaded) — `GET /analytics/regime-equity-curve`
- 2.3: Open Positions Table — WebSocket `positions` channel
- 2.4: Recent Orders Table — WebSocket `orders` channel (orders:state relay)
- 2.5: Strategy Health Sparklines — `GET /strategies` with mini inline charts
- 2.6: Regime + Hurst Panel — `GET /risk/metrics` (already exists!)
- 2.7: System Status Strip — `GET /system/health` + `GET /autonomous/readiness-status`
- 2.8: Decision Feed — WebSocket `decisions` channel (scrolling audit log)

---

## WP-3: Strategies Grid + Detail (14 tasks)

### Tasks 3.1-3.5: Strategy Grid Screen
- 3.1: Strategy Card component (name, type badge, P&L, Sharpe, regime affinity)
- 3.2: Grid/Table/Performance view switcher
- 3.3: Strategy Radar (Plotly Scatterpolar) — multi-metric overlay
- 3.4: Strategy Funnel (Plotly Funnel) — signals→filtered→executed→profitable
- 3.5: Parallel Coordinates (Plotly) — drag-to-filter 28 strategies across 6 metrics

### Tasks 3.6-3.14: Strategy Detail Screen
- 3.6: Candlestick + indicator overlays (Lightweight Charts)
- 3.7: Entry/exit markers on candlestick
- 3.8: Regime-shaded equity curve (Recharts + ReferenceArea)
- 3.9: Monthly returns heatmap (D3 calendar)
- 3.10: Trade scatter (Plotly — holding time vs return, color=regime)
- 3.11: Rolling Sharpe vs benchmark
- 3.12: Decision Audit Trail table (per-trade "why" context)
- 3.13: Drawdown waterfall
- 3.14: Strategy lifecycle Gantt (Plotly)

---

## WP-4: Risk Dashboard (10 tasks)

- 4.1: VaR gauge (Plotly Gauge)
- 4.2: Correlation heatmap (D3/Plotly — symbol×symbol matrix)
- 4.3: Exposure treemap (Plotly — portfolio→strategy→symbol, color=P&L)
- 4.4: Daily loss progress bar (shadcn Progress — current vs limit)
- 4.5: OTR monitor (Recharts Line + SEBI 50 threshold)
- 4.6: Margin usage stacked bar (by segment×product_type)
- 4.7: Risk sunburst (Plotly — hierarchical risk decomposition)
- 4.8: Kill switch state panel (status + history)
- 4.9: Adaptive risk manager state (4-state: RELAXED/NORMAL/CAUTIOUS/DEFENSIVE)
- 4.10: Wire all to `GET /risk/metrics` aggregate endpoint

---

## WP-5: Analytics / Tearsheet (12 tasks) — Requires BE-1

- 5.1: Cumulative returns vs Nifty 50 benchmark
- 5.2: Drawdown waterfall (negative area)
- 5.3: Q-Q plot (D3 SVG) — needs `GET /analytics/qq-plot`
- 5.4: Return distribution violin (Plotly — per strategy)
- 5.5: Yearly returns horizontal bars
- 5.6: P&L waterfall (Plotly — gross→fees→slippage→net, Indian 6-component)
- 5.7: Factor attribution time series (Recharts StackedArea — Brinson-Fachler)
- 5.8: Capital flow Sankey (Plotly — initial→strategies→P&L→fees→net)
- 5.9: Calendar heatmap (D3 — daily returns by date)
- 5.10: Rolling volatility overlay
- 5.11: Professional tearsheet layout (grid composing sub-charts)
- 5.12: Tearsheet export (PDF/PNG)

---

## WP-6: ML Pipeline (8 tasks)

- 6.1: Multi-model PnL comparison (Recharts Line — 7 trainers)
- 6.2: Drift PSI heatmap (Plotly — feature×time)
- 6.3: Anomaly Mahalanobis distance (Recharts Line + threshold per symbol)
- 6.4: Feature importance bars (SHAP values)
- 6.5: 3D parameter surface (Plotly Surface — hyperopt landscape)
- 6.6: Regime HMM probability (Recharts StackedArea — state transitions)
- 6.7: Model lifecycle panel (champion/challenger/archived states)
- 6.8: Training pipeline DAG (React Flow — feature eng → labeling → training → eval)

---

## WP-7: Pipeline Observatory (8 tasks) — Requires BE-2

- 7.1: React Flow DAG layout (all 25+ Celery tasks as nodes)
- 7.2: Task node component (color-coded: green/red/gray/amber/blue)
- 7.3: Dependency edges (animated when running)
- 7.4: Task detail panel (bottom sheet on click — timing, result, skip reason)
- 7.5: History slider (select date to view past runs)
- 7.6: Task execution feed (real-time scrolling log)
- 7.7: Task filter (All / Running / Failed / Skipped)
- 7.8: Pipeline health summary card

---

## WP-8: AI Chat Panel (8 tasks)

- 8.1: Chat message list (user + system messages, scrollable)
- 8.2: SSE streaming integration (connect to `GET /chat/stream`)
- 8.3: Tool execution display (show when AI executes a tool — T0 read results inline)
- 8.4: T1/T2 confirmation flow (show tool preview, confirm/cancel buttons)
- 8.5: PIN entry dialog (for T2/T3 actions)
- 8.6: Chat input with send button
- 8.7: System greeting on connect (current status summary)
- 8.8: Collapsible panel toggle (20% width, slides in/out)

---

## WP-9: Strategy Builder (10 tasks)

- 9.1: NL input mode (large textarea + submit)
- 9.2: Strategy Preview Card (parsed result with parameter sliders)
- 9.3: "Backtest Across Universe" CTA button
- 9.4: Backtest progress indicator (polling backtest batch)
- 9.5: Results table (top performers ranked by DSR)
- 9.6: Visual Builder — React Flow canvas
- 9.7: Condition blocks (RSI, MACD, BB, Volume, Regime)
- 9.8: Action blocks (BUY, SELL, Stop Loss, Take Profit)
- 9.9: Block connection validation (real-time)
- 9.10: "Compile to Strategy" button (visual → same preview card)

---

## WP-10: Simulation Lab (10 tasks) — Requires BE-3

- 10.1: Backtest config panel (strategy, symbol, dates, timeframe)
- 10.2: Equity curve + Monte Carlo fan chart (5/25/50/75/95th percentile bands)
- 10.3: Multi-timeframe matrix heatmap (5 TFs × metrics)
- 10.4: Regime-conditional tearsheet table
- 10.5: Trade scatter (holding time vs return, color=regime)
- 10.6: Cost waterfall (6-component Indian fee decomposition)
- 10.7: Walk-forward OOS table (IS vs OOS Sharpe, degradation %)
- 10.8: Universe scan heatmap (202×28 Sharpe matrix)
- 10.9: Top performers bubble chart (Sharpe vs WinRate, size=trades)
- 10.10: Deflated Sharpe ranking (raw vs DSR dual bars)

---

## WP-11: Operations Screens (6 tasks)

- 11.1: BackOffice — MTM table, charges breakdown, tax summary
- 11.2: BackOffice — Multi-broker positions aggregation
- 11.3: Brokers — Connection status cards (4 brokers), auto-login status
- 11.4: Brokers — Account info, fund balance, margin usage
- 11.5: Settings — Risk limits, kill switch config, density toggle, workspace management
- 11.6: Settings — API keys display (read-only), notification preferences

---

## WP-12: Polish + Deploy (8 tasks)

- 12.1: Accessibility audit (axe-core, keyboard nav, WCAG AA contrast)
- 12.2: Performance optimization (lazy routes, virtualized lists, chart downsampling)
- 12.3: Responsive breakpoints (1440px, 1024px, 768px)
- 12.4: Error boundaries on every page + empty states for all widgets
- 12.5: Docker configuration (nginx.conf, Dockerfile, docker-compose.yml visor service)
- 12.6: Update root CLAUDE.md (strategy count, test count, frontend service)
- 12.7: Update memory files with v4 UI completion
- 12.8: Smoke test all 13 screens

---

## BE-1: Backend Analytics Endpoints (6 tasks)

### Task BE-1.1: Regime Equity Curve Endpoint

**Files:**
- Modify: `services/backend/src/api/v1/endpoints/analytics.py`
- Modify: `services/backend/src/services/base.py` (add ABC method)
- Modify: `services/backend/src/services/impl/analytics_service.py`
- Test: `services/backend/tests/test_regime_equity_curve.py`

**Step 1: Write failing test**
```python
async def test_regime_equity_curve_returns_data():
    response = await client.get("/api/v1/analytics/regime-equity-curve?strategy_id=test")
    assert response.status_code == 200
    data = response.json()
    assert "data" in data
    assert "regime_stats" in data
```

**Step 2: Implement** — query PerformanceStore daily returns + RegimeDetector state history, join by date. Return `{date, equity, regime, benchmark}[]`.

### Task BE-1.2: Professional Tearsheet Endpoint
### Task BE-1.3: Q-Q Plot Endpoint
### Task BE-1.4: Strategy Funnel Endpoint
### Task BE-1.5: Yearly Returns Endpoint
### Task BE-1.6: Wire all to router + commit

---

## BE-2: System Endpoints (5 tasks)

### Task BE-2.1: Pipeline Task Recorder

**Files:**
- Create: `services/worker/src/tasks/task_recorder.py`
- Modify: `services/worker/src/celery_app.py` (add Celery signal handlers)

Add `@task_success.connect` and `@task_failure.connect` signal handlers that write `TaskExecutionRecord` to Redis list `pipeline:tasks:{date}`.

### Task BE-2.2: Pipeline Status Endpoint
### Task BE-2.3: Decision Audit Endpoint
### Task BE-2.4: Decision Audit Signal-Level Metadata

Enhance `signal_service.py:handle_signal()` to attach full decision context to order metadata:
- All indicator values at signal time
- ML score + abstention flag
- Regime + affinity
- All risk check pass/fail
- Sizing breakdown (base × ml × regime × correlation × stat)

### Task BE-2.5: Wire + commit

---

## BE-3: Backtest Batch Endpoint (4 tasks)

### Task BE-3.1: Batch Backtest Celery Task
### Task BE-3.2: PBO Computation (Combinatorial Symmetric CV)
### Task BE-3.3: MinBTL Computation
### Task BE-3.4: POST /backtest/batch endpoint + wire

---

## BE-4: Stub Completions (5 tasks)

### Task BE-4.1: Paper-to-Live Gates Implementation

**Files:**
- Modify: `services/strategy-engine/src/autonomous/paper_to_live_manager.py`
- Test: `services/strategy-engine/tests/test_paper_to_live_gates.py`

Implement `evaluate()` with gates: min_trades ≥ 50, sharpe > 0.5, parity_drift < 30%.

### Task BE-4.2: LLM Chat Upgrade (keyword → Claude tool-calling)
### Task BE-4.3: Monthly Universe Re-Scan Celery Task
### Task BE-4.4: Instrument Metadata Endpoint
### Task BE-4.5: Wire + commit

---

## Execution Order (Critical Path)

```
Week 1:  WP-0 (scaffold) → WP-1 (infra) → BE-1 + BE-2 (parallel, backend)
Week 2:  WP-2 (dashboard) + WP-8 (chat) in parallel
Week 3:  WP-3 (strategies) + WP-4 (risk) in parallel
Week 4:  WP-5 (analytics) + WP-6 (ML) in parallel + BE-3 (batch backtest)
Week 5:  WP-7 (pipeline) + WP-9 (builder) in parallel + BE-4 (stubs)
Week 6:  WP-10 (simulation) + WP-11 (operations) in parallel
Week 7:  WP-12 (polish + deploy)
```

Backend work packages (BE-1 through BE-4) can run in parallel with frontend work from Week 1.

---

## Verification Checkpoints

| Checkpoint | When | Criteria |
|------------|------|---------|
| CP-1 | After WP-1 | Shell renders, API connects, WS connects, widget grid works |
| CP-2 | After WP-2 | Dashboard shows real data (KPIs, positions, orders) |
| CP-3 | After WP-3+4 | Strategy cards + risk dashboard with real data |
| CP-4 | After WP-5+6 | Tearsheet + ML pipeline with advanced charts |
| CP-5 | After WP-7+8 | Pipeline DAG + AI Chat working end-to-end |
| CP-6 | After WP-9+10 | Strategy builder + simulation lab functional |
| CP-7 | After WP-12 | All 13 screens passing, Docker deployed, a11y audit passed |

---

## Pre-Implementation Discovery Checklist

Before EVERY task, the implementing agent MUST:
1. `grep -r "{feature_keyword}" services/ packages/` — find existing implementations
2. Read the target file fully before editing
3. Check `services/backend/src/api/v1/router.py` for existing endpoints
4. Check `services/strategy-engine/src/autonomous/` for existing managers
5. Check `services/backend/src/core/chat_tools.py` for existing tools
6. Verify API response schemas match frontend expectations
