"""Tests for ReturnThresholdLabeler — multi-scheme return-threshold labeling."""
from __future__ import annotations

import pytest

from src.ml.labeling import (
    LabelSchemeResult,
    ReturnThresholdConfig,
    ReturnThresholdLabeler,
    ThresholdLabel,
)


class TestReturnThresholdLabelerBasic:
    """Core labeling logic with known price series."""

    def test_basic_labeling_known_series(self) -> None:
        """Known series [100..105], lookahead=2, threshold=0.015.

        Returns:
            i=0: (102-100)/100 = 0.020 >= 0.015 -> buy (1)
            i=1: (103-101)/101 = 0.0198 >= 0.015 -> buy (1)
            i=2: (104-102)/102 = 0.0196 >= 0.015 -> buy (1)
            i=3: (105-103)/103 = 0.0194 >= 0.015 -> buy (1)
        """
        labeler = ReturnThresholdLabeler()
        closes = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0]
        result = labeler.label_scheme(closes, lookahead=2, threshold=0.015)

        assert len(result.labels) == 4  # 6 - 2 = 4
        # All returns are ~2% which exceeds 1.5% threshold -> all buy
        assert result.labels == [1, 1, 1, 1]
        assert result.lookahead == 2
        assert result.threshold == 0.015

    def test_basic_labeling_with_mixed_labels(self) -> None:
        """Series with up, down, and flat segments."""
        labeler = ReturnThresholdLabeler()
        # Index:   0     1     2     3     4     5
        # Price: 100   105   100    95   100   100
        closes = [100.0, 105.0, 100.0, 95.0, 100.0, 100.0]
        result = labeler.label_scheme(closes, lookahead=2, threshold=0.01)

        # i=0: (100-100)/100 = 0.0 -> hold (0)
        # i=1: (95-105)/105 = -0.0952 <= -0.01 -> sell (2)
        # i=2: (100-100)/100 = 0.0 -> hold (0)
        # i=3: (100-95)/95 = 0.0526 >= 0.01 -> buy (1)
        assert result.labels == [0, 2, 0, 1]

    def test_buy_sell_hold_label_values(self) -> None:
        """Verify label semantics: 0=hold, 1=buy, 2=sell."""
        labeler = ReturnThresholdLabeler()
        # Create a series where we can predict each label type
        # i=0: future=110, return=+10% -> buy (1)
        # i=1: future=90, return=-10% -> sell (2)
        # i=2: future=100.001, return=~0 -> hold (0)
        closes = [100.0, 100.0, 100.0, 110.0, 90.0, 100.001]
        result = labeler.label_scheme(closes, lookahead=3, threshold=0.05)

        assert result.labels[0] == 1  # buy: (110-100)/100 = 0.10 >= 0.05
        assert result.labels[1] == 2  # sell: (90-100)/100 = -0.10 <= -0.05
        assert result.labels[2] == 0  # hold: (100.001-100)/100 ~ 0 < 0.05


class TestReturnThresholdLabelerMonotonic:
    """Directional price series tests."""

    def test_all_buy_monotonic_increase(self) -> None:
        """Monotonically increasing prices produce mostly buy labels."""
        labeler = ReturnThresholdLabeler()
        # 1% per step increase
        closes = [100.0 * (1.01 ** i) for i in range(50)]
        result = labeler.label_scheme(closes, lookahead=5, threshold=0.01)

        # 5-bar forward return = ~5.1% which exceeds 1% threshold
        assert all(lbl == 1 for lbl in result.labels)
        assert result.buy_pct == 1.0
        assert result.sell_pct == 0.0
        assert result.hold_pct == 0.0

    def test_all_sell_monotonic_decrease(self) -> None:
        """Monotonically decreasing prices produce mostly sell labels."""
        labeler = ReturnThresholdLabeler()
        # 1% per step decrease
        closes = [100.0 * (0.99 ** i) for i in range(50)]
        result = labeler.label_scheme(closes, lookahead=5, threshold=0.01)

        # 5-bar forward return = ~-4.9% which is below -1% threshold
        assert all(lbl == 2 for lbl in result.labels)
        assert result.sell_pct == 1.0
        assert result.buy_pct == 0.0
        assert result.hold_pct == 0.0


class TestReturnThresholdLabelerFlat:
    """Flat and near-flat price scenarios."""

    def test_flat_prices_all_hold(self) -> None:
        """Perfectly flat prices produce all hold labels."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0] * 50
        result = labeler.label_scheme(closes, lookahead=5, threshold=0.01)

        assert all(lbl == 0 for lbl in result.labels)
        assert result.hold_pct == 1.0
        assert result.buy_pct == 0.0
        assert result.sell_pct == 0.0

    def test_near_flat_within_threshold(self) -> None:
        """Small oscillations within threshold are all hold."""
        labeler = ReturnThresholdLabeler()
        # Oscillate by 0.1% — well below 1% threshold
        closes = [100.0 + 0.05 * ((-1) ** i) for i in range(50)]
        result = labeler.label_scheme(closes, lookahead=1, threshold=0.01)

        # Max return is 0.1/99.95 ~ 0.1%, well under 1% threshold
        assert result.hold_pct == 1.0


class TestReturnThresholdLabelerGridSearch:
    """generate_all_schemes grid search tests."""

    def test_grid_search_produces_correct_count(self) -> None:
        """5 lookaheads x 2 thresholds = 10 schemes with enough data."""
        config = ReturnThresholdConfig(
            lookaheads=(5, 10, 15, 20, 30),
            thresholds=(0.005, 0.01),
            min_samples=100,
        )
        labeler = ReturnThresholdLabeler(config)
        # Need at least 30 + 100 = 130 prices for all schemes
        closes = [100.0 + i * 0.1 for i in range(200)]
        results = labeler.generate_all_schemes(closes)

        assert len(results) == 10  # 5 * 2

    def test_grid_search_all_results_have_correct_types(self) -> None:
        """Each result is a LabelSchemeResult with valid fields."""
        config = ReturnThresholdConfig(
            lookaheads=(5, 10),
            thresholds=(0.01,),
            min_samples=10,
        )
        labeler = ReturnThresholdLabeler(config)
        closes = [100.0 + i * 0.5 for i in range(50)]
        results = labeler.generate_all_schemes(closes)

        for result in results:
            assert isinstance(result, LabelSchemeResult)
            assert result.lookahead in (5, 10)
            assert result.threshold == 0.01
            assert len(result.labels) >= 10
            assert all(lbl in (0, 1, 2) for lbl in result.labels)

    def test_grid_search_different_schemes_have_different_labels(self) -> None:
        """Different (lookahead, threshold) pairs produce different label sets."""
        config = ReturnThresholdConfig(
            lookaheads=(5, 20),
            thresholds=(0.005, 0.02),
            min_samples=10,
        )
        labeler = ReturnThresholdLabeler(config)
        # Slowly trending up — short lookahead has small returns, long has large
        closes = [100.0 * (1.002 ** i) for i in range(200)]
        results = labeler.generate_all_schemes(closes)

        # At least 2 results should differ (different lookahead or threshold)
        assert len(results) >= 2
        label_sets = [tuple(r.labels[:50]) for r in results]
        assert len(set(label_sets)) >= 2  # not all identical


class TestReturnThresholdLabelerMinSamples:
    """min_samples guard and short series handling."""

    def test_short_series_fewer_schemes(self) -> None:
        """Short price series excludes schemes requiring more data."""
        config = ReturnThresholdConfig(
            lookaheads=(5, 10, 15, 20, 30),
            thresholds=(0.01,),
            min_samples=100,
        )
        labeler = ReturnThresholdLabeler(config)
        # Only 115 prices: enough for lookahead=5 and 10 but not 15/20/30
        closes = [100.0 + i * 0.1 for i in range(115)]
        results = labeler.generate_all_schemes(closes)

        lookaheads_produced = {r.lookahead for r in results}
        assert 5 in lookaheads_produced
        assert 10 in lookaheads_produced
        # 15 requires 115 prices but produces 100 labels (115-15=100), which is exactly min_samples
        assert 15 in lookaheads_produced
        # 20 requires 120 prices (20+100=120) but we only have 115
        assert 20 not in lookaheads_produced
        assert 30 not in lookaheads_produced

    def test_very_short_series_no_schemes(self) -> None:
        """Series shorter than smallest lookahead + min_samples produces nothing."""
        config = ReturnThresholdConfig(
            lookaheads=(5,),
            thresholds=(0.01,),
            min_samples=100,
        )
        labeler = ReturnThresholdLabeler(config)
        closes = [100.0] * 50  # 50 < 5 + 100
        results = labeler.generate_all_schemes(closes)

        assert len(results) == 0


class TestReturnThresholdLabelerDistribution:
    """Label distribution verification."""

    def test_distribution_sums_to_one(self) -> None:
        """buy_pct + sell_pct + hold_pct should sum to 1.0."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0 * (1.005 ** i) for i in range(200)]
        result = labeler.label_scheme(closes, lookahead=10, threshold=0.01)

        total_pct = result.buy_pct + result.sell_pct + result.hold_pct
        assert abs(total_pct - 1.0) < 1e-10

    def test_distribution_sums_to_one_mixed(self) -> None:
        """Distribution sums to 1 for a mixed series."""
        labeler = ReturnThresholdLabeler()
        # Oscillating series creates all three label types
        import math
        closes = [100.0 + 5.0 * math.sin(i * 0.3) for i in range(200)]
        result = labeler.label_scheme(closes, lookahead=5, threshold=0.01)

        total_pct = result.buy_pct + result.sell_pct + result.hold_pct
        assert abs(total_pct - 1.0) < 1e-10
        # All three label types should be present in an oscillating series
        assert result.buy_pct > 0
        assert result.sell_pct > 0
        assert result.hold_pct > 0

    def test_distribution_matches_label_counts(self) -> None:
        """Percentages match actual label counts."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0, 102.0, 98.0, 100.0, 103.0, 97.0, 100.0, 101.0, 99.0, 100.5]
        result = labeler.label_scheme(closes, lookahead=2, threshold=0.01)

        total = len(result.labels)
        assert result.buy_pct == pytest.approx(result.labels.count(1) / total)
        assert result.sell_pct == pytest.approx(result.labels.count(2) / total)
        assert result.hold_pct == pytest.approx(result.labels.count(0) / total)


class TestReturnThresholdLabelerEdgeCases:
    """Edge cases and boundary conditions."""

    def test_empty_closes_list(self) -> None:
        """Empty input produces empty labels."""
        labeler = ReturnThresholdLabeler()
        result = labeler.label_scheme([], lookahead=5, threshold=0.01)

        assert result.labels == []
        # With empty labels, total defaults to 1 to avoid division by zero
        assert result.buy_pct == 0.0
        assert result.sell_pct == 0.0
        assert result.hold_pct == 0.0

    def test_single_element(self) -> None:
        """Single price produces no labels (can't look ahead)."""
        labeler = ReturnThresholdLabeler()
        result = labeler.label_scheme([100.0], lookahead=1, threshold=0.01)

        assert result.labels == []

    def test_lookahead_equals_series_length(self) -> None:
        """Lookahead == len(closes) produces no labels."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0, 101.0, 102.0]
        result = labeler.label_scheme(closes, lookahead=3, threshold=0.01)

        assert result.labels == []

    def test_lookahead_exceeds_series_length(self) -> None:
        """Lookahead > len(closes) produces no labels."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0, 101.0]
        result = labeler.label_scheme(closes, lookahead=10, threshold=0.01)

        assert result.labels == []

    def test_zero_threshold_labels_all_non_flat(self) -> None:
        """Threshold=0 labels everything as buy or sell (never hold unless flat)."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0, 101.0, 99.0, 102.0, 98.0]
        result = labeler.label_scheme(closes, lookahead=1, threshold=0.0)

        # i=0: (101-100)/100 = 0.01 >= 0 -> buy
        # i=1: (99-101)/101 = -0.0198 <= 0 -> sell
        # i=2: (102-99)/99 = 0.0303 >= 0 -> buy
        # i=3: (98-102)/102 = -0.0392 <= 0 -> sell
        assert result.labels == [1, 2, 1, 2]
        assert result.hold_pct == 0.0

    def test_exact_threshold_boundary_buy(self) -> None:
        """Return exactly at +threshold -> buy (>= comparison)."""
        labeler = ReturnThresholdLabeler()
        # Return = (101.5 - 100) / 100 = 0.015 exactly
        closes = [100.0, 100.5, 101.5]
        result = labeler.label_scheme(closes, lookahead=2, threshold=0.015)

        assert result.labels[0] == 1  # buy: return == threshold

    def test_exact_threshold_boundary_sell(self) -> None:
        """Return exactly at -threshold -> sell (<= comparison)."""
        labeler = ReturnThresholdLabeler()
        # Return = (98.5 - 100) / 100 = -0.015 exactly
        closes = [100.0, 99.5, 98.5]
        result = labeler.label_scheme(closes, lookahead=2, threshold=0.015)

        assert result.labels[0] == 2  # sell: return == -threshold

    def test_zero_price_entry_produces_hold(self) -> None:
        """A zero-price entry defaults to hold (avoid division by zero)."""
        labeler = ReturnThresholdLabeler()
        closes = [0.0, 100.0, 200.0]
        result = labeler.label_scheme(closes, lookahead=1, threshold=0.01)

        assert result.labels[0] == 0  # hold: zero price -> cannot compute return


class TestReturnThresholdLabelerDetailed:
    """Tests for the label_detailed() method."""

    def test_detailed_labels_match_scheme_labels(self) -> None:
        """label_detailed() and label_scheme() produce consistent labels."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0, 102.0, 98.0, 103.0, 97.0, 101.0]

        scheme_result = labeler.label_scheme(closes, lookahead=2, threshold=0.01)
        detailed_result = labeler.label_detailed(closes, lookahead=2, threshold=0.01)

        assert len(detailed_result) == len(scheme_result.labels)
        for i, detail in enumerate(detailed_result):
            assert detail.label == scheme_result.labels[i]
            assert detail.index == i
            assert detail.lookahead == 2
            assert detail.threshold == 0.01

    def test_detailed_return_pct_correct(self) -> None:
        """Detailed labels contain correct return percentages."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0, 110.0, 90.0]
        detailed = labeler.label_detailed(closes, lookahead=1, threshold=0.01)

        assert len(detailed) == 2
        # i=0: (110-100)/100 = 0.10
        assert detailed[0].return_pct == pytest.approx(0.10)
        assert detailed[0].label == 1  # buy
        # i=1: (90-110)/110 = -0.1818...
        assert detailed[1].return_pct == pytest.approx(-20.0 / 110.0)
        assert detailed[1].label == 2  # sell

    def test_detailed_has_threshold_label_type(self) -> None:
        """Each element is a ThresholdLabel instance."""
        labeler = ReturnThresholdLabeler()
        closes = [100.0, 101.0, 102.0]
        detailed = labeler.label_detailed(closes, lookahead=1, threshold=0.01)

        for item in detailed:
            assert isinstance(item, ThresholdLabel)


class TestReturnThresholdConfig:
    """Configuration dataclass tests."""

    def test_default_config(self) -> None:
        """Default config has expected values."""
        config = ReturnThresholdConfig()
        assert config.lookaheads == (5, 10, 15, 20, 30)
        assert config.thresholds == (0.005, 0.01)
        assert config.min_samples == 100

    def test_custom_config_is_frozen(self) -> None:
        """Config is immutable (frozen dataclass)."""
        config = ReturnThresholdConfig(lookaheads=(3, 7), thresholds=(0.02,))
        with pytest.raises(AttributeError):
            config.min_samples = 50  # type: ignore[misc]

    def test_labeler_uses_custom_config(self) -> None:
        """Labeler respects custom config values."""
        config = ReturnThresholdConfig(
            lookaheads=(3,),
            thresholds=(0.05,),
            min_samples=5,
        )
        labeler = ReturnThresholdLabeler(config)
        # 1% per step, 3-bar lookahead gives ~3% return < 5% threshold
        closes = [100.0 * (1.01 ** i) for i in range(20)]
        results = labeler.generate_all_schemes(closes)

        assert len(results) == 1  # only 1 scheme: (3, 0.05)
        assert results[0].lookahead == 3
        assert results[0].threshold == 0.05
        # 3-bar return ~ 3.03% which is below 5% threshold -> mostly hold
        assert results[0].hold_pct > 0.5
