# Worker & ML Training Architecture -- Pod 7

> **Implementation Status (2026-02-16):** Pod 7 (Worker) is **DONE**. Historical writer, 4 Celery task modules, ML pipeline (feature_engineering, model_publisher, validation), health, metrics all implemented. **QCLAW v2.0:** Added `worker-projection` and `worker-compliance` services.

> **Version 2.0 (QCLAW)** | **Pod 7 in the 10-Pod Topology** | **Status: Design Complete + QCLAW Workers**

> [!IMPORTANT]
> **QCLAW v2.0 Upgrade (Feb 2026)**: Pod 7 now includes two additional worker services:
> - **`worker-projection`**: Kafka event consumer that maintains CQRS read models. Consumes from `trading.events.orders` and `trading.events.positions`, writes to Redis DB 5 (`PositionView`, `OrderBookView`) and TimescaleDB (`PnLView`). See `packages/chetak-projections/`.
> - **`worker-compliance`**: SEBI compliance monitor. Runs `OTRCalculator` every 60 seconds to check Order-to-Trade Ratio per `algo_id`. Alerts if OTR > 50. See `services/worker/src/compliance/otr_calculator.py`.
> - Both services are configured in `docker-compose.yml` as standalone containers.

## Document Control

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-02-10 | Initial design extracted from SYSTEM_ARCHITECTURE.md and IMPLEMENTATION_BLUEPRINT.md |

**Companion Documents:**
- [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) -- Section 4 (Pod 7 spec), Section 8 (AI/ML Pipeline), Section 14.6 (Shared Packages)
- [AI_ML_ARCHITECTURE.md](AI_ML_ARCHITECTURE.md) -- AI/ML v1.0: Feature Store, Model Registry, Hyperopt, Auto-Feature Expansion, CI Parity Test (Section 4.3.1)
- [STRATEGY_ENGINE_ARCHITECTURE.md](STRATEGY_ENGINE_ARCHITECTURE.md) -- Section 10 (ML Inference: FeatureComputer, ModelServer, SignalScorer)
- [MARKET_DATA_FEED_ARCHITECTURE.md](MARKET_DATA_FEED_ARCHITECTURE.md) -- Section 3.3 (Historical Writer batch writes)
- [OMS_ARCHITECTURE.md](OMS_ARCHITECTURE.md) -- Section 13.3 (Kafka audit publisher → Pod 7)
- [DOMAIN_ANALYSIS.md](DOMAIN_ANALYSIS.md) -- Issue H2 (Feature parity), Recommendation R1 (chetak-features shared package)
- [IMPLEMENTATION_BLUEPRINT.md](IMPLEMENTATION_BLUEPRINT.md) -- Section 5.3 (Worker implementation)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Overview](#2-architecture-overview)
3. [Historical Writer](#3-historical-writer)
4. [OHLCV Aggregator](#4-ohlcv-aggregator)
5. [ML Feature Engineering](#5-ml-feature-engineering)
6. [ML Model Training](#6-ml-model-training)
7. [ML Model Publishing](#7-ml-model-publishing)
8. [Walk-Forward Validation](#8-walk-forward-validation)
9. [Corporate Actions Fetcher](#9-corporate-actions-fetcher)
10. [Celery Task Infrastructure](#10-celery-task-infrastructure)
11. [Celery Beat Schedule](#11-celery-beat-schedule)
12. [Configuration](#12-configuration)
13. [Communication & Data Flow](#13-communication--data-flow)
14. [Splittability (Design Principle P5)](#14-splittability-design-principle-p5)
15. [Health & Observability](#15-health--observability)
16. [Failure Modes & Recovery](#16-failure-modes--recovery)
17. [File Layout](#17-file-layout)

---

## 1. Executive Summary

Pod 7 is the **background processing hub** of the Chetak Trading Platform. It runs outside the critical trading path, handling:

- **Durable data persistence** -- Kafka → TimescaleDB via Historical Writer
- **ML pipeline** -- Feature engineering, model training, walk-forward validation, publishing
- **Scheduled tasks** -- Market open/close routines, P&L calculation, data cleanup
- **Audit persistence** -- Order and risk events from Kafka topics

Pod 7 is **never on the critical latency path**. Kafka buffers all incoming data, providing natural backpressure and replay capability. If Pod 7 goes down, no live trades are affected -- data simply accumulates in Kafka until Pod 7 recovers.

**Resource Budget:** 1.0 CPU (request) / 2.0 CPU (limit), 2 GB RAM

---

## 2. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                    POD 7: Workers + ML Training                     │
│                                                                     │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │  Container 1: Celery Worker (x4 concurrency)                  │  │
│  │                                                               │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐  │  │
│  │  │ ML Feature   │  │ ML Model     │  │ Corporate Actions  │  │  │
│  │  │ Engineering  │  │ Training     │  │ Fetcher            │  │  │
│  │  └──────┬───────┘  └──────┬───────┘  └────────┬───────────┘  │  │
│  │         │                  │                    │              │  │
│  │  ┌──────┴───────┐  ┌──────┴───────┐  ┌────────┴───────────┐  │  │
│  │  │ Walk-Forward │  │ Model        │  │ Daily P&L /        │  │  │
│  │  │ Validation   │  │ Publisher    │  │ Cleanup Tasks      │  │  │
│  │  └──────────────┘  └──────────────┘  └────────────────────┘  │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │  Container 2: Celery Beat (x1, scheduler)                     │  │
│  │  Cron-like scheduler for all periodic tasks                   │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │  Container 3: Historical Writer (Kafka Consumer)              │  │
│  │                                                               │  │
│  │  Topics: market-data.ticks, order.events, strategy.events     │  │
│  │  Consumer Group: historical-writer                            │  │
│  │  Batch: 500 records / 1 sec → asyncpg COPY → TimescaleDB     │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  Health: :9100/health  Metrics: :9100/metrics                       │
└─────────────────────────────────────────────────────────────────────┘
         │                    │                       │
         ▼                    ▼                       ▼
  ┌─────────────┐   ┌────────────────┐   ┌──────────────────┐
  │ Pod 3:Kafka │   │ Pod 1:Timescale│   │ Pod 2:Redis DB 4 │
  │ (consume)   │   │ (write)        │   │ (model publish)  │
  └─────────────┘   └────────────────┘   └──────────────────┘
```

**Container Layout:**

| Container | Replicas | Role | Process |
|-----------|----------|------|---------|
| celery-worker | 1 pod, 4 threads | Execute async tasks (ML, cleanup, P&L) | `celery -A worker.celery_app worker -c 4` |
| celery-beat | 1 pod, 1 thread | Schedule periodic tasks | `celery -A worker.celery_app beat` |
| historical-writer | 1 pod, 1 thread | Kafka → TimescaleDB persistence | Python async loop |

All three containers share the same Docker image (`chetak/backend:dev`) and are started with different entrypoint commands.

---

## 3. Historical Writer

**File:** `services/worker/historical_writer.py`

The Historical Writer is a Kafka consumer that persists tick data, order events, and strategy events to TimescaleDB in high-throughput batches.

### 3.1 Kafka Consumer Configuration

```python
@dataclass
class HistoricalWriterConfig:
    kafka_bootstrap: str = "kafka:9092"
    consumer_group: str = "historical-writer"
    topics: list[str] = field(default_factory=lambda: [
        "market-data.ticks",
        "order.events",
        "strategy.events",
    ])
    batch_size: int = 500              # Records per batch
    flush_interval_s: float = 1.0      # Max wait before flushing partial batch
    db_url: str = "postgresql://..."   # TimescaleDB asyncpg connection
    max_retries: int = 3               # Per-batch retry count
    auto_offset_reset: str = "earliest"  # Start from beginning if no offset
```

### 3.2 Write Pipeline

```
Kafka topic(s)
    │
    ▼ poll (max 500 msgs)
┌──────────────────────────────────────┐
│  Batch Accumulator                   │
│  500 records OR 1 sec flush timer    │
└──────────────┬───────────────────────┘
               │
               ▼ route by topic
    ┌──────────┼──────────────┐
    │          │              │
    ▼          ▼              ▼
  ticks    order_events   strategy_events
    │          │              │
    ▼          ▼              ▼
  COPY to    INSERT to     INSERT to
  market_data orders/fills  analytics/
  .hist_ticks               strategy_perf
    │          │              │
    └──────────┼──────────────┘
               │
               ▼ on success
         consumer.commit()   ← manual commit = exactly-once semantics
```

### 3.3 Batch Insert Implementation

```python
class HistoricalWriter:
    """Kafka consumer that persists data to TimescaleDB using asyncpg COPY.
    
    Source: MARKET_DATA_FEED_ARCHITECTURE.md Section 3.3
    """

    BATCH_SIZE = 500
    FLUSH_INTERVAL = 1.0  # seconds

    def __init__(self, config: HistoricalWriterConfig):
        self._config = config
        self._consumer: AIOKafkaConsumer = None
        self._db_pool: asyncpg.Pool = None
        self._batch: list[tuple] = []
        self._last_flush: float = time.monotonic()
        self._running = False

    async def start(self) -> None:
        """Initialize Kafka consumer and DB pool."""
        self._db_pool = await asyncpg.create_pool(
            self._config.db_url, min_size=2, max_size=5
        )
        self._consumer = AIOKafkaConsumer(
            *self._config.topics,
            bootstrap_servers=self._config.kafka_bootstrap,
            group_id=self._config.consumer_group,
            auto_offset_reset=self._config.auto_offset_reset,
            enable_auto_commit=False,  # Manual commit after DB write
        )
        await self._consumer.start()
        self._running = True

    async def run(self) -> None:
        """Main consume loop."""
        while self._running:
            messages = await self._consumer.getmany(
                timeout_ms=int(self.FLUSH_INTERVAL * 1000),
                max_records=self.BATCH_SIZE,
            )
            for tp, records in messages.items():
                for record in records:
                    self._batch.append(self._deserialize(tp.topic, record))

            now = time.monotonic()
            if len(self._batch) >= self.BATCH_SIZE or (
                self._batch and now - self._last_flush >= self.FLUSH_INTERVAL
            ):
                await self._flush_batch()
                await self._consumer.commit()
                self._last_flush = now

    async def _flush_batch(self) -> None:
        """Write batch to TimescaleDB using COPY for maximum throughput."""
        if not self._batch:
            return

        # Separate by target table
        tick_rows = [r for r in self._batch if r[0] == "tick"]
        order_rows = [r for r in self._batch if r[0] == "order"]
        strategy_rows = [r for r in self._batch if r[0] == "strategy"]

        async with self._db_pool.acquire() as conn:
            if tick_rows:
                await conn.copy_records_to_table(
                    "market_data.historical_ticks",
                    records=[(r[1], r[2], r[3], r[4], r[5]) for r in tick_rows],
                    columns=["timestamp", "symbol", "price", "volume", "sequence"],
                )
            if order_rows:
                # Individual inserts for order events (lower volume)
                for row in order_rows:
                    await conn.execute(
                        "INSERT INTO audit_log (event_type, entity_type, entity_id, details, created_at) "
                        "VALUES ($1, $2, $3, $4, $5)",
                        "order_event", "order", row[1], row[2], row[3],
                    )
            if strategy_rows:
                await conn.copy_records_to_table(
                    "analytics.strategy_performance",
                    records=[(r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in strategy_rows],
                    columns=["timestamp", "strategy_id", "pnl", "trades_count",
                             "win_rate", "sharpe_ratio", "max_drawdown"],
                )

        HISTORICAL_WRITER_BATCH_SIZE.observe(len(self._batch))
        HISTORICAL_WRITER_FLUSHES.inc()
        self._batch.clear()

    def _deserialize(self, topic: str, record) -> tuple:
        """Deserialize Kafka record based on topic."""
        data = orjson.loads(record.value)
        if topic == "market-data.ticks":
            return ("tick", data["timestamp"], data["symbol"],
                    data["price"], data.get("volume", 0), data.get("sequence", 0))
        elif topic == "order.events":
            return ("order", data["order_id"], orjson.dumps(data).decode(),
                    datetime.fromisoformat(data["timestamp"]))
        elif topic == "strategy.events":
            return ("strategy", data["timestamp"], data["strategy_id"],
                    data.get("pnl", 0), data.get("trades_count", 0),
                    data.get("win_rate", 0), data.get("sharpe_ratio"),
                    data.get("max_drawdown"))
        raise ValueError(f"Unknown topic: {topic}")

    async def stop(self) -> None:
        """Graceful shutdown: flush remaining batch, commit, close."""
        self._running = False
        if self._batch:
            await self._flush_batch()
            await self._consumer.commit()
        await self._consumer.stop()
        await self._db_pool.close()
```

### 3.4 Performance Targets

| Metric | Target | Notes |
|--------|--------|-------|
| Throughput | 10,000 ticks/sec sustained | asyncpg COPY is ~50x faster than individual INSERTs |
| Batch latency | <100ms per 500-record batch | Dominated by DB write time |
| Kafka consumer lag | <1,000 messages | Alert if lag exceeds this |
| End-to-end delay | <5 seconds tick-to-DB | Non-critical, Kafka buffers |
| Recovery time | <30 seconds | Re-consume from last committed offset |

---

## 4. OHLCV Aggregator

**File:** `services/worker/ohlcv_aggregator.py`

Aggregates raw ticks from `market_data.historical_ticks` into 1-minute OHLCV candles stored in `market_data.ohlcv_1m`. These candles are used by Pod 6 for indicator warm-up on strategy startup.

```python
class OHLCVAggregator:
    """Runs as a Celery task, triggered after market close.
    
    Reads today's ticks from TimescaleDB, aggregates to 1-min candles,
    and upserts into market_data.ohlcv_1m.
    """

    INTERVAL = timedelta(minutes=1)

    async def aggregate_day(self, date: date, symbols: list[str] | None = None) -> int:
        """Aggregate all ticks for a given date into 1-min OHLCV candles.
        
        Uses TimescaleDB time_bucket for efficient server-side aggregation.
        Returns number of candles written.
        """
        query = """
            INSERT INTO market_data.ohlcv_1m (ts, symbol, o, h, l, c, v)
            SELECT
                time_bucket('1 minute', timestamp) AS ts,
                symbol,
                first(price, timestamp) AS o,
                max(price) AS h,
                min(price) AS l,
                last(price, timestamp) AS c,
                sum(volume)::bigint AS v
            FROM market_data.historical_ticks
            WHERE timestamp >= $1::timestamptz
              AND timestamp < $2::timestamptz
            GROUP BY ts, symbol
            ON CONFLICT DO NOTHING
        """
        start = datetime.combine(date, time(9, 15), tzinfo=IST)
        end = datetime.combine(date, time(15, 30), tzinfo=IST)

        async with self._db_pool.acquire() as conn:
            result = await conn.execute(query, start, end)
            count = int(result.split()[-1])
            OHLCV_CANDLES_WRITTEN.inc(count)
            return count
```

---

## 5. ML Feature Engineering

**File:** `services/worker/ml/feature_engineering.py`

Computes offline feature vectors from historical data. These features **must be byte-identical** to the online `FeatureComputer` in Pod 6 (see STRATEGY_ENGINE_ARCHITECTURE.md Section 15).

### 5.1 Feature Vector (18 features)

| Index | Feature | Category | Source |
|-------|---------|----------|--------|
| 0-4 | `rsi_14`, `ema_9`, `ema_21`, `macd_histogram`, `bollinger_pct_b` | Technical (always) | OHLCV candles |
| 5-7 | `atr_14`, `volume_ratio_20`, `price_momentum_5`, `price_momentum_20` | Technical (always) | OHLCV candles |
| 8-10 | `vwap_distance`, `obv_slope` | Technical (always) | OHLCV candles |
| 11-14 | `doji_flag`, `engulfing_flag`, `hammer_flag`, `three_soldiers_flag` | Pattern (optional) | OHLCV candles |
| 15-17 | `bid_ask_imbalance`, `trade_flow_ratio`, `spread_pct` | Order Flow (optional) | OMS book snapshots |

### 5.2 Offline Feature Pipeline

```python
class OfflineFeatureEngineer:
    """Compute feature vectors from historical OHLCV data.
    
    CRITICAL: Feature computation logic MUST match Pod 6 FeatureComputer exactly.
    Any changes here require updating Pod 6 FeatureComputer in lockstep.
    Run test_ml_parity.py to verify alignment.
    """

    async def compute_features(
        self,
        symbol: str,
        start_date: date,
        end_date: date,
        lookback_bars: int = 50,
    ) -> np.ndarray:
        """Compute feature matrix for a symbol over date range.
        
        Uses chetak-features.FeatureComputer -- same code path as online (Pod 6).
        This ensures byte-identical feature indices 0-17 between offline training
        and online inference. See AI_ML_ARCHITECTURE.md Section 4.3 CORE_FEATURES.
        
        Returns: np.ndarray of shape (N, 18) where N = number of 1-min bars
        
        Feature index map (from chetak-features.CORE_FEATURES):
          0: rsi_14          1: macd            2: macd_signal
          3: macd_histogram   4: ema_9_ratio     5: ema_21_ratio
          6: sma_20_ratio     7: sma_50_ratio    8: bb_position
          9: atr_14_pct      10: volume_ratio   11: doji_score
         12: engulfing_score 13: support_distance 14: resistance_distance
         15: bid_ask_imbalance 16: trade_flow_ratio 17: spread_pct
        """
        # 1. Load OHLCV candles from TimescaleDB
        candles = await self._load_ohlcv(symbol, start_date, end_date, lookback_bars)

        # 2. Delegate to shared FeatureComputer (chetak-features package)
        #    Same code used by Pod 6 online inference -- ensures parity.
        from chetak_features import FeatureComputer
        computer = FeatureComputer()
        features = computer.compute_batch(candles, lookback_bars)

        # features shape: (N, 18) -- indices 0-17 per CORE_FEATURES
        # Order flow features (15-17) are NaN in offline mode (no live book data)
        features[:, 15:18] = np.nan

        return features

    async def compute_labels(
        self,
        symbol: str,
        start_date: date,
        end_date: date,
        forward_minutes: int = 5,
    ) -> np.ndarray:
        """Compute forward returns as training labels.
        
        label[i] = (close[i + forward_minutes] - close[i]) / close[i]
        """
        candles = await self._load_ohlcv(symbol, start_date, end_date)
        close = candles["close"]
        labels = np.empty(len(close) - forward_minutes, dtype=np.float64)
        labels[:] = (close[forward_minutes:] - close[:-forward_minutes]) / close[:-forward_minutes]
        return labels

    async def save_features(
        self,
        symbol: str,
        features: np.ndarray,
        labels: np.ndarray,
        model_version: str,
    ) -> int:
        """Persist feature vectors to ml_features.feature_vectors table."""
        # ... asyncpg COPY to ml_features.feature_vectors ...
```

### 5.3 Feature Parity Testing

```python
# tests/worker/test_ml_parity.py
"""
Verify that offline FeatureEngineer produces identical features
to online FeatureComputer (Pod 6).

CRITICAL: Run this test after ANY change to feature computation logic.
"""

async def test_feature_parity():
    """Feed same OHLCV data to both offline and online feature computers.
    Assert max absolute difference < 1e-10 for all features."""
    offline = OfflineFeatureEngineer(db_pool=test_pool)
    online = FeatureComputer()  # Pod 6's implementation

    candles = load_test_candles()  # Shared test fixture
    offline_features = await offline.compute_features("RELIANCE", ...)
    online_features = online.compute(candles)

    np.testing.assert_allclose(
        offline_features, online_features,
        atol=1e-10, rtol=0,
        err_msg="Feature parity violation! Offline and online features diverged."
    )
```

---

## 6. ML Model Training

**File:** `services/worker/ml/trainer.py`

### 6.1 Supported Models

| Model | Library | Use Case | Training Time (est.) |
|-------|---------|----------|---------------------|
| XGBoost | `xgboost` | Primary signal scorer | 2-5 min per symbol |
| LightGBM | `lightgbm` | Fast experimentation | 1-3 min per symbol |
| LSTM | PyTorch → ONNX export | Pattern recognition | 15-30 min per symbol |
| Transformer | PyTorch → ONNX export | Complex temporal patterns | 20-45 min per symbol |

### 6.2 Training Pipeline

```python
class ModelTrainer:
    """Train ML models on feature vectors from TimescaleDB.
    
    Runs nightly as a Celery task after market close (16:00 IST).
    """

    async def train_model(
        self,
        model_type: str,              # "xgboost", "lightgbm", "lstm", "transformer"
        symbols: list[str],
        train_start: date,
        train_end: date,
        val_start: date,
        val_end: date,
        hyperparams: dict | None = None,
    ) -> TrainedModel:
        """Full training pipeline:
        1. Load features from ml_features.feature_vectors
        2. Split into train/val
        3. Train model with early stopping
        4. Evaluate on validation set
        5. Return TrainedModel with metrics
        """
        # Load features
        X_train, y_train = await self._load_features(symbols, train_start, train_end)
        X_val, y_val = await self._load_features(symbols, val_start, val_end)

        # Train
        if model_type in ("xgboost", "lightgbm"):
            model = self._train_tree_model(model_type, X_train, y_train, X_val, y_val, hyperparams)
        else:
            model = self._train_nn_model(model_type, X_train, y_train, X_val, y_val, hyperparams)

        # Evaluate
        metrics = self._evaluate(model, X_val, y_val)

        return TrainedModel(
            model=model,
            model_type=model_type,
            version=f"{model_type}_{datetime.now(IST).strftime('%Y%m%d_%H%M')}",
            metrics=metrics,
            feature_count=X_train.shape[1],
            train_samples=len(X_train),
            val_samples=len(X_val),
        )

    def _train_tree_model(self, model_type, X_train, y_train, X_val, y_val, params):
        """Train XGBoost or LightGBM with early stopping."""
        if model_type == "xgboost":
            import xgboost as xgb
            dtrain = xgb.DMatrix(X_train, label=y_train)
            dval = xgb.DMatrix(X_val, label=y_val)
            default_params = {
                "objective": "reg:squarederror",
                "max_depth": 6,
                "learning_rate": 0.05,
                "n_estimators": 500,
                "early_stopping_rounds": 50,
                "tree_method": "hist",
            }
            default_params.update(params or {})
            return xgb.train(default_params, dtrain, evals=[(dval, "val")])
        else:
            import lightgbm as lgb
            default_params = {
                "objective": "regression",
                "max_depth": 6,
                "learning_rate": 0.05,
                "n_estimators": 500,
                "early_stopping_rounds": 50,
            }
            default_params.update(params or {})
            return lgb.train(default_params,
                             lgb.Dataset(X_train, y_train),
                             valid_sets=[lgb.Dataset(X_val, y_val)])

    def _train_nn_model(self, model_type, X_train, y_train, X_val, y_val, params):
        """Train LSTM/Transformer with PyTorch, export to ONNX."""
        import torch
        # ... PyTorch training loop ...
        # Export to ONNX for Pod 6 inference
        torch.onnx.export(model, dummy_input, f"/tmp/{model_type}.onnx")
        return onnx_model
```

### 6.3 Training Metrics

```python
@dataclass
class ModelMetrics:
    mse: float                # Mean squared error
    mae: float                # Mean absolute error
    directional_accuracy: float  # % of correct up/down predictions
    sharpe_ratio: float       # Simulated Sharpe from predicted signals
    max_drawdown: float       # Simulated max drawdown
    information_coefficient: float  # Correlation of predictions with returns
```

**Promotion criteria** (model must beat current production model):
- `directional_accuracy` > current model by at least 1%
- `sharpe_ratio` > current model by at least 0.1
- `max_drawdown` < current model or within 5% tolerance

---

## 7. ML Model Publishing

**File:** `services/worker/ml/model_publisher.py`

After validation, trained models are serialized and published to Redis DB 4 for Pod 6 to load.

```python
class ModelPublisher:
    """Publish trained models to Redis DB 4 for Pod 6 consumption.
    
    Protocol:
    1. Serialize model to bytes (pickle for tree models, ONNX bytes for NN)
    2. Store in Redis: key = "ml:model:{model_type}:{version}"
    3. Update pointer: key = "ml:model:{model_type}:latest" → version string
    4. Publish notification: channel "ml:model:updated" with version info
    5. Pod 6 ModelServer receives notification, loads new model
    """

    async def publish(self, trained_model: TrainedModel) -> None:
        """Publish model to Redis DB 4."""
        redis = aioredis.from_url(self._config.redis_url, db=4)

        # Serialize
        if trained_model.model_type in ("xgboost", "lightgbm"):
            model_bytes = pickle.dumps(trained_model.model)
        else:
            with open(f"/tmp/{trained_model.model_type}.onnx", "rb") as f:
                model_bytes = f.read()

        version = trained_model.version
        model_key = f"ml:model:{trained_model.model_type}:{version}"

        # Store model + metadata
        pipe = redis.pipeline()
        pipe.set(model_key, model_bytes)
        pipe.set(f"{model_key}:meta", orjson.dumps({
            "version": version,
            "model_type": trained_model.model_type,
            "metrics": asdict(trained_model.metrics),
            "feature_count": trained_model.feature_count,
            "train_samples": trained_model.train_samples,
            "published_at": datetime.now(IST).isoformat(),
        }))
        pipe.set(f"ml:model:{trained_model.model_type}:latest", version)
        pipe.expire(model_key, 7 * 86400)  # 7-day TTL (keep recent versions)
        await pipe.execute()

        # Notify Pod 6
        await redis.publish("ml:model:updated", orjson.dumps({
            "model_type": trained_model.model_type,
            "version": version,
        }))

        ML_MODELS_PUBLISHED.labels(model_type=trained_model.model_type).inc()
        logger.info(
            "Published model",
            model_type=trained_model.model_type,
            version=version,
            size_kb=len(model_bytes) // 1024,
        )
```

**Redis Key Layout (DB 4):**

| Key Pattern | Type | TTL | Content |
|-------------|------|-----|---------|
| `ml:model:{type}:{version}` | string (bytes) | 7 days | Serialized model |
| `ml:model:{type}:{version}:meta` | string (JSON) | 7 days | Model metadata |
| `ml:model:{type}:latest` | string | None | Latest version pointer |

**Notification channel:** `ml:model:updated` (Redis pub/sub on DB 4)

---

## 8. Walk-Forward Validation

**File:** `services/worker/ml/walk_forward.py`

Walk-forward validation prevents overfitting by simulating how the model would have performed with rolling training windows.

```python
class WalkForwardValidator:
    """Walk-forward validation with expanding or sliding window.
    
    Example with 6 months of data, 3-month train, 1-month test:
    
    Window 1: Train [Jan-Mar] → Test [Apr]
    Window 2: Train [Jan-Apr] → Test [May]  (expanding)
    Window 3: Train [Feb-May] → Test [Jun]  (sliding)
    """

    async def validate(
        self,
        model_type: str,
        symbols: list[str],
        start_date: date,
        end_date: date,
        train_months: int = 3,
        test_months: int = 1,
        window_type: str = "expanding",  # "expanding" or "sliding"
    ) -> WalkForwardResult:
        """Run walk-forward validation and return aggregated metrics."""
        windows = self._generate_windows(start_date, end_date, train_months, test_months, window_type)
        window_results = []

        for i, (train_start, train_end, test_start, test_end) in enumerate(windows):
            model = await self._trainer.train_model(
                model_type, symbols, train_start, train_end, test_start, test_end
            )
            metrics = model.metrics
            window_results.append(metrics)

            logger.info(
                f"Walk-forward window {i+1}/{len(windows)}",
                train=f"{train_start}→{train_end}",
                test=f"{test_start}→{test_end}",
                directional_accuracy=f"{metrics.directional_accuracy:.2%}",
            )

        return WalkForwardResult(
            window_count=len(windows),
            avg_directional_accuracy=np.mean([w.directional_accuracy for w in window_results]),
            avg_sharpe=np.mean([w.sharpe_ratio for w in window_results]),
            std_sharpe=np.std([w.sharpe_ratio for w in window_results]),
            worst_drawdown=max(w.max_drawdown for w in window_results),
            windows=window_results,
        )
```

**Validation gate:** A model is only published if:
- Walk-forward `avg_directional_accuracy` > 52% (better than random)
- Walk-forward `avg_sharpe` > 0.5
- Walk-forward `std_sharpe` < 1.0 (consistency)

---

## 9. Corporate Actions Fetcher

**File:** `services/worker/corporate_actions.py`

Daily Celery Beat task that fetches corporate actions (splits, dividends, mergers) from broker APIs and persists to TimescaleDB. Pod 6 reads these to adjust positions.

```python
class CorporateActionsFetcher:
    """Fetch corporate actions from broker APIs daily.
    
    Source: STRATEGY_ENGINE_ARCHITECTURE.md Section 8.4
    Schedule: Daily via Celery Beat at 06:00 IST (before market open)
    """

    BROKER_SOURCES = ["fyers_api", "zerodha_api"]

    async def fetch_and_persist(self, date: date = None) -> int:
        """Fetch corporate actions for given date (default: today's ex-date).
        
        Returns count of new actions persisted.
        """
        date = date or datetime.now(IST).date()
        actions = []

        for source in self.BROKER_SOURCES:
            try:
                broker_actions = await self._fetch_from_broker(source, date)
                actions.extend(broker_actions)
            except Exception:
                logger.warning(f"Failed to fetch from {source}", exc_info=True)

        # Deduplicate by (symbol, action_type, ex_date)
        unique = {(a.symbol, a.action_type, a.ex_date): a for a in actions}

        count = 0
        async with self._db_pool.acquire() as conn:
            for action in unique.values():
                result = await conn.execute(
                    """INSERT INTO corporate_actions (symbol, action_type, ex_date, ratio, source)
                       VALUES ($1, $2, $3, $4, $5)
                       ON CONFLICT DO NOTHING""",
                    action.symbol, action.action_type, action.ex_date,
                    action.ratio, action.source,
                )
                if result == "INSERT 0 1":
                    count += 1

        # Notify Pod 6 via Kafka
        if count > 0:
            await self._kafka_producer.send(
                "strategy.events",
                orjson.dumps({"type": "corporate_actions", "date": str(date), "count": count}),
            )

        CORPORATE_ACTIONS_FETCHED.inc(count)
        return count
```

---

## 10. Celery Task Infrastructure

**File:** `services/worker/celery_app.py`

```python
from celery import Celery

app = Celery("chetak-workers")
app.config_from_object({
    "broker_url": f"redis://redis:6379/0",
    "result_backend": f"redis://redis:6379/0",
    "task_serializer": "json",
    "result_serializer": "json",
    "accept_content": ["json"],
    "timezone": "Asia/Kolkata",
    "enable_utc": True,
    "worker_concurrency": 4,
    "worker_prefetch_multiplier": 1,
    "task_acks_late": True,
    "task_reject_on_worker_lost": True,
    "worker_max_tasks_per_child": 1000,  # Prevent memory leaks
    "worker_hijack_root_logger": False,  # Use our structured logging
})
```

**Key Celery Tasks:**

| Task Name | Trigger | Description |
|-----------|---------|-------------|
| `worker.tasks.daily_pnl` | Celery Beat (15:35 IST) | Compute daily P&L per strategy |
| `worker.tasks.ml_feature_engineering` | Celery Beat (16:00 IST) | Compute and store feature vectors |
| `worker.tasks.ml_train_model` | Celery Beat (16:30 IST) | Train and validate models |
| `worker.tasks.ml_walk_forward` | On-demand / weekly | Run walk-forward validation |
| `worker.tasks.corporate_actions` | Celery Beat (06:00 IST) | Fetch corporate actions |
| `worker.tasks.ohlcv_aggregate` | Celery Beat (15:45 IST) | Aggregate ticks to 1-min OHLCV |
| `worker.tasks.data_cleanup` | Celery Beat (00:00 IST) | Compress old ticks, purge cache |
| `worker.tasks.broker_token_refresh` | Celery Beat (every 30 min) | Refresh broker OAuth tokens |
| `worker.tasks.market_preopen` | Celery Beat (09:10 IST) | Warm-up caches, verify broker connectivity |

---

## 11. Celery Beat Schedule

**File:** `services/worker/celery_beat_schedule.py`

```python
from celery.schedules import crontab

BEAT_SCHEDULE = {
    # ===== Pre-Market =====
    "market-preopen": {
        "task": "worker.tasks.market_preopen",
        "schedule": crontab(hour=9, minute=10, day_of_week="1-5"),  # Mon-Fri
        "kwargs": {},
    },

    # ===== During Market =====
    "broker-token-refresh": {
        "task": "worker.tasks.broker_token_refresh",
        "schedule": crontab(minute="*/30"),
        "kwargs": {},
    },

    # ===== Post-Market =====
    "daily-pnl": {
        "task": "worker.tasks.daily_pnl",
        "schedule": crontab(hour=15, minute=35, day_of_week="1-5"),
        "kwargs": {},
    },
    "ohlcv-aggregate": {
        "task": "worker.tasks.ohlcv_aggregate",
        "schedule": crontab(hour=15, minute=45, day_of_week="1-5"),
        "kwargs": {},
    },
    "ml-feature-engineering": {
        "task": "worker.tasks.ml_feature_engineering",
        "schedule": crontab(hour=16, minute=0, day_of_week="1-5"),
        "kwargs": {},
    },
    "ml-train-model": {
        "task": "worker.tasks.ml_train_model",
        "schedule": crontab(hour=16, minute=30, day_of_week="1-5"),
        "kwargs": {"model_type": "xgboost"},
    },

    # ===== Daily Maintenance =====
    "corporate-actions": {
        "task": "worker.tasks.corporate_actions",
        "schedule": crontab(hour=6, minute=0, day_of_week="1-5"),
        "kwargs": {},
    },
    "data-cleanup": {
        "task": "worker.tasks.data_cleanup",
        "schedule": crontab(hour=0, minute=0),
        "kwargs": {},
    },

    # ===== Weekly =====
    "walk-forward-validation": {
        "task": "worker.tasks.ml_walk_forward",
        "schedule": crontab(hour=17, minute=0, day_of_week="6"),  # Saturday
        "kwargs": {"window_type": "expanding", "train_months": 3, "test_months": 1},
    },
}
```

**IST Schedule Timeline (Trading Day):**

```
06:00 ─── Corporate actions fetch
09:10 ─── Market pre-open warmup
09:15 ─── ═══════ MARKET OPEN ═══════
  ├── :00/:30 Broker token refresh (every 30 min)
  ├── Historical Writer running continuously (Kafka → TimescaleDB)
15:30 ─── ═══════ MARKET CLOSE ══════
15:35 ─── Daily P&L computation
15:45 ─── OHLCV 1-min aggregation
16:00 ─── ML feature engineering
16:30 ─── ML model training + validation
00:00 ─── Data cleanup (compress, purge)
```

---

## 12. Configuration

**File:** `services/worker/config.py`

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `CELERY_BROKER_URL` | str | `redis://redis:6379/0` | Celery broker (Redis DB 0) |
| `CELERY_RESULT_BACKEND` | str | `redis://redis:6379/0` | Celery result store |
| `CELERY_WORKER_CONCURRENCY` | int | `4` | Number of worker threads |
| `KAFKA_BOOTSTRAP_SERVERS` | str | `kafka:9092` | Kafka broker address |
| `KAFKA_CONSUMER_GROUP` | str | `historical-writer` | Consumer group for Historical Writer |
| `DATABASE_URL` | str | `postgresql://...` | TimescaleDB connection |
| `REDIS_ML_URL` | str | `redis://redis:6379/4` | Redis DB 4 for ML models |
| `HISTORICAL_WRITER_ENABLED` | bool | `true` | Toggle Historical Writer on/off |
| `HISTORICAL_WRITER_BATCH_SIZE` | int | `500` | Records per DB batch |
| `HISTORICAL_WRITER_FLUSH_INTERVAL_S` | float | `1.0` | Max wait before flush |
| `ML_TRAINING_ENABLED` | bool | `true` | Toggle ML pipeline on/off |
| `ML_DEFAULT_MODEL_TYPE` | str | `xgboost` | Default model for nightly training |
| `ML_TRAIN_LOOKBACK_DAYS` | int | `90` | Days of data for training |
| `ML_FEATURE_LOOKBACK_BARS` | int | `50` | Bars of lookback for indicators |
| `ML_WALK_FORWARD_TRAIN_MONTHS` | int | `3` | Walk-forward train window |
| `ML_WALK_FORWARD_TEST_MONTHS` | int | `1` | Walk-forward test window |
| `HEALTH_PORT` | int | `9100` | Health/metrics HTTP port |

---

## 13. Communication & Data Flow

### 13.1 Inbound Data

| Source | Protocol | Topic/Channel | Data |
|--------|----------|---------------|------|
| Pod 3 (Kafka) | Kafka consumer | `market-data.ticks` | Raw tick data for persistence |
| Pod 3 (Kafka) | Kafka consumer | `order.events` | Order lifecycle events for audit |
| Pod 3 (Kafka) | Kafka consumer | `strategy.events` | Strategy signals/risk events |
| Pod 2 (Redis) | Celery broker | DB 0 | Task messages from Beat scheduler |

### 13.2 Outbound Data

| Destination | Protocol | Target | Data |
|-------------|----------|--------|------|
| Pod 1 (TimescaleDB) | asyncpg | `market_data.*`, `analytics.*`, `ml_features.*` | Historical ticks, OHLCV, features |
| Pod 2 (Redis DB 4) | aioredis | `ml:model:*` | Trained model binaries |
| Pod 2 (Redis DB 4) | pub/sub | `ml:model:updated` | Model update notifications to Pod 6 |
| Pod 3 (Kafka) | Producer | `strategy.events` | Corporate action notifications |

### 13.3 Data Flow Diagram

```
                        Pod 3: Kafka
                   ┌────────┼────────────┐
                   │        │            │
            market-data  order.events  strategy.events
            .ticks       (from OMS)    (from Engine)
                   │        │            │
                   └────────┼────────────┘
                            │
                            ▼
              ┌──── Historical Writer ────┐
              │  Batch 500 / 1sec flush   │
              │  asyncpg COPY             │
              └──────────┬────────────────┘
                         │
              ┌──────────┼──────────────────┐
              │          │                  │
              ▼          ▼                  ▼
    Pod 1: TimescaleDB                     │
    ├─ market_data.historical_ticks        │
    ├─ market_data.ohlcv_1m    ◄───────────┤ (OHLCV Aggregator task)
    ├─ analytics.strategy_performance      │
    ├─ ml_features.feature_vectors ◄───────┤ (ML Feature Engineering task)
    ├─ corporate_actions       ◄───────────┤ (Corp Actions Fetcher task)
    └─ audit_log                           │
                                           │
              ┌──── ML Trainer ────────────┘
              │  Read features → Train → Validate
              └──────────┬─────────────────┐
                         │                 │
                         ▼                 ▼
              Pod 2: Redis DB 4     Pod 3: Kafka
              ml:model:{type}:v1    strategy.events
              ml:model:updated      (notifications)
                    │
                    ▼
              Pod 6: Engine
              (loads model)
```

---

## 14. Splittability (Design Principle P5)

Pod 7 co-locates three distinct workloads that can be split via environment variables:

| Component | Toggle | Split Trigger |
|-----------|--------|---------------|
| Historical Writer | `HISTORICAL_WRITER_ENABLED=false` | Kafka consumer lag >1,000 sustained |
| ML Training | `ML_TRAINING_ENABLED=false` | Training delays Celery task execution |
| Celery Workers | Always on | Base Pod 7 workload |

**Extraction Steps:**

1. **Extract Historical Writer → Pod 13:**
   - Set `HISTORICAL_WRITER_ENABLED=false` on Pod 7
   - Deploy new pod with same image, entrypoint: `python -m worker.historical_writer`
   - Consumer group `historical-writer` ensures Kafka rebalances automatically

2. **Extract ML Training → Pod 16:**
   - Set `ML_TRAINING_ENABLED=false` on Pod 7
   - Deploy new pod with same image, entrypoint: `celery -A worker.celery_app worker -Q ml`
   - Route ML tasks to dedicated `ml` queue: `app.conf.task_routes = {"worker.tasks.ml_*": {"queue": "ml"}}`

---

## 15. Health & Observability

### 15.1 Health Endpoints

| Endpoint | Port | Description |
|----------|------|-------------|
| `GET /health` | 9100 | Overall pod health |
| `GET /ready` | 9100 | Readiness (Kafka connected, DB connected) |
| `GET /metrics` | 9100 | Prometheus metrics |

### 15.2 Prometheus Metrics

| Metric | Type | Labels | Description |
|--------|------|--------|-------------|
| `worker_historical_writer_batch_size` | histogram | topic | Records per batch flush |
| `worker_historical_writer_flush_total` | counter | topic | Total flush operations |
| `worker_historical_writer_flush_duration_seconds` | histogram | topic | Time per flush |
| `worker_historical_writer_lag` | gauge | topic, partition | Kafka consumer lag |
| `worker_historical_writer_errors_total` | counter | error_type | Write errors |
| `worker_ohlcv_candles_written_total` | counter | -- | OHLCV candles aggregated |
| `worker_ml_features_computed_total` | counter | symbol | Feature vectors computed |
| `worker_ml_training_duration_seconds` | histogram | model_type | Model training time |
| `worker_ml_model_published_total` | counter | model_type | Models published to Redis |
| `worker_ml_directional_accuracy` | gauge | model_type | Latest model accuracy |
| `worker_ml_walk_forward_sharpe` | gauge | model_type | Walk-forward Sharpe ratio |
| `worker_corporate_actions_fetched_total` | counter | source | Corp actions fetched |
| `worker_celery_tasks_total` | counter | task_name, status | Celery task executions |
| `worker_celery_task_duration_seconds` | histogram | task_name | Task execution time |

### 15.3 Alert Rules

| Alert | Condition | Severity | Action |
|-------|-----------|----------|--------|
| `HistoricalWriterLagHigh` | `worker_historical_writer_lag > 1000` for 5 min | warning | Check DB write performance |
| `HistoricalWriterDown` | `up{job="worker-historical-writer"} == 0` for 2 min | critical | Restart pod, Kafka buffers data |
| `MLTrainingFailed` | `worker_ml_training_duration_seconds == 0` after schedule | warning | Check logs, manual retrain |
| `MLModelAccuracyLow` | `worker_ml_directional_accuracy < 0.50` | warning | Model degradation, investigate |
| `CeleryWorkerDown` | `up{job="worker-celery"} == 0` for 2 min | critical | Task execution halted |

---

## 16. Failure Modes & Recovery

| Failure | Impact | Recovery |
|---------|--------|----------|
| Pod 7 crash | Historical writes stop, tasks stop | K8s restarts pod. Kafka retains data (7-day retention). Consumer resumes from last committed offset. |
| TimescaleDB unreachable | Historical Writer retries, batch accumulates | 3 retries with exponential backoff. If all fail, skip batch and log error (Kafka retains data for replay). |
| Kafka unreachable | Historical Writer cannot consume | Consumer reconnect loop (built into aiokafka). Data safe in Kafka. |
| Redis DB 4 unreachable | Model publishing fails | Retry 3x. Model stays in previous version. Pod 6 continues with existing model. |
| ML training OOM | Model training killed | `worker_max_tasks_per_child=1000` prevents persistent leaks. Reduce training data or model complexity. |
| Celery Beat drift | Tasks fire at wrong times | NTP sync on host. Celery Beat uses UTC internally. Stateless -- restarts cleanly. |

**Key property:** Pod 7 failure has **zero impact on live trading**. Pod 4/5/6 continue operating normally. Only historical persistence and ML model updates are delayed.

---

## 17. File Layout

```
services/worker/
├── __init__.py
├── main.py                      # Entrypoint: start Celery + Historical Writer
├── config.py                    # WorkerConfig with all env vars
├── celery_app.py                # Celery app, config, task registration
├── celery_beat_schedule.py      # Beat schedule (crontab definitions)
├── historical_writer.py         # Kafka consumer → TimescaleDB batch COPY
├── ohlcv_aggregator.py          # Tick → 1-min OHLCV aggregation
├── corporate_actions.py         # Broker API → TimescaleDB corporate actions
├── health.py                    # Health/ready/metrics HTTP server (:9100)
├── metrics.py                   # Prometheus metric definitions
├── tasks/
│   ├── __init__.py
│   ├── daily_pnl.py             # End-of-day P&L computation
│   ├── data_cleanup.py          # Compress old data, purge expired cache
│   ├── market_preopen.py        # Pre-market warmup (caches, broker check)
│   └── broker_token_refresh.py  # Refresh OAuth tokens for all brokers
├── ml/
│   ├── __init__.py
│   ├── feature_engineering.py   # Offline feature computation (matches Pod 6)
│   ├── trainer.py               # Model training (XGBoost, LightGBM, LSTM)
│   ├── model_publisher.py       # Publish to Redis DB 4 + notify Pod 6
│   ├── walk_forward.py          # Walk-forward validation
│   └── models.py                # TrainedModel, ModelMetrics dataclasses
└── tests/
    ├── test_historical_writer.py
    ├── test_ohlcv_aggregator.py
    ├── test_ml_parity.py        # CRITICAL: feature parity with Pod 6
    ├── test_model_publisher.py
    └── test_walk_forward.py
```

**Total: 22 files** (13 source + 5 tests + 4 __init__.py)
