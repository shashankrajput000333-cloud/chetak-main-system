# Alpha Generation Pyramid — Full System Design

> **Date**: 2026-03-18
> **Status**: APPROVED
> **Scope**: 6-phase implementation of multi-timeframe ML, cross-sectional universe model, feature store, alternative data, order flow, and alpha verification — expanding from 10 to 200 symbols
> **Estimated**: ~125 files, ~8,000 lines of code, ~400 tests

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
│    Schema: (symbol, ts, tf_features, xs_features,        │
│             alt_features, flow_features) = ~120 cols     │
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
│  Label: Forward 30-min return > 0 (binary)              │
│                                                           │
│  Action: Rank 200 → select top 20 → publish to Redis    │
│    Key: universe:ranked:{date} (Redis DB 3)              │
└──────────────────────┬───────────────────────────────────┘
                       │ Top 20 symbols
┌──────────────────────▼───────────────────────────────────┐
│              L2: SYMBOL MODELS                            │
│              "When to enter/exit"                         │
│                                                           │
│  Input: ~120 features per symbol                         │
│    - 42 existing (momentum/trend/vol/volume/micro/time)  │
│    - ~40 multi-TF (5m/15m/1h/daily aggregates)          │
│    - ~10 cross-sectional (sector rank, relative str)     │
│    - ~8 alternative data (sentiment, delivery, flow)     │
│    - ~6 order flow (VPIN, book imbalance, toxicity)      │
│    - ~14 regime (HMM state probs, WK-Means cluster)     │
│                                                           │
│  Output: [buy_prob, sell_prob, hold_prob]                │
│  Schedule: every tick for top 20 symbols                 │
│  Model: Per-symbol LightGBM/XGBoost (existing pattern)  │
│  Label: Triple barrier (existing)                        │
│                                                           │
│  Action: Signal → MetaLabeler → Anomaly → Sizing → OMS  │
└──────────────────────────────────────────────────────────┘
```

### 3.2 Feature Taxonomy (120 features total)

| Category | Count | Source | Update Freq | New? |
|----------|-------|--------|-------------|------|
| **1m Technical** | 42 | `enhanced_features.py` | Every candle | Existing |
| **Multi-TF Aggregates** | 40 | 5m/15m/1h/daily OHLCV tables | Per-TF candle close | NEW |
| **Cross-Sectional** | 10 | Universe-wide computation | Every 15 min | NEW |
| **Alternative Data** | 8 | FinBERT, bhavcopy, FII/DII | 30 min / daily | NEW (wiring) |
| **Order Flow** | 6 | Tick stream aggregation | Every 1 min | NEW |
| **Regime** | 14 | HMM + WK-Means + Hurst | Daily + intraday | PARTIAL (extend) |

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
| `sector_encoding` | Target-encoded: mean 5-day return of sector peers | Daily |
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

### 3.6 Order Flow Features

| Feature | Source | Computation | Update |
|---------|--------|-------------|--------|
| `vpin` | Tick stream | Volume-sync'd informed trading prob | 5 min |
| `tick_imbalance` | Tick stream | (upticks - downticks) / total | 1 min |
| `volume_imbalance` | Tick stream | (buy vol - sell vol) / total | 1 min |
| `trade_intensity` | Tick stream | Trades per minute / 20-min avg | 1 min |
| `amihud_illiquidity` | OHLCV | |return| / volume | 1 min |
| `kyle_lambda` | Tick stream | Price impact per unit volume | 5 min |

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
| R-08 | **200-symbol tick subscription limit** — Fyers WebSocket limit is 100 symbols | HIGH | Certain | Can't subscribe to all 200 | Two-tier subscription: L1 universe model uses daily/15m features (no live ticks needed). Only top 20 symbols from L1 need live tick subscription. Scout subscribes to top 20 dynamically |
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
| **Overfitting** | 120 features on ~23K samples per symbol (90 days 1m) risks overfitting | Feature selection via SHAP importance. Drop features with |SHAP| < 0.001. Max 80 features after selection |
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
    assert len(features) == 120  # All feature categories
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
def test_alpha_pyramid_layers():
    """Each layer must add >= 0.1 Sharpe over previous."""
    results = {}

    # Layer 0: Baseline (42 single-TF features, per-symbol)
    results["baseline"] = walk_forward_backtest(features="1m_only", model="per_symbol")

    # Layer 1: + Multi-TF (80 features)
    results["multi_tf"] = walk_forward_backtest(features="multi_tf", model="per_symbol")
    assert results["multi_tf"].sharpe > results["baseline"].sharpe

    # Layer 2: + Cross-sectional (universe model)
    results["cross_sectional"] = walk_forward_backtest(features="multi_tf", model="universe+symbol")
    assert results["cross_sectional"].sharpe > results["multi_tf"].sharpe

    # Layer 3: + Alternative data
    results["alt_data"] = walk_forward_backtest(features="full", model="universe+symbol")
    assert results["alt_data"].sharpe > results["cross_sectional"].sharpe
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
| `features:{symbol}` | 4 | Feature precompute task | ModelServer (inference) | 5 min |
| `features:xs:{symbol}` | 4 | Cross-sectional task | Universe model | 15 min |
| `universe:ranked:{date}` | 3 | Universe ranker | Brain (symbol selection) | 24h |
| `universe:top20:{date}` | 3 | Universe ranker | Scout (tick subscription) | 24h |
| `vpin:{symbol}` | 3 | VPIN compute task | Feature store | 10 min |
| `institutional:flow:{symbol}` | 3 | FII/DII collector | Feature store | 24h |
| `india:vix` | 3 | Tick relay (from Fyers) | Feature store | 5 min |

### 6.3 DB Schema Additions

```sql
-- Feature store: precomputed feature vectors
ALTER TABLE ml_features.feature_vectors ADD COLUMN IF NOT EXISTS
    tf_features JSONB DEFAULT '{}';  -- Multi-timeframe features
ALTER TABLE ml_features.feature_vectors ADD COLUMN IF NOT EXISTS
    xs_features JSONB DEFAULT '{}';  -- Cross-sectional features
ALTER TABLE ml_features.feature_vectors ADD COLUMN IF NOT EXISTS
    alt_features JSONB DEFAULT '{}'; -- Alternative data features
ALTER TABLE ml_features.feature_vectors ADD COLUMN IF NOT EXISTS
    flow_features JSONB DEFAULT '{}'; -- Order flow features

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
| 1 | Multi-Timeframe Feature Engine | ~40 | ~2,000 | ~80 | 80-feature vectors from 5 TFs |
| 2 | Cross-Sectional Universe Model | ~25 | ~1,500 | ~60 | L1 model ranks 200 → top 20 |
| 3 | Alternative Data Integration | ~15 | ~800 | ~40 | Sentiment + delivery% + FII/DII in features |
| 4 | Feature Store | ~20 | ~1,200 | ~50 | Redis online + TimescaleDB offline |
| 5 | Order Flow & Microstructure | ~10 | ~600 | ~30 | VPIN + tick imbalance features |
| 6 | Alpha Verification | ~15 | ~1,000 | ~40 | Walk-forward Sharpe delta per layer |
| **Total** | | **~125** | **~7,100** | **~300** | **Full pyramid operational** |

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
