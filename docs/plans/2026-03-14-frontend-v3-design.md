# Chetak Frontend v3.0 — Autonomous Mission Control Dashboard

> **Approved**: 2026-03-14
> **Approach**: Full Spectrum Autonomous Platform (Approach C)
> **Philosophy**: Glass Cockpit — Supervisor, not Operator. All input via AI Chat.

## Design Principles

1. **Glass Cockpit**: Dashboard shows system STATE, not controls. Zero manual trading.
2. **5-Second Rule**: System health comprehensible in <1 second glance.
3. **3-Level Attention Hierarchy**: Glance (P&L + GO/NO-GO) → Assessment (KPIs) → Analysis (drill-down).
4. **Supervisor, not Operator**: Human watches autonomous system; intervenes only via AI Chat.
5. **Scale-Ready**: Same design works ₹10K → ₹10Cr+ (density increases, not layout changes).
6. **Data-Ink Ratio**: Every pixel communicates data. Animations only for state changes.

## Theme — Institutional Navy Dark

```css
--bg-primary:     #0a0e17;    /* Deep navy */
--bg-elevated:    #111827;    /* Card surfaces */
--bg-surface:     #1e293b;    /* Secondary panels */
--bg-hover:       #1e3a5f;    /* Hover state */
--text-primary:   #e8e9eb;    /* Warm white */
--text-secondary: #8e96b0;    /* Labels */
--text-muted:     #4b5563;    /* Timestamps */
--color-positive: #10b981;    /* Emerald green */
--color-negative: #ef4444;    /* Red */
--color-warning:  #f59e0b;    /* Amber */
--color-info:     #3b82f6;    /* Blue accent */
--color-critical: #ff1493;    /* Hot pink alerts */
--border:         #1e293b;
--ring:           #3b82f6;
```

Typography: `JetBrains Mono` for numbers, `Inter` for labels (both already in stack).

## Component Toolkit

### Already In Stack (zero cost)
- shadcn/ui (30+ primitives, incl. `calendar-heatmap.tsx`, `number-ticker.tsx`)
- recharts (line, bar, area, pie, scatter)
- lightweight-charts v5 (candlestick, equity curve)
- motion/framer-motion (animations, springs)
- react-grid-layout (draggable dashboard)

### New Dependencies (3 npm packages)
```bash
npm i @nivo/heatmap @tremor/react react-d3-speedometer
```
- `@nivo/heatmap` (~50KB) — correlation matrix, advanced heatmaps
- `@tremor/react` (~80KB) — KPI cards with sparklines, tracker bars, progress bars
- `react-d3-speedometer` (~25KB) — VaR/OTR gauges (v3.x, React 19 compatible)

### Aceternity UI (copy-paste, 12 components)
```bash
npx aceternity-ui init
npx aceternity-ui add aurora-background spotlight moving-border card-spotlight \
  focus-cards bento-grid floating-dock text-generate-effect animated-tabs \
  terminal infinite-moving-cards stats-sections
```

Selected components (pass 5-second rule):
| Component | Use Case |
|-----------|----------|
| Aurora Background | Dashboard header atmospheric glow |
| Spotlight | Active alerts, risk breaches |
| Moving Border | Kill switch status, critical cards |
| Card Spotlight | Strategy cards hover reveal |
| Focus Cards | Strategy grid (blur non-focused) |
| Bento Grid | Dashboard KPI mosaic layout |
| Floating Dock | Quick zone navigation |
| Text Generate Effect | System status messages |
| Animated Tabs | Page sub-sections |
| Terminal | System logs panel |
| Infinite Moving Cards | Fills ticker scroll |
| Stats with Gradient | KPI hero cards |

## Navigation — 5-Zone Sidebar

### Zone 1: MONITOR (Real-Time Glance)
| Page | Route | Status |
|------|-------|--------|
| Command Center | `/` | RESTRUCTURE |
| Strategy Monitor | `/strategies` | RESTRUCTURE |
| Market Pulse | `/market` | NEW |
| Positions & Orders | `/trading` | RESTRUCTURE |

### Zone 2: PERFORMANCE (Historical Assessment)
| Page | Route | Status |
|------|-------|--------|
| Analytics | `/analytics` | RESTRUCTURE |
| Strategy Detail | `/strategy/:id` | NEW |
| Reports | `/reports` | RESTRUCTURE |
| Trade Journal | `/journal` | KEEP |

### Zone 3: INTELLIGENCE (ML + Autonomous)
| Page | Route | Status |
|------|-------|--------|
| ML Pipeline | `/ml` | RESTRUCTURE |
| Autonomous Hub | `/autonomous` | NEW |
| Intelligence Center | `/intelligence` | KEEP |
| Sentiment | `/sentiment` | NEW |
| Walk-Forward | `/walkforward` | RESTRUCTURE |
| Monte Carlo | `/montecarlo` | RESTRUCTURE |

### Zone 4: SYSTEM (Infrastructure)
| Page | Route | Status |
|------|-------|--------|
| Risk & Compliance | `/risk` | RESTRUCTURE |
| System Health | `/system` | NEW |
| Options Lab | `/options` | RESTRUCTURE |
| Brokers | `/brokers` | RESTRUCTURE |
| Audit Trail | `/audit` | KEEP |

### Zone 5: SIMULATE (Results Only)
| Page | Route | Status |
|------|-------|--------|
| Backtest Results | `/backtest` | RESTRUCTURE |
| Portfolio Backtest | `/backtest/portfolio` | RESTRUCTURE |
| Stress Test | `/backtest/stress` | RESTRUCTURE |
| ML Backtest | `/backtest/ml` | RESTRUCTURE |
| Scanner Results | `/scanner` | RESTRUCTURE |

### Always Visible
| Page | Route | Status |
|------|-------|--------|
| AI Chat | `/chat` | KEEP (only page with input) |
| Login | `/login` | KEEP |

**Total: 26 pages** (18 restructured + 8 new)

## Page Specifications

### Command Center (`/`)
System health in <1 second. Mission control layout.
- **Top banner**: System GO/NO-GO dot + P&L counter + IST clock
- **KPI row**: Portfolio value, drawdown %, active strategies, fill rate, capital deployed (Tremor cards + sparklines)
- **Strategy status grid**: All 23 strategies as badge cards (active/paused/warming/halted)
- **Recent fills feed**: Scrolling fills ticker
- **Market regime**: Current regime + confidence % + sparkline
- **System footer**: Service status dots (scout/forge/brain/rider) + Kafka lag + OTR

API: `GET /dashboard/summary` (5s), `GET /trading/live-pnl` (3s), `GET /risk/kill-switch/status` (3s), `GET /strategies` (15s), `GET /trading/orders?recent=true` (5s), `GET /risk/regime` (10s, NEW)

### Strategy Monitor (`/strategies`)
All 23 strategies at a glance using Aceternity Focus Cards.
- Per-card: name, status badge, P&L, signal count, regime affinity, 7-day sparkline, 30-day Tracker
- Click → `/strategy/:id`

API: `GET /strategies` (15s), `GET /strategies/{id}/metrics` (30s per visible)

### Market Pulse (`/market`) — NEW
Live market data + scanner results.
- Candlestick chart (lightweight-charts), watchlist table, pre-market scanner, bhavcopy delivery %, data quality

API: WebSocket `ticks:*`, `GET /market-data/candles`, `GET /market-data/scanner/premarket` (NEW), `GET /market-data/bhavcopy` (NEW), `GET /autonomous/data-status` (60s)

### Positions & Orders (`/trading`)
Read-only position table + order blotter. Remove order entry panel.
- Position table with P&L contribution waterfall
- Order blotter with status badges
- Execution quality sparklines

API: `GET /trading/positions` (5s), `GET /trading/orders` (5s), `GET /analytics/fill-quality` (30s, NEW)

### Analytics (`/analytics`)
Full quant performance dashboard.
- Equity curve + drawdown underwater overlay
- Monthly returns heatmap (shadcn calendar-heatmap)
- Returns distribution histogram
- Rolling Sharpe/Sortino (30/60/90 day)
- Factor attribution waterfall (Brinson-Fachler)
- P&L by strategy bars + strategy grades table

API: `GET /analytics/by-strategy`, `GET /analytics/monthly`, `GET /analytics/attribution/brinson`, `GET /analytics/rolling-metrics` (NEW), `GET /analytics/returns-histogram` (NEW), `GET /analytics/drawdown` (NEW)

### Strategy Detail (`/strategy/:id`) — NEW
Full tearsheet for single strategy.
- Header with regime affinity radar, equity curve, performance table
- Monthly returns heatmap (filtered), trade list, regime performance breakdown
- ML model status, config params (read-only)

API: `GET /strategies/{id}`, `GET /strategies/{id}/metrics`, `GET /strategies/{id}/versions`, `GET /analytics/by-strategy?strategy_id={id}`, `GET /strategies/{id}/regime-performance` (NEW)

### ML Pipeline (`/ml`)
Remove strategy selector. Show all strategies simultaneously.
- Pipeline status cards, drift bar chart, penalty gauge, confidence waterfall
- ADD: calibration curve, anomaly detector state, Aceternity Terminal for training log

API: `GET /ml/status` (10s), `GET /ml/drift/{id}` (15s), `GET /ml/inference/{id}` (5s), `GET /ml/anomaly-state` (15s, NEW), `GET /ml/calibration` (60s, NEW)

### Autonomous Hub (`/autonomous`) — NEW
Self-learning pipeline overview.
- Training status, battle plan, report card, learning log timeline, model registry, data health

API: `GET /autonomous/training-status`, `GET /autonomous/battle-plan`, `GET /autonomous/report-card`, `GET /autonomous/learning-log`, `GET /autonomous/models`, `GET /autonomous/data-status`

### Sentiment (`/sentiment`) — NEW
FinBERT sentiment scores + news.
- Sentiment timeline (area chart with color bands), per-symbol table, news headlines

API: `GET /analytics/sentiment` (60s, NEW)

### Risk & Compliance (`/risk`)
Remove kill switch toggle. Add gauges.
- Kill switch STATUS (banner, no toggle), VaR gauge (react-d3-speedometer), OTR gauge
- Correlation matrix (@nivo/heatmap), stress test results, concentration panel

API: `GET /risk/kill-switch/status` (3s), `GET /risk/var` (30s), `GET /risk/concentration` (30s), `GET /risk/correlations` (60s), `GET /risk/otr` (15s, NEW)

### System Health (`/system`) — NEW
Infrastructure monitoring.
- Container status grid (14 dots), Celery throughput chart, Kafka lag, DB pool, resource bars

API: `GET /system/health` (15s, NEW)

### Walk-Forward (`/walkforward`)
Remove config form. Auto-display latest daily results.

### Monte Carlo (`/montecarlo`)
Remove input form. Auto-feed from trade_log. Add fan chart.

### Simulation Pages (Backtest/Portfolio/Stress/ML/Scanner)
Results-only display. Run new simulations via AI Chat.

### Options Lab (`/options`)
Display-only Greeks table + payoff diagram. Calculations via AI Chat.

## AI Chat — The Only Input Interface

All 18 mutations removed from direct UI → routed through AI Chat:

| Action | Chat Tier | Example Prompt |
|--------|-----------|----------------|
| Run backtest | T1 (safe) | "Run backtest on RELIANCE with EMA crossover" |
| Run walk-forward | T1 | "Show walk-forward for last month" |
| Run Monte Carlo | T1 | "Monte Carlo 10000 sims on current portfolio" |
| Run scanner | T1 | "Scan for momentum stocks" |
| Run stress test | T1 | "Stress test portfolio with 2008 scenario" |
| Export trades | T1 | "Export March trades as CSV" |
| Enable strategy | T2 (confirm) | "Enable strategy 5" |
| Disable strategy | T2 | "Disable bollinger_breakout" |
| Update params | T2 | "Set fast_period=12 on ema_crossover" |
| Halt strategy | T2 | "Halt pair_trading" |
| Resume strategy | T2 | "Resume pair_trading" |
| Place order | T2 | "Buy 10 RELIANCE at market" |
| Cancel order | T2 | "Cancel order #1234" |
| Close position | T2 | "Close INFY position" |
| Broker credentials | T2 | "Update Fyers access token" |
| Autopilot config | T2 | "Set allocation to 30% momentum" |
| Override allocation | T2 | "Override: disable ml_signal" |
| Kill switch ON | T3 (PIN) | "Kill switch ON" |
| Delete strategy | T3 | "Delete strategy 7" |

## New Backend Endpoints Required (14)

| # | Endpoint | Method | Data Source | Complexity |
|---|----------|--------|------------|------------|
| 1 | `/analytics/drawdown` | GET | `perf:*:daily_returns` Redis | Low |
| 2 | `/analytics/rolling-metrics` | GET | Daily returns → Sharpe/Sortino/Calmar | Low |
| 3 | `/analytics/returns-histogram` | GET | `trade_log` table | Low |
| 4 | `/market-data/bhavcopy` | GET | `market_data.bhavcopy` table | Low |
| 5 | `/market-data/scanner/premarket` | GET | Redis `scanner:premarket:{date}` | Low |
| 6 | `/analytics/sentiment` | GET | `analytics.sentiment_scores` + Redis | Low |
| 7 | `/risk/regime` | GET | Brain regime → Redis → API | Medium |
| 8 | `/risk/otr` | GET | Sentinel OTR → Redis/Prometheus | Medium |
| 9 | `/system/health` | GET | Docker/Celery/Kafka/DB aggregate | Medium |
| 10 | `/ml/anomaly-state` | GET | AnomalyDetector → Redis | Medium |
| 11 | `/ml/calibration` | GET | Scoring data → calibration curve | Medium |
| 12 | `/analytics/fill-quality` | GET | FillQualityScorer rolling window | Medium |
| 13 | `/strategies/{id}/regime-performance` | GET | Regime×strategy win rates → Redis | Medium |
| 14 | `/analytics/correlation-risk` | GET | CorrelationRiskMonitor penalties | Low |

## API Validation Summary

| Category | Count |
|----------|-------|
| Backend endpoints available | 129 |
| Frontend currently calls | ~55 |
| Will wire (existing, no backend work) | ~75 |
| Need new backend endpoints | 14 |
| After v3.0 consumption | ~89 endpoints (69%) |
| Data visibility | 27% → ~75% |

## Real-Time Update Tiers

| Tier | Metrics | Poll Rate | Animation |
|------|---------|-----------|-----------|
| Critical | P&L, system status, kill switch | 1-3s | Number counter + color flash |
| Important | Strategy returns, drawdown, VaR | 5s | Smooth transition |
| Standard | Greeks, correlations, attribution | 15s | Fade update |
| Historical | Monthly returns, Sharpe, heatmaps | 60s | None |
| Static | Backtest results, walk-forward | On load | Skeleton → content |

## Capital Scale Architecture

| Scale | Metrics | Panels | Additions |
|-------|---------|--------|-----------|
| ₹10K (now) | 30-40 | 4-6 | Strategy status, P&L, basic risk |
| ₹1L | 50-60 | 6-8 | + Greeks, correlation matrix |
| ₹10L | 80-100 | 8-10 | + Factor attribution, execution quality |
| ₹1Cr | 100-150 | 10-12 | + Multi-strategy comparison, regime |
| ₹10Cr+ | 150-200+ | 12+ | + Compliance, audit, counterparty risk |

Implementation via react-grid-layout workspace presets. Each scale = more panels visible.

## Implementation Phases

| Phase | Scope | Sessions |
|-------|-------|----------|
| 1 | Theme swap + sidebar restructure + AppShell | 1 |
| 2 | Zone 1: Monitor (4 pages) + 3 new endpoints | 2 |
| 3 | Zone 2: Performance (4 pages) + 3 new endpoints | 2 |
| 4 | Zone 3: Intelligence (6 pages) + 3 new endpoints | 2 |
| 5 | Zone 4+5: System + Simulate (9 pages) + 5 new endpoints | 2 |
| 6 | Polish: Aceternity animations, density, accessibility | 1 |

## Testing Strategy

Target: **~880 tests** (496 existing + ~384 new)

| Layer | Tool | Scope | Count |
|-------|------|-------|-------|
| Component unit | vitest + RTL | New/restructured components | ~200 |
| Store/hook | vitest | API hooks + store updates | ~50 |
| Page integration | vitest + RTL | All 26 pages render + data display | ~100 |
| Theme | vitest | CSS variable application | ~10 |
| Accessibility | vitest + axe-core | WCAG AA on navy theme | ~26 |
| Regression | vitest | Existing 496 tests pass | 496 |

Every page tested for: renders without crash, shows skeleton, displays mock data, polls at correct interval, has zero mutation buttons (except Chat).
