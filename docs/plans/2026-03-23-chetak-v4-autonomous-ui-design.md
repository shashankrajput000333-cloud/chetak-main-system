# Chetak v4 — Autonomous Trading Intelligence UI Design

> **Status**: DESIGN — Pending approval before implementation
> **Date**: 2026-03-23
> **Scope**: Full frontend rebuild + backend enhancements + system intelligence upgrades
> **Research Sources**: 3 Perplexity PDFs (200 pages), HTML prototype, 4 deep research streams, codebase data mapping (17 categories, 50+ data sources)
>
> **Codebase Cross-Check (2026-03-23)**: 6 of 16 proposed "new" features already exist in backend (autonomous/, chat_tools.py, deflated_sharpe.py, auth.py). 5 are stubbed/partial. Only 4 are truly new. See Section 11 for corrected status matrix.

---

## 1. Vision

Chetak v4 is an **autonomous supervision terminal** — not a trading cockpit. The system trades autonomously via 28 strategies, 7 ML models, HMM regime detection, and a 10-guard OMS risk pipeline. The UI exists to:

1. **Monitor** — Watch the autonomous system operate (80% of screen)
2. **Understand** — See WHY every decision was made (decision audit trail)
3. **Control via AI Chat** — All user commands go through conversational AI (20% of screen)
4. **Emergency Override** — Kill switch + halt buttons always visible

### Core Principle: "Observe, Don't Operate"

| Traditional Trading UI | Chetak v4 |
|------------------------|-----------|
| Manual order entry forms | System trades autonomously |
| Strategy parameter sliders | AI Chat: "adjust RSI period to 21" |
| Click-to-trade buttons | No manual trading |
| Complex settings panels | AI Chat handles all config |
| User drives decisions | System decides, user supervises |

---

## 2. Architecture

### 2.1 Frontend Stack

| Layer | Technology | Rationale |
|-------|-----------|-----------|
| Bundler | Vite 6 | Fastest HMR, ESM-native, matches archived v2 |
| Framework | React 19 | Concurrent rendering, matches v2 |
| Language | TypeScript 5.x | Type safety for complex financial data |
| Components | shadcn/ui + Radix | 25+ accessible components, dark mode native |
| Styling | Tailwind CSS 4 | CSS vars for design tokens, JIT |
| Server State | TanStack Query v5 | Polling, caching, WebSocket integration |
| Client State | Zustand | Lightweight, middleware for persistence |
| Charts - Financial | TradingView Lightweight Charts v5 | Candlesticks, WebGL, industry standard |
| Charts - Analytics | Recharts | Equity curves, bars, areas, heatmaps |
| Charts - Advanced | Plotly.js (react-plotly.js) | 3D surfaces, Sankey, treemap, violin, radar, funnel, waterfall |
| Charts - Statistical | D3.js (targeted) | Q-Q plot, calendar heatmap, correlation matrix |
| Flow Diagrams | React Flow v12 | Pipeline observatory, strategy builder |
| Data Grids | TanStack Table v8 | Sort, filter, virtual scroll, column resize |
| Icons | Lucide React | Consistent stroke icons, matches shadcn |
| Animations | motion v11 | Price-flash, transitions (matches v2) |
| Fonts | Inter + JetBrains Mono | Data-dense UI (matches prototype) |
| Testing | Vitest + React Testing Library | Fast, Vite-native |
| AI Chat | SSE streaming + FastAPI backend | Existing AI chat infrastructure |

### 2.2 Backend Status (Post Architectural Overhaul 2026-03-24)

**28/28 endpoints migrated to DI** — all use `Depends()`, zero `app.state` access. Clean API contract.

**Already exists (from other session's overhaul — no work needed):**

| Endpoint | Status | What It Returns |
|----------|--------|----------------|
| `GET /risk/metrics` | ✅ NEW (8ca5873) | Aggregate: regime, OTR, daily P&L, kill switch, exposure |
| `WS orders:state relay` | ✅ NEW (0bd677d) | Real-time order lifecycle broadcasts to frontend |
| `GET /autonomous/readiness-status` | ✅ EXISTS | Boot progress: containers, ML, data, risk |
| TradingService → OMS | ✅ NEW (c3d9d4a) | Manual orders route through full 10-guard chain |
| Startup validation | ✅ NEW (8ecd38d) | Fail-hard on DB/Redis, warn on optional deps |
| BackendConfig centralized | ✅ NEW (2c93b21) | All config via BACKEND_* env vars |

**New endpoints still needed (7 total):**

| Endpoint | Purpose | Data Source |
|----------|---------|------------|
| `GET /analytics/regime-equity-curve` | Regime-shaded equity data | PerformanceStore + RegimeDetector |
| `GET /analytics/tearsheet` | Professional tearsheet aggregation | Multiple sources |
| `GET /analytics/qq-plot` | Q-Q quantiles for normality | Daily returns |
| `GET /analytics/decision-audit/{order_id}` | Full decision context for a trade | Event log + metadata |
| `GET /system/pipeline-status` | Celery task execution status | Task recorder (new) |
| `GET /analytics/strategy-funnel` | Signal→filter→execute→profit stats | StatValidator + fills |
| `POST /backtest/batch` | Universe scan: 202×28 matrix | BacktestEngine batch wrapper |
| `POST /chat/command` | AI chat command execution | LLM + API dispatch |
| `GET /analytics/strategy-funnel` | Signal→filter→execute→profit pipeline | StatValidator + fills |

### 2.3 Widget Registry Architecture (Carried from v2)

```
widget-registry.ts          → Register widget with lazy import
useLayoutPersist.ts          → Add widget ID to workspace layout
WorkspacePresetProvider.tsx  → 6 presets: Trading, Analytics, Risk, ML, Operations, Custom
DensityProvider.tsx          → Compact/Comfortable/Spacious toggle
```

---

## 3. Screen Design (13 Screens)

### 3.1 Global Shell

```
┌─[Sidebar 56px]─┬─[Top Bar 42px: Status + Regime + Latency + Heartbeat]──┐
│  ◉ Dashboard    │  ● Market Open  ● Engine Running  Regime: TRENDING_UP  │
│  ◉ Strategies   │  Latency: 12ms  OMS: ✓  28 Active  Sharpe: 1.45      │
│  ◉ Pipeline     ├──────────────────────────────────────────────────────────┤
│  ◉ Risk         │                                                          │
│  ◉ Analytics    │              [Main Content Area]                         │
│  ◉ ML Pipeline  │                                                          │
│  ◉ BackOffice   │              [Widget Grid - react-grid-layout]           │
│  ◉ Simulation   │                                                          │
│  ◉ Brokers      │                                                          │
│  ◉ Builder      │                                                          │
│  ◉ Settings     │                                                          │
│                 ├──────────────────────────────────────────────────────────┤
│  [Kill Switch]  │  [AI Chat Panel - always visible, collapsible]           │
│  [Halt All]     │  > User prompt...                                        │
└─────────────────┴─[Status Bar 28px: WS ● Redis ● DB ● Kafka ●]───────────┘
```

**Emergency Controls** (always visible in sidebar bottom):
- **Kill Switch** — Red button, 1-click halt with confirmation
- **Halt All** — Amber button, pauses all strategies without killing

### 3.2 Dashboard (8 widgets)

| Widget | Chart Type | Data Source | Refresh |
|--------|-----------|------------|---------|
| KPI Cards (4) | Stat cards | `engine:daily_pnl` + PerformanceTracker | 5s poll |
| Equity Curve 30d | Recharts Area (regime-shaded) | `perf:*:daily_returns` | 1min |
| Open Positions | TanStack Table | `positions` DB | WebSocket |
| Recent Orders | TanStack Table | `orders` DB | WebSocket |
| Strategy Health Grid | Sparkline cards | PerformanceTracker per-strategy | 30s |
| Regime + Hurst Panel | Badge + gauge | `engine:regime` pub/sub | Real-time |
| System Status Strip | Status badges | Multiple health checks | 3s |
| Decision Feed | Scrolling log | Decision audit events | Real-time |

### 3.3 Strategies Grid (5 widgets)

| Widget | Chart Type | Purpose |
|--------|-----------|---------|
| 28 Strategy Cards | shadcn Card grid | Status, P&L, Sharpe per strategy |
| Strategy Radar | Plotly Scatterpolar | Multi-metric comparison overlay |
| Strategy Funnel | Plotly Funnel | Signals→filtered→executed→profitable |
| Parallel Coordinates | Plotly parallel_coordinates | Drag-to-filter multi-metric |
| Strategy Lifecycle | Plotly Gantt | Created→backtest→paper→live timeline |

### 3.4 Strategy Detail (7 widgets)

| Widget | Chart Type | Purpose |
|--------|-----------|---------|
| Candlestick + Indicators | Lightweight Charts | Price action with EMA/BB/VWAP overlays |
| Entry/Exit Markers | Lightweight Charts markers | Fill locations on price chart |
| Regime-Shaded Equity | Recharts + ReferenceArea | Strategy equity with regime bands |
| Monthly Returns Heatmap | D3.js calendar | Green/red monthly P&L grid |
| Trade Scatter | Plotly Scatter | Holding time vs return, color=regime |
| Rolling Sharpe | Recharts Line | Strategy vs benchmark over time |
| Decision Audit Trail | Scrolling table | Why each trade was taken |

### 3.5 Risk Dashboard (7 widgets)

| Widget | Chart Type | Purpose |
|--------|-----------|---------|
| VaR Gauge | Plotly Gauge | Daily VaR with breach history |
| Correlation Heatmap | D3.js/Plotly Heatmap | Symbol×symbol correlation matrix |
| Exposure Treemap | Plotly Treemap | Portfolio→strategy→symbol, color=P&L |
| Daily Loss Progress | shadcn Progress | Current loss vs limit |
| OTR Monitor | Recharts Line + threshold | Orders/sec vs SEBI 50 limit |
| Margin Usage | Recharts StackedBar | By segment×product_type |
| Risk Sunburst | Plotly Sunburst | Hierarchical risk decomposition |

### 3.6 Analytics / Professional Tearsheet (9 widgets)

| Widget | Chart Type | Purpose |
|--------|-----------|---------|
| Cumulative Returns vs Benchmark | Recharts Line | Strategy vs Nifty 50 |
| Drawdown Waterfall | Recharts Area (negative) | Peak-to-trough visualization |
| Q-Q Plot | D3.js SVG | Return normality test |
| Return Distribution Violin | Plotly Violin | Per-strategy distribution shape |
| Yearly Returns Bars | Recharts Bar | Annual performance |
| P&L Waterfall | Plotly Waterfall | Gross→fees→slippage→net |
| Factor Attribution | Recharts StackedArea | Brinson-Fachler over time |
| Capital Flow Sankey | Plotly Sankey | Initial→strategies→P&L→fees→net |
| Calendar Heatmap | D3.js | Daily returns by date |

### 3.7 ML Pipeline (6 widgets)

| Widget | Chart Type | Purpose |
|--------|-----------|---------|
| Multi-Model PnL | Recharts Line | 7 trainers comparison |
| Drift PSI Heatmap | Plotly Heatmap | Feature×time drift |
| Anomaly Distance | Recharts Line + threshold | Mahalanobis per symbol |
| Feature Importance | Recharts Bar | SHAP values |
| 3D Parameter Surface | Plotly Surface | Hyperopt landscape |
| Regime HMM Probability | Recharts StackedArea | State transition over time |

### 3.8 Pipeline Observatory (React Flow)

Interactive DAG showing all Celery tasks:
- Node per task (color = last run status: green/red/gray)
- Edges show dependencies
- Click node → shows: last run time, duration, result, skip reason
- Real-time: nodes pulse when running
- Tracks: what ran, what skipped, WHY skipped

### 3.9 Strategy Builder (AI Chat + React Flow)

Two modes:
1. **NL Mode** — Type in AI Chat: "Create a strategy that buys when RSI < 30 and MACD crosses above signal"
2. **Visual Mode** — React Flow canvas: drag condition/action blocks

Both produce same output → Strategy Preview → Backtest → Deploy

### 3.10 Simulation Lab (12 widgets — Enhanced with Academic Rigor)

Based on Lopez de Prado (AFML), Bailey et al. (PBO), and quantstats/pyfolio patterns:

| # | Widget | Chart Type | Data Source | Academic Justification |
|---|--------|-----------|------------|------------------------|
| 1 | Backtest Config Panel | AI Chat or form | User input | Configure strategy×symbol×timeframe |
| 2 | Equity Curve + MC Bands | Recharts Area (fan chart) | BacktestResult + Monte Carlo | Shows uncertainty via 5/25/50/75/95th percentile bands |
| 3 | Multi-Timeframe Matrix | Plotly Heatmap | 5 backtest runs (1m→1d) | Timeframe robustness — real alpha persists across TFs |
| 4 | Regime-Conditional Tearsheet | Recharts StackedBar + Table | BacktestResult + regime labels | Per-regime Sharpe/WinRate/MaxDD breakdown |
| 5 | Trade Scatter | Plotly Scatter | BacktestResult.trades | x=hold_bars, y=pnl, color=regime, size=qty |
| 6 | Cost Waterfall | Plotly Waterfall | IndianTransactionCostModel | 6-component Indian fee decomposition (₹10K accounts: 36%+ drag) |
| 7 | Drawdown Analysis | Recharts Area (negative) | BacktestResult.drawdown_curve | Peak-to-trough with recovery duration |
| 8 | Walk-Forward OOS Table | TanStack Table | WalkForwardResult | IS vs OOS Sharpe, degradation % per window |
| 9 | Universe Scan Heatmap | Plotly Heatmap | 202×28 Sharpe matrix | Which strategy×symbol combos work across Nifty 200 |
| 10 | Top Performers Bubble | Plotly Scatter | Top 50 from universe scan | Sharpe vs WinRate, size=trade count |
| 11 | Deflated Sharpe Ranking | Recharts Bar (dual) | DSR computation | Raw vs deflated Sharpe — exposes overfitting from multiple testing |
| 12 | Monthly Returns Heatmap | D3.js calendar | BacktestResult monthly agg | Seasonal patterns and consistency |

**Statistical Rigor Enhancements** (new backend computations):

| Metric | Formula | Purpose | Threshold |
|--------|---------|---------|-----------|
| Deflated Sharpe Ratio | `DSR = (SR - √(2·ln(N))) / σ(SR)` | Adjusts for # trials tested | DSR > 0 = survives multiple testing |
| Probability of Backtest Overfitting | CSCV: fraction of IS-optimal that fail OOS | Detects optimization noise | PBO < 0.5 = real signal |
| Minimum Backtest Length | `MinBTL = f(SR, skew, kurtosis)` | Is track record long enough? | Actual > MinBTL required |
| Multi-TF Coherence | Rank correlation of returns across TF pairs | Does alpha persist across timeframes? | r > 0.7 = robust |

### 3.11-3.13 (BackOffice, Brokers, Settings)

Standard supervision screens following Perplexity spec patterns with shadcn/ui components. All modifications go through AI Chat.

---

## 4. Decision Audit Trail (The "WHY" System)

Every trading decision carries full context:

```typescript
interface DecisionAudit {
  // What happened
  order_id: string;
  action: "BUY" | "SELL" | "HOLD" | "SKIP";
  symbol: string;
  strategy_id: string;
  timestamp_ms: number;

  // Why it happened
  signal: {
    type: string;
    confidence: number;
    indicator_values: Record<string, number>;  // RSI=28, MACD=0.5, etc.
  };

  // What filters it passed/failed
  filters: {
    regime_check: { passed: boolean; regime: string; affinity: number };
    ml_check: { passed: boolean; score: number; abstained: boolean };
    anomaly_check: { passed: boolean; distance: number; threshold: number };
    drift_check: { passed: boolean; psi: number };
    correlation_check: { passed: boolean; penalty: number };
    stat_validation: { passed: boolean; p_value: number; significant: boolean };
    risk_checks: Array<{ name: string; passed: boolean; reason?: string }>;
  };

  // What sizing was applied
  sizing: {
    base_qty: number;
    ml_penalty: number;
    regime_penalty: number;
    correlation_penalty: number;
    stat_penalty: number;
    final_qty: number;
  };

  // What alternatives were considered
  alternatives: {
    other_signals: Array<{ strategy: string; confidence: number; filtered_reason?: string }>;
  };

  // What impact is expected
  expected_impact: {
    stop_loss: number;
    take_profit: number;
    max_risk_inr: number;
    expected_holding_minutes: number;
  };
}
```

This feeds into the **Decision Feed** widget on Dashboard and the **Decision Audit Trail** on Strategy Detail.

---

## 5. System Intelligence Enhancements

### 5.1 Cold Start Boot Sequence (Observable)

When system boots, the UI shows a boot sequence panel:

```
Boot Sequence — Chetak v4
━━━━━━━━━━━━━━━━━━━━━━━━━
[1/10] ✅ Database connected (35 tables, 4 schemas)
[2/10] ✅ Redis connected (6 DBs verified)
[3/10] ✅ Kafka connected (11 topics, 6 partitions)
[4/10] ✅ Market data loaded (202 symbols, 1.2M candles)
[5/10] ⏳ Indicators warming up... (127/202 symbols)
[6/10] ⏳ ML models loading... (3/7 loaded)
[7/10] ⬜ Strategies deploying...
[8/10] ⬜ Risk checks initializing...
[9/10] ⬜ OMS heartbeat establishing...
[10/10] ⬜ Readiness verification...
```

New endpoint: `GET /system/boot-status` returns structured boot progress.

### 5.2 Pipeline Monitor (What Ran, What Skipped, Why)

Every Celery task reports:

```python
@dataclass
class TaskExecutionRecord:
    task_name: str
    started_at: datetime
    completed_at: datetime | None
    status: Literal["running", "completed", "failed", "skipped"]
    skip_reason: str | None  # "holiday", "insufficient_data", "dependency_failed"
    result_summary: dict  # task-specific summary
    duration_ms: int
    retry_count: int
```

Stored in Redis `pipeline:tasks:{date}` (list), displayed in Pipeline Observatory.

### 5.3 Autonomous Backtesting Reports

When `autopilot_daily` runs at 17:30 IST:

```
Autonomous Backtest Report — 2026-03-23
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Symbols tested: 202/202 (Nifty 200)
Strategies evaluated: 28
Time range: Last 30 days

Top Performers (Sharpe > 1.5):
  fibonacci_retracement × RELIANCE: Sharpe 2.31, +₹847
  liquidity_sweep × HDFCBANK: Sharpe 1.89, +₹423
  ema_crossover × TCS: Sharpe 1.67, +₹312

Promoted: fibonacci_retracement (3 new symbols)
Demoted: stochastic_scalper (Sharpe dropped to 0.2)
Capital reallocated: ₹2,100 shifted from underperformers
Alpha edge detected: +0.34% vs buy-and-hold Nifty
```

### 5.4 Self-Healing Enhancements

| Enhancement | Current State | Proposed |
|-------------|--------------|----------|
| DB reconnect | Exists (exponential backoff) | Add: observable retry counter in UI |
| Redis reconnect | Exists | Add: circuit breaker state in status bar |
| Broker reconnect | Exists (tick staleness watchdog) | Add: reconnect attempt log in decision feed |
| ML model staleness | Champion/challenger exists | Add: auto-retrain trigger when accuracy drops 5%+ |
| Strategy degradation | StatValidator exists (this session) | Add: auto-pause at p>0.1 (currently only halves sizing) |
| Data gap detection | data_quality table exists | Add: auto-backfill on gap detection |
| Indicator warmup | 500-tick warmup exists | Add: warmup progress % in boot sequence |

### 5.5 Smart Autonomous Features

| Feature | Implementation | Impact |
|---------|---------------|--------|
| Auto-scale position sizes | MicroPositionSizer already tracks equity growth → adjust base_qty | Compounds gains |
| Auto strategy rotation | AutoPilot already runs daily → add regime-conditional promotion rules | Adapts to market |
| Self-adjusting risk limits | Track 20-day drawdown history → scale daily_loss_limit proportionally | Prevents ruin |
| Walk-forward re-optimization | Weekly Celery task → re-optimize top 5 strategies' parameters | Stays sharp |
| Smart order timing | Track fill quality by 30-min IST bucket → avoid worst buckets | Reduces slippage |
| Capital efficiency | Track margin utilization → suggest MIS→CNC transitions when profitable | Better returns |

---

## 6. AI Chat Control Plane

### 6.1 Action Tiers

| Tier | Actions | Auth |
|------|---------|------|
| T0 (Read) | "What's my P&L?", "Show regime", "List strategies" | None |
| T1 (Config) | "Change risk limit", "Adjust RSI period", "Enable strategy" | Confirmed |
| T2 (Financial) | "Deploy strategy", "Increase allocation", "Halt trading" | PIN required |

### 6.2 Chat Capabilities

```
Monitoring queries:
  "What's the current drawdown?"
  "Why did we buy RELIANCE at 14:23?"
  "Which strategies are losing today?"
  "Show me the boot sequence status"
  "What Celery tasks ran today?"

Control commands:
  "Deploy fibonacci_retracement on INFY with ₹1,500"
  "Pause all momentum strategies"
  "Set daily loss limit to ₹800"
  "Run backtest of liquidity_sweep on Nifty 50"

Analysis requests:
  "Compare ema_crossover vs macd_momentum last 30 days"
  "What's the correlation between my top 5 positions?"
  "Generate a tearsheet for this week"
```

### 6.3 Backend: SSE Streaming

Existing AI Chat SSE infrastructure in forge. Enhance with tool-calling:

```python
CHAT_TOOLS = {
    "get_portfolio_status": T0,
    "get_strategy_detail": T0,
    "get_decision_audit": T0,
    "explain_trade": T0,
    "deploy_strategy": T2,
    "pause_strategy": T1,
    "set_risk_limit": T1,
    "run_backtest": T1,
    "halt_all_trading": T2,
    "trigger_kill_switch": T2,
}
```

---

## 7. Design System (CSS Tokens)

From Perplexity prototype, validated by UX Pro Max:

```css
:root {
  --bg: #0a0a0f;
  --surface-1: #111118;
  --surface-2: #1a1a24;
  --surface-3: #222233;
  --border: #2a2a38;
  --primary: #6366f1;
  --profit: #00c853;
  --loss: #ff1744;
  --warning: #f59e0b;
  --info: #0ea5e9;
  --text-primary: #e4e4ef;
  --text-secondary: #8888a0;
  --text-muted: #55556a;
  --font-ui: 'Inter', system-ui, sans-serif;
  --font-mono: 'JetBrains Mono', monospace;
  --radius: 8px;
  --sidebar-w: 56px;
  --topbar-h: 42px;
  --statusbar-h: 28px;
}
```

---

## 8. Implementation Phases

### Phase 1: Foundation (Week 1)
- Scaffold Vite + React 19 + TypeScript
- Install all libraries (shadcn/ui, TanStack Query, Zustand, etc.)
- Port design system tokens
- Build Global Shell (sidebar, topbar, status bar)
- Build AI Chat panel (SSE streaming)
- Build Widget Registry + Layout Persistence
- Build Emergency Controls (kill switch, halt)
- Wire WebSocket connection manager

### Phase 2: Core Supervision (Week 2-3)
- Dashboard (8 widgets)
- Strategies Grid (5 widgets)
- Strategy Detail (7 widgets)
- Risk Dashboard (7 widgets)
- Decision Audit Trail component
- Backend: 4 new endpoints (regime-equity, tearsheet, decision-audit, strategy-funnel)

### Phase 3: Intelligence (Week 4-5)
- Analytics / Tearsheet (9 widgets with Plotly)
- ML Pipeline (6 widgets)
- Pipeline Observatory (React Flow DAG)
- Boot Sequence panel
- Backend: 3 new endpoints (qq-plot, yearly-returns, model-comparison)

### Phase 4: Autonomy (Week 6-7)
- Strategy Builder (NL + Visual modes)
- AI Chat tool-calling (T0/T1/T2 actions)
- Simulation Lab
- Backend: 3 new endpoints (chat-command, boot-status, pipeline-status)

### Phase 5: Operations + Polish (Week 8)
- BackOffice Reports
- Brokers page
- Settings page
- Self-healing observable enhancements
- Autonomous backtest reporting
- Test suite (target: 500+ frontend tests)
- Performance optimization
- Accessibility audit (UX Pro Max checklist)

---

## 9. Verification Plan

- Unit tests: Vitest for all components and hooks
- Integration tests: TanStack Query mocking + API contract tests
- Visual regression: Playwright screenshots for all 13 screens
- Accessibility: axe-core + keyboard navigation audit
- Performance: Lighthouse CI budget (LCP < 2s, CLS < 0.1)
- Docker: `docker-verify.sh` updated for visor container
- Smoke test: `smoke-test-api.sh` covers all new endpoints

---

## 10. Files Impacted

### New Files (Frontend)
- `services/frontend/` — entire new service directory
- 13 page components, ~42 widget components
- Widget registry, layout persistence, workspace presets
- API client, WebSocket manager, auth hooks
- Design tokens, Tailwind config

### Modified Files (Backend)
- `services/backend/src/api/v1/endpoints/analytics.py` — 5 new endpoints
- `services/backend/src/api/v1/endpoints/ml_pipeline.py` — 1 new endpoint
- `services/backend/src/api/v1/endpoints/system.py` — 3 new endpoints (new module)
- `services/backend/src/api/v1/endpoints/chat.py` — 1 new endpoint (new module)
- `services/backend/src/api/v1/router.py` — mount new modules
- `infrastructure/docker/docker-compose.yml` — add visor service back
- `scripts/bootstrap.sh` — update for v4

### New Backend Modules (Reduced — some already built by other session)
- `services/backend/src/services/impl/decision_audit_service.py` — signal-level audit trail aggregation
- `services/backend/src/services/impl/pipeline_status_service.py` — Celery task execution tracking
- ~~`boot_status_service.py`~~ — **EXISTS**: `/autonomous/readiness-status`
- ~~`chat_command_service.py`~~ — **EXISTS**: `chat_tools.py` with 12 tools + T0-T3 tiers

### Codebase Cross-Check Log (2026-03-24)

**Verified against 52 commits from parallel architectural overhaul session:**

| Plan Item | Cross-Check Result | Action |
|-----------|-------------------|--------|
| /risk/metrics endpoint | ALREADY BUILT (8ca5873) | Removed from "new endpoints" |
| orders:state WS relay | ALREADY BUILT (0bd677d) | Dashboard uses WS not polling |
| Boot sequence monitoring | ALREADY BUILT (readiness-status) | Renamed in plan |
| Manual orders OMS routing | ALREADY BUILT (c3d9d4a) | AI Chat place_order is safe |
| Startup validation | ALREADY BUILT (8ecd38d) | Boot sequence widget reads this |
| Config centralization | ALREADY BUILT (2c93b21) | Frontend config reads BackendConfig |
| 28/28 DI migration | COMPLETE (4f68fa8) | All endpoints use Depends() |
| 8 autonomous managers | CONFIRMED ACTIVE | All in strategy-engine/src/autonomous/ |
| 12 chat tools T0-T3 | CONFIRMED ACTIVE | In backend/src/core/chat_tools.py |
| DSR computation | CONFIRMED ACTIVE | In worker/src/ml/deflated_sharpe.py |
| Paper-to-live manager | CONFIRMED STUBBED | Gates need implementation |
| Strategy health manager | CONFIRMED ACTIVE | CUSUM/SPRT degradation detection |
| Universe rotation manager | CONFIRMED ACTIVE | Daily Sharpe-based rotation |
| Daily narrative task | CONFIRMED ACTIVE | 17:30 IST, needs UI widget |
| In-app notifier | CONFIRMED ACTIVE | WebSocket notification system |

**Final new-code-needed count: 7 endpoints + 2 backend modules + 13 frontend screens**
