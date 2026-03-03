# chetak-features — Claude Code Context

> Auto-loaded when working in `packages/chetak-features/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
cd packages/chetak-features && pytest tests/ -v   # 12 tests expected
ruff check src/ tests/
```

## Purpose

Unified ML feature registry and computation engine. Shared between Pod 6 (brain, online inference) and Pod 7 (guru, offline training). **CRITICAL**: Online and offline must produce byte-identical feature vectors.

## Module Map

| Module | Key Exports | Purpose |
|--------|------------|---------|
| `registry.py` | `FeatureRegistry`, `FeatureDefinition`, `CORE_FEATURES`, `FeatureCategory` | 18 immutable feature definitions with index, bounds, category |
| `compute.py` | `FeatureComputer` | Converts indicator dict → fixed-length numpy float32 vector |
| `drift.py` | `compute_psi()`, `classify_psi()`, `check_all_features()` | PSI-based drift detection |

## 18 Core Features (Index Immutable)

| Idx | Name | Category | Idx | Name | Category |
|-----|------|----------|-----|------|----------|
| 0 | rsi_14 | Technical | 9 | atr_14_pct | Technical |
| 1 | macd | Technical | 10 | volume_ratio | Technical |
| 2 | macd_signal | Technical | 11 | doji_score | Pattern |
| 3 | macd_histogram | Technical | 12 | engulfing_score | Pattern |
| 4 | ema_9_ratio | Technical | 13 | support_distance | Pattern (nullable) |
| 5 | ema_21_ratio | Technical | 14 | resistance_distance | Pattern (nullable) |
| 6 | sma_20_ratio | Technical | 15 | bid_ask_imbalance | OrderFlow (nullable) |
| 7 | sma_50_ratio | Technical | 16 | trade_flow_ratio | OrderFlow (nullable) |
| 8 | bb_position | Technical | 17 | spread_pct | OrderFlow (nullable) |

## FeatureComputer

```python
fc = FeatureComputer(include_pattern=False, include_orderflow=False)
# Default: 11 features (technical only)
# With patterns: 15, with orderflow: 14, both: 18

vec = fc.compute(indicators_dict, price)          # Single tick → np.float32[size]
batch = fc.compute_batch(indicator_rows, prices)  # Batch → np.float32[n, size]
```

## PSI Drift Detection

```python
psi = compute_psi(reference_col, current_col, n_bins=10)
# < 0.10: normal, 0.10-0.20: warning, 0.20-0.25: moderate, > 0.25: critical (retrain)
```

## Gotchas

- **Feature index immutability**: Changing ANY feature's index silently corrupts ALL persisted ML models. Never reorder `CORE_FEATURES`.
- **Online/offline parity**: `test_parity.py` enforces byte-identical output between Pod 6 and Pod 7. Every version bump triggers this test.
- **PSI minimum samples**: Needs 2000+ reference samples. <200 → noisy/unreliable PSI estimates.
- **Mahalanobis threshold scaling**: Scales with feature dimensions — 5D→3.3, 8D→4.5, 11D→5.0, 20D→6.2 (chi-squared 99th percentile). Engine uses 8D (normalized relative features) with threshold 4.5.
- **NaN handling**: Features marked `nullable=True` (indices 13-17) can be NaN. Non-nullable features get clipped to `[min, max]` bounds.
- **numpy version**: Must use `numpy>=1.26` with tight version constraint for reproducibility across pods.
- **Dependencies**: Only `numpy`. Pre-installed in Docker `deps-base`.
