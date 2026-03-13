# Gap Features Design — Chetak Trading Platform v2.4

> **Date**: 2026-03-13
> **Capital**: Rs 10,000 (intraday cash equity, future F&O at ~Rs 15K+)
> **Approach**: Library-first, wire end-to-end, TDD
> **Deferred**: Strategy DAG Builder (deferred to UI phase)

## Table of Contents

1. [NLP/Sentiment Pipeline](#1-nlpsentiment-pipeline)
2. [Factor Attribution](#2-factor-attribution)
3. [Portfolio Optimization](#3-portfolio-optimization-pypfopt)
4. [Celery Monitoring](#4-celery-monitoring-flower--exporter)
5. [Options Strategies](#5-options-strategies-quantlib)
6. [Bhavcopy + Scanner + VaR Wiring](#6-bhavcopy--scanner--var-wiring)
7. [tsfresh Feature Engineering](#7-tsfresh-feature-engineering)
8. [Cross-Cutting Concerns](#8-cross-cutting-concerns)
9. [Dependency Matrix](#9-dependency-matrix)
10. [Test Strategy](#10-test-strategy)

---

## 1. NLP/Sentiment Pipeline

### 1.1 Problem

No sentiment signal exists. Strategies trade on price/volume only. News-driven moves (earnings, policy, corporate actions) are invisible to the system.

### 1.2 Approach

FinBERT (ProsusAI/finbert, 438MB, 110M params) for financial sentiment scoring. newspaper4k for article extraction from Indian financial RSS feeds. Guru worker (4GB RAM, ML profile) runs inference.

### 1.3 Architecture (QCLAW)

```
Q-Worker (guru) — Celery Beat
├── NewsCollector (newspaper4k + feedparser)
│   ├── RSS: moneycontrol.com/rss/marketnews.xml
│   ├── RSS: economictimes.com/markets/rssfeeds/1977021501.cms
│   ├── RSS: livemint.com/rss/markets
│   └── RSS: business-standard.com/rss/markets-106.rss
│
├── SymbolExtractor
│   └── Maps article text → NSE symbols via instruments table
│
└── SentimentScorer (transformers pipeline)
    ├── Model: ProsusAI/finbert (loaded once at startup)
    ├── Batch inference: 16-32 articles
    ├── Output: positive/neutral/negative + confidence
    └── Aggregation: weighted mean per symbol (recency-weighted)

Storage
├── DB: ml_features.sentiment_scores (hypertable, 1-month chunks)
├── Redis DB 4: sentiment:<symbol> (JSON, TTL 4h)
└── Kafka: trading.events.sentiment (for scribe projection)

Q-Logic (brain) — Signal Integration
└── signal_service.py
    ├── Read: Redis DB 4 sentiment:<symbol>
    ├── Filter: confidence > 0.6 only
    └── Modifier: ml_penalty *= 1.0 + (score * 0.2)  [±20% max]
```

### 1.4 Data Models

```python
# packages/chetak-models/src/chetak_models/sentiment.py
@dataclass(frozen=True, slots=True)
class NewsArticle:
    url: str
    title: str
    text: str                    # First 512 tokens (FinBERT limit)
    source: str                  # "moneycontrol" | "economictimes" | "livemint" | "business-standard"
    published_at: datetime
    symbols: list[str]           # Extracted NSE symbols (e.g., ["NSE:RELIANCE"])

@dataclass(frozen=True, slots=True)
class SentimentResult:
    symbol: str
    score: float                 # -1.0 (bearish) to +1.0 (bullish)
    confidence: float            # 0.0 to 1.0 (max class probability)
    article_count: int
    source_breakdown: dict[str, float]  # source → avg score
    computed_at: datetime
```

### 1.5 FinBERT Integration

```python
# services/worker/src/ml/sentiment_scorer.py
class SentimentScorer:
    """FinBERT-based financial sentiment scorer.

    Loads model once. Batch inference. CPU-only.
    Memory: ~500MB (model) + ~200MB (tokenizer + buffers).
    Latency: ~50-200ms per sentence on CPU.
    """
    def __init__(self):
        from transformers import pipeline
        self._pipe = pipeline(
            "text-classification",
            model="ProsusAI/finbert",
            tokenizer="ProsusAI/finbert",
            device=-1,  # CPU
            batch_size=16,
            truncation=True,
            max_length=512,
        )

    def score_batch(self, texts: list[str]) -> list[tuple[str, float]]:
        """Score batch of texts. Returns [(label, confidence), ...]."""
        results = self._pipe(texts)
        return [
            (r["label"], r["score"])  # label: positive/negative/neutral
            for r in results
        ]

    def to_numeric(self, label: str, confidence: float) -> float:
        """Convert label+confidence to -1.0..+1.0 score."""
        if label == "positive":
            return confidence
        elif label == "negative":
            return -confidence
        return 0.0  # neutral
```

### 1.6 News Collection

```python
# services/worker/src/ml/news_collector.py
class NewsCollector:
    """Collects financial news from Indian RSS feeds.

    Uses newspaper4k for article extraction + feedparser for RSS parsing.
    Rate-limited: 1 request/second per domain.
    """
    RSS_FEEDS: ClassVar[dict[str, list[str]]] = {
        "moneycontrol": [
            "https://www.moneycontrol.com/rss/marketnews.xml",
            "https://www.moneycontrol.com/rss/MCtopnews.xml",
        ],
        "economictimes": [
            "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        ],
        "livemint": [
            "https://www.livemint.com/rss/markets",
        ],
        "business-standard": [
            "https://www.business-standard.com/rss/markets-106.rss",
        ],
    }

    async def collect(self, since: datetime) -> list[NewsArticle]:
        """Collect articles published after `since` from all RSS feeds."""
        ...
```

### 1.7 Symbol Extraction

```python
# services/worker/src/ml/symbol_extractor.py
class SymbolExtractor:
    """Maps article text to NSE symbols using instruments table.

    Strategy: exact company name match + ticker mention detection.
    Uses Redis DB 3 instruments:names cache (populated by InstrumentSyncer).
    """
    def extract(self, title: str, text: str) -> list[str]:
        """Return list of NSE symbols mentioned in the article."""
        ...
```

### 1.8 Celery Tasks

```python
# Schedule: collect-news every 30 min (09:00-16:00 IST), score at 08:50 IST
"collect-news-30m": {
    "task": "tasks.sentiment_tasks.collect_news",
    "schedule": crontab(minute="*/30", hour="9-16"),
    "options": {"queue": "data"},
}
"score-news-sentiment": {
    "task": "tasks.sentiment_tasks.score_sentiment",
    "schedule": crontab(hour=8, minute=50),
    "options": {"queue": "ml_training"},
}
```

### 1.9 DB Schema

```sql
CREATE TABLE IF NOT EXISTS ml_features.sentiment_scores (
    symbol TEXT NOT NULL,
    score NUMERIC(5,4) NOT NULL,       -- -1.0000 to +1.0000
    confidence NUMERIC(5,4) NOT NULL,  -- 0.0000 to 1.0000
    article_count INTEGER NOT NULL,
    source_breakdown JSONB,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol, computed_at)
);
SELECT create_hypertable('ml_features.sentiment_scores', 'computed_at',
    chunk_time_interval => INTERVAL '1 month', if_not_exists => TRUE);
```

### 1.10 API Endpoints

```
GET /analytics/sentiment                 → All latest sentiment scores
GET /analytics/sentiment/{symbol}        → Symbol-specific history
GET /analytics/sentiment/{symbol}/articles → Recent articles for symbol
```

### 1.11 Dependencies

| Package | Version | Size | Service |
|---------|---------|------|---------|
| `transformers>=4.40.0` | 4.46+ | ~500MB (model download) | guru |
| `newspaper4k>=0.9.3` | 0.9.3.1 | ~15MB | guru |
| `feedparser>=6.0.0` | 6.0.11 | ~1MB | guru |

### 1.12 Files to Create/Modify

| File | Action |
|------|--------|
| `packages/chetak-models/src/chetak_models/sentiment.py` | CREATE — data models |
| `services/worker/src/ml/news_collector.py` | CREATE — RSS collection |
| `services/worker/src/ml/symbol_extractor.py` | CREATE — symbol extraction |
| `services/worker/src/ml/sentiment_scorer.py` | CREATE — FinBERT scorer |
| `services/worker/src/tasks/sentiment_tasks.py` | CREATE — Celery tasks |
| `services/worker/src/celery_app.py` | MODIFY — add beat schedule |
| `services/strategy-engine/src/services/signal_service.py` | MODIFY — sentiment integration |
| `services/backend/src/api/v1/endpoints/analytics.py` | MODIFY — add sentiment endpoints |
| `infrastructure/timescaledb/init.sql` | MODIFY — add sentiment_scores table |
| `services/worker/requirements.txt` | MODIFY — add transformers, newspaper4k, feedparser |
| `tests/worker/test_sentiment_scorer.py` | CREATE |
| `tests/worker/test_news_collector.py` | CREATE |
| `tests/worker/test_symbol_extractor.py` | CREATE |
| `tests/worker/test_sentiment_tasks.py` | CREATE |
| `tests/strategy-engine/test_sentiment_integration.py` | CREATE |

---

## 2. Factor Attribution

### 2.1 Problem

Dimensional PnL breakdown exists (`PerformanceAttributionEngine`, 251 lines) but lacks Brinson-Fachler decomposition (allocation vs selection vs interaction effects) and benchmark-relative analysis.

### 2.2 Approach

**EXTEND existing `PerformanceAttributionEngine`** (NOT a new system). Add `_brinson_decompose()` method. Add `quantstats-lumi` for tear sheet visualization. Daily post-market Celery task.

> **Existing code**: `services/backend/src/analytics/performance_attribution.py` — already decomposes PnL by strategy, symbol, hour, day-of-week, sector. Already reads `trade_record.sector`. Attribution API endpoints already mounted at `/analytics/attribution`, `/monthly`, `/by-strategy`.

### 2.3 Architecture (QCLAW) — Extension of Existing Engine

```
Q-Logic (services/backend/src/analytics/performance_attribution.py) [EXISTING]
├── PerformanceAttributionEngine [EXISTING — 251 lines]
│   ├── attribute_by_strategy() [EXISTING]
│   ├── attribute_by_symbol() [EXISTING]
│   ├── attribute_by_sector() [EXISTING — already reads sector from trade_record]
│   ├── attribute_by_hour() [EXISTING]
│   └── brinson_decompose() [NEW — add Brinson-Fachler math here]
│       ├── allocation_effect: (wp - wb) * (rb_sector - rb_total)
│       ├── selection_effect: wb * (rp_sector - rb_sector)
│       └── interaction_effect: (wp - wb) * (rp_sector - rb_sector)
│
└── TearSheetGenerator [NEW — quantstats-lumi wrapper]
    └── HTML report with monthly heatmap, drawdown, rolling Sharpe

Q-Worker (rider) — Celery Beat 16:15 IST [NEW task]
├── Load portfolio returns from trade_log table
├── Load benchmark returns (Nifty 50 from ohlcv_daily)
├── Call existing engine's brinson_decompose()
└── Store → analytics.factor_attribution table

Q-Command (forge API) [EXTEND existing endpoints]
├── GET /analytics/attribution/brinson?period=20d [NEW]
└── GET /analytics/attribution/tearsheet (HTML download) [NEW]
```

### 2.4 Sector Mapping

> **NOTE**: `instruments` table ALREADY has `sector VARCHAR(50)` column (init.sql line 261). No schema change needed.

NSE classifies listed companies into ~13 industry sectors. Sector data already exists in `instruments` table:

| Sector | Example Symbols |
|--------|----------------|
| Financial Services | HDFCBANK, ICICIBANK, SBIN, KOTAKBANK |
| Information Technology | TCS, INFY, WIPRO, HCLTECH |
| Oil Gas & Consumable Fuels | RELIANCE, ONGC, BPCL |
| Automobile | TATAMOTORS, M&M, MARUTI |
| FMCG | HINDUNILVR, ITC, NESTLEIND |
| Healthcare | SUNPHARMA, DRREDDY, CIPLA |
| Metals & Mining | TATASTEEL, HINDALCO, JSWSTEEL |
| Construction | LTIM, ULTRACEMCO |
| Power | NTPC, POWERGRID, TATAPOWER |
| Telecom | BHARTIARTL |
| Consumer Durables | TITAN, HAVELLS |
| Chemicals | PIDILITIND, UPL |
| Media & Entertainment | — |

Data source: NSE website sector classification. Seeded via bootstrap.

### 2.5 Data Models

```python
# packages/chetak-analytics-common/src/chetak_analytics_common/attribution.py
@dataclass(frozen=True, slots=True)
class SectorAttribution:
    sector: str
    portfolio_weight: float      # Our allocation to this sector
    benchmark_weight: float      # Nifty 50 weight for this sector
    portfolio_return: float      # Our return in this sector
    benchmark_return: float      # Nifty 50 return in this sector
    allocation_effect: float
    selection_effect: float
    interaction_effect: float

@dataclass(frozen=True, slots=True)
class AttributionResult:
    period_start: date
    period_end: date
    portfolio_return: float
    benchmark_return: float
    active_return: float
    allocation_effect: float     # Sum across sectors
    selection_effect: float      # Sum across sectors
    interaction_effect: float    # Sum across sectors
    sectors: list[SectorAttribution]
```

### 2.6 DB Schema

```sql
CREATE TABLE IF NOT EXISTS analytics.factor_attribution (
    trade_date DATE NOT NULL,
    period_days INTEGER NOT NULL,    -- 1, 5, 20
    portfolio_return NUMERIC(10,6),
    benchmark_return NUMERIC(10,6),
    active_return NUMERIC(10,6),
    allocation_effect NUMERIC(10,6),
    selection_effect NUMERIC(10,6),
    interaction_effect NUMERIC(10,6),
    sector_details JSONB,            -- Array of SectorAttribution
    computed_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (trade_date, period_days)
);
```

### 2.7 Dependencies

| Package | Version | Service |
|---------|---------|---------|
| `quantstats-lumi>=1.1.0` | 1.1.0 | rider |

Brinson-Fachler math is ~100 lines of pure Python (numpy). No external package needed — simpler than adding a dependency for basic arithmetic.

### 2.8 Files to Create/Modify

| File | Action |
|------|--------|
| `services/backend/src/analytics/performance_attribution.py` | MODIFY — add brinson_decompose() method + data models |
| `services/worker/src/tasks/attribution_tasks.py` | CREATE — daily Celery task |
| `services/worker/src/celery_app.py` | MODIFY — add beat schedule |
| `services/backend/src/api/v1/endpoints/analytics.py` | MODIFY — add /brinson + /tearsheet endpoints |
| `infrastructure/timescaledb/init.sql` | MODIFY — add factor_attribution table |
| `services/worker/requirements.txt` | MODIFY — add quantstats-lumi |
| `tests/backend/test_brinson_attribution.py` | CREATE |
| `tests/worker/test_attribution_tasks.py` | CREATE |

> **NOT creating**: `packages/chetak-analytics-common/attribution.py` — Brinson math goes into existing engine.
> **NOT modifying**: `scripts/bootstrap.sh` for sector mapping — `instruments.sector` column already exists.

---

## 3. Portfolio Optimization (PyPfOpt)

### 3.1 Problem

Strategy allocation uses heuristic half-Kelly (StrategyAllocator, 160 lines, production-ready). Works well but not mathematically optimal for portfolio-level diversification.

> **Existing code**: `services/strategy-engine/src/analytics/strategy_allocator.py` — half-Kelly + emergency filter (3+ losses) + min-Sharpe filter + correlation penalty + capping. Wired in `autopilot_tasks.py` at 17:30 IST. `MicroPositionSizer` for per-trade sizing. Redis DB 3 autopilot snapshots.

### 3.2 Approach

PyPortfolioOpt v1.5.4 as **upgrade path** (NOT replacement). HRP for robust allocation when ≥5 strategies have ≥20 days history. Falls back to existing half-Kelly for fewer strategies. Feature-flagged: `PORTFOLIO_OPTIMIZATION_METHOD=half_kelly|hrp|efficient_frontier`.

### 3.3 Architecture (QCLAW)

```
Q-Logic (packages/chetak-analytics-common)
├── PortfolioOptimizer (wraps PyPortfolioOpt)
│   ├── optimize_hrp(returns_df) → weights
│   │   └── HRPOpt(returns).optimize()
│   │
│   ├── optimize_efficient_frontier(returns_df, target) → weights
│   │   └── EfficientFrontier(mu, S).max_sharpe(risk_free_rate=0.07)
│   │   └── CovarianceShrinkage.ledoit_wolf() for robust covariance
│   │
│   ├── optimize_black_litterman(returns_df, views) → weights
│   │   └── BlackLittermanModel(S, absolute_views=views)
│   │   └── Views from backtest/live Sharpe ratios
│   │
│   └── compare_methods(returns_df) → comparison table
│
└── Pure math — PyPortfolioOpt has no I/O deps

Q-Worker (rider) — AutoPilot Integration
├── autopilot_tasks.py (existing, 17:30 IST)
├── If ≥5 strategies with ≥20 days history:
│   └── Use PortfolioOptimizer.optimize_hrp()
├── Else:
│   └── Fallback to existing StrategyAllocator (half-Kelly)
└── Store allocation + method used in Redis DB 3

Q-Command (forge API)
├── POST /analytics/optimize (body: {method, target, constraints})
├── GET /analytics/correlation-matrix
└── GET /analytics/efficient-frontier (plot data)
```

### 3.4 PyPortfolioOpt API Usage

```python
# packages/chetak-analytics-common/src/chetak_analytics_common/portfolio_optimizer.py
from __future__ import annotations

class PortfolioOptimizer:
    """Strategy allocation via PyPortfolioOpt.

    Pure Q-Logic — PyPortfolioOpt is a math library.
    Risk-free rate: 7% (India 10Y government bond yield).
    """
    RISK_FREE_RATE: float = 0.07  # India 10Y ~7%

    def optimize_hrp(self, returns: pd.DataFrame) -> dict[str, float]:
        """Hierarchical Risk Parity — best for small/unstable covariance.

        Does NOT require expected returns. Only needs returns DataFrame.
        Robust with <50 assets and short history (our use case).
        """
        from pypfopt import HRPOpt
        hrp = HRPOpt(returns)
        weights = hrp.optimize()
        return dict(weights)

    def optimize_efficient_frontier(
        self, returns: pd.DataFrame, target: str = "max_sharpe",
    ) -> dict[str, float]:
        """Mean-Variance Optimization.

        target: "max_sharpe" | "min_volatility" | "max_quadratic_utility"
        Uses Ledoit-Wolf shrinkage for robust covariance estimation.
        """
        from pypfopt import EfficientFrontier, expected_returns, risk_models
        mu = expected_returns.mean_historical_return(
            returns, compounding=True, frequency=252
        )
        S = risk_models.CovarianceShrinkage(returns).ledoit_wolf()
        ef = EfficientFrontier(mu, S, weight_bounds=(0, 1))

        if target == "max_sharpe":
            ef.max_sharpe(risk_free_rate=self.RISK_FREE_RATE)
        elif target == "min_volatility":
            ef.min_volatility()
        elif target == "max_quadratic_utility":
            ef.max_quadratic_utility(risk_aversion=2.5)

        return ef.clean_weights()

    def optimize_black_litterman(
        self, returns: pd.DataFrame,
        views: dict[str, float],
        view_confidences: list[float] | None = None,
    ) -> dict[str, float]:
        """Black-Litterman with quant views from backtest/live Sharpe.

        views: {strategy_id: expected_excess_return}
        view_confidences: [0.0-1.0] per view (Idzorek method)
        """
        from pypfopt import BlackLittermanModel, risk_models
        S = risk_models.CovarianceShrinkage(returns).ledoit_wolf()

        omega = "idzorek" if view_confidences else "default"
        bl = BlackLittermanModel(
            S, absolute_views=views, omega=omega,
            view_confidences=view_confidences, tau=0.05,
        )
        bl_returns = bl.bl_returns()

        from pypfopt import EfficientFrontier
        ef = EfficientFrontier(bl_returns, S)
        ef.max_sharpe(risk_free_rate=self.RISK_FREE_RATE)
        return ef.clean_weights()
```

### 3.5 Dependencies

| Package | Version | Service |
|---------|---------|---------|
| `pyportfolioopt>=1.5.4` | 1.5.4 | rider (+ guru for optimization research) |

### 3.6 Files to Create/Modify

| File | Action |
|------|--------|
| `packages/chetak-analytics-common/src/chetak_analytics_common/portfolio_optimizer.py` | CREATE |
| `services/worker/src/tasks/autopilot_tasks.py` | MODIFY — integrate HRP |
| `services/backend/src/api/v1/endpoints/analytics.py` | MODIFY — optimize endpoints |
| `services/worker/requirements.txt` | MODIFY — add pyportfolioopt |
| `tests/packages/test_portfolio_optimizer.py` | CREATE |
| `tests/worker/test_autopilot_optimizer.py` | CREATE |

---

## 4. Celery Monitoring (Flower + Exporter)

### 4.1 Problem

No visibility into Celery task execution. 18+ beat tasks, 7 queues, 4 worker containers — blind spot.

### 4.2 Approach

Flower (web UI, port 5555) + celery-exporter (Prometheus metrics, port 9808). Both are pre-built Docker containers. Zero custom code.

### 4.3 Docker Compose

```yaml
# Under profile: monitoring-full
flower:
  container_name: chetak-flower
  image: mher/flower:2.0
  environment:
    CELERY_BROKER_URL: "redis://pulse:6379/0"
    FLOWER_PORT: "5555"
    FLOWER_BASIC_AUTH: "admin:${FLOWER_PASSWORD:-admin123}"
  ports:
    - "5555:5555"
  networks:
    - chetak-infra
  depends_on:
    pulse:
      condition: service_healthy
  profiles:
    - monitoring-full
  deploy:
    resources:
      limits:
        cpus: "0.5"
        memory: 256M
  healthcheck:
    test: ["CMD", "curl", "-f", "http://localhost:5555/healthcheck"]
    interval: 30s
    timeout: 10s
    retries: 3

celery-exporter:
  container_name: chetak-celery-exporter
  image: danihodovic/celery-exporter:latest
  environment:
    CE_BROKER_URL: "redis://pulse:6379/0"
  ports:
    - "9808:9808"
  networks:
    - chetak-infra
  depends_on:
    pulse:
      condition: service_healthy
  profiles:
    - monitoring-full
  deploy:
    resources:
      limits:
        cpus: "0.25"
        memory: 128M
```

### 4.4 Worker Event Flag

Flower requires Celery workers to send events (`-E` flag). Update worker command in docker-compose.yml:

```yaml
# rider, guru, scribe, sentinel — add -E flag
command: celery -A src.celery_app worker -E -Q celery,data,orders,...
```

### 4.5 Prometheus Integration

Add celery-exporter scrape target:
```yaml
# monitoring/prometheus/prometheus.yml
- job_name: 'celery'
  static_configs:
    - targets: ['celery-exporter:9808']
```

Key metrics from celery-exporter:
- `celery_task_succeeded_total` (counter, by task name)
- `celery_task_failed_total` (counter)
- `celery_tasks_runtime_seconds` (histogram)
- `celery_tasks_latency_seconds` (histogram, queue→start)
- `celery_workers` (gauge, alive count)

### 4.6 Grafana Dashboard

New provisioned dashboard: `monitoring/grafana/provisioning/dashboards/celery.json`
- Task throughput (tasks/min by type)
- Task latency percentiles (p50, p95, p99)
- Queue depth per queue
- Worker status
- Failed task rate alert

### 4.7 Files to Create/Modify

| File | Action |
|------|--------|
| `infrastructure/docker/docker-compose.yml` | MODIFY — add flower + celery-exporter |
| `monitoring/prometheus/prometheus.yml` | MODIFY — add celery scrape target |
| `monitoring/grafana/provisioning/dashboards/celery.json` | CREATE |
| `scripts/docker-verify.sh` | MODIFY — add to monitoring-full checks |

---

## 5. Options Strategies (QuantLib)

### 5.1 Problem

OptionsStrategy base class exists but has zero concrete implementations. Extensive multi-leg infrastructure exists but no strategy uses it.

> **Existing code (542 lines total)**:
> - `packages/chetak-strategies/options.py` — OptionsStrategy base (68 lines), UnderlyingMapper pattern
> - `services/backend/src/options/multi_leg.py` — MultiLegBuilder + 7 pre-built templates: long_straddle, short_straddle, long_strangle, bull_call_spread, bear_put_spread, iron_condor, iron_butterfly (215 lines)
> - `services/backend/src/options/greeks.py` — BlackScholesModel with delta/gamma/theta/vega/rho + Newton-Raphson IV (178 lines)
> - `services/backend/src/options/payoff.py` — PayoffCalculator for multi-leg P&L diagrams (135 lines)
> - `services/backend/src/risk/iv_surface.py` — Spline-based IV surface (202 lines)
> - `services/backend/src/api/v1/endpoints/options.py` — 4 API endpoints mounted at `/options`
> - `InstrumentMetadataCache.lot_size` — dynamic lot sizes from broker data, `LotSizeCheck` guard validates quantities

### 5.2 Approach

QuantLib v1.41 as **optional** production-grade pricer (fallback to existing BlackScholesModel). 4 concrete strategy implementations using **existing** MultiLegBuilder templates. All registered via `@register_strategy`. Activated when account grows to ~Rs 15K+ (F&O capital requirement).

### 5.3 Architecture (QCLAW)

```
Q-Logic (packages/chetak-strategies)
├── options/
│   ├── base.py (existing OptionsStrategy — no changes)
│   ├── covered_call.py        @register_strategy("covered_call")
│   ├── bull_call_spread.py    @register_strategy("bull_call_spread")
│   ├── iron_condor.py         @register_strategy("iron_condor")
│   └── straddle.py            @register_strategy("straddle_920")
│
│   Each strategy:
│   ├── on_tick(tick) → Signal (with legs in metadata)
│   ├── regime_affinity dict (4-state regime)
│   ├── adjust_for_regime(regime, params) → modified params
│   ├── Uses MultiLegBuilder (existing) for leg construction
│   └── Uses QuantLibPricer for Greeks-based entry/exit
│
Q-Logic (packages/chetak-analytics-common)
├── options/
│   ├── quantlib_pricer.py     NEW — wraps QuantLib
│   └── greeks.py              EXISTING — fallback pricer

Q-Adapter (services/strategy-engine)
├── data/daily_ohlc_provider.py (existing — provides underlying price)
└── risk/iv_surface.py (existing — provides IV for strike selection)
```

### 5.4 QuantLib Pricer

```python
# packages/chetak-analytics-common/src/chetak_analytics_common/options/quantlib_pricer.py
class QuantLibPricer:
    """Production-grade European option pricing via QuantLib.

    QuantLib v1.41 C++ core with SWIG bindings.
    Sub-microsecond per analytical price. 10K+ options/second.

    CAVEAT: QuantLib is NOT thread-safe (global evaluation date).
    Use multiprocessing, not threading, for parallel pricing.

    Indian market conventions:
    - Risk-free rate: MIBOR overnight (~6.5%)
    - Day count: Actual/365 Fixed
    - Options: European for index (Nifty/BankNifty), American for stocks
    - Lot sizes: Dynamic from broker instrument data via InstrumentMetadataCache
      (Nifty=75, BankNifty=30 post Nov 2024 SEBI revision)
    - LotSizeCheck guard already enforces quantity validation in OMS pipeline
    """
    MIBOR_RATE: float = 0.065  # Overnight MIBOR ~6.5%

    def price(self, spot, strike, expiry_days, volatility,
              option_type="call", risk_free=None) -> float:
        """European BSM price via QuantLib AnalyticEuropeanEngine."""
        ...

    def greeks(self, spot, strike, expiry_days, volatility,
               option_type="call", risk_free=None) -> OptionGreeks:
        """All Greeks in one call (delta, gamma, theta, vega, rho)."""
        ...

    def implied_vol(self, market_price, spot, strike, expiry_days,
                    option_type="call", risk_free=None) -> float:
        """IV via QuantLib Brent solver (more robust than Newton-Raphson)."""
        ...
```

### 5.5 Strategy Implementations

**CoveredCallStrategy** (income generation, mild bullish):
```python
# Regime: trending_up=0.8, mean_reverting=0.3, high_vol=0.2, low_vol=0.7
# Entry: Long stock + Short 1-2 delta OTM Call (30-45 DTE)
# Exit: Roll at 21 DTE or if short call delta > 0.4
# Risk: Limited upside (strike cap), full downside
# Capital: Requires holding underlying stock
```

**BullCallSpreadStrategy** (directional, defined risk):
```python
# Regime: trending_up=0.9, mean_reverting=0.2, high_vol=0.4, low_vol=0.6
# Entry: Long ATM Call + Short OTM Call (same expiry)
# Exit: Target 50% max profit, or time stop at 14 DTE
# Risk: Max loss = net premium paid
# Capital: Net debit spread
```

**IronCondorStrategy** (range-bound, low vol):
```python
# Regime: trending_up=0.2, mean_reverting=0.9, high_vol=0.1, low_vol=0.8
# Entry: Short OTM Call + Short OTM Put + Long further OTM wings
# Exit: Target 50% max profit, or if either short strike breached
# Risk: Max loss = width of spread - net premium
# Capital: Margin = width of wider spread
```

**StraddleStrategy** (pre-event volatility):
```python
# Regime: trending_up=0.3, mean_reverting=0.3, high_vol=0.95, low_vol=0.05
# Entry: Long ATM Call + Long ATM Put (near expiry, 7-14 DTE)
# Exit: Target 1.5x premium paid, or on-event day close
# Risk: Full premium loss if range-bound
# Capital: Total premium paid
```

### 5.6 Strike Selection

```python
# Common to all options strategies
def _select_strike(self, spot: float, offset_pct: float,
                   option_type: str) -> float:
    """Select nearest valid NSE strike price.

    NSE strike intervals: Nifty=50, BankNifty=100, stock F&O=variable.
    """
    interval = self._strike_interval  # From instrument metadata cache
    raw_strike = spot * (1 + offset_pct)
    return round(raw_strike / interval) * interval
```

### 5.7 Dependencies

| Package | Version | Service | Notes |
|---------|---------|---------|-------|
| `QuantLib>=1.41` | 1.41 | guru | Lazy import, optional — fallback to custom BS |

### 5.8 Files to Create/Modify

| File | Action |
|------|--------|
| `packages/chetak-analytics-common/src/chetak_analytics_common/options/quantlib_pricer.py` | CREATE |
| `packages/chetak-strategies/src/chetak_strategies/options/covered_call.py` | CREATE |
| `packages/chetak-strategies/src/chetak_strategies/options/bull_call_spread.py` | CREATE |
| `packages/chetak-strategies/src/chetak_strategies/options/iron_condor.py` | CREATE |
| `packages/chetak-strategies/src/chetak_strategies/options/straddle.py` | CREATE |
| `packages/chetak-strategies/src/chetak_strategies/options/__init__.py` | MODIFY — register strategies |
| `tests/packages/test_quantlib_pricer.py` | CREATE |
| `tests/packages/test_covered_call.py` | CREATE |
| `tests/packages/test_bull_call_spread.py` | CREATE |
| `tests/packages/test_iron_condor.py` | CREATE |
| `tests/packages/test_straddle.py` | CREATE |

---

## 6. Bhavcopy + Scanner + VaR Wiring

### 6.1 Bhavcopy (NSE Daily Delivery Data)

#### Problem
No delivery percentage signal. High delivery % indicates institutional accumulation — a uniquely Indian alpha signal.

#### Critical Note: UDiFF Format
NSE discontinued legacy CSV bhavcopy on July 8, 2024 (Circular 62424). New UDiFF format:
```
URL: https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{YYYYMMDD}_F_0000.csv.zip
```

NSE blocks bare HTTP requests. Use `jugaad-data` library (handles cookie/header dance).

#### Architecture

```
Q-Worker (rider) — Celery Beat 19:00 IST
├── BhavcopyDownloader (jugaad-data wrapper)
│   ├── Download UDiFF CM bhavcopy
│   ├── Parse: symbol, delivery_qty, total_qty, delivery_pct
│   └── Store → market_data.bhavcopy (hypertable)
│
└── DeliverySignalPublisher
    ├── Compute delivery_pct vs 20-day avg
    ├── Score: above_avg = accumulation signal
    └── Cache → Redis DB 3 delivery:<symbol> (TTL 24h)

Q-Logic (brain)
└── DailyOHLCProvider reads delivery data
    └── Strategies access via self._daily_data.delivery_pct
```

#### DB Schema

```sql
CREATE TABLE IF NOT EXISTS market_data.bhavcopy (
    symbol TEXT NOT NULL,
    trade_date DATE NOT NULL,
    open NUMERIC(15,2),
    high NUMERIC(15,2),
    low NUMERIC(15,2),
    close NUMERIC(15,2),
    total_traded_qty BIGINT,
    delivery_qty BIGINT,
    delivery_pct NUMERIC(5,2),     -- 0.00 to 100.00
    PRIMARY KEY (symbol, trade_date)
);
SELECT create_hypertable('market_data.bhavcopy', 'trade_date',
    chunk_time_interval => INTERVAL '1 month', if_not_exists => TRUE);
```

#### Dependency
| Package | Version | Service |
|---------|---------|---------|
| `jugaad-data>=0.29` | 0.29 | rider |

### 6.2 Pre-Market Scanner Wiring

> **Existing code**: `ChartinkScanner` at `services/strategy-engine/src/external/chartink_scanner.py` — already runs as engine background thread, results cached in Redis DB 3. `chartink_920` strategy already consumes. Only need: Celery task wrapper (~10 lines).

Wire to Celery beat:

```python
"run-scanner-premarket": {
    "task": "tasks.scanner_tasks.run_premarket_scan",
    "schedule": crontab(hour=8, minute=30),
    "options": {"queue": "data"},
}
```

Scanner results cached in Redis DB 3 `scanner:premarket:{date}`. ChartInk920Strategy consumes from there.

### 6.3 VaR Monitor (5-minute)

> **Existing code**: `PortfolioRiskEngine.compute_var()` at `services/backend/src/risk/portfolio_risk.py` (386 lines) — computes historical VaR, CVaR, stress tests, concentration checks. All math done. Only need: periodic Celery task + breach alert publisher. Zero algorithm work.

Wire existing method to periodic Celery task:

```python
"var-monitor-5m": {
    "task": "tasks.risk_tasks.compute_portfolio_var",
    "schedule": 300.0,
    "options": {"queue": "compliance"},
}
```

When VaR breaches configurable threshold → publish to `risk.events` Kafka topic + set Redis alert key `risk:var_breach` (TTL 5m).

### 6.4 Files to Create/Modify

| File | Action |
|------|--------|
| `services/worker/src/tasks/bhavcopy_tasks.py` | CREATE — bhavcopy download |
| `services/worker/src/tasks/scanner_tasks.py` | CREATE — pre-market scanner |
| `services/worker/src/tasks/risk_tasks.py` | CREATE (or MODIFY if exists) — VaR monitor |
| `services/worker/src/celery_app.py` | MODIFY — 3 new beat schedules |
| `infrastructure/timescaledb/init.sql` | MODIFY — add bhavcopy table |
| `services/worker/requirements.txt` | MODIFY — add jugaad-data |
| `tests/worker/test_bhavcopy_tasks.py` | CREATE |
| `tests/worker/test_var_monitor.py` | CREATE |

---

## 7. tsfresh Feature Engineering

### 7.1 Problem

Feature set limited to 42 pandas-ta indicators. Missing temporal/statistical features (autocorrelation, entropy, wavelet coefficients) that capture market microstructure.

### 7.2 Approach

tsfresh v0.21.1 with curated financial feature subset (~50 features from EfficientFCParameters). Combined with existing 42 pandas-ta features → ~92 total features. Runs in guru worker during daily training pipeline.

### 7.3 Integration

```python
# services/worker/src/ml/feature_engineering.py (existing, extend)
class EnhancedFeatureEngineer:
    """Extended feature engineering with tsfresh temporal features.

    Existing: 42 pandas-ta features (RSI, MACD, BB, ATR, etc.)
    New: ~50 tsfresh statistical features
    Total: ~92 features per symbol
    """
    # Custom financial feature subset (not full EfficientFCParameters)
    TSFRESH_PARAMS: ClassVar[dict] = {
        "autocorrelation": [{"lag": i} for i in range(1, 11)],
        "partial_autocorrelation": [{"lag": i} for i in range(1, 6)],
        "sample_entropy": None,
        "c3": [{"lag": 1}, {"lag": 2}, {"lag": 3}],
        "number_peaks": [{"n": 3}, {"n": 5}, {"n": 10}],
        "skewness": None,
        "kurtosis": None,
        "longest_strike_above_mean": None,
        "longest_strike_below_mean": None,
        "agg_autocorrelation": [
            {"f_agg": "mean", "maxlag": 10},
            {"f_agg": "var", "maxlag": 10},
        ],
        "change_quantiles": [
            {"ql": 0.1, "qh": 0.9, "isabs": True, "f_agg": "mean"},
        ],
        "fft_coefficient": [
            {"coeff": i, "attr": "abs"} for i in range(5)
        ],
        "approximate_entropy": [{"m": 2, "r": 0.1}],
    }

    def _compute_tsfresh_features(self, ohlcv_df: pd.DataFrame) -> pd.DataFrame:
        """Extract tsfresh features from close+volume series."""
        from tsfresh import extract_features
        return extract_features(
            ohlcv_df, column_id="symbol", column_sort="timestamp",
            default_fc_parameters=self.TSFRESH_PARAMS, n_jobs=1,
        )
```

### 7.4 Computational Budget

For 200 symbols × 375 bars (1 trading day at 1-min):
- MinimalFCParameters: seconds, <1GB RAM
- Custom subset (~50 features): ~30s, ~2GB RAM
- Runs in guru worker (4GB RAM limit) — fits comfortably

### 7.5 Dependencies

| Package | Version | Service |
|---------|---------|---------|
| `tsfresh>=0.21.0` | 0.21.1 | guru |

### 7.6 Files to Create/Modify

| File | Action |
|------|--------|
| `services/worker/src/ml/feature_engineering.py` | MODIFY — add tsfresh integration |
| `services/worker/requirements.txt` | MODIFY — add tsfresh |
| `tests/worker/test_tsfresh_features.py` | CREATE |

---

## 8. Cross-Cutting Concerns

### 8.1 End-to-End Wiring Matrix

| Feature | Writer | Storage | Reader | API |
|---------|--------|---------|--------|-----|
| Sentiment | guru (Celery) | Redis DB 4 + DB | brain (signal_service) | GET /analytics/sentiment |
| Attribution | rider (Celery) | DB analytics | forge (API) | GET /analytics/attribution |
| Portfolio Opt | rider (autopilot) | Redis DB 3 | forge (API) | POST /analytics/optimize |
| Flower | container | — | browser :5555 | — |
| Options | brain (strategy) | Kafka + DB | forge (API) | existing /options/* |
| Bhavcopy | rider (Celery) | DB market_data | brain (DailyOHLC) | GET /market-data/bhavcopy |
| Scanner | rider (Celery) | Redis DB 3 | brain (Chartink920) | GET /scanner/results |
| VaR | rider (Celery) | Redis DB 5 + Kafka | forge (risk API) | GET /risk/var |
| tsfresh | guru (training) | feature vectors | guru (inference) | — (internal) |

### 8.2 New Celery Beat Schedule (6 additions)

| Task | Schedule | Queue |
|------|----------|-------|
| `collect-news-30m` | */30 min (09:00-16:00 IST) | data |
| `score-news-sentiment` | 08:50 IST | ml_training |
| `download-bhavcopy` | 19:00 IST | data |
| `run-scanner-premarket` | 08:30 IST | data |
| `var-monitor-5m` | Every 300s | compliance |
| `factor-attribution-daily` | 16:15 IST | data |

### 8.3 Docker Compose Changes

| Change | Profile |
|--------|---------|
| Add flower container | monitoring-full |
| Add celery-exporter container | monitoring-full |
| Add `-E` flag to rider/guru/scribe/sentinel | default |
| Add `TRANSFORMERS_CACHE` env to guru | default |

### 8.4 DB Migrations (init.sql additions)

1. `ml_features.sentiment_scores` (hypertable)
2. `analytics.factor_attribution`
3. `market_data.bhavcopy` (hypertable)
4. `instruments.sector` column (ALTER TABLE)

### 8.5 Redis Key Additions

| Key Pattern | DB | TTL | Writer | Reader |
|-------------|-----|-----|--------|--------|
| `sentiment:<symbol>` | 4 | 4h | guru | brain |
| `delivery:<symbol>` | 3 | 24h | rider | brain |
| `scanner:premarket:<date>` | 3 | 24h | rider | brain |
| `risk:var_breach` | 5 | 5m | rider | forge |

---

## 9. Dependency Matrix

### New Python Packages

| Package | Version | Size | Service | Required/Optional |
|---------|---------|------|---------|-------------------|
| `transformers>=4.40.0` | 4.46+ | ~500MB (model) | guru | Required (NLP) |
| `newspaper4k>=0.9.3` | 0.9.3.1 | ~15MB | guru | Required (NLP) |
| `feedparser>=6.0.0` | 6.0.11 | ~1MB | guru | Required (NLP) |
| `pyportfolioopt>=1.5.4` | 1.5.4 | ~15MB | rider | Required (portfolio) |
| `quantstats-lumi>=1.1.0` | 1.1.0 | ~10MB | rider | Required (tearsheets) |
| `QuantLib>=1.41` | 1.41 | ~50MB | guru | Optional (fallback: custom BS) |
| `tsfresh>=0.21.0` | 0.21.1 | ~20MB | guru | Optional (fallback: pandas-ta only) |
| `jugaad-data>=0.29` | 0.29 | ~5MB | rider | Required (bhavcopy) |

### New Docker Containers

| Container | Image | Port | Profile | Resources |
|-----------|-------|------|---------|-----------|
| chetak-flower | mher/flower:2.0 | 5555 | monitoring-full | 0.5 CPU, 256M |
| chetak-celery-exporter | danihodovic/celery-exporter | 9808 | monitoring-full | 0.25 CPU, 128M |

### Service requirements.txt Impact

| Service | Additions |
|---------|-----------|
| `services/worker/requirements.txt` | +transformers, newspaper4k, feedparser, pyportfolioopt, quantstats-lumi, jugaad-data, tsfresh |
| `packages/chetak-analytics-common/setup.cfg` | +pyportfolioopt (optional extra) |
| `packages/chetak-strategies/setup.cfg` | QuantLib (optional extra) |

Note: Heavy deps (transformers, QuantLib, tsfresh) should be OPTIONAL with lazy imports. Core functionality works without them.

---

## 10. Test Strategy

### Unit Tests (Pure Q-Logic, no I/O)

| Component | Tests | Focus |
|-----------|-------|-------|
| SentimentScorer | 8 | FinBERT output parsing, numeric conversion, batch processing |
| NewsCollector | 5 | RSS parsing, rate limiting, dedup |
| SymbolExtractor | 6 | Company name matching, edge cases |
| BrinsonFachlerAttribution | 8 | Math correctness, sector decomposition, edge cases |
| PortfolioOptimizer | 8 | HRP, EF, BL — weight constraints, fallback behavior |
| QuantLibPricer | 8 | Price, Greeks, IV — cross-validate with custom BS |
| CoveredCallStrategy | 8 | Entry/exit signals, regime adjustment, strike selection |
| BullCallSpreadStrategy | 8 | Spread construction, max loss, profit target |
| IronCondorStrategy | 8 | 4-leg construction, wing width, breach exit |
| StraddleStrategy | 8 | ATM selection, vol entry condition, premium target |
| BhavcopyParser | 5 | UDiFF format parsing, delivery calculation |
| tsfresh integration | 5 | Feature count, NaN handling, custom params |

### Integration Tests (requires Redis/DB)

| Component | Tests | Focus |
|-----------|-------|-------|
| Sentiment Redis cache | 3 | Write/read/TTL |
| Attribution DB persistence | 3 | Store/retrieve/period filter |
| Bhavcopy DB insert | 3 | Upsert, hypertable, date range query |
| VaR threshold alert | 2 | Breach → Kafka + Redis |
| Scanner wiring | 2 | Celery → Redis → strategy read |

### Contract Tests (cross-service boundary)

| Contract | Tests | Focus |
|----------|-------|-------|
| Sentiment: guru → brain | 2 | Redis schema, score range |
| Attribution: rider → forge | 2 | API response shape |
| Bhavcopy: rider → brain | 2 | Delivery data format |
| Options: brain → forge | 2 | Multi-leg order format |

### Estimated Test Count

| Category | Count |
|----------|-------|
| Unit tests | ~85 |
| Integration tests | ~13 |
| Contract tests | ~8 |
| Docker verify additions | ~4 |
| **Total new tests** | **~110** |

Current baseline: 2,499 → Target: ~2,609

---

## Appendix A: Implementation Order

Dependencies between groups determine build order:

```
Phase 1 (no dependencies):
├── Group E: Flower + Exporter (zero code, Docker only)
├── Group G: Bhavcopy + Scanner + VaR (wiring exercises)
└── Group H: tsfresh (extend existing file)

Phase 2 (depends on Phase 1 DB tables):
├── Group C: Factor Attribution (needs bhavcopy for sector weights)
└── Group D: Portfolio Optimization (needs sufficient return history)

Phase 3 (independent, heaviest):
├── Group A: NLP/Sentiment Pipeline (new pipeline, model download)
└── Group F: Options Strategies (new strategies, QuantLib integration)
```

## Appendix B: Deferred Items

| Item | Reason | When |
|------|--------|------|
| Strategy DAG Builder | Deferred to UI development phase | Frontend v3 |
| Level 2 Market Depth | Requires paid data subscription | When profitable |
| Multi-Account Manager | Single broker account | When scaling |
| MLflow | Redis+DB registry sufficient | When >10 models |
| river/vowpalwabbit | No streaming ML need yet | Future |
| featuretools | tsfresh covers time-series better | Never (wrong use case) |
| flagsmith | is_active + pub/sub sufficient | When >50 feature flags |
