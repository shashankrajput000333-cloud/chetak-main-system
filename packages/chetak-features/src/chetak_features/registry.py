"""Feature registry: definitions, CORE_FEATURES, and get_feature_count().

Source: AI_ML_ARCHITECTURE.md Section 4.2
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class FeatureCategory(str, Enum):
    TECHNICAL = "technical"       # Always computed
    PATTERN = "pattern"           # Optional (ENGINE_PATTERN_FEATURES_ENABLED)
    ORDER_FLOW = "order_flow"     # Optional (ENGINE_ORDERFLOW_FEATURES_ENABLED)
    EXPANDED = "expanded"         # Auto-expanded (multi-timeframe, multi-period)
    CUSTOM = "custom"             # User-defined via AI assistant


@dataclass(slots=True, frozen=True)
class FeatureDefinition:
    """Definition of a single feature in the feature vector."""

    name: str
    index: int                              # Position in feature vector
    category: FeatureCategory
    formula: str                            # Human-readable formula
    compute_fn: str                         # Reference to computation function name
    params: dict[str, int | float] = field(default_factory=dict)
    min_value: float | None = None
    max_value: float | None = None
    nullable: bool = False                  # True if feature can be NaN
    description: str = ""


# ---------------------------------------------------------------------------
# 18 Core Features (index 0-17)
# ---------------------------------------------------------------------------

CORE_FEATURES: tuple[FeatureDefinition, ...] = (
    FeatureDefinition(
        name="rsi_14", index=0, category=FeatureCategory.TECHNICAL,
        formula="RSI(close, 14)", compute_fn="_rsi",
        params={"period": 14}, min_value=0.0, max_value=100.0,
    ),
    FeatureDefinition(
        name="macd", index=1, category=FeatureCategory.TECHNICAL,
        formula="MACD line", compute_fn="_macd_line",
    ),
    FeatureDefinition(
        name="macd_signal", index=2, category=FeatureCategory.TECHNICAL,
        formula="Signal line", compute_fn="_macd_signal",
    ),
    FeatureDefinition(
        name="macd_histogram", index=3, category=FeatureCategory.TECHNICAL,
        formula="MACD - Signal", compute_fn="_macd_hist",
    ),
    FeatureDefinition(
        name="ema_9_ratio", index=4, category=FeatureCategory.TECHNICAL,
        formula="EMA(9)/price", compute_fn="_ema_ratio",
        params={"period": 9}, min_value=0.9, max_value=1.1,
    ),
    FeatureDefinition(
        name="ema_21_ratio", index=5, category=FeatureCategory.TECHNICAL,
        formula="EMA(21)/price", compute_fn="_ema_ratio",
        params={"period": 21}, min_value=0.9, max_value=1.1,
    ),
    FeatureDefinition(
        name="sma_20_ratio", index=6, category=FeatureCategory.TECHNICAL,
        formula="SMA(20)/price", compute_fn="_sma_ratio",
        params={"period": 20}, min_value=0.85, max_value=1.15,
    ),
    FeatureDefinition(
        name="sma_50_ratio", index=7, category=FeatureCategory.TECHNICAL,
        formula="SMA(50)/price", compute_fn="_sma_ratio",
        params={"period": 50}, min_value=0.80, max_value=1.20,
    ),
    FeatureDefinition(
        name="bb_position", index=8, category=FeatureCategory.TECHNICAL,
        formula="(price-BB_low)/(BB_up-BB_low)", compute_fn="_bb_position",
        min_value=0.0, max_value=1.0,
    ),
    FeatureDefinition(
        name="atr_14_pct", index=9, category=FeatureCategory.TECHNICAL,
        formula="ATR(14)/price*100", compute_fn="_atr_pct",
        params={"period": 14}, min_value=0.0, max_value=10.0,
    ),
    FeatureDefinition(
        name="volume_ratio", index=10, category=FeatureCategory.TECHNICAL,
        formula="volume/MA(20)", compute_fn="_vol_ratio",
        min_value=0.0,
    ),
    # Pattern features (optional, index 11-14)
    FeatureDefinition(
        name="doji_score", index=11, category=FeatureCategory.PATTERN,
        formula="body/range<0.1->1", compute_fn="_doji",
        min_value=0.0, max_value=1.0,
    ),
    FeatureDefinition(
        name="engulfing_score", index=12, category=FeatureCategory.PATTERN,
        formula="engulfing candle", compute_fn="_engulfing",
        min_value=-1.0, max_value=1.0,
    ),
    FeatureDefinition(
        name="support_distance", index=13, category=FeatureCategory.PATTERN,
        formula="(price-support)/ATR", compute_fn="_support_dist",
        nullable=True,
    ),
    FeatureDefinition(
        name="resistance_distance", index=14, category=FeatureCategory.PATTERN,
        formula="(resist-price)/ATR", compute_fn="_resist_dist",
        nullable=True,
    ),
    # Order flow features (optional, index 15-17)
    FeatureDefinition(
        name="bid_ask_imbalance", index=15, category=FeatureCategory.ORDER_FLOW,
        formula="(bid_vol-ask_vol)/(bid_vol+ask_vol)", compute_fn="_imbalance",
        min_value=-1.0, max_value=1.0, nullable=True,
    ),
    FeatureDefinition(
        name="trade_flow_ratio", index=16, category=FeatureCategory.ORDER_FLOW,
        formula="buy_vol/total_vol", compute_fn="_trade_flow",
        min_value=0.0, max_value=1.0, nullable=True,
    ),
    FeatureDefinition(
        name="spread_pct", index=17, category=FeatureCategory.ORDER_FLOW,
        formula="(ask-bid)/mid*100", compute_fn="_spread_pct",
        min_value=0.0, nullable=True,
    ),
)


class FeatureRegistry:
    """Registry of feature definitions. Immutable after construction."""

    def __init__(self, features: tuple[FeatureDefinition, ...] = CORE_FEATURES) -> None:
        self._features = features
        self._by_name: dict[str, FeatureDefinition] = {f.name: f for f in features}
        self._by_index: dict[int, FeatureDefinition] = {f.index: f for f in features}

    def get(self, name: str) -> FeatureDefinition | None:
        return self._by_name.get(name)

    def get_by_index(self, index: int) -> FeatureDefinition | None:
        return self._by_index.get(index)

    @property
    def all_features(self) -> tuple[FeatureDefinition, ...]:
        return self._features

    @property
    def feature_names(self) -> list[str]:
        return [f.name for f in self._features]

    def __len__(self) -> int:
        return len(self._features)


def get_feature_count(
    include_pattern: bool = False,
    include_orderflow: bool = False,
) -> int:
    """Return the feature vector length based on enabled categories."""
    count = 11  # Core technical features always present
    if include_pattern:
        count += 4
    if include_orderflow:
        count += 3
    return count
