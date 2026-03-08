# Intelligence Center + Auto-Pilot Strategy Rotation

**Date**: 2026-03-08
**Status**: Approved
**Goal**: Self-running strategy rotation with capital-weighted allocation across Nifty 200 universe, plus a unified Intelligence Center UI showing strategy rankings, ML model comparison, and auto-pilot decisions.

---

## Problem

1. **DailyOHLC + 19 strategies wired** but no automated way to decide which strategies to run on which symbols.
2. ML training is automated (16:00 IST daily) but **profitability isn't surfaced** — dashboard shows pipeline health, not money.
3. Auto-backtest exists (17:00 IST) but covers only configured symbols (8-10), not the full opportunity set.
4. Advanced backtest engines (vectorized, portfolio, stress, ML) exist end-to-end but have **no frontend UI**.
5. Strategy enable/disable is manual — no feedback loop from performance to allocation.

## Design

### 1. Nifty 200 Symbol Universe

**Scope**: Expand from 11 instruments to full Nifty 200 (200 equities + 2 indices).

- `scripts/nifty200_symbols.json` — static list of Nifty 200 constituents (symbol, sector, market cap tier)
- `bootstrap.sh` updated to seed all 202 instruments
- Backfill Celery task already exists — schedule daily OHLCV pull for all 202 symbols
- Symbols with < 20 days of data are auto-skipped by the allocator

### 2. StrategyAllocator

**Location**: `services/strategy-engine/src/analytics/strategy_allocator.py`

Pure-function allocator (QCLAW Logic layer — no I/O imports).

**Input**:
```python
@dataclass(frozen=True, slots=True)
class StrategyScore:
    strategy_type: str
    symbol: str
    sharpe_20d: float          # 20-day rolling Sharpe (live)
    sharpe_backtest: float     # 90-day vectorized backtest Sharpe
    pnl_20d: float             # 20-day realized P&L
    win_rate_20d: float        # 20-day win rate
    consecutive_losses: int    # Current losing streak (days)
    correlation_penalty: float # From CorrelationRiskMonitor (0.3-1.0)
    regime_affinity: float     # Strategy's affinity for current regime (0-1.3)
```

**Algorithm**:
1. **Emergency filter** (5-day tier): `consecutive_losses >= 3` → allocation = 0, reason = "emergency_disable"
2. **Minimum Sharpe filter** (20-day tier): `blended_sharpe < 0.3` → allocation = 0
   - `blended_sharpe = 0.6 * sharpe_20d + 0.4 * sharpe_backtest`
3. **Correlation dedup**: Group by sector. If two strategies trade same sector with correlation > 0.7, keep higher Sharpe, halve the other's allocation.
4. **Half-Kelly sizing**: `fraction = 0.5 * (blended_sharpe / max_sharpe)` per surviving strategy
5. **Proportional allocation**: `allocation_i = risk_budget * (fraction_i / sum(fractions))`
6. **Caps**: No single strategy×symbol > 30% of budget. No single strategy type > 50%.

**Output**:
```python
@dataclass(frozen=True, slots=True)
class AllocationDecision:
    strategy_type: str
    symbol: str
    allocation: float          # ₹ amount
    blended_sharpe: float
    active: bool
    reason: str                # "promoted", "demoted", "emergency_disable", "insufficient_data"
```

**Special cases**:
- `pair_trading` — manual-only, never auto-allocated
- `ml_signal` — only allocated if ModelServer has active champion for that symbol
- Indices (NIFTY50, NIFTYBANK) — only eligible for index-appropriate strategies (momentum, supertrend, stochastic)

### 3. AutoPilotTask (Celery Worker)

**Location**: `services/worker/src/tasks/autopilot_tasks.py`

**Schedule**: Daily 17:30 IST (after ML training at 16:00, after auto_backtest at 17:00)

**Flow**:
```
1. Fetch Nifty 200 symbol list
2. For each strategy type (19):
     For each eligible symbol (up to 200):
       Run vectorized backtest (90-day lookback)
       → Store result in Redis: autopilot:backtest:{date}:{strategy}:{symbol}
3. Fetch live PerformanceStore data (20-day rolling) for currently active strategies
4. Merge backtest + live data → list[StrategyScore]
5. Call StrategyAllocator.allocate(scores, risk_budget)
6. For each AllocationDecision:
     If changed from current state:
       Update DB: strategies table (is_active, risk_budget in parameters)
       Publish: config:strategy_updated (Redis hot-reload)
7. Store snapshot: autopilot:snapshot:{date} (Redis, 30d TTL)
8. Store decision log: autopilot:log:{date} (Redis, 30d TTL)
```

**Parallelism**: Fan out backtests via Celery group(), 8 concurrent workers. 3,800 backtests × ~2s each / 8 workers ≈ 16 min.

**Safety**:
- If AutoPilotTask fails, no strategies are changed (atomic: compute all, then apply all)
- If zero strategies pass filters, keep current allocation + log WARNING
- Kill switch overrides everything — if engine halted, auto-pilot skips

### 4. Intelligence Center Frontend

**Location**: `services/frontend/src/pages/intelligence/IntelligenceCenterPage.tsx`

**Layout** (4 sections):

#### 4a. Strategy × Symbol Leaderboard (top)

Table with columns: Rank, Strategy, Symbol, Blended Sharpe, 20d P&L, Win Rate, Regime, Allocation ₹, Status.

- Color coding: green = active, grey = benched (Sharpe < 0.3), red = emergency-disabled
- Sparkline: 20-day mini equity curve per row
- Sortable by any column
- Filter: active only / all / by strategy type / by sector
- Search bar for symbol lookup

#### 4b. Capital Allocation (top-right sidebar)

- Donut chart: allocated per strategy type (grouped)
- Text: "₹X.XL active / ₹Y.YL cash / ₹Z.ZL total budget"
- Regime indicator: current market regime + Hurst exponent

#### 4c. ML Model Comparison (middle)

Table: Symbol, Champion Model, Accuracy %, Prediction Count, P&L Attribution ₹, Challenger (if any).

- Bar chart: model type distribution (how many symbols each model type wins)
- Trend: accuracy over last 20 days (line chart per model type)

#### 4d. Auto-Pilot Decision Log (bottom)

Timeline of decisions:
- `[Mar 8 17:30] Promoted EMA Crossover on TATAMOTORS (Sharpe 1.82→active, ₹60K)`
- `[Mar 8 17:30] Disabled chartink_momentum on INFY (3 losing days)`
- `[Mar 7 17:30] Swapped champion XGBoost→LightGBM for HDFCBANK (accuracy 58→62%)`

Each entry expandable to show full reasoning (scores, thresholds, what changed).

**Manual Override**: Toggle button per strategy×symbol row. Force-enable/disable for 24h, then auto-pilot resumes. Override entries highlighted in decision log.

### 5. Backend API Endpoints

**Location**: `services/backend/src/api/v1/endpoints/intelligence.py`

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/intelligence/leaderboard` | GET | Strategy×symbol rankings + allocations |
| `/intelligence/allocation` | GET | Current capital allocation breakdown |
| `/intelligence/ml-comparison` | GET | Model accuracy + profit attribution per symbol |
| `/intelligence/autopilot-log` | GET | Decision history (paginated, last 30 days) |
| `/intelligence/override` | POST | Manual enable/disable override (24h) |
| `/intelligence/config` | GET/PUT | Auto-pilot settings (risk_budget, min_sharpe, max_single_pct) |

**Data sources**: All read from Redis (autopilot:snapshot, autopilot:log, ml:model:meta, perf:*). No direct DB queries from these endpoints.

### 6. Advanced Backtest UI Tabs

Add to existing Simulation page:

| Tab | Existing API | What it does |
|-----|-------------|--------------|
| Portfolio Backtest | `POST /backtest/portfolio` | Multi-strategy combined equity curve |
| Stress Test | `POST /backtest/stress` | Crisis scenario replay (2020 COVID, 2008, etc.) |
| ML Backtest | `POST /backtest/ml` | Backtest with ML model scoring active |

Each tab: config form (left) + results chart + metrics (right). Same pattern as existing BacktestTab.

### 7. Nifty 200 Data Pipeline

| Step | Component | Schedule |
|------|-----------|----------|
| Symbol list | `scripts/nifty200_symbols.json` (static, update quarterly) | Manual |
| Instrument seed | `bootstrap.sh` step 4 (202 instruments) | First-run |
| OHLCV backfill | `backfill_ohlcv` Celery task (existing) | On-demand + daily 05:00 IST |
| Daily aggregation | Existing OHLCV pipeline (1m→5m→15m→1h→daily) | Continuous |

---

## Files Created/Modified

### New Files (~12)
| File | Lines (est.) |
|------|-------------|
| `services/strategy-engine/src/analytics/strategy_allocator.py` | ~200 |
| `services/worker/src/tasks/autopilot_tasks.py` | ~250 |
| `services/backend/src/api/v1/endpoints/intelligence.py` | ~200 |
| `services/frontend/src/pages/intelligence/IntelligenceCenterPage.tsx` | ~300 |
| `services/frontend/src/pages/intelligence/components/LeaderboardTable.tsx` | ~150 |
| `services/frontend/src/pages/intelligence/components/AllocationChart.tsx` | ~80 |
| `services/frontend/src/pages/intelligence/components/MlComparisonTable.tsx` | ~120 |
| `services/frontend/src/pages/intelligence/components/AutoPilotLog.tsx` | ~100 |
| `services/frontend/src/pages/simulation/components/PortfolioTab.tsx` | ~120 |
| `services/frontend/src/pages/simulation/components/StressTab.tsx` | ~120 |
| `services/frontend/src/pages/simulation/components/MlBacktestTab.tsx` | ~120 |
| `scripts/nifty200_symbols.json` | ~210 |

### Modified Files (~8)
| File | Change |
|------|--------|
| `scripts/bootstrap.sh` | Seed 202 instruments from nifty200_symbols.json |
| `services/worker/src/celery_app.py` | Add autopilot_daily schedule (17:30 IST) |
| `services/worker/src/tasks/__init__.py` | Register autopilot_tasks |
| `services/backend/src/api/v1/router.py` | Add intelligence router |
| `services/frontend/src/App.tsx` or router | Add /intelligence route |
| `services/frontend/src/lib/api.ts` | Add intelligenceApi + advanced backtest methods |
| `services/frontend/src/pages/simulation/SimulationPage.tsx` | Add Portfolio/Stress/ML tabs |
| `CLAUDE.md` | Update test counts, document new endpoints |

### Tests (~15 new test files)
| File | Tests (est.) |
|------|-------------|
| `strategy-engine/tests/test_strategy_allocator.py` | ~20 |
| `worker/tests/test_autopilot_tasks.py` | ~10 |
| `backend/tests/test_intelligence_endpoints.py` | ~12 |
| `frontend/tests/intelligence/` (4 component tests) | ~16 |
| `frontend/tests/simulation/` (3 tab tests) | ~12 |
| **Total new tests** | **~70** |

---

## Safety Rails

| Rail | Mechanism |
|------|-----------|
| Kill switch | Existing — halts everything if daily loss > ₹50K |
| Emergency disable | 3 consecutive losing days → immediate zero allocation (5-day tier) |
| Minimum Sharpe | < 0.3 on 20-day rolling → zero allocation (20-day tier) |
| Max single strategy×symbol | 30% of total budget cap |
| Max single strategy type | 50% of total budget cap |
| Atomic apply | Compute all allocations first, then apply. If computation fails, keep current state. |
| Manual override | One-click force-enable/disable, 24h duration, then auto-pilot resumes |
| pair_trading | Manual-only, never auto-allocated |
| ml_signal | Only auto-allocated if champion model exists for symbol |
| Zero survivors | If no strategy passes filters, keep current allocation + log WARNING |

## Risk Assessment

- **Low risk**: StrategyAllocator is pure math (unit-testable), auto-pilot is a Celery task (isolated), UI is read-only except override
- **Medium risk**: Auto enable/disable changes live trading. Mitigated by atomic apply + kill switch + manual override
- **Data dependency**: Nifty 200 backfill takes days to accumulate. System degrades gracefully (skips symbols with < 20 days data)
