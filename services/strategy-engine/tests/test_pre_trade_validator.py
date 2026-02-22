"""Tests for PreTradeValidator -- Layer 1 risk checks."""
from __future__ import annotations

import time
from decimal import Decimal

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.risk.pre_trade_validator import PreTradeValidator

D = Decimal


@pytest.fixture
def validator():
    return PreTradeValidator(
        max_position_size=100,
        max_order_value=500_000,
        max_price_deviation_pct=5.0,
        max_exposure=2_000_000,
        duplicate_window_ms=1_000,
    )


@pytest.fixture
def sample_order():
    return OrderRequest(
        strategy_id="strat-1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        price=D("2500"),
        order_type=OrderType.LIMIT,
    )


class TestQuantityCheck:
    def test_zero_quantity_rejected(self, validator):
        order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=0,
            price=D("2500"),
            order_type=OrderType.LIMIT,
        )
        result = validator.validate(order, 0, 0, 2500.0)
        assert not result.approved
        assert result.check_name == "quantity"

    def test_negative_quantity_rejected(self, validator):
        order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=-5,
            price=D("2500"),
            order_type=OrderType.LIMIT,
        )
        result = validator.validate(order, 0, 0, 2500.0)
        assert not result.approved
        assert result.check_name == "quantity"

    def test_valid_quantity_passes(self, validator, sample_order):
        result = validator.validate(sample_order, 0, 0, 2500.0)
        assert result.approved


class TestPositionSizeCheck:
    def test_within_limits(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=50,
            current_exposure=100_000,
            last_traded_price=2500.0,
        )
        assert result.approved

    def test_exceeds_limit(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=95,
            current_exposure=100_000,
            last_traded_price=2500.0,
        )
        assert not result.approved
        assert result.check_name == "position_size"


class TestOrderValueCheck:
    def test_within_limits(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=2500.0,
        )
        assert result.approved

    def test_exceeds_limit(self, validator):
        big_order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=100,
            price=D("10000"),
            order_type=OrderType.LIMIT,
        )
        result = validator.validate(
            big_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=10_000.0,
        )
        assert not result.approved
        assert result.check_name == "order_value"


class TestPriceDeviationCheck:
    def test_within_tolerance(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=2510.0,
        )
        assert result.approved

    def test_exceeds_tolerance(self, validator):
        order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=10,
            price=D("3000"),
            order_type=OrderType.LIMIT,
        )
        result = validator.validate(
            order,
            current_position=0,
            current_exposure=0,
            last_traded_price=2500.0,
        )
        assert not result.approved
        assert result.check_name == "price_deviation"

    def test_zero_ltp_passes(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=0,
        )
        assert result.approved


class TestExposureCheck:
    def test_within_limits(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=2500.0,
        )
        assert result.approved

    def test_exceeds_exposure(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=0,
            current_exposure=1_990_000,
            last_traded_price=2500.0,
        )
        assert not result.approved
        assert result.check_name == "exposure"


class TestDuplicateCheck:
    def test_first_order_passes(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=2500.0,
        )
        assert result.approved

    def test_rapid_duplicate_rejected(self, validator, sample_order):
        validator.validate(
            sample_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=2500.0,
        )
        result = validator.validate(
            sample_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=2500.0,
        )
        assert not result.approved
        assert result.check_name == "duplicate"


class TestAllPassedResult:
    def test_all_checks_pass(self, validator, sample_order):
        result = validator.validate(
            sample_order,
            current_position=0,
            current_exposure=0,
            last_traded_price=2500.0,
        )
        assert result.approved
        assert result.check_name == "all_passed"
