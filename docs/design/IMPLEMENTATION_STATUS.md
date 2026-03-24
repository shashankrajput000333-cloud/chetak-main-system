# Chetak Trading Platform -- Implementation Status

> **Last Updated:** 2026-03-14 | **Version:** QCLAW v3.0 Autonomous Mission Control | **Frontend v3.0 Glass Cockpit Dashboard**

---

## Current State Summary

| Metric | Value |
|--------|-------|
| **Version** | v3.0.0 (QCLAW Autonomous Mission Control) |
| **Service Tests** | ~1,600+ unit (forge ~486, brain ~525, scout 147, arena 106, rider ~280) + 69 integration = ~1,670 |
| **Frontend Tests** | 659 (vitest, 63 files) — 26 pages, 17 enhancements, full Glass Cockpit coverage |
| **Package Tests** | ~560 (10 packages: strategies ~325, config-common 51, analytics-common ~82, infra-common 17, projections 15, events 7, risk-common 34, models ~12, features 12, broker-common 7) |
| **Contract Tests** | 43 (cross-service type boundary + schema verification) |
| **Total Unit Tests** | ~2,890 (services ~1,600 + frontend 659 + packages ~560 + contracts 43) |
| **Docker Containers** | 14 default + 5 monitoring-full (flower, celery-exporter, chronicle, tracker, tracer) |
| **Shared Packages** | 11 |
| **Registered Strategies** | 23 (19 builtin + 4 options: covered_call, bull_call_spread, iron_condor, straddle) |
| **Build Phases** | All complete (Phases 0-12 + Hardening Waves 1-5 + Enhancements E-I + Power E1-E6 + Phase 3+4 + Option C/A + Intelligence Center + Cash Equity + Reconciliation + ML Pipeline Wiring + Gap Features v2.4 + **Frontend v3.0 Glass Cockpit**) |
| **Live Verified** | 2026-03-06 full session (Fyers 103K ticks, 8 signals, 7 paper fills, 15/15 containers) |

### Status Label Convention

| Label | Meaning |
|-------|---------|
| **ACTIVE** | In production, live, processing data |
| **BUILT, NOT LIVE** | Code exists + tests pass, but not enabled in production |
| **WRITE ACTIVE / READ PENDING** | Asymmetric — producer live, consumer disabled (CQRS pattern) |
| **PENDING** | Designed but not yet implemented |
| **DEFERRED** | Intentionally postponed (documented reason) |

---

## QCLAW v2.3 Architecture

| Component | Status | Notes |
|-----------|--------|-------|
| **Event Sourcing (write)** | INTEGRATED | `chetak-events` wired into gateway.py, fill_tracker.py, order_lifecycle.py via durable `publish()` EventPublisher (upgraded from fire-and-forget, P1 fix C-10) |
| **CQRS (read)** | READY | `chetak-projections` package built + 15 tests passing. Scribe container (`chetak-scribe`) fully wired to consume from `trading.events.orders` + `trading.events.positions` with Prometheus metrics on :9101. **Activate via `docker compose -f infrastructure/docker/docker-compose.yml up -d scribe`**. Note: `auto_offset_reset="earliest"` in `consumer.py` means first start will replay ALL historical Kafka events — expect a one-time catch-up burst proportional to topic retention. |
| **SEBI Compliance** | DONE | Algo Registry, Order Tagging, OTR Monitoring |
| **Performance** | DONE | `orjson` + LZ4 + 5ms linger; 31K tps benchmark (3 strategies, 10 symbols) |

### Autonomous Lifecycle Management (2026-03-23)

7-manager institutional-grade framework for self-tuning platform behavior. Independent managers extending `AutonomousStateMachine[S]` in `chetak-config-common`, wired via in-process `LifecycleEventBus` in strategy-engine, with Redis bridge to OMS and DB audit trail.

| Manager | Priority | Status | States | Tests |
|---------|----------|--------|--------|-------|
| **StrategyHealthManager** | P0 | ACTIVE | 5 (ACTIVE/DEGRADED/DISABLED/COOLDOWN/SHADOW_RECOVERY) | CUSUM+SPRT detection, lockout escalation |
| **AdaptiveRiskManager** | P0 | ACTIVE | 4 (RELAXED/NORMAL/CAUTIOUS/DEFENSIVE) | Volatility regime, dynamic multipliers |
| **ModelLifecycleManager** | P1 | ACTIVE | 5 (TRAINING/SHADOW/CHAMPION/DEMOTED/ARCHIVED) | PSI/calibration demotion, Thompson Sampling |
| **KillSwitchRecoveryManager** | P1 | ACTIVE | 6 (IDLE/TRIGGERED/LOCKOUT/VERIFYING/RAMPING/RECOVERED) | Graduated capital ramp (25%→100%), lockout escalation |
| **UniverseRotationManager** | P2 | ACTIVE | 4 (STABLE/EVALUATING/ROTATING/COOLDOWN) | 6-step filter pipeline, graduated removal |
| **PaperToLiveManager** | P2 | STUB | 4 (PAPER/SHADOW_LIVE/GRADUATED/LIVE) | Interface defined, evaluate() is no-op |
| **BrokerResilienceManager** | P3 | STUB | 4 (HEALTHY/DEGRADED/FAILOVER/RECOVERY) | Protocol + stub, BrokerFailoverStrategy Protocol |

**Cross-cutting infrastructure:**
- Core: `AutonomousStateMachine[S]`, `LifecycleEventBus`, `TransitionDef/Guard/Record`, `CUSUMDetector`, `SPRTDetector`, `VolatilityRegimeDetector` (all in `chetak-config-common/autonomous/`)
- Coordinator: Cross-manager events (KillSwitch trigger → AdaptiveRisk DEFENSIVE)
- Redis bridge: `RiskMultiplierPublisher` (brain → Redis DB 5 → forge `DailyLossGuard`)
- API: 8 endpoints at `/api/v1/autonomous/lifecycle/*` (decisions, risk-regime, health-summary, timeline, universe, override, overrides)
- DB: `autonomous_transitions` audit table with 3 indexes
- Tests: ~200 new tests (config-common 117, engine 60+, backend 24)

### Architectural Consistency Overhaul (2026-03-24)

Backend DI migration and feature gap remediation. 18 tasks across 4 phases.

- [x] Enterprise 9-layer architecture + 28/28 DI migration (2026-03-24)
- [x] Manual orders through OMS guard chain (CRITICAL fix)
- [x] /risk/metrics aggregate endpoint
- [x] orders:state WS relay
- [x] Advanced orders WS broadcast
- [x] Startup validation (fail-hard DB/Redis)
- [x] 6 new DI providers in deps.py
- [x] RedisReader.smembers() protocol extension
- [x] TradingService OMS methods (submit_manual_order, close_position, run_reconciliation)
- [x] 6 contract tests enforcing DI compliance

### Universe Management Pipeline (2026-03-24)

- **Status**: IMPLEMENTED
- **Design**: `docs/plans/2026-03-24-universe-pipeline-design.md`
- **Architecture**: 5-layer institutional model (Definition -> Signal -> Trading -> Subscription -> Execution)
- **Key**: AutoPilot assigns guru top-20 to strategies at 17:30. Brain publishes engine:active_symbols at 09:10. Scout resubscribes dynamically.
- **Files**: `universe_ranking_tasks.py` (L1+L2), `autopilot_tasks.py` (L3), `daily_orchestrator.py` (L3->L4 bridge), `processor.py` + `main.py` (L4)
- **Contract tests**: 16 tests in `tests/contract/test_symbol_feedback_contracts.py` (Redis key consistency, benchmark symbols, position guard, capital consistency)
- **Redis keys**: `engine:active_symbols` (DB 2, no TTL), `engine:symbols_updated` (DB 2 pub/sub), `universe:top20:{date}` (DB 3, 24h TTL), `universe:audit:{date}` (DB 3, 30d TTL)

### Kafka Topics

See [CLAUDE.md Kafka Topics Reference](../../CLAUDE.md) for the full 11-topic table. Key topics:

- `order-events` -- OMS internal EventBus (active)
- `trading.events.orders` -- EventPublisher structured events (active write; projection consumer ready — activate scribe)
- `trading.events.positions` -- EventPublisher position events (active write; projection consumer ready — activate scribe)
- `trading.events.dlq` -- Projection consumer dead-letter queue (active)
- `market-data.ticks` -- Feed processor (active)

### Frontend Professional UI Rewrite v2 (2026-02-26)

Complete UI rewrite of the visor frontend — surgical approach keeping data layer (9 Zustand stores, API client, WebSocket, hooks, types) while replacing the entire UI layer with shadcn/ui + professional trading components.

**6 commits across 6 phases** (117+ files changed, ~15,000 lines):

| Phase | Commit | Files | Summary |
|-------|--------|-------|---------|
| 1+2 Foundation + Core | `1828358` | 86 | shadcn/ui init (25 primitives), layout (AppShell, Sidebar, Header), command palette (Ctrl+K), kill switch banner, Dashboard (react-grid-layout), Trading (3-panel terminal), Strategies (card/table toggle), Strategy Detail |
| 3 Advanced Pages | `8cc4055` | 14 | Risk, Analytics, Simulation (3 tabs), Options, Brokers, Orchestrator, Reports, Audit, Monte Carlo, Walk-Forward |
| 4 Cleanup | `a2dd0ee` | 9 | Removed 7 dead compat wrappers + old AppShell layout |
| 5 ML Dashboard | `9b64814` | 4 | `/ml` — Pipeline status cards, drift PSI bar chart, penalty gauge (SVG radial), confidence waterfall, inference table |
| 6 AI Chat | `bdea044` | 4 | `/chat` — Conversational UI with tool-tier safety (T0-T3), order preview cards, provider selector (Claude/GPT-4o), demo mode |
| Polish | (current) | 3 | Page transition animations (motion), nginx SSE proxy for chat |

**New tech stack additions**: shadcn/ui (Radix UI + Tailwind), sonner (toasts), cmdk (command palette), lightweight-charts v5 (candlestick), react-grid-layout (draggable dashboard), recharts (analytics), motion (animations), @tanstack/react-virtual (virtualization)

**Pages**: 18 total (was 14 — added ML Dashboard + AI Chat + Strategy Detail + Trade Journal)

**Key features**:
- Collapsible sidebar with 6 nav groups + localStorage persistence
- Command palette (Ctrl+K) for global navigation and search
- Kill switch banner with motion animation (always visible when active)
- Page transition animations via motion/react
- Indian market formatting (₹ en-IN, IST timezone) via formatters.ts
- Dark-only trading theme with CSS custom properties
- nginx SSE proxy block for AI chat streaming

**Backend endpoints — all built and wired:**
- `GET/POST /api/v1/ml/status`, `/ml/drift/{id}`, `/ml/inference/{id}` — ML Dashboard (3 endpoints)
- `POST /api/v1/chat/message`, `/chat/confirm/{id}`, `/chat/reject/{id}` — AI Chat SSE (multi-provider Claude/GPT)
- Telegram bot (`messenger`) wired to forge AI chat API

### Documentation Pattern Analysis & Hardening (2026-03-08)

Analyzed 392 documentation files across the codebase, identified 9 recurring patterns, and implemented 5 actionable recommendations addressing type-boundary bugs invisible to unit tests, documentation drift, and accumulated deferred work.

| Recommendation | Deliverable | Status |
|---------------|-------------|--------|
| Contract tests at type boundaries | `tests/contract/` — 4 test files, 43 tests | DONE |
| Doc auto-sync from code | `scripts/sync-doc-values.sh` + 3 helpers | DONE |
| Deferred-work resurfacing | `scripts/deferred-backlog.sh` | DONE |
| Archive 194 AI-generated docs | `scripts/archive-deprecation.sh` — all 194 files updated | DONE |
| CI integration | `ci-local.sh` Stage 2.5 contract tests | DONE |

**Contract tests cover**: OrderRequest/Ack/Fill schema invariants, Decimal/float type boundary documentation, Kafka event roundtrips and topic routing, Redis channel name consistency (grep-based source verification), common misspelling detection.

**New scripts**: `sync-doc-values.sh`, `deferred-backlog.sh`, `archive-deprecation.sh`, `helpers/collect_test_counts.py`, `helpers/parse_docker_compose.py`, `helpers/update_claude_tables.py`

### Gap Features v2.4 — NLP/Sentiment, Attribution, Options, Portfolio Optimization (2026-03-13)

13 tasks across 4 phases. 7 feature groups implemented with ~200 new tests.

| Feature Group | Key Files | Tests | Status |
|--------------|-----------|-------|--------|
| Flower + celery-exporter | `docker-compose.yml`, `prometheus.yml` | 0 (infra) | BUILT, NOT LIVE (monitoring-full profile) |
| Bhavcopy download | `tasks/bhavcopy_tasks.py` | ~5 | BUILT, NOT LIVE |
| Pre-market scanner | `tasks/scanner_tasks.py` | ~5 | BUILT, NOT LIVE |
| VaR monitor (5m) | `tasks/risk_tasks.py` | ~6 | BUILT, NOT LIVE |
| tsfresh features | `ml/feature_engineering.py`, `ml/tsfresh_features.py` | ~8 | BUILT, NOT LIVE |
| Factor attribution | `analytics/performance_attribution.py`, `tasks/attribution_tasks.py` | ~8 | BUILT, NOT LIVE |
| Portfolio optimization | `chetak_analytics_common/portfolio_optimizer.py` | ~9 | BUILT, NOT LIVE |
| FinBERT sentiment | `ml/sentiment_scorer.py`, `ml/news_collector.py`, `tasks/sentiment_tasks.py` | ~26 | BUILT, NOT LIVE |
| QuantLib pricer | `chetak_analytics_common/options/quantlib_pricer.py` | ~16 | BUILT, NOT LIVE |
| 4 options strategies | `chetak_strategies/options/` (4 modules) | ~55 | BUILT, NOT LIVE |

**New DB tables**: `analytics.factor_attribution`, `analytics.sentiment_scores`
**New Beat tasks**: `download-bhavcopy-daily` (19:00), `factor-attribution-daily` (16:15), `var-monitor-5m` (every 5m), `run-scanner-premarket` (08:30), `score-news-sentiment` (every 30m 9-16)
**New Redis keys**: `sentiment:{symbol}` (DB 3, 2h TTL), `sentiment:summary:{date}` (DB 3), `attribution:{date}` (DB 3, 24h TTL), `scanner:premarket:{date}` (DB 3), `bhavcopy:{date}` (DB 3), `risk:var_breach` (DB 5)
**New packages**: jugaad-data, tsfresh, pyportfolioopt, transformers, newspaper4k, feedparser, QuantLib-Python (all lazy-imported)
**Strategies**: 19 → 23 (+ covered_call, bull_call_spread, iron_condor, straddle)

### End-to-End ML Pipeline Wiring + Market Data Management (2026-03-10)

- **exchange_calendars XNSE** (rider): `nse_holidays.py` — dynamic holiday calendar replacing hardcoded list
- **Yahoo fetcher hardening** (rider): OHLCV validation, retry with jitter, batch size reduction
- **Gap-aware download** (rider): DB-queried latest dates, circuit breaker, audit logging
- **Data health check** (rider): `data/health_check.py` startup diagnostic wired in `worker_ready`
- **ohlcv_30m + CHECK constraints** (vault): New hypertable + data integrity constraints on all OHLCV tables
- **Shadow predictions + challenger promotion** (brain): `model_server.py` 20-day/100-prediction auto-promotion
- **Drift reference seeding** (rider): `training_pipeline.py` saves baseline stats to Redis
- **GET /data-status** (forge): Data pipeline health endpoint
- 21 new tests (worker 216->237, forge 443->446)

### Documentation Cleanup (2026-03-09)

Consolidated 350+ documentation files down to ~33 active files. Stale/duplicate docs archived to `docs/archive/`. Living docs (TECHNICAL_SPEC, DATA_FLOWS, IMPLEMENTATION_STATUS, CLAUDE.md) updated to reflect all recent features.

### Intra-Day Reconciliation + QuoteValidator (2026-03-09)

- **QuoteValidator** (scout): Background task polling broker `get_quote()` every 30s for position symbols, injecting correction ticks via dispatcher. 6 new tests.
- **Reconciliation Task** (rider): `worker.reconcile_intraday` Celery Beat task every 5 min. Tiered: Tier 1 (open positions) every cycle, Tier 2 (strategy symbols) every 3rd cycle. Full broker OHLCV overwrite, logs to `market_data.data_quality`, publishes to `recon:corrections`. 11 new tests.

### Intelligence Center + AutoPilot (2026-03-08)

8 tasks, 7 commits, +62 tests. `StrategyAllocator` (half-Kelly + correlation penalty, pure Q-Logic), `AutoPilotTask` (17:30 IST daily Celery Beat), Intelligence Center API (6 endpoints in `intelligence.py`), Frontend Intelligence Center page (leaderboard + allocation donut + ML comparison + autopilot log), 3 advanced backtest tabs. Redis DB 3 for autopilot snapshots/logs (30-day TTL).

### DailyOHLC Wiring + 19 Strategy Bootstrap (2026-03-08)

`DailyOHLCProvider` instantiated in `engine.py`, injected per-tick via `tick_evaluation.py`, loaded in `_pre_market()` + `main.py` startup, reset in `_overnight()`. Bootstrap updated to 19 strategies (17 active + 2 inactive).

### Cash Equity Strategies (2026-03-06)

8 new cash equity strategies: `opening_range_breakout`, `volume_breakout`, `gap_and_go`, `pivot_bounce`, `mtf_confluence`, `obv_divergence`, `chartink_momentum`, `pair_trading`. All follow `@register_strategy` + `regime_affinity` + `adjust_for_regime()` pattern. 19 total strategies (11 original + 8 new). +71 tests.

### First Live Docker Session — Full Stack Verification (2026-03-06)

Full market session (09:15-15:30 IST) with real Fyers feed. 15/15 containers healthy, 103K+ ticks, 11 strategies active on 10 Nifty 50 symbols. Discovered 7 runtime bugs invisible to unit tests.

| Bug | Service | Impact | Fix |
|-----|---------|--------|-----|
| Kelly cold-start deadlock | brain | Signals silently dropped (qty=0 forever) | 0.25 floor in `_kelly_scale()` |
| Paper fill float×Decimal | brain | Every signal crashed at fill simulation | `Decimal(str(float(price)))` |
| Exit manager Decimal×float | brain | Every tick crashed after positions opened | `float(entry)` conversion |
| Trailing stop Decimal×float | brain | Would crash on stop initialization | `float(entry)` conversion |
| BANKNIFTY→NIFTYBANK | scripts | Strategy auto-halted (no ticks for symbol) | 8 occurrences across 3 files |
| Worker task DB columns | rider | EOD settlement SQL would fail | Schema-aligned column names |
| OTR calculator columns | sentinel | Compliance queries would fail | Schema-aligned column names |

**Key insight**: All 7 bugs are invisible to `pytest` — unit tests mock DB columns, Redis, and the tick→position pipeline. Only full Docker stack testing surfaces schema mismatches and Decimal/float type boundary errors.

See `docs/progress/2026-03-06-01.md` for full session report.

### Option C/A: Dormant Feature Activation + Production Readiness (2026-03-04)

Activated 6 dormant features and wired 3 cross-service feedback loops. All tasks independent (no cascading dependencies).

| Task | Service | What | Tests |
|------|---------|------|-------|
| CQRS Scribe docs | all | Updated "BUILT, NOT LIVE" → "READY" across 9 doc files | 0 |
| InstrumentSyncer Celery task | rider | `sync_instruments` task + beat schedule at 08:30 IST on `data` queue | 4 |
| Metadata cache refresh | scout | `_listen_instrument_updates()` pub/sub listener on `instruments:updated` (Redis DB 3) | 5 |
| Smart forge proxies | forge | 6 new API routes with Pydantic models, auth, rate limiting, arena forwarding | 8 |
| MWCB opening price | brain | `_market_open()` reads NIFTY LTP from Redis + first-tick fallback in tick loop | 8 |
| Regime multiplier feedback | scout | `set_regime_multiplier()` public API + `_poll_regime_state()` 30s poller (Redis DB 2) | 4 |

**New files**: `instrument_tasks.py` + 5 test files
**Modified files**: `processor.py`, `celery_app.py`, `backtest.py`, `daily_orchestrator.py`, `tick_evaluation.py`, `tasks/__init__.py`
**New API routes**: `/run-vectorized`, `/portfolio`, `/stress`, `/ml`, `/parity/compute`, `/parity/{strategy_id}`
**Activated features**: CQRS scribe (docs), InstrumentSyncer (beat task)
**Wiring fixes**: MWCB opening price, regime multiplier feedback, metadata cache refresh

### Phase 3+4: Regime Intelligence + Advanced Backtest + Indian Market (2026-03-03)

39 files, +5,862 lines, 109 new tests (committed at `9f47c04`).

**Phase 3 — Regime Intelligence:**
- HMM regime detector (`chetak_strategies/regime/hmm_regime.py`) — Hidden Markov Model with 3 states
- Hurst exponent (`chetak_strategies/regime/hurst.py`) — mean-reversion vs trending classification
- Sector rotation (`chetak_strategies/regime/sector_rotation.py`) — relative strength rotation
- Regime-aware backtest integration — strategy sizing adapts to detected regime

**Phase 4 — Advanced Backtest + Indian Market:**
- Vectorized backtest engine (`simulation/backtesting/vectorized_engine.py`) — NumPy-based fast replay
- Portfolio backtest (`simulation/backtesting/portfolio_engine.py`) — multi-strategy with equal-weight/risk-parity allocation
- Stress testing (`simulation/backtesting/stress_test.py`) — historical scenarios (COVID crash, demonetization, budget shock)
- ML-backtest integration (`simulation/backtesting/ml_backtest.py`) — train/test split with model inference
- MWCB monitor (`strategy-engine/src/services/mwcb_monitor.py`) — Market-Wide Circuit Breaker (10%/15%/20% bands)
- Parity tracker (`simulation/backtesting/parity_tracker.py`) — paper vs live performance comparison
- RegimeStatePublisher (`strategy-engine/src/services/regime_publisher.py`) — publishes `regime:state:*` to Redis DB 2

### Final Hardening (2026-03-01)

Code-level fixes across 3 services for production gaps discovered during M3 readiness review:

| Task | Service | What | Tests |
|------|---------|------|-------|
| Fill P&L fee passthrough | brain | `fill_processing.py` passes `fees=fill.fees` to `realized_pnl()` — PnL now net, not gross | 2 |
| ML outcome tracking | brain | `MLSignalStrategy.on_tick()` evaluates previous predictions via `record_outcome()` (deferred 1-tick) | 5 |
| Worker Docker healthchecks | rider/guru | Explicit compose healthchecks (30s interval, 10s timeout, 3 retries) | 0 |
| Kafka startup timing | forge | `_kafka_connect()` extracted with 5 retries, exponential backoff, `initial_delay` param | 2 |

### Margin Simulator Real Data + ProductType (2026-03-01)

Replace hardcoded margin limits with real broker fund data via FundsCache, extend margin checking to equity orders with segment+product-type-aware rates, wire `ProductType` through the full order pipeline. SOLID: SRP (`margin_rates.py`), DIP (FundsCache injection), OCP (rate overrides).

| Task | Service | What | Tests |
|------|---------|------|-------|
| Add `product_type` to OrderRequest | chetak-models | `ProductType` field (MIS/CNC/NRML) with MIS default on frozen dataclass | 0 (serialization test updated) |
| Create `margin_rates.py` | forge | Pure-function rate lookup: `detect_segment()` (regex), `get_margin_rate()` (dict), `MarginRate` dataclass | 13 |
| Rewrite MarginSimulator | forge | FundsCache injection, dynamic `max_margin`, segment-aware rates, equity coverage, zero equity Greeks | 13 |
| Gateway + pipeline wiring | forge + brain | FundsCache→MarginSimulator, guard extended to all orders, engine publisher sends `product_type`, both subscribers extract it | 0 (existing tests cover) |
| Broker adapters | forge | All 4 adapters read `req.product_type.value` instead of hardcoding MIS | 0 (existing tests cover) |
| Doc updates | forge | Backend CLAUDE.md updated with MarginRates, FundsCache, ProductType notes | 0 |

**New files**: `oms/risk/margin_rates.py`, `tests/test_margin_rates.py`, `tests/test_margin_simulator.py`
**Modified files**: `order.py`, `margin_simulator.py`, `gateway.py`, `order_publisher.py`, `redis_order_subscriber.py`, `stream_order_subscriber.py`, 4 broker adapters, `services/backend/CLAUDE.md`
**Margin rate table**: EQ+CNC=100%, EQ+MIS=20%, EQ+NRML=100%, FO+MIS=10%, FO+NRML=15%, OPT+MIS=15%, OPT+NRML=15%

### M3 Live Trading Hardening (2026-02-28)

Defense-in-depth hardening across 3 services for first real Fyers order. 5 tasks, 16 new tests, 13 files changed.

| Task | Service | What | Tests |
|------|---------|------|-------|
| FundsCache periodic update | forge | `_periodic_funds_fetch()` calls `adapter.get_funds()` every 15 min, falls through brokers | 3 |
| Engine daily P&L publisher | brain | `_publish_daily_pnl()` writes `engine:daily_pnl` to Redis DB 2 (5s throttle, 30s TTL) | 3 |
| OMS DailyLossGuard | forge | Reads `engine:daily_pnl`, fail-open on missing/error, fail-closed on confirmed loss > limit | 6 |
| Proactive token refresh | scout | `IdentityService.start()` in processor, async refreshers registered per broker | 2 |
| Per-strategy halt/resume | forge | `POST /risk/strategies/{id}/halt\|resume` publishes to `killswitch:strategy` Redis channel | 2 |

**New Redis key**: `engine:daily_pnl` (DB 2, 30s TTL) — brain writes, forge reads
**New Redis channel**: `killswitch:strategy` — forge publishes halt/resume, brain listens via `KillSwitchSync.start_strategy_listener()`
**Guard chain**: Now 11 steps (added `daily_loss_guard` after `broker_rate_limit`)

### OHLCV Pipeline Hardening (2026-02-28)

8 hardening tasks (C-1..C-3, H-1..H-4, M-1..M-5, L-1..L-3) for production-grade OHLCV aggregation:

- **Manual Kafka commit + retry + DLQ** — at-least-once delivery for tick consumers
- **Tick dedup** — prevents duplicate OHLCV entries from Kafka rebalance replays
- **Open-price upsert fix** — first-tick-of-candle correctly sets open price
- **Shared DB pool** — single asyncpg pool across aggregation tasks
- **Market-hours guard** — filters pre-market/post-market ticks from OHLCV
- **Holiday gap filter** — skips aggregation on NSE holidays
- **Symbol normalization** — strips `-EQ`/`-INDEX` suffixes before insert
- **Prometheus metrics** — candle counts, errors, lag per timeframe
- **`data_quality` table** — tracks gaps, duplicates, reconciliation results
- **Candle reconciliation** — detects missing candles and backfills from ticks
- **Backfill date floor** — prevents backfill before instrument listing date

### Nifty 50 Data Collection (2026-02-28)

8 tasks for historical data infrastructure and expanded strategy coverage:

- **NSE holidays 2026** — holiday calendar for market-hours filtering
- **Nifty 50 symbol list** — canonical list for batch operations
- **Batch backfill Celery task** — parallelized historical OHLCV fetch
- **Backfill API endpoint** — `POST /api/v1/market-data/backfill` for operator-triggered backfills
- **20 new strategies** — RSI/BB/ATR/OBV/CCI/momentum/volatility/gap/pattern variants (total: 11 registered via `@register_strategy`)

### Local CI Pipeline + Agent Productivity (2026-02-26)

Replaced GitHub Actions as primary gate with a local pre-push pipeline:

- **`scripts/ci-local.sh`**: 8-stage pipeline (lint, QCLAW audit, 5 services, 10 packages, frontend) — runs ~1,440 tests in ~75s
- **`.githooks/pre-push`**: Runs `ci-local.sh` before every `git push` (setup: `git config core.hooksPath .githooks`)
- **Makefile overhaul**: Fixed stale test counts, added 4 missing packages to `test-packages`, new `test-all`/`test-frontend`/`ci` targets
- **GitHub CI `|| true` bug fixed**: `test-packages` job silently swallowed failures — now properly fails on any broken package
- **Cleanup**: Fixed corrupt UTF-16 `.gitignore` entry, deleted empty `nul` file, removed 6 stale `gh run watch` permission entries
- **Lint fixes**: Removed unused imports in `chat.py` and `ml.py` (caught by pipeline)

### M2 Paper Trading Readiness (2026-02-24)

All blocking issues for a single paper trading day resolved:
- **OHLCV higher-timeframe tables**: `ohlcv_5m`, `ohlcv_15m`, `ohlcv_1h`, `ohlcv_daily` added to init.sql with hypertable partitioning + compression
- **OHLCV aggregation fixed**: Worker task now targets correct table per timeframe (was hardcoded to `ohlcv_1m`)
- **Celery beat**: 15m, 1h, daily aggregation schedules added
- **Grafana Paper Trading dashboard**: 20 panels — system health, tick pipeline, orders/fills, P&L/risk, strategy status, drops/errors
- **Prometheus alerts**: 8 trading-specific rules — tick queue, fill processing, strategy paused, broker disconnect, no ticks, publish failures, drop rate, gRPC backpressure
- **Verified safe**: Strategy warmup handles empty data gracefully; PerformanceStore save/restore cycle fully wired; Telegram bot already has `/pnl`, `/positions`, `/kill`, `/status`

### Forensic Flow Audit — P0+P1+P2 Fixes (2026-02-24)

41-issue forensic audit across 4 service boundaries. 22 issues fixed in 3 commits:
- **P0 (5 fixes)**: State machine, penalty sizing, margin fail-closed, submit lock, fill supervisor
- **P1 (8 fixes)**: Ack queue, fill guards, idempotency, kill switch sync, EventPublisher durability, kill switch cancel, heartbeat
- **P2 (9 fixes)**: Timeouts (Redis 5s, Kafka 10s), circuit breaker metrics, position recovery PnL warning, transactional pipelines, DLQ offset fix, EOD published-vs-filled, shutdown safety, cancel ack channel

**Remaining P2** (deferred architecture items):
- C-02: Kafka secondary overflow buffer — ACCEPT for M3 (volume <100 ticks/s)
- C-08: Redis Streams transport — FIXED (opt-in via `ENGINE_ORDER_TRANSPORT=stream`, commit 2a4df60)
- H-01: gRPC backpressure queued model — ACCEPT for M3 (per-subscriber drop at low volume)
- H-07: Kafka-first write — ACCEPT (dual audit path via order_lifecycle covers gap)

**Forensic Audit: CLOSED (2026-03-01)** — 22 fixed, 19 accepted with documented risk rationale, 0 blocking. See `FORENSIC_AUDIT_2026-02-24.md` Resolution Status section.

### End-to-End Deep Review (2026-02-22)

- **10 CRITICAL + 8 HIGH wiring bugs fixed** across 19 files via 5-agent parallel deep review
- OMS: AlgoRegistryValidator wired, broker fill state sync, cancel order state capture, reconciliation fix
- Engine: KillSwitchSync wired (OMS→Engine kill switch), partial fill PnL, signal_service field name, grpc_tick_consumer stream_active
- Worker: historical_writer key mismatch, asyncpg DSN dialect stripping
- Strategies: 8/8 now use shared indicator cache (was 4/8), RSI switched to Wilder's smoothing
- Risk: daily_count moved to gateway (avoids inflating on downstream rejections), derivative detection fixed
- **All 594 tests passing** (202 backend + 300 strategy-engine + 92 strategies)

### M1 Docker Startup (2026-02-23)

- **All 15 containers healthy** — full stack boots end-to-end with seed data
- **7 fixes during Docker debug**: pandas/numpy version conflict (worker + simulation), lucide-react/React 19 incompatibility, .env.example missing 6 Fyers vars, Prometheus multiproc dir creation order in Celery worker, Dockerfile pre-creation of prometheus dir, UserRecord column mapping (`id` vs `user_id`, `is_admin` vs `role`, `pin_hash` vs `trading_pin_hash`)
- **Bootstrap verified**: 8 strategies (7 active), 8 instruments, 8 Redis symbol mappings, admin user with password
- **Smoke tests passed**: forge API (login + strategies), scout/brain metrics, visor frontend, Prometheus, Grafana

### Feed Processor Adapter Fixes & Dynamic Subscription Wiring (2026-02-23)

- **All 4 broker adapters fixed**: Field mappings verified against SDK source — Zerodha (`volume_traded`→`volume`), Upstox (`instrument_token`→`instrument_key`), Shoonya (`ft`→`0` for sequence). Fyers was already fixed.
- **Dynamic subscription fully wired**: gRPC Subscribe/Unsubscribe RPCs → TickServicer → BrokerConnectionManager → Adapter → Broker SDK. Previously, `TickServicer._broker_mgr` was `None` (never injected).
- **Unsubscribe path added end-to-end**: `base.py` default + all 4 adapters + `connection_manager.py` routing with symbol-to-broker tracking cleanup.
- **Order update forwarding wired**: `connection_manager.inject_redis()` propagates Redis client to adapters for Zerodha/Shoonya WebSocket order update publishing to `orders:updates` channel.
- **Live verified**: Fyers dynamic subscribe/unsubscribe via gRPC with WIPRO ticks, 42/42 unit tests passing.

### M1 API Endpoint Hardening (2026-02-23)

- **27/27 GET endpoints passing** — comprehensive test of all registered API paths
- **9 missing DB tables added to init.sql**: Alembic migrations 002 + 003 defined tables (trade_log, margin_snapshot, backtest_results, walk_forward_results, paper_trading_sessions, monte_carlo_results, risk_snapshots, performance_reports, options_chain_cache) that were never synced into Docker's init.sql. DB now has 25 tables (was 16).
- **`Database.instance()` bug fixed**: `market_data.py` used nonexistent `Database.instance()` method (4 occurrences) — replaced with DI pool pattern via `Request` parameter matching `api/deps.py` convention
- **Endpoint groups verified**: auth (4), trading (3), risk (4), analytics (3), reports (4), market-data (3), backtest/walk-forward (2), journal/audit (2), orchestrator/debug (2)

#### Why Docker Testing Caught What Unit Tests Missed

All 12 issues found across M1 Docker sessions (7 build/boot + 5 API endpoint) share a common theme: **unit tests mock infrastructure boundaries, so integration failures are invisible**.

| Bug Class | Count | Why Invisible to pytest |
|-----------|-------|------------------------|
| Missing DB tables | 9 | Tests mock asyncpg pool — never touch real schema |
| Dead code paths (never-called endpoints) | 4 | No smoke tests for scaffolded endpoints; Python doesn't flag missing methods at import |
| Dual schema paths (init.sql vs Alembic) | 1 | Integration tests use Alembic; Docker uses init.sql — no process to sync |
| Cross-package version conflicts | 2 | Local venv has pre-resolved versions; clean Docker pip resolves from scratch |
| Process ordering (import before dir exists) | 1 | Dev environment has dir pre-created; fresh container does not |
| Schema/code column name drift | 1 | Tests mock rows with expected names, never hit real DB columns |
| Protobuf gencode/runtime mismatch | 1 | Dev has single protobuf version; Docker has different version |
| Python `{}` = dict not set | 1 | Type annotation looks correct; only crashes on `.update()` at runtime |

**Process improvements**: (1) New Alembic migrations must update init.sql (PR checklist). (2) All endpoints need at least one smoke test. (3) CI should run `docker compose up` + curl all endpoints after build.

### Broker SDK Feature Integration (2026-02-23)

Complete broker SDK feature integration across all 4 brokers (Fyers, Zerodha, Upstox, Shoonya) in both services (~16 files, +1149 lines).

**Backend OMS (forge) — 6 new optional ABC methods on `BrokerExecutionBase`:**

| Method | Fyers | Zerodha | Upstox | Shoonya |
|--------|-------|---------|--------|---------|
| `modify_order()` | PUT /orders | PUT /orders/regular/{id} | PUT /order/modify | POST /ModifyOrder |
| `get_holdings()` | GET /holdings | GET /portfolio/holdings | GET /portfolio/long-term-holdings | POST /Holdings |
| `get_funds()` → `BrokerFunds` | GET /funds | GET /user/margins | GET /user/fund-margin | POST /Limits |
| `get_order_book()` | GET /orders | GET /orders | GET /order/retrieve-all | POST /OrderBook |
| `position_convert()` | PUT /positions | PUT /portfolio/positions | PUT /portfolio/positions-convert | POST /ProductConversion |
| `get_option_chain()` | GET /data/options | `[]` (N/A) | GET /option/chain | `[]` (N/A) |

- New `BrokerFunds` dataclass: `available_cash`, `used_margin`, `total_balance`, `broker_data`
- All methods follow optional-with-`NotImplementedError` pattern (graceful degradation)

**Feed Processor (scout) — REST APIs + reconnection fix + litemode:**

| Feature | Fyers | Zerodha | Upstox | Shoonya |
|---------|-------|---------|--------|---------|
| `get_quote()` | `FyersModel.quotes()` | `kite.quote()` | `/market-quote/quotes` | NotImplementedError |
| `get_historical()` | `FyersModel.history()` | `kite.historical_data()` | `/historical-candle/` | `get_time_price_series()` |
| Instrument sync | N/A (uses symbols) | Existing `_fetch_instruments()` | `_fetch_instruments()` (CSV) | N/A |
| REST client | `_fyers_model` (FyersModel) | `_kite` (existing) | `_rest_client` (httpx) | N/A |

- **Shoonya reconnection fix**: Daemon thread (`_run_ws`) with exponential backoff retry loop + TOTP re-login + re-subscribe on disconnect
- **Fyers litemode**: `FYERS_LITEMODE` env var → `FyersCredentials.litemode` → `FyersDataSocket(litemode=...)` — LTP-only mode (~50% less bandwidth)
- **Deferred**: Part C system wiring (funds→MarginSimulator, funds→RiskContext) — planned for next session

### Cross-Service Order Flow Wiring (2026-02-23)

8 critical fixes across 6 files completing the OMS↔Engine communication pathway for M2 paper trading:

| Priority | Fix | File | Impact |
|----------|-----|------|--------|
| P0-1 | OMS heartbeat writer (3s/8s TTL on Redis DB 5) | `main.py` | Without this, engine blocks ALL orders after 8s |
| P0-2 | Gateway pubsub fix (`redis_manager.pubsub()` → `(await redis_manager.get(5)).pubsub()`) | `gateway.py` | Enables Tier 1/2 broker order status updates |
| P1-1 | RedisOrderSubscriber wiring + orders:ack publish | `main.py` | Completes engine→OMS→engine order feedback loop |
| P1-2 | Config hot-reload publish to `config:strategy_updated` (Redis DB 2) | `strategies.py` | Enables live strategy param updates without restart |
| P1-3 | Fill price `float(Decimal)` → `str(Decimal)` for Redis/Kafka boundary | `fill_tracker.py` | Preserves SEBI audit trail paisa precision |
| P2 | OrderLifecycle Redis wiring (`_redis=None` → `_redis=oms_redis`) | `main.py` | Enables `orders:state` channel publishing |
| P2 | orders:cancel listener in gateway | `gateway.py` | Enables EOD squareoff cancel flow from engine |
| P2 | `historical_pnl` + `order_state_log` DDL in init.sql | `init.sql` | Unblocks CQRS scribe projection consumer |

- **All 202 backend tests passing** (unchanged count)
- **2 commits**: `e44a7bd` (P0+P1, 4 files) + `8a1e1dc` (P1-1+P2, 3 files)

### System Health Audit — 9 Issues Fixed (2026-02-23)

Docker API probe revealed 9 issues; 6 fixed, 3 deferred:

| Issue | Severity | Fix | Status |
|-------|----------|-----|--------|
| ISS-1/2: Strategy API phantom data (postgres.py reading nonexistent columns) | CRITICAL | Rewrote `_to_record()`, `insert()`, `update()`, `list_strategies()` to use `parameters` JSONB + `is_active` | FIXED |
| ISS-3: Broker `connected=true` without tokens | HIGH | Cross-reference `broker_tokens` in `list_brokers()` endpoint | FIXED |
| ISS-4: OTLP log spam (hardcoded tracer endpoints) | MEDIUM | Removed `*_OTLP_ENDPOINT` from docker-compose default | FIXED |
| ISS-5: DB pool size=1 | MEDIUM | Expected asyncpg lazy allocation behavior | DEFERRED (monitor in M2) |
| ISS-6: 326K Kafka ticks not persisted | MEDIUM | Wired HistoricalWriter as background task in rider | FIXED |
| ISS-7: WIPRO-EQ 9 entries | LOW | Re-run bootstrap resolves | DEFERRED |
| ISS-8: Undocumented Kafka topics | LOW | Added `order.events`, `strategy.events` to CLAUDE.md | FIXED |
| ISS-9: Redis DB3 instrument cache empty | LOW | Needs broker tokens first | DEFERRED (M2) |

### CLAUDE.md Complete Coverage (2026-02-23)

18 CLAUDE.md context files across the entire codebase:

- **1 root** (`CLAUDE.md`) — platform architecture, commands, cross-cutting gotchas
- **6 services** — backend, strategy-engine, feed-processor, worker, simulation, frontend
- **11 packages** — all shared packages (models, events, infra-common, config-common, strategies, risk-common, analytics-common, projections, stubs, broker-common, features)

### Forensic Flow Audit (2026-02-24)

4-agent parallel deep audit traced every code path across scout, brain, forge, and all persistence layers. **41 unique issues identified** (10 CRITICAL, 12 HIGH, 14 MEDIUM, 5 LOW).

**Three systemic patterns detected**:
1. **Silent Failure Cascade** — 8/10 CRITICAL issues log errors but continue operating on stale/incomplete state
2. **Fire-and-Forget Everywhere** — EventPublisher, Redis pub/sub, Kafka writes all non-blocking with no delivery guarantee
3. **No Two-Phase Commit** — DB writes succeed independently of Kafka/Redis writes; cross-boundary consistency is best-effort

**P0 fixes required for M2**: C-05 (concurrent order race), C-06 (penalty cascading zeros qty), C-07 (fill task crash deafness), H-04 (missing NEW→PARTIAL transition), H-08 (load shedding stale MTM), M-08 (margin simulator bypass), M-09 (ML penalty default)

**Full audit**: [`docs/design/FORENSIC_AUDIT_2026-02-24.md`](FORENSIC_AUDIT_2026-02-24.md)

### Inter-Component Wiring Fixes — Round 2 (2026-02-23)

- **7 CRITICAL fixes** across 8 files
- C1: DailyOrchestrator wrong attribute path (`_recent_orders` → `_dup_check._recent_keys`)
- C2: Pre-market error isolation (each reset step wrapped in individual try/except)
- C3: Gateway OrderSide comparison bug (string `"SELL"` → `OrderSide.SELL` enum)
- C4: Tick evaluation error isolation (shared indicators, regime, correlation, ML each isolated)
- C5: Exit signal per-signal error isolation in tick loop
- C6: Position snapshot missing `last_price` (drives total_exposure after recovery)
- C7: Position snapshot missing `daily_realized_pnl` (drives daily loss limits after recovery)
- **All 1124 tests passing** (unchanged count, fixed wiring)

### Context7 Library Audit (2026-02-22)

- **10 fixes applied** across 16 files (3 HIGH, 4 MEDIUM, 3 LOW severity)
- Prometheus multiprocess mode for Celery workers, OTel asyncpg/BSP/shutdown, structlog deprecations, gRPC keepalive, Zod version pin, Vite loadEnv, SQLAlchemy pool config, grpc.txt alignment
- **Deferred upgrades APPLIED** (2026-02-22): React 18→19 (forwardRef removal in 3 UI components), Zustand 4→5, Vitest 1→3, Vite 5→6, TailwindCSS 3→4, @testing-library/react 14→16, NumPy 1.26→2.0, Numba 0.59→0.60

### DDD Refactoring (2026-02-22)

- **R-6**: `OrderState` enum deleted; unified to `OrderStatus` across order_lifecycle.py and gateway.py
- **R-2**: 3 duplicate detection impls unified into configurable `DuplicateOrderCheck` (chetak-risk-common). `LotSizeCheck` and `CircuitLimitCheck` moved to shared package.
- **R-1**: `engine.py` decomposed into 5 application services (~400 lines facade + 5 service files). Services share mutable state via dict references. Public API unchanged.

### Improvement Roadmap (All 6 Phases Complete)

- **P0-P1**: DI factories return ABCs, OrderRouter public API, OrderAckFactory, Protocols, guard methods, json_col
- **CI**: GitHub Actions (lint + test-backend + test-frontend + integration + docker-build on master)
- **P4**: `@async_retry` utility, `Registry[T]`, 5 registry migrations
- **P5**: structlog configuration, OTel trace spans on engine hot path
- **P6**: Tick throughput benchmark (31K tps), k6 engine scenario

### Feature Highlights (2026-02-18)

- Event Sourcing Integration into live OMS order path
- 4 New Strategies: VwapReversion, MacdMomentum, SupertrendFollow, StochasticScalper
- Worker Metrics: scribe (9101), sentinel (9102) Prometheus endpoints
- Paper Trading E2E: session_registry, live_tick_consumer, wired routes
- Integration Tests: conftest.py, test_order_flow, test_tick_pipeline, test_paper_trading

### Remaining Audit Fixes (2026-02-21)

- 11 findings resolved (2 HIGH, 5 MEDIUM, 4 LOW): PARTIAL→REJECTED transition, rate limiter return check, quantity validation, protobuf timestamp, algo_id SEBI gap, paper mode zero price, EOD cancel logging, fill timestamp validation, adaptive sizer clamp, signal.price comment, after-hours startup logging
- 8 new tests added (5 backend, 3 strategy-engine)

### DailyOrchestrator Phase Handlers (2026-02-21)

- All 6 phase handlers now fully implemented (were logging-only stubs)
- Pre-market: daily state reset + DB strategy/risk reload + hot-swap deploy
- Pre-open: warmup + tick subscription update + position recovery
- Market open: strategy activation + heartbeat
- EOD: daily PnL recording + squareoff
- Post-market: deactivation + tick consumer stop + Redis daily report
- Overnight: summary logging + indicator buffer cleanup
- Lifecycle events published to Kafka (was logging-only)
- 24 new tests, engine can now run 24/7 without restart between trading days

### System Audit: Phases 4b-7 (2026-02-21)

- **Phase 4b**: 11 critical logic flaw fixes (load shedding MTM, exit+re-entry race, emergency squareoff lock, fill DLQ, kill switch conditional reset, drawdown unrealized PnL, config hot-reload validation, idempotency TTL, OMS reconciliation, shutdown fill drain)
- **Phase 5**: 7 design enhancements — `identity_service.py` (broker token leasing), `instrument_sync.py` (MDaaS pipeline), `MarketCalendar` ABC + US + Crypto calendars, `kafka_config.py` (topic-class producer/consumer), `precision.py` (Decimal math), `auto_rectifier.py` (position discrepancy fix), gRPC heartbeat watchdog
- **Phase 7**: All Phase 5 modules wired into live system lifecycle — IdentityService (pre-market start/post-market stop), InstrumentSyncer (pre-market daily sync), PositionRectifier (post-market reconciliation), MarketCalendar (orchestrator parameterization), kafka_config (KafkaEventProducer), precision.py (PositionManager `_to_decimal`)


### Phases 8-12: Options Trading, Scalability, Margin (2026-02-22)

Added by "antigravity" tool, audited and fixed on 2026-02-22.

**Phase 8**: Options framework base class, Kelly criterion fix, slippage sign fix
**Phase 9**: IV Surface (`iv_surface.py`), Vectorized Greeks (`options/greeks.py`), options strategy base class (`options.py`)
**Phase 10**: IdentityService, InstrumentSyncer, PositionRectifier, MarketCalendar, kafka_config, precision.py
**Phase 11**: L1/L2 bandwidth optimization (feed adapters), symbol subscription management
**Phase 12**: MarginSimulator (shadow portfolio Greeks check), wash trade prevention, CanonicalSymbolMapper

| Component | Status | Location |
|-----------|--------|----------|
| CanonicalSymbolMapper | ACTIVE | `oms/symbols/mapper.py` — wired in `main.py` → `OrderRouter` |
| MarginSimulator | ACTIVE (fail-open) | `oms/risk/margin_simulator.py` — checks derivatives in `submit_order()` |
| Wash Trade Prevention | ACTIVE | `gateway.py:_check_wash_trade()` — cross-strategy price crossing |
| L1/L2 Bandwidth | CONFIG-READY | Feed adapters default `MODE_L2_FULL`, configurable |
| IV Surface | ANALYSIS-ONLY | `risk/iv_surface.py` — pure math, not integrated |
| Vectorized Greeks | ANALYSIS-ONLY | `options/greeks.py` — pure math, not integrated |
| OptionsStrategy base | PENDING | `strategies/options.py` — no concrete implementations |
| InstrumentSyncer | ACTIVE (beat) | `infra-common/instrument_sync.py` — Celery task `sync_instruments` at 08:30 IST, writes to Redis DB 3, publishes `instruments:updated` |
| IdentityService | ACTIVE | `start()` called in scout `processor.py`, async refreshers registered per broker in `connection_manager.py` |

### Power Enhancements E1-E6 (2026-02-22)

Production infrastructure modules following the antigravity pattern: standalone modules wired into existing lifecycle hooks.

| # | Enhancement | Status | Location | Tests |
|---|-------------|--------|----------|-------|
| E1 | Broker Rate Limiter | ACTIVE | `oms/guards/broker_rate_limiter.py` → `gateway.py` guard chain | 14 |
| E2 | Fill Quality Scorer | ACTIVE | `oms/monitoring/fill_quality.py` → `fill_tracker.record_fill()` | 9 |
| E3 | Market Regime Detector | ACTIVE | `chetak-strategies/regime/detector.py` → `engine.py:_evaluate_tick()` | 13 |
| E4 | Performance Persistence | ACTIVE | `analytics/performance_store.py` → `main.py` boot + `daily_orchestrator` EOD/post-market | 8 |
| E5 | Trade Journal Extensions | ACTIVE | `analytics/trade_journal.py` → `engine.py` signals/fills + `daily_orchestrator` flush | 8 |
| E6 | Correlation Risk Monitor | ACTIVE | `chetak-strategies/risk/correlation_monitor.py` → `engine.py:_handle_signal()` | 13 |

**Regime-aware sizing**: Crisis → 50% position reduction, High Vol → 75% in `_handle_signal()`.
**Correlation penalty**: Max cross-symbol correlation penalty (0.3-1.0) applied as quantity multiplier.
**Guard chain updated**: `... → wash_trade → broker_rate_limit → margin_simulator → ...`

**Audit fixes applied (2026-02-22)**:
- Lazy imports for `scipy` (iv_surface) and `py_vollib_vectorized` (greeks) to prevent import-time crashes
- Fixed `chetak_models.orders` → `chetak_models.order` (wrong module name)
- Fixed wash trade guard: uppercase status strings → `OrderStatus` enum comparison
- Fixed `OrderBookView.__init__` not passing `redis_client` to `BaseProjection.__init__`
- Guard chain reordering: `quantity > 0` moved before O(N) wash trade check
- Broker fill prices: `float()` → `Decimal(str())` in `_listen_for_order_updates`
- MarginSimulator import made lazy (graceful degradation if scipy missing)
- Removed brittle `"24" in symbol` derivative detection
- Added fill_tracker null check in update listener

### End-to-End ML Pipeline Wiring + Market Data Management (2026-03-10)

5-phase hardening: queue routing verification, market data management system, ML pipeline wiring. 21 new tests (worker 216->237, forge 443->446).

**Market Data Management (Phase 2):**
- `exchange_calendars` XNSE integration in `nse_holidays.py` — replaces hardcoded holiday list with library calendar (lazy singleton, fallback for missing lib)
- Yahoo fetcher OHLCV validation (H>=L, H>=max(O,C)), retry with jitter, batch size 10->5
- Gap-aware download in `autonomous_tasks.py` — queries DB for latest dates, skips up-to-date symbols, `_DownloadCircuitBreaker` (3-state, 60s cooldown), audit logging to `download_log`
- `data/health_check.py` — `DataHealthReport` + `run_health_check()` wired via `worker_ready` signal
- `_derive_higher_tf_bulk()` in `data_tasks.py` for batch 5m/15m/1h derivation
- `ohlcv_30m` hypertable + CHECK constraints on all 6 OHLCV tables in `init.sql`
- `GET /data-status` endpoint in forge `autonomous.py`

**ML Pipeline Wiring (Phase 3):**
- `model_server.py`: `record_shadow_prediction()` + `evaluate_challenger_promotion()` (20-day/100-prediction criteria)
- `training_pipeline.py`: Drift reference seeding (feature means/stds to Redis after training)
- `autonomous_tasks.py`: Challenger promotion check in `daily_learning` task

### ML Pipeline Phase 1 (2026-02-21)

- Live Feature Drift Detection: PSI-based `DriftMonitor` with penalty multipliers
- Mahalanobis Anomaly Detection: `AnomalyDetector` with chi-squared dimensionality-aware thresholds
- Adaptive Position Sizing: Half-Kelly + volatility scaling + drawdown brake `AdaptiveSizer`
- 2 new Prometheus metrics: `engine_ml_feature_drift_psi`, `engine_anomalies_detected_total`

---

## Test Summary (verified 2026-03-10)

| Service | Tests | Status |
|---------|-------|--------|
| Backend + OMS (forge) | 446 | PASS |
| Strategy Engine (brain) | 504 | PASS |
| Feed Processor (scout) | 147 | PASS |
| Simulation (arena) | 106 | PASS |
| Worker (rider) | 237 (219 pass + 18 skip) | PASS |
| Frontend (visor) | 496 | PASS |
| **Service Total** | **1,936** | **ALL PASS** |

| Package | Tests | Status |
|---------|-------|--------|
| chetak-strategies | 270 | PASS |
| chetak-config-common | 51 | PASS |
| chetak-analytics-common | 57 | PASS |
| chetak-infra-common | 17 | PASS |
| chetak-projections | 15 | PASS |
| chetak-events | 7 | PASS |
| chetak-risk-common | 34 | PASS |
| chetak-models | 8 | PASS |
| chetak-features | 12 | PASS |
| chetak-broker-common | 7 | PASS |
| **Package Total** | **478** | **ALL PASS** |

| Additional Suite | Tests | Status |
|------------------|-------|--------|
| Integration (Docker DB) | 69 | PASS |

| | | |
|---|---|---|
| **Unit Total** | **2,414** | **ALL PASS** |
| **Grand Total (incl. integration)** | **2,483** | **ALL PASS** |

---

## Grafana Dashboards (5 total)

| Dashboard | UID | Panels | Metrics Covered |
|-----------|-----|--------|-----------------|
| Chetak Overview | `chetak-overview` | 10 | Feed rate, connections, errors, strategies, signals, fill latency, slippage, worker failures, CPU, memory |
| Chetak Order Flow | `chetak-order-flow` | 12 | Submit/fill/reject rates, latency waterfall (p50/p95/p99), phase latency, slippage, risk failures, daily stats |
| Chetak Strategy & Risk | `chetak-strategy-risk` | 13 | Per-strategy signals, eval latency, P&L, drawdown, exposure, ML inference, rate limits, kill switch |
| Chetak Feed Pipeline | `chetak-feed-pipeline` | 11 | Tick throughput, processing latency, gRPC/Kafka/Redis paths, backpressure, sequence integrity, broker health |
| Chetak Workers & Simulation | `chetak-workers` | 12 | Celery tasks, TimescaleDB writes, ML training, batch sizes, simulation, worker resources |

## Remaining Work

| Item | Scope | Priority | Status |
|------|-------|----------|--------|
| ~~Backend ML endpoints~~ | ~~3 endpoints for ML Dashboard~~ | ~~High~~ | DONE |
| ~~Backend AI chat SSE endpoint~~ | ~~Multi-provider Claude/GPT SSE~~ | ~~High~~ | DONE |
| ~~Telegram AI chat~~ | ~~Bot wired to forge chat API~~ | ~~Medium~~ | DONE |
| ~~Frontend test coverage~~ | ~~249/249 tests passing~~ | ~~Medium~~ | DONE |
| ~~Local CI pipeline~~ | ~~`scripts/ci-local.sh` + pre-push hook~~ | ~~High~~ | DONE |
| ~~Hawkeye monitor bot~~ | ~~27-event real-time dashboard (CLI + Telegram)~~ | ~~High~~ | DONE |
| @nivo/heatmap integration | Correlation matrix + monthly returns heatmap | Low | PENDING |
| Production deployment guide | Docker Swarm / K8s manifests, TLS, secrets management | Medium | PENDING |
| Storybook component catalog | Visual testing for 25+ shadcn components + trading widgets | Low | PENDING |

---

## Architecture Diagram

```
                     ┌──────────────────────────────────────────────┐
                     │           Shared Packages (11)               │
                     │  chetak-models  chetak-config-common         │
                     │  chetak-features  chetak-strategies          │
                     │  chetak-broker-common  chetak-risk-common    │
                     │  chetak-infra-common  chetak-events          │
                     │  chetak-projections  chetak-stubs            │
                     │  chetak-analytics-common                     │
                     └──────────────────────────────────────────────┘
                                         │
                     ┌───────────────────┼───────────────────┐
                     │                   │                   │
              ┌──────▼──────┐    ┌───────▼──────┐    ┌──────▼──────┐
              │  Pod 4: MDF │    │ Pod 6: Engine│    │ Pod 5: OMS  │
              │  125 tests  │───>│  369 tests   │───>│  421 tests  │
              │  gRPC/Redis │    │  Strategies  │    │  API/Orch   │
              │  Kafka      │    │  Risk/ML     │    │  DI/Cache   │
              └─────────────┘    └──────────────┘    └──────┬──────┘
                     │                                       │
              ┌──────▼──────┐                        ┌───────▼──────┐
              │  Pod 7:     │                        │ Pod 9:       │
              │  Worker     │                        │ Frontend UI  │
              │  Celery +   │                        │ React/Vite   │
              │  :9100 met. │                        │ 467 tests    │
              └──────┬──────┘                        └───────▲──────┘
                     │                                       │
              ┌──────▼──────┐                               │
              │ Pod 8:      │-------------------------------┘
              │ Simulation  │
              │ 61 tests    │
              └──────┬──────┘
                     │
              ┌──────▼────────────────────────────────────────┐
              │ Pod 10: Monitoring                            │
              │ Prometheus + Grafana + Loki + AlertManager    │
              │ (scrapes Pods 4/5/6/7/8 metrics)              │
              └───────────────────────────────────────────────┘

              ┌────────────────────────────────────────────────┐
              │  Testing Infrastructure                        │
              │  Backend Unit: 421  |  Strategy Engine: 369    │
              │  Strategies: 112    |  Simulation: 61          │
              │  Frontend: 467      |  Feed Processor: 125     │
              │  Worker: 145        |  Packages: 306           │
              │  Total: 1,894 unit (verified 2026-03-04)       │
              └────────────────────────────────────────────────┘
```

---

## How to Run

```bash
# Local CI — runs ~1,894 tests
bash scripts/ci-local.sh                    # Full pipeline (8 stages)
bash scripts/ci-local.sh --skip-frontend    # Python-only (~48s)
bash scripts/ci-local.sh --lint-only        # Lint + QCLAW only (~2s)

# Service tests
cd services/backend && pytest tests/ -v --ignore=tests/integration   # 421 tests
cd services/strategy-engine && pytest tests/ -v                       # 369 tests
cd services/feed-processor && pytest tests/ -v                        # 125 tests
cd services/simulation && pytest tests/ -v                            # 61 tests
cd services/worker && pytest tests/ -v                                # 145 tests
cd services/frontend && npm test                                      # 467 tests

# Package tests
cd packages/chetak-strategies && pytest tests/ -v                     # 112 tests
cd packages/chetak-projections && pytest tests/ -v                    # 15 tests
cd packages/chetak-events && pytest tests/ -v                         # 7 tests
cd packages/chetak-risk-common && pytest tests/ -v                    # 23 tests
cd packages/chetak-config-common && pytest tests/ -v                  # 51 tests
cd packages/chetak-infra-common && pytest tests/ -v                   # 17 tests
cd packages/chetak-analytics-common && pytest tests/ -v               # 57 tests
cd packages/chetak-models && pytest tests/ -v                         # 5 tests
cd packages/chetak-features && pytest tests/ -v                       # 12 tests
cd packages/chetak-broker-common && pytest tests/ -v                  # 7 tests

# Integration tests (requires Docker DB)
# Windows:
.\scripts\run-integration-tests.ps1
# Linux/macOS:
./scripts/run-integration-tests.sh

# Regenerate gRPC stubs
python scripts/generate_protos.py

# Lint
ruff check services/ packages/
```

---

## Combined Audit Tracking (2026-03-17)

Three audits merged: internal 6-agent deep audit, external text audit, Perplexity PDF audit.
Full report: [`docs/AUDIT_REPORT_2026_03_17.md`](../../docs/AUDIT_REPORT_2026_03_17.md)

### CRITICAL (must fix before production)

| # | Finding | Status | Source |
|---|---------|--------|--------|
| C-1 | ML features dead zeros in tick_evaluation.py | Open | Internal |
| C-2 | OrderRequest drops product_type in signal_service.py | Open | Internal |
| C-3 | Incorrect from_state audit trail in order_fill.py | Open | Internal |
| C-4 | Broker webhook no authentication | Open | Internal |
| C-5 | AlgoId guard fails open when DB down | Open | Internal |
| C-6 | RedisManager no runtime reconnect | Open | Internal |

### HIGH (combined — 21 unique)

| # | Finding | Status | Source |
|---|---------|--------|--------|
| H-1 to H-14 | Internal audit (security + functional) | Open | Internal |
| H-15 | Redis Stream contract test | **FIXED** | Internal |
| H-16 | Champion/challenger promotion test | **FIXED** | Internal |
| H-17 | Split main.py 1,195 lines | Open | Text audit |
| H-18 | ~460 except Exception severity classification | Open | PDF audit |
| H-19 | CD pipeline deployment steps commented out | Open | PDF audit |
| H-20 | ML pipeline not live-validated | Open | PDF audit |
| H-21 | Kafka consumer group lag alerting | Open | Text audit |

### MEDIUM (combined — 9 unique)

| # | Finding | Status | Source |
|---|---------|--------|--------|
| M-1 to M-4 | gRPC health, pool metrics, TSDB caggs, ML comparison | Open | Text audit |
| M-5 | postgres.py 1,002 lines god file | Open | PDF audit |
| M-6 | MyPy not in CI | Open | PDF audit |
| M-7 | Kafka PLAINTEXT | Accepted | PDF audit |
| M-8 | Mutation testing | Deferred | PDF audit |
| M-9 | k6 load tests | Deferred | PDF audit |

---

For completed phase details, see [IMPLEMENTATION_STATUS_ARCHIVE.md](IMPLEMENTATION_STATUS_ARCHIVE.md).
