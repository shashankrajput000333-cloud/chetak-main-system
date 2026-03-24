# 5-Layer Universe Management Pipeline — Design Document

> **Date**: 2026-03-24
> **Status**: Approved
> **Scope**: Wire existing building blocks into institutional-grade symbol management pipeline
> **Architecture**: Worker-Centric (Approach B) — AutoPilot owns symbol assignment, Brain reads

## Problem Statement

The platform has 202 instruments in DB, guru ranks 200 symbols every 15min, but scout subscribes to only 10 hardcoded symbols. 5 features are built but never consumed. 50+ config values are hardcoded with 10x capital mismatches across services.

Root cause: Components were built bottom-up in isolation across 20+ sessions. The horizontal feedback loops connecting intelligence (guru, scanner, autopilot) to execution (scout subscriptions, strategy symbols, brain evaluation) were never closed.

## Design Decisions

1. **Worker-Centric (Approach B)**: AutoPilot task (17:30 IST) owns universe→strategy symbol mapping. Brain just reads DB at pre-market. Follows QCLAW layering (worker writes, brain reads).
2. **Full replacement**: Guru top-20 replaces strategy bootstrap symbols. Bootstrap is initial seed only.
3. **All strategies × all symbols**: 19 strategies each evaluate all guru top-20 symbols. Capital (₹20K) naturally constrains to 4-5 positions.
4. **Session-boundary changes only**: Symbol subscriptions change at pre-open (09:10) only. Never during market hours. Fyers SDK subscribe() REPLACES entire list.

## 5-Layer Architecture

```
Layer 1: UNIVERSE DEFINITION (monthly + daily filters)
  ├── Nifty 200 membership (nifty200_symbols.json)
  ├── Price filter: ≤₹4,000 (MIS on ₹20K account)
  ├── Liquidity filter: ≥₹1Cr avg daily value
  └── Output: Filtered Master Universe (~100-150 stocks)

Layer 2: SIGNAL UNIVERSE (daily, 17:00 IST)
  ├── Cross-sectional feature scoring (momentum, volatility, sector)
  ├── L1 model scoring (when trained) or feature-proxy ranking
  ├── Sector diversification (max 5 per sector in top-20)
  ├── Versioned audit trail (universe:audit:{date})
  └── Output: Top-20 ranked symbols → Redis DB 3

Layer 3: TRADING UNIVERSE (daily, 17:30 IST via AutoPilot)
  ├── All strategies get ALL top-20 guru symbols
  ├── + benchmark symbols (NIFTY50, NIFTYBANK) always
  ├── + position-held symbols (from Redis positions snapshot)
  ├── UPDATE strategies.parameters.symbols in DB
  ├── Publish config:strategy_updated + engine:active_symbols
  └── Output: Strategy DB rows updated, Redis key published

Layer 4: DATA SUBSCRIPTION (session boundary, 09:10 IST)
  ├── Brain _pre_open: loads strategies (20+ symbols) → publish engine:active_symbols
  ├── Scout: receive pub/sub → resubscribe_all() → Fyers WebSocket REPLACE
  ├── Time gate: market-hours changes deferred to next pre-open
  ├── Position guard: never unsubscribe symbols with open positions
  ├── Tick verification: 30s watchdog for newly subscribed symbols
  └── Output: 20-30 symbols subscribed, ticks flowing

Layer 5: EXECUTION FILTER (per tick, unchanged)
  ├── Strategy evaluates all subscribed symbols
  ├── ML gate → Alpha gate → Regime sizing → Correlation sizing
  ├── Pre-trade validation (6 checks)
  └── Output: Orders submitted to OMS
```

## Data Flow (Approach B)

```
T-1 17:00 — Guru: rank_universe_premarket
  ├── Layer 1: price filter + liquidity filter
  ├── Layer 2: feature scoring + sector diversification
  └── Publish: universe:top20 + universe:audit → Redis DB 3

T-1 17:30 — AutoPilot: autopilot_daily (EXTENDED)
  ├── Read guru top-20 + performance + backtest
  ├── Layer 3: assign symbols to all strategies
  ├── UPDATE strategies table (symbols + is_active + risk_budget)
  ├── Publish config:strategy_updated
  └── Write engine:active_symbols → Redis DB 2

T   06:00 — Brain _pre_market
  └── Step 8: load strategies from DB (now has 20+ symbols per strategy)

T   09:10 — Brain _pre_open
  ├── Step 1: warmup all strategies (200 candles per NEW symbol)
  ├── Step 2: collect all_symbols from strategy configs
  ├── Step 2b (NEW): publish engine:active_symbols → Redis DB 2
  └── Step 2c (NEW): publish engine:symbols_updated notification

T   09:10 — Scout receives engine:symbols_updated
  ├── Read engine:active_symbols from Redis DB 2
  ├── SubscriptionManager.compute_diff() (audit log)
  └── resubscribe_all(full_list) → Fyers REPLACE (~2-5s gap, safe)

T   09:15 — Market open: 20+ symbols, all strategies active
```

## Work Packages

| WP | Layer | What | Files | Tests |
|----|-------|------|-------|-------|
| WP5 | Config | TradingDefaults + fix capital mismatches | chetak-config-common, config.py, autopilot, base.py | 6 |
| WP1 | L1 | Price + liquidity filters, monthly refresh | universe_ranking_tasks.py | 6 |
| WP2 | L2 | Real feature scoring + audit trail | universe_ranking_tasks.py | 4 |
| WP3 | L3 | AutoPilot symbol assignment + brain Redis publish | autopilot_tasks.py, daily_orchestrator.py | 10 |
| WP4 | L4 | Scout dynamic subscription + safety rails | main.py, processor.py, connection_manager.py | 12 |
| WP6 | Misc | Activate dormant features (SignalAggregator, ChartInk, Sector) | signal_service.py, chartink_scanner.py, 3 strategies | 8 |
| WP7 | Docs | Redis keys, contract tests, CLAUDE.md | CLAUDE.md, DATA_FLOWS.md, redis_keys.py | 6 |

**Total**: ~52 new tests | ~18 files modified | 3 new files

## Safety Rails

1. **Session-boundary only**: Subscriptions change at pre-open (09:10) only. Mid-session → deferred.
2. **Position guard**: SubscriptionManager.compute_diff() never unsubscribes symbols with open positions.
3. **Warmup**: 200 candles replayed per symbol at _pre_open(). New symbols get historical backfill.
4. **Benchmark protection**: NIFTY50 + NIFTYBANK always subscribed regardless of ranking.
5. **Fallback**: Scout falls back to hardcoded defaults if Redis empty (first boot).
6. **Audit**: Universe changes versioned in Redis with reasons (added/removed/kept).

## Library Constraints

- **Fyers SDK subscribe() REPLACES** entire list (not additive). Causes ~2-5s tick gap.
- **Latent bug**: `fyers_adapter.py:148` tracks additive but SDK replaces. Fixed by `resubscribe_all()`.
- **Fyers 5000 symbol limit**: Target 20-50 symbols (far below limit).
- **₹20K MIS account**: Max stock price ₹4,000. Position capacity 4-5 simultaneous.

## Dormant Features Activation

| Feature | Action | Effort |
|---------|--------|--------|
| SignalAggregator | Wire as opt-in combiner in signal_service (ENGINE_USE_AGGREGATOR flag) | Medium |
| ChartinkScanner | Publish results to Redis DB 3 for AutoPilot consumption | Low |
| SectorRotation | 3 strategies read _current_sector_phase for confidence adjustment | Low |
| IV Surface | Document only (needs ₹15K+ for options) | None |
| ABTester | Document only (needs larger position capacity) | None |
| StrategyScheduler | Document only (needs operational schedule) | None |
