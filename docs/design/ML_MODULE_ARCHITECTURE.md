# ML Module -- Architecture & Design Document

> **Implementation Status (2026-02-16):** ML training pipeline **IMPLEMENTED** in Pod 7 (Worker). XGBoost classifier with forward-return labels, PSI drift detection, Redis DB 4 model publishing. Celery Beat schedule at 16:00 IST. 5 unit tests passing. Shared `chetak-features` package guarantees training-serving feature parity across Pod 6 and Pod 7.

> **Version 1.3** | Pod 7 Training + Pod 6 Inference | Updated: 2026-02-16

---

## Table of Contents

1. [Executive Summary & Implementation Status](#1-executive-summary--implementation-status)
2. [Document Control](#2-document-control)
3. [Architecture Overview](#3-architecture-overview)
4. [Module Structure](#4-module-structure)
5. [Data Flow: Training Pipeline](#5-data-flow-training-pipeline)
6. [Data Flow: Inference Pipeline](#6-data-flow-inference-pipeline)
7. [Component LLD -- Training (Pod 7)](#7-component-lld----training-pod-7)
8. [Component LLD -- Inference (Pod 6)](#8-component-lld----inference-pod-6)
9. [Feature Store Design](#9-feature-store-design)
10. [Database Schema Reference](#10-database-schema-reference)
11. [Configuration Reference](#11-configuration-reference)
12. [Observability & Metrics](#12-observability--metrics)
13. [Error Handling & Failure Modes](#13-error-handling--failure-modes)
14. [Concurrency & Threading Model](#14-concurrency--threading-model)
15. [Security Considerations](#15-security-considerations)
16. [Testing Strategy](#16-testing-strategy)
17. [Acceptance Criteria](#17-acceptance-criteria)
18. [Enhancement Roadmap](#18-enhancement-roadmap)

---

## 1. Executive Summary & Implementation Status

The ML module provides **Tier 1: ML Signals** -- trained XGBoost classifiers that score buy/sell/hold signals for rule-based strategies. Training runs offline in Pod 7 (Worker) as a scheduled Celery task. Trained models are published to Redis DB 4 for Pod 6 (Strategy Engine) to load at inference time.

### What's Built

| Component | Pod | Status | Location |
|-----------|-----|--------|----------|
| Offline feature engineering | 7 | **DONE** | `services/worker/src/ml/feature_engineering.py` |
| XGBoost training pipeline | 7 | **DONE** | `services/worker/src/ml/model_trainer.py` |
| Model publishing to Redis DB 4 | 7 | **DONE** | `services/worker/src/ml/model_publisher.py` |
| PSI drift detection | 7 | **DONE** | `services/worker/src/ml/validation.py` |
| Celery task wrapper | 7 | **DONE** | `services/worker/src/tasks/ml_tasks.py` |
| Shared feature computation | Pkg | **DONE** | `packages/chetak-features/` |
| Model serving (Redis loader) | 6 | **DONE** | `services/strategy-engine/src/ml/model_server.py` |
| Signal scoring (ensemble) | 6 | **DONE** | `services/strategy-engine/src/ml/signal_scorer.py` |
| ML Signal Strategy | 6 | **DONE** | `services/strategy-engine/src/strategies/ml_signal.py` |
| Online feature re-export | 6 | **DONE** | `services/strategy-engine/src/ml/feature_computer.py` |
| Unit tests (label generation + metadata) | 7 | **DONE** | `services/worker/tests/test_ml_tasks.py` |

### What's NOT Built (Vision Only)

| Component | Status | Design Reference |
|-----------|--------|------------------|
| Auto-feature expansion | DESIGN ONLY | `AI_ML_ARCHITECTURE.md` Section 5 |
| Reinforcement Learning | DESIGN ONLY | `AI_ML_ARCHITECTURE.md` Section 8 |
| Hyperparameter optimization (Optuna) | DESIGN ONLY | `AI_ML_ARCHITECTURE.md` Section 9 |
| Shadow/canary deployment | DESIGN ONLY | `AI_ML_ARCHITECTURE.md` Section 10 |
| AI Strategy Assistant | DESIGN ONLY | `AI_ML_ARCHITECTURE.md` Section 12 |
| Signal Marketplace | DESIGN ONLY | `AI_ML_ARCHITECTURE.md` Section 13 |

---

## 2. Document Control

| Version | Date | Changes |
|---------|------|---------|
| 1.3 | 2026-02-16 | Added Pod 6 component LLDs (ModelServer, SignalScorer, MLSignalStrategy), DB schemas, Prometheus metrics, error handling matrix, concurrency model, security considerations. |
| 1.2 | 2026-02-16 | Fixed model_server.py (3 critical inference bugs), feature-label alignment, vectorized labels, XGBoost regularization, assert→RuntimeError. |
| 1.1 | 2026-02-16 | Fixed SQL column names, added Beat schedule, Pod 6 feature parity, metadata TTL, asyncio.run(). |
| 1.0 | 2026-02-16 | Initial module architecture doc. Documents implemented ML pipeline in Pod 7. |

**Companion Documents:**
- [AI_ML_ARCHITECTURE.md](AI_ML_ARCHITECTURE.md) -- Full vision document (16 sections, 10 phases). This doc covers what's *actually built*.
- [WORKER_ARCHITECTURE.md](WORKER_ARCHITECTURE.md) -- Worker pod overview including ML tasks
- [STRATEGY_ENGINE_ARCHITECTURE.md](STRATEGY_ENGINE_ARCHITECTURE.md) -- Section 10: ML inference in Pod 6

---

## 3. Architecture Overview

The ML subsystem spans two pods with a shared package ensuring feature parity:

```
┌──────────────────────────────────────────────────────────────────────┐
│                      ML SUBSYSTEM (Implemented)                      │
│                                                                      │
│  ┌─────── POD 7: Worker (Training) ──────┐                          │
│  │                                        │                          │
│  │  Celery Beat (16:00 IST daily)        │                          │
│  │       │                                │                          │
│  │       ▼                                │                          │
│  │  ┌─────────────────────────────┐      │    ┌── POD 6: Engine ──┐ │
│  │  │ ModelTrainer.train()        │      │    │                    │ │
│  │  │  1. _fetch_candles()        │      │    │  FeatureComputer   │ │
│  │  │  2. OfflineFeatureEngineer  │      │    │  (chetak-features) │ │
│  │  │  3. _generate_labels()      │      │    │       │            │ │
│  │  │  4. XGBClassifier.fit()     │      │    │       ▼            │ │
│  │  │  5. ModelValidator          │      │    │  ModelServer        │ │
│  │  │  6. ModelPublisher          │──────┼───►│  (loads from       │ │
│  │  └─────────────────────────────┘      │    │   Redis DB 4)      │ │
│  │                                        │    │       │            │ │
│  └────────────────────────────────────────┘    │       ▼            │ │
│                                                │  predict() →      │ │
│  ┌─────── Shared ─────────────────────────┐    │  buy/sell/hold    │ │
│  │  packages/chetak-features/             │    └────────────────────┘ │
│  │  - FeatureComputer (parity guarantee)  │                          │
│  │  - FeatureRegistry (18 core features)  │                          │
│  │  - compute_psi() (drift detection)     │                          │
│  └────────────────────────────────────────┘                          │
│                                                                      │
│  ┌─────── Infrastructure ─────────────────┐                          │
│  │  TimescaleDB: market_data.ohlcv_1m     │  (candle source)        │
│  │  Redis DB 4: ml:model:* keys           │  (model store)          │
│  │  Kafka: queue routing for ml tasks     │  (task dispatch)        │
│  └────────────────────────────────────────┘                          │
└──────────────────────────────────────────────────────────────────────┘
```

### QCLAW Mapping

| QCLAW Layer | ML Component | Files |
|-------------|-------------|-------|
| **Q-Command** | Celery task entry point | `tasks/ml_tasks.py` |
| **Q-Logic** | Label generation, validation thresholds | `model_trainer._generate_labels()`, `validation.ModelValidator` |
| **Q-Adapter** | TimescaleDB reads, Redis writes | `model_trainer._fetch_candles()`, `model_publisher.ModelPublisher` |
| **Q-Worker** | Celery Beat scheduling, task routing | `celery_app.py` beat schedule, `queue: ml` |

---

## 4. Module Structure

```
services/worker/src/                         # ── Pod 7: Training Pipeline ──
├── ml/
│   ├── __init__.py               # Re-exports: ModelTrainer, ModelPublisher, ModelValidator, OfflineFeatureEngineer
│   ├── feature_engineering.py    # OfflineFeatureEngineer -- wraps chetak-features FeatureComputer (59 lines)
│   ├── model_trainer.py          # ModelTrainer -- full XGBoost pipeline (238 lines)
│   ├── model_publisher.py        # ModelPublisher -- Redis DB 4 serialization (76 lines)
│   └── validation.py             # ModelValidator -- accuracy gate + PSI drift (82 lines)
├── tasks/
│   └── ml_tasks.py               # Celery task: worker.train_model (45 lines)
├── config.py                     # WorkerConfig: database_url, redis_url, ml_model_prefix, ml_redis_db
└── metrics.py                    # ML_TRAINING_DURATION, ML_MODELS_PUBLISHED Prometheus metrics

services/strategy-engine/src/               # ── Pod 6: Inference Pipeline ──
├── ml/
│   ├── feature_computer.py       # Re-exports FeatureComputer from chetak-features (17 lines)
│   ├── model_server.py           # ModelServer -- loads models from Redis DB 4, predict_proba (173 lines)
│   └── signal_scorer.py          # SignalScorer -- ensemble scores → SignalType + confidence (69 lines)
├── strategies/
│   └── ml_signal.py              # MLSignalStrategy -- pure ML-based strategy (79 lines)
└── metrics.py                    # ML_INFERENCES, ML_INFERENCE_LATENCY, ML_MODEL_LOADED

packages/chetak-features/src/chetak_features/  # ── Shared Package ──
├── __init__.py
├── compute.py                    # FeatureComputer -- fixed-length numpy vectors (102 lines)
├── registry.py                   # FeatureRegistry, CORE_FEATURES (18 definitions), FeatureCategory enum (170 lines)
└── drift.py                      # compute_psi(), classify_psi(), check_all_features() (103 lines)

services/worker/tests/
└── test_ml_tasks.py              # 5 tests: label generation (4) + metadata structure (1)
```

**Total ML code**: ~838 lines across 8 source files (Pod 7: ~500, Pod 6: ~338) + 375 lines shared package + 59 lines tests.

---

## 5. Data Flow: Training Pipeline

### Sequence Diagram

```
┌──────────┐  ┌──────────────┐  ┌────────────────────┐  ┌──────────────┐  ┌──────────────┐  ┌────────────┐
│CeleryBeat│  │  ml_tasks.py │  │ ModelTrainer        │  │FeatureEng.   │  │ModelValidator│  │ModelPublish│
└────┬─────┘  └──────┬───────┘  └─────────┬──────────┘  └──────┬───────┘  └──────┬───────┘  └─────┬──────┘
     │               │                     │                    │                 │                 │
     │ 16:00 IST     │                     │                    │                 │                 │
     │──trigger──────>│                     │                    │                 │                 │
     │               │  train_model(sym)   │                    │                 │                 │
     │               │────────────────────>│                    │                 │                 │
     │               │                     │                    │                 │                 │
     │               │                     │ _fetch_candles()   │                 │                 │
     │               │                     │──── asyncpg ──────>│ TimescaleDB     │                 │
     │               │                     │<── OHLCV rows ────│                 │                 │
     │               │                     │                    │                 │                 │
     │               │                     │ compute_from_candles()              │                 │
     │               │                     │───────────────────>│                 │                 │
     │               │                     │<── np.ndarray(N,F)│                 │                 │
     │               │                     │                    │                 │                 │
     │               │                     │ _generate_labels() │                 │                 │
     │               │                     │ (forward returns)  │                 │                 │
     │               │                     │                    │                 │                 │
     │               │                     │ XGBClassifier.fit()│                 │                 │
     │               │                     │ (80/20 split)      │                 │                 │
     │               │                     │                    │                 │                 │
     │               │                     │ validate_model()   │                 │                 │
     │               │                     │───────────────────────────────────>│                 │
     │               │                     │ check_drift()      │                 │                 │
     │               │                     │───────────────────────────────────>│                 │
     │               │                     │<── {valid, accuracy, psi} ────────│                 │
     │               │                     │                    │                 │                 │
     │               │                     │ [if valid] publish_model()          │                 │
     │               │                     │──────────────────────────────────────────────────────>│
     │               │                     │                    │                 │      Redis DB 4 │
     │               │                     │<── redis_key ──────────────────────────────────────── │
     │               │                     │                    │                 │                 │
     │               │<── metadata dict ───│                    │                 │                 │
```

### Pipeline Steps (from `ModelTrainer.train()`)

| Step | Method | Description | Failure Mode |
|------|--------|-------------|-------------|
| 1 | `_fetch_candles(symbol, lookback_days)` | Read OHLCV from `market_data.ohlcv_1m` via asyncpg | Returns `[]` on error, status=`skipped` |
| 2 | Minimum data check | Require >= 100 candles | status=`skipped`, reason=`insufficient_data` |
| 3 | `OfflineFeatureEngineer.compute_from_candles()` | Convert candles to (N, F) feature matrix | status=`skipped`, reason=`feature_computation_failed` |
| 4 | `_generate_labels(closes)` | Forward-return labeling (5 bars, +/-0.2% thresholds) | N/A (pure numpy) |
| 5 | Temporal split | 80% train / 20% test, chronological | status=`skipped`, reason=`insufficient_samples` if <30 train or <10 test |
| 6 | `XGBClassifier.fit()` | 200 trees, depth 4, lr 0.05, multi:softmax (3 classes), L1/L2 regularization | status=`error` if xgboost not installed |
| 7 | `ModelValidator.validate_model()` | Accuracy gate (> 0.5 required) | status=`rejected` if accuracy <= 0.5 |
| 8 | `ModelValidator.check_drift()` | PSI per feature, threshold 0.2 | Informational (does not block publishing) |
| 9 | `ModelPublisher.publish_model()` | Serialize with pickle, store in Redis DB 4, 7-day TTL | status=`publish_failed` on Redis error |

---

## 6. Data Flow: Inference Pipeline

Pod 6 (Strategy Engine) loads published models for real-time inference:

```
┌───────────────────────────────────────────────────────────────────┐
│ POD 6: Strategy Engine -- Inference Path                         │
│                                                                   │
│  Market Tick                                                      │
│       │                                                           │
│       ▼                                                           │
│  IndicatorEngine (RSI, MACD, EMA, ATR, ...)                      │
│       │                                                           │
│       ▼                                                           │
│  FeatureComputer.compute(indicators, price)                      │
│  [chetak-features package -- SAME code as training]              │
│       │                                                           │
│       ▼ np.float32[11]                                           │
│  ModelServer.predict(feature_vector)                              │
│  [loads XGBoost from Redis DB 4 key: ml:model:xgboost_signal_*] │
│  [uses predict_proba() → score = P(buy) - P(sell) in [-1,1]]    │
│       │                                                           │
│       ▼                                                           │
│  SignalScorer.score({model: score}) → SignalType + confidence     │
│       │                                                           │
│       ▼                                                           │
│  Strategy decision logic (combined with rule signals)            │
└───────────────────────────────────────────────────────────────────┘
```

### Inference Sequence Diagram

```
┌────────────┐  ┌──────────────┐  ┌───────────────┐  ┌────────────┐  ┌────────────┐
│ Market Tick │  │IndicatorEng. │  │FeatureComputer│  │ ModelServer │  │SignalScorer │
└──────┬─────┘  └──────┬───────┘  └───────┬───────┘  └──────┬─────┘  └──────┬─────┘
       │               │                  │                  │               │
       │ NormalizedTick │                  │                  │               │
       │──────────────>│                  │                  │               │
       │               │ indicators dict  │                  │               │
       │               │ (RSI, MACD, ...) │                  │               │
       │               │─────────────────>│                  │               │
       │               │                  │ np.float32[11]   │               │
       │               │                  │─────────────────>│               │
       │               │                  │                  │ predict_proba │
       │               │                  │                  │ P(buy)-P(sell)│
       │               │                  │                  │── score ──────>│
       │               │                  │                  │               │
       │               │                  │                  │  (BUY, 0.71) │
       │<──────────────────────────── Signal ──────────────────────────────│
```

### Redis Key Lookup

```
# Strategy engine subscribes to model update notifications:
SUBSCRIBE ml:model:updated

# On notification "xgboost_signal_reliance:champion":
GET ml:model:xgboost_signal_reliance:champion  → pickle bytes → XGBClassifier
GET ml:model:xgboost_signal_reliance:meta       → orjson bytes → metadata dict
```

### Feature Parity Guarantee

Both training (Pod 7) and inference (Pod 6) use the **same** `FeatureComputer` class from `packages/chetak-features/`. This eliminates training-serving skew:

```python
# Pod 7 (training): services/worker/src/ml/feature_engineering.py
from chetak_features.compute import FeatureComputer
self._computer = FeatureComputer()

# Pod 6 (inference): services/strategy-engine/src/ml/feature_computer.py
from chetak_features.compute import FeatureComputer  # re-exported
```

---

## 7. Component LLD -- Training (Pod 7)

### 7.1 OfflineFeatureEngineer

**File**: `services/worker/src/ml/feature_engineering.py` (55 lines)

Thin wrapper around `FeatureComputer` for batch processing of historical candles.

```python
class OfflineFeatureEngineer:
    def __init__(self) -> None:
        self._computer = FeatureComputer()

    def compute_from_candles(
        self, candles: list[dict[str, Any]]
    ) -> tuple[np.ndarray | None, list[int]]:
        """Returns (feature_matrix, valid_indices).
        feature_matrix: (N, F) numpy array where N=valid candles, F=feature_count.
        valid_indices: candle indices that produced valid features (for alignment).
        """

    @property
    def feature_names(self) -> list[str]: ...

    @property
    def feature_count(self) -> int: ...
```

**Input**: List of OHLCV candle dicts with indicator values (`open`, `high`, `low`, `close`, `volume`, `ema_9`, `rsi_14`, etc.)

**Output**: Tuple of `(np.ndarray, list[int])` -- feature matrix of shape `(N, 11)` with 11 core technical features, plus a list of valid candle indices for aligning close prices with features.

**Dependencies**: `chetak_features.compute.FeatureComputer`, `chetak_features.registry.CORE_FEATURES`

---

### 7.2 ModelTrainer

**File**: `services/worker/src/ml/model_trainer.py` (238 lines)

The main training pipeline orchestrator. Contains both infrastructure access (Q-Adapter: `_fetch_candles`) and pure logic (Q-Logic: `_generate_labels`).

```python
class ModelTrainer:
    def __init__(
        self,
        database_url: str = "",
        redis_url: str = "redis://redis:6379/4",
    ) -> None: ...

    async def train(self, symbol: str, lookback_days: int = 90) -> dict[str, Any]:
        """Full training pipeline. Returns metadata dict."""

    async def _fetch_candles(self, symbol: str, lookback_days: int) -> list[dict[str, Any]]:
        """Read OHLCV from market_data.ohlcv_1m via asyncpg."""
```

#### Label Generation (Pure Q-Logic)

```python
def _generate_labels(closes: np.ndarray, forward_bars: int = 5) -> np.ndarray:
    """Vectorized numpy implementation.
    Labels: 0=hold, 1=buy, 2=sell
    Thresholds: +0.2% → buy, -0.2% → sell
    Last `forward_bars` rows → hold (no forward data)
    Zero prices → NaN → hold (safe handling)
    """
```

#### XGBoost Configuration

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| `n_estimators` | 200 | More trees with lower learning rate for better generalization |
| `max_depth` | 4 | Shallower trees reduce overfitting on small datasets |
| `learning_rate` | 0.05 | Lower rate paired with more estimators |
| `objective` | `multi:softmax` | 3-class classification (hold/buy/sell) |
| `num_class` | 3 | Hold (0), Buy (1), Sell (2) |
| `eval_metric` | `mlogloss` | Multi-class log loss |
| `reg_alpha` | 0.1 | L1 regularization |
| `reg_lambda` | 1.0 | L2 regularization |
| `min_child_weight` | 3 | Minimum child node weight (prevents overfitting) |
| `subsample` | 0.8 | Row subsampling per tree |
| `colsample_bytree` | 0.8 | Feature subsampling per tree |
| `use_label_encoder` | `False` | Suppress deprecation warning |
| `verbosity` | `0` | Silent training output |

#### Train/Test Split

- **Method**: Temporal (chronological), NOT random
- **Ratio**: 80% train / 20% test
- **Minimum samples**: 30 train, 10 test

#### TimescaleDB Query

```sql
SELECT
    ts AS timestamp,
    o AS open, h AS high, l AS low, c AS close, v AS volume
FROM market_data.ohlcv_1m
WHERE symbol = $1
  AND ts >= NOW() - ($2 || ' days')::INTERVAL
ORDER BY ts ASC
```

---

### 7.3 ModelPublisher

**File**: `services/worker/src/ml/model_publisher.py` (74 lines)

Serializes trained models and stores them in Redis DB 4 with TTL and pub/sub notification.

```python
class ModelPublisher:
    def __init__(self, redis_url: str = "redis://redis:6379/4") -> None: ...

    async def connect(self) -> None:
        """Connect to Redis DB 4 via redis.asyncio."""

    async def publish_model(
        self,
        model_type: str,       # e.g. "xgboost_signal_reliance"
        model: Any,            # picklable model object
        metadata: dict | None, # version, accuracy, etc.
        role: str = "champion", # "champion", "challenger", or "shadow"
        ttl_seconds: int = 604800,  # 7 days
    ) -> str:
        """Returns the Redis key used."""

    async def close(self) -> None: ...
```

#### Redis Key Layout (DB 4)

| Key Pattern | Value | Format | TTL |
|-------------|-------|--------|-----|
| `ml:model:{type}:{role}` | Serialized model | `pickle.dumps()` | 7 days |
| `ml:model:{type}:meta` | Model metadata | `orjson.dumps()` | 7 days |

**Pub/Sub Channel**: `ml:model:updated`
**Message Format**: `{model_type}:{role}` (e.g. `xgboost_signal_reliance:champion`)

#### Example Keys

```
ml:model:xgboost_signal_reliance:champion   → pickle(XGBClassifier)
ml:model:xgboost_signal_reliance:meta       → {"symbol":"RELIANCE","version":"RELIANCE-xgb-v1-20260216","accuracy":0.62,...}
ml:model:xgboost_signal_nifty:champion      → pickle(XGBClassifier)
ml:model:xgboost_signal_nifty:meta          → {...}
```

---

### 7.4 ModelValidator

**File**: `services/worker/src/ml/validation.py` (81 lines)

Two-stage validation: accuracy gating + feature distribution drift detection.

```python
class ModelValidator:
    def validate_model(
        self,
        model: Any,
        test_features: np.ndarray,
        test_labels: np.ndarray,
    ) -> dict:
        """
        Returns: {"valid": bool, "accuracy": float, "test_size": int, ...}
        Minimum accuracy threshold: 0.5 (50%)
        """

    def check_drift(
        self,
        reference: np.ndarray,  # training features
        current: np.ndarray,    # test features
        threshold: float = 0.2, # PSI threshold
    ) -> dict:
        """
        Returns: {"drift_detected": bool, "drifted_features": list[int],
                  "psi_values": list[float], "max_psi": float}
        """
```

#### Validation Gate

| Check | Threshold | Action on Failure |
|-------|-----------|------------------|
| Model has `predict()` | Required | Reject with reason |
| Prediction succeeds | No exceptions | Reject with reason |
| Accuracy | > 0.5 (50%) | Reject, model not published |

#### PSI Drift Check

Uses `chetak_features.drift.compute_psi()` for Population Stability Index:

| PSI Score | Classification | Action |
|-----------|---------------|--------|
| < 0.10 | Normal | No action |
| 0.10 - 0.20 | Warning | Logged, informational |
| 0.20 - 0.25 | Moderate | Flagged in metadata |
| > 0.25 | Critical | Flagged in metadata |

**Note**: Drift detection is currently **informational only** -- it does not block model publishing. The `drift_detected` and `max_psi` fields are included in the metadata dict for monitoring.

---

### 7.5 Celery Tasks

**File**: `services/worker/src/tasks/ml_tasks.py` (45 lines)

```python
@app.task(name="worker.train_model", bind=True, max_retries=2, default_retry_delay=300)
def train_model(self, symbol: str, lookback_days: int = 90) -> dict:
    """Train an ML model for the given symbol.

    Retry: up to 2 retries with 5-minute delay between attempts.
    Queue: "ml" (dedicated queue for ML tasks)
    """
```

#### Celery Beat Schedule

Configured in `services/worker/src/celery_app.py`:

| Setting | Value |
|---------|-------|
| Task name | `worker.train_model` |
| Queue | `ml` |
| Schedule | 16:00 IST daily (after market close + 30min buffer) |
| Default kwargs | `symbol="NIFTY", lookback_days=90` |
| Retry policy | 2 retries, 300s delay |

#### Task Routing

```python
# celery_app.py task_routes
"worker.train_model": {"queue": "ml"}
```

---

## 8. Component LLD -- Inference (Pod 6)

### 8.1 ModelServer

**File**: `services/strategy-engine/src/ml/model_server.py` (173 lines)

Loads trained models from Redis DB 4 and serves real-time predictions. Models are deserialized via `pickle.loads()` to match the `pickle.dumps()` serialization used by `ModelPublisher` in Pod 7.

```python
class ModelServer:
    def __init__(
        self,
        redis_url: str = "redis://redis:6379/4",
        model_types: tuple[str, ...] = ("xgboost_signal_nifty",),
    ) -> None: ...

    async def connect(self) -> None:
        """Connect to Redis DB 4 via redis.asyncio (decode_responses=False)."""

    async def load_models(self) -> None:
        """Load all configured model types from Redis.
        Reads: ml:model:{type}:champion (pickle bytes)
        Reads: ml:model:{type}:meta (orjson metadata for version)
        Raises RuntimeError if Redis connection fails.
        """

    def predict(self, features: np.ndarray) -> dict[str, float]:
        """Run inference on ALL loaded models. Returns {model_type: score}.
        Scores are in [-1, 1]: positive=buy, negative=sell, ~0=hold.
        Each prediction is timed via ML_INFERENCE_LATENCY histogram.
        """

    async def close(self) -> None: ...

    @property
    def has_models(self) -> bool: ...
```

#### Deserialization Protocol

All models are deserialized uniformly via `pickle.loads()`. This matches `ModelPublisher.publish_model()` which uses `pickle.dumps()`.

```python
@staticmethod
def _deserialize(data: bytes) -> object | None:
    return pickle.loads(data)  # noqa: S301
```

#### Score Computation Algorithm

The inference path produces scores in `[-1, 1]` using class probabilities:

```python
@staticmethod
def _run_inference(model: object, features: np.ndarray) -> float:
    reshaped = features.reshape(1, -1)  # (1, n_features)

    # Primary: use predict_proba() for confidence-weighted scores
    if hasattr(model, "predict_proba"):
        probas = model.predict_proba(reshaped)  # shape: (1, 3)
        # Classes: [0=hold, 1=buy, 2=sell]
        p_buy  = float(probas[0, 1])
        p_sell = float(probas[0, 2])
        return p_buy - p_sell  # [-1, 1]

    # Fallback: discrete class label mapping
    raw = model.predict(reshaped)
    label = int(raw[0])
    return {0: 0.0, 1: 1.0, 2: -1.0}.get(label, 0.0)
```

**Score Semantics**:

| Score Range | Interpretation | Example |
|-------------|---------------|---------|
| `+0.8` to `+1.0` | Strong buy | P(buy)=90%, P(sell)=10% |
| `+0.3` to `+0.8` | Moderate buy | P(buy)=60%, P(sell)=30% |
| `-0.3` to `+0.3` | Hold / uncertain | P(buy) ≈ P(sell) |
| `-0.8` to `-0.3` | Moderate sell | P(sell)=60%, P(buy)=30% |
| `-1.0` to `-0.8` | Strong sell | P(sell)=90%, P(buy)=10% |

#### Model Type Configuration

Default model types are configurable via constructor:

```python
# Default: single NIFTY model (matches Beat schedule)
_DEFAULT_MODEL_TYPES = ("xgboost_signal_nifty",)

# Multi-symbol configuration example:
server = ModelServer(model_types=(
    "xgboost_signal_nifty",
    "xgboost_signal_reliance",
    "xgboost_signal_banknifty",
))
```

#### Prometheus Metrics Emitted

| Metric | Type | When |
|--------|------|------|
| `engine_ml_inferences_total` | Counter | Each successful prediction |
| `engine_ml_inference_seconds` | Histogram | Every predict() call (success or failure) |
| `engine_ml_model_loaded` | Gauge | On model load (1=success, 0=failure) |

---

### 8.2 SignalScorer

**File**: `services/strategy-engine/src/ml/signal_scorer.py` (69 lines)

Converts raw model scores `[-1, 1]` into a discrete `SignalType` (BUY/SELL/HOLD) with a confidence level `[0, 1]`. Supports multi-model ensembling via simple averaging.

```python
class SignalScorer:
    def __init__(
        self,
        confidence_threshold: float = 0.6,  # Minimum confidence to emit signal
        buy_threshold: float = 0.3,          # Score above this → BUY candidate
        sell_threshold: float = -0.3,        # Score below this → SELL candidate
    ) -> None: ...

    def score(
        self, model_scores: dict[str, float]
    ) -> tuple[SignalType, float]:
        """Ensemble model scores into (signal_type, confidence)."""
```

#### Scoring Algorithm (Step-by-Step)

```
1. If model_scores is empty → (HOLD, 0.0)
2. avg_score = mean(all model scores)
3. If avg_score > buy_threshold (0.3):
     signal_type = BUY
     confidence = (avg_score - 0.3) / (1.0 - 0.3)  # normalize to [0, 1]
4. Elif avg_score < sell_threshold (-0.3):
     signal_type = SELL
     confidence = (-0.3 - avg_score) / (1.0 + (-0.3))  # normalize to [0, 1]
5. Else:
     return (HOLD, abs(avg_score))
6. If confidence < confidence_threshold (0.6):
     return (HOLD, confidence)  # Not confident enough
7. Return (signal_type, confidence)
```

#### Threshold Configuration

| Parameter | Default | Description | Effect |
|-----------|---------|-------------|--------|
| `buy_threshold` | `0.3` | Minimum avg score for BUY | Higher = fewer buy signals |
| `sell_threshold` | `-0.3` | Maximum avg score for SELL | Lower = fewer sell signals |
| `confidence_threshold` | `0.6` | Minimum confidence to emit | Higher = only high-conviction trades |

#### Example Score Paths

| Input Score(s) | avg_score | Signal | Confidence | Result |
|---------------|-----------|--------|------------|--------|
| `{"xgb": 0.8}` | 0.80 | BUY | 0.714 | BUY (0.714 > 0.6) |
| `{"xgb": 0.4}` | 0.40 | BUY | 0.143 | HOLD (0.143 < 0.6) |
| `{"xgb": -0.7}` | -0.70 | SELL | 0.571 | HOLD (0.571 < 0.6) |
| `{"xgb": -0.9}` | -0.90 | SELL | 0.857 | SELL (0.857 > 0.6) |
| `{"xgb": 0.1}` | 0.10 | HOLD | 0.100 | HOLD (in dead zone) |
| `{"xgb": 0.8, "lgb": 0.6}` | 0.70 | BUY | 0.571 | HOLD (ensemble reduces confidence) |

---

### 8.3 MLSignalStrategy

**File**: `services/strategy-engine/src/strategies/ml_signal.py` (79 lines)

Pure ML-based strategy -- the model output is the **sole** decision driver (no rule-based conditions).

```python
class MLSignalStrategy(BaseStrategy):
    name = "ml_signal"
    version = "1.0.0"

    def __init__(self, model_server: ModelServer) -> None:
        """Dependency-injected with a shared ModelServer instance."""

    def on_start(self, config: StrategyConfig) -> None:
        """Called when strategy is deployed. Reads confidence_threshold from config.params."""

    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        """Process each market tick through the ML inference pipeline."""

    def on_stop(self) -> None:
        """Cleanup (currently no-op)."""
```

#### on_tick Pipeline (Per-Tick Execution)

```
tick: NormalizedTick
  │
  ├─ 1. Guard: model_server.has_models? → No → return None
  │
  ├─ 2. IndicatorEngine.on_tick(tick) → dict[str, float]
  │     Computes: RSI, MACD, EMA(9/21), SMA(20/50), BB, ATR, volume
  │     → None if warmup not complete → return None
  │
  ├─ 3. FeatureComputer.compute(indicators, tick.price) → np.float32[11]
  │     Bounds-clips all features, returns None if price ≤ 0
  │     → None → return None
  │
  ├─ 4. ModelServer.predict(features) → dict[str, float]
  │     predict_proba() → P(buy) - P(sell) score in [-1, 1]
  │     → empty dict → return None
  │
  ├─ 5. SignalScorer.score(model_scores) → (SignalType, float)
  │     Ensemble average → threshold check → confidence gate
  │     → HOLD → return None
  │
  └─ 6. Emit Signal(strategy_id, symbol, signal_type, price, confidence,
                     metadata={"model_scores": {...}})
```

#### Input/Output Data Types

```python
# Input: NormalizedTick (from chetak_models)
@dataclass(slots=True, frozen=True)
class NormalizedTick:
    symbol: str        # e.g. "NSE:RELIANCE-EQ"
    timestamp: int     # exchange epoch-ms
    price: float       # last traded price (LTP)
    volume: int        # cumulative traded volume
    bid: float = 0.0
    ask: float = 0.0

# Output: Signal (from chetak_strategies)
class Signal:
    strategy_id: str            # e.g. "ml_signal_1"
    symbol: str                 # e.g. "NSE:RELIANCE-EQ"
    signal_type: SignalType     # BUY | SELL | HOLD
    price: float                # LTP at signal time
    confidence: float           # [0, 1]
    timestamp: float            # epoch seconds
    metadata: dict[str, Any]    # {"model_scores": {"xgboost_signal_nifty": 0.72}}

# SignalType enum (from chetak_models)
class SignalType(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
```

#### Strategy Configuration via StrategyConfig

```python
@dataclass
class StrategyConfig:
    strategy_id: str              # "ml_signal_1"
    name: str                     # "ML Signal NIFTY"
    strategy_type: str            # "ml_signal"
    symbols: list[str]            # ["NSE:NIFTY50-INDEX"]
    params: dict[str, Any]        # {"confidence_threshold": 0.6}
    risk_budget: float = 50_000.0
    max_position_size: int = 100
    enabled: bool = True
```

---

### 8.4 Inference Pipeline -- Latency Budget

Per-tick latency breakdown for the complete ML inference path:

| Stage | Component | Target (p95) | Notes |
|-------|-----------|-------------|-------|
| 1 | `IndicatorEngine.on_tick()` | < 0.2ms | In-memory rolling window |
| 2 | `FeatureComputer.compute()` | < 0.1ms | Dict lookup + numpy clip |
| 3 | `model.predict_proba()` | < 2.0ms | XGBoost single-row prediction |
| 4 | `SignalScorer.score()` | < 0.01ms | Pure arithmetic |
| **Total** | **on_tick()** | **< 5ms** | **p99 budget** |

**Note**: `ModelServer.load_models()` is a startup/reload cost (not per-tick). Expected < 100ms for deserialization of a pickled XGBClassifier (~50KB typical model size).

---

## 9. Feature Store Design

### Offline Store (Training)

| Component | Technology | Details |
|-----------|-----------|---------|
| Raw data | TimescaleDB `market_data.ohlcv_1m` | OHLCV candles per symbol, hypertable with time_bucket |
| Feature computation | `chetak-features` package | `OfflineFeatureEngineer.compute_from_candles()` |
| Feature vector | In-memory numpy array | Shape `(N, 11)` for N candles, 11 technical features |

### Online Store (Inference)

| Component | Technology | Details |
|-----------|-----------|---------|
| Model binary | Redis DB 4 | `ml:model:{type}:champion` key, pickle format, 7-day TTL |
| Model metadata | Redis DB 4 | `ml:model:{type}:meta` key, orjson format |
| Feature computation | `chetak-features` package | `FeatureComputer.compute(indicators, price)` per tick |
| Update notification | Redis Pub/Sub | Channel `ml:model:updated` |

### 18 Core Features (from `chetak_features.registry`)

| Index | Name | Category | Formula | Bounds |
|-------|------|----------|---------|--------|
| 0 | `rsi_14` | Technical | RSI(close, 14) | [0, 100] |
| 1 | `macd` | Technical | MACD line | unbounded |
| 2 | `macd_signal` | Technical | Signal line | unbounded |
| 3 | `macd_histogram` | Technical | MACD - Signal | unbounded |
| 4 | `ema_9_ratio` | Technical | EMA(9)/price | [0.9, 1.1] |
| 5 | `ema_21_ratio` | Technical | EMA(21)/price | [0.9, 1.1] |
| 6 | `sma_20_ratio` | Technical | SMA(20)/price | [0.85, 1.15] |
| 7 | `sma_50_ratio` | Technical | SMA(50)/price | [0.80, 1.20] |
| 8 | `bb_position` | Technical | (price-BB_low)/(BB_up-BB_low) | [0, 1] |
| 9 | `atr_14_pct` | Technical | ATR(14)/price*100 | [0, 10] |
| 10 | `volume_ratio` | Technical | volume/MA(20) | [0, inf) |
| 11 | `doji_score` | Pattern* | body/range<0.1 | [0, 1] |
| 12 | `engulfing_score` | Pattern* | engulfing candle | [-1, 1] |
| 13 | `support_distance` | Pattern* | (price-support)/ATR | nullable |
| 14 | `resistance_distance` | Pattern* | (resist-price)/ATR | nullable |
| 15 | `bid_ask_imbalance` | OrderFlow* | (bid-ask)/(bid+ask) | [-1, 1] |
| 16 | `trade_flow_ratio` | OrderFlow* | buy_vol/total_vol | [0, 1] |
| 17 | `spread_pct` | OrderFlow* | (ask-bid)/mid*100 | [0, inf) |

*Pattern and OrderFlow features are optional; disabled by default. Default feature vector length = 11.

### FeatureDefinition Data Type

Each feature in the registry is a frozen dataclass:

```python
@dataclass(slots=True, frozen=True)
class FeatureDefinition:
    name: str                              # e.g. "rsi_14"
    index: int                             # Position in feature vector (0-17)
    category: FeatureCategory              # TECHNICAL | PATTERN | ORDER_FLOW
    formula: str                           # Human-readable formula
    compute_fn: str                        # Reference to computation function name
    params: dict[str, int | float]         # e.g. {"period": 14}
    min_value: float | None = None         # Clipping lower bound
    max_value: float | None = None         # Clipping upper bound
    nullable: bool = False                 # True if feature can be NaN
    description: str = ""

class FeatureCategory(str, Enum):
    TECHNICAL = "technical"       # Always computed (11 features)
    PATTERN = "pattern"           # Optional (4 features, index 11-14)
    ORDER_FLOW = "order_flow"     # Optional (3 features, index 15-17)
    EXPANDED = "expanded"         # Future: auto-expanded multi-timeframe
    CUSTOM = "custom"             # Future: user-defined via AI assistant
```

### FeatureComputer Algorithm

```python
def compute(self, indicators: dict[str, float], price: float) -> np.float32[11] | None:
    if price <= 0 or not indicators:
        return None
    vec = np.full(self._size, np.nan, dtype=np.float32)   # Initialize with NaN
    slot = 0
    for feat in self._active_features:                     # 11 core features
        value = indicators.get(feat.name, nan)             # Lookup by name
        if feat.min_value is not None and not isnan(value):
            value = max(value, feat.min_value)             # Clip to bounds
        if feat.max_value is not None and not isnan(value):
            value = min(value, feat.max_value)
        vec[slot] = value
        slot += 1
    return vec                                             # np.float32[11]
```

**Batch API** (for offline training): `compute_batch(indicator_rows, prices) → np.float32[N, 11]`

### PSI Drift Detection Algorithm

```python
def compute_psi(reference: np.ndarray, current: np.ndarray, n_bins: int = 10) -> float:
    """Population Stability Index.
    1. Compute quantile breakpoints from reference distribution
    2. Bin both distributions into n_bins
    3. Normalize to proportions (clip to 1e-6 to avoid log(0))
    4. PSI = Σ (cur_pct - ref_pct) * ln(cur_pct / ref_pct)
    Returns 0.0 if either array has fewer than n_bins samples.
    """
```

| PSI Score | Classification | Threshold Constant |
|-----------|---------------|-------------------|
| < 0.10 | `"normal"` | `PSI_NORMAL = 0.10` |
| 0.10 - 0.20 | `"warning"` | `PSI_WARNING = 0.20` |
| 0.20 - 0.25 | `"moderate"` | `PSI_MODERATE = 0.25` |
| > 0.25 | `"critical"` | (above PSI_MODERATE) |

### Parity Guarantee

Training-serving feature parity is enforced architecturally:

1. **Single source**: Both pods import `FeatureComputer` from `packages/chetak-features/`
2. **Deterministic**: `FeatureComputer.compute()` produces `np.float32` arrays with bounded, clipped values
3. **Versioned**: Feature registry (`CORE_FEATURES`) is a frozen tuple -- changes require package update across all pods
4. **Tested**: `packages/chetak-features/tests/test_parity.py` verifies output consistency

---

## 10. Database Schema Reference

### 10.1 TimescaleDB: `market_data.ohlcv_1m`

Source table for training data. Pod 7 reads via asyncpg.

```sql
CREATE TABLE IF NOT EXISTS market_data.ohlcv_1m (
    ts     TIMESTAMPTZ NOT NULL,       -- candle timestamp
    symbol VARCHAR(50) NOT NULL,        -- e.g. "NIFTY", "RELIANCE"
    o      DOUBLE PRECISION NOT NULL,   -- open price
    h      DOUBLE PRECISION NOT NULL,   -- high price
    l      DOUBLE PRECISION NOT NULL,   -- low price
    c      DOUBLE PRECISION NOT NULL,   -- close price
    v      BIGINT DEFAULT 0             -- volume
);

-- Hypertable: 1-day chunks
SELECT create_hypertable('market_data.ohlcv_1m', 'ts',
    chunk_time_interval => INTERVAL '1 day');

-- Indexes
CREATE INDEX idx_ohlcv_symbol_time ON market_data.ohlcv_1m (symbol, ts DESC);
CREATE UNIQUE INDEX idx_ohlcv_1m_ts_symbol ON market_data.ohlcv_1m (ts, symbol);

-- Compression: chunks older than 7 days
ALTER TABLE market_data.ohlcv_1m SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol',
    timescaledb.compress_orderby = 'ts DESC'
);
SELECT add_compression_policy('market_data.ohlcv_1m',
    compress_after => INTERVAL '7 days');
```

**Row Estimate**: ~390 candles/day/symbol (9:15-15:30 IST = 375 min). 90-day lookback = ~35,100 rows/symbol.

### 10.2 TimescaleDB: `ml_features.feature_vectors`

Persistent feature store for offline analysis and retraining audit trail.

```sql
CREATE SCHEMA IF NOT EXISTS ml_features;

CREATE TABLE IF NOT EXISTS ml_features.feature_vectors (
    ts            TIMESTAMPTZ NOT NULL,
    symbol        VARCHAR(50) NOT NULL,
    features      DOUBLE PRECISION[] NOT NULL, -- 18-element feature vector
    label         DOUBLE PRECISION,            -- forward return (training target)
    model_version VARCHAR(50)                  -- version tag that used this row
);

-- Hypertable: 7-day chunks
SELECT create_hypertable('ml_features.feature_vectors', 'ts',
    chunk_time_interval => INTERVAL '7 days');

CREATE INDEX idx_ml_features_symbol ON ml_features.feature_vectors(symbol);

-- Retention: 180 days
SELECT add_retention_policy('ml_features.feature_vectors',
    drop_after => INTERVAL '180 days');
```

**Note**: Currently unused by the training pipeline. `ModelTrainer` computes features in-memory and does not persist to this table. This schema is reserved for future walk-forward validation (Enhancement Phase D).

### 10.3 Redis DB 4: ML Model Store

In-memory model store for online inference.

| Key Pattern | Value Type | Size Estimate | TTL |
|-------------|-----------|---------------|-----|
| `ml:model:{type}:champion` | `bytes` (pickle) | 40-80 KB | 7 days |
| `ml:model:{type}:meta` | `bytes` (orjson) | 200-500 B | 7 days |

**Pub/Sub**:
- Channel: `ml:model:updated`
- Message: `{model_type}:{role}` (e.g. `xgboost_signal_nifty:champion`)

**Memory Footprint**: ~100 KB per model (pickle + metadata). With 5 symbols: ~500 KB total.

**Key Naming Convention**:
```
ml:model:<algorithm>_signal_<symbol_lower>:<role>
         ↑                    ↑                ↑
    "xgboost"            "nifty"        "champion"
```

---

## 11. Configuration Reference

### Environment Variables

From `docker-compose.yml` (worker service):

| Variable | Default | Description |
|----------|---------|-------------|
| `ML_TRAINING_ENABLED` | `"false"` (worker), `"true"` (celery-beat) | Enable ML training tasks |
| `WORKER_DATABASE_URL` | `postgresql://chetak:chetak@timescaledb:5432/trading_db` | TimescaleDB connection |
| `WORKER_REDIS_URL` | `redis://redis:6379` | Redis base URL |
| `WORKER_ML_REDIS_DB` | `4` | Redis DB for model storage |
| `WORKER_ML_MODEL_PREFIX` | `ml:model` | Redis key prefix |
| `WORKER_KAFKA_BOOTSTRAP` | `kafka:9092` | Kafka for task routing |
| `CELERY_BROKER_URL` | `redis://redis:6379/0` | Celery broker (Redis DB 0) |
| `CELERY_RESULT_BACKEND` | `redis://redis:6379/0` | Celery results (Redis DB 0) |

### WorkerConfig (Pydantic v2)

From `services/worker/src/config.py` (complete class):

```python
class WorkerConfig(ChetakBaseSettings):
    database_url: str = "postgresql://chetak:chetak@timescaledb:5432/trading_db"
    redis_url: str = "redis://redis:6379"
    kafka_bootstrap: str = "kafka:9092"
    kafka_group_id: str = "chetak-worker"
    kafka_tick_topic: str = "market-data.ticks"
    batch_size: int = 5000
    batch_timeout_seconds: float = 5.0
    ml_model_prefix: str = "ml:model"
    ml_redis_db: int = 4
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    metrics_port: int = 9100
    model_config = {"env_prefix": "WORKER_", "env_file": ".env", "extra": "ignore"}
```

Inherits from `ChetakBaseSettings` (via `chetak-config-common` package) which extends Pydantic `BaseSettings`. All fields are overridable via env vars with `WORKER_` prefix.

### Training Hyperparameters (Hardcoded)

| Parameter | Value | Location |
|-----------|-------|----------|
| `_LABEL_UP_THRESHOLD` | `0.002` (+0.2%) | `model_trainer.py:26` |
| `_LABEL_DOWN_THRESHOLD` | `-0.002` (-0.2%) | `model_trainer.py:27` |
| `_FORWARD_BARS` | `5` | `model_trainer.py:28` |
| Default `lookback_days` | `90` | `model_trainer.py:60` |
| Min candles required | `100` | `model_trainer.py:79` |
| Min features required | `50` | `model_trainer.py:90` |
| Train/test split | `0.8` / `0.2` | `model_trainer.py:101` |
| Min train samples | `30` | `model_trainer.py:105` |
| Min test samples | `10` | `model_trainer.py:105` |
| Accuracy threshold | `0.5` (50%) | `validation.py:42` |
| PSI drift threshold | `0.2` | `validation.py:57` |
| Model TTL | `604800` (7 days) | `model_publisher.py:38` |

---

## 12. Observability & Metrics

### Prometheus Metrics -- Pod 7 (Worker)

Defined in `services/worker/src/metrics.py`. Exposed on `:9100`.

| Metric Name | Type | Labels | Description |
|-------------|------|--------|-------------|
| `worker_ml_training_seconds` | Histogram | (none) | End-to-end model training duration |
| `worker_ml_models_published_total` | Counter | `model_type` | Models published to Redis (by type) |
| `worker_tasks_completed_total` | Counter | `task_name` | Celery tasks completed (includes `worker.train_model`) |
| `worker_tasks_failed_total` | Counter | `task_name` | Celery tasks failed (includes `worker.train_model`) |
| `worker_active_tasks` | Gauge | (none) | Currently running Celery tasks |

### Prometheus Metrics -- Pod 6 (Strategy Engine)

Defined in `services/strategy-engine/src/metrics.py`. Exposed on `:8002`.

| Metric Name | Type | Labels | Buckets | Description |
|-------------|------|--------|---------|-------------|
| `engine_ml_inferences_total` | Counter | (none) | N/A | Total ML predictions made |
| `engine_ml_inference_seconds` | Histogram | (none) | `50μs, 100μs, 500μs, 1ms, 5ms` | Per-prediction latency |
| `engine_ml_model_loaded` | Gauge | `model_name` | N/A | 1 if model loaded, 0 otherwise |
| `engine_signals_generated_total` | Counter | `strategy_id`, `signal_type` | N/A | Signals emitted (includes ML signals) |

### Logging Convention

All components use `logging.getLogger(__name__)`:

| Pod | Log Level | Event | Example Message |
|-----|-----------|-------|-----------------|
| 7 | `INFO` | Training started | `"Training model for NIFTY with 90 days lookback"` |
| 7 | `INFO` | Model published | `"Model NIFTY-xgb-v1-20260216 published successfully (accuracy=0.623)"` |
| 7 | `INFO` | Publisher connected | `"ModelPublisher connected to Redis DB 4"` |
| 7 | `WARNING` | Insufficient data | `"Insufficient data for RELIANCE: 42 candles"` |
| 7 | `WARNING` | Model rejected | `"Model NIFTY-xgb-v1-20260216 rejected: Accuracy 0.45 below threshold 0.5"` |
| 7 | `ERROR` | Missing dependency | `"xgboost not installed, cannot train model"` |
| 7 | `EXCEPTION` | Publish failure | `"Failed to publish model NIFTY-xgb-v1-20260216"` |
| 6 | `INFO` | Model loaded | `"Loaded model: xgboost_signal_nifty version=NIFTY-xgb-v1-20260216"` |
| 6 | `INFO` | No model found | `"No model found at key: ml:model:xgboost_signal_nifty:champion"` |
| 6 | `EXCEPTION` | Inference error | `"Inference error: xgboost_signal_nifty"` |
| 6 | `EXCEPTION` | Deserialize fail | `"Deserialise failed"` |

---

## 13. Error Handling & Failure Modes

### Training Pipeline Error Matrix

| Stage | Error | Detection | Recovery | Impact |
|-------|-------|-----------|----------|--------|
| DB Connect | `asyncpg.PostgresError` | Exception in `_fetch_candles()` | Propagates → Celery retry (2x, 300s) | Training skipped for this symbol |
| Insufficient Data | `len(candles) < 100` | Guard check in `train()` | Returns `status=skipped`, no retry | Silent skip, logged as WARNING |
| Feature Compute | `compute()` returns None | `len(feature_matrix) < 50` guard | Returns `status=skipped` | Skip training, no crash |
| XGBoost Import | `ImportError` | try/except in `train()` | Returns `status=error` | Container misconfigured |
| XGBoost Training | `xgb.core.XGBoostError` | Uncaught → Celery retry | Celery retries 2x | Possible data quality issue |
| Validation | Accuracy ≤ 0.5 | `ModelValidator.validate_model()` | Returns `status=rejected` | Model not published, logged |
| Redis Publish | `redis.RedisError` | try/except in publish block | Returns `status=publish_failed` | Model trained but not deployed |
| Redis Connection | `ConnectionError` | `ModelPublisher.connect()` | RuntimeError raised → Celery retry | Infrastructure issue |

### Inference Pipeline Error Matrix

| Stage | Error | Detection | Recovery | Impact |
|-------|-------|-----------|----------|--------|
| Redis Connect | `ConnectionError` | `ModelServer.connect()` | RuntimeError raised to caller | No models loaded, `has_models=False` |
| No Model in Redis | `GET` returns None | Guard in `load_models()` | Skips model, logs INFO | Strategy returns None for all ticks |
| Pickle Corrupt | `pickle.UnpicklingError` | try/except in `_deserialize()` | Returns None, model skipped | Logged, ML_MODEL_LOADED set to 0 |
| Inference Error | Any exception in predict | try/except in `predict()` | Skips model, logs EXCEPTION | Partial results (other models may work) |
| Empty Features | `features is None` | Guard in `on_tick()` | Returns None | Warmup period, no signal |
| HOLD Signal | `signal_type == HOLD` | Guard in `on_tick()` | Returns None | Normal operation |

### Celery Retry Policy

```python
@app.task(bind=True, max_retries=2, default_retry_delay=300)
def train_model(self, symbol, lookback_days=90):
    try:
        result = asyncio.run(_async_train_model(symbol, lookback_days))
        return result
    except Exception as exc:
        raise self.retry(exc=exc)  # Retry up to 2 times, 300s between
```

| Retry | Wait | Total Elapsed |
|-------|------|---------------|
| 1st attempt | immediate | 0s |
| 1st retry | 300s (5 min) | 5 min |
| 2nd retry | 300s (5 min) | 10 min |
| Final failure | → Dead Letter Queue | Task marked FAILURE |

---

## 14. Concurrency & Threading Model

### Pod 7 (Worker) -- Training

| Aspect | Implementation |
|--------|---------------|
| **Process model** | Celery worker (prefork pool, default 1 process for `ml` queue) |
| **Async model** | Celery task is sync; calls `asyncio.run()` to enter async context |
| **DB connections** | `asyncpg.create_pool(min_size=1, max_size=3)` per training invocation |
| **Redis connections** | `redis.asyncio.Redis` single connection per publish operation |
| **Concurrency limit** | `worker_prefetch_multiplier=1` (one task at a time per worker) |
| **Queue isolation** | Dedicated `ml` queue prevents ML tasks from blocking order/data tasks |
| **Task serialization** | JSON (`task_serializer="json"`) -- model result metadata is JSON-safe |
| **Beat schedule** | Single-threaded celery-beat process dispatches tasks on cron |

**Concurrency Hazard**: If two `train_model` tasks for the same symbol run concurrently (e.g. manual trigger during scheduled run), both will write to the same Redis key. The last writer wins. No distributed lock is currently implemented.

### Pod 6 (Strategy Engine) -- Inference

| Aspect | Implementation |
|--------|---------------|
| **Process model** | Single async Python process (uvicorn) |
| **Model loading** | `ModelServer.load_models()` called at startup, models cached in-memory |
| **Prediction** | `ModelServer.predict()` is synchronous (no await needed) |
| **Thread safety** | `_run_inference` is `@staticmethod`, no shared mutable state |
| **Memory** | Models held in `self._models: dict[str, object]` -- ~50-80 KB per XGBClassifier |
| **Model refresh** | Currently requires `load_models()` to be called again (no pub/sub listener yet) |

**Hot Path**: `on_tick()` → `predict()` is fully synchronous with no I/O. All data is in-memory. Redis I/O only occurs during `load_models()` at startup.

---

## 15. Security Considerations

### Pickle Deserialization Risk

**Severity**: Medium | **Affected**: `model_server.py:140`, `model_publisher.py:54`

Both publisher and server use Python `pickle` for model serialization. `pickle.loads()` can execute arbitrary code -- if an attacker gains write access to Redis DB 4, they could inject a malicious pickle payload.

**Current Mitigations**:
1. Redis is internal-only (Docker network `chetak-infra`, no port exposure)
2. Redis AUTH configured via `REDIS_PASSWORD` in production
3. DB 4 is dedicated to ML (no shared access with user-facing services)

**Future Mitigations** (Enhancement):
- Replace `pickle` with `joblib.dump()` + `joblib.load()` (safer, optimized for numpy)
- Export models to ONNX format (language-agnostic, no code execution)
- Add HMAC signature verification on model bytes

### Redis Key Access Control

| Redis DB | Purpose | Who Writes | Who Reads |
|----------|---------|------------|-----------|
| DB 4 | ML Models | Pod 7 (ModelPublisher) | Pod 6 (ModelServer) |

No other service should access DB 4. Access is controlled by URL configuration (`redis://redis:6379/4`).

### Data Sensitivity

| Data Type | Sensitivity | Storage | Protection |
|-----------|-------------|---------|------------|
| OHLCV candles | Low (public market data) | TimescaleDB | DB auth |
| Feature vectors | Low (derived from public data) | In-memory (not persisted) | N/A |
| Model weights | Medium (proprietary alpha) | Redis DB 4 | Redis AUTH, network isolation |
| Training metadata | Low | Redis DB 4 (orjson) + Celery result backend | Redis AUTH |

### Input Validation

| Component | Input | Validation |
|-----------|-------|------------|
| `FeatureComputer.compute()` | `price: float` | Returns None if `price <= 0` |
| `FeatureComputer.compute()` | `indicators: dict` | Returns None if empty dict |
| Feature bounds | Per-feature | Clipped to `[min_value, max_value]` from registry |
| `_generate_labels()` | `closes: np.ndarray` | Zero prices → NaN → hold label |
| `ModelPublisher.publish_model()` | Connection state | `RuntimeError` if not connected |
| `ModelServer.load_models()` | Connection state | `RuntimeError` if Redis fails |

---

## 16. Testing Strategy

### Existing Tests (5)

**File**: `services/worker/tests/test_ml_tasks.py`

| Test | Class | What It Validates |
|------|-------|------------------|
| `test_upward_trend_generates_buy_labels` | `TestLabelGeneration` | Rising prices produce buy (1) labels |
| `test_downward_trend_generates_sell_labels` | `TestLabelGeneration` | Falling prices produce sell (2) labels |
| `test_flat_market_generates_hold_labels` | `TestLabelGeneration` | Flat prices produce hold (0) labels |
| `test_last_bars_are_always_hold` | `TestLabelGeneration` | Last N bars always hold (no forward data) |
| `test_insufficient_data_returns_skipped` | `TestModelTrainerMetadata` | <100 candles returns status=skipped |

### Recommended Additional Tests

| Test | Layer | Priority |
|------|-------|----------|
| XGBoost training with synthetic data | Q-Logic | High |
| ModelValidator accuracy gate (boundary) | Q-Logic | High |
| PSI drift detection with known drift | Q-Logic | Medium |
| ModelPublisher Redis roundtrip | Q-Adapter (integration) | Medium |
| End-to-end training with mock DB | Integration | Low |
| Feature parity: offline vs online | Package | High (exists in `test_parity.py`) |

---

## 17. Acceptance Criteria

### Training Pipeline

| Criterion | Target | Measurement |
|-----------|--------|-------------|
| Training completes for 1 symbol | < 60s | Timer around `ModelTrainer.train()` |
| Minimum data requirement | 100 candles | `_fetch_candles()` return count |
| Accuracy gate | > 50% | `ModelValidator.validate_model()` |
| Model published to Redis | Within 5s of validation | `ModelPublisher.publish_model()` |
| Retry on failure | 2 retries, 300s delay | Celery `max_retries` |

### Inference Pipeline

| Criterion | Target | Measurement |
|-----------|--------|-------------|
| Feature computation latency | < 1ms per tick | `FeatureComputer.compute()` timing |
| Model load from Redis | < 100ms | `GET ml:model:*:champion` |
| Prediction latency | < 5ms | `model.predict()` timing |
| Model freshness | < 7 days | Redis TTL on model key |

### Data Quality

| Criterion | Target | Measurement |
|-----------|--------|-------------|
| Feature parity | Byte-identical | `test_parity.py` assertions |
| PSI drift alerting | PSI > 0.2 flagged | `check_drift()` threshold |
| Label balance | <70% single class | Monitored in metadata |

---

## 18. Enhancement Roadmap

The following enhancements are designed in `AI_ML_ARCHITECTURE.md` but not yet implemented. They are listed in recommended implementation order:

| Phase | Enhancement | Design Reference | Estimated Effort |
|-------|------------|------------------|-----------------|
| B+ | LightGBM model support | Section 7 | Low -- add `LGBMClassifier` option |
| C | Optuna hyperparameter optimization | Section 9 | Medium -- Optuna + Ray integration |
| D | Walk-forward validation (expanding window) | Section 7.4 | Medium -- scheduled retrain |
| E | Auto-feature expansion (multi-timeframe) | Section 5 | High -- `feature_engineering_expand_all()` |
| F | Shadow/canary model deployment | Section 10 | Medium -- dual-model inference |
| G | Full model registry with versioning | Section 6 | Medium -- TimescaleDB audit trail |
| H | Reinforcement learning environment | Section 8 | High -- FinRL/gym integration |
| I | AI Strategy Assistant | Section 12 | High -- LLM integration |
| J | Signal Marketplace | Section 13 | High -- multi-tenant |

For detailed designs of each enhancement, see [AI_ML_ARCHITECTURE.md](AI_ML_ARCHITECTURE.md).

---

## Appendix A: Return Metadata Schema

The `ModelTrainer.train()` method returns a metadata dict with the following schema:

```python
{
    "symbol": str,           # e.g. "RELIANCE"
    "version": str,          # e.g. "RELIANCE-xgb-v1-20260216"
    "status": str,           # "trained" | "published" | "rejected" | "skipped" | "error" | "publish_failed"
    "lookback_days": int,    # e.g. 90
    "train_samples": int,    # e.g. 5760
    "test_samples": int,     # e.g. 1440
    "feature_count": int,    # e.g. 11
    "accuracy": float,       # e.g. 0.623
    "valid": bool,           # True if accuracy > 0.5
    "drift_detected": bool,  # True if any feature PSI > 0.2
    "max_psi": float,        # e.g. 0.05
    "trained_at": str,       # ISO 8601 UTC timestamp
    "redis_key": str,        # Only if published: "ml:model:xgboost_signal_reliance:champion"
    "candle_count": int,     # Only if skipped (insufficient_data): number of candles found
    "reason": str,           # Only if skipped: "insufficient_data" | "feature_computation_failed" | "insufficient_samples"
    "reject_reason": str,    # Only if rejected: "Accuracy 0.45 below threshold 0.5"
}
```

---

## Appendix B: Dependency Graph

### Pod 7 (Training)

```
services/worker/src/ml/model_trainer.py
  ├── asyncpg (method-level import)     (Q-Adapter: DB access)
  ├── numpy                             (Q-Logic: numeric computation)
  ├── xgboost (lazy import)             (Q-Logic: ML model)
  ├── .feature_engineering              (OfflineFeatureEngineer)
  │   └── chetak_features.compute       (FeatureComputer)
  │       └── chetak_features.registry  (CORE_FEATURES)
  ├── .model_publisher                  (ModelPublisher)
  │   ├── redis.asyncio                 (Q-Adapter: Redis)
  │   ├── pickle                        (serialization)
  │   └── orjson                        (metadata serialization)
  └── .validation                       (ModelValidator)
      └── chetak_features.drift         (compute_psi)

services/worker/src/tasks/ml_tasks.py
  ├── celery                            (Q-Worker: task framework)
  └── .ml.model_trainer                 (lazy import)
```

### Pod 6 (Inference)

```
services/strategy-engine/src/strategies/ml_signal.py
  ├── ..ml.feature_computer             (re-export from chetak-features)
  │   └── chetak_features.compute       (FeatureComputer)
  ├── ..ml.model_server                 (ModelServer)
  │   ├── redis.asyncio                 (Q-Adapter: Redis)
  │   ├── pickle                        (deserialization)
  │   ├── orjson                        (metadata deserialization)
  │   ├── numpy                         (inference)
  │   └── ..metrics                     (ML_INFERENCES, ML_INFERENCE_LATENCY, ML_MODEL_LOADED)
  ├── ..ml.signal_scorer                (SignalScorer)
  │   └── ..models.SignalType           (BUY/SELL/HOLD enum)
  ├── ..signal_pipeline.indicator_engine (IndicatorEngine)
  └── .base                             (BaseStrategy)
```

### Cross-Pod Dependency via Redis DB 4

```
Pod 7 (Publisher)                    Redis DB 4                   Pod 6 (Consumer)
─────────────────                    ──────────                   ─────────────────
ModelPublisher                                                    ModelServer
  .publish_model() ──── SET ────► ml:model:*:champion ◄── GET ── .load_models()
  pickle.dumps()                  pickle bytes                    pickle.loads()
  orjson.dumps()   ──── SET ────► ml:model:*:meta     ◄── GET ── orjson.loads()
                   ── PUBLISH ──► ml:model:updated      (pub/sub, not yet consumed)
```

---

## Appendix C: Technical Debt

| Issue | Severity | Location | Description |
|-------|----------|----------|-------------|
| Pickle deserialization | **Medium** | `model_publisher.py:54` | `pickle.dumps()` is an arbitrary code execution vector if Redis is compromised. Consider `joblib` or ONNX export. |
| asyncpg pool per call | **Medium** | `model_trainer.py:205` | Pool created/destroyed per `_fetch_candles()` invocation. Consider a shared pool or injected connection. |
| Single-symbol Beat schedule | **Low** | `celery_app.py:133` | Beat schedule hardcoded to `symbol="NIFTY"`. Multi-symbol training requires manual task dispatch or dynamic Beat entries. |
| `FeatureEngineer` alias | **Low** | `model_trainer.py:237` | Backward-compat alias `FeatureEngineer = OfflineFeatureEngineer` -- remove when no longer needed |
