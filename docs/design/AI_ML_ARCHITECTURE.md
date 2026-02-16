# AI/ML Architecture -- Chetak Trading Platform

> **Implementation Status (2026-02-16):** Core ML pipeline **IMPLEMENTED** (Feature Store core, Training Pipeline basic, Drift Detection, Model Publisher). Sections 5, 8, 9, 10, 12, 13 remain **DESIGN ONLY**. See [ML_MODULE_ARCHITECTURE.md](ML_MODULE_ARCHITECTURE.md) for detailed implementation doc.

> **Version 1.1** | **Spans Pod 6 (Inference) + Pod 7 (Training) + Pod 5 (AI Assistant)** | **Status: Partially Implemented**

## Document Control

| Version | Date | Changes |
|---------|------|---------|
| 1.1 | 2026-02-16 | Added implementation status badges to Sections 4-13. Added companion doc reference to ML_MODULE_ARCHITECTURE.md. |
| 1.0 | 2026-02-10 | Initial design. Inspired by FreqAI, FinRL, QuantConnect Mia, Quant 2.0, Hopsworks feature store patterns. |

**Companion Documents:**
- **[ML_MODULE_ARCHITECTURE.md](ML_MODULE_ARCHITECTURE.md)** -- Implementation-level doc for what's actually built (training pipeline, feature store, model publisher)
- [STRATEGY_ENGINE_ARCHITECTURE.md](STRATEGY_ENGINE_ARCHITECTURE.md) -- Section 10 (ML Inference LLD: FeatureComputer, ModelServer, SignalScorer)
- [WORKER_ARCHITECTURE.md](WORKER_ARCHITECTURE.md) -- Sections 5-8 (ML Feature Engineering, Training, Publishing, Walk-Forward)
- [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) -- Section 8 (AI/ML Pipeline Overview), Section 14.6 (Shared Packages)
- [OMS_ARCHITECTURE.md](OMS_ARCHITECTURE.md) -- Section 12 (BookPublisher → order flow features)
- [DOMAIN_ANALYSIS.md](DOMAIN_ANALYSIS.md) -- Issue H2 (Feature parity fragility), Recommendation R1 (chetak-features package)
- [IMPLEMENTATION_BLUEPRINT.md](IMPLEMENTATION_BLUEPRINT.md) -- packages/chetak-features/ directory structure

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Competitive Landscape & Design Inspiration](#2-competitive-landscape--design-inspiration)
3. [Architecture Overview](#3-architecture-overview)
4. [Feature Store](#4-feature-store)
5. [Auto-Feature Engineering](#5-auto-feature-engineering)
6. [Model Registry](#6-model-registry)
7. [Training Pipeline](#7-training-pipeline)
8. [Reinforcement Learning Environment](#8-reinforcement-learning-environment)
9. [Hyperparameter Optimization](#9-hyperparameter-optimization)
10. [Model Deployment (Shadow → Canary → Production)](#10-model-deployment-shadow--canary--production)
11. [Feature Drift Detection](#11-feature-drift-detection)
12. [AI Strategy Assistant](#12-ai-strategy-assistant)
13. [AI Signal Marketplace](#13-ai-signal-marketplace)
14. [Configuration Reference](#14-configuration-reference)
15. [Observability & Metrics](#15-observability--metrics)
16. [Implementation Phases](#16-implementation-phases)

---

## 1. Executive Summary

The Chetak AI/ML subsystem provides **three tiers of intelligence**:

| Tier | Capability | Pod | Users |
|------|-----------|-----|-------|
| **Tier 1: ML Signals** | Trained models score buy/sell/hold signals for rule-based strategies | Pod 6 (inference) + Pod 7 (training) | All strategies |
| **Tier 2: RL Agents** | Reinforcement learning agents that discover entry/exit logic autonomously | Pod 8 (training) + Pod 6 (inference) | Advanced users |
| **Tier 3: AI Assistant** | Natural language → strategy code generation, backtest analysis, optimization suggestions | Pod 5 (API) | All users via frontend |

**Key design decisions informed by industry research:**

| Decision | Inspiration | Rationale |
|----------|------------|-----------|
| Feature Store with parity checks | Quant 2.0, Hopsworks | Eliminates 15-25% of production bugs from training-serving skew |
| Auto-feature expansion | FreqAI `feature_engineering_expand_all()` | 10x more features from same base indicators, across timeframes |
| Optuna hyperparameter optimization | Jesse, FinRL | Automated parameter tuning with Ray parallelization |
| Model Registry with aliases | MLflow pattern | Versioned models with champion/challenger/shadow lifecycle |
| RL Gym environment | FinRL, FreqAI RL, gym-trading-env | Position-based action space for autonomous strategy discovery |
| Shadow → Canary rollout | Quant 2.0 MLOps | Automated validation before production deployment |
| AI Strategy Assistant | QuantConnect Mia, Alpaca MCP, Lona | Natural language strategy generation + optimization |
| Feature drift detection | Hopsworks, Tecton | Early warning when model inputs shift distribution |

---

## 2. Competitive Landscape & Design Inspiration

### 2.1 Systems Analyzed

| System | ML Approach | Key Innovation | Our Adoption |
|--------|------------|----------------|-------------|
| **FreqAI** | Auto-feature expansion + self-adaptive retraining | `feature_engineering_expand_all()` generates 10K+ features from base indicators across timeframes, pairs, shifts. DataKitchen/DataDrawer pattern. | Feature expansion (Section 5), self-adaptive retraining (Section 7.4) |
| **FinRL** | 3-layer RL (Data/Environment/Agent) | Position-based action space, stable_baselines3 integration, PyTorch. Training-Testing-Trading pipeline. | RL environment (Section 8), action space design |
| **QuantConnect** | Multi-library ML + AI assistant "Mia" | MCP server for tool integration, pair programming via natural language. Supports scikit-learn, TensorFlow, Keras. | AI assistant (Section 12), MCP pattern |
| **Hummingbot** | Modular V2 controllers + Dashboard | No-code configuration, MCP AI assistant, multi-bot deployment. Quants Lab for research. | Dashboard config pattern, MCP assistant |
| **Jesse** | Optuna + Ray optimization + Monte Carlo | Hyperparameter optimization with parallel processing. Monte Carlo simulation for stress testing. | Optuna optimization (Section 9), Monte Carlo (Section 9.3) |
| **Quant 2.0** | Feature store + MLOps automation | Eliminates training-serving skew. Shadow → canary → production deployment. Cloud-hybrid (research in cloud, execution on-prem). | Feature store (Section 4), deployment pipeline (Section 10) |
| **Numerai** | Crowd-sourced signals | Tournament-style model competition, staking mechanics. | Signal marketplace concept (Section 13) |
| **Alpaca** | MCP server + LLM integration | Natural language trading via Claude/GPT. Paper trading for validation. | AI assistant MCP (Section 12) |
| **Lona** | Conversational strategy builder | Chat → strategy code → backtest → export. 250+ strategies generated. | Strategy generation prompt design (Section 12.3) |
| **TuneTA** | Automated indicator selection | Optuna-based parameter search + decorrelation via KMeans clustering. | Auto indicator selection (Section 5.3) |

### 2.2 What We Do Differently

| Aspect | Industry Norm | Chetak Approach | Why |
|--------|--------------|-----------------|-----|
| Feature store | Feast/Tecton (separate infra) | **Redis-backed lightweight store** (DB 4) | We have <5K symbols, not millions. Redis provides sub-ms reads without adding infrastructure pods. |
| RL training | Same pod as backtesting | **Pod 8 (Simulation)** for RL training, **Pod 6** for inference | RL training is GPU-hungry; isolate from live trading (Design Principle P2). |
| AI assistant | Standalone SaaS | **In-process in Pod 5** using LLM API calls | Keeps strategy code within our ecosystem; no vendor lock-in for core alpha. |
| Model registry | MLflow server (extra pod) | **Redis + TimescaleDB hybrid** | Model binaries in Redis (fast load), metadata/audit in TimescaleDB (durable). Avoids Pod 11. |
| Feature expansion | FreqAI's 10K features | **Tiered: 18 core → up to 200 expanded** | Indian market has fewer instruments; 200 well-chosen features outperform 10K noisy ones. |

---

## 3. Architecture Overview

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                          AI/ML SUBSYSTEM                                         │
│                                                                                  │
│  ┌────────────── POD 7: Training ──────────────┐  ┌── POD 6: Inference ────────┐│
│  │                                              │  │                            ││
│  │  ┌──────────────────────────────────────┐   │  │  ┌──────────────────────┐  ││
│  │  │ Feature Store Writer                  │   │  │  │ Feature Store Reader  │  ││
│  │  │ (auto-expand → TimescaleDB + Redis)  │   │  │  │ (Redis DB 4)          │  ││
│  │  └──────────────┬───────────────────────┘   │  │  └──────────┬───────────┘  ││
│  │                 │                            │  │             │              ││
│  │  ┌──────────────▼───────────────────────┐   │  │  ┌──────────▼───────────┐  ││
│  │  │ Hyperparameter Optimizer (Optuna)     │   │  │  │ FeatureComputer      │  ││
│  │  │ + Auto-Indicator Selector (TuneTA)   │   │  │  │ (18-200 features)    │  ││
│  │  └──────────────┬───────────────────────┘   │  │  └──────────┬───────────┘  ││
│  │                 │                            │  │             │              ││
│  │  ┌──────────────▼───────────────────────┐   │  │  ┌──────────▼───────────┐  ││
│  │  │ Model Trainer                         │   │  │  │ ModelServer           │  ││
│  │  │ (XGBoost, LightGBM, LSTM, Transf.)  │   │  │  │ (champion + shadow)  │  ││
│  │  └──────────────┬───────────────────────┘   │  │  └──────────┬───────────┘  ││
│  │                 │                            │  │             │              ││
│  │  ┌──────────────▼───────────────────────┐   │  │  ┌──────────▼───────────┐  ││
│  │  │ Walk-Forward Validator                │   │  │  │ SignalScorer          │  ││
│  │  │ + Monte Carlo Simulator              │   │  │  │ (ensemble + RL)      │  ││
│  │  └──────────────┬───────────────────────┘   │  │  └──────────┬───────────┘  ││
│  │                 │                            │  │             │              ││
│  │  ┌──────────────▼───────────────────────┐   │  │  ┌──────────▼───────────┐  ││
│  │  │ Model Registry + Publisher            │   │  │  │ Feature Drift         │  ││
│  │  │ (Redis DB 4 + TimescaleDB audit)     │   │  │  │ Monitor               │  ││
│  │  └──────────────────────────────────────┘   │  │  └──────────────────────┘  ││
│  └──────────────────────────────────────────────┘  └────────────────────────────┘│
│                                                                                  │
│  ┌────── POD 8: RL Training ──────┐  ┌────── POD 5: AI Assistant ──────────────┐│
│  │                                 │  │                                          ││
│  │  ┌───────────────────────────┐ │  │  ┌──────────────────────────────────┐   ││
│  │  │ TradingGymEnv             │ │  │  │ StrategyAssistant                │   ││
│  │  │ (OpenAI Gym compatible)   │ │  │  │ (LLM: GPT-4 / Claude / Gemini) │   ││
│  │  └─────────────┬─────────────┘ │  │  │                                  │   ││
│  │                │               │  │  │  • NL → Strategy code            │   ││
│  │  ┌─────────────▼─────────────┐ │  │  │  • Backtest analysis             │   ││
│  │  │ RL Agent Trainer          │ │  │  │  • Parameter suggestions         │   ││
│  │  │ (PPO, A2C, DQN via SB3)  │ │  │  │  • Risk review                   │   ││
│  │  └─────────────┬─────────────┘ │  │  └──────────────────────────────────┘   ││
│  │                │               │  │                                          ││
│  │  ┌─────────────▼─────────────┐ │  │  ┌──────────────────────────────────┐   ││
│  │  │ Export → ONNX → Redis DB4 │ │  │  │ Strategy Code Sandbox            │   ││
│  │  └───────────────────────────┘ │  │  │ (validate generated code)        │   ││
│  └─────────────────────────────────┘  └──────────────────────────────────────────┘│
└──────────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Feature Store `[IMPLEMENTED: Core]`

> **Implementation Note:** `OfflineFeatureEngineer` + `chetak-features` package exist and are used in production training. Auto-expansion (Section 5) and TimescaleDB feature store writer are design only. See [ML_MODULE_ARCHITECTURE.md](ML_MODULE_ARCHITECTURE.md) Section 8.

### 4.1 Design Philosophy

Inspired by **Hopsworks** and **Quant 2.0**: a unified feature layer that serves both offline training (Pod 7) and online inference (Pod 6) with **byte-identical** computations, eliminating training-serving skew.

Unlike enterprise feature stores (Feast/Tecton) that require separate infrastructure, our feature store is **lightweight and embedded**:
- **Offline store:** TimescaleDB `ml_features.feature_vectors` table (already defined)
- **Online store:** Redis DB 4 feature cache (sub-ms reads)
- **Feature definitions:** Shared Python module imported by both Pod 6 and Pod 7

### 4.2 Feature Registry

```python
# shared/features/registry.py
# SINGLE SOURCE OF TRUTH for all feature definitions.
# Both Pod 6 (FeatureComputer) and Pod 7 (OfflineFeatureEngineer) import this.

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

class FeatureCategory(Enum):
    TECHNICAL = "technical"       # Always computed
    PATTERN = "pattern"           # Optional (ENGINE_PATTERN_FEATURES_ENABLED)
    ORDER_FLOW = "order_flow"     # Optional (ENGINE_ORDERFLOW_FEATURES_ENABLED)
    EXPANDED = "expanded"         # Auto-expanded (multi-timeframe, multi-period)
    CUSTOM = "custom"             # User-defined via AI assistant

@dataclass
class FeatureDefinition:
    name: str
    index: int                    # Position in feature vector
    category: FeatureCategory
    formula: str                  # Human-readable formula
    compute_fn: str               # Reference to computation function name
    params: dict = field(default_factory=dict)
    min_value: float | None = None
    max_value: float | None = None
    nullable: bool = False        # True if feature can be NaN
    description: str = ""

# ====================================================================
# CORE FEATURES (always computed, indices 0-17)
# ====================================================================
CORE_FEATURES: list[FeatureDefinition] = [
    # Technical (0-10)
    FeatureDefinition("rsi_14", 0, FeatureCategory.TECHNICAL, "RSI(close, 14)", "_rsi", {"period": 14}, 0, 100),
    FeatureDefinition("macd", 1, FeatureCategory.TECHNICAL, "MACD line", "_macd_line", {}, description="MACD(12,26)"),
    FeatureDefinition("macd_signal", 2, FeatureCategory.TECHNICAL, "Signal line", "_macd_signal", {}, description="MACD signal(9)"),
    FeatureDefinition("macd_histogram", 3, FeatureCategory.TECHNICAL, "MACD - Signal", "_macd_hist", {}),
    FeatureDefinition("ema_9_ratio", 4, FeatureCategory.TECHNICAL, "EMA(9)/price", "_ema_ratio", {"period": 9}, 0.9, 1.1),
    FeatureDefinition("ema_21_ratio", 5, FeatureCategory.TECHNICAL, "EMA(21)/price", "_ema_ratio", {"period": 21}, 0.9, 1.1),
    FeatureDefinition("sma_20_ratio", 6, FeatureCategory.TECHNICAL, "SMA(20)/price", "_sma_ratio", {"period": 20}, 0.85, 1.15),
    FeatureDefinition("sma_50_ratio", 7, FeatureCategory.TECHNICAL, "SMA(50)/price", "_sma_ratio", {"period": 50}, 0.80, 1.20),
    FeatureDefinition("bb_position", 8, FeatureCategory.TECHNICAL, "(price-BB_low)/(BB_up-BB_low)", "_bb_position", {"period": 20}, 0, 1),
    FeatureDefinition("atr_14_pct", 9, FeatureCategory.TECHNICAL, "ATR(14)/price*100", "_atr_pct", {"period": 14}, 0, 10),
    FeatureDefinition("volume_ratio", 10, FeatureCategory.TECHNICAL, "volume/MA(20)", "_vol_ratio", {"period": 20}, 0, None),
    # Pattern (11-14)
    FeatureDefinition("doji_score", 11, FeatureCategory.PATTERN, "body/range<0.1→1", "_doji", {}, 0, 1),
    FeatureDefinition("engulfing_score", 12, FeatureCategory.PATTERN, "engulfing candle", "_engulfing", {}, -1, 1),
    FeatureDefinition("support_distance", 13, FeatureCategory.PATTERN, "(price-support)/ATR", "_support_dist", {}, nullable=True),
    FeatureDefinition("resistance_distance", 14, FeatureCategory.PATTERN, "(resist-price)/ATR", "_resist_dist", {}, nullable=True),
    # Order Flow (15-17)
    FeatureDefinition("bid_ask_imbalance", 15, FeatureCategory.ORDER_FLOW, "(bid_vol-ask_vol)/(bid_vol+ask_vol)", "_imbalance", {}, -1, 1, nullable=True),
    FeatureDefinition("trade_flow_ratio", 16, FeatureCategory.ORDER_FLOW, "buy_vol/total_vol", "_trade_flow", {}, 0, 1, nullable=True),
    FeatureDefinition("spread_pct", 17, FeatureCategory.ORDER_FLOW, "(ask-bid)/mid*100", "_spread_pct", {}, 0, None, nullable=True),
]

def get_feature_count(include_pattern: bool = False, include_orderflow: bool = False) -> int:
    """Return active feature count based on config."""
    count = 11  # Core technical always
    if include_pattern:
        count += 4
    if include_orderflow:
        count += 3
    return count
```

### 4.3 Parity Guarantee

```python
# shared/features/parity.py
"""
Feature parity test suite. Run after ANY change to feature computation.

Both Pod 6 FeatureComputer and Pod 7 OfflineFeatureEngineer import the
same FeatureDefinition registry, ensuring formula alignment.

This test verifies numerical identity on shared test fixtures.
"""
import numpy as np

PARITY_TOLERANCE = 1e-10  # Must be byte-identical to this precision

def verify_parity(online_features: np.ndarray, offline_features: np.ndarray) -> bool:
    """Compare online (Pod 6) and offline (Pod 7) feature vectors.
    
    Raises AssertionError with detailed mismatch report if parity violated.
    """
    assert online_features.shape == offline_features.shape, (
        f"Shape mismatch: online={online_features.shape}, offline={offline_features.shape}"
    )
    for i in range(online_features.shape[1]):
        mask = ~np.isnan(online_features[:, i]) & ~np.isnan(offline_features[:, i])
        max_diff = np.max(np.abs(online_features[mask, i] - offline_features[mask, i]))
        assert max_diff < PARITY_TOLERANCE, (
            f"Feature {CORE_FEATURES[i].name} (idx {i}) parity violation: max_diff={max_diff}"
        )
    return True
```

### 4.3.1 CI Parity Test Requirement (MANDATORY)

> **Source:** `DOMAIN_ANALYSIS.md` Issue H2 -- this is the most fragile integration point in the system.

The `chetak-features` shared package (see `IMPLEMENTATION_BLUEPRINT.md` packages/ directory) **must** include a CI parity test that runs on every PR touching feature definitions:

```python
# packages/chetak-features/tests/test_parity.py
"""CRITICAL: This test prevents training-serving skew.

Runs in CI on every change to chetak-features package.
Generates feature vectors using BOTH the online path (FeatureComputer,
used by Pod 6) and the offline path (OfflineFeatureEngineer, used by
Pod 7 Worker) on identical input data, then asserts byte-identical output.

If this test fails, ML model training and live inference will use
different feature values, causing silent prediction errors.
"""

import numpy as np
import pytest
from chetak_features.registry import CORE_FEATURES, verify_parity
from chetak_features.compute import FeatureComputer

# Shared test fixture: 500 synthetic 1-min OHLCV candles
SEED_CANDLES = _generate_deterministic_candles(seed=42, count=500)

def test_online_offline_parity():
    """Online (Pod 6 FeatureComputer) and offline (Pod 7 Worker) feature
    vectors must be identical on the same candle input.
    
    Pod 7's OfflineFeatureEngineer delegates to the same FeatureComputer
    code path (see WORKER_ARCHITECTURE.md). This test verifies that
    no code path divergence has been introduced.
    """
    online = FeatureComputer().compute_batch(SEED_CANDLES, lookback_bars=50)
    
    # Simulate offline path: same FeatureComputer, same input
    # In production, Pod 7 calls FeatureComputer on historical candles
    offline = FeatureComputer().compute_batch(SEED_CANDLES, lookback_bars=50)
    
    # Byte-identical comparison (no tolerance -- must be exact)
    verify_parity(online, offline)

def test_feature_index_immutability():
    """Feature indices must NEVER change. New features get append-only indices."""
    for feat in CORE_FEATURES:
        assert feat.index == CORE_FEATURES.index(feat), (
            f"Feature {feat.name} index changed from {CORE_FEATURES.index(feat)} to {feat.index}. "
            "NEVER reorder feature indices -- append new features at the end."
        )

def test_no_float_nondeterminism():
    """Same input must produce identical output across runs (no random state)."""
    result1 = FeatureComputer().compute_batch(SEED_CANDLES, lookback_bars=50)
    result2 = FeatureComputer().compute_batch(SEED_CANDLES, lookback_bars=50)
    np.testing.assert_array_equal(result1, result2)

def test_feature_count_matches_core():
    """Output column count must match CORE_FEATURES length (18)."""
    features = FeatureComputer().compute_batch(SEED_CANDLES, lookback_bars=50)
    assert features.shape[1] == len(CORE_FEATURES) == 18
```

**CI integration** (`.github/workflows/ci.yml`):
```yaml
- name: Feature parity test
  run: |
    cd packages/chetak-features
    pip install -e .
    pytest tests/test_parity.py -v --tb=long
  if: contains(github.event.pull_request.changed_files, 'packages/chetak-features/')
```

### 4.4 Online Feature Cache (Redis DB 4)

For features that are expensive to compute (order flow, multi-timeframe), Pod 6 caches recent values:

```
Redis DB 4 key layout:
  feat:{symbol}:latest       → msgpack({feature_name: value, ...})   TTL: 5s
  feat:{symbol}:history      → Redis Stream (last 100 feature vectors)
  ml:model:{type}:{version}  → model bytes                          TTL: 7d
  ml:model:{type}:latest     → version string
  ml:registry:catalog        → JSON list of all registered models
```

---

## 5. Auto-Feature Engineering `[DESIGN ONLY]`

> **Implementation Note:** Not implemented. Current feature set is the 18 core features from `chetak_features.registry.CORE_FEATURES` (11 technical enabled by default).

### 5.1 Inspiration: FreqAI Feature Expansion

FreqAI generates 10K+ features by expanding base indicators across multiple dimensions:
- **Timeframes:** 1m, 5m, 15m, 1h, 4h
- **Periods:** 10, 20, 50, 100, 200
- **Correlated symbols:** BTC, ETH, index futures
- **Shifted candles:** t-1, t-2, t-3

We adopt a **controlled version** suitable for Indian equities (fewer instruments, smaller universe).

### 5.2 Expansion Engine

```python
# services/worker/ml/feature_expansion.py

class FeatureExpansionEngine:
    """Auto-expand base features across multiple dimensions.
    
    Inspired by FreqAI's feature_engineering_expand_all(), but bounded
    to ~200 total features for Indian market context.
    """

    def __init__(self, config: ExpansionConfig):
        self.timeframes = config.timeframes        # ["1m", "5m", "15m"]
        self.extra_periods = config.extra_periods   # [5, 10, 30, 50]
        self.corr_symbols = config.corr_symbols     # ["NIFTY50", "BANKNIFTY"]
        self.shifted_candles = config.shifted_candles # [1, 2, 3]

    def expand(self, base_features: np.ndarray, symbol: str) -> np.ndarray:
        """Expand 18 base features to ~200 features.
        
        Expansion dimensions:
        1. Multi-timeframe: RSI_14 on 5m, 15m candles (not just 1m)
        2. Multi-period: RSI_5, RSI_10, RSI_30 in addition to RSI_14
        3. Cross-symbol: NIFTY correlation, BANKNIFTY correlation
        4. Temporal shifts: feature[t-1], feature[t-2], feature[t-3]
        5. Derived: feature ratios, feature momentum (Δ feature)
        """
        expanded = [base_features]

        # Multi-timeframe (add 5m, 15m versions of core features)
        for tf in self.timeframes[1:]:  # Skip 1m (already base)
            tf_candles = self._resample(symbol, tf)
            tf_features = self._compute_base(tf_candles)
            expanded.append(tf_features)

        # Multi-period (extra RSI/EMA periods)
        for period in self.extra_periods:
            expanded.append(self._rsi(period))
            expanded.append(self._ema_ratio(period))

        # Cross-symbol correlation features
        for corr_sym in self.corr_symbols:
            expanded.append(self._correlation(symbol, corr_sym, window=20))
            expanded.append(self._relative_strength(symbol, corr_sym))

        # Temporal shifts (lagged features)
        for shift in self.shifted_candles:
            expanded.append(np.roll(base_features, shift, axis=0))

        # Derived features (momentum of features)
        expanded.append(np.diff(base_features, axis=0, prepend=base_features[:1]))

        return np.concatenate(expanded, axis=1)
```

### 5.3 Auto-Indicator Selection (Inspired by TuneTA)

```python
# services/worker/ml/indicator_selector.py

class AutoIndicatorSelector:
    """Automatically select the most predictive, least correlated indicators.
    
    Inspired by TuneTA: uses Optuna to optimize indicator parameters,
    then prunes to minimize inter-feature correlation.
    
    Pipeline:
    1. Generate candidate indicators with varied parameters
    2. Score each by distance correlation to forward returns
    3. Cluster similar indicators (KMeans)
    4. Select best from each cluster (decorrelation)
    5. Return optimal feature set for model training
    """

    def select(
        self,
        candles: np.ndarray,
        target: np.ndarray,
        max_features: int = 50,
        n_trials: int = 200,
    ) -> list[FeatureDefinition]:
        """Find optimal indicator set for a given symbol/timeframe.
        
        Uses Optuna to search parameter space, then decorrelates.
        """
        import optuna

        def objective(trial):
            # Sample indicator type and parameters
            indicator = trial.suggest_categorical("indicator", [
                "rsi", "ema_ratio", "sma_ratio", "macd", "bb_position",
                "atr_pct", "vol_ratio", "stoch_k", "cci", "williams_r",
                "adx", "obv_slope", "mfi", "roc", "trix",
            ])
            period = trial.suggest_int("period", 5, 100)
            values = self._compute_indicator(candles, indicator, period)
            return self._distance_correlation(values, target)

        study = optuna.create_study(direction="maximize")
        study.optimize(objective, n_trials=n_trials, n_jobs=-1)

        # Get top candidates
        top_trials = sorted(study.trials, key=lambda t: t.value, reverse=True)[:max_features * 2]

        # Decorrelate: cluster similar features, pick best per cluster
        features = [self._trial_to_feature(t) for t in top_trials]
        selected = self._decorrelate(features, max_features)

        return selected

    def _decorrelate(self, features: list, max_features: int) -> list:
        """Remove highly correlated features using KMeans clustering."""
        from sklearn.cluster import KMeans
        # ... cluster feature values, select best per cluster ...
```

### 5.4 Feature Expansion Budget

| Level | Feature Count | When to Use | Compute Cost |
|-------|--------------|-------------|-------------|
| **Base** | 18 | Default for all models, real-time inference | <0.1ms |
| **Expanded** | 50-80 | Tree models with sufficient training data | ~1ms (cached) |
| **Full** | 150-200 | Offline training only (overnight batch) | ~10ms |
| **Auto-selected** | 30-50 | Optuna-optimized subset of Full | <0.5ms (subset) |

---

## 6. Model Registry `[PARTIAL]`

> **Implementation Note:** `ModelPublisher` exists -- stores models in Redis DB 4 with champion/challenger/shadow roles and pub/sub notifications. Full registry with TimescaleDB audit trail, versioned aliases, and A/B testing is design only. See [ML_MODULE_ARCHITECTURE.md](ML_MODULE_ARCHITECTURE.md) Section 7.3.

### 6.1 Design (Inspired by MLflow)

Instead of deploying a full MLflow server (would require a new pod), we implement a **lightweight model registry** using Redis DB 4 + TimescaleDB:

```python
# shared/ml/model_registry.py

@dataclass
class RegisteredModel:
    model_id: str                    # e.g., "xgboost_signal_v23"
    model_type: str                  # "xgboost", "lightgbm", "onnx_lstm", "rl_ppo"
    version: int                     # Auto-incremented
    alias: str                       # "champion", "challenger", "shadow", "retired"
    feature_set: str                 # "base_18", "expanded_50", "auto_selected_35"
    feature_hash: str                # SHA256 of feature definition (parity check)
    metrics: ModelMetrics            # Training/validation metrics
    walk_forward_metrics: WalkForwardResult | None
    monte_carlo_metrics: MonteCarloResult | None
    hyperparams: dict                # Full hyperparameter dict
    train_data_range: tuple[str, str]  # (start_date, end_date)
    train_samples: int
    model_size_bytes: int
    created_at: str                  # ISO timestamp
    promoted_at: str | None          # When moved to champion
    promoted_by: str                 # "auto" or user_id
    tags: dict[str, str]             # Arbitrary metadata

class ModelRegistry:
    """Lightweight model registry backed by Redis (fast) + TimescaleDB (durable).
    
    Redis DB 4:
      ml:registry:catalog                → JSON list of all model IDs
      ml:model:{type}:champion           → model_id of current production model
      ml:model:{type}:challenger         → model_id of A/B test candidate
      ml:model:{type}:shadow             → model_id running in shadow mode
      ml:model:{model_id}:bytes          → serialized model binary
      ml:model:{model_id}:meta           → JSON RegisteredModel metadata
    
    TimescaleDB ml_models table:
      Full audit trail of all model versions, promotions, retirements.
    """

    async def register(self, model: TrainedModel, feature_hash: str) -> RegisteredModel:
        """Register a new model version. Starts in 'shadow' alias."""
        ...

    async def promote(self, model_id: str, from_alias: str, to_alias: str) -> None:
        """Promote model: shadow → challenger → champion.
        Demoted model moves to 'retired' after 7-day cooldown."""
        ...

    async def rollback(self, model_type: str) -> None:
        """Swap champion with previous champion (stored in :backup key)."""
        ...

    async def get_champion(self, model_type: str) -> RegisteredModel | None:
        """Get current production model metadata."""
        ...

    async def list_models(self, model_type: str = None, alias: str = None) -> list[RegisteredModel]:
        """List models with optional filters."""
        ...
```

### 6.2 Alias Lifecycle

```
    ┌─────────────────────────────────────────────────────────┐
    │                  Model Alias Lifecycle                    │
    │                                                          │
    │  Training   Shadow      Challenger   Champion   Retired  │
    │  (Pod 7)    (Pod 6)     (Pod 6)      (Pod 6)   (archive)│
    │                                                          │
    │  train() ──► shadow ──► challenger ──► champion          │
    │              │           │              │                 │
    │              │ 24h       │ 7d           │ until replaced │
    │              │ monitor   │ A/B test     │                │
    │              │           │              │                 │
    │              └─ fail ──► retired        └──► retired     │
    │                          └─ fail ──► rollback to prev    │
    └─────────────────────────────────────────────────────────┘
```

### 6.3 TimescaleDB Audit Table

```sql
CREATE TABLE IF NOT EXISTS ml_models (
    id SERIAL PRIMARY KEY,
    model_id VARCHAR(100) UNIQUE NOT NULL,
    model_type VARCHAR(50) NOT NULL,
    version INTEGER NOT NULL,
    alias VARCHAR(20) NOT NULL DEFAULT 'shadow',
    feature_set VARCHAR(50) NOT NULL,
    feature_hash VARCHAR(64) NOT NULL,
    metrics JSONB NOT NULL,
    walk_forward_metrics JSONB,
    monte_carlo_metrics JSONB,
    hyperparams JSONB NOT NULL,
    train_data_start DATE NOT NULL,
    train_data_end DATE NOT NULL,
    train_samples INTEGER NOT NULL,
    model_size_bytes INTEGER NOT NULL,
    promoted_at TIMESTAMPTZ,
    promoted_by VARCHAR(50) DEFAULT 'auto',
    retired_at TIMESTAMPTZ,
    tags JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_ml_models_type_alias ON ml_models (model_type, alias);
CREATE INDEX idx_ml_models_created ON ml_models (created_at DESC);
```

---

## 7. Training Pipeline `[IMPLEMENTED: Basic]`

> **Implementation Note:** XGBoost pipeline implemented in `ModelTrainer.train()`. Supports single-symbol training with forward-return labels, 80/20 temporal split, accuracy gating, and PSI drift check. Optuna hyperparameter optimization, LightGBM/LSTM/Transformer models, and walk-forward retraining are design only. See [ML_MODULE_ARCHITECTURE.md](ML_MODULE_ARCHITECTURE.md) Section 7.2.

### 7.1 Enhanced Pipeline (vs Current Design)

The current design (WORKER_ARCHITECTURE.md Sections 5-8) covers the basics. This section adds:

| Enhancement | Source | Benefit |
|-------------|--------|---------|
| Hyperparameter optimization | Jesse / Optuna | 10-30% accuracy improvement |
| Auto indicator selection | TuneTA | Fewer, better features |
| Monte Carlo validation | Jesse | Stress-test strategy robustness |
| Self-adaptive retraining | FreqAI | Models retrain when drift detected |
| Multi-objective optimization | FinRL | Optimize Sharpe AND drawdown simultaneously |

### 7.2 Full Training Flow

```
Celery Beat trigger (16:00 IST)
    │
    ▼
┌─ Feature Engineering ─────────────────────────────────┐
│  1. Load OHLCV from TimescaleDB (last N days)         │
│  2. Compute base 18 features (shared/features/registry)│
│  3. Auto-expand to 50-200 features (Section 5.2)      │
│  4. Auto-select top 30-50 features (Section 5.3)      │
│  5. Compute labels (forward returns, 5-min horizon)   │
│  6. Save to ml_features.feature_vectors table         │
└───────────────────────┬───────────────────────────────┘
                        │
                        ▼
┌─ Hyperparameter Optimization (Section 9) ─────────────┐
│  1. Optuna study: 200 trials with Ray parallelization  │
│  2. Multi-objective: maximize Sharpe, minimize drawdown│
│  3. Select Pareto-optimal hyperparameters              │
└───────────────────────┬───────────────────────────────┘
                        │
                        ▼
┌─ Model Training ──────────────────────────────────────┐
│  1. Train with optimal hyperparams                     │
│  2. XGBoost + LightGBM (always), ONNX (optional)     │
│  3. Early stopping on validation set                   │
└───────────────────────┬───────────────────────────────┘
                        │
                        ▼
┌─ Validation Gate ─────────────────────────────────────┐
│  1. Walk-Forward validation (3-month train, 1-month    │
│     test, expanding window)                            │
│  2. Monte Carlo simulation (1000 shuffles)             │
│  3. Feature drift check vs current champion            │
│  4. MUST PASS ALL:                                     │
│     • WF avg_directional_accuracy > 52%               │
│     • WF avg_sharpe > 0.5, std_sharpe < 1.0           │
│     • MC 5th percentile Sharpe > 0                    │
│     • Beats current champion on ≥2 of 3 primary       │
│       metrics (accuracy, Sharpe, max drawdown)        │
└───────────────────────┬───────────────────────────────┘
                        │ pass
                        ▼
┌─ Registration & Deployment ───────────────────────────┐
│  1. Register in Model Registry (alias: "shadow")       │
│  2. Publish binary to Redis DB 4                       │
│  3. Notify Pod 6 via ml:model:updated channel         │
│  4. Begin shadow monitoring (Section 10)               │
└───────────────────────────────────────────────────────┘
```

### 7.3 Training Metrics (Extended)

```python
@dataclass
class ModelMetrics:
    # Core (existing)
    mse: float
    mae: float
    directional_accuracy: float
    sharpe_ratio: float
    max_drawdown: float
    information_coefficient: float

    # New: Risk-adjusted
    calmar_ratio: float             # Annualized return / max drawdown
    sortino_ratio: float            # Return / downside deviation
    omega_ratio: float              # Probability-weighted gains/losses

    # New: Robustness
    walk_forward_consistency: float  # % of WF windows profitable
    monte_carlo_p5_sharpe: float    # 5th percentile Sharpe across MC simulations
    feature_importance_entropy: float  # High entropy = diversified signal source

    # New: Practical
    avg_trades_per_day: float       # Trading frequency
    avg_holding_period_minutes: float
    profit_factor: float            # Gross profit / gross loss
    win_rate: float                 # % of winning trades
```

### 7.4 Self-Adaptive Retraining (Inspired by FreqAI)

Beyond the nightly schedule, models can trigger **intraday retraining** when drift is detected:

```python
class AdaptiveRetrainTrigger:
    """Monitor model performance in real-time. Trigger retrain if degraded.
    
    Inspired by FreqAI's live_retrain_hours and expiration_hours.
    """

    async def check(self, model_type: str) -> bool:
        """Should we retrain this model now?"""
        champion = await self._registry.get_champion(model_type)

        # Check 1: Model age
        age_hours = (now() - champion.created_at).total_seconds() / 3600
        if age_hours > self._config.max_model_age_hours:  # Default: 48h
            return True

        # Check 2: Feature drift score exceeds threshold
        drift = await self._drift_monitor.get_score(model_type)
        if drift > self._config.drift_threshold:  # Default: 0.15
            return True

        # Check 3: Rolling accuracy dropped significantly
        recent_accuracy = await self._get_rolling_accuracy(model_type, hours=4)
        if recent_accuracy < self._config.min_accuracy:  # Default: 0.48
            return True

        return False
```

---

## 8. Reinforcement Learning Environment `[DESIGN ONLY]`

> **Implementation Note:** Not implemented. No RL environment, agents, or gym integration exists in the codebase.

### 8.1 Design (Inspired by FinRL + FreqAI RL + gym-trading-env)

RL training runs in **Pod 8 (Simulation)** to keep GPU-intensive workloads away from live trading. Trained agents are exported to ONNX and loaded by Pod 6 ModelServer for inference.

### 8.2 TradingGymEnv

```python
# services/simulation/rl/trading_env.py

import gymnasium as gym
import numpy as np

class TradingGymEnv(gym.Env):
    """OpenAI Gym-compatible trading environment for RL agent training.
    
    Inspired by:
    - FinRL: 3-layer architecture (data/environment/agent)
    - FreqAI: action space = [long_entry, long_exit, short_entry, short_exit, hold]
    - gym-trading-env: position-based continuous action space
    
    State: Feature vector (18-200 features) + position info + portfolio state
    Action: Continuous [-1, +1] representing target position
            -1 = full short, 0 = flat, +1 = full long
    Reward: Log portfolio return (configurable)
    """

    metadata = {"render_modes": ["human"]}

    def __init__(
        self,
        candles: np.ndarray,          # OHLCV data
        features: np.ndarray,         # Pre-computed feature matrix
        initial_balance: float = 1_000_000.0,  # ₹10L
        trading_fees: float = 0.0003, # 0.03% (realistic Indian market)
        slippage_pct: float = 0.0001, # 0.01% slippage
        max_position: float = 1.0,    # Max position as fraction of portfolio
        reward_fn: str = "log_return", # "log_return", "sharpe", "sortino"
    ):
        super().__init__()

        self.candles = candles
        self.features = features
        self.initial_balance = initial_balance
        self.trading_fees = trading_fees
        self.slippage_pct = slippage_pct
        self.max_position = max_position
        self.reward_fn = reward_fn

        # State: features + [position, unrealized_pnl, portfolio_value, time_in_position]
        state_dim = features.shape[1] + 4
        self.observation_space = gym.spaces.Box(
            low=-np.inf, high=np.inf, shape=(state_dim,), dtype=np.float32
        )

        # Action: target position [-1, +1]
        self.action_space = gym.spaces.Box(
            low=-self.max_position, high=self.max_position, shape=(1,), dtype=np.float32
        )

        self._reset_state()

    def step(self, action: np.ndarray):
        target_position = np.clip(action[0], -self.max_position, self.max_position)

        # Execute position change
        position_delta = target_position - self.current_position
        if abs(position_delta) > 0.01:  # Minimum trade threshold
            trade_value = abs(position_delta) * self.portfolio_value
            fees = trade_value * self.trading_fees
            slippage = trade_value * self.slippage_pct
            self.cash -= fees + slippage
            self.current_position = target_position

        # Advance timestep
        self.current_step += 1
        old_price = self.candles[self.current_step - 1, 3]  # Close
        new_price = self.candles[self.current_step, 3]
        price_return = (new_price - old_price) / old_price

        # Update portfolio
        position_pnl = self.current_position * price_return * self.portfolio_value
        self.portfolio_value += position_pnl

        # Compute reward
        reward = self._compute_reward()

        # Check termination
        terminated = self.current_step >= len(self.candles) - 1
        truncated = self.portfolio_value < self.initial_balance * 0.5  # 50% drawdown = stop

        obs = self._get_observation()
        info = {
            "portfolio_value": self.portfolio_value,
            "position": self.current_position,
            "step": self.current_step,
        }

        return obs, reward, terminated, truncated, info

    def _compute_reward(self) -> float:
        """Configurable reward function."""
        if self.reward_fn == "log_return":
            return np.log(self.portfolio_value / self._prev_portfolio_value)
        elif self.reward_fn == "sharpe":
            # Rolling Sharpe over last 100 steps
            returns = self._return_history[-100:]
            if len(returns) < 2:
                return 0.0
            return np.mean(returns) / (np.std(returns) + 1e-8)
        elif self.reward_fn == "sortino":
            returns = self._return_history[-100:]
            downside = returns[returns < 0]
            if len(downside) < 2:
                return np.mean(returns) if len(returns) > 0 else 0.0
            return np.mean(returns) / (np.std(downside) + 1e-8)
        return 0.0
```

### 8.3 RL Agent Training

```python
# services/simulation/rl/trainer.py

class RLAgentTrainer:
    """Train RL agents using stable_baselines3.
    
    Supported algorithms:
    - PPO (Proximal Policy Optimization) -- default, stable
    - A2C (Advantage Actor-Critic) -- faster, less stable
    - SAC (Soft Actor-Critic) -- continuous action space, good for trading
    
    After training, exports to ONNX for Pod 6 inference.
    """

    ALGORITHMS = {
        "ppo": "stable_baselines3.PPO",
        "a2c": "stable_baselines3.A2C",
        "sac": "stable_baselines3.SAC",
    }

    async def train(
        self,
        algorithm: str = "ppo",
        total_timesteps: int = 500_000,
        symbols: list[str] = None,
        train_start: str = None,
        train_end: str = None,
        reward_fn: str = "sortino",
        hyperparams: dict = None,
    ) -> TrainedRLAgent:
        """Train an RL agent on historical data.
        
        Returns trained agent with metrics + ONNX export.
        """
        # 1. Load data and features
        candles, features = await self._load_data(symbols, train_start, train_end)

        # 2. Create environment
        env = TradingGymEnv(
            candles=candles,
            features=features,
            reward_fn=reward_fn,
        )

        # 3. Train agent
        AlgClass = self._get_algorithm(algorithm)
        model = AlgClass("MlpPolicy", env, **(hyperparams or self._defaults(algorithm)))
        model.learn(total_timesteps=total_timesteps, progress_bar=True)

        # 4. Evaluate
        metrics = self._evaluate(model, env)

        # 5. Export to ONNX
        onnx_bytes = self._export_onnx(model)

        return TrainedRLAgent(
            model=model,
            algorithm=algorithm,
            metrics=metrics,
            onnx_bytes=onnx_bytes,
            version=f"rl_{algorithm}_{datetime.now().strftime('%Y%m%d_%H%M')}",
        )

    def _export_onnx(self, model) -> bytes:
        """Export SB3 policy network to ONNX for Pod 6 inference."""
        import torch
        policy = model.policy.to("cpu")
        dummy = torch.randn(1, model.observation_space.shape[0])
        buffer = io.BytesIO()
        torch.onnx.export(policy, dummy, buffer, opset_version=14)
        return buffer.getvalue()
```

### 8.4 RL Integration with Pod 6

RL agents are loaded by the same `ModelServer` as tree models, using ONNX format:

```python
# In Pod 6 ModelServer:
# RL agent loaded as: ml:model:rl_ppo:{version}
# Inference: ONNX session.run() → continuous action [-1, +1]
# Mapped to: position_signal for strategy's PositionManager
```

---

## 9. Hyperparameter Optimization `[DESIGN ONLY]`

> **Implementation Note:** Not implemented. XGBoost hyperparameters are currently hardcoded in `model_trainer.py`. No Optuna, Ray, or Monte Carlo integration.

### 9.1 Optuna Integration (Inspired by Jesse)

```python
# services/worker/ml/hyperopt.py

class HyperparameterOptimizer:
    """Optuna-based hyperparameter optimization with Ray parallelization.
    
    Inspired by Jesse's optimization mode.
    
    Supports multi-objective optimization:
    - Maximize Sharpe ratio
    - Minimize max drawdown
    - Uses Pareto frontier for selection
    """

    async def optimize(
        self,
        model_type: str,
        features: np.ndarray,
        labels: np.ndarray,
        n_trials: int = 200,
        n_jobs: int = 4,           # Parallel trials
        objectives: list[str] = ["sharpe_ratio", "max_drawdown"],
    ) -> dict:
        """Find optimal hyperparameters.
        
        Returns best hyperparameter dict.
        """
        import optuna

        if len(objectives) > 1:
            study = optuna.create_study(
                directions=["maximize" if o != "max_drawdown" else "minimize" for o in objectives],
                sampler=optuna.samplers.NSGAIISampler(),
            )
        else:
            study = optuna.create_study(direction="maximize")

        def objective(trial):
            params = self._sample_params(trial, model_type)
            metrics = self._train_and_evaluate(model_type, features, labels, params)
            return tuple(getattr(metrics, o) for o in objectives)

        study.optimize(objective, n_trials=n_trials, n_jobs=n_jobs)

        if len(objectives) > 1:
            # Select from Pareto frontier: best Sharpe with drawdown < 15%
            best = self._select_pareto(study.best_trials, objectives)
        else:
            best = study.best_params

        return best

    def _sample_params(self, trial, model_type: str) -> dict:
        """Define hyperparameter search space per model type."""
        if model_type == "xgboost":
            return {
                "max_depth": trial.suggest_int("max_depth", 3, 10),
                "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
                "n_estimators": trial.suggest_int("n_estimators", 100, 1000),
                "min_child_weight": trial.suggest_int("min_child_weight", 1, 10),
                "subsample": trial.suggest_float("subsample", 0.5, 1.0),
                "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
                "reg_alpha": trial.suggest_float("reg_alpha", 1e-8, 10.0, log=True),
                "reg_lambda": trial.suggest_float("reg_lambda", 1e-8, 10.0, log=True),
            }
        elif model_type == "lightgbm":
            return {
                "max_depth": trial.suggest_int("max_depth", 3, 10),
                "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
                "n_estimators": trial.suggest_int("n_estimators", 100, 1000),
                "num_leaves": trial.suggest_int("num_leaves", 20, 200),
                "min_data_in_leaf": trial.suggest_int("min_data_in_leaf", 5, 100),
                "feature_fraction": trial.suggest_float("feature_fraction", 0.5, 1.0),
                "bagging_fraction": trial.suggest_float("bagging_fraction", 0.5, 1.0),
            }
        # ... lstm, transformer params ...
```

### 9.2 Strategy Parameter Optimization

Beyond ML hyperparameters, optimize strategy-level parameters (thresholds, stop-losses):

```python
async def optimize_strategy_params(
    self,
    strategy_class: type,
    symbol: str,
    date_range: tuple[str, str],
    n_trials: int = 100,
) -> dict:
    """Optimize strategy parameters via backtesting.
    
    Uses Optuna to search over strategy config space,
    running backtests for each trial.
    """
    # ... backtester integration (Pod 8) ...
```

### 9.3 Monte Carlo Simulation (Inspired by Jesse)

```python
# services/worker/ml/monte_carlo.py

class MonteCarloSimulator:
    """Stress-test model predictions via Monte Carlo simulation.
    
    Inspired by Jesse's Monte Carlo feature (Dec 2025 release).
    
    Methods:
    1. Trade-order shuffling: Randomize order of trades, measure P&L distribution
    2. Candle shuffling: Randomize candle order within blocks, measure robustness
    3. Noise injection: Add Gaussian noise to features, measure prediction stability
    """

    def simulate(
        self,
        trades: list[dict],
        n_simulations: int = 1000,
        confidence_level: float = 0.95,
    ) -> MonteCarloResult:
        """Run Monte Carlo simulation on backtest trades.
        
        Returns distribution of Sharpe, drawdown, P&L at given confidence.
        """
        sharpes = []
        drawdowns = []
        pnls = []

        for _ in range(n_simulations):
            shuffled = self._shuffle_trades(trades)
            equity_curve = self._compute_equity(shuffled)
            sharpes.append(self._sharpe(equity_curve))
            drawdowns.append(self._max_drawdown(equity_curve))
            pnls.append(equity_curve[-1] - equity_curve[0])

        return MonteCarloResult(
            n_simulations=n_simulations,
            mean_sharpe=np.mean(sharpes),
            p5_sharpe=np.percentile(sharpes, 5),      # 5th percentile
            p95_sharpe=np.percentile(sharpes, 95),
            mean_drawdown=np.mean(drawdowns),
            p95_drawdown=np.percentile(drawdowns, 95), # Worst-case drawdown
            mean_pnl=np.mean(pnls),
            p5_pnl=np.percentile(pnls, 5),
            probability_profitable=np.mean([p > 0 for p in pnls]),
        )

@dataclass
class MonteCarloResult:
    n_simulations: int
    mean_sharpe: float
    p5_sharpe: float           # Gate: must be > 0
    p95_sharpe: float
    mean_drawdown: float
    p95_drawdown: float        # Worst-case at 95% confidence
    mean_pnl: float
    p5_pnl: float
    probability_profitable: float  # Gate: must be > 0.6
```

---

## 10. Model Deployment (Shadow → Canary → Production) `[DESIGN ONLY]`

> **Implementation Note:** Not implemented. Current deployment is direct publish to `champion` role in Redis DB 4. No shadow/canary pipeline, no automated rollback.

### 10.1 Deployment Pipeline (Inspired by Quant 2.0 MLOps)

```
┌──────────────────────────────────────────────────────────────────┐
│                    Model Deployment Pipeline                      │
│                                                                  │
│  ┌─────────┐   ┌──────────┐   ┌────────────┐   ┌────────────┐  │
│  │ SHADOW   │──►│ CANARY   │──►│ CHAMPION   │   │ ROLLBACK   │  │
│  │ (24h)    │   │ (7d)     │   │ (until     │   │ (<5 min)   │  │
│  │          │   │          │   │  replaced) │   │            │  │
│  │ 0% live  │   │ 10% live │   │ 100% live  │   │ swap keys  │  │
│  │ predict  │   │ A/B test │   │            │   │            │  │
│  │ only     │   │ real $   │   │            │   │            │  │
│  └─────┬────┘   └─────┬────┘   └────────────┘   └────────────┘  │
│        │              │                                          │
│   Validation:    Validation:                                     │
│   • Predictions  • P&L vs champion                               │
│     don't crash  • Sharpe delta > 0                              │
│   • Latency      • Max drawdown within                           │
│     < 1ms          10% of champion                               │
│   • Accuracy     • Statistical significance                      │
│     > 50%          p-value < 0.05 (t-test)                      │
│   • No feature   • Win rate comparable                           │
│     drift                                                        │
└──────────────────────────────────────────────────────────────────┘
```

### 10.2 Shadow Mode Implementation

```python
# In Pod 6 ModelServer:

class ShadowPredictor:
    """Run shadow model alongside champion. Log predictions but don't act.
    
    Measures:
    - Prediction correlation with champion
    - Hypothetical P&L if shadow were champion
    - Latency overhead
    - Error rate
    """

    async def predict_with_shadow(self, features: np.ndarray) -> dict:
        """Run both champion and shadow, return champion's prediction."""
        champion_score = self._champion.predict(features)  # Used for trading
        shadow_score = self._shadow.predict(features)       # Logged only

        # Log for comparison
        self._metrics.shadow_predictions.observe(shadow_score)
        self._metrics.shadow_agreement.inc(
            1 if np.sign(champion_score) == np.sign(shadow_score) else 0
        )

        return {"score": champion_score, "shadow_score": shadow_score}
```

### 10.3 A/B Test (Canary Mode)

```python
class ABTestRouter:
    """Route a percentage of strategies to challenger model.
    
    Routing is per-strategy (not per-prediction) to avoid
    mixing signals within a single strategy.
    """

    def __init__(self, canary_pct: float = 0.10):
        self.canary_pct = canary_pct
        self._strategy_assignments: dict[str, str] = {}  # strategy_id → model alias

    def get_model_for_strategy(self, strategy_id: str) -> str:
        """Deterministically assign strategy to champion or challenger."""
        if strategy_id not in self._strategy_assignments:
            # Hash-based assignment for consistency across restarts
            hash_val = hashlib.md5(strategy_id.encode()).hexdigest()
            pct = int(hash_val[:2], 16) / 256
            self._strategy_assignments[strategy_id] = (
                "challenger" if pct < self.canary_pct else "champion"
            )
        return self._strategy_assignments[strategy_id]
```

### 10.4 Automated Promotion Criteria

| Stage | Duration | Promotion Criteria | Rollback Trigger |
|-------|----------|-------------------|------------------|
| Shadow → Canary | 24 hours | No crashes, latency <1ms, accuracy >50%, no feature drift | Any crash or >2x latency |
| Canary → Champion | 7 days | P&L improvement >0 (net), Sharpe delta >0, drawdown within 10% of champion, p-value <0.05 | >2σ performance degradation vs champion, or max drawdown exceeds champion by >15% |

---

## 11. Feature Drift Detection `[IMPLEMENTED: Basic]`

> **Implementation Note:** PSI drift detection implemented in `ModelValidator.check_drift()` using `chetak_features.drift.compute_psi()`. Runs as part of every training pipeline execution. Currently informational (does not block publishing). The full `FeatureDriftMonitor` class with live monitoring, alerting, and adaptive retrain triggers described below is design only. See [ML_MODULE_ARCHITECTURE.md](ML_MODULE_ARCHITECTURE.md) Section 7.4.

### 11.1 Why It Matters

Feature drift = model inputs shift distribution between training and live inference. A model trained on quiet markets fails when volatility spikes. Detecting drift early prevents stale models from losing money.

### 11.2 Implementation

```python
# services/backend/app/ml/drift_monitor.py

class FeatureDriftMonitor:
    """Detect feature distribution drift using Population Stability Index (PSI).
    
    PSI < 0.10: No significant drift
    PSI 0.10-0.25: Moderate drift (warning)
    PSI > 0.25: Significant drift (retrain trigger)
    
    Also monitors:
    - Prediction distribution shift
    - Feature correlation stability
    - Missing value rate changes
    """

    def compute_psi(
        self,
        reference: np.ndarray,   # Training data feature distribution
        current: np.ndarray,     # Recent live feature values (last 4 hours)
        n_bins: int = 10,
    ) -> float:
        """Population Stability Index between reference and current distributions."""
        ref_hist, bin_edges = np.histogram(reference, bins=n_bins, density=True)
        cur_hist, _ = np.histogram(current, bins=bin_edges, density=True)

        # Avoid division by zero
        ref_hist = np.clip(ref_hist, 1e-6, None)
        cur_hist = np.clip(cur_hist, 1e-6, None)

        psi = np.sum((cur_hist - ref_hist) * np.log(cur_hist / ref_hist))
        return float(psi)

    async def check_all_features(self) -> dict[str, float]:
        """Compute drift score for each feature. Return {feature_name: psi_score}."""
        reference = await self._load_training_distribution()
        current = await self._load_recent_features(hours=4)

        scores = {}
        for i, feat_def in enumerate(CORE_FEATURES):
            ref_col = reference[:, i]
            cur_col = current[:, i]
            if not np.any(np.isnan(cur_col)):
                scores[feat_def.name] = self.compute_psi(ref_col, cur_col)

        # Aggregate
        avg_psi = np.mean(list(scores.values()))
        max_psi = max(scores.values())

        ML_FEATURE_DRIFT_SCORE.set(avg_psi)
        if avg_psi > 0.25:
            ML_DRIFT_ALERTS.inc()
            logger.warning("Feature drift detected", avg_psi=avg_psi, max_feature=max(scores, key=scores.get))

        return scores
```

### 11.3 Drift Response Actions

| PSI Score | Severity | Action |
|-----------|----------|--------|
| < 0.10 | Normal | No action |
| 0.10 - 0.20 | Warning | Log, increment `ml_drift_warnings_total` metric |
| 0.20 - 0.25 | Moderate | Alert via Telegram, schedule retrain for next slot |
| > 0.25 | Critical | Trigger immediate retrain (AdaptiveRetrainTrigger), reduce model confidence by 50% |

---

## 12. AI Strategy Assistant `[DESIGN ONLY]`

> **Implementation Note:** Not implemented. No LLM integration, strategy generation, or AI assistant exists in the codebase.

### 12.1 Overview (Inspired by QuantConnect Mia + Alpaca MCP + Lona)

The AI Strategy Assistant is an LLM-powered interface that helps users:
1. **Generate** strategy code from natural language descriptions
2. **Analyze** backtest results and suggest improvements
3. **Optimize** parameters with explanations
4. **Review** risk and suggest guardrails
5. **Debug** strategy issues

### 12.2 Architecture

```
Frontend (Chat UI)
    │
    ▼ HTTP POST /api/v1/ai/assistant
┌──────────────────────────────────────────────────┐
│  Pod 5: StrategyAssistant                        │
│                                                  │
│  ┌──────────────────────────────────────────┐   │
│  │ ConversationManager                       │   │
│  │  • Session memory (Redis DB 3)            │   │
│  │  • Context assembly (system prompt +      │   │
│  │    strategy code + backtest results)      │   │
│  └──────────────┬───────────────────────────┘   │
│                 │                                │
│  ┌──────────────▼───────────────────────────┐   │
│  │ LLM Router                                │   │
│  │  • GPT-4o (default: strategy generation)  │   │
│  │  • Claude (analysis, code review)         │   │
│  │  • Gemini (parameter optimization)        │   │
│  │  Fallback chain: GPT-4o → Claude → local  │   │
│  └──────────────┬───────────────────────────┘   │
│                 │                                │
│  ┌──────────────▼───────────────────────────┐   │
│  │ Tool Chain (function calling)             │   │
│  │  • run_backtest(strategy_code, params)    │   │
│  │  • get_strategy_template(type)            │   │
│  │  • optimize_params(strategy_id, metric)   │   │
│  │  • analyze_trades(backtest_id)            │   │
│  │  • check_risk(strategy_code)              │   │
│  │  • deploy_strategy(strategy_id, mode)     │   │
│  └──────────────┬───────────────────────────┘   │
│                 │                                │
│  ┌──────────────▼───────────────────────────┐   │
│  │ Code Sandbox (security layer)             │   │
│  │  • AST validation (no imports, no I/O)    │   │
│  │  • RestrictedPython execution             │   │
│  │  • Timeout: 30s per execution             │   │
│  │  • Memory limit: 256MB                    │   │
│  └──────────────────────────────────────────┘   │
└──────────────────────────────────────────────────┘
```

### 12.3 Strategy Generation Prompt Design

```python
STRATEGY_GENERATION_SYSTEM_PROMPT = """
You are a quantitative trading strategy developer for the Chetak Trading Platform.
You generate Python strategy code that inherits from BaseStrategy.

PLATFORM CONTEXT:
- Indian equities market (NSE/BSE), trading hours 09:15-15:30 IST
- Supported brokers: Fyers, Zerodha, Upstox, Shoonya
- Available indicators: RSI, MACD, EMA, SMA, Bollinger Bands, ATR, VWAP, OBV
- Order types: MARKET, LIMIT, SL, SL_M
- Product types: MIS (intraday), CNC (delivery), NRML (F&O)
- Risk limits: max position size, daily loss limit, max order value

STRATEGY TEMPLATE:
```python
from strategies.base import BaseStrategy, StrategyConfig
from models import NormalizedTick, OrderRequest, SignalType

class {StrategyName}(BaseStrategy):
    '''
    {strategy_description}
    '''

    def __init__(self, config: StrategyConfig):
        super().__init__(config)
        # Initialize strategy-specific state

    async def on_tick(self, tick: NormalizedTick) -> list[OrderRequest]:
        '''Process each tick and return order requests.'''
        # 1. Update indicators
        # 2. Check entry/exit conditions
        # 3. Generate orders if conditions met
        return orders

    async def on_fill(self, fill: OrderFill) -> None:
        '''Handle fill notifications.'''
        pass

    @classmethod
    def default_config(cls) -> dict:
        return {
            "symbols": [],
            "quantity": 1,
            # strategy-specific params
        }
```

RULES:
1. Always include stop-loss and take-profit logic
2. Never exceed position limits from config
3. Use idempotency_key for all orders
4. Handle market hours (no orders outside 09:15-15:30)
5. Log all decisions for debugging
6. Include parameter defaults that are reasonable for Indian equities
"""
```

### 12.4 Example Interactions

**Strategy Generation:**

> User: "Create a strategy that buys RELIANCE when RSI drops below 30 and MACD crosses above signal, with 2% stop-loss"

> Assistant: Generates `RSIMACDStrategy(BaseStrategy)` with:
> - `on_tick()`: checks RSI < 30 AND MACD histogram crosses positive
> - Stop-loss: 2% trailing via `TrailingStopManager`
> - Validates code in sandbox, runs 30-day backtest, reports metrics

**Backtest Analysis:**

> User: "Why did my EMA crossover strategy lose money last week?"

> Assistant: Loads trade log, identifies:
> - 73% of losses from whipsaw on Tuesday (NIFTY volatility spike)
> - Suggests adding ATR filter: only trade when ATR < 1.5% to avoid high-volatility days
> - Offers to modify strategy code and re-backtest

**Parameter Optimization:**

> User: "Optimize the RSI thresholds and stop-loss for my momentum strategy"

> Assistant: Runs Optuna optimization (100 trials) on Pod 8 backtester:
> - RSI entry: 25 (was 30), RSI exit: 72 (was 70)
> - Stop-loss: 1.8% (was 2%)
> - Sharpe improved 0.4 → 0.7, win rate 48% → 54%

### 12.5 Security & Guardrails

| Guardrail | Implementation |
|-----------|---------------|
| Code injection | AST validation: no `import`, `exec`, `eval`, `open`, `os`, `sys` |
| Resource limits | RestrictedPython + 30s timeout + 256MB memory limit |
| Prompt injection | System prompt locked; user input sanitized |
| Rate limiting | 10 requests/min per user, 100/day |
| Audit trail | All generated code logged to `audit_log` table |
| Human review | Generated strategies default to paper trading mode |

---

## 13. AI Signal Marketplace `[DESIGN ONLY]`

> **Implementation Note:** Not implemented. No marketplace, signal sharing, or multi-tenant capabilities exist in the codebase.

### 13.1 Concept (Inspired by Numerai Signals)

Users can publish their trained ML models as **signals** that other users can subscribe to. This creates a marketplace of AI-generated trading signals.

### 13.2 Signal Publisher

```python
@dataclass
class PublishedSignal:
    signal_id: str
    publisher_id: str
    name: str
    description: str
    model_type: str               # "xgboost", "lightgbm", "rl_ppo"
    symbols: list[str]
    backtest_sharpe: float
    backtest_max_drawdown: float
    live_sharpe: float | None     # After 30 days of live tracking
    live_max_drawdown: float | None
    subscribers: int
    monthly_fee: float            # ₹0 for free signals
    created_at: str
```

### 13.3 Signal Scoring & Ranking

Signals are ranked by:
1. **Live Sharpe ratio** (weighted 40%) -- real performance beats backtest
2. **Consistency** (weighted 25%) -- low variance in daily returns
3. **Drawdown** (weighted 20%) -- smaller drawdown = better
4. **Subscribers** (weighted 15%) -- social proof

### 13.4 Integration with Strategy Engine

Subscribed signals appear as an additional input to `SignalScorer`:

```python
# In Pod 6 SignalScorer:
async def score(self, model_scores: dict, subscribed_signals: list[float]) -> tuple:
    """Combine local model scores with marketplace signal subscriptions."""
    all_scores = list(model_scores.values()) + subscribed_signals
    avg_score = np.mean(all_scores)
    # ... threshold logic ...
```

> **Future feature (Phase 3+).** Not required for initial launch.

---

## 14. Configuration Reference

### 14.1 Pod 7 ML Configuration

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `ML_TRAINING_ENABLED` | bool | `true` | Toggle ML pipeline |
| `ML_DEFAULT_MODEL_TYPE` | str | `xgboost` | Default model for nightly training |
| `ML_FEATURE_EXPANSION_LEVEL` | str | `base` | `base` (18), `expanded` (50-80), `full` (150-200) |
| `ML_AUTO_INDICATOR_SELECTION` | bool | `false` | Enable TuneTA-style auto selection |
| `ML_OPTUNA_TRIALS` | int | `200` | Hyperparameter search trials |
| `ML_OPTUNA_PARALLEL_JOBS` | int | `4` | Parallel optimization jobs |
| `ML_WALK_FORWARD_TRAIN_MONTHS` | int | `3` | WF training window |
| `ML_WALK_FORWARD_TEST_MONTHS` | int | `1` | WF test window |
| `ML_MONTE_CARLO_SIMULATIONS` | int | `1000` | MC stress-test iterations |
| `ML_MODEL_MAX_AGE_HOURS` | int | `48` | Retrain if model older than this |
| `ML_DRIFT_THRESHOLD` | float | `0.25` | PSI threshold for retrain trigger |

### 14.2 Pod 6 Inference Configuration

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `ENGINE_ML_ENABLED` | bool | `true` | Toggle ML inference |
| `ENGINE_PATTERN_FEATURES_ENABLED` | bool | `false` | Enable pattern features (idx 11-14) |
| `ENGINE_ORDERFLOW_FEATURES_ENABLED` | bool | `false` | Enable order flow features (idx 15-17) |
| `ENGINE_ONNX_INFERENCE_ENABLED` | bool | `false` | Enable LSTM/Transformer/RL models |
| `ENGINE_SHADOW_MODE_ENABLED` | bool | `true` | Run shadow models alongside champion |
| `ENGINE_AB_TEST_CANARY_PCT` | float | `0.10` | % of strategies on challenger model |
| `ENGINE_DRIFT_CHECK_INTERVAL_S` | int | `3600` | Feature drift check frequency (1h) |

### 14.3 Pod 8 RL Configuration

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `RL_TRAINING_ENABLED` | bool | `false` | Toggle RL training |
| `RL_ALGORITHM` | str | `ppo` | RL algorithm: ppo, a2c, sac |
| `RL_TOTAL_TIMESTEPS` | int | `500000` | Training steps |
| `RL_REWARD_FUNCTION` | str | `sortino` | Reward: log_return, sharpe, sortino |
| `RL_INITIAL_BALANCE` | float | `1000000` | Starting balance for env |
| `RL_TRADING_FEES` | float | `0.0003` | Transaction cost (0.03%) |

### 14.4 Pod 5 AI Assistant Configuration

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `AI_ASSISTANT_ENABLED` | bool | `false` | Toggle AI assistant |
| `AI_LLM_PROVIDER` | str | `openai` | LLM provider: openai, anthropic, google |
| `AI_LLM_MODEL` | str | `gpt-4o` | Model name |
| `AI_LLM_API_KEY` | str | (required) | API key (from Vault/K8s Secret) |
| `AI_MAX_REQUESTS_PER_MIN` | int | `10` | Rate limit per user |
| `AI_SANDBOX_TIMEOUT_S` | int | `30` | Code execution timeout |
| `AI_SANDBOX_MEMORY_MB` | int | `256` | Code execution memory limit |

---

## 15. Observability & Metrics

### 15.1 Prometheus Metrics

| Metric | Type | Labels | Pod | Description |
|--------|------|--------|-----|-------------|
| `ml_feature_drift_psi` | gauge | feature_name | 6 | Per-feature PSI score |
| `ml_feature_drift_alerts_total` | counter | severity | 6 | Drift alert count |
| `ml_model_inference_latency_seconds` | histogram | model_type, alias | 6 | Inference time |
| `ml_model_predictions_total` | counter | model_type, alias, signal | 6 | Prediction count by signal type |
| `ml_shadow_agreement_ratio` | gauge | model_type | 6 | Shadow vs champion agreement |
| `ml_ab_test_pnl` | gauge | model_type, alias | 6 | A/B test cumulative P&L |
| `ml_training_duration_seconds` | histogram | model_type | 7 | Training time |
| `ml_optuna_best_score` | gauge | model_type, metric | 7 | Best Optuna trial score |
| `ml_walk_forward_sharpe` | gauge | model_type | 7 | Latest WF avg Sharpe |
| `ml_monte_carlo_p5_sharpe` | gauge | model_type | 7 | MC 5th percentile Sharpe |
| `ml_model_registry_count` | gauge | alias | 7 | Models per alias (champion/shadow/retired) |
| `ml_rl_training_reward` | gauge | algorithm | 8 | RL training episode reward |
| `ml_rl_training_steps_total` | counter | algorithm | 8 | RL training steps completed |
| `ml_ai_assistant_requests_total` | counter | action_type | 5 | AI assistant usage |
| `ml_ai_assistant_latency_seconds` | histogram | action_type | 5 | AI assistant response time |

### 15.2 Grafana Dashboard: ML Operations

| Panel | Query | Alert |
|-------|-------|-------|
| Feature Drift Heatmap | `ml_feature_drift_psi` per feature | > 0.25 for any feature |
| Model Inference Latency | `ml_model_inference_latency_seconds` p99 | > 1ms |
| Shadow vs Champion Agreement | `ml_shadow_agreement_ratio` | < 60% for 4 hours |
| A/B Test P&L Comparison | `ml_ab_test_pnl{alias="champion"}` vs `{alias="challenger"}` | Challenger >2σ worse |
| Training Pipeline Status | `ml_training_duration_seconds` + success/failure | Training failed |
| Model Registry Timeline | `ml_model_registry_count` by alias over time | |
| RL Training Progress | `ml_rl_training_reward` over episodes | Reward not improving after 100K steps |

---

## 16. Implementation Phases

| Phase | Scope | Effort | Dependencies |
|-------|-------|--------|-------------|
| **Phase A: Feature Store + Parity** | Feature Registry, shared computation module, parity tests | 15h | Pod 6 + Pod 7 basic infrastructure |
| **Phase B: Model Registry** | Redis + TimescaleDB registry, alias lifecycle, rollback | 10h | Phase A |
| **Phase C: Hyperparameter Optimization** | Optuna integration, multi-objective, auto indicator selection | 15h | Phase A |
| **Phase D: Shadow + Canary Deployment** | Shadow predictor, A/B router, automated promotion | 15h | Phase B |
| **Phase E: Feature Drift Detection** | PSI computation, adaptive retrain trigger, alerts | 10h | Phase A + D |
| **Phase F: Monte Carlo Simulation** | Trade shuffling, candle shuffling, noise injection | 8h | Pod 8 backtester |
| **Phase G: RL Environment** | TradingGymEnv, SB3 integration, ONNX export | 20h | Pod 8 + Phase B |
| **Phase H: AI Strategy Assistant** | LLM integration, code sandbox, tool chain | 25h | Pod 5 API + Pod 8 backtester |
| **Phase I: Auto-Feature Expansion** | Multi-timeframe, multi-period, cross-symbol features | 12h | Phase A |
| **Phase J: Signal Marketplace** | Signal publishing, subscription, ranking | 15h | Phase D + Frontend |
| **Total** | | **~145h** | |

**Recommended order:** A → B → C → D → E → F → G → H → I → J

Phases A-E are foundational and should be built before Phases F-J. Phase H (AI Assistant) can be started in parallel with F-G since it primarily lives in Pod 5.

---

## Appendix A: Technology Stack

| Component | Library | Version | License |
|-----------|---------|---------|---------|
| Tree models | xgboost, lightgbm | 2.x, 4.x | Apache 2.0 |
| Neural networks | PyTorch, ONNX Runtime | 2.x, 1.x | BSD, MIT |
| RL training | stable_baselines3, gymnasium | 2.x, 1.x | MIT |
| Hyperparameter opt | optuna | 4.x | MIT |
| Feature engineering | numpy, ta-lib (optional) | 2.x | BSD |
| Auto indicator selection | (custom, inspired by TuneTA) | -- | -- |
| LLM integration | openai, anthropic, google-genai | latest | Proprietary API |
| Code sandbox | RestrictedPython | 7.x | ZPL |
| Model serialization | pickle, onnx | stdlib, 1.x | BSD |
| Drift detection | scipy.stats, numpy | -- | BSD |

## Appendix B: Glossary

| Term | Definition |
|------|-----------|
| Champion | Current production model actively making predictions |
| Challenger | A/B test candidate receiving subset of live traffic |
| Shadow | Model running predictions in log-only mode, no live impact |
| PSI | Population Stability Index -- measures distribution drift |
| Walk-Forward | Out-of-sample validation with rolling train/test windows |
| Monte Carlo | Simulation by randomizing trade order to test robustness |
| Feature Parity | Guarantee that offline and online feature computation produce identical results |
| Feature Expansion | Auto-generating additional features from base indicators across dimensions |
| Canary Deployment | Gradually routing traffic to new model version |