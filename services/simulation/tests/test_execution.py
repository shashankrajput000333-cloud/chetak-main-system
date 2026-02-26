"""Tests for smart execution module -- market impact + execution algorithms."""
from __future__ import annotations

import pytest

from src.execution.market_impact import (
    ImpactEstimate,
    SquareRootImpactModel,
    VolumeProfileImpact,
)
from src.execution.smart_executor import (
    ExecutionAlgo,
    ExecutionPlan,
    SmartExecutor,
)


# ── Market Impact Model ─────────────────────────────────────


class TestSquareRootImpactModel:
    def setup_method(self) -> None:
        self.model = SquareRootImpactModel(eta=0.5, gamma=0.6, min_spread_bps=1.0)

    def test_zero_quantity_returns_zero_impact(self) -> None:
        est = self.model.estimate(price=100.0, quantity=0, side="buy")
        assert est.total_bps == 0
        assert est.estimated_fill_price == 100.0

    def test_zero_volume_returns_zero_impact(self) -> None:
        est = self.model.estimate(price=100.0, quantity=100, side="buy", daily_volume=0)
        assert est.total_bps == 0

    def test_buy_side_increases_price(self) -> None:
        est = self.model.estimate(price=2000.0, quantity=1000, side="buy", daily_volume=1_000_000)
        assert est.estimated_fill_price > 2000.0
        assert est.total_bps > 0

    def test_sell_side_decreases_price(self) -> None:
        est = self.model.estimate(price=2000.0, quantity=1000, side="sell", daily_volume=1_000_000)
        assert est.estimated_fill_price < 2000.0
        assert est.total_bps > 0

    def test_larger_order_has_more_impact(self) -> None:
        small = self.model.estimate(price=2000.0, quantity=100, side="buy", daily_volume=1_000_000)
        large = self.model.estimate(price=2000.0, quantity=50_000, side="buy", daily_volume=1_000_000)
        assert large.total_bps > small.total_bps

    def test_impact_breakdown_sums_correctly(self) -> None:
        est = self.model.estimate(price=1500.0, quantity=5000, side="buy", daily_volume=500_000)
        expected_total = est.temporary_bps + est.permanent_bps + est.spread_bps
        assert abs(est.total_bps - expected_total) < 0.1

    def test_temporary_vs_permanent_split(self) -> None:
        est = self.model.estimate(price=1000.0, quantity=10_000, side="buy", daily_volume=1_000_000)
        # gamma=0.6 means 60% temporary, 40% permanent
        raw = est.temporary_bps + est.permanent_bps
        if raw > 0:
            assert abs(est.temporary_bps / raw - 0.6) < 0.01

    def test_participation_rate_with_bar_volume(self) -> None:
        est = self.model.estimate(
            price=1000.0, quantity=500, side="buy",
            daily_volume=1_000_000, bar_volume=50_000,
        )
        assert est.participation_rate == round(500 / 50_000, 4)

    def test_participation_rate_without_bar_volume(self) -> None:
        est = self.model.estimate(
            price=1000.0, quantity=500, side="buy", daily_volume=1_000_000,
        )
        assert est.participation_rate == round(500 / 1_000_000, 6)

    def test_result_is_frozen_dataclass(self) -> None:
        est = self.model.estimate(price=100.0, quantity=100, side="buy")
        with pytest.raises(AttributeError):
            est.total_bps = 999  # type: ignore[misc]


class TestVolumeProfileImpact:
    def setup_method(self) -> None:
        self.model = VolumeProfileImpact()

    def test_volume_profile_sums_to_one(self) -> None:
        total = sum(VolumeProfileImpact.NSE_VOLUME_PROFILE)
        assert abs(total - 1.0) < 0.001

    def test_expected_volume_valid_bucket(self) -> None:
        vol = self.model.expected_volume_at(1_000_000, 0)
        assert vol == 150_000  # 15% of ADV

    def test_expected_volume_invalid_bucket(self) -> None:
        vol = self.model.expected_volume_at(1_200_000, -1)
        assert vol == 100_000  # fallback: ADV / 12

    def test_vwap_slices_sum_to_total(self) -> None:
        slices = self.model.optimal_vwap_slices(10_000, 1_000_000)
        total = sum(qty for _, qty in slices)
        assert total == 10_000

    def test_vwap_slices_proportional_to_profile(self) -> None:
        slices = self.model.optimal_vwap_slices(100_000, 1_000_000)
        # First bucket should have the most (15% of total)
        first_qty = slices[0][1]
        assert first_qty >= 14_000  # ~15% of 100K


# ── Smart Executor ───────────────────────────────────────────


class TestSmartExecutor:
    def setup_method(self) -> None:
        self.executor = SmartExecutor()

    # ── Algorithm selection ──

    def test_select_market_for_tiny_order(self) -> None:
        algo = self.executor.select_algo(quantity=100, daily_volume=1_000_000)
        assert algo == ExecutionAlgo.MARKET

    def test_select_twap_for_small_order(self) -> None:
        # 0.5-2% ADV
        algo = self.executor.select_algo(quantity=10_000, daily_volume=1_000_000)
        assert algo == ExecutionAlgo.TWAP

    def test_select_vwap_for_medium_order(self) -> None:
        # 2-5% ADV
        algo = self.executor.select_algo(quantity=30_000, daily_volume=1_000_000)
        assert algo == ExecutionAlgo.VWAP

    def test_select_iceberg_for_large_order(self) -> None:
        # > 5% ADV
        algo = self.executor.select_algo(quantity=60_000, daily_volume=1_000_000)
        assert algo == ExecutionAlgo.ICEBERG

    def test_select_market_for_zero_volume(self) -> None:
        algo = self.executor.select_algo(quantity=100, daily_volume=0)
        assert algo == ExecutionAlgo.MARKET

    # ── Plan generation ──

    def test_plan_market_single_slice(self) -> None:
        plan = self.executor.plan(quantity=100, daily_volume=1_000_000, algo=ExecutionAlgo.MARKET)
        assert len(plan.slices) == 1
        assert plan.slices[0].quantity == 100
        assert plan.total_sliced == 100

    def test_plan_twap_equal_slices(self) -> None:
        plan = self.executor.plan(quantity=1200, daily_volume=1_000_000, algo=ExecutionAlgo.TWAP)
        assert len(plan.slices) == 12
        assert all(s.quantity == 100 for s in plan.slices)
        assert plan.total_sliced == 1200

    def test_plan_twap_handles_remainder(self) -> None:
        plan = self.executor.plan(quantity=1205, daily_volume=1_000_000, algo=ExecutionAlgo.TWAP)
        assert plan.total_sliced == 1205

    def test_plan_vwap_follows_volume_profile(self) -> None:
        plan = self.executor.plan(quantity=10_000, daily_volume=1_000_000, algo=ExecutionAlgo.VWAP)
        assert plan.total_sliced == 10_000
        assert len(plan.slices) > 1

    def test_plan_iceberg_small_clips(self) -> None:
        plan = self.executor.plan(quantity=10_000, daily_volume=100_000, algo=ExecutionAlgo.ICEBERG)
        assert plan.total_sliced == 10_000
        # Each clip should be ~10% of total
        assert all(s.quantity <= 1001 for s in plan.slices)

    def test_plan_adaptive_auto_selects(self) -> None:
        plan = self.executor.plan(quantity=100, daily_volume=1_000_000, algo=ExecutionAlgo.ADAPTIVE)
        assert plan.algo == ExecutionAlgo.MARKET

    def test_plan_none_algo_auto_selects(self) -> None:
        plan = self.executor.plan(quantity=15_000, daily_volume=1_000_000)
        assert plan.algo == ExecutionAlgo.TWAP

    # ── Fill simulation ──

    def test_simulate_fill_market(self) -> None:
        plan = self.executor.plan(quantity=100, daily_volume=1_000_000, algo=ExecutionAlgo.MARKET)
        result = self.executor.simulate_fill(plan, price=2000.0, side="buy", daily_volume=1_000_000)
        assert result.algo == ExecutionAlgo.MARKET
        assert result.total_quantity == 100
        assert result.vwap_fill_price > 2000.0  # buy side has positive impact

    def test_simulate_fill_twap(self) -> None:
        plan = self.executor.plan(quantity=12_000, daily_volume=1_000_000, algo=ExecutionAlgo.TWAP)
        result = self.executor.simulate_fill(plan, price=1500.0, side="sell", daily_volume=1_000_000)
        assert result.total_quantity == 12_000
        assert len(result.fills) == 12
        assert result.vwap_fill_price < 1500.0  # sell side has negative impact

    def test_simulate_fill_total_impact_positive(self) -> None:
        plan = self.executor.plan(quantity=5_000, daily_volume=1_000_000, algo=ExecutionAlgo.VWAP)
        result = self.executor.simulate_fill(plan, price=1000.0, side="buy", daily_volume=1_000_000)
        assert result.total_impact_bps > 0

    def test_sliced_execution_less_impact_than_market(self) -> None:
        """VWAP/TWAP slicing should produce lower per-slice impact than a single market order."""
        market_plan = self.executor.plan(quantity=30_000, daily_volume=1_000_000, algo=ExecutionAlgo.MARKET)
        vwap_plan = self.executor.plan(quantity=30_000, daily_volume=1_000_000, algo=ExecutionAlgo.VWAP)

        market_result = self.executor.simulate_fill(market_plan, price=1000.0, side="buy", daily_volume=1_000_000)
        vwap_result = self.executor.simulate_fill(vwap_plan, price=1000.0, side="buy", daily_volume=1_000_000)

        # VWAP fills at a better average price than single market order
        assert vwap_result.vwap_fill_price <= market_result.vwap_fill_price
