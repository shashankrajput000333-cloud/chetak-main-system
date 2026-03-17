# ADR-013: CPU-Only ML Pipeline (No GPU Requirement)

## Status

Accepted

## Date

2026-03-17

## Context

The platform runs on a single VPS (160.250.205.59) without GPU hardware. The ML pipeline includes:

- **Tree-based models**: XGBoost, LightGBM, CatBoost, Linear (via `ModelTrainerRegistry`)
- **Deep learning**: FinBERT sentiment analysis (via `transformers` library)
- **Feature engineering**: 42 pandas-ta features + 14 tsfresh temporal features
- **Training**: PurgedTimeSeriesCV + BayesianHyperOptimizer (Optuna)
- **Inference**: ModelServer hot-reloads from Redis DB 4

The ML pipeline operates on ~200 symbols × 5-minute candles. Daily training window is post-market (16:00-17:30 IST).

## Decision

Design all ML components for CPU-only execution:

1. **Tree-based models only** for production prediction — XGBoost/LightGBM/CatBoost train in <5 minutes on CPU for the current dataset size
2. **FinBERT inference only** for deep learning — no deep learning training. Sentiment scoring uses pre-trained model with lazy loading (`__getattr__` pattern)
3. **No GPU dependencies** in any `requirements.txt` — `torch` (CPU-only) pulled by `transformers` as needed
4. **Lazy imports** for all optional ML dependencies (`scipy`, `tsfresh`, `xgboost`, `lightgbm`, `catboost`, `transformers`, `newspaper4k`)

## Consequences

### Positive

- Zero GPU infrastructure cost
- Simpler deployment (no CUDA drivers, no nvidia-docker)
- Tree-based models are well-suited for tabular financial data (often outperform deep learning)
- Training fits within post-market window (~5 min for full retrain)
- FinBERT inference runs in ~2s per article batch on CPU

### Negative

- Cannot train deep learning models (transformers, LSTMs) — only inference
- Feature computation is single-threaded per symbol (pandas-ta limitation)
- Large dataset scaling limited by CPU cores (not parallelizable via GPU)

### Neutral

- Walk-forward validation and Bayesian optimization add training time but improve model quality
- HMM regime detection (4-state GaussianHMM via hmmlearn) trains in <1s on CPU
- Model serialization to Redis keeps models <10MB (tree-based are compact)

## Alternatives Considered

### Alternative 1: Cloud GPU for training

Use cloud GPU instances (AWS p3/g4) for nightly training.

**Why rejected**: Adds operational complexity (cloud credentials, scheduling, data transfer) and cost. Current dataset size doesn't justify GPU. Can revisit when symbol count > 500 or feature count > 200.

### Alternative 2: ONNX Runtime for inference

Convert models to ONNX format for optimized CPU inference.

**Why rejected**: Premature optimization. Current inference latency (~1ms for tree models) is well within the 5ms tick-to-signal budget. ONNX adds conversion complexity.

## Implementation Notes

- `libgomp1` required in guru Docker image for LightGBM/XGBoost threading
- Lazy imports via `__getattr__` in `__init__.py` files prevent import-time crashes when optional deps missing
- Worker has 17 tests that skip without ML libs (expected behavior)
- FinBERT model downloaded on first inference (~500MB) — consider pre-downloading in Docker build

## Related

- `services/worker/src/ml/training_pipeline.py`: Training orchestration
- `services/strategy-engine/src/ml/model_server.py`: Model loading + inference
- `services/worker/src/ml/model_trainer.py`: ModelTrainerRegistry (4 models)
- `packages/chetak-features/`: Feature computation library
