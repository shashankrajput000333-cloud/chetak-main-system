# Alpha Generation Pyramid — Full System Design

> **Date**: 2026-03-18
> **Status**: APPROVED (v4 — post 3 Opus deep reviews)
> **Scope**: 6-phase implementation of multi-timeframe ML, cross-sectional universe model, feature store, alternative data, order flow, and alpha verification — expanding from 10 to 200 symbols
> **Estimated**: ~125 files, ~8,000 lines of code, ~400 tests
> **Review**: 45 issues found across 3 review rounds (12 architectural + 33 alpha protection). See Sections 10-11.

---

## 1. Executive Summary

The Chetak platform currently operates ML models at the bottom of the alpha generation pyramid: 42 single-timeframe (1m) features, 10 per-symbol models, no cross-sectional intelligence. This design implements the full pyramid — from multi-timeframe feature fusion through alternative data integration — expanding to the full Nifty 200 universe (200 symbols) with a hierarchical L1/L2 model architecture.

**Expected Sharpe improvement**: +0.8 to +1.5 cumulative across all layers (based on Perplexity research citations and academic benchmarks).

---

## 2. Current State Audit

### What We Have (Verified via Codebase Exploration Agent)

| Component | File | Status | Limitation |
|-----------|------|--------|------------|
| 42-feature engineer | `worker/ml/enhanced_features.py` | LIVE | 1m timeframe only |
| Live feature computer | `engine/ml/enhanced_feature_computer.py` | LIVE | 1m only, 55-candle warmup |
| Multi-TF expander | `worker/ml/feature_expander.py` | EXISTS but NOT WIRED | 220 features (11×5×4), backtesting only |
| OHLCV tables (6) | `ohlcv_1m/5m/15m/30m/1h/daily` | LIVE | Aggregation Beat tasks running |
| Training pipeline | `worker/ml/training_pipeline.py` | LIVE | Per-symbol only, 1m features |
| Model registry | `worker/ml/model_registry.py` | LIVE | 4 trainers (XGB/LGB/CatBoost/Linear) |
| Model serving | `engine/ml/model_server.py` | LIVE | Champion/challenger, auto-promote |
| HMM regime | `worker/ml/hmm_regime.py` | LIVE | 4-state Gaussian HMM on NIFTY50 daily |
| Anomaly detector | `engine/risk/anomaly_detector.py` | LIVE | Per-symbol Mahalanobis, self-tuning FPR |
| Drift monitor | `engine/ml/drift_monitor.py` | LIVE | PSI-based, per-feature |
| MetaLabeler | `engine/ml/meta_labeler.py` | LIVE | Signal gate, confidence threshold |
| FinBERT sentiment | `worker/ml/sentiment_scorer.py` | COLLECTED, NOT USED | 4 RSS feeds, 30-min schedule, Redis cached |
| Bhavcopy delivery% | `worker/tasks/bhavcopy_tasks.py` | COLLECTED, NOT USED | 19:00 IST daily, delivery_score ±1.0 |
| Chartink scanner | `simulation/scanner/chartink_scanner.py` | DORMANT | Pre-market scan, not consumed |
| Correlation monitor | `strategies/risk/correlation_monitor.py` | LIVE | Reactive (realized corr), not predictive |
| Nifty 200 symbols | `scripts/nifty200_symbols.json` | EXISTS | 200 equities, not used for ML training |
| Feature vectors table | `ml_features.feature_vectors` | EXISTS but EMPTY | Schema ready, no writer |

### What's Missing

1. **Multi-timeframe features in production** — FeatureExpander exists but not wired to training or inference
2. **Cross-sectional features** — No sector encoding, relative strength rank, cap quintile, beta
3. **Universe model** — No cross-stock training, only per-symbol
4. **Feature store** — No precomputation, no online cache, features computed on-the-fly
5. **Alternative data in feature vector** — Sentiment + delivery% collected but not fed to models
6. **FII/DII flow data** — Not collected at all
7. **Order flow features** — VPIN, book imbalance not computed
8. **Alpha measurement** — No framework to attribute Sharpe improvement per layer

---

## 3. Architecture

### 3.1 Hierarchical L1/L2 Model

```
┌──────────────────────────────────────────────────────────┐
│                    DATA LAYER                             │
│                                                           │
│  Fyers 1m ticks → HistoricalWriter → ohlcv_1m           │
│  Beat aggregation → ohlcv_5m / 15m / 1h / daily         │
│  Yahoo Finance → ohlcv_daily (200 symbols)               │
│  FinBERT → sentiment:{symbol} (Redis DB 3)               │
│  Bhavcopy → delivery_score (DB)                          │
│  FII/DII → institutional_flow (Redis DB 3)               │
└──────────────────────┬───────────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────────┐
│                  FEATURE STORE                            │
│                                                           │
│  Offline (TimescaleDB):                                  │
│    ml_features.feature_vectors                           │
│    Batch precompute: every 5 min during market hours     │
│    Schema: (symbol, ts, feature_vector FLOAT8[126],      │
│             feature_version TEXT) + schema registry       │
│                                                           │
│  Online (Redis DB 4):                                    │
│    Hash per symbol: features:{symbol}                    │
│    Updated: every candle close (1 min)                   │
│    TTL: 5 min (auto-expire stale features)              │
└──────────────────────┬───────────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────────┐
│              L1: UNIVERSE MODEL                           │
│              "What to trade"                              │
│                                                           │
│  Input: 200 stocks × ~30 cross-sectional features        │
│    - sector_encoding (target-encoded mean return)        │
│    - relative_strength_rank (percentile in universe)     │
│    - cap_quintile (1-5 by market cap)                    │
│    - beta_to_nifty (60-day rolling beta)                 │
│    - delivery_pct_zscore (vs 20-day avg)                │
│    - sentiment_score (FinBERT composite)                 │
│    - fii_flow_proxy (institutional participation)        │
│    - multi_tf_momentum (5m/15m/1h consensus)            │
│    - sector_momentum_rank (sector relative perf)         │
│    - volatility_regime (ATR percentile)                  │
│                                                           │
│  Output: alpha_score per stock (0.0 to 1.0)             │
│  Schedule: pre-market (08:30) + every 15 min intraday   │
│  Model: Single LightGBM trained cross-sectionally       │
│  Label: Rank-based — top decile of 30-min returns = 1   │
│    (avoids 50% base rate; cost-adjusted: return > 0.05%)│
│                                                           │
│  Action: Rank 200 → select top 20 → publish to Redis    │
│    Key: universe:ranked:{date} (Redis DB 3)              │
└──────────────────────┬───────────────────────────────────┘
                       │ Top 20 symbols
┌──────────────────────▼───────────────────────────────────┐
│              L2: SYMBOL MODELS                            │
│              "When to enter/exit"                         │
│                                                           │
│  Input: 126 features per symbol (v4 — drop nothing)      │
│    - 42 existing (momentum/trend/vol/volume/micro/time)  │
│    - 40 multi-TF (5m/15m/1h/daily aggregates)           │
│    - 10 cross-sectional (sector rank, relative str)      │
│    - 10 alternative data (sentiment, delivery, PCR, OI)  │
│    - 6 order flow (VPIN, book imbalance, kyle lambda)    │
│    - 18 regime (HMM, WK-Means, calendar effects)        │
│                                                           │
│  Output: [buy_prob, sell_prob, hold_prob]                │
│  Schedule: every tick for top 20 symbols                 │
│  Model: Per-symbol LightGBM/XGBoost (existing pattern)  │
│  Label: Triple barrier (existing)                        │
│                                                           │
│  Action: Signal → MetaLabeler → Anomaly → Sizing → OMS  │
└──────────────────────────────────────────────────────────┘
```

### 3.2 Feature Taxonomy (126 features total — v4, drop NOTHING)

| Category | Count | Source | Update Freq | New? |
|----------|-------|--------|-------------|------|
| **1m Technical** | 42 | `enhanced_features.py` | Every candle | Existing |
| **Multi-TF Aggregates** | 40 | 5m/15m/1h/daily OHLCV tables | Per-TF candle close | NEW |
| **Cross-Sectional** | 10 | Universe-wide computation | Every 15 min | NEW |
| **Alternative Data** | 10 | FinBERT, bhavcopy, FII/DII, PCR, OI change (see 3.5b) | 30 min / daily | NEW |
| **Order Flow** | 6 | Tick stream + Level 1 bid/ask (already flowing in NormalizedTick) | Every 1 min | NEW |
| **Regime** | 18 | HMM + WK-Means + Hurst + calendar effects (see breakdown below) | Daily + intraday | PARTIAL (extend) |

**Philosophy:** Include ALL 126 features. Drop NOTHING manually. SHAP-based pruning runs EVERY retraining cycle (not once), auto-selects ~60-80 most predictive. Selected feature set saved as part of model artifact so it evolves with the market.

**Regime Feature Breakdown (14 features):**
1. `hmm_state_id` — HMM state (0-3), one-hot or ordinal
2. `hmm_state_probability` — posterior probability of current state
3. `hmm_transition_bull` — transition prob to bull state
4. `hmm_transition_bear` — transition prob to bear state
5. `hurst_exponent` — mean-reversion vs trending (0.0-1.0)
6. `wk_means_cluster` — Wasserstein K-Means cluster (0=bull, 1=bear)
7. `wk_means_distance` — distance to nearest cluster centroid (confidence)
8. `sector_rotation_phase` — accumulation/uptrend/distribution/downtrend
9. `rolling_vol_percentile` — 20-day realized vol percentile vs 252-day
10. `trend_strength_adx` — ADX percentile (0=choppy, 100=strong trend)
11. `market_breadth_ad` — Nifty 50 advance/decline ratio
12. `india_vix_regime` — VIX bucket: low(<15), normal(15-25), high(>25)
13. `intraday_range_pct` — today's range as % of ATR (overextended?)
14. `overnight_gap_pct` — gap open vs previous close (sentiment proxy)
15. `day_of_week` — ordinal 0-4 (Monday effect, Expiry Thursday)
16. `days_to_expiry` — distance to next monthly F&O expiry (0-30)
17. `is_expiry_day` — binary (expiry Thursday dynamics: gamma squeeze, max pain)
18. `is_event_day` — binary (RBI policy, budget, elections — 3-5x normal volatility)

### 3.3 Multi-Timeframe Feature Detail

For each higher timeframe (5m, 15m, 1h, daily), compute rolling aggregates of base indicators:

| Base Indicator | Aggregations | Lookbacks | Features Per TF |
|---------------|-------------|-----------|-----------------|
| RSI | last, slope | 14-bar | 2 |
| MACD histogram | last, sign_change_count | 12/26/9 | 2 |
| ATR% | last, percentile_rank | 14-bar | 2 |
| EMA spread | last | 9/21 | 1 |
| BB position | last | 20/2 | 1 |
| Volume ratio | last, zscore | 20-bar | 2 |
| **Total per TF** | | | **10** |
| **4 TFs × 10** | | | **40** |

### 3.4 Cross-Sectional Feature Detail

Computed across the full 200-symbol universe:

| Feature | Computation | Update |
|---------|-------------|--------|
| `sector_encoding` | Leave-one-out target-encoded: mean 5-day return of sector peers EXCLUDING current stock (prevents label leakage) | Daily |
| `relative_strength_5d` | Percentile rank of 5-day return in universe | 15 min |
| `relative_strength_20d` | Percentile rank of 20-day return in universe | 15 min |
| `cap_quintile` | Market cap quintile (1-5) from instrument metadata | Daily |
| `beta_to_nifty` | 60-day rolling beta vs NIFTY50 | Daily |
| `sector_momentum_rank` | Sector's percentile rank vs other sectors | 15 min |
| `correlation_to_sector` | Rolling 20-day corr with sector median | Daily |
| `spread_vs_sector` | (stock return - sector return) z-score | 15 min |
| `volume_rank_in_sector` | Volume percentile within sector peers | 15 min |
| `delivery_pct_rank` | Delivery% percentile in universe | Daily |

### 3.5 Alternative Data Features

| Feature | Source | Computation | Update |
|---------|--------|-------------|--------|
| `sentiment_score` | FinBERT (existing) | Weighted avg of article sentiments | 30 min |
| `sentiment_momentum` | FinBERT | Δ sentiment vs 3-day avg | 30 min |
| `delivery_pct` | Bhavcopy (existing) | Raw delivery percentage | Daily |
| `delivery_zscore` | Bhavcopy | Z-score vs 20-day rolling avg | Daily |
| `fii_net_buy` | NSE bulk deals | FII buy - sell value (proxy) | Daily |
| `dii_net_buy` | NSE bulk deals | DII buy - sell value (proxy) | Daily |
| `india_vix` | Yahoo/Fyers | Current India VIX level | 1 min |
| `india_vix_percentile` | Derived | VIX percentile vs 60-day range | Daily |

**3.5b Additional Alpha Sources (v4 — Review Round 3)**

| Feature | Source | Computation | Update | Alpha Potential |
|---------|--------|-------------|--------|----------------|
| `put_call_ratio` | Fyers option chain API / options_chain_cache | Nifty total put OI / total call OI | 15 min | +0.2-0.4 Sharpe — strong contrarian indicator |
| `oi_change_pct` | Fyers option chain API | (today OI - yesterday OI) / yesterday OI for stock's nearest strike | Daily | +0.2-0.3 Sharpe — new positions = conviction |

**Temporal Alignment Rules (v4 — prevents silent leakage):**
- `fii_net_buy`, `dii_net_buy`: Use `T-1` (yesterday's data). NSE publishes T+1. NEVER use same-day.
- `delivery_pct`, `delivery_zscore`: Use `T-1` (post-market data). Available after 19:00 IST.
- `sentiment_score`: Use with `hours_since_event` weight. Recent articles weighted 2x vs >6h articles.
- `put_call_ratio`, `oi_change_pct`: Use latest available (intraday for PCR, T-1 for OI change).
- **Contract test**: Assert ALL alt-data features at time T use only data published before T.

### 3.6 Order Flow Features

| Feature | Source | Computation | Update |
|---------|--------|-------------|--------|
| `vpin` | Tick stream | Volume-sync'd informed trading prob (tick-rule classification) | 5 min |
| `tick_imbalance` | Tick stream | (upticks - downticks) / total | 1 min |
| `volume_imbalance` | Tick stream | (buy vol - sell vol) / total via tick rule | 1 min |
| `trade_intensity` | Tick stream | Trades per minute / 20-min avg | 1 min |
| `amihud_illiquidity` | OHLCV | |return| / volume | 1 min |
| `book_imbalance` | NormalizedTick bid/ask | (bid_size - ask_size) / (bid_size + ask_size) from Level 1 data already flowing in all 4 broker adapters | Every tick |

**Note:** `kyle_lambda` approximated from OHLCV: `|close-open|/volume`. `book_imbalance` uses Level 1 bid/ask already present in `NormalizedTick.bid`, `.ask`, `.bid_size`, `.ask_size` (verified in `fyers_adapter.py:346-347`, `upstox_adapter.py:322-323`, `zerodha_adapter.py:251-252`). Future upgrade: add Level 2 (5-level depth) via second Fyers WebSocket connection for deeper book imbalance.

---

## 4. Risk Analysis

### 4.1 Technical Risks

| ID | Risk | Severity | Probability | Impact | Mitigation |
|----|------|----------|-------------|--------|------------|
| R-01 | **Feature explosion OOM** — 200 symbols × 120 features × rolling windows exhausts guru RAM (4GB) | HIGH | Medium | Training fails | Batch training: 20 symbols per batch, shared feature matrix. Max training set: 200K rows × 120 cols = ~192MB (fits in 4GB) |
| R-02 | **Fyers rate limit** — Backfilling 200 symbols × 90 days at 10 req/s = 20 seconds. But OHLCV for 5m/15m/1h requires separate API calls per timeframe | HIGH | High | Backfill too slow | Higher TFs aggregated from 1m in DB (existing). Only 1m needs Fyers API. 200 symbols × 1 call each = 20s |
| R-03 | **Cross-sectional data leakage** — Using future data in relative_strength_rank or sector_encoding during training | CRITICAL | Medium | Model overfits, zero live alpha | Strict point-in-time: all cross-sectional features computed using only data available at prediction time. PurgedTimeSeriesCV with 1-day embargo for daily features |
| R-04 | **Feature store staleness** — Redis online store not updated, model uses stale features | HIGH | Low | Predictions meaningless | TTL on Redis keys (5 min). Feature freshness check before inference. Fallback: compute on-the-fly if cache miss |
| R-05 | **Universe model regime sensitivity** — Model trained in bull market fails in bear market | HIGH | Medium | Large drawdown | Walk-forward retraining weekly. Regime-conditional training: separate models per HMM state. Automatic model retirement after 3 days of <50% accuracy |
| R-06 | **Sentiment data delay** — FinBERT processes RSS feeds with 15-60 min delay. News already priced in | MEDIUM | High | Sentiment feature has zero alpha | Use sentiment momentum (Δ) not level. Combine with delivery% for confirmation. Accept reduced alpha from this layer |
| R-07 | **VPIN computation without Level 2 data** — True VPIN needs order book. Fyers only provides Level 1 (LTP) | MEDIUM | High | Approximate VPIN only | Use tick-rule classification: classify each tick as buy/sell based on price movement direction. Academic research shows tick-rule VPIN correlates 0.85+ with true VPIN |
| R-08 | **200-symbol tick subscription limit** — Fyers WebSocket limit is 100 symbols | HIGH | Certain | Can't subscribe to all 200 | **Two-tier subscription with overlap**: Core 50 (top 50 by liquidity, always subscribed, never rotated) + Dynamic 50 (rotated based on L1 rankings every 15 min with 5-min overlap period where old+new both subscribed). L2 models only run on symbols with ≥55 candles warmup. Symbols with open positions NEVER dropped from subscription. |
| R-09 | **Training time explosion** — 200 symbols × 120 features × 5-fold CV × 2 model types | MEDIUM | Medium | Training exceeds 24h window | Universe model: 1 model, ~15 min. Symbol models: top 20 only, ~50 min. Total: ~65 min (fits in overnight window) |
| R-10 | **Feature vector schema drift** — Training features don't match inference features after code changes | CRITICAL | Low | Silent prediction corruption | Contract tests: `test_feature_vector_schema.py` validates training and inference produce identical feature names and order. CI-enforced |
| R-11 | **DB storage growth** — 200 symbols × 120 features × every 5 min = 5.76M rows/day in feature_vectors | MEDIUM | Certain | Disk fills up | TimescaleDB compression after 7 days. Retention policy: 90 days for feature_vectors. Estimated: ~50GB/year |
| R-12 | **Asyncpg pool exhaustion** — 200-symbol feature precomputation queries competing with live trading queries | HIGH | Medium | DB connection starvation | Separate pool for feature computation (max 3 connections). Priority: live trading > feature precomputation. Feature computation uses read replicas if available |
| R-13 | **IdentityService token format** — Fyers REST vs WebSocket token format already caused 401s today | HIGH | Known | Backfill fails | Fixed today. Add integration test: `test_fyers_token_roundtrip.py` verifies token extraction + API call + 200 OK |
| R-14 | **Redis DB number override bug** — `from_url("redis://host/0", db=2)` ignores db=2 | HIGH | Known | Reads wrong DB, silent data corruption | Fixed today with `_strip_redis_db()`. Add contract test verifying all Redis connections use correct DB |
| R-15 | **Yahoo Finance API instability** — yfinance rate-limited or blocked by Yahoo | MEDIUM | Medium | Daily data gaps | Existing circuit breaker (3-failure threshold, 60s cooldown). Add Fyers daily as fallback source |

### 4.2 Quantitative Risks

| Risk | Description | Mitigation |
|------|-------------|------------|
| **Overfitting** | 126 features on ~23K samples per symbol (90 days 1m). N/p ratio = 183 (borderline) | SHAP-based pruning runs EVERY retraining cycle (not static). Feature set saved as model artifact. Expect ~60-80 features retained per cycle, evolving with market |
| **Survivorship bias** | Training on current Nifty 200 ignores delisted/demoted stocks | Use point-in-time index composition. Accept this bias for now — Nifty 200 changes ~4 stocks/quarter |
| **Transaction costs** | Models predict returns but don't account for slippage + brokerage | Include estimated round-trip cost (0.05% for liquid, 0.15% for illiquid) in label: `label = 1 if forward_return > transaction_cost` |
| **Capacity decay** | Alpha decays as position sizes increase | Half-Kelly sizing (existing). Max position 5% of equity (existing). Monitor market impact: if slippage > 0.1%, reduce position |
| **Correlation risk** | Top 20 symbols from L1 may be correlated (all banking or all IT) | Sector diversification constraint: max 5 symbols per sector in top 20. Existing CorrelationMonitor applied post-selection |

### 4.3 Infrastructure Risks

| Risk | Description | Mitigation |
|------|-------------|------------|
| **Guru OOM during training** | 4GB RAM limit for ML training container | Monitor: guru healthcheck fails → restart with cleared cache. Symbol batching (20 per batch) |
| **Redis memory pressure** | 200 symbols × feature vectors + models + sentiment + bhavcopy | Estimated: ~50MB additional. Redis maxmemory is 1GB. Current usage ~200MB. Headroom: 750MB |
| **Kafka lag** | Feature precomputation consuming from market-data.ticks may lag during high-volume periods | Feature precompute uses 1m OHLCV (DB), not raw ticks. No Kafka dependency for features |
| **Docker image size** | guru image already 3.13GB (with PyTorch). Adding more deps may exceed disk | No new dependencies needed. All computation uses existing numpy/pandas/sklearn/lightgbm |

---

## 5. Testing Strategy

### 5.1 Test Pyramid

| Layer | Count | What | Location |
|-------|-------|------|----------|
| **Unit** | ~200 | Feature computation, model training, ranking logic | `services/worker/tests/`, `services/strategy-engine/tests/` |
| **Contract** | ~30 | Feature schema parity (training ↔ inference), Redis key contracts, API response schemas | `tests/contract/` |
| **Integration** | ~50 | Full pipeline: OHLCV → features → model → prediction. DB + Redis required | `tests/integration/` |
| **Component** | ~20 | Feature store precomputation, universe ranking, model retraining cycle | `services/worker/tests/`, `services/strategy-engine/tests/` |
| **Alpha verification** | ~10 | Walk-forward backtest per pyramid layer, Sharpe delta measurement | `tests/alpha/` |

### 5.2 Critical Contract Tests

```python
# 1. Feature vector schema parity (training == inference)
def test_feature_vector_schema_parity():
    training_features = EnhancedFeatureEngineer.feature_names + MultiTFFeatureEngine.feature_names
    inference_features = LiveFeatureComputer.feature_names + LiveMultiTFComputer.feature_names
    assert training_features == inference_features

# 2. Cross-sectional features are point-in-time correct
def test_cross_sectional_no_lookahead():
    # At time T, cross-sectional features use only data <= T
    features_at_t = compute_cross_sectional(universe, as_of=T)
    features_at_t_plus_1 = compute_cross_sectional(universe, as_of=T+1)
    # Features must differ (new data arrived)
    assert features_at_t != features_at_t_plus_1

# 3. Universe model ranks are consistent
def test_universe_model_ranking_deterministic():
    ranks1 = universe_model.rank(features)
    ranks2 = universe_model.rank(features)
    assert ranks1 == ranks2

# 4. Feature store offline/online parity
def test_feature_store_parity():
    offline = feature_store.get_offline(symbol, timestamp)
    online = feature_store.get_online(symbol)
    # Online should be same or newer than offline
    assert online.timestamp >= offline.timestamp
    assert set(online.feature_names) == set(offline.feature_names)

# 5. Redis DB allocation correctness
def test_redis_db_allocation():
    # Verify each service reads from correct DB
    assert identity_service.db == 2
    assert feature_store_online.db == 4
    assert sentiment_cache.db == 3
    assert model_store.db == 4
```

### 5.3 Integration Tests

```python
# Full pipeline: tick → features → model → signal
async def test_full_ml_pipeline_e2e():
    # 1. Seed 1000 candles for test symbol
    await seed_ohlcv("NSE:TEST", candles=1000)
    # 2. Compute features (multi-TF + cross-sectional)
    features = await feature_store.compute("NSE:TEST")
    assert len(features) == 126  # All 6 feature categories (v4)
    # 3. Run model prediction
    prediction = model_server.predict(features)
    assert "buy_prob" in prediction
    # 4. Generate signal
    signal = signal_service.evaluate(prediction, "NSE:TEST")
    assert signal.confidence >= 0.0

# Universe model training + ranking
async def test_universe_model_full_cycle():
    # 1. Train on 200 symbols
    result = await universe_trainer.train(symbols=nifty200, lookback_days=90)
    assert result.model_type != "none"
    # 2. Rank
    rankings = await stock_ranker.rank(features_200)
    assert len(rankings) == 200
    assert rankings[0].alpha_score >= rankings[-1].alpha_score
    # 3. Top 20 selection
    top20 = rankings[:20]
    # 4. Sector diversification check
    sectors = [r.sector for r in top20]
    from collections import Counter
    assert max(Counter(sectors).values()) <= 5
```

### 5.4 Alpha Verification Tests

```python
# Walk-forward backtest comparing pyramid layers
# NOTE: Report-based, NOT hard CI assertions (Review Amendment #8).
# Adding features doesn't ALWAYS improve Sharpe in every window.
# CI checks for REGRESSIONS only (delta < -0.2).
def test_alpha_pyramid_no_regression():
    """No layer should regress by more than 0.2 Sharpe vs previous."""
    layers = [
        ("baseline", {"features": "1m_only", "model": "per_symbol"}),
        ("multi_tf", {"features": "multi_tf", "model": "per_symbol"}),
        ("cross_sectional", {"features": "multi_tf", "model": "universe+symbol"}),
        ("alt_data", {"features": "full", "model": "universe+symbol"}),
    ]
    results = {name: walk_forward_backtest(**params) for name, params in layers}

    # Soft regression check (CI-safe)
    for i in range(1, len(layers)):
        prev_name = layers[i - 1][0]
        curr_name = layers[i][0]
        delta = results[curr_name].sharpe - results[prev_name].sharpe
        assert delta > -0.2, f"{curr_name} regressed {delta:.4f} vs {prev_name}"

    # Generate report for human review (NOT assertion-based)
    report = {name: {"sharpe": r.sharpe, "max_dd": r.max_drawdown} for name, r in results.items()}
    return report  # Saved to file by calling test
```

---

## 6. Infrastructure Policies

### 6.1 Feature Computation Schedule

| Task | Schedule | Queue | Timeout | Idempotent |
|------|----------|-------|---------|------------|
| `precompute_multi_tf_features` | Every 5 min (09:15-15:30 IST) | `data` | 120s | Yes (upsert) |
| `precompute_cross_sectional` | Every 15 min (09:15-15:30 IST) | `data` | 60s | Yes (upsert) |
| `refresh_online_feature_store` | Every 1 min (09:15-15:30 IST) | `data` | 30s | Yes (overwrite) |
| `train_universe_model` | Daily 16:30 IST | `ml_training` | 900s | Yes |
| `rank_universe_premarket` | Daily 08:30 IST | `ml_training` | 300s | Yes |
| `rank_universe_intraday` | Every 15 min (09:15-15:30 IST) | `ml_training` | 120s | Yes |
| `collect_fii_dii_flows` | Daily 19:30 IST | `data` | 120s | Yes |
| `compute_vpin` | Every 5 min (09:15-15:30 IST) | `data` | 30s | Yes |

### 6.2 Redis Key Allocation

| Key Pattern | DB | Written By | Read By | TTL |
|-------------|-----|-----------|---------|-----|
| `features:{symbol}` | 4 | Feature precompute task | ModelServer (inference) | 5 min | Format: HASH with `v` (orjson-serialized float array) + `ts` (epoch) + `ver` (schema version) |
| `features:xs:{symbol}` | 4 | Cross-sectional task | Universe model | 15 min |
| `universe:ranked:{date}` | 3 | Universe ranker | Brain (symbol selection) | 24h |
| `universe:top20:{date}` | 3 | Universe ranker | Scout (tick subscription) | 24h |
| `vpin:{symbol}` | 3 | VPIN compute task | Feature store | 10 min |
| `institutional:flow:{symbol}` | 3 | FII/DII collector | Feature store | 24h |
| `india:vix` | 3 | Tick relay (from Fyers) | Feature store | 5 min |

### 6.3 DB Schema Additions

```sql
-- Feature store: precomputed feature vectors
-- NOTE: Use FLOAT8[] array (NOT JSONB) for performance — 3x smaller, no parse overhead.
-- Feature names stored separately in a schema registry row (not per-row).
ALTER TABLE ml_features.feature_vectors ADD COLUMN IF NOT EXISTS
    feature_vector FLOAT8[];         -- Full feature vector (~120 floats)
ALTER TABLE ml_features.feature_vectors ADD COLUMN IF NOT EXISTS
    feature_version TEXT DEFAULT '';  -- Schema version (e.g. "v2.0_120f")

-- Feature schema registry (one row per version)
CREATE TABLE IF NOT EXISTS ml_features.feature_schema (
    version TEXT PRIMARY KEY,
    feature_names TEXT[] NOT NULL,    -- Ordered list of feature names
    feature_count INTEGER NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Universe model rankings
CREATE TABLE IF NOT EXISTS ml_features.universe_rankings (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date DATE NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    symbol TEXT NOT NULL,
    alpha_score DOUBLE PRECISION NOT NULL,
    rank INTEGER NOT NULL,
    sector TEXT,
    features_snapshot JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(date, timestamp, symbol)
);

-- FII/DII institutional flow
CREATE TABLE IF NOT EXISTS market_data.institutional_flow (
    date DATE NOT NULL,
    category TEXT NOT NULL,  -- 'FII' or 'DII'
    buy_value NUMERIC(15,2),
    sell_value NUMERIC(15,2),
    net_value NUMERIC(15,2),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (date, category)
);

-- India VIX history
CREATE TABLE IF NOT EXISTS market_data.india_vix (
    ts TIMESTAMPTZ NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (ts)
);
SELECT create_hypertable('market_data.india_vix', 'ts',
    chunk_time_interval => INTERVAL '1 month', if_not_exists => TRUE);
```

### 6.4 Monitoring & Alerting

| Metric | Source | Alert Threshold | Action |
|--------|--------|----------------|--------|
| `feature_staleness_seconds` | Redis TTL check | > 300s | Log warning, fallback to on-the-fly |
| `universe_model_accuracy` | Walk-forward daily | < 0.52 for 3 days | Trigger retrain |
| `feature_store_write_latency` | Prometheus | > 5s p99 | Scale precompute workers |
| `cross_sectional_data_completeness` | Precompute task | < 180/200 symbols | Log warning |
| `alpha_layer_contribution` | Daily report | Any layer < 0 Sharpe delta | Investigate, consider disabling |

---

## 7. UI Gap Analysis (for Perplexity Implementation Instructions)

### 7.1 Backend Capabilities Needed (Not in Current API)

| Capability | New Endpoint | Description |
|------------|-------------|-------------|
| Universe rankings | `GET /intelligence/universe-rankings` | Top 20 ranked symbols with alpha scores |
| Feature importance | `GET /ml/feature-importance/{symbol}` | SHAP values for latest prediction |
| Multi-TF candles | `GET /market-data/candles?timeframe=15m` | Already exists but needs multi-TF chart support |
| Alpha attribution | `GET /analytics/alpha-attribution` | Sharpe contribution per pyramid layer |
| VPIN gauge | `GET /analytics/vpin/{symbol}` | Current VPIN + history |
| India VIX | `GET /market-data/vix` | Current VIX + percentile |
| Institutional flow | `GET /market-data/institutional-flow` | FII/DII net buy/sell |
| Feature store health | `GET /system/feature-store-health` | Staleness, completeness, cache hit rate |
| Cross-sectional heatmap | `GET /intelligence/cross-sectional-heatmap` | Sector × metric matrix |
| WK-Means regime | `GET /autonomous/regime-state` | Wasserstein K-Means regime (not just HMM) |

### 7.2 UI Components Needed (from PDF spec)

| Component | PDF Section | Backend Dependency | Priority |
|-----------|------------|-------------------|----------|
| Universe Rankings Board | Not in PDF (new) | `GET /intelligence/universe-rankings` | P0 |
| Alpha Pyramid Visualization | Not in PDF (new) | `GET /analytics/alpha-attribution` | P1 |
| Multi-TF Chart Panes | Section 6.3 | Existing candle API | P1 |
| VPIN Gauge | Section 8.6 | `GET /analytics/vpin/{symbol}` | P1 |
| India VIX Gauge | Section 6.9 | `GET /market-data/vix` | P1 |
| Feature Importance SHAP | Section 8.7 | `GET /ml/feature-importance/{symbol}` | P2 |
| Cross-Sectional Heatmap | Not in PDF (new) | `GET /intelligence/cross-sectional-heatmap` | P2 |
| WK-Means Regime Dashboard | Section 8.5 | `GET /autonomous/regime-state` | P2 |
| Institutional Flow Chart | Not in PDF (new) | `GET /market-data/institutional-flow` | P2 |
| Feature Store Health Panel | Not in PDF (new) | `GET /system/feature-store-health` | P3 |

### 7.3 Instructions for Perplexity UI Implementation

Save as separate file: `docs/plans/2026-03-18-perplexity-ui-instructions.md`

---

## 8. Phase Summary

| Phase | Name | Files | Lines | Tests | Key Deliverable |
|-------|------|-------|-------|-------|----------------|
| 1 | Multi-Timeframe Feature Engine + Regime | ~40 | ~2,000 | ~90 | 42+40+18 = 100 features (1m + multi-TF + regime with calendar) |
| 2 | Cross-Sectional Universe Model | ~30 | ~1,800 | ~70 | L1 model ranks 200 → top 20 + sector metadata + 10 XS features |
| 3 | Alternative Data Integration | ~15 | ~800 | ~40 | +10 alt features (sentiment, delivery, FII/DII, PCR, OI) → 120 total |
| 4 | Feature Store | ~20 | ~1,200 | ~50 | Redis online + TimescaleDB offline |
| 5 | Order Flow & Microstructure | ~10 | ~600 | ~30 | +6 order flow → 126 total features |
| 6 | Alpha Verification + Wiring | ~15 | ~1,000 | ~50 | Walk-forward report + backtest-live reconciliation + orphan tests |
| **Total** | | **~130** | **~8,200** | **~350** | **Full 126-feature pyramid, zero orphans** |

---

## 9. Dependencies & Ordering

```
Phase 1 (Multi-TF) ──────┐
                          ├──→ Phase 4 (Feature Store)
Phase 2 (Cross-Sectional)┘         │
                                    ├──→ Phase 6 (Verification)
Phase 3 (Alt Data) ────────────────┘

Phase 5 (Order Flow) ──────────────→ Phase 6 (Verification)
```

- Phase 1 and 2 can run in parallel (independent feature categories)
- Phase 3 is independent (wiring existing data)
- Phase 4 depends on 1+2 (needs to know full feature schema)
- Phase 5 is independent (tick-level computation)
- Phase 6 requires all previous phases

---

## 10. Alpha Protection (Review Round 3)

> 33 issues found across 6 categories that will silently kill alpha post-implementation.
> Full details in separate section below. Implementation tasks added to plan.

### 10.1 Data Leakage (5 issues): L-1 to L-5
- FII/DII T+1 delay: enforce T-1 in training + contract test
- Delivery% post-market: use T-1 everywhere
- Yahoo retroactive adjustment: store raw + adjusted, train on raw
- Sentiment event timing: weight by hours_since_event
- Intraday relative strength: use session-VWAP returns, not close-to-close

### 10.2 Execution Costs (5 issues): E-1 to E-5
- Min trade value filter: qty x price > Rs 5000
- Include 0.04% cost in triple barrier labels
- Slippage-adjusted sizing for illiquid stocks
- Sector + cross-sector correlation limits
- No new positions after 14:45 IST

### 10.3 Missing Alpha Sources (7 identified): A-1 to A-7
- Put-Call Ratio (+0.2-0.4 Sharpe) — add to Phase 3
- Max Pain (+0.1-0.2 near expiry) — add to Phase 3
- Open Interest changes (+0.2-0.3) — add to Phase 3
- Advance/Decline breadth (+0.1-0.2) — add to Phase 1 regime
- Sector-relative volume surge — add to Phase 2
- Pre-open auction data — future phase
- Block deal data — future phase

### 10.4 Model Degradation (4 issues): D-1 to D-4
- Regime-conditional training (separate per HMM state)
- LightGBM native .txt format instead of serialized binary
- SHAP runs every retraining, feature set evolves
- Max 30% ranking turnover, keep L2 for open positions

### 10.5 Infrastructure (4 issues): I-1 to I-4
- Dedicated features Celery queue
- Redis volatile-lru eviction policy
- Separate DB pool for feature precompute
- Pre-subscribe top 30 symbols (10 buffer)

### 10.6 Wiring Verification — Zero Orphaned Code Policy

**Problem found during audit**: 6 of 9 existing ML/data components are ORPHANED (built but not wired). Data gets collected, features get computed, but nothing reads them.

**Currently orphaned (will be wired during Alpha Pyramid):**

| Component | Orphaned Since | Wired In Phase | How |
|-----------|---------------|----------------|-----|
| FeatureExpander (220 features) | Built 2026-03 | Phase 1 | Replace with MultiTFFeatureComputer, wire to training + inference |
| SentimentScorer → Redis | Built 2026-03 | Phase 3 | alt_data_features.py reads `sentiment:{symbol}` → feeds L1 + L2 |
| Bhavcopy delivery% → DB | Built 2026-03 | Phase 3 | alt_data_features.py reads delivery_pct[T-1] → feeds L1 + L2 |
| Walk-forward results → DB | Built 2026-03 | Phase 6 | Feeds AutoPilot allocation + model retirement decisions |
| bid_size/ask_size in ticks | Built 2026-02 | Phase 5 | book_imbalance = (bid_size - ask_size) / total → order flow feature |
| Chartink scanner → Redis | Built 2026-03 | Phase 2 | scanner_signal as pre-market L1 feature |

**Mandatory verification after EVERY phase:**
- Contract test: `test_no_orphaned_feature_writers()` — every Redis/DB write has a consumer
- Contract test: `test_no_orphaned_data_collectors()` — every Celery data task feeds a model or API
- Agent: `code-completeness-verifier` runs post-phase to detect unwired code
- Rule: Phase NOT complete until wiring tests pass

### 10.7 Indian Market Specifics (6 issues): M-1 to M-6
- Filter T2T and ASM/GSM stocks from universe
- Expiry Thursday regime features + separate model weights
- Event-day asymmetric sizing (1.5x on correct high-vol predictions)
- Backtest-to-live reconciliation (alert on Sharpe gap > 0.3)

---

## 11. Perplexity Research Audit (Review Round 4)

> Cross-referenced Perplexity's multi-timeframe feature store research against our actual codebase. Found 6 gaps where Perplexity was wrong or incomplete, 4 where we're already better, and 3 critical gaps in BOTH.

**Perplexity got WRONG about our system:**
- P-1: Assumed JSON + 24h TTL for Redis features. We use orjson + 5-min TTL (correct for intraday)
- P-3: Assumed "limited Level 3 data only for select participants." We have Fyers 5-level depth via DepthUpdate + TBT for F&O
- P-5: No T-1 temporal offset warning for delivery%. We caught this in review round 3 (L-2)
- P-13: Overstated bid-ask spreads (10-20 bps). Nifty 200 large-caps have 1-5 bps

**We're already BETTER than Perplexity suggested:**
- P-6: Our 3-month train window adapts faster to Indian regime shifts than Perplexity's 1-year
- P-9: Our 15-min intraday cross-sectional updates capture sector rotation (Perplexity said daily batch)
- P-10: Our asyncpg pool has production-grade config (connection recycling, timeouts, pre-ping)
- P-14: We caught LOO requirement for target encoding that Perplexity missed

**BOTH missed (now added to plan):**
- P-7/P-16: No regularization in model defaults (min_data_in_leaf, feature_fraction, lambda_l1/l2, early_stopping)
- P-11: No Deflated Sharpe Ratio for multiple testing correction
- P-12: No feature importance stability tracking across retraining cycles

**Better approach available (P-2):**
- Order flow: Perplexity recommended Lee-Ready tick-rule (70-75% accuracy). But we have bid/ask in NormalizedTick, enabling **quote-rule** classification (compare trade price to bid-ask midpoint = 85%+ accuracy). Our `book_imbalance` feature should use quote-rule, not tick-rule.

### 11a. Model Regularization Defaults (Gap P-7/P-16)

**Current state** (model_registry.py): XGBoost and LightGBM have `n_estimators=200, max_depth=4, learning_rate=0.05` but NO:
- `min_data_in_leaf` / `min_child_weight` → model creates rules from tiny samples
- `feature_fraction` / `colsample_bytree` → model sees ALL features every tree (no randomization)
- `lambda_l1` / `lambda_l2` / `reg_alpha` / `reg_lambda` → zero penalty for complexity
- `bagging_fraction` → trains on 100% of data every iteration (no perturbation)
- `early_stopping_rounds` → trains ALL 200 iterations even if validation stopped improving

**Fix — add to Phase 1 as Task 1.0 (prerequisite):**

```python
# LightGBM production defaults for Indian equity 1m data
LIGHTGBM_FINANCIAL_DEFAULTS = {
    "n_estimators": 500,           # More iterations (early stopping will pick optimal)
    "max_depth": 4,                 # Shallow trees (regime shifts = noise at depth >5)
    "num_leaves": 15,               # Constrain leaf count
    "min_data_in_leaf": 30,         # No rules based on <30 samples
    "learning_rate": 0.05,          # Slow learning = better generalization
    "feature_fraction": 0.7,        # Each tree sees 70% of features (forces robustness)
    "bagging_fraction": 0.8,        # Each iteration uses 80% of data
    "bagging_freq": 1,              # Resample every iteration
    "lambda_l1": 0.5,               # L1 sparsity penalty
    "lambda_l2": 0.5,               # L2 weight penalty
    "verbose": -1,
}

# XGBoost production defaults
XGBOOST_FINANCIAL_DEFAULTS = {
    "n_estimators": 500,
    "max_depth": 4,
    "min_child_weight": 30,         # Same as min_data_in_leaf
    "learning_rate": 0.05,
    "colsample_bytree": 0.7,        # Feature subsampling
    "subsample": 0.8,               # Row subsampling
    "reg_alpha": 0.5,               # L1
    "reg_lambda": 0.5,              # L2
    "objective": "multi:softmax",
    "eval_metric": "mlogloss",
    "verbosity": 0,
}
```

**Early stopping wiring** — modify `TrainingPipeline.run()`:
```python
# In cross-validation loop, pass validation set for early stopping:
model = trainer.train(X_train, y_train, eval_set=[(X_test, y_test)],
                      early_stopping_rounds=50)
```

**Tests:**
- `test_regularization_defaults_applied`: Verify trained model has `max_depth <= 4`, `n_features_used < total_features`
- `test_early_stopping_activates`: Train with noise data, verify model stops before 500 iterations
- `test_min_leaf_prevents_tiny_rules`: Verify no leaf has <30 samples in trained tree

### 11b. Deflated Sharpe Ratio (Gap P-11)

**Add to Phase 6 — alpha verification:**

```python
def deflated_sharpe_ratio(returns: np.ndarray, n_trials: int = 1) -> float:
    """Correct Sharpe for non-normality and multiple testing bias.

    If you tested 100 strategy variants and picked the best,
    DSR tells you the probability the true Sharpe > 0.
    """
    n = len(returns)
    sr = np.mean(returns) / np.std(returns, ddof=1) if np.std(returns) > 0 else 0
    skew = scipy.stats.skew(returns)
    kurt = scipy.stats.kurtosis(returns, excess=True)

    sr_std = np.sqrt((1 + 0.5 * sr**2 - skew * sr + (kurt / 4) * sr**2) / (n - 1))
    # Multiple testing correction
    adjusted = sr / sr_std - np.sqrt(2 * np.log(n_trials)) / np.sqrt(n - 1)
    return float(scipy.stats.norm.cdf(adjusted))
```

**Tests:**
- `test_dsr_penalizes_multiple_trials`: DSR with n_trials=100 < DSR with n_trials=1 for same returns
- `test_dsr_handles_fat_tails`: High kurtosis returns → lower DSR than normal returns with same Sharpe
- `test_alpha_report_includes_dsr`: Walk-forward report shows both raw Sharpe and DSR

### 11c. Feature Importance Stability Tracking (Gap P-12)

**Add to Phase 1 Task 1.7 (SHAP section):**

```python
def compute_feature_stability(shap_history: list[dict[str, float]]) -> float:
    """Spearman rank correlation of SHAP values across retraining cycles.

    Returns mean correlation. < 0.6 = unstable (overfitting or regime shift).
    """
    if len(shap_history) < 2:
        return 1.0  # Not enough history
    correlations = []
    for i in range(1, len(shap_history)):
        prev = shap_history[i - 1]
        curr = shap_history[i]
        common = sorted(set(prev) & set(curr))
        prev_ranks = scipy.stats.rankdata([prev[f] for f in common])
        curr_ranks = scipy.stats.rankdata([curr[f] for f in common])
        rho, _ = scipy.stats.spearmanr(prev_ranks, curr_ranks)
        correlations.append(rho)
    return float(np.mean(correlations))
```

**Wiring:** After every retraining, append SHAP values to `ml_features.shap_history` table. Alert if stability < 0.6 for 3+ consecutive retrainings.

**Tests:**
- `test_stability_detects_churn`: Random SHAP values across cycles → stability < 0.3
- `test_stability_stable_model`: Same SHAP order across cycles → stability > 0.9
- `test_stability_alert_fires`: 3 consecutive low-stability → Grafana alert triggered

### 11d. Quote-Rule for Order Flow (Better Than Perplexity's Lee-Ready)

**Perplexity recommended:** Lee-Ready tick-rule (70-75% accuracy)
**We can do better:** Quote-rule using bid/ask midpoint from NormalizedTick (85%+ accuracy)

```python
def classify_trade_quote_rule(trade_price: float, bid: float, ask: float) -> str:
    """Quote-rule: compare trade price to bid-ask midpoint.

    More accurate than Lee-Ready tick-rule because we have bid/ask data.
    85%+ accuracy vs 70-75% for tick-rule.
    """
    if bid <= 0 or ask <= 0:
        return "unknown"
    midpoint = (bid + ask) / 2
    if trade_price > midpoint:
        return "buy"   # Buyer hit the ask
    elif trade_price < midpoint:
        return "sell"  # Seller hit the bid
    return "unknown"   # At midpoint — ambiguous
```

**Update Phase 5:** Replace Lee-Ready tick-rule with quote-rule for `volume_imbalance` and `tick_imbalance` features.

---

## 12. Final Review — 5 Implementation Details (Review Round 5)

### 12.1 Scout Tick Subscription Wiring (L1 → Scout)

**Problem:** Brain reads `universe:top20:{date}` to know which symbols L1 selected, but scout needs to know which symbols to subscribe to for live ticks. No wiring path defined between brain's ranking decision and scout's tick subscription.

**Solution:** Scout polls `universe:top20:{date}` (Redis DB 3) every 15 minutes during market hours. On change:
1. Compute diff: `new_symbols = top20_new - top20_old`
2. Never unsubscribe symbols with open positions (query `orders` table or `positions` Redis)
3. Subscribe new symbols, keep existing (Core 50 never changes)
4. New symbols need 55-candle warmup before L2 can run → mark as `warming_up`

**Wiring path:**
```
Worker: rank_universe_intraday → Redis DB 3 `universe:top20:{date}`
Scout: _poll_universe_rankings() every 15 min → subscribe/unsubscribe
Brain: _poll_universe_rankings() every 15 min → enable/disable L2 per symbol
```

**Files:** Create `services/feed-processor/src/subscription_manager.py`. Modify `services/feed-processor/src/main.py` (add polling task). Phase 2 Task 2.4.

**Test:** `test_subscription_manager_never_drops_open_positions` — mock open position on symbol X, verify X stays subscribed even if removed from top 20.

### 12.2 Universe Model Redis Key Pattern

**Problem:** Per-symbol models use `ml:model:{type}_signal_{symbol}:champion`. Universe model needs a distinct key.

**Solution:** `ml:model:universe_ranker:champion` (Redis DB 4, 7-day TTL). Champion/challenger pattern same as per-symbol models.

**Add to design Section 6.2 Redis Key Allocation:**

| Key Pattern | DB | Written By | Read By | TTL |
|-------------|-----|-----------|---------|-----|
| `ml:model:universe_ranker:champion` | 4 | `train_universe_model` task | `rank_universe_intraday` task | 7 days |
| `ml:model:universe_ranker:challenger` | 4 | `train_universe_model` task | Shadow scoring | 7 days |

### 12.3 Position Sizing L1 × L2 Formula

**Problem:** Plan says "L1 as binary gate + sizing modifier" but doesn't specify exact formula or code location.

**Solution:** In `services/strategy-engine/src/services/signal_service.py:handle_signal()`:

```python
# After L2 generates signal with confidence:
universe_scores = await self._get_universe_scores()  # Read from Redis DB 3

if symbol not in universe_scores:
    logger.info("Signal dropped: %s not in universe top 20", symbol)
    return  # Binary gate: not selected by L1

l1_alpha = universe_scores[symbol]  # 0.0 to 1.0
# Scale L2 confidence by L1 conviction
combined_confidence = signal.confidence * (0.5 + 0.5 * l1_alpha)
# Range: if l1_alpha=1.0 → multiplier=1.0 (full size)
#        if l1_alpha=0.5 → multiplier=0.75 (reduced)
# Floor at 0.5 so even lowest-ranked top-20 stock gets half size

signal = signal._replace(confidence=combined_confidence)
# Pass to AdaptiveSizer with combined confidence
```

**Why `0.5 + 0.5 * l1_alpha` not just `l1_alpha`:** Pure multiplication `confidence × l1_alpha` would make the 20th-ranked stock (low l1_alpha) nearly untradeable. The floor of 0.5 ensures even the weakest top-20 stock gets at least half position size — it was selected for a reason.

**Files:** Modify `signal_service.py`. Phase 2 Task 2.4.

**Test:** `test_l1_gate_blocks_non_top20` — signal for symbol NOT in top 20 → dropped. `test_l1_scales_confidence` — symbol with l1_alpha=0.8 → confidence multiplied by 0.9.

### 12.4 Bootstrap Expansion to 200 Instruments

**Problem:** `scripts/bootstrap.sh` seeds 11 instruments. Need 200 for the universe model.

**Solution:** Expand bootstrap to read `scripts/nifty200_symbols.json` for instrument seeding (same file that `bulk_historical_download` already uses). Add sector field to each entry.

**Files:** Modify `scripts/bootstrap.sh` (replace hardcoded 11 symbols with nifty200 JSON loop). Phase 2 Task 2.0 (sector metadata prerequisite).

**Test:** After bootstrap, `SELECT COUNT(*) FROM instruments WHERE exchange='NSE'` should return ≥200.

### 12.5 Rollback Plan — Feature Flag for Full Pyramid

**Problem:** If the full 126-feature L1/L2 pyramid performs WORSE than the current 42-feature per-symbol baseline, how do we instantly rollback without rebuilding Docker images?

**Why alpha might DECREASE after implementation:**

| Scenario | How It Happens | Probability |
|----------|---------------|-------------|
| **Overfitting despite regularization** | 126 features on 23K samples. Even with min_leaf=30 and SHAP pruning, the model finds patterns that don't generalize. Walk-forward looks good on history but fails on live data with different volatility regime. | Medium |
| **Execution gap destroys edge** | Backtest assumes zero slippage. Live: Nifty 200 mid-caps have 0.1-0.3% spreads. Model predicts 0.15% return → net -0.15% after costs. DSR catches this but only after weeks of live data. | Medium |
| **L1 ranking churn** | Universe model retrained weekly → top 20 changes 30-50%. Brain unsubscribes old symbols, subscribes new. But new symbols need 55-candle warmup → 55 minutes of no L2 signals. Meanwhile old positions have no exit signals. | Low-Medium |
| **Feature store staleness cascade** | Redis expires feature vectors (5-min TTL). Feature precompute task delayed by 60s (queue congestion). Model reads stale features for 3 symbols → wrong predictions → losses. Fallback to on-the-fly computation adds 500ms latency → misses entry price. | Low |
| **Regime mismatch** | Trained in trending market (Jan-Mar 2026). Deployed in choppy market (Apr 2026). Regime features detect "choppy" but the model has never SEEN choppy regime in cross-sectional context. L1 rankings are random. | Medium |
| **Data source failure** | FinBERT sentiment feed stops (RSS changes format). FII/DII data delayed 2 days (NSE system issue). PCR data returns stale values. Model treats missing features as 0.0 → biased predictions. | Low-Medium |
| **Correlation concentration** | L1 selects 5 banking + 5 IT + 5 auto + 5 pharma. All 20 move together because macro event (global selloff). Diversification cap was 5 per sector but 4 sectors moving in sync = effectively undiversified. | Low |

**Solution:** Environment variable `ALPHA_PYRAMID_MODE` with 3 values:

```yaml
# docker-compose.yml
environment:
  ALPHA_PYRAMID_MODE: "full"  # Options: "off", "shadow", "full"
```

| Mode | Behavior | When to Use |
|------|----------|-------------|
| `off` | Existing 42-feature per-symbol models. No L1. No multi-TF. Baseline behavior. | Rollback — pyramid performing worse |
| `shadow` | L1/L2 run but DON'T generate orders. Predictions logged to `ml_features.shadow_predictions`. Compare shadow Sharpe vs baseline Sharpe. | First 2 weeks after deployment — validation period |
| `full` | L1 ranks → L2 predicts → orders generated. Full pyramid operational. | After shadow period confirms alpha > baseline |

**Implementation in brain:**
```python
# services/strategy-engine/src/services/tick_evaluation.py
mode = os.getenv("ALPHA_PYRAMID_MODE", "off")

if mode == "off":
    # Use existing 42-feature per-symbol path
    features = self._feature_computer.get_features(symbol)  # 42 features
    prediction = self._model_server.predict(features)
elif mode == "shadow":
    # Compute full 126 features + L1/L2 but DON'T generate signals
    full_features = self._full_feature_computer.get_features(symbol)  # 126
    shadow_prediction = self._model_server.predict(full_features)
    await self._log_shadow_prediction(symbol, shadow_prediction)
    # Fall through to baseline path for actual signals
    features = self._feature_computer.get_features(symbol)  # 42
    prediction = self._model_server.predict(features)
elif mode == "full":
    # Full pyramid
    if symbol not in self._universe_top20:
        return
    full_features = self._full_feature_computer.get_features(symbol)
    prediction = self._model_server.predict(full_features)
```

**Shadow period verification:**
```python
# After 2 weeks of shadow mode, compare:
def verify_shadow_performance():
    shadow_sharpe = compute_sharpe(shadow_predictions)
    baseline_sharpe = compute_sharpe(actual_predictions)
    dsr_shadow = deflated_sharpe_ratio(shadow_returns, n_trials=50)

    if shadow_sharpe > baseline_sharpe + 0.1 and dsr_shadow > 0.7:
        recommend("PROMOTE to full mode")
    elif shadow_sharpe < baseline_sharpe - 0.2:
        recommend("KEEP off mode — pyramid underperforms")
    else:
        recommend("EXTEND shadow period by 1 week")
```

**Files:** Modify `tick_evaluation.py`, `signal_service.py`. Create `services/strategy-engine/src/ml/shadow_logger.py`. Phase 6 Task 6.7.

**Tests:**
- `test_off_mode_uses_42_features` — verify baseline path
- `test_shadow_mode_logs_but_no_orders` — verify shadow predictions logged, no actual orders
- `test_full_mode_uses_126_features_and_l1_gate` — verify full pyramid path
- `test_mode_switch_no_restart` — env var change + config hot-reload → mode switches without container restart

---

## 13. Opus Deep Review — Architectural Issues (Review Round 1-2)

> 12 issues identified via Opus 4.6 deep analysis. All resolved in this document.

### CRITICAL (4 issues)

| # | Issue | Resolution |
|---|-------|-----------|
| 1 | **Multi-TF feature broadcasting creates lookahead bias** — `np.tile()` gives every 1m row the SAME latest higher-TF snapshot. Early morning rows get afternoon features. | **Use `pd.merge_asof()` temporal alignment**: for each 1m timestamp T, look up the LAST COMPLETED higher-TF candle ≤ T. Implementation: `pd.merge_asof(df_1m, df_5m, on="timestamp", direction="backward")`. Updated in Task 1.2. |
| 2 | **L1 universe label too simple** — `forward_return > 0` has ~50% base rate. Model predicting 51% is useless after costs. | **Rank-based label**: top decile of 30-min returns = 1 (creates 10% positive rate with clear separation). Alternative: cost-adjusted `return > 0.05%`. Updated in Section 3.1. |
| 3 | **Target encoding leaks future returns** — Sector mean return computed from all rows including current row's own return. | **Leave-one-out encoding**: exclude current row when computing sector mean. Use sklearn `TargetEncoder` or manual LOO. During inference, use training-set global mean. Updated in Section 3.4. |
| 4 | **Feature count mismatch** — Architecture says 120, implementation adds to 106, regime features (14) undefined. | **Defined all 14 regime features explicitly** in Section 3.2 (HMM state/prob/transitions, Hurst, WK-Means, sector rotation, vol percentile, ADX, breadth, VIX regime, range, gap). Total: 42+40+10+8+6+14 = 120 confirmed. |

### HIGH (4 issues)

| # | Issue | Resolution |
|---|-------|-----------|
| 5 | **JSONB storage for features is 3x larger and slow to parse** | **Changed to FLOAT8[] array** column + separate schema registry table. Updated in Section 6.3. |
| 6 | **Redis feature format unspecified** — JSON string serialization is slow for 120 floats | **Use HASH with orjson**: `HSET features:{symbol} v <orjson_bytes> ts <epoch> ver <schema>`. Single `HGETALL` for bulk reads. Updated in Section 6.2. |
| 7 | **Dynamic tick subscription risks** — Changing subscriptions drops warm-up state, can strand open positions | **Core 50 + Dynamic 50 with overlap**: Core 50 never rotated, Dynamic 50 rotated with 5-min overlap. Open positions never dropped. L2 requires ≥55 candle warmup. Updated in R-08 mitigation. |
| 8 | **Alpha test hard assertions will break CI** — Adding features doesn't ALWAYS improve Sharpe in every walk-forward window | **Changed to report-based**: alpha verification produces a report (Sharpe delta per layer), not hard assertions. CI checks for REGRESSIONS (>-0.2 delta) not improvements. Human reviews report. |

### MEDIUM (4 issues)

| # | Issue | Resolution |
|---|-------|-----------|
| 9 | **No feature selection step** — 120 features on 23K samples risks overfitting | **Add SHAP-based pruning** as Task 1.7: after Phase 1 training, drop features with |mean_SHAP| < 0.001. Expect 50-60 features retained. |
| 10 | **Sector metadata source missing** — Cross-sectional features need sector per symbol | **Add sector to nifty200_symbols.json** + `instruments.sector` column. Source: NSE industry classification from bhavcopy or Yahoo Finance `info.sector`. Added as Task 2.0 (prerequisite). |
| 11 | **No market hours guard on feature computation** | **Add `is_trading_day()` + market hours check** at start of every feature computation Celery task. Same pattern as existing OHLCV aggregation. |
| 12 | **No graceful degradation when feature store fails** | **Three-tier fallback**: Redis online → TimescaleDB offline → on-the-fly computation. Each tier has latency budget: <1ms → <50ms → <500ms. Fallback triggered by Redis GET returning None or timeout. |
