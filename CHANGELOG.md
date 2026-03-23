# Changelog

All notable changes to the Chetak Trading Platform will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Architectural Consistency Overhaul (2026-03-24)
- **CRITICAL FIX**: Manual orders now route through full OMS 11-step guard chain (kill switch, algo_id, risk, margin, broker)
- **DI Migration**: Zero `request.app.state` in endpoint files — all 28+ endpoints use `Depends()` injection
- **New Endpoint**: `GET /risk/metrics` — aggregate risk dashboard (regime, OTR, daily P&L, kill switch)
- **New WS Relay**: `orders:state` broadcasts order lifecycle to frontend WebSocket
- **New WS Broadcast**: Advanced orders (bracket/cover/GTT/iceberg/TWAP) now emit to WebSocket on placement
- **Infrastructure**: Startup validation (fail-hard DB/Redis), config centralization, silent degradation logging
- **DI Providers**: 6 new providers in deps.py (oms_gateway, redis_reader/writer, broker_tokens, arena_client, advanced_order_engine)
- **Protocol Extension**: `RedisReader.smembers()` for set operations
- **TradingService**: 3 new methods (submit_manual_order, close_position, run_reconciliation)
- **Contract Tests**: 6 new tests enforcing DI compliance

### Autonomous Lifecycle Management (2026-03-23)

#### Added
- **7 autonomous managers**: StrategyHealthManager (P0, CUSUM/SPRT), AdaptiveRiskManager (P0, volatility regime), ModelLifecycleManager (P1, Thompson Sampling), KillSwitchRecoveryManager (P1, graduated recovery), UniverseRotationManager (P2, weekly rotation), PaperToLiveManager (P2, stub), BrokerResilienceManager (P3, stub)
- **Core infrastructure** in `chetak-config-common/autonomous/`: AutonomousStateMachine[S], LifecycleEventBus, CUSUMDetector, SPRTDetector, VolatilityRegimeDetector, TransitionDef/Guard/Record
- **Cross-manager event coordination**: KillSwitch trigger → AdaptiveRisk DEFENSIVE, model demotion → strategy health degraded
- **Risk multiplier Redis bridge**: RiskMultiplierPublisher (brain → Redis DB 5, 30s throttle, 120s TTL), DailyLossGuard reads adaptive multiplier (fail-open)
- **8 API endpoints** at `/api/v1/autonomous/lifecycle/`: decisions, risk-regime, health-summary, timeline, universe, override (POST), overrides
- **DB audit table**: `autonomous_transitions` with 3 indexes for forensic compliance trail
- **Redis keys**: `K.autonomous.*` (state, lockout, risk_multipliers, universe_current/pending, recovery_ramp)
- **~200 new tests**: config-common 117, strategy-engine 60+, backend 24

### Combined Audit Integration (2026-03-17)

#### Added
- **Consolidated audit report**: `docs/AUDIT_REPORT_2026_03_17.md` — 6 CRITICAL + 21 HIGH + 9 MEDIUM from 3 independent audits (internal 6-agent, external text, Perplexity PDF)
- **3 new contract test files**: `test_redis_stream_contracts.py` (fills:persist/trade_log:persist stream name matching, IdentityService HASH operations), `test_ml_promotion_contracts.py` (accuracy key format, model key format, promotion threshold), `test_exception_severity_contracts.py` (order-path error logging, zero bare except:, zero silent swallow)
- **4 ADRs**: ADR-010 (consolidate Alembic), ADR-011 (AlertManager → Grafana), ADR-012 (asyncpg over SQLAlchemy), ADR-013 (CPU-only ML)
- **Section 14 in PLATFORM_DEEP_REVIEW.md**: External audits cross-reference with architecture scorecard, wrong claims, pre-live roadmap

#### Changed
- **Root `alembic/alembic.ini`**: Added deprecation header pointing to `services/backend/alembic/`
- **CLAUDE.md**: Added 4 new gotchas (postgres.py god file, ~460 except Exception blocks, CD pipeline incomplete, MyPy not in CI)
- **IMPLEMENTATION_STATUS.md**: Added combined audit tracking section

### Frontend v3.0 — Autonomous Mission Control Dashboard (2026-03-14)

Glass Cockpit transformation: 26-page read-only autonomous monitoring dashboard with 17 enhancements (E1-E17). All mutations routed through AI Chat. Institutional navy dark theme (#0a0e17).

#### Added
- **14 new backend endpoints**: drawdown, rolling-metrics, returns-histogram, sentiment, fill-quality, correlation-risk, regime, otr, anomaly-state, calibration, bhavcopy, scanner/premarket, regime-performance, system/health. 28 new backend tests (486 total)
- **11 enhancement components**: E4 Execution Quality, E5 TWRR Toggle, E6 Trade Explanation Cards (SEBI), E7 Signal Rejection Log (SEBI), E8 SEBI Compliance Traffic Light, E9 Order Rejection Analytics, E10 Latency Waterfall, E11 Win Rate Heatmap, E12 Confidence Intervals, E13 PnL Attribution Drilldown, E17 Circuit Breaker Status
- **E3 Keyboard Navigation**: useStrategyKeyboardNav hook (j/k/Enter/Esc)
- **E14/E16 Accessibility**: color-blind mode toggle, reduced motion toggle, density selector panel
- **E15 Virtualized Table**: scroll-based row virtualization for 10K+ rows
- **5 simulate pages fleshed out**: BacktestResults (quant tearsheet), PortfolioBacktest, StressTest, MlBacktest, ScannerResults — all Glass Cockpit
- **WalkForward + MonteCarlo**: stub → full results display with KPI cards and data tables

#### Changed
- **system_health.py**: New endpoint module mounted at `/system`
- **Frontend test count**: 496 → 659 (+163 new tests, 63 test files)
- **Backend test count**: 458 → 486 (+28 new endpoint tests)

### Gap Features v2.4 — NLP/Sentiment, Attribution, Options, Portfolio Optimization (2026-03-13)

7 feature groups implemented across 4 phases: Celery Monitoring, Bhavcopy/Scanner/VaR wiring, tsfresh features, Factor Attribution, Portfolio Optimization, NLP/Sentiment, Options Strategies. Capital target Rs 10K intraday cash equity.

#### Added
- **Flower + celery-exporter** (monitoring-full profile): Celery task monitoring UI on :5555, Prometheus metrics on :9808. Worker `-E` flag for task events
- **Bhavcopy download** (rider): `download_bhavcopy` Celery task at 19:00 IST via jugaad-data, delivery percentage tracking, Redis DB 3 caching
- **Pre-market scanner** (rider): `run_premarket_scan` Celery task at 08:30 IST wrapping ChartinkScanner, Redis DB 3 caching
- **VaR monitor** (rider): `compute_portfolio_var` every 5 min, parametric VaR (95%/99%), breach alerts to Redis DB 5 `risk:var_breach`
- **tsfresh features** (rider): 14 curated temporal features (entropy, autocorrelation, partial autocorrelation, etc.) wired into `EnhancedFeatureEngineer.compute_from_candles()`
- **Brinson-Fachler attribution** (forge/rider): `brinson_decompose()` pure-math function, `analytics.factor_attribution` DB table, `compute_attribution` Celery task at 16:15 IST, `GET /attribution/brinson` endpoint
- **Portfolio optimization** (chetak-analytics-common): `PortfolioOptimizer` with HRP/EF/Black-Litterman via PyPortfolioOpt, `PORTFOLIO_OPTIMIZATION_METHOD` env var toggle, wired into autopilot_tasks
- **FinBERT sentiment scorer** (rider): `SentimentScorer` with lazy transformers pipeline, `aggregate_sentiment_scores()` with recency weighting
- **News collector** (rider): `NewsCollector` with 4 Indian RSS feeds (Moneycontrol, ET, LiveMint, NDTV), `extract_article_text()` via newspaper4k
- **Symbol extractor** (rider): `extract_symbols()` regex matching against top 20 NSE stocks
- **Sentiment Celery task** (rider): `score_news_sentiment` every 30 min during market hours, Redis DB 3 `sentiment:{symbol}` (2h TTL), `analytics.sentiment_scores` DB table
- **QuantLib pricer** (chetak-analytics-common): `QuantLibPricer` with QuantLib backend + pure-Python Black-Scholes fallback, `OptionPrice` dataclass (price + 5 Greeks + IV)
- **4 options strategies** (chetak-strategies): `covered_call`, `bull_call_spread`, `iron_condor`, `straddle` — all with `@register_strategy`, regime affinity, `select_options_legs()`. 23 total strategies (19 builtin + 4 options)
- **Sentiment data models** (chetak-models): `NewsArticle` and `SentimentResult` frozen dataclasses

#### Changed
- **Worker requirements**: Added `jugaad-data`, `tsfresh`, `pyportfolioopt>=1.5.4`, `transformers>=4.40.0`, `newspaper4k>=0.9.3`, `feedparser>=6.0.0`
- **chetak-analytics-common**: Added `optimization` optional dep (`pyportfolioopt`), `options` optional dep (`QuantLib-Python`)
- **options.py → options/ package**: `OptionsStrategy` base class moved to `options/__init__.py`, 4 concrete strategies in separate modules
- **Celery Beat**: 6 new scheduled tasks (bhavcopy, attribution, VaR, scanner, sentiment, tsfresh via existing feature-engineering)

### Consolidate Monitoring — Replace AlertManager with Grafana Unified Alerting (2026-03-10)

Removed non-functional bugle (AlertManager) container. All 16 alert rules migrated to Grafana 10.3 unified alerting with Telegram notifications. Default containers: 15 to 14. Saves 0.25 CPU + 256M RAM.

#### Added
- **Grafana alerting provisioning** (mirror): 3 YAML files in `monitoring/grafana/provisioning/alerting/` — `rules.yml` (17 rules, 7 groups), `contactpoints.yml` (Telegram + email), `policies.yml` (severity-based routing)
- **Telegram contact point**: Native Grafana Telegram integration via `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` env vars on mirror container
- **Prometheus datasource UID**: Explicit `uid: prometheus` for stable alerting rule references

#### Removed
- **bugle container**: AlertManager service removed from docker-compose.yml (was 100% non-functional — all 4 webhook receivers pointed to non-existent forge endpoint)
- **AlertManager→Prometheus routing**: `alerting:` block removed from prometheus.yml

#### Changed
- **docker-compose.yml**: Pod 10 header updated, Grafana env vars added (`GF_UNIFIED_ALERTING_ENABLED`, `GF_ALERTING_ENABLED=false`)
- **docker-verify.sh**: HEALTHY_CONTAINERS reduced from 11 to 10 (bugle removed)
- **Documentation**: Updated CLAUDE.md, infrastructure/CLAUDE.md, TECHNICAL_SPEC.md, DATA_FLOWS.md, docs/README.md (bugle references removed, container counts updated, monitoring diagram redrawn)

#### Archived
- `monitoring/alertmanager/` → `monitoring/alertmanager.archived/` (preserved for reference)

### Fill Persistence Pipeline — Paper + Live Fills to Database (2026-03-10)

End-to-end fill persistence: paper fills (brain) and live fills (forge) now reach the database. 26 new tests (forge 446→452, brain 517→523, rider 237→251).

#### Added
- **Redis Stream fill publishing** (brain): `OrderPublisher._persist_paper_fill()` publishes every paper fill to `fills:persist` Redis Stream (fire-and-forget, non-blocking)
- **Redis Stream trade log publishing** (brain): `FillProcessingService._persist_trade_log()` publishes trade completions to `trade_log:persist` stream on position close/partial
- **Worker fill persistence tasks** (rider): NEW `tasks/fill_persistence.py` — two Celery Beat tasks (`persist_fills`, `persist_trade_log`) drain Redis Streams every 5s and write to `orders`, `fills`, `trade_log` DB tables with consumer groups + XACK for at-least-once delivery
- **`fill_source` column** (vault): Added to `orders`, `fills`, `trade_log` tables — distinguishes PAPER/LIVE/BACKTEST fills. Indexes for efficient filtering.

#### Fixed
- **FillTracker schema mismatches** (forge): `_persist_fill()` fixed 5 bugs — `::uuid` cast on VARCHAR column, `broker_fill_id`/`executed_at` non-existent columns, `filled_qty` wrong column name, `slippage_bps` non-existent column, `WHERE id` instead of `WHERE order_id`
- **FillTracker db_pool never wired** (forge): `main.py` now passes `db_pool=db.pool` to `fill_tracker.configure()` in both Kafka-enabled and fallback paths — unblocks live fill DB writes

### End-to-End ML Pipeline Wiring + Market Data Management (2026-03-10)

5-phase hardening of the ML pipeline and market data infrastructure. 21 new tests (worker 216->237, forge 443->446, brain 504 stable).

#### Added
- **exchange_calendars integration** (rider): `nse_holidays.py` replaced hardcoded `NSE_HOLIDAYS_2026` with `exchange_calendars` XNSE calendar (lazy-loaded singleton, graceful fallback if library missing). Eliminates risk of AI-generated lunar holiday date errors
- **Yahoo fetcher OHLCV validation** (rider): `yahoo_fetcher.py` now validates H>=L, H>=max(O,C) on every candle, retries with jitter, batch size reduced 10->5, overnight gap warning logging
- **Gap-aware historical download** (rider): `autonomous_tasks.py` queries DB for latest dates per symbol, skips up-to-date symbols. `_DownloadCircuitBreaker` (3-state, 3 failure threshold, 60s cooldown) prevents cascade failures. Audit logging to `download_log` table
- **Data health check** (rider): NEW `data/health_check.py` — `DataHealthReport` + `run_health_check()` startup diagnostic, wired via `worker_ready` signal in `celery_app.py`
- **Bulk higher-timeframe derivation** (rider): `_derive_higher_tf_bulk()` in `data_tasks.py` for batch 5m/15m/1h derivation from 1m candles
- **ohlcv_30m hypertable** (vault): `init.sql` adds `ohlcv_30m` table with CHECK constraints on all 6 OHLCV tables (H>=L, H>=max(O,C), V>=0)
- **GET /data-status endpoint** (forge): `autonomous.py` exposes data pipeline health for monitoring
- **Shadow prediction recording** (brain): `model_server.py` `record_shadow_prediction()` + `evaluate_challenger_promotion()` with 20-day/100-prediction criteria for champion/challenger auto-promotion
- **Drift reference seeding** (rider): `training_pipeline.py` saves feature means/stds to Redis after training for DriftMonitor baseline
- **Challenger promotion in daily learning** (rider): `autonomous_tasks.py` daily_learning task now checks challenger promotion eligibility

#### Changed
- **historical_data.py**: `_detect_gaps()` uses `is_trading_day()` from nse_holidays; `_store_candles`/`_store_daily_candles` validate OHLCV before insert
- **worker requirements.txt**: Added `exchange_calendars>=4.5,<5`
- **init.sql download_log columns**: Extended for audit logging from gap-aware downloads

### Hawkeye Monitor Bot (2026-03-09)

Real-time trading decision monitor and dashboard service (`chetak-monitor`). Observes all system events and reports via CLI stdout + Telegram.

#### Added
- **Monitor service** (`services/monitor/`): 27-event real-time trading monitor
  - 4 input subsystems: Redis subscriber (10 channels), Redis key watcher (regime, ML, sector), API reporter (15 forge endpoints), Metrics scraper (Prometheus counters)
  - 2 output sinks: CLI (ANSI colors, penalty bars, IST timestamps) + Telegram (rate-limited alerts + 15-min dashboard digest)
  - Plugin-based Source/Sink protocol architecture with EventRouter dispatch
  - StateStore with Redis persistence (DB 0, hash `monitor:state`) for restart resilience
  - Docker profile: `docker compose --profile monitor up -d`
  - 36 unit tests across 4 test files
- **Hawkeye prompt doc** (`docs/plans/2026-03-06-hawkeye-monitor-bot-prompt.md`): Updated from 15 to 27 events with full dashboard coverage, AI/ML decision chain documentation, Telegram digest spec
- **Design doc** (`docs/plans/2026-03-09-hawkeye-monitor-design.md`): Approved architecture with key decisions

### Documentation Pattern Analysis & Hardening (2026-03-08)

Analyzed 392 documentation files, identified 9 recurring patterns (Decimal/float boundaries, unit-test blind spots, doc drift, deferred accumulation, etc.), and implemented 5 actionable recommendations.

#### Added
- **Contract tests** (`tests/contract/`): 43 tests covering OrderRequest/Ack/Fill schema invariants, Decimal/float type boundary documentation, Kafka event roundtrips + topic routing, Redis channel name consistency (source-grep verification), common misspelling detection
- **Doc auto-sync** (`scripts/sync-doc-values.sh`): Auto-generates CLAUDE.md "Test Count Baseline" table from code. `--check` mode for CI gating. 3 helper scripts: `collect_test_counts.py`, `parse_docker_compose.py`, `update_claude_tables.py`
- **Deferred-work scanner** (`scripts/deferred-backlog.sh`): Scans docs + source for DEFERRED/TODO/FIXME/PENDING items, calculates age in days, color-coded output. Flags: `--age N`, `--output FILE`, `--code-only`, `--docs-only`
- **Archive deprecation** (`scripts/archive-deprecation.sh`): Added deprecation banner to all 194 AI-generated archive docs. Idempotent with `--verify` check mode
- **CI Stage 2.5**: Contract tests added to `scripts/ci-local.sh` pipeline between QCLAW Audit and Backend Tests

#### Changed
- **CLAUDE.md**: Added new scripts to Key Commands section
- **IMPLEMENTATION_STATUS.md**: Added Documentation Pattern Analysis section

### First Live Docker Session — Full Stack Verification (2026-03-06)

First end-to-end live session with real Fyers market data (full 09:15-15:30 IST session). 15/15 containers healthy, 103K+ ticks, 8 signals, 7 paper fills. Discovered and fixed 7 runtime bugs invisible to unit tests.

#### Fixed
- **AdaptiveSizer cold-start deadlock** (brain): Kelly criterion returns 0 with default stats (50% win rate, 1:1 payoff) — all signals silently dropped. Added 0.25 floor in `_kelly_scale()` to prevent permanent qty=0 deadlock
- **Paper fill float×Decimal TypeError** (brain): `order.price` (float) × `slippage_mult` (Decimal) crashed in `order_publisher.py:_simulate_fill`. Fixed via `Decimal(str(float(order.price)))` conversion
- **Exit manager Decimal×float TypeError** (brain): `position.avg_entry_price` (Decimal) × `target_pct` (float) crashed in `exit_manager.py:_check_target` on every tick after positions opened. Fixed via `float(entry)` conversion
- **Trailing stop Decimal×float TypeError** (brain): Same pattern in `trailing_stop.py:initialize_stop`. Fixed via `float(entry)` conversion
- **NSE:BANKNIFTY→NSE:NIFTYBANK** (scripts): Fyers uses `NIFTYBANK` not `BANKNIFTY`. Fixed 8 occurrences across `bootstrap.sh`, `seed-data.sh`, `seed_market_data.py`. Mismatch caused health monitor auto-halt (no ticks → 30s timeout)
- **Worker task DB column names** (rider): `order_tasks.py` referenced `broker_id` (should be `broker`), wrong backend hostname, EOD settlement SQL mismatched actual schema
- **OTR calculator column names** (sentinel): `otr_calculator.py` referenced `algo_id`→`strategy_id`, `new_status`→`to_state`, `changed_at`→`created_at`

#### Changed
- **CLAUDE.md gotchas**: Added Decimal/float boundary pattern, Fyers NIFTYBANK symbol, Grafana password fix (`admin/admin` → `admin/change-me-local`)
- **Strategy engine CLAUDE.md**: Added Decimal/float crash sites documentation

### Platform Audit — 17-Phase Comprehensive Review (2026-03-04)

Full audit across 5 tiers: Infrastructure, Design Quality, Domain Correctness, Visualization, Context7. 6 CRITICAL + 4 HIGH findings fixed. Zero test regressions (1,988 pass).

#### Fixed
- **OTR calculator HALT_ALGO action** (sentinel): Changed `action_taken` from `"ALERT"` to `"HALT_ALGO"` and added `killswitch:strategy` Redis publish to actually halt offending algos on OTR breach (SEBI compliance)
- **OTR modification counting** (sentinel): Updated SQL to include order modifications from `order_state_log` via `LEFT JOIN LATERAL` — SEBI formula: `(Orders + Modifications + Cancellations) / Trades`
- **Sharpe ratio risk-free rate** (brain): `performance_tracker.py` Sharpe now uses `risk_free_rate=0.07` (India 10Y G-Sec ~7%) instead of 0.0 — prevents overstating returns by 0.3-0.5
- **GuardPipeline file references** (docs): Updated 3 stale `pipeline.py` references to `protocol.py` (renamed during Phase 2 SOLID refactoring)
- **Test count synchronization**: Updated IMPLEMENTATION_STATUS.md totals to match actual counts (1,988, was stale at 1,894)
- **Redis DB 3 description**: Updated to "Cache/Sim/Instruments" reflecting InstrumentSyncer usage
- **Platform-audit skill**: Updated description from "8-phase" to "17-phase comprehensive audit across 5 tiers"

### Option C/A: Dormant Feature Activation + Production Readiness (2026-03-04)

Activated 6 dormant features, wired 3 cross-service feedback loops, added 6 smart API proxy routes. 29 new tests across 4 services.

#### Added
- **InstrumentSyncer Celery task** (rider): `sync_instruments` task at 08:30 IST on `data` queue — calls `InstrumentSyncer.sync_all()`, writes to Redis DB 3, publishes `instruments:updated`. 4 new tests.
- **InstrumentMetadataCache pub/sub refresh** (scout): `_listen_instrument_updates()` subscribes to `instruments:updated`, triggers `cache.refresh()` on message. Wired as background task in `processor.start()`. 5 new tests.
- **Smart forge proxy routes** (forge): 6 new API routes with Pydantic request models, auth, rate limiting, and arena forwarding via `_arena_request()`: `/run-vectorized`, `/portfolio`, `/stress`, `/ml`, `/parity/compute`, `/parity/{strategy_id}`. 8 new tests.
- **MWCB opening price wiring** (brain): `_market_open()` reads NIFTY LTP from Redis DB 1 `ticks:NSE:NIFTY50-INDEX`, calls `set_opening_price()`. First-tick fallback in `tick_evaluation.py` for when Redis data unavailable. 8 new tests.
- **Regime multiplier feedback loop** (scout): `set_regime_multiplier()` and `clear_regime_multipliers()` public methods on `OptimizedFeedProcessor`. `_poll_regime_state()` polls `regime:state:*` from Redis DB 2 every 30s, maps regime names to deviation threshold multipliers. 4 new tests.

#### Changed
- **CQRS read side status**: Updated from "BUILT, NOT LIVE" to "READY" across 9 documentation files. Scribe container (`chetak-scribe`) can be activated via `docker compose -f infrastructure/docker/docker-compose.yml up -d scribe`.
- **Kafka topic status**: `trading.events.orders` and `trading.events.positions` projection consumer status updated to "ready — activate scribe".
- **Risk documented**: First scribe start uses `auto_offset_reset="earliest"` — replays ALL historical Kafka events before steady-state.
- **InstrumentSyncer status**: Changed from PENDING to ACTIVE (beat task at 08:30 IST).

### Margin Simulator Real Data + ProductType (2026-03-01)

Replace hardcoded margin limits with real broker fund data, extend margin checking to equity orders, and wire `ProductType` through the full order pipeline.

#### Added
- **`margin_rates.py`** (forge): Pure-function margin rate lookup by (segment, product_type). `detect_segment()` uses regex (not `endswith`) to avoid false matches (e.g. RELIANCE). Dict-based rates with overrides parameter (OCP). 13 tests.
- **MarginSimulator rewrite** (forge): Constructor-injected FundsCache (DIP), dynamic `max_margin` property (`available_capital × 0.80`), segment-aware rates via `margin_rates.py` (SRP). Equity orders now get capital adequacy checks. 13 tests (previously zero).
- **`OrderRequest.product_type`** (chetak-models): `ProductType` field (MIS/CNC/NRML) with `MIS` default for backward compatibility. All 20+ existing call sites unchanged.
- **Product type pipeline wiring** (brain→forge): Engine publisher serializes `product_type`, both OMS subscribers (Redis + Streams) extract it with MIS fallback.

#### Changed
- **Margin guard extended to all orders** (forge): Gateway runs MarginSimulator for equity AND derivatives (removed `endswith("CE"/"PE")` filter). Product type determines rate: EQ+CNC=100%, EQ+MIS=20%, FO/OPT+NRML=15%.
- **Hardcoded limits replaced** (forge): `MAX_GLOBAL_MARGIN` and `MAX_PORTFOLIO_DELTA` replaced with dynamic `MarginSimulator.max_margin` (from FundsCache) and `MarginSimulator.max_portfolio_delta`.
- **Broker adapters use `product_type`** (forge): All 4 adapters (Fyers, Zerodha, Shoonya, Upstox) read `req.product_type.value` instead of hardcoding `"MIS"`. Backward compatible via `hasattr` guard.

### Final Hardening (2026-03-01)

Code-level hardening across 3 services — fixes production gaps discovered during M3 readiness review.

#### Fixed
- **Fill P&L fee passthrough** (brain): `fill_processing.py` was calling `realized_pnl()` without `fees=` param — PnL was gross, now net (SEBI-accurate)
- **Kafka startup timing** (forge): Inline 3-retry loop extracted to `_kafka_connect()` with 5 retries + exponential backoff (total window: 23s). Prevents Kafka unavailability at boot from disabling event sourcing permanently

#### Added
- **ML outcome tracking** (brain): `MLSignalStrategy.on_tick()` now evaluates previous predictions via `ModelServer.record_outcome()` — deferred evaluation on next tick for the same symbol
- **Worker Docker healthchecks** (rider + guru): Explicit compose healthchecks for Celery worker containers (30s interval, 10s timeout, 3 retries)

### Frontend Professional UI Rewrite v2 (2026-02-26)

Complete UI layer rewrite — keeps data layer (stores, API, WebSocket), replaces all pages with shadcn/ui + professional trading components.

#### Added
- **shadcn/ui component library**: 25+ Radix UI primitives (Button, Card, Dialog, Table, Command, etc.)
- **AppShell layout**: Collapsible sidebar (6 nav groups), Header with kill switch + search + notifications
- **Command palette**: Ctrl+K global search — navigate pages, search symbols, toggle kill switch
- **Dashboard**: Draggable widget grid (react-grid-layout) — P&L summary, strategy cards, risk, chart, watchlist, positions, orders
- **Trading terminal**: 3-panel layout — candlestick chart (lightweight-charts v5), order entry form, tabbed blotter
- **Strategies page**: Card/table toggle view with sparklines + inline enable/disable
- **Strategy Detail**: Config editor + equity curve + drawdown chart + positions table
- **ML Dashboard** (`/ml`): Pipeline status cards, feature drift PSI chart, penalty gauge, confidence waterfall, inference table
- **AI Chat** (`/chat`): Conversational UI with T0-T3 safety tiers, order preview cards, provider selector (Claude/GPT-4o/GPT-4o-mini)
- **Page transitions**: motion/react AnimatePresence with fade+slide on route changes
- **nginx SSE proxy**: Unbuffered streaming block for `/api/v1/chat` (300s timeout)
- **Kill switch banner**: Full-width animated banner when active (motion)
- **Indian market formatting**: `formatINR()`, `formatIST()`, `formatCompact()` utilities

#### Changed
- All 17 pages migrated from custom primitives to direct shadcn/ui imports
- Sidebar: 5 groups → 6 groups (added ML Dashboard under Risk & Analytics, AI Chat under Overview)
- Dark theme mapped to CSS custom properties (`--color-profit`, `--color-loss`, `--color-primary`)

#### Removed
- 7 dead compat wrapper components (`legacy-button.tsx`, etc.)
- Old `src/layouts/AppShell.tsx` (replaced by `src/components/layout/app-shell.tsx`)

### Local CI Pipeline + Agent Productivity (2026-02-26)

Replace GitHub Actions as the primary validation gate with a local pre-push pipeline.

#### Added
- **`scripts/ci-local.sh`**: 8-stage local CI pipeline — lint, QCLAW audit, 4 services, 10 packages, frontend — runs all 1,100 tests in ~60s
- **`.githooks/pre-push`**: Git hook that runs `ci-local.sh` before every push (setup: `git config core.hooksPath .githooks`)
- **Makefile targets**: `test-all` (all 15 suites), `test-frontend` (vitest), `ci` (full pipeline)

#### Fixed
- **GitHub CI `|| true` bug**: `test-packages` job silently swallowed failures via `python -m pytest ... || true` — now uses `FAILED=0` / `|| FAILED=1` / `exit $FAILED` pattern
- **`.gitignore` corrupt entry**: Last line was UTF-16 LE encoded (`n\0u\0l\0`) — replaced with clean ASCII `nul`
- **Unused imports**: Removed `verify_trading_pin` and `TOOL_DEFS` from `chat.py`, fixed unsorted imports in `ml.py`

#### Changed
- **Makefile**: Fixed stale test counts (122→569, 42→300, 29→202, 9→25, 32→282), added 4 missing packages (`chetak-analytics-common`, `chetak-events`, `chetak-infra-common`, `chetak-projections`), streamlined lint targets
- **CLAUDE.md**: Added hookspath setup instruction and local CI commands to Key Commands section
- **IMPLEMENTATION_STATUS.md**: Updated frontend tests (163→249), package tests (263→282), total (1124→1100 unit), marked ML/Chat/Telegram as DONE

#### Removed
- Empty `nul` file (0-byte Windows artifact)
- 6 stale `gh run watch` entries with hardcoded run IDs from `.claude/settings.local.json`

### ML Dashboard + AI Chat + Telegram Bot (2026-02-26)

Backend APIs for ML Dashboard and AI Chat, Telegram bot integration, and 86 new frontend tests.

#### Added
- **ML Dashboard endpoints**: `GET /ml/status`, `GET /ml/drift/{strategy_id}`, `GET /ml/inference/{strategy_id}` — reads pipeline state from Redis (published by brain)
- **AI Chat SSE endpoint**: `POST /chat/message` with Server-Sent Events streaming, multi-provider support (Claude/GPT-4o/GPT-4o-mini), tool-tier safety system (T0-T3)
- **Chat tool definitions**: Intent detection, tool execution with confirmation flow, 9 trading tools across 4 safety tiers
- **Chat history + confirmation**: `GET /chat/history/{id}`, `POST /chat/confirm/{id}`, `POST /chat/reject/{id}`
- **Telegram bot**: Wired `messenger` service to forge AI chat API for conversational trading via Telegram
- **86 new frontend tests**: Page-level tests for ML Dashboard (17), AI Chat (13), Dashboard (9), Risk (14), Analytics (4), Strategies (6), plus store tests for risk (4), options (5), ML (5), chat (9)

### Frontend Test Coverage Restoration (2026-02-26)

#### Changed
- Frontend test count: 163 → 249 (86 new tests across 12 test files)
- All 24 test files passing, all 249 tests green

### M2 Paper Trading Readiness (2026-02-24)

Minimum changes needed for a full paper trading day with no crashes.

#### Added
- **OHLCV higher-timeframe tables**: `ohlcv_5m`, `ohlcv_15m`, `ohlcv_1h`, `ohlcv_daily` in `init.sql` — all with hypertable partitioning, compression policies, and unique indexes
- **OHLCV re-aggregation from 1m candles**: `data_tasks.py` now targets correct table per timeframe (5m/15m/1h/daily aggregate from `ohlcv_1m` instead of ticks)
- **Celery beat schedules**: 15m, 1h, and daily aggregation tasks added to beat schedule
- **Grafana Paper Trading dashboard**: 20-panel dashboard covering system health, tick pipeline, orders & fills, P&L & risk, strategy status, drops & errors (`chetak-paper-trading.json`)
- **Prometheus trading alerts**: 8 new alert rules — tick queue backlog, fill processing stopped, strategy paused, broker disconnected, no ticks received, order publish failures, tick drop rate, gRPC backpressure

#### Verified (no changes needed)
- **Strategy warmup**: All 6 builtin strategies gracefully handle missing indicators (return None until enough candles); IndicatorEngine omits keys below minimum bar thresholds
- **PerformanceStore persistence**: Full save/restore cycle wired — `_eod()` saves daily snapshots, `_post_market()` saves all, `main.py` restores on startup
- **Telegram bot commands**: Already implemented — `/pnl`, `/positions`, `/kill`, `/status` query forge API

### P2 Forensic Audit Fixes (2026-02-24)

Sprint-level hardening — 9 fixes across 5 services improving timeout safety, data integrity, and operational visibility.

#### Fixed
- **M-01**: Redis pipeline `execute()` now has 5s timeout — prevents indefinite hang during network partition (dispatcher.py)
- **M-02**: Kafka `send()` now has 10s timeout — prevents indefinite hang during broker loss (dispatcher.py)
- **H-03**: Circuit breaker re-enqueue failures now tracked via `TICKS_DROPPED` metric with `redis_circuit_requeue_full`/`kafka_circuit_requeue_full` reasons — previously silent data loss
- **H-09**: Position recovery logs WARNING when `daily_realized_pnl` missing from snapshot — daily loss limits may be inaccurate until next PnL event
- **M-13**: All projection write pipelines now use `pipeline(transaction=True)` — prevents partial Redis writes (e.g., hdel succeeds but delete fails)
- **C-09**: Projection DLQ no longer commits Kafka offset — failed messages will be redelivered on consumer restart instead of creating permanent blind spots
- **H-12**: EOD squareoff now tracks `close_orders_published` (not `closed_positions`) and reports `positions_still_open` — correctly distinguishes published orders from confirmed fills
- **C-03**: All 4 broker adapters now check `loop.is_running()` before `run_coroutine_threadsafe()` — prevents silent order update loss during graceful shutdown
- **M-07**: Cancel requests now have ack channel — OMS publishes result to `orders:cancel_ack`, EOD handler waits 10s for acks with cancelled/failed counts

### P1 Forensic Audit Fixes (2026-02-24)

Hardening fixes for production reliability — all 8 items improve M2 paper trading safety.

#### Fixed
- **H-11**: Increased ack queue from 1K to 100K capacity + added `ACKS_DROPPED` Prometheus metric for overflow visibility
- **M-05**: Added fill qty validation (reject <=0), broker_fill_id dedup (reject duplicate fills), overfill guard (log when fills exceed ordered qty) in FillTracker
- **C-04**: Idempotency key cleared on broker rejection — engine retries no longer permanently blocked by "order already submitted" responses
- **M-06**: Kill switch sync now handles BOTH trigger and reset events bidirectionally (OMS↔Engine). Engine gains `broadcast_reset()` method. Previously reset from either side was invisible to the other.
- **C-10**: EventPublisher shared mode switched from `fire_and_forget()` to `publish()` (durable with Kafka-internal retries) — prevents SEBI audit trail gaps during Kafka transient failures
- **H-05**: Kill switch activation now triggers FIRST (blocks new orders immediately), then cancels with per-cancel error isolation and a second sweep for orders that received fills during first pass
- **H-06**: Heartbeat intervals tightened from 5s write/10s TTL to 3s write/8s TTL — reduces trading halt blind spot from 5-15s to 3-8s during transient Redis hangs

### P0 Forensic Audit Fixes (2026-02-24)

Critical fixes identified by forensic flow audit — all 5 block M2 paper trading.

#### Fixed
- **H-04**: Added NEW→PARTIAL and NEW→FILLED state transitions to order lifecycle (handles fast-fill race where broker fill arrives before SUBMITTED ack)
- **C-06**: Fixed penalty cascading to zero in signal sizing — ML, regime, and correlation penalties now combined multiplicatively with single `max(1, int(qty * combined_penalty))` floor
- **M-08**: MarginSimulator now fail-closed — derivative orders rejected on simulator error instead of bypassing margin checks
- **C-05**: Added `_submit_lock` (asyncio.Lock) to serialise the guard chain + order creation in `submit_order()`, preventing concurrent idempotency and daily count races
- **C-07**: Added supervisor wrapper to fill processing — `run()` restarts `_fill_loop()` on unexpected crash (1s cooldown) instead of dying permanently

### Complete Broker SDK Feature Integration (2026-02-23)

Full broker API surface implementation across feed processor (scout) and backend OMS (forge). All 4 brokers now support order modification, holdings, funds, order book, position conversion, and option chains (where available). Feed processor gains REST quote/historical APIs and reconnection fixes.

#### Added (Backend OMS — forge)
- **`BrokerFunds` dataclass**: `available_cash`, `used_margin`, `total_balance`, `broker_data` — in `oms/execution/base.py`
- **`modify_order()`**: All 4 adapters — modify pending order (quantity, price, trigger_price, order_type) without cancel+replace
- **`get_holdings()`**: All 4 adapters — delivery holdings (CNC equity), separate from intraday positions
- **`get_funds()`**: All 4 adapters — account funds/margin from broker (Fyers `fund_limit`, Zerodha `margins`, Upstox `fund-margin`, Shoonya `Limits`)
- **`get_order_book()`**: All 4 adapters — all orders for current trading day
- **`position_convert()`**: All 4 adapters — convert MIS↔CNC↔NRML product types
- **`get_option_chain()`**: Fyers (`/data/options`) + Upstox (`/option/chain`); Zerodha/Shoonya return `[]`

#### Added (Feed Processor — scout)
- **`get_quote()`**: REST-based quote snapshots — Fyers (FyersModel.quotes), Zerodha (kite.quote), Upstox (market-quote/quotes); Shoonya raises NotImplementedError
- **`get_historical()`**: Historical OHLCV candles — Fyers (FyersModel.history), Zerodha (kite.historical_data), Upstox (historical-candle API), Shoonya (get_time_price_series)
- **Fyers REST client**: `_fyers_model` (FyersModel) initialized in `connect()` for quotes/history
- **Upstox REST client**: `_rest_client` (httpx.Client) initialized in `connect()` for REST APIs
- **Upstox instrument sync**: `_fetch_instruments()` fetches CSV from `/instruments?exchange=NSE_EQ` on connect
- **Fyers litemode**: `FYERS_LITEMODE` env var + `FyersCredentials.litemode` config — LTP-only mode (~50% less bandwidth)

#### Fixed (Feed Processor — scout)
- **Shoonya reconnection**: `start_websocket()` now runs in a daemon thread with retry loop + exponential backoff. On disconnect, re-logs in with stored TOTP credentials and re-subscribes all symbols. Previously, WS death caused permanent disconnection.

#### Files Modified (16)
- `services/backend/src/oms/execution/base.py` (BrokerFunds + 6 optional methods)
- `services/backend/src/oms/execution/adapters/fyers_adapter.py` (+6 methods)
- `services/backend/src/oms/execution/adapters/zerodha_adapter.py` (+5 methods)
- `services/backend/src/oms/execution/adapters/upstox_adapter.py` (+6 methods)
- `services/backend/src/oms/execution/adapters/shoonya_adapter.py` (+5 methods)
- `services/feed-processor/src/broker_adapters/base.py` (+get_quote, +get_historical)
- `services/feed-processor/src/broker_adapters/fyers_adapter.py` (REST client, quotes, history, litemode)
- `services/feed-processor/src/broker_adapters/zerodha_adapter.py` (+get_quote, +get_historical)
- `services/feed-processor/src/broker_adapters/upstox_adapter.py` (REST client, instruments, quotes, history)
- `services/feed-processor/src/broker_adapters/shoonya_adapter.py` (reconnection fix, get_historical)
- `services/feed-processor/src/config.py` (+litemode field)
- `infrastructure/docker/docker-compose.yml` (+FYERS_LITEMODE env var)

### Order Update WebSocket for All Brokers + Enable Upstox (2026-02-23)

All 4 broker adapters now have order/trade/position update WebSocket support, publishing to Redis `orders:updates` channel for OMS Gateway interception.

#### Added (Order Update WebSocket)
- **Fyers**: `FyersOrderSocket` (separate WS at `wss://socket.fyers.in/trade/v3`) with `on_orders`, `on_trades`, `on_positions`, `on_general` callbacks. Graceful fallback if SDK version lacks `order_ws` module.
- **Upstox**: Separate order update WebSocket via `WebsocketApi.get_order_update_feed_authorize()`. JSON messages (not protobuf like market data).
- Both publish to Redis `orders:updates` channel matching Zerodha/Shoonya pattern.

#### Changed
- **Upstox enabled in Docker**: `FEED_UPSTOX_ENABLED` set to `"true"` in `docker-compose.yml`.
- **Fyers `disconnect()`**: Now also closes the order WebSocket.
- **Upstox `disconnect()`**: Now also closes the order WebSocket.

#### Files Modified (3)
- `services/feed-processor/src/broker_adapters/fyers_adapter.py` (FyersOrderSocket + order callbacks)
- `services/feed-processor/src/broker_adapters/upstox_adapter.py` (order update WS + callbacks)
- `infrastructure/docker/docker-compose.yml` (Upstox enabled)

### Complete Broker Adapter Implementations & Wiring (2026-02-23)

All 4 broker adapters now have complete credential loading, auto-login where possible, token validation guards, and full Docker env var wiring.

#### Added (Upstox Auto-Login)
- **`upstox_auth.py`**: 5-step headless TOTP auto-login via reverse-engineered Upstox internal APIs (`service.upstox.com`). Uses `curl_cffi` for Cloudflare TLS fingerprint bypass. Matches `fyers_auth.py` pattern.
- **Auto-login trigger**: `connection_manager.py` auto-runs when `UPSTOX_ACCESS_TOKEN` is empty but `UPSTOX_MOBILE_NUMBER` + `UPSTOX_TOTP_SECRET` + `UPSTOX_PIN` + `UPSTOX_API_KEY` are set.
- **UpstoxCredentials expanded**: Added `api_key`, `api_secret`, `mobile_number`, `password`, `pin`, `totp_secret`, `redirect_uri` fields.

#### Added (Zerodha Instrument Cache)
- **`_fetch_instruments()`**: Fetches instrument tokens from KiteConnect REST API on `connect()` for both **NSE** (~2000 equities) and **NFO** (~50,000+ F&O instruments). Populates `_instrument_cache` so `_resolve_tokens()` returns real tokens.
- **KiteConnect REST client**: Added `_kite` attribute to hold REST API client for instrument fetch and future API calls.

#### Added (Upstox Protobuf Fallback)
- **`_decode_protobuf_raw()`**: Raw wire-format protobuf decoder that works without SDK-generated stubs. Activates when `upstox_client.feeder.MarketDataFeed` import fails. Extracts LTP, timestamps, and instrument keys from binary protobuf.

#### Added (Infrastructure Wiring)
- **Docker env vars**: All Zerodha, Upstox (including auto-login fields), and Shoonya env vars now flow from `.env` to scout container via `docker-compose.yml`.
- **`.env.example`**: Fixed `SHOONYA_USER`→`SHOONYA_USER_ID`, added `ZERODHA_ACCESS_TOKEN`, `UPSTOX_ACCESS_TOKEN`, Upstox auto-login fields, `SHOONYA_API_SECRET`, `SHOONYA_TOTP_SECRET`.
- **`requirements.txt`**: Added `NorenRestApiPy>=0.0.22` (Shoonya SDK) and `curl_cffi>=0.7.0` (Upstox Cloudflare bypass).

#### Fixed (Token Validation Guards)
- **Upstox adapter**: `connect()` raises `ConnectionError` with actionable OAuth instructions if no `access_token`.
- **Zerodha adapter**: `connect()` raises `ConnectionError` with actionable OAuth instructions if no `access_token`.
- **Connection manager**: All 4 brokers emit clear warnings with resolution steps when credentials are missing.

#### Changed (Documentation)
- **Gap recovery docstring**: Explained why `_recover_gap_from_kafka()` is unreachable (all brokers set `sequence=0`) and Kafka's role as durable replay source for future gap recovery service.
- **CLAUDE.md**: Added Broker Adapters gotcha section, `curl_cffi` dependency note, broker auth summary table.
- **Feed processor CLAUDE.md**: Added Upstox auto-login section, Zerodha instrument cache section, broker auth summary table, 6 new gotchas.

#### Files Modified (10)
- `services/feed-processor/src/config.py` (UpstoxCredentials expanded)
- `services/feed-processor/src/broker_adapters/connection_manager.py` (credential warnings + Upstox auto-login)
- `services/feed-processor/src/broker_adapters/upstox_adapter.py` (token guard + protobuf fallback)
- `services/feed-processor/src/broker_adapters/upstox_auth.py` (**NEW** — headless auto-login)
- `services/feed-processor/src/broker_adapters/zerodha_adapter.py` (instrument fetch + token guard)
- `services/feed-processor/src/processing/processor.py` (gap recovery docstring)
- `services/feed-processor/requirements.txt` (NorenRestApiPy + curl_cffi)
- `.env.example` (complete broker env vars)
- `infrastructure/docker/docker-compose.yml` (scout broker env wiring)
- `CLAUDE.md` + `services/feed-processor/CLAUDE.md` (documentation)

### Feed Processor Adapter Fixes & Wiring (2026-02-23)

All 4 broker adapters audited against SDK source code. Fixed field mappings, added missing unsubscribe support, and wired cross-component references for dynamic symbol subscription.

#### Fixed (Broker Adapter Field Mappings)
- **Zerodha**: `volume_traded`→`volume`, `exchange_timestamp`→`0` for sequence (not a monotonic counter), depth default `[{}]`→`[]` (explicit empty-list guard)
- **Upstox**: `instrument_token`→`instrument_key` in both `normalize()` and `_decode_protobuf()` (protobuf map key is instrument key string, not numeric token)
- **Shoonya**: `ft` (feed time)→`0` for sequence (feed time is epoch seconds, not a per-tick sequence number)
- **Fyers**: Already fixed in prior session (SymbolUpdate + bid_price/ask_price). No further changes.

#### Fixed (Missing Wiring — Dynamic Subscription)
- **broker_mgr→TickServicer injection**: `processor.py:start()` now wires `self._grpc_servicer._broker_mgr = self._broker_mgr` after broker manager starts — enables gRPC Subscribe/Unsubscribe RPCs to route through to live broker connections
- **unsubscribe() added everywhere**: `base.py` (default), `fyers_adapter.py`, `zerodha_adapter.py`, `upstox_adapter.py`, `shoonya_adapter.py`, `connection_manager.py` — full dynamic unsubscribe path from gRPC→manager→adapter→SDK
- **Redis injection for order forwarding**: `connection_manager.inject_redis()` propagates Redis client to all adapters, wired in `processor.py:start()` — enables Zerodha/Shoonya order update forwarding to `orders:updates` pub/sub channel

#### Live Verified
- Fyers dynamic subscribe/unsubscribe via gRPC (WIPRO ticks received, then cleanly unsubscribed)
- 42/42 feed processor unit tests passing
- L1/L2 mode tested (Fyers always sends SymbolUpdate regardless of mode — documented)

#### Files Modified (11)
- `services/feed-processor/src/broker_adapters/zerodha_adapter.py` (field fixes + unsubscribe)
- `services/feed-processor/src/broker_adapters/upstox_adapter.py` (field fixes + unsubscribe)
- `services/feed-processor/src/broker_adapters/shoonya_adapter.py` (field fixes + unsubscribe)
- `services/feed-processor/src/broker_adapters/fyers_adapter.py` (unsubscribe added)
- `services/feed-processor/src/broker_adapters/base.py` (default unsubscribe)
- `services/feed-processor/src/broker_adapters/connection_manager.py` (unsubscribe routing + inject_redis)
- `services/feed-processor/src/processing/processor.py` (cross-component wiring)
- `services/feed-processor/CLAUDE.md` (SDK field reference, wiring docs)
- `docs/TECHNICAL_SPEC.md` (dynamic subscription, unsubscribe, order forwarding)
- `docs/DATA_FLOWS.md` (Unsubscribe RPC added to gRPC table)
- `docs/design/IMPLEMENTATION_STATUS.md` (feed processor wiring section)

### M1 API Endpoint Hardening (2026-02-23)

Comprehensive API endpoint testing across all 70+ registered paths. Found 8 endpoints returning 500 errors from 5 root causes. All issues were invisible to unit tests and only surfaced during Docker integration testing.

#### Fixed (Missing DB Tables)
- **9 tables missing from init.sql**: `trade_log`, `margin_snapshot`, `backtest_results`, `walk_forward_results`, `paper_trading_sessions`, `monte_carlo_results`, `risk_snapshots`, `performance_reports`, `options_chain_cache` were defined in Alembic migrations (002, 003) but never added to `infrastructure/timescaledb/init.sql` — Docker creates tables from init.sql, not Alembic. DB now has 25 tables (was 16).

#### Fixed (Code Bug)
- **`Database.instance()` does not exist**: `market_data.py` called `Database.instance()` (4 occurrences) but the `Database` class has no such method — replaced with DI pool pattern via `_get_pool(request)` helper matching the `api/deps.py` convention

#### Why These Were Missed During Development
| Issue | Why invisible to unit tests |
|-------|----------------------------|
| 9 missing tables | Unit tests mock DB layer (`AsyncMock` pools) — never touch real schema. Integration tests run Alembic (which has the tables), not init.sql (which Docker uses). Two separate schema paths with no sync process. |
| `Database.instance()` | No tests exist for market-data endpoints. Python import succeeds (class exists), method absence is runtime-only. Static type checkers don't flag missing methods on dynamic classes. |
| Protobuf gencode mismatch (prior session) | Dev machine has protobuf 6.x, Docker runtime has 5.x. Stubs import fine locally where versions match. |
| `set[str] = {}` dict bug (prior session) | Type annotation looks correct. mypy doesn't flag `{}` as wrong for `set[str]`. Only crashes at runtime when `.update()` receives strings. |
| pandas/numpy conflict (prior session) | Local venv has compatible pre-installed versions. Clean Docker `pip install` resolves from scratch, hitting the conflict. |
| Column name drift (prior session) | Unit tests mock `asyncpg.Record` with expected field names. Real DB has different column names. |

**Takeaway**: Unit tests validate logic; Docker tests validate integration. Every bug found was invisible to pytest because DB is mocked, endpoints never called, imports succeed even when methods don't exist, and version resolution differs from clean install.

#### Files Modified (2)
- `infrastructure/timescaledb/init.sql` (added 9 tables + indexes from migrations 002, 003)
- `services/backend/src/api/v1/endpoints/market_data.py` (Database.instance() → DI pool pattern)

#### Verified
- 27/27 GET endpoints return HTTP 200
- Zero errors in forge container logs

### M1 Docker Startup Complete (2026-02-23)

Full stack boots, all 15 containers healthy, API responds, seed data loaded.

#### Fixed (Docker Build)
- **pandas/numpy conflict**: `pandas==2.2.0` requires `numpy<2` but services pinned `numpy>=2.0.0` — updated to `pandas>=2.2.2,<3` in `services/worker/requirements.txt` and `services/simulation/requirements.txt`
- **lucide-react/React 19 conflict**: `lucide-react@0.312.0` only supports React 16-18 — updated to `^0.469.0` in `services/frontend/package.json`
- **.env.example sync**: Added 6 missing Fyers env vars (`FYERS_CLIENT_ID`, `FYERS_SECRET_KEY`, `FYERS_ACCESS_TOKEN`, `FYERS_FY_ID`, `FYERS_TOTP_KEY`, `FYERS_PIN`) referenced by docker-compose.yml

#### Fixed (Runtime)
- **Prometheus multiproc crash**: Worker `celery_app.py` imported `metrics.py` (creates Counter objects) before creating `/tmp/prometheus_multiproc/` directory — reordered imports and pre-created dir in `services/worker/Dockerfile` with `ENV PROMETHEUS_MULTIPROC_DIR`
- **UserRecord column mismatch**: `PgUserRepository._to_record()` used `row["user_id"]` but DB column is `id`; used `row.get("role")` but DB has `is_admin` boolean; used `trading_pin_hash` but column is `pin_hash` — fixed all mappings in `services/backend/src/repositories/postgres.py`

#### Files Modified (7)
- `.env.example` (added 6 Fyers vars)
- `services/worker/requirements.txt` (pandas version)
- `services/simulation/requirements.txt` (pandas version)
- `services/frontend/package.json` (lucide-react version)
- `services/worker/src/celery_app.py` (import order)
- `services/worker/Dockerfile` (prometheus dir + env)
- `services/backend/src/repositories/postgres.py` (user column mapping)

### Documentation Sync & System Flows (2026-02-23)

Comprehensive documentation audit and sync after 2 days of intensive changes (60+ files modified).

#### Updated
- **IMPLEMENTATION_STATUS.md**: Fixed 5 stale test counts (179→202, 284→300, 66→92, 6→23, 1042→1124), added Inter-Component Wiring Round 2 section
- **TECHNICAL_SPEC.md**: React 18→19, added 5-service DDD decomposition (TickEvaluationService, SignalService, FillProcessingService, StrategyLifecycleService, PositionRecoveryService)
- **DATA_FLOWS.md**: Updated date
- **system_startup_flow.md**: Added 5 comprehensive flow docs — order flow (signal→fill), tick flow (feed→strategy), daily lifecycle (6 IST phases), position snapshot/recovery (v2 format), kill switch sync (bidirectional). Marked 11 audit findings as RESOLVED.
- **docs/README.md**: Added architecture/ directory, system flows doc reference, updated enhancements entry
- **services/backend/README.md**: Test count 170→202
- **services/strategy-engine/README.md**: Test count 221→300

### Inter-Component Wiring Fixes — Round 2 (2026-02-23)

Targeted 5-agent deep review of inter-component boundaries found critical wiring bugs across order flow, position state, daily lifecycle, type boundaries, and error handling.

#### Fixed (CRITICAL)
- **C1 (orchestrator)**: `daily_orchestrator.py:219` accessed non-existent `engine._pre_trade._recent_orders` — crashes entire pre-market sequence (DB reload, risk refresh, instrument sync all skipped). Fixed to `_dup_check._recent_keys`
- **C2 (orchestrator)**: Pre-market phase had no error isolation — one failure cascaded and skipped all subsequent steps. Wrapped each step in individual try/except
- **C3 (gateway)**: `gateway.py:539` reconciliation compared `side.value == "SELL"` but OrderSide values are lowercase `"sell"` — all sell positions counted as 0 qty, reconciliation always showed wrong positions. Fixed to `side == OrderSide.SELL`
- **C4 (tick eval)**: Shared indicator/ML crash in `tick_evaluation.py` killed ALL strategies for that tick — single exception in indicator engine, regime detector, drift monitor, or anomaly detector was unrecoverable. Wrapped each component in isolated try/except
- **C5 (tick eval)**: Exit signal handling had no try/except — crash in any exit signal processing lost all pending exits for that tick. Added per-signal error isolation
- **C6 (position)**: Position snapshot missing `last_price` field — after engine restart, `total_exposure` = 0 (qty * last_price where last_price = 0). Added to snapshot serialization and recovery
- **C7 (position)**: Position snapshot missing `daily_realized_pnl` — daily loss limit bypassed after restart (counter reset to 0). Added to strategy-level snapshot and recovery

#### Files Modified (8)
- `services/strategy-engine/src/lifecycle/daily_orchestrator.py` (C1, C2)
- `services/strategy-engine/tests/test_daily_orchestrator.py` (C1 test update)
- `services/backend/src/oms/gateway.py` (C3)
- `services/strategy-engine/src/services/tick_evaluation.py` (C4, C5)
- `services/strategy-engine/src/communication/position_reporter.py` (C6, C7)
- `services/strategy-engine/src/positions/position_manager.py` (C6)
- `services/strategy-engine/src/services/position_recovery.py` (C7)

### End-to-End Deep Review & Wiring Fixes (2026-02-22)

10 CRITICAL + 8 HIGH findings from comprehensive 5-agent deep review across OMS, engine, shared packages, worker, and infrastructure.

#### Fixed (CRITICAL)
- **C1**: `gateway.py` reconciliation called non-existent `report.broker_positions.items()` -- fixed to use `report.brokers_checked`
- **C2**: Broker fill path in `gateway.py` didn't update local order state (filled_qty, avg_fill_price, status) -- added state sync + delta_qty guard
- **C3**: `_listen_for_order_updates` called `self._lifecycle.transition()` without null check -- added `if self._lifecycle:` guards
- **C4**: `AlgoRegistryValidator` never wired in `main.py` -- SEBI algo_id validation was completely disabled. Added lazy import + try/except wiring
- **C5**: `cancel_order()` hardcoded `from_state=OrderStatus.SUBMITTED` -- fixed to capture `prev_status` before mutation
- **C6**: `signal_service.py:110` used `snap.realized_pnl` (non-existent field) -- fixed to `snap.total_realized_pnl`
- **C7**: `auto_rectifier.py` SyntheticFill used `fill_price: Any = 0` (int) -- fixed to `Decimal("0")` to prevent TypeError with Decimal math
- **C8**: `grpc_tick_consumer.py` `_stream_active` never set to True -- heartbeat watchdog permanently disabled. Added True/False transitions on stream lifecycle
- **C9**: `historical_writer.py` read `"ts"/"seq"/"broker"` but dispatcher sends `"t"/"q"/"b"` -- fixed key names to match dispatcher
- **C10**: `db.py` and `maintenance_tasks.py` passed `postgresql+asyncpg://` DSN to asyncpg (invalid) -- stripped SQLAlchemy dialect prefix

#### Fixed (HIGH)
- **H1**: Derivative detection `"CE" in symbol` matched equities like "ICEMEN" -- fixed to `symbol.endswith("CE")`
- **H2**: `RiskLayer3._daily_count` incremented inside `check()` even on downstream rejections -- moved to `gateway.submit_order()` after all guards pass
- **H4**: `KillSwitchSync` never wired in engine `main.py` -- engine silently ignored OMS kill switch events. Added instantiation + start_listener + shutdown
- **H5**: Partial fills that reduce but don't close a position never recorded PnL -- added `position_partial` detection alongside `position_closed`
- **H6**: Position snapshot Redis TTL was 30s (expired between reporter intervals) -- increased to 300s
- **H7**: RSI indicator used Cutler's smoothing (SMA-based) instead of Wilder's -- reimplemented with iterative exponential smoothing
- **H8**: 4/8 builtin strategies (ema_crossover, momentum_intraday, mean_reversion, ml_signal) bypassed shared indicator cache -- added `self._indicator_state or` fallback pattern

#### Files Modified (19)
- `services/backend/src/oms/gateway.py` (C1-C5, H1, H2)
- `services/backend/src/main.py` (C4)
- `services/backend/src/oms/guards/risk_layer3.py` (H2)
- `services/backend/tests/test_oms.py` (H2 test update)
- `services/strategy-engine/src/main.py` (H4)
- `services/strategy-engine/src/services/signal_service.py` (C6)
- `services/strategy-engine/src/services/fill_processing.py` (H5)
- `services/strategy-engine/src/positions/auto_rectifier.py` (C7)
- `services/strategy-engine/src/communication/grpc_tick_consumer.py` (C8)
- `services/strategy-engine/src/communication/position_reporter.py` (H6)
- `services/worker/src/db.py` (C10)
- `services/worker/src/tasks/historical_writer.py` (C9)
- `services/worker/src/tasks/maintenance_tasks.py` (C10)
- `packages/chetak-strategies/src/chetak_strategies/indicators/builtin.py` (H7)
- `packages/chetak-strategies/src/chetak_strategies/builtin/ema_crossover.py` (H8)
- `packages/chetak-strategies/src/chetak_strategies/builtin/momentum_intraday.py` (H8)
- `packages/chetak-strategies/src/chetak_strategies/builtin/mean_reversion.py` (H8)
- `packages/chetak-strategies/src/chetak_strategies/builtin/ml_signal.py` (H8)

### Critical Bug Fixes from Open Items Review (2026-02-22)

#### Fixed (CRITICAL)
- **Eager `py_vollib_vectorized` import**: Moved module-level `import py_vollib_vectorized` in `chetak-analytics-common/options/greeks.py` to inside method bodies. The eager import crashed entire test suites when the optional dependency was missing, cascading through `__init__.py` lazy loader.
- **Feed adapter `self._redis` undefined**: Added `self._redis = None` initialization to `BrokerAdapterBase.__init__()` and `set_redis()` setter method. Zerodha and Shoonya adapters referenced `self._redis` in `_on_order_update()` but it was never initialized — caused `AttributeError` on broker order updates.

#### Fixed (Medium)
- **CanonicalSymbolMapper `KEYS *`**: Replaced blocking `r.keys("instruments:*")` with non-blocking `r.scan_iter(match="instruments:*", count=200)` in `oms/symbols/mapper.py`. The `KEYS` command blocks Redis with O(N) scan on every cache hydration — dangerous in production with thousands of instruments.
- **MarginSimulator float arithmetic**: Rewrote `oms/risk/margin_simulator.py` to use `Decimal` throughout for all money calculations (margin, exposure, avg_price). Added configurable `naked_margin_pct` and `spread_margin_reduction` constructor params. Fixed brittle derivative detection (was checking for `"24"` in symbol, now uses `endswith("CE")`/`endswith("PE")`).
- **Unsubscribe RPC missing from proto**: Added `UnsubscribeRequest`, `UnsubscribeResponse` messages and `Unsubscribe` RPC to `proto/marketdata/v1/tick_service.proto`. Feed processor had `unsubscribe()` method but no corresponding proto definition.
- **Orphaned `strategy.events` Kafka topic**: Removed from `docker-compose.yml` herald-init. No producer or consumer exists for this topic — it was provisioned but never implemented.

#### Activated (Previously Unwired)
- **`start_config_listener()` wired into main.py**: Config hot-reload via Redis pub/sub channel `config:strategy_updated` was fully implemented in engine.py (with bounds validation for max_position_size, base_capital, max_drawdown_limit, target_risk_pct) but never called. Now activated in `main.py` startup sequence after strategy deployment.

#### Removed (Stale Docs)
- **6 duplicate docs removed from `docs/design/`**: Deleted `architecture_feed_failover.md`, `architecture_oms_rectification.md`, `architecture_symbol_mapping.md`, `architecture_symbol_subscription.md`, `options_trading_framework.md`, `options_volatility_analysis.md` — canonical copies exist in `docs/architecture/`.
- **Updated `system_startup_flow.md`**: Marked item #19 (Config Hot Reload validation) as RESOLVED — now properly wired and activated.

#### Files Modified (8)
- `packages/chetak-analytics-common/src/chetak_analytics_common/options/greeks.py`
- `services/feed-processor/src/broker_adapters/base.py`
- `services/backend/src/oms/symbols/mapper.py`
- `services/backend/src/oms/risk/margin_simulator.py`
- `proto/marketdata/v1/tick_service.proto`
- `infrastructure/docker/docker-compose.yml`
- `services/strategy-engine/src/engine.py`
- `docs/architecture/system_startup_flow.md`

#### Files Removed (6)
- `docs/design/architecture_feed_failover.md` (duplicate of `docs/architecture/`)
- `docs/design/architecture_oms_rectification.md` (duplicate)
- `docs/design/architecture_symbol_mapping.md` (duplicate)
- `docs/design/architecture_symbol_subscription.md` (duplicate)
- `docs/design/options_trading_framework.md` (duplicate)
- `docs/design/options_volatility_analysis.md` (duplicate)

### Deferred Major Version Upgrades (2026-02-22)

#### Changed (Frontend)
- **React 18 -> 19**: Bumped `react`, `react-dom`, `@types/react`, `@types/react-dom` to ^19.0.0. Removed `forwardRef` wrappers from `Button.tsx`, `Input.tsx`, `Select.tsx` — ref is now a regular prop in React 19.
- **Zustand 4 -> 5**: Bumped to ^5.0.0. No code changes — 9 stores use basic `create()` API.
- **Vitest 1 -> 3**: Bumped to ^3.0.0. No code changes — 21 test files use standard APIs.
- **Vite 5 -> 6**: Bumped to ^6.0.0. No code changes — standard `defineConfig` + `loadEnv` config.
- **TailwindCSS 3 -> 4**: Bumped to ^4.0.0. Added `@tailwindcss/postcss` (PostCSS plugin separated in v4). Updated `postcss.config.js` to use `@tailwindcss/postcss`. Updated `index.css`: `@tailwind` directives replaced with `@import "tailwindcss"` + `@config` directive.
- **@testing-library/react 14 -> 16**: Bumped for React 19 compatibility.
- **@testing-library/dom 9 -> 10**: Bumped for React 19 compatibility.
- **@vitejs/plugin-react 4.2 -> 4.3**: Bumped for Vite 6 compatibility.
- **PinChallenge callback ref**: Fixed `(el) => (inputRefs.current[index] = el)` to use braces — React 19 callback refs must return void, not the assigned value.

#### Changed (Python)
- **NumPy 1.26 -> 2.0**: Updated `numpy==1.26.4` to `numpy>=2.0.0,<3` in strategy-engine, simulation, and worker requirements. Zero deprecated API usage in codebase (no `np.bool`, `np.int`, `np.float`, `np.distutils`, etc.).
- **Numba 0.59 -> 0.60**: Updated `numba==0.59.0` to `numba>=0.60.0,<0.61` in strategy-engine and simulation requirements. Optional with graceful `try/except ImportError` fallback.

#### Files Modified (12)
- `services/frontend/package.json` (dependency bumps + @tailwindcss/postcss)
- `services/frontend/src/components/ui/Button.tsx` (forwardRef removal)
- `services/frontend/src/components/ui/Input.tsx` (forwardRef removal)
- `services/frontend/src/components/ui/Select.tsx` (forwardRef removal)
- `services/frontend/src/components/forms/PinChallenge.tsx` (callback ref fix)
- `services/frontend/src/index.css` (TailwindCSS v4 CSS-first import)
- `services/frontend/postcss.config.js` (@tailwindcss/postcss plugin)
- `services/strategy-engine/requirements.txt` (numpy, numba)
- `services/simulation/requirements.txt` (numpy, numba)
- `services/worker/requirements.txt` (numpy)
- `CHANGELOG.md`, `docs/design/IMPLEMENTATION_STATUS.md`

### Context7 Library Audit Fixes (2026-02-22)

#### Fixed (HIGH)
- **Prometheus multiprocess mode**: Celery prefork workers now correctly aggregate metrics. Added `multiprocess_mode="livesum"` to Gauge, `MultiProcessCollector` registry in metrics server, `mark_process_dead()` on worker shutdown, `PROMETHEUS_MULTIPROC_DIR` env in docker-compose.
- **Zod version pin**: Fixed `"zod": "^4.3.6"` (non-existent) → `"^3.23.8"` in frontend `package.json`.

#### Fixed (MEDIUM)
- **OpenTelemetry asyncpg instrumentation**: Added `instrument_asyncpg()` to shared tracing module and wired into backend startup. DB queries now traced.
- **OpenTelemetry BatchSpanProcessor tuning**: Increased `max_queue_size` from 512 → 2048, `max_export_batch_size` → 512 in both shared and backend tracing. Prevents silent span drops under high-throughput tick processing.
- **OpenTelemetry TracerProvider shutdown**: Added `shutdown_tracing()` to shared and backend tracing modules. Wired into backend lifespan, strategy-engine finally block, and worker shutdown signal. Spans near exit are now flushed.
- **structlog deprecation**: Removed deprecated `context_class=dict` from `structlog.configure()`. Added `PositionalArgumentsFormatter` for stdlib %-style log compatibility.

#### Fixed (LOW)
- **gRPC keepalive**: Added `keepalive_permit_without_calls=1` to both feed-processor server and strategy-engine client channel options. Prevents idle connection kills between market hours.
- **Backend grpc.txt alignment**: Pinned `grpcio>=1.68.0,<1.69` and `protobuf>=5.29.0,<6` (was loose `>=1.60.0`). Removed `grpcio-tools` (belongs in codegen-only requirements).
- **SQLAlchemy pool config**: Added `pool_size=10, max_overflow=5, pool_timeout=30, pool_recycle=1800` to projection and compliance worker `create_async_engine()` calls.
- **Vite loadEnv**: Switched from `process.env` to `loadEnv(mode, ...)` in `vite.config.ts` for proper `.env.development`/`.env.production` support.

#### Files Modified (16)
- `services/worker/src/metrics.py`, `metrics_server.py`, `celery_app.py`
- `infrastructure/docker/docker-compose.yml`
- `services/frontend/package.json`, `vite.config.ts`
- `packages/chetak-config-common/src/chetak_config_common/tracing.py`, `logging.py`
- `services/backend/src/core/tracing.py`, `main.py`, `requirements/grpc.txt`
- `services/strategy-engine/src/main.py`, `communication/grpc_tick_consumer.py`
- `services/feed-processor/src/grpc/grpc_service.py`
- `services/worker/src/projections/projection_worker.py`, `compliance/compliance_worker.py`

### DDD Refactoring R-1, R-2, R-6 (2026-02-22)

#### Changed (Architecture)
- **R-6: OrderStatus/OrderState merge**: Deleted duplicate `OrderState` enum from `order_lifecycle.py`. All lifecycle transitions now use `OrderStatus` (from `oms/models.py`). Eliminated fragile `OrderState(local_order.status.value)` conversions in gateway.py.
- **R-1: Engine decomposition**: Extracted 5 application services from `engine.py` (1145→~400 lines): `TickEvaluationService`, `SignalService`, `FillProcessingService`, `StrategyLifecycleService`, `PositionRecoveryService`. Engine retains all instance variables and public API; services share mutable state via dict references.

#### Changed (Risk Layer Unification)
- **R-2: Unified duplicate detection**: `DuplicateOrderCheck` in chetak-risk-common now supports configurable key composition (`include_strategy_id`, `include_quantity`). Both `PreTradeValidator` (engine) and `RiskLayer3` (OMS) delegate to the shared implementation instead of maintaining separate dict-based clocks.
- **R-2: Shared LotSizeCheck & CircuitLimitCheck**: Moved from local classes in `risk_layer3.py` to registered checks in chetak-risk-common. Both use `RiskContext.metadata` for parameters. RiskPipelineGuard excludes them by default (already handled by RiskLayer3).

#### Added
- `services/strategy-engine/src/services/` — 5 new application service files + `__init__.py`
- `packages/chetak-risk-common/tests/test_checks.py` — 17 new tests for configurable duplicate check, LotSizeCheck, CircuitLimitCheck

#### Test Impact
- Risk Common: 6 → 23 (+17 new tests)
- All 13 suites: zero regressions

### Power Enhancements E1-E6: Production Infrastructure (2026-02-22)

#### Added (Backend OMS)
- **E1: Broker Rate Limiter** (`oms/guards/broker_rate_limiter.py`): Token-bucket per-broker rate limiting with per-second and per-minute windows. Default limits for fyers (8/s, 200/min), zerodha (3/s, 100/min), shoonya (5/s, 150/min), upstox (5/s, 150/min). Wired into `submit_order()` guard chain after wash trade check. 14 tests.
- **E2: Fill Quality Scorer** (`oms/monitoring/fill_quality.py`): Rolling window fill quality analysis per broker+symbol. Composite score (40% fill rate, 30% slippage, 30% latency) with degraded broker detection. Wired into `fill_tracker.record_fill()`. 9 tests.

#### Added (Shared Packages -- chetak-strategies)
- **E3: Market Regime Detector** (`regime/detector.py`): ATR ratio + ADX + price-vs-MA regime classification (LOW_VOL_RANGE, HIGH_VOL_RANGE, TRENDING_UP, TRENDING_DOWN, CRISIS). Pure math, zero infra imports (QCLAW Logic). 13 tests.
- **E6: Correlation Risk Monitor** (`risk/correlation_monitor.py`): Cross-strategy position correlation tracker using rolling Pearson correlation on return series. Penalty multiplier (0.3-1.0) and concentration warnings. Pure math, zero infra imports (QCLAW Logic). 13 tests.

#### Added (Strategy Engine)
- **E4: Performance Persistence** (`analytics/performance_store.py`): Redis-backed PerformanceTracker survival across restarts. Daily snapshots + daily_returns arrays with 90-day TTL. Restore on boot, save at EOD/post-market. 8 tests.
- **E5: Trade Journal Extensions** (`analytics/trade_journal.py`): Added `flush_to_redis()` for Redis stream persistence and `reset_daily()` for daily cleanup. 8 tests.

#### Changed (Engine Wiring)
- **Regime-aware position sizing**: Crisis → 50% reduction, High Vol → 75% reduction in `_handle_signal()`
- **Correlation penalty**: Max cross-symbol correlation penalty applied as quantity multiplier in `_handle_signal()`
- **DailyOrchestrator integration**: Pre-market resets regime detector + correlation monitor; EOD saves performance snapshots; post-market flushes trade journal + saves performance data

#### Metrics Added
- `oms_broker_rate_limited_total{broker}` -- Counter for rate-limited orders
- `oms_fill_quality_score{broker,symbol}` -- Gauge for fill quality composite score
- `oms_fill_quality_degraded_total` -- Counter for degraded broker detections

#### Test Impact
- Backend: 179 → 202 (+23 new tests)
- Strategy Engine: 284 → 300 (+16 new tests)
- Chetak Strategies: 66 → 92 (+26 new tests)
- **Total: 65 new tests, 0 regressions**

### Antigravity Audit: Phases 8-12 Code Review & Fix (2026-02-22)

#### Fixed (Backend OMS)
- **Lazy MarginSimulator import**: `MarginSimulator` now uses try/except import in `gateway.py.__init__` — prevents crash if scipy/numpy missing
- **Decimal fill prices**: `_listen_for_order_updates()` now uses `Decimal(str(...))` for all broker fill prices (was `float()`)
- **Guard chain ordering**: `quantity > 0` check moved before O(N) wash trade check in `submit_order()`
- **Fill tracker null check**: `_listen_for_order_updates()` now checks `self._fill_tracker` before calling `record_fill()`
- **Wash trade status comparison**: Fixed uppercase string comparison (`"FILLED"`) to `OrderStatus` enum (`OrderStatus.FILLED`)
- **Wrong import path**: `chetak_models.orders` → `chetak_models.order` in `gateway.py`
- **Derivative detection**: Removed brittle `"24" in request.symbol` — now checks only `"CE"` or `"PE"` in symbol
- **MarginSimulator null guard**: `hasattr(self, "_margin_simulator")` → `self._margin_simulator is not None`

#### Fixed (Shared Packages)
- **Lazy analytics imports**: `chetak_analytics_common/__init__.py` — `VectorizedGreeksCalculator` and `GreeksResult` now use `__getattr__` lazy import (was eager, crashed if `py_vollib_vectorized` missing)
- **Lazy risk imports**: `strategy-engine/risk/__init__.py` — `VolatilitySurface` now uses `__getattr__` lazy import (was eager, crashed if `scipy` missing)
- **OrderBookView init**: Fixed `super().__init__("OrderBookView")` → `super().__init__("OrderBookView", redis_client)` — idempotency guard was broken

#### Fixed (Tests)
- **Projection test mocks**: Added `r.exists = AsyncMock(return_value=0)` and `r.setex = AsyncMock()` to `TestOrderBookView` and `TestPositionView` fixtures — idempotency guard was skipping all events
- **DailyOrchestrator test**: Added `engine._identity_service = AsyncMock()` to mock engine; set `halt_reason = "eod"` for safe-reason filtering

#### Audit Findings (not yet fixed — low priority)
- `CanonicalSymbolMapper` uses `KEYS *` pattern (O(N) blocking in production Redis)
- MarginSimulator uses all-float arithmetic (should be Decimal for money)
- MarginSimulator hardcodes 15% margin rate
- `options/greeks.py` has unused `import py_vollib_vectorized` at line 1
- Feed processor adapters: `self._redis` never defined on zerodha/shoonya adapters
- `UnsubscribeRequest` RPC doesn't exist in proto (grpc_feed_adapter.py references it)
- Proto enum default value inversion: `MODE_L1_QUOTE = 0` means omitted mode = L1 (should be L2)
- 19 architecture docs have duplicates between `docs/architecture/` and `docs/design/`
- `system_startup_flow.md` lists bugs already fixed as current findings

### System Audit: Phase 5-7 — Design Enhancements & Integration Wiring (2026-02-21)

#### Added (chetak-infra-common)
- **`identity_service.py`**: Centralized broker token leasing, proactive refresh (60min before expiry), rate-limit protection via per-broker asyncio locks, Redis-backed session persistence
- **`instrument_sync.py`**: Daily MDaaS pipeline — multi-broker instrument sync → normalize → Redis Hash with 2-day TTL + Pub/Sub update notifications
- **`kafka_config.py`**: Topic-class-aware producer/consumer config factory (TICKS: acks=1/LZ4, ORDERS: acks=all/strict ordering, EVENTS: acks=all/LZ4/batched)
- **`precision.py`**: Decimal financial math utilities — `to_money()`, `pnl_diff()`, `safe_divide()`, `bps()` with proper quantization (2dp for INR)

#### Added (chetak-models)
- **`MarketCalendar` ABC**: Abstract base class with `is_trading_day()`, `is_market_hours()`, `get_timezone()`, `next_trading_day()`, `prev_trading_day()`
- **`USMarketCalendar`**: NYSE/NASDAQ hours (09:30-16:00 ET) + 2025-2026 US federal holidays
- **`CryptoCalendar`**: 24/7/365 calendar with UTC midnight session boundaries
- `IndianMarketCalendar` now extends `MarketCalendar` ABC (backward-compatible)

#### Added (strategy-engine)
- **`auto_rectifier.py`**: Position auto-rectification — detects broker-internal discrepancies, sets strategy to SAFE_MODE, injects synthetic fills, logs to `engine:rectification_log` Redis stream
- **gRPC heartbeat watchdog**: Detects silent feed failures within 5s, triggers automatic reconnect. Exposes `last_tick_age_ms` monitoring property

#### Changed (Integration Wiring — Phase 7)
- **`engine.py`**: `IdentityService` and `PositionRectifier` instantiated in `__init__`; precision imports wired
- **`daily_orchestrator.py`**: Accepts `MarketCalendar` param (defaults to `IndianMarketCalendar`), starts/stops `IdentityService` in pre-market/post-market, runs `InstrumentSyncer` daily in pre-market, runs `PositionRectifier` post-market
- **`kafka_producer.py`**: `KafkaEventProducer` now uses `make_producer_config(EVENTS)` for topic-class-aware settings
- **`position_manager.py`**: `_to_decimal()` now delegates to `to_money()` from `precision.py`
- **`chetak_infra_common/__init__.py`**: All new modules exported

### System Audit: Phase 4b — Critical Logic Flaw Fixes (2026-02-21)

#### Fixed (Strategy Engine)
- **#7 Load Shedding**: `mark_to_market()` now called on last tick per symbol during load shed
- **#8 Exit + Re-entry**: Exit signals collected first to prevent same-tick re-entry
- **#10 Emergency Squareoff**: Engine locked via `halt_engine()` on timeout/error
- **#11 Fill DLQ**: Failed fills persisted to `engine:fill_dlq` Redis stream (never silently discarded)
- **#13 Drawdown**: Now includes unrealized PnL in drawdown calculation
- **#19 Config Hot Reload**: Bounds-checking for dangerous parameters before applying
- **#20 Shutdown Fill Race**: 5-second grace period drains fill queue before strategy shutdown

#### Fixed (Backend OMS)
- **#9 Idempotency Leak**: Replaced `dict` with TTL-aware `OrderedDict` (24h auto-eviction)
- **#14 Reconciliation**: Aggregated filled orders by symbol into net positions

#### Fixed (Daily Orchestrator)
- **#12 Kill Switch**: Only auto-clears `system:shutdown`/`eod` halts; risk-based halts persist

#### Changed (Kill Switch)
- Added `halt_reason` persistence and `strategy_halt_reason()` property for conditional auto-reset

### Functional Correctness Audit — PnL and Slippage Fixes (2026-02-21)

#### Fixed (Strategy Engine)
- **PositionManager Kelly Sizing**: Fixed stagnation issue where `_win_count` and `_loss_count` were not being updated upon closing positions.

#### Fixed (Backend)
- **OMS FillTracker**: Added order side validation to pass `is_buy` parameter when recording fills, ensuring accurate slippage computation.

#### Fixed (Shared/Analytics)
- **fill_math.py**: `slippage_bps` function now correctly negates execution differences for SELL/SHORT orders (where lower prices signify worse execution) via new `is_buy` parameter. Added comprehensive Pytest suite covering all buy/sell permutations.

### Platform Audit #4 — Doc Hardening (2026-02-21)

#### Fixed
- **IMPLEMENTATION_STATUS.md**: Added 3 missing package test suites (config-common 51, infra-common 17, analytics-common 51), fixed stale header counts (554→530, 98→218, 921→1040), corrected "10-topic" → "11-topic" reference, fixed strategies How to Run comment (65→66)
- **README.md**: Updated pod count (10→11), added Pod 11 telegram-bot to pod table, corrected test counts (backend 179, strategy-engine 284, total 1040), removed stale `--ignore=tests/integration`
- **CLAUDE.md**: Clarified test total (971 unit/package + 69 integration = 1040)
- **MEMORY.md**: Updated total test count (971→1040), added `start_config_listener()` dead code and `strategy.events` orphaned topic to Known Remaining Gaps, marked README.md deferred fix as complete

#### Findings (deferred)
- `start_config_listener()` in engine.py:897 — fully implemented but never called (strategy config hot-reload is wired but not activated)
- `strategy.events` Kafka topic provisioned in docker-compose but no code produces/consumes it
- QCLAW hook regex matches adapter files (false-positive on legitimate infra imports in `oms/adapters/`)

### DailyOrchestrator Phase Handlers (2026-02-21)

#### Added
- **`_pre_market()` (06:00 IST)**: Resets all daily state (EOD handler, portfolio, health monitor, performance tracker, kill switch, ML monitors, indicator cache, duplicate tracker), reloads strategies & risk policies from DB with hot-swap (deploy new, undeploy removed), refreshes fundamental data cache
- **`_pre_open()` (09:10 IST)**: Warms up all deployed strategies with historical candles via `WarmupManager`, updates tick subscriptions for symbol changes, runs position recovery
- **`_market_open()` (09:15 IST)**: Activates all strategies (sets state to ACTIVE), sends kill switch heartbeat
- **`_eod()` (15:15 IST)**: Records daily PnL per strategy for Sharpe ratio calculation BEFORE squareoff, then executes position squareoff
- **`_post_market()` (15:30 IST)**: Deactivates all strategies (PAUSED), stops tick consumer, publishes daily performance report to Redis (7-day TTL)
- **`_overnight()` (22:00 IST)**: Logs daily summary (total trades, PnL), clears shared indicator buffers for fresh day
- **`_publish_lifecycle_event()`**: Now publishes phase-change events to Kafka via `KafkaEventProducer` (was logging-only)
- **`_sync_strategies()` helper**: Hot-swaps strategies by diffing DB configs vs deployed set
- **`IndicatorEngine.reset()`**: Clears all per-symbol indicator state for fresh trading day
- **`HealthMonitor.reset_daily()`**: Resets restart counts, error counts, and cooldown timers for all strategies
- **`engine._kafka_producer`**: Kafka producer stored on engine for orchestrator access; set by `main.py` after creation
- **24 new tests** in `test_daily_orchestrator.py` covering all phase handlers, DB reload, risk policy refresh, kill switch resume, tick subscription, Kafka publish, error resilience

#### Changed
- Strategy engine test count: 260 → 284

### First-Run Bootstrap Script (2026-02-21)

#### Added
- **`scripts/bootstrap.sh`**: Idempotent first-run setup script — sets admin password (bcrypt via forge container), seeds 8 strategies (7 active + 1 ML inactive), 8 instruments (2 index + 6 equity), synthetic OHLCV market data (30 days), and Redis symbol-broker mappings. Supports `--password`, `--skip-market-data`, `--days N` flags. Falls back to `docker exec` when host tools unavailable.

#### Changed
- **CLAUDE.md**: Added bootstrap command to Key Commands section

### Remaining Audit Fixes — 11 Findings Resolved (2026-02-21)

#### Fixed (Backend — High)
- **PARTIAL → REJECTED transition**: `_VALID_TRANSITIONS` now allows `PARTIAL → REJECTED` (broker can reject partially-filled orders, e.g. margin call)

#### Fixed (Strategy Engine — High)
- **Rate limiter silently drops orders**: `_handle_signal()` and `publish_order()` now check `publish_order()` return value; rejected orders increment `SIGNALS_REJECTED` with `reason=publish_failed`

#### Fixed (Strategy Engine — Medium)
- **PreTradeValidator quantity check**: Added `_check_quantity()` — rejects `quantity <= 0` before round-trip to OMS
- **Protobuf timestamp edge case**: `grpc_tick_consumer.py` now checks `exchange_ts.nanos > 0` in addition to `seconds > 0`
- **`_stamp_algo_id` SEBI gap**: When strategy config is None, orders with empty `algo_id` are stamped `LEGACY_MANUAL` (matches OMS convention)
- **Paper mode zero fill price**: `_simulate_fill()` rejects orders with `price <= 0` (prevents division-by-zero in slippage)
- **EOD cancel verification**: Cancel request logging now notes verification happens via ack channel

#### Fixed (Strategy Engine — Low)
- **Fill timestamp validation**: `_process_fills()` warns on fills with timestamps >5s in future or >60s stale
- **AdaptiveSizer drawdown clamp**: `current_drawdown_pct` clamped to [0, 100] at top of `compute()`
- **Signal.price comment**: Added clarifying comment that signal.price divergence from tick.price is intentional

#### Improved (Strategy Engine — Startup)
- **After-hours startup logging**: `main.py` logs detected market phase at startup with clear message for post-market/overnight starts
- **Phase transition prominence**: `daily_orchestrator.py` logs phase transitions at WARNING level with `===` markers; initializes phase on startup

#### Added (Tests)
- 5 new backend tests: OrderState PARTIAL→REJECTED/FILLED/CANCELLED transitions, invalid transition, explicit set membership
- 3 new strategy-engine tests: zero quantity, negative quantity, valid quantity
- Backend total: 174 → 179, Strategy Engine total: 257 → 260

### Functional Correctness Audit — 9 Critical/High Bug Fixes (2026-02-21)

#### Fixed (Strategy Engine — Critical)
- **Load shedding**: Was dropping oldest ticks (stale data processed, newest dropped); now drains queue to 10 keeping newest ticks
- **PnL recording**: Used `fill.quantity` instead of `close_qty` on position flips (overstated PnL); now uses pre-fill `before_qty` and `before_side` for correct close PnL. Also records flipped positions in performance tracker (were silently missed).
- **ML penalty validation**: `drift_penalty`/`anomaly_penalty` could be NaN or out-of-range; now clamped to [0, 1] with NaN→0.0

#### Fixed (Strategy Engine — High)
- **EOD squareoff risk bypass**: EOD close orders were rejected by pre-trade risk checks leaving positions open overnight; orders tagged `eod_squareoff` now skip pre-trade validation

#### Fixed (Backend — Critical)
- **gateway.py fill_price Decimal**: `record_fill()` passed unconverted `fill_price` (float) to FillTracker instead of `d_fill_price` (Decimal); now passes `d_fill_price` and `d_fees`
- **gateway.py quantity validation**: Guard chain missing `quantity > 0` check; zero/negative quantity orders now rejected before broker routing

#### Fixed (Backend — High)
- **redis_order_subscriber.py**: Missing required field validation; `KeyError` on malformed messages silently dropped orders. Now validates `strategy_id`, `symbol`, `side`, `quantity`, `price` presence before construction.
- **risk_layer3.py**: No check for `quantity <= 0`; zero-quantity orders passed all risk checks. Now rejects with `invalid_quantity`.

#### Fixed (Shared — Medium)
- **Signal.confidence**: Was unbounded (could be >1.0 or negative); now clamped to [0, 1] in constructor

#### Added (Tests)
- 4 new backend tests: quantity validation (2), RiskLayer3 zero-qty, fill Decimal pass-through
- 1 new strategies test: Signal confidence clamp
- Backend total: 170 → 174, Strategies total: 65 → 66

### ML Pipeline Phase 1 — Drift Detection, Adaptive Sizing, Anomaly Guard (2026-02-21)

#### Added (Strategy Engine — ML)
- **`drift_monitor.py`**: Live PSI-based feature drift detection against training reference distribution. Returns penalty multiplier (1.0=stable, 0.5=warning, 0.1=severe). Emits `engine_ml_feature_drift_psi` Prometheus gauge per feature.
- **`anomaly_detector.py`**: Mahalanobis-distance outlier detection on feature vectors. Rolling covariance from last 1000 observations, dimensionality-aware threshold (chi-squared 99th percentile). Emits `engine_anomalies_detected_total` counter.
- **`adaptive_sizer.py`**: Three-component position sizing — half-Kelly fraction, inverse-ATR volatility scaling, drawdown brake (linear 1.0→0.1). Takes most conservative of all three signals.

#### Added (Strategy Engine — Metrics)
- `ML_FEATURE_DRIFT` gauge (`engine_ml_feature_drift_psi`) — PSI per feature (0=stable, >0.25=critical)
- `ANOMALIES_DETECTED` counter (`engine_anomalies_detected_total`) — anomalous feature vectors flagged

#### Added (Tests)
- 36 new tests: `test_drift_monitor.py` (9), `test_adaptive_sizer.py` (18), `test_anomaly_detector.py` (9)
- Strategy engine total: 221 → 257 tests

### Operations — CQRS Activation, Grafana Dashboards, CI Docker Build (2026-02-20)

#### Fixed (Monitoring)
- **chetak-overview.json**: Fixed metric name `oms_fill_latency_seconds` → `oms_order_fill_latency_seconds` (panel 6 was broken)

#### Added (Monitoring)
- **chetak-order-flow.json**: 12-panel dashboard — order submit/fill/reject rates, latency waterfall (p50/p95/p99), phase latency, slippage distribution, risk check failures, daily stats
- **chetak-strategy-risk.json**: 13-panel dashboard — per-strategy signals, eval latency, P&L, drawdown, exposure, ML inference, rate limits, kill switch events
- **chetak-feed-pipeline.json**: 11-panel dashboard — tick throughput, processing latency, dispatch paths (gRPC/Kafka/Redis), backpressure, sequence integrity, broker health
- **chetak-workers.json**: 12-panel dashboard — Celery task rates, TimescaleDB writes, ML training duration, batch sizes, simulation activity, worker resource usage

#### Fixed (Infrastructure)
- **docker-compose.yml**: Added `forge-init` dependency to scribe service — ensures DB migrations run before projection consumer starts
- **chetak-projections**: Added missing `projections/__init__.py` — fixes import errors when projection worker loads views

#### Added (CI/CD)
- **docker-build job**: New CI step that builds deps-base + all 6 service images on master push (runs after all tests pass). Uses Docker Buildx with inline cache.

### Domain Analysis P2/P3 — Bounded Context Hardening (2026-02-19)

#### Added (Shared Packages)
- **`GlobalHaltProtocol`** (`chetak-models/kill_switch.py`): Runtime-checkable Protocol for kill switch shared contract. Engine KillSwitch gets `is_active` property alias.
- **`fill_math.py`** (`chetak-analytics-common`): 5 pure Decimal functions extracted from FillTracker + PositionManager — `weighted_avg_price`, `update_avg_price`, `slippage_bps`, `realized_pnl`, `unrealized_pnl`.

#### Changed (Backend)
- **FillTracker**: Uses shared `weighted_avg_price()` and `slippage_bps()` from chetak-analytics-common (replaces inline Decimal arithmetic).

#### Changed (Strategy Engine)
- **PositionManager**: Uses shared `update_avg_price()`, `realized_pnl()`, `unrealized_pnl()` from chetak-analytics-common (replaces inline Decimal arithmetic).
- **KillSwitch**: Added `is_active` property (alias for `is_engine_halted()`) — satisfies `GlobalHaltProtocol`.

#### Removed (chetak-config-common)
- **Metrics factory functions**: Removed 6 dead `create_*` functions (`create_tick_counter`, `create_tick_latency`, etc.) — never adopted, naming scheme conflicted with established per-service conventions. Kept `TICK_LATENCY_BUCKETS`, `ORDER_LATENCY_BUCKETS`, `API_LATENCY_BUCKETS` constants.

#### Tests
- chetak-analytics-common: 28 → 51 (+23 fill_math tests)
- Backend: 170 (no change, zero regressions)
- Strategy Engine: 221 (no change, zero regressions)
- All 872+ tests passing, zero regressions

### Deferred Architecture Items — Full Implementation (2026-02-19)

#### Changed (Models — HIGH, foundational)
- **OrderFill.fill_price**: Migrated `float` → `Decimal` across entire codebase (chetak-models, backend, strategy-engine, simulation)
- **OrderRequest.price/stop_loss/target**: Migrated `float` → `Decimal` with backward-compatible `float | Decimal` input
- **SlippageMonitor**: All BPS arithmetic now uses `Decimal`; `float()` only at Prometheus metric boundary

#### Added (Strategy Engine — HIGH)
- **Position Recovery v2**: Enriched Redis snapshot format with per-position detail (entries, Decimal prices as strings, schema version). `PositionManager.restore_positions()` rebuilds full state from v2 snapshots. Engine `_recover_positions()` handles v1 (metadata-only, logs warning) and v2 (full restore).

#### Added (Backend — MEDIUM)
- **RiskPipelineGuard**: Adapter wrapping `chetak-risk-common` RiskPipeline into OMS guard chain (runs after RiskLayer3). Excludes duplicate/max-value/daily-limit checks already covered by RiskLayer3. Only `position_concentration` active by default.

#### Added (Cross-Service — MEDIUM)
- **Kill Switch Sync**: Bidirectional OMS ↔ Engine kill switch synchronization via Redis pub/sub channel `killswitch:state`
  - `KillSwitchSyncMessage` + `KillSwitchSource` shared model in chetak-models
  - OMS: `KillSwitchBroadcaster` (sync callback → async publish) + `KillSwitchSubscriber` (listens for ENGINE events)
  - Engine: `KillSwitchSync` (broadcast ENGINE events + listen for OMS events)
  - Each side ignores own events to prevent feedback loops
  - OMS `KillSwitch` now accepts `on_state_change` callback (pure Logic layer, no infra imports)

#### Tests
- Backend: 162 → 170 (+4 RiskPipelineGuard, +4 KillSwitch callback)
- Strategy Engine: 214 → 221 (+4 position restore, +3 KillSwitchSyncMessage)
- chetak-models: 5 (includes KillSwitchSyncMessage tests)
- All 849+ tests passing, zero regressions

### Platform Audit #3 — Code & Doc Hardening (2026-02-19)

#### Fixed (Strategy Engine — CRITICAL)
- **engine.py**: Fixed float/Decimal TypeError in PnL calculation — `Position.avg_entry_price` (Decimal) mixed with `OrderFill.fill_price` (float) raised TypeError on every position close; now converts entry_price via `float()`
- **engine.py**: Wrapped fill processing in try/except — single exception previously killed `_process_fills` task permanently, making engine deaf to all fills
- **order_publisher.py**: Paper mode fill queue now uses `await asyncio.wait_for(put(), timeout=...)` with FILLS_BACKPRESSURE metric and ERROR logging (was `put_nowait` with silent WARNING)

#### Fixed (Backend — MEDIUM)
- **redis_order_subscriber.py**: Changed `algo_id` default from `""` to `"LEGACY_MANUAL"` — matches OrderRequest model default and prevents SEBI compliance gaps on legacy orders

#### Fixed (Documentation — CRITICAL)
- **CLAUDE.md**: CQRS read side status corrected from "INTEGRATED" to "BUILT, NOT LIVE" — projection consumer is wired but not yet actively reading from live Kafka topics
- **CLAUDE.md**: Kafka Topics table corrected: `trading.events.orders/positions` status changed from "projection consumer reading" to "wired, not yet active"
- **DATA_FLOWS.md**: `trading.events.dlq` status updated PLANNED → Active (provisioned in herald-init); `strategy.signals` status updated NOT LIVE → Active; added `risk.events` row

#### Fixed (Agent/Skill Config — MEDIUM)
- **deploy-check/SKILL.md**: Changed `kafka-topics.sh` to `kafka-topics` (Confluent image uses different binary name)
- **continuous-hardening.md**: Changed "6/6 agents" to "8/8 agents" in output format

### Documentation Sync (2026-02-19)

#### Fixed
- **README.md**: Complete rewrite — 10-pod → 12-pod with cavalry codenames, removed non-existent `infrastructure/` subdirs (kafka/, kubernetes/, redis/, nginx/), added strategy-engine to service list, replaced deprecated doc links with TECHNICAL_SPEC.md, replaced stale `make` commands with actual commands
- **IMPLEMENTATION_STATUS.md**: Fixed test counts (843/891 → 828 verified), updated Backend 160 → 162, broke out package test counts, fixed Kafka topic status, replaced stale `make` commands

### Platform Audit #2 — Fill Round-Trip Fixes (2026-02-19)

#### Fixed (OMS — CRITICAL)
- **gateway.py**: Pass `managed_order` to `fill_tracker.record_fill()` — fill events on Redis were missing `strategy_id`, `symbol`, `side`, `requested_quantity`, causing strategy engine `KeyError` on every live fill
- **order_publisher.py**: Fix fill field name `data["quantity"]` → `data["fill_qty"]` — key mismatch caused `KeyError` in `_process_fill()`, preventing fill delivery to strategy engine

#### Fixed (Kafka — HIGH)
- **docker-compose.yml**: Provision `trading.events.dlq` topic in herald-init — projection consumer DLQ was auto-creating with default Kafka settings

#### Fixed (Documentation — MEDIUM)
- **strategy-engine/README.md**: Correct Kafka topic from `order-events` to `strategy.signals` + `risk.events`
- **platform-audit/SKILL.md**: Fix stale `infrastructure/kafka/` path → `infrastructure/docker/docker-compose.yml`

### Platform Audit Critical Fixes (2026-02-19)

#### Fixed (OMS — CRITICAL)
- **gateway.py**: Wired `RiskLayer3` into live `submit_order()` path — daily order limit, max order value, duplicate detection, lot size, and circuit limit checks were instantiated but never called (C1)
- **fill_tracker.py**: Fixed `is_partial` always-False bug — was comparing `total_filled_qty < fill_qty` (cumulative vs current, always False); now correctly compares against `requested_quantity` from managed order (C4)
- **risk_layer3.py**: Migrated order value calculation from `float` to `Decimal` arithmetic for money-critical precision (C5)

#### Fixed (OMS — HIGH)
- **gateway.py**: Fixed lifecycle `from_state` for single-fill orders — was always passing `PARTIAL` even when order went `SUBMITTED→FILLED` directly; now uses actual `prev_status` for correct audit trail
- **gateway.py**: Replaced inline `OrderAck(...)` in `cancel_order` with `OrderAckFactory.rejected()` (code pattern compliance)

#### Fixed (Kafka — CRITICAL)
- **docker-compose.yml**: Fixed herald-init topic name `order.events` → `order-events` to match actual code publish targets in fill_tracker.py and order_lifecycle.py (C2)
- **docker-compose.yml**: Added `audit-events` topic to herald-init — `core/audit.py` publishes to it but topic was never provisioned (C3)

#### Fixed (Documentation — HIGH)
- **IMPLEMENTATION_STATUS.md**: Downgraded CQRS (read) status from "INTEGRATED" to "BUILT, NOT LIVE" — projection consumer is not yet reading from live Kafka topics (H3)

#### Changed
- **settings.local.json**: Removed stale session-specific allow entries (git log with dates, /tmp paths) (H8)
- **test_oms_gateway.py**: Updated tests to use genuinely distinct orders (different symbols) to avoid false-positive collision with RiskLayer3 duplicate detection; added `TestRiskLayer3` class with 2 new tests

### Cross-Domain Audit & Hardening (2026-02-19)

#### Fixed (CI/CD)
- **ci.yml**: Pinned `ruff==0.8.6` (unpinned version caused 839 lint errors), added `pip install pytest pytest-asyncio` to test jobs, added `test-strategy-engine` and `test-packages` jobs (214+129 tests were not running in CI)
- **security-scan.yml**: Fixed branch target `main` → `master` (security scans were skipping PRs), pinned `trivy-action@0.28.0`

#### Fixed (Docker)
- **docker-compose.yml**: Added `BACKEND_KAFKA_BOOTSTRAP_SERVERS` to forge, `herald-init` dep to sentinel/guru/brain, `herald` dep to arena/brain, `WORKER_METRICS_PORT` to guru, `TZ: Asia/Kolkata` to all Python services
- **docker-compose.yml**: Added healthchecks for watchtower (Prometheus), mirror (Grafana), bugle (AlertManager)
- **docker-compose.yml**: Added `--web.enable-remote-write-receiver` to watchtower (required for Tempo metrics forwarding)
- **docker-compose.yml**: Version header corrected v2.0 → v2.2, network topology comments added

#### Fixed (Monitoring)
- **alert_rules.yml**: Expanded `ChetakServiceDown` regex to include guru, scribe, sentinel (were unmonitored), removed duplicate `ServiceDown` alert
- **alertmanager.yml**: Fixed SMTP config — AlertManager does NOT expand `${VAR}` shell variables; replaced with safe dev defaults and documented the limitation

#### Fixed (Agent/Skill Configs)
- **platform-auditor.md**: Updated event sourcing status (write side is INTEGRATED, not "BUILT but NOT INTEGRATED")
- **trading-systems-reviewer.md**: Fixed Kafka topic reference `chetak-events` → `trading.events.orders`
- **strategy-scaffold/SKILL.md**: Fixed duplicate import, wrong `SignalType` path, wrong test path (`services/strategy-engine/tests/` → `packages/chetak-strategies/tests/`)
- **deploy-check/SKILL.md**: Annotated container counts for profile-gated services
- **create-migration/SKILL.md**: Added note about dual alembic roots

#### Fixed (Documentation)
- **IMPLEMENTATION_STATUS.md**: Version header corrected v2.0 → v2.2
- **ADR-006**: Updated CQRS read side status note

## [2.2.0] - 2026-02-19 (Event Sourcing + Strategies + PM Overhaul)

### Feature Implementation — 6-Phase Plan (2026-02-18)

#### Added
- **Event Sourcing Integration**: Wired `chetak-events` EventPublisher into OMS gateway and fill tracker; orders and fills now publish events to Kafka topics (`trading.events.orders`, `trading.events.positions`) with fire-and-forget pattern and graceful degradation
- **4 New Trading Strategies**: VWAP Mean Reversion, MACD Momentum, Supertrend Trend Follower, Stochastic RSI Scalper — all registered via `@register_strategy`, with shared indicator state and DI pattern
- **Supertrend Indicator**: New ATR-based trend indicator in `packages/chetak-strategies/` with band ratcheting and trend flip detection
- **Worker Metrics**: Prometheus `/metrics` endpoints on scribe (port 9101) and sentinel (port 9102) workers; Prometheus scrape targets configured
- **Paper Trading E2E**: Session registry, real Redis pub/sub tick consumer, wired API routes (POST /start, POST /stop, GET /status, GET /positions, GET /sessions)
- **Integration Tests**: 3 new test files (test_order_flow, test_tick_pipeline, test_paper_trading) with Redis, Kafka, and DB fixtures; Kafka added to docker-compose.test.yml; CI job for integration tests
- **61+ new strategy tests**: 16 Supertrend indicator + 45 new strategy tests, all passing

#### Fixed
- **Event schema bugs**: Added missing `realized_pnl` to `PositionUpdatedEvent`, `entry_price` to `PositionClosedEvent`; fixed 4 wrong field references in `pnl_view.py`
- **EventPublisher refactored**: Now supports shared `KafkaProducerManager` (preferred) with standalone fallback; fire-and-forget via manager mode
- **Paper trading tick field**: Fixed `data.get("ltp")` → `data.get("price")` in PaperTradingEngine
- **LiveTickConsumer**: Rewritten from Redis Streams (XREAD) to pub/sub pattern matching feed processor

#### Changed
- **docker-compose.yml**: Added port mappings for scribe (9101) and sentinel (9102)
- **prometheus.yml**: Added scrape targets for scribe and sentinel workers
- **docker-compose.test.yml**: Added Kafka test container (KRaft mode, port 19092)
- **ci.yml**: Added `test-integration` job that runs after backend tests pass

### Documentation Verification Pass (2026-02-18)

#### Fixed (Documentation)
- **TECHNICAL_SPEC.md**: Notification channels corrected from "4 built-in: TelegramChannel, EmailChannel, SlackChannel, WebhookChannel" to "3 built-in: TelegramChannel, EmailChannel, LogChannel" (matching actual `builtin_channels.py`)
- **TECHNICAL_SPEC.md**: Backend module count corrected from ~79 to ~87 Python files (audit found orchestrator/, options/, risk/, analytics/, reporting/, notifications/ directories)
- **TECHNICAL_SPEC.md**: Added `IndianMarketCalendar` to chetak-models key exports (was missing `market_calendar.py` module)

### Platform Audit — Session 4 (2026-02-17)

#### Fixed (Code)
- **engine.py order field truncation**: Auto-sizing path was dropping `trailing_stop_pct`, `broker_id`, `idempotency_key`, `tag` when re-creating OrderRequest — all 4 fields now preserved

#### Fixed (Documentation)
- **CLAUDE.md + IMPLEMENTATION_STATUS.md**: Kafka topic corrected from `tick-data` to `market-data.ticks`
- **strategy-engine/README.md**: Redis DB 2→5 for order pub/sub, channel `orders:submit`→`orders:new`, `registry.py`→`__init__.py`
- **TECHNICAL_SPEC.md**: Replaced 3 phantom endpoint files with 5 actual files
- **DATA_FLOWS.md**: `trading.events.dlq` status changed from Active to PLANNED
- **3 agent configs**: Fixed stale file paths in compliance-reviewer, trading-systems-reviewer, performance-analyzer
- **strategy-scaffold skill**: Fixed Signal import (lives in `chetak_strategies.base`, not `chetak_models`)

### Agent Knowledge Base & Documentation Overhaul (2026-02-17)

#### Added
- **`docs/TECHNICAL_SPEC.md`**: Comprehensive module-by-module reference covering all 7 services (87+40+15+25+20+30 modules), 11 shared packages, configuration classes, cross-cutting concerns, and 16 key gotchas. Replaces outdated IMPLEMENTATION_BLUEPRINT.md as the authoritative reference
- **`docs/DATA_FLOWS.md`**: Complete inter-service data flow reference — Redis DB allocation + pub/sub channels, 8 Kafka topics, 2 gRPC services, HTTP inter-service calls, TimescaleDB schema, 8-step order flow trace, 6-step tick flow trace, serialization formats, network topology
- **6 service READMEs**: Agent landing pages for backend, strategy-engine, feed-processor, worker, simulation, frontend — each with architecture overview, module map, configuration, external connections, key patterns, testing guide
- **Reference Documentation sections**: Added to all 8 `.claude/agents/*.md` files linking to relevant service READMEs and TECHNICAL_SPEC
- **Common Workflow Quick Reference**: Added to CLAUDE.md — 7 common tasks (add endpoint, add strategy, add broker, modify order flow, add Celery task, add risk check, modify indicators) with file lists

#### Fixed (Documentation Anomalies)
- **IMPLEMENTATION_BLUEPRINT.md**: Added deprecation header with 9 key differences from current code (app/→src/, flat→subdirs, 8→11 packages, PriceLevelTree not implemented)
- **8 stale design docs**: Added CAUTION correction headers to SYSTEM_ARCHITECTURE, MARKET_DATA_FEED_ARCHITECTURE, DOMAIN_ANALYSIS, DOMAIN_GROUPING, ARCHITECTURE_REVIEW, OMS_ARCHITECTURE, STRATEGY_ENGINE_ARCHITECTURE docs
- **AGENT_SETUP.md**: Complete rewrite — removed non-existent `.claude/project.json` reference, now points to CLAUDE.md + TECHNICAL_SPEC.md
- **AGENT_WORKFLOWS.md**: Added 5 service-specific workflows (add endpoint, add strategy, add broker, modify order flow, add Celery task) with file-level guidance
- **CLAUDE.md**: Added Reference Documentation table, updated Context Loading Priority to include new docs

### Comprehensive Audit & Hardening (2026-02-17)

#### Fixed (CRITICAL — Money-Loss Prevention)
- **RedisOrderSubscriber field deserialization**: Added `algo_id`, `idempotency_key`, `broker_id`, `stop_loss`, `target`, `trailing_stop_pct` — previously dropped during Redis→OMS deserialization, breaking SEBI compliance chain
- **Fill delivery guarantees**: Fill queue increased from 1K to 10K, `put_nowait()` replaced with `put()` with 2s timeout, `FILLS_BACKPRESSURE` counter added for monitoring
- **Redis connection failure handling**: `publish_order()` no longer raises `RuntimeError` — returns `False` with CRITICAL log + `ORDER_PUBLISH_FAILURES` counter
- **PositionManager Decimal migration**: `avg_entry_price`, `unrealized_pnl`, `realized_pnl` migrated from `float` to `Decimal` to prevent accumulation errors over many trades
- **Kill switch squareoff**: `halt_engine()` now triggers emergency position squareoff via callback to `EODHandler.execute_squareoff()`

#### Fixed (HIGH — Architecture)
- **Position recovery on restart**: Engine reads Redis position snapshots on startup and warns if open positions exist from a previous session
- **Order acknowledgment processing**: Engine now subscribes to `orders:ack` channel and logs rejections at ERROR level
- **Tick data validation**: Feed processor now validates: price>0, volume>=0, timestamp not in future, bid<=ask, price deviation <20%
- **Duplicate detection unbounded growth**: Both `DuplicateOrderCheck` (chetak-risk-common) and `RiskLayer3` now use TTL-based dicts instead of ever-growing sets
- **OMS heartbeat**: Engine publishes/checks heartbeat key in Redis, blocks new orders when OMS is unavailable
- **Protobuf zero-subscriber optimization**: `broadcast_tick()` short-circuits when no gRPC subscribers exist, avoiding unnecessary protobuf object allocation
- **Order rate limiting**: Token-bucket rate limiter added (10/s per strategy, 50/s aggregate) with `ORDER_RATE_LIMITED` counter

#### Fixed (Documentation)
- **Event Sourcing status corrected**: Architecture docs updated from "DONE" to "PACKAGE BUILT — NOT INTEGRATED" for both Event Sourcing and CQRS
- **Strategy Engine Architecture doc**: Removed aspirational `EventPublisher` claims, clarified current Redis pub/sub write path
- **OMS Architecture doc**: Removed "no direct DB writes" claim, documented actual write path
- **HLD/LLD doc**: Corrected CQRS write path description
- **IMPLEMENTATION_STATUS.md**: Added Kafka Topics reference table, audit hardening section with 12 fixes
- **README.md**: Removed `cp .env.example .env` (file doesn't exist)

#### Fixed (Agent/Skills/Hooks)
- **performance-analyzer.md**: Fixed 4 broken Key File paths to match actual codebase structure
- **compliance-reviewer.md**: Added YAML frontmatter, specific file paths for OTR/audit/kill-switch
- **trading-systems-reviewer.md**: Fixed `risk_manager.py` → `risk/registry.py` + `guards/kill_switch.py`
- **docker-reviewer.md**: Fixed package count 9→11
- **strategy-scaffold SKILL.md**: Fixed `StrategyBase` → `BaseStrategy` (matches actual export)
- **deploy-check SKILL.md**: Added gRPC health check and Redis connectivity check
- **QCLAW hook**: Expanded prohibited imports to include `grpc`, `aioredis`, `confluent_kafka`, `requests`, `aiohttp`, `fyers_apiv3`, `kiteconnect`
- **settings.json deny rules**: Added `rm -rf`, `docker system prune`, `docker compose down -v`, `git clean -f`
- **settings.local.json**: Cleaned up ~20 session-artifact entries (shell fragments, tmp file paths, hook testing)

### Structural Refactoring Phase 2 (2026-02-17)

#### Added
- **`chetak-stubs` shared package** (`packages/chetak-stubs/`): Consolidated gRPC/protobuf stubs from 3 service-local `generated/` directories into a single shared package. Services import via `from chetak_stubs.marketdata.v1 import tick_service_pb2`
- **`chetak-analytics-common` shared package** (`packages/chetak-analytics-common/`): Canonical implementations of `sharpe_ratio()`, `max_drawdown_pct()`, `max_drawdown_abs()`, `profit_factor()`, `win_rate()`, `expectancy()`, `consecutive_streaks()` — parameterized for variance type, risk-free rate, and annualization factor
- **28 new analytics tests** (`packages/chetak-analytics-common/tests/test_metrics.py`): Sharpe ratio (7 tests), drawdown (7), profit factor (4), win rate (3), expectancy (3), consecutive streaks (4)
- **OMS `lifecycle/` subdir** (`services/backend/src/oms/lifecycle/`): `OrderRouter`, `OrderLifecycle`, `FillTracker` with re-export `__init__.py`
- **OMS `guards/` subdir** (`services/backend/src/oms/guards/`): `KillSwitch`, `RiskLayer3`, `SlippageMonitor`, `AlgoRegistryValidator` with re-export `__init__.py`
- **OMS `monitoring/` subdir** (`services/backend/src/oms/monitoring/`): `BusinessMetrics`, `Reconciliation` with re-export `__init__.py`

#### Refactored
- **Protobuf stub generation** (`scripts/generate_protos.py`): Rewritten to target single `packages/chetak-stubs/` location instead of 3 service directories
- **Strategy engine analytics** (`analytics/performance_tracker.py`): `StrategyPerformance.sharpe_ratio` now delegates to `chetak_analytics_common.sharpe_ratio()` (sample variance, rf=0)
- **Simulation analytics** (`backtesting/performance.py`): `PerformanceCalculator.calculate()` delegates Sharpe, drawdown, streaks to shared functions (population variance, rf=6%)
- **Backend analytics** (`analytics/performance_attribution.py`): `PerformanceAttributionEngine` delegates Sharpe and drawdown to shared functions (population variance, rf=0)
- **Risk checks extracted** to `chetak-risk-common`: `RiskCheck` ABC, `RiskContext`, `RiskPipeline`, 4 builtin checks (`DuplicateOrderCheck`, `MaxOrderValueCheck`, `DailyOrderLimitCheck`, `PositionConcentrationCheck`). Backend `oms/risk/registry.py` and `oms/risk/checks/builtin_checks.py` become thin re-exports
- **Feed-processor restructured**: 4 orphan root files moved into `grpc/`, `processors/`, `config/` subdirs
- **Worker restructured**: 6 orphan root files moved into `core/`, `projections/`, `compliance/` subdirs
- **Indicator engine relocated**: `indicator_engine.py` moved from strategy-engine root to `indicators/` subdir
- **Dockerfile.deps-base**: Updated from 9 to 11 shared packages (added chetak-stubs, chetak-analytics-common)

#### Removed
- **3 duplicate `generated/` directories**: gRPC stubs removed from `services/feed-processor/src/generated/`, `services/strategy-engine/src/generated/`, `services/backend/src/generated/` (replaced by `chetak-stubs`)
- **~900 lines of duplicate analytics code**: Inline Sharpe ratio, drawdown, and streak calculations across 3 services replaced by shared function calls

### Fundamentals DI + CI Security Hardening (2026-02-17)

#### Added
- **`FundamentalDataProvider`** (`services/strategy-engine/src/data/fundamental_provider.py`): Strategy DI dependency for querying fundamental data (PE, PB, sector, 52w range) via backend API with daily in-memory cache
- **Engine DI registry**: `fundamental_provider` registered alongside `model_server` — strategies declare `required_deps = ("fundamental_provider",)` to receive it
- **8 new tests** (`test_fundamental_provider.py`): Caching, cache miss, 404 handling, network errors, refresh behavior, close
- **AgentShield CI job** (`.github/workflows/security-scan.yml`): Automated agent config audit on PRs touching `.claude/**` — fails on critical findings
- **PreToolUse hooks** (`.claude/settings.json`): Blocks `Edit`/`Write` to `.env`, `credentials.json`, secrets, `.pem`, `.key` files

#### Changed
- **`fundamental_data` table**: Applied schema to running vault (3 sample symbols: RELIANCE, TCS, INFY)
- **Strategy engine**: 214 tests passing (206 existing + 8 new)

### Claude Code Agent Tooling + Financial Services Enhancements (2026-02-17)

#### Added
- **5 specialized Claude Code agents** (`.claude/agents/`): security-reviewer, database-reviewer, trading-systems-reviewer, docker-reviewer, performance-analyzer — each with Chetak-specific review criteria and read-only tool access
- **Portfolio analysis skill** (`.claude/skills/portfolio-analysis/`): User-invocable `/portfolio-analysis` skill that queries live TimescaleDB data via backend API or direct DB connection
- **Daily performance narrative** (`services/worker/src/tasks/daily_narrative.py`): Rich strategy-attributed EOD report with P&L attribution, top movers, risk snapshot, open positions — sent via Telegram at 15:50 IST
- **Compliance report generator** (`services/worker/src/tasks/compliance_report.py`): Automated weekly SEBI compliance reporting with OTR per algo, order quality metrics, risk events, execution quality — scheduled Fridays 16:00 IST
- **Compliance report API endpoint** (`POST /api/v1/audit/compliance-report`): On-demand compliance report generation via Celery async task
- **Fundamental data model** (`packages/chetak-models/src/chetak_models/fundamental.py`): `FundamentalData` dataclass for PE, PB, market cap, sector, earnings, dividend yield, 52-week range
- **Fundamental data DB table** (`infrastructure/timescaledb/init.sql`): `fundamental_data` table with sector index
- **Fundamental data repository** (`services/backend/src/repositories/`): `FundamentalDataRepository` ABC + `PgFundamentalDataRepository` implementation with upsert
- **Fundamentals API endpoint** (`GET /api/v1/market-data/fundamentals/{symbol}`): Query fundamental data per symbol
- **NSE fundamentals ingestion script** (`scripts/ingest_fundamentals.py`): Scrapes NSE India for NIFTY 50 fundamentals, upserts into DB
- **Portfolio query script** (`scripts/portfolio_query.py`): CLI tool for quick portfolio analysis (summary, positions, pnl, risk, compliance)
- **AgentShield security scan** (`docs/security/agentshield-report.md`): Baseline security audit of `.claude/` configuration — Grade B (75/100)

#### Changed
- **Celery beat schedule**: Added `daily-narrative-report` (15:50 IST) and `weekly-compliance-report` (Friday 16:00 IST) task schedules
- **`.claude/settings.json`**: Added permissions deny rules for destructive operations (chmod 777, git push --force, git reset --hard)

### Shared Infrastructure Consolidation (2026-02-17)

#### Added
- **`chetak-infra-common` shared package** (`packages/chetak-infra-common/`): Centralized Redis and Kafka client management with production defaults
- **`RedisManager`**: Multi-DB lazy connection manager keyed by `(db, decode_responses)` tuple, convenience properties for OMS(5)/cache(3)/feed(1)/ML(4), async context manager support
- **`KafkaProducerManager`**: Managed `AIOKafkaProducer` with production defaults (lz4 compression, `acks="all"`, `linger_ms=5`, orjson value serializer), `publish()` (durable with `send_and_wait`) and `fire_and_forget()` (low-latency)
- **17 new tests** for `chetak-infra-common`: 8 RedisManager + 9 KafkaProducerManager

#### Fixed
- **Strategy engine Kafka compression bug**: `KafkaEventProducer` was creating `AIOKafkaProducer` without `compression_type="lz4"` and `acks="all"` — signals and risk events were sent uncompressed without full broker acknowledgement
- **Feed processor Redis DB mismatch**: Was connecting to DB 0 instead of DB 1 (Feed/Ticks DB)
- **Projection worker Redis DB mismatch**: Was connecting to DB 0 instead of designated DB
- **Docker build failure**: Removed `chetak-infra-common` from 5 service `requirements.txt` files — shared packages are pre-installed in `deps-base` `/install` prefix and must not be listed in service requirements (pip tries PyPI resolution and fails). Added to `requirements-dev.txt` as `-e ../../packages/chetak-infra-common` for local development.

#### Refactored
- **Backend** (`redis_client.py`, `kafka_client.py`): Thin re-exports from `chetak_infra_common` (backward compatible)
- **Strategy Engine** (5 files): `KafkaEventProducer`, `OrderPublisher`, `PositionReporter`, `StrategyExecutionEngine`, `ModelServer` — all Redis/Kafka via injected managers
- **Feed Processor** (`processor.py`, `dispatcher.py`): Redis via `RedisManager.get(1)`, Kafka via `KafkaProducerManager` with `enable_idempotence=True`
- **Worker** (`projection_worker.py`, `maintenance_tasks.py`, `compliance_worker.py`): Redis/Kafka health checks and compliance publisher standardized
- **Simulation** (`live_tick_consumer.py`, `engine.py`, `backtest_routes.py`): All Redis via `RedisManager.get(db)`
- **Docker `Dockerfile.deps-base`**: Added 9th shared package to base image

#### Verified
- **Live market test (2026-02-17 14:50 IST)**: All 15 containers healthy after rebuild. `chetak_infra_common.kafka_producer` confirmed active in feed processor. Tick pipeline: ~34 ticks/s from Fyers, ~12 ticks/s to engine, 0 dropped.

### Strategy Engine Architecture Upgrade (2026-02-17)

#### Fixed (P0)
- **EOD consolidation**: Merged duplicate `eod_manager.py` into `positions/eod_handler.py`; deleted `eod_manager.py`
- **EOD pending order cancellation**: Implemented via Redis `orders:cancel` pub/sub channel
- **ML strategy hardcode removed**: Replaced `if strategy_type == "ml_signal"` with DI pattern using `required_deps` class attribute + `_dep_registry`
- **Silent data loss**: Added `TICKS_DROPPED`, `FILLS_DROPPED`, `TICK_QUEUE_SIZE`, `FILL_QUEUE_SIZE` Prometheus metrics; log warnings on drop

#### Added (P1 — Autonomous Engine)
- **Daily Lifecycle Orchestrator** (`lifecycle/daily_orchestrator.py`): Timer-based state machine with 6 market phases (OVERNIGHT → PRE_MARKET → PRE_OPEN → MARKET_OPEN → EOD → POST_MARKET)
- **Self-Healing Health Monitor** (`lifecycle/health_monitor.py`): 5-level graduated response (HEALTHY → WARNING → THROTTLED → PAUSED → HALTED) with auto-restart
- **Performance Tracker** (`analytics/performance_tracker.py`): Per-strategy metrics — win rate, Sharpe ratio, max drawdown, expectancy, profit factor, signal accuracy
- **Strategy Warm-Up** (`lifecycle/warmup.py`): Replays last N candles from TimescaleDB to populate indicator state before live trading

#### Added (P2 — Execution & Analytics)
- **Shared IndicatorEngine**: Single engine in `StrategyExecutionEngine`, pre-computes indicators once per tick, injects via `_indicator_state`
- **Advanced Position Sizing** (`position_manager.py`): Kelly, half-Kelly, volatility-adjusted, fixed-fractional methods from `chetak_strategies.position_sizing`
- **Paper Trading Mode**: `paper_mode` config flag; `OrderPublisher` simulates fills with configurable slippage
- **Strategy Scheduler** (`lifecycle/strategy_scheduler.py`): DB-driven auto-deploy with time windows, VIX conditions, expiry-day awareness
- **Trade Journal** (`analytics/trade_journal.py`): Full signal → order → fill → exit lifecycle with R-multiple, MAE, MFE

#### Added (P3 — New Features)
- **Trailing Stop Engine** (`risk/stop_manager.py`): Fixed, trailing-%, trailing-ATR, time-based, Chandelier stop types
- **ML Model Auto-Rotation** (`ml/model_server.py`): Champion/challenger pattern with accuracy tracking and auto-promotion
- **Correlation Monitor** (`analytics/correlation_monitor.py`): Rolling Pearson correlation between strategy signals, diversification score
- **ChartInk Auto-Scanner** (`external/chartink_scanner.py`): HTTP scanner at 9:20 AM IST, auto-injects results into ChartInk920Strategy
- **A/B Testing Framework** (`lifecycle/ab_tester.py`): Live vs shadow variant comparison, auto-promote winner after N days

#### Added (P4 — Infrastructure Hardening)
- **Multi-Timeframe Indicators** (`config.py`, `engine.py`): Configurable `indicator_timeframes` (default `["1m", "5m", "15m"]`), `get_timeframe_indicators()` API
- **Parameter Optimizer** (`optimization/param_optimizer.py`): Grid search and random search over strategy parameter space with Sharpe/PnL/profit factor fitness metrics
- **Sandbox Hardening** (`strategies/custom.py`): 30+ forbidden modules, 12 forbidden builtins, AST-level escape pattern detection, 50KB code size limit
- **Dynamic gRPC Subscription** (`communication/grpc_tick_consumer.py`): `subscribe()`/`unsubscribe()` with soft reconnect instead of full stream restart

### Improvement Roadmap Phase 6 — Performance Benchmarks (2026-02-17)

#### Added
- **Tick throughput benchmark** (`tests/load/tick_throughput_bench.py`): In-process strategy engine benchmark measuring ticks/sec with configurable strategies, symbols, and tick count. Results: 31K ticks/sec (3 strategies, 10 symbols), 20K ticks/sec (5 strategies, 20 symbols)
- **Strategy engine k6 scenario** (`tests/load/k6/scenarios/strategy-engine-bench.js`): Health polling and Prometheus metrics scrape load test for the engine's HTTP endpoints

### Improvement Roadmap Phase 5 — Observability (2026-02-17)

#### Added
- **structlog configuration** (`chetak_config_common/logging.py`): Shared structured logging setup with JSON output (production) or colored console (dev), stdlib backward-compatibility via `ProcessorFormatter`, service-level context binding via contextvars
- **structlog dependency** added to `chetak-config-common` (`structlog>=24.0`)
- **OTel trace spans** on strategy engine hot path: `evaluate_tick` (indicator computation), `handle_signal` (signal → risk → order), `process_fill` (fill processing + P&L recording)
- **15 new tests** for structlog configuration (`test_logging.py`): configure, get_logger, contextvars binding, stdlib compatibility

### Improvement Roadmap Phase 4 — Shared Utilities (2026-02-17)

#### Added
- **async_retry utility** (`chetak_config_common/retry.py`): Decorator + helper for async retry with exponential backoff, jitter, configurable retryable exceptions — replaces 10+ hand-rolled retry implementations across the codebase
- **Generic Registry[T]** (`chetak_config_common/registry.py`): Type-safe generic registry base class with `register()/get()/list_all()` — replaces 5 identical dict-based registry implementations

#### Refactored
- **Strategy registry** migrated to `Registry[BaseStrategy]` (chetak-strategies)
- **Indicator registry** migrated to `Registry[BaseIndicator]` (chetak-strategies)
- **Execution adapter registry** migrated to `Registry[BrokerExecutionBase]` (backend OMS)
- **Order type registry** migrated to `Registry[OrderTypeHandler]` (backend OMS)
- **Notification channel registry** migrated to `Registry[NotificationChannel]` (worker)
- All migrations are backward-compatible — existing imports (`STRATEGY_REGISTRY`, `register_strategy`, etc.) continue to work unchanged

### Improvement Roadmap Phases 1-3 (2026-02-16)

#### Refactored
- **DI factories** (`deps.py`): Return ABC types (`OrderRepository`, etc.), lazy-import concrete `Pg*` inside function body
- **OrderAckFactory** (`oms/models.py`): Static factory with `.accepted()/.rejected()/.cancelled()/.duplicate()` replacing inline `OrderAck(...)` across gateway
- **Guard methods** (`gateway.py`): Extracted kill-switch, algo_id, and idempotency checks into private methods; `submit_order` reduced from ~120 to ~40 lines
- **Protocol types** (`order_lifecycle.py`): `DBPool`, `EventBus`, `PubSubChannel` replace `Any | None` for infrastructure deps
- **json_col utility** (`repositories/mapper.py`): Replaced ~30 inline `json.loads(row["x"]) if isinstance(...)` patterns
- **OrderRouter public API**: Added `get_broker_positions()` and `get_broker_order_status()` methods
- **Prometheus metrics dedup** (`oms/metrics.py`): Re-exports from `business_metrics.py` instead of defining duplicate metrics

#### Added
- **GitHub Actions CI** (`.github/workflows/ci.yml`): 3-job pipeline (lint-python, test-backend, test-frontend)
- **5 new test files**: test_deps_return_types, test_order_ack_factory, test_order_router_api, test_lifecycle_protocols, test_repo_mapper

#### Improved
- **CLAUDE.md**: Trimmed from 369 to 229 lines; added OMS Code Patterns and Gotchas; removed stale machine-local links, redundant model selection, and unregistered skills table

### Context7 Recommendations: 6 Infrastructure Enhancements (2026-02-16)

#### Added
- **Backtest Redis Persistence** (Task #1): Replaced in-memory `_results` dict with Redis DB 3 persistence using `orjson` serialization, pipeline writes, 24h TTL, and hash-based index for listing
- **ML Model Auto-Expiry** (Task #2): Added `__keyevent@4__:expired` keyspace notification listener to `ModelServer` -- automatically removes stale models from inference cache when Redis TTL expires
- **XGBoost JSON Serialization** (Task #3): `ModelPublisher` now uses XGBoost native `save_raw(raw_format="json")` instead of pickle for XGBoost models (versionable, secure, human-readable). Pickle fallback for LightGBM/sklearn. `ModelServer` auto-detects format via metadata
- **Multi-Symbol ML Training** (Task #5): Added `train_models_batch` Celery task using `group()` fan-out for parallel training across 10 default symbols. Updated beat schedule from single-symbol to batch
- **Shared OTel Tracing** (Task #6): Created `chetak_config_common.tracing` module with `configure_tracing()`, `trace_span()`, `instrument_fastapi()`, `instrument_redis()`. Wired into strategy-engine, simulation, and worker services. OTel deps added to 3 service requirements

## [2.1.0] - 2026-02-17 (Cavalry Edition)

### Project Rename + Cavalry Theme
- **Docker Compose `name: chetak`**: Project now produces `chetak-*` image/container names (was `docker-*`).
- **Cavalry-themed service codenames**: vault (TimescaleDB), pulse (Redis), herald (Kafka), scout (feed-processor), forge (backend), brain (strategy-engine), rider (worker), guru (worker-ml), scribe (worker-projection), sentinel (worker-compliance), arena (simulation), visor (frontend), watchtower (prometheus), mirror (grafana), bugle (alertmanager), chronicle (loki), tracker (promtail), tracer (tempo), messenger (telegram-bot).
- **All hostname references updated**: Python config defaults, monitoring configs (Prometheus, AlertManager, Grafana datasources, Promtail, dashboards), `.env.example`, test assertions.
- **Volume names updated**: vault-data, pulse-data, herald-data, watchtower-data, mirror-data, chronicle-data, tracer-data.

### Build Optimization
- **Shared base image `chetak/deps-base:dev`**: All 11 shared packages installed once; service Dockerfiles inherit via `FROM chetak/deps-base:dev`. Eliminates ~6 min redundant installs across 8 services.
- **BuildKit pip cache mounts**: All Dockerfiles use `--mount=type=cache,target=/root/.cache/pip` for 30-60% faster rebuilds.
- **CPU-only PyTorch**: `worker-ml` (guru) uses `--extra-index-url https://download.pytorch.org/whl/cpu` — image drops from ~6 GB to ~1.5 GB.
- **Build script**: `scripts/build.sh` builds deps-base first, then all services in parallel.
- **Named images**: All custom services now have explicit `image:` tags (e.g., `chetak/forge:dev`, `chetak/brain:dev`).

## [2.0.0] - 2026-02-16 (QCLAW Architecture)

### Major Architecture Upgrade
- **Event Sourcing Framework**: Implemented `chetak-events` with Protobuf schemas and Kafka persistence.
- **CQRS Pattern**: Separated Write (OMS) and Read (Redis/TimescaleDB) paths using `chetak-projections`.
- **High Performance**: Switched serialization to `orjson`, optimized Kafka producer settings (5ms linger, LZ4).

### SEBI Compliance Features
- **Algo Registry**: Centralized registry for approved algorithms linked to Exchange Ref IDs.
- **Order Tagging**: Enfaced `algo_id` requirement on all `OrderRequest` objects.
- **OTR Monitoring**: Real-time `OTRCalculator` in `worker-compliance` service to track Order-to-Trade ratios.

### Docker Infrastructure
- Added `worker-projection` and `worker-compliance` services.
- Configured Kafka in KRaft mode with 4 core topics (`orders`, `positions`, `signals`, `risk`).

### Agentic Infrastructure
- **Unified Config**: Established `.claude/project.json` as Single Source of Truth for all AI agents.
- **Workflow Standardization**: Published `docs/AGENT_WORKFLOWS.md` for consistent Architect/Implementer/Debugger agent behavior.
- **Container Audit**: Verified Docker implementation against QCLAW specs (score 9/10).

### Container Enhancements
- **Frontend Runtime Config**: Wired `lib/api.ts` to read `API_BASE_URL` from `window.__ENV__` runtime config (was hardcoded `/api/v1`). Build-once, deploy-anywhere pattern fully operational.
- **Auto-Migrations**: Added `backend-migrator` init service to `docker-compose.yml`. Runs `alembic upgrade head` before backend starts. Backend now depends on migration completion.

### Docker Runtime Fixes (2026-02-16)

#### Fixed
- **worker-ml build**: Added cmake to Dockerfile.ml, bumped ML deps (xgboost 2.1.3, lightgbm 4.5.0, scikit-learn 1.5.2, onnx 1.17.0, onnxruntime 1.20.1, torch 2.4.1) for Python 3.12 prebuilt wheels
- **strategy-engine build**: Unpinned grpcio from 1.60.0 to >=1.63.2 (OTel exporter compatibility)
- **strategy-engine protobuf**: Downgraded pb2 gencode version check from 6.31.1 to 5.29.0 (OTel requires protobuf <6)
- **Loki config**: Removed unsupported `overrides` field (Loki 2.9.0 doesn't support it, 3.x only)
- **worker-projection crash**: Made `BaseEvent.event_type` `kw_only=True` to fix dataclass field ordering with subclass non-default fields
- **worker-compliance crash**: Added `lz4==4.3.3` to worker requirements for Kafka compression
- **Frontend entrypoint**: Added `sed -i 's/\r$//'` to Dockerfile to strip Windows CRLF from docker-entrypoint.sh
- **Backend validation handler**: Stringify non-serializable `ValueError` objects in `exc.errors()` before `JSONResponse` (fixes `test_place_order_requires_price`)
- **DB migrations**: Applied `003_algo_registry` and `004_add_algo_id_to_orders` to running TimescaleDB instance

#### Changed
- `docker-compose.yml`: Redis now starts with `--notify-keyspace-events Ex` for keyspace expiry notifications
- `celery_app.py`: Beat schedule `train-ml-models-daily` now uses `worker.train_models_batch` (was `worker.train_model` for single symbol)
- `model_publisher.py`: Tracks `serialization_format` in model metadata (always written, even when metadata is None)
- `model_server.py`: `_deserialize()` now accepts `serialization_format` parameter for format-aware deserialization

### Strategy Engine Audit & Bug Fixes (2026-02-16)

#### Fixed
- **SEBI Compliance**: `order_publisher.py` now serializes `algo_id`, `broker_id`, `idempotency_key`, `trailing_stop_pct` — previously dropped during Redis publish
- **Code Duplication**: Extracted `_stamp_algo_id()` helper in `engine.py`, replacing 30 lines of duplicate OrderRequest reconstruction
- **EOD Handler**: Added warning log for unimplemented pending order cancellation (`eod_handler.py`)
- **Config Consistency**: Migrated `EngineConfig` from raw `BaseSettings` to `ChetakBaseSettings` (aligned with backend/worker/simulation)
- **Main.py Cleanup**: Replaced unnecessary `getattr()` calls with direct field access

#### Added
- Risk policy loading from DB at startup — `PreTradeValidator` now applies global risk policies from `risk_policies` table

### Startup Wiring: Broker Initialization & Config Loading (2026-02-16)

#### Added
- Backend loads `config.json` at startup via `CHETAK_CONFIG_PATH` env var and auto-initializes enabled broker execution adapters
- `OrderRouter`, `OrderLifecycle`, `FillTracker` created and wired into `LocalOMSGateway.configure()` during lifespan
- Docker Compose: `config.json` volume-mounted into backend; `FYERS_APP_ID`/`FYERS_SECRET_KEY` env vars for backend; `FYERS_CLIENT_ID`/`FYERS_ACCESS_TOKEN` for feed-processor
- Alembic baseline migration `0001_initial_baseline.py` marking init.sql schema as applied
- `order_router.shutdown()` in backend graceful shutdown sequence

#### Fixed
- Execution adapter imports: absolute `from oms.` changed to relative `from ..` in all 4 broker adapter files + `__init__.py`
- Alembic `sqlalchemy.url` in `alembic.ini` replaced with placeholder (overridden by `env.py` via `BACKEND_DATABASE_URL`)
- Feed-processor Docker: only `FEED_FYERS_ENABLED=true` (others disabled until credentials configured)

### Stub Completion: All Remaining TODOs Resolved (2026-02-16)

#### Added
- `services/worker/src/ml/model_trainer.py` -- Full XGBoost training pipeline: fetch OHLCV from TimescaleDB, compute features via `OfflineFeatureEngineer`, generate buy/sell/hold labels from forward returns, train XGBClassifier, validate with `ModelValidator` (accuracy + PSI drift), publish to Redis DB 4 via `ModelPublisher`
- `services/worker/src/tasks/ml_tasks.py` -- `worker.train_model` Celery task wrapping `ModelTrainer.train()`
- `services/worker/src/tasks/simulation_tasks.py` -- `worker.run_walk_forward` Celery task delegating to `WalkForwardOptimizer` with DB result persistence
- `services/backend/src/api/v1/endpoints/audit.py` -- `GET /api/v1/audit-log` with pagination, filtering by action/username/resource_type/search, admin-only access
- `services/backend/src/orchestrator/grpc_feed_adapter.py` -- `GrpcFeedAdapter(FeedAdapter)` wrapping feed-processor's gRPC TickService Subscribe/Unsubscribe RPCs with graceful fallback

#### Changed
- `services/simulation/src/scanner/chartink_scanner.py` -- Full HTTP implementation: CSRF token fetch from Chartink, POST with scan clause, 1 req/sec rate limiting, retry on 429/5xx, JSON response parsing; `TechnicalScreener` with pre-built breakout and volume-spike scan clauses
- `services/backend/alembic/env.py` -- Full async Alembic configuration with `create_async_engine`, offline/online modes, `BackendConfig` integration, `postgresql+asyncpg://` driver conversion
- `services/backend/src/api/v1/endpoints/walk_forward.py` -- POST `/run` now enqueues Celery task to worker with graceful fallback if celery unavailable
- `services/frontend/src/pages/audit/AuditPage.tsx` -- Wired to `api.get('/api/v1/audit-log')` with search/filter params

#### Fixed
- `infrastructure/timescaledb/init.sql` -- `audit_log` table schema updated to match `AuditLogger` INSERT columns (action, username, ip_address, resource_type, resource_id, old_value, new_value, result, request_id) with indexes
- `services/worker/src/tasks/order_tasks.py` -- `_async_sync_positions` audit INSERT uses corrected column name `action` instead of `event_type`

### Phase E: Memory Safety & Stability Hardening (2026-02-15)

#### Changed
- `oms/gateway.py` -- `LocalOMSGateway._orders` converted from `dict` to `OrderedDict` with LRU eviction (max 10,000 orders); oldest terminal-state orders evicted first
- `oms/gateway.py` -- `activate_kill_switch()` and `deactivate_kill_switch()` now guarded by `asyncio.Lock` to prevent race conditions
- `services/strategy-engine/src/engine.py` -- Strategy undeploy now cancels all per-strategy background tasks via `_strategy_tasks` tracking

### Phase F: Indian Market Essentials (2026-02-15)

#### Added
- `packages/chetak-models/src/chetak_models/market_calendar.py` -- `IndianMarketCalendar` with NSE holidays 2024-2026, `is_trading_day()`, `next_trading_day()`, `prev_trading_day()`, `is_market_hours()`, `is_expiry_day()`
- `infrastructure/timescaledb/init.sql` -- `instruments` table (symbol, exchange, segment, lot_size, tick_size, circuit_limit_pct, expiry_date, strike_price, option_type)
- `services/backend/src/repositories/base.py` -- `InstrumentRecord` dataclass + `InstrumentRepository` ABC
- `services/backend/src/repositories/postgres.py` -- `PgInstrumentRepository` with upsert
- `oms/risk_layer3.py` -- `LotSizeCheck` (F&O lot size validation) and `CircuitLimitCheck` (circuit limit detection)

### Phase G: Automated Sync & Scheduled Services (2026-02-15)

#### Added
- `services/worker/src/tasks/order_tasks.py` -- `sync_positions` Celery task (5-min interval during market hours)
- `services/worker/src/tasks/notification_tasks.py` -- `send_eod_summary` task (daily at 15:45 IST)
- `services/worker/src/tasks/historical_data.py` -- `detect_data_gaps()` now auto-fills gaps when `auto_fill=True`
- `services/worker/src/celery_app.py` -- Beat schedule entries: `sync-positions-5m`, `eod-summary-report`, `auto-gap-backfill-daily`
- `services/strategy-engine/src/engine.py` -- `start_config_listener()` for Redis pub/sub config hot reload

### Phase H: Quant Finance Features (2026-02-15)

#### Added
- `packages/chetak-strategies/src/chetak_strategies/position_sizing.py` -- Kelly criterion, half-Kelly, risk parity, volatility-adjusted, fixed-fractional position sizing (all Decimal arithmetic)
- `services/backend/src/oms/slippage_monitor.py` -- `VolumeSlippageModel` (time-of-day adjusted) and `MarketImpactModel` (Almgren-Chriss square-root impact)
- `services/backend/src/risk/iv_surface.py` -- Black-Scholes IV computation via Newton-Raphson, `build_iv_surface()` for strike x expiry grids
- `services/backend/src/api/v1/endpoints/options.py` -- `POST /iv-surface` endpoint for IV surface computation
- `services/backend/src/api/v1/endpoints/trading.py` -- `GET /orders/{order_id}/latency` endpoint for latency waterfall
- `oms/models.py` -- `latency_waterfall: dict[str, int]` field on `ManagedOrder`
- `oms/gateway.py` -- Latency timestamps at each order lifecycle stage (oms_received, risk_checks_done, sent_to_broker, broker_ack, fill_received)

### Phase I: Performance, Design Compliance & Leftover TODOs (2026-02-15)

#### Changed
- 7 endpoint files updated to use ABC repository type hints instead of concrete `Pg*Repository` types (CLAW dependency inversion)
- `services/backend/src/api/v1/endpoints/risk.py` -- All risk endpoints now load positions from OMS gateway (VaR, stress test, concentration, correlations)
- `services/backend/src/orchestrator/subscription_coordinator.py` -- Refactored with `FeedAdapter` ABC for pluggable feed processor communication
- `services/backend/src/orchestrator/strategy_manager.py` -- Wired to `SubscriptionCoordinator` and `BrokerSelector` for deploy/undeploy lifecycle
- `services/strategy-engine/src/engine.py` -- Symbol-to-strategy index for O(1) tick dispatch

#### Fixed
- 29 pre-existing frontend test failures fixed (keyboard shortcut modifier format, store interface mismatches, component variant names, API schema alignment)

### Added

- OpenClaw architecture adoption: CLAW layering, extension registries, Open/Closed principle
- `CONTRIBUTING.md` with extension guides for strategies, brokers, indicators, risk checks, order types, notification channels
- `CHANGELOG.md` (this file) following Keep a Changelog format
- `docs/API_REFERENCE.md` covering all REST, WebSocket, and gRPC endpoints
- `.cursor/rules/claw-architecture.mdc` enforcing CLAW layering in AI sessions
- `BrokerExecutionBase` ABC + `EXECUTION_REGISTRY` in `services/backend/src/oms/execution/`
- `RiskCheck` ABC + composable `RiskPipeline` in `services/backend/src/oms/risk/`
- Repository layer: `OrderRepo`, `StrategyRepo`, `UserRepo` in `services/backend/src/repositories/`
- `@register_strategy` decorator with auto-discovery in `packages/chetak-strategies/`
- `BaseIndicator` ABC + `INDICATOR_REGISTRY` in `packages/chetak-strategies/src/chetak_strategies/indicators/`
- `OrderTypeHandler` ABC + `ORDER_TYPE_REGISTRY` in `services/backend/src/oms/order_types/`
- `NotificationChannel` ABC + `CHANNEL_REGISTRY` in `services/worker/src/notifications/`

### Hardening Wave 1: Safety & Correctness (2026-02-14)

#### Added
- `services/backend/src/risk/__init__.py` -- proper Python package for risk module
- `services/backend/src/analytics/__init__.py` -- proper Python package for analytics module
- `alembic/versions/005_audit_log_immutable.py` -- Alembic migration: PL/pgSQL trigger making `audit_log` append-only (SEBI compliance)
- Idempotency key deduplication in `oms/gateway.py` via `_idempotency_map`

#### Fixed
- SQL injection prevention in `repositories/postgres.py` -- `frozenset` allowlists for `list_orders`, `update` (Strategy/User), `list_trades`
- Transaction atomicity in `oms/fill_tracker.py` -- `conn.transaction()` + `SELECT ... FOR UPDATE` row locking
- Bare `except Exception` replaced with typed catches in `backtest.py`, `monte_carlo.py`, `auth.py`
- `auth.py` `refresh_token` now raises `HTTPException` instead of returning raw `Response`

### Hardening Wave 2: Wiring & Persistence (2026-02-14)

#### Added
- `services/backend/src/api/deps.py` -- centralized FastAPI dependency injection (12 `get_*_repo` factories)
- `PgTradeLogRepository.aggregate_monthly_pnl()` and `.aggregate_by_strategy()` methods
- All stub API endpoints wired to real database repositories:
  - `trading.py` -- order CRUD via `PgOrderRepository`
  - `strategies.py` -- strategy CRUD via `PgStrategyRepository`
  - `backtest.py`, `walk_forward.py`, `monte_carlo.py` -- results from `Pg*ResultRepository`
  - `reporting.py`, `analytics.py` -- trade data from `PgTradeLogRepository`
  - `brokers.py` -- `BrokerSelector` singleton with live scoring
  - `orchestrator.py` -- `StrategyManager` deploy/undeploy/pause/resume

### Hardening Wave 3: Schema & Migration (2026-02-14)

#### Added
- `alembic/versions/006_add_orders_table.py` -- `orders` table: `BIGINT` price_paisa, `UNIQUE` idempotency_key, CHECK constraints, composite indexes
- `alembic/versions/007_add_strategies_table.py` -- `strategies` table: JSONB symbols/params, risk_budget, CHECK constraints
- `alembic/versions/008_add_users_table.py` -- `users` table: UNIQUE username/email, role CHECK
- `alembic/versions/009_add_indexes_and_constraints.py` -- composite indexes, partial indexes, `updated_at` triggers, CHECK constraints across trade_log, fills, margin_snapshot, audit_log, result tables

### Hardening Wave 4: Performance (2026-02-14)

#### Added
- `services/backend/src/core/cache.py` -- Redis DB 3 application-level cache (`AppCache`)
- `GET /healthz` and `GET /api/v1/debug/pool-stats` health/debug endpoints
- `PgOrderRepository.get_by_ids()`, `.count_active_by_symbol()` batch methods
- `PgFillRepository.get_by_order_ids()` batch method
- `core/config.py` -- `db_command_timeout`, `db_statement_cache_size` settings

#### Changed
- `core/database.py` -- asyncpg pool tuning: statement caching, command timeout, idle lifetime
- `notifications/in_app_notifier.py` -- pre-serialize JSON + `asyncio.gather` for concurrent WebSocket sends

### Hardening Wave 5: Testing Infrastructure (2026-02-14)

#### Added
- `services/backend/tests/mock_repos.py` -- 12 in-memory repository implementations
- `services/backend/tests/conftest.py` -- shared fixtures, httpx client, auth stubs, DI overrides
- `services/backend/tests/test_trading_endpoints.py` -- 15 trading endpoint tests
- `services/backend/tests/test_strategy_endpoints.py` -- 12 strategy CRUD tests
- `services/backend/tests/test_oms_gateway.py` -- 9 OMS gateway + idempotency tests
- `services/backend/tests/test_broker_selector.py` -- 16 broker selector tests
- `services/backend/tests/test_mock_repos.py` -- 9 mock repository validation tests
- Total: **61 backend unit tests**

### Integration Test Harness (2026-02-14)

#### Added
- `infrastructure/docker/docker-compose.test.yml` -- isolated test DB (TimescaleDB:15432, Redis:16379)
- `tests/integration/conftest.py` -- session pool, auto-migration (9 scripts), per-test rollback, `_SingleConnPool` adapter
- `tests/integration/test_order_repo.py` -- 13 order repository integration tests
- `tests/integration/test_strategy_repo.py` -- 10 strategy repository integration tests
- `tests/integration/test_fill_repo.py` -- 7 fill repository integration tests
- `tests/integration/test_trade_log_repo.py` -- 8 trade log aggregation tests
- `tests/integration/test_schema_constraints.py` -- 12 schema constraint + trigger tests
- `scripts/run-integration-tests.ps1` -- PowerShell test runner with Docker lifecycle
- `scripts/run-integration-tests.sh` -- Bash test runner for Linux/CI
- Root `pyproject.toml` with `integration` marker registration
- Total: **50 integration tests** against real PostgreSQL

### Historical Data Pipeline Fix (2026-02-14)

#### Added
- `alembic/versions/010_extend_historical_data.py` -- migration: adds `bid`/`ask`/`broker` to `historical_ticks`, `ratio_numerator`/`ratio_denominator`/`applied` to `corporate_actions`, unique index on `ohlcv_1m(ts, symbol)`
- `services/backend/src/api/v1/endpoints/market_data.py` -- 4 endpoints: `GET /candles`, `POST /download`, `GET /gaps`, `GET /status`
- 3 Celery Beat schedule entries in `celery_app.py`: `download-historical-daily` (16:30 IST), `detect-data-gaps-daily` (17:00), `apply-corp-actions-weekly` (Sun 04:00)
- Task routing for `worker.download_historical_data`, `worker.detect_data_gaps`, `worker.apply_corporate_actions`

#### Fixed
- `data_tasks.py` -- OHLCV aggregation INSERT now uses correct column names (`ts, o, h, l, c, v`) matching `ohlcv_1m` schema; DELETE cleanup uses `timestamp` column for `historical_ticks`
- `historical_data.py` -- `_store_candles` INSERT corrected to `ts, o, h, l, c, v`; `_apply_corporate_actions` UPDATE corrected to `o/h/l/c/v` + `ts` instead of `open/high/low/close/volume` + `bucket`
- `data_loader.py` -- primary source changed from on-the-fly tick aggregation to pre-aggregated `ohlcv_1m` with tick fallback; column aliases corrected (`o/h/l/c/v`)
- `init.sql` -- updated `historical_ticks` (added `bid`/`ask`/`broker`), `corporate_actions` (added `ratio_numerator`/`ratio_denominator`/`applied`), `ohlcv_1m` (added unique index)
- `router.py` -- registered `market_data` router at `/api/v1/market-data`

## [0.10.0] - 2025-02-14

### Added

- Phase 10: Local hardening closeout (Docker, health checks, metrics, config validation)
- Frontend feature gap closure: PIN challenge, broker credentials, advanced order types, dynamic watchlist
- Architecture documentation: `docs/design/ARCHITECTURE_HLD_LLD.md`
- Comprehensive system audit and enhancement plan

### Fixed

- TypeScript build errors in BrokersPage, WatchlistPanel, DashboardPage, PaperTradingTab
- Card component `title` prop type widened to `ReactNode`

## [0.9.0] - 2025-02-01

### Added

- 10-pod microservice architecture (Backend, Strategy Engine, Feed Processor, Worker, Simulation, Frontend, Monitoring)
- Shared packages: chetak-models, chetak-strategies, chetak-risk-common, chetak-config-common
- Docker Compose orchestration with TimescaleDB, Redis, Kafka (KRaft), Prometheus, Grafana
- gRPC tick streaming between Feed Processor and Strategy Engine
- OMS with order lifecycle, gateway, fill tracker, slippage monitor
- 5 built-in strategies: EMA Crossover, Momentum Intraday, ChartInk 920, Mean Reversion, ML Signal
- 4 broker feed adapters: Fyers, Zerodha, Upstox, Shoonya
- React frontend with dashboard, trading, strategies, simulation, orchestrator, broker management
- JWT authentication with refresh token rotation and CSRF protection
- Celery worker with ML training, EOD reconciliation, notification tasks
- Backtesting engine, paper trading engine, stock scanner
