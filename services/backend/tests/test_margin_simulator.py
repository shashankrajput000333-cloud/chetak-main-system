"""Tests for MarginSimulator with FundsCache and segment-aware rates."""
from __future__ import annotations

from decimal import Decimal

import pytest
from chetak_models.enums import OrderSide, ProductType
from chetak_models.order import OrderRequest

from src.oms.funds_cache import FundsCache
from src.oms.risk.margin_simulator import MarginSimulator


def _make_request(
    symbol: str = "NSE:RELIANCE",
    side: OrderSide = OrderSide.BUY,
    quantity: int = 10,
    price: Decimal = Decimal("2500.00"),
    product_type: ProductType = ProductType.MIS,
) -> OrderRequest:
    return OrderRequest(
        strategy_id="test_strat",
        symbol=symbol,
        side=side,
        quantity=quantity,
        price=price,
        product_type=product_type,
    )


class TestFundsCacheWiring:
    """DIP: MarginSimulator uses injected FundsCache for capital limits."""

    def test_uses_funds_cache_available_capital(self) -> None:
        cache = FundsCache(default_capital=100_000.0)
        cache.update(150_000.0, 20_000.0, 170_000.0)
        sim = MarginSimulator(funds_cache=cache, margin_utilization_pct=Decimal("0.80"))
        assert sim.max_margin == Decimal("120000.0")

    def test_funds_cache_default_when_not_updated(self) -> None:
        cache = FundsCache(default_capital=2_000_000.0)
        sim = MarginSimulator(funds_cache=cache)
        assert sim.max_margin == Decimal("1600000.0")

    def test_no_funds_cache_uses_hardcoded_default(self) -> None:
        sim = MarginSimulator()
        assert sim.max_margin == Decimal("2000000.0")

    def test_max_margin_updates_dynamically(self) -> None:
        cache = FundsCache(default_capital=100_000.0)
        sim = MarginSimulator(funds_cache=cache)
        assert sim.max_margin == Decimal("80000.0")
        cache.update(200_000.0, 0.0, 200_000.0)
        assert sim.max_margin == Decimal("160000.0")


class TestEquityMarginCheck:
    """Equity orders get capital adequacy check based on product type."""

    @pytest.mark.asyncio
    async def test_equity_cnc_full_value(self) -> None:
        """CNC (delivery) = 100% of order value."""
        sim = MarginSimulator()
        result = await sim.simulate_trade(
            _make_request(
                symbol="NSE:RELIANCE",
                price=Decimal("2500"),
                quantity=10,
                product_type=ProductType.CNC,
            ),
        )
        assert result.margin_span == Decimal("25000.00")

    @pytest.mark.asyncio
    async def test_equity_mis_leveraged(self) -> None:
        """MIS (intraday) = 20% of order value."""
        sim = MarginSimulator()
        result = await sim.simulate_trade(
            _make_request(
                symbol="NSE:RELIANCE",
                price=Decimal("2500"),
                quantity=10,
                product_type=ProductType.MIS,
            ),
        )
        assert result.margin_span == Decimal("5000.00")

    @pytest.mark.asyncio
    async def test_equity_no_greeks(self) -> None:
        """Equity orders must NOT affect portfolio Greeks."""
        sim = MarginSimulator()
        result = await sim.simulate_trade(
            _make_request(symbol="NSE:TCS", price=Decimal("3500"), quantity=5),
        )
        assert result.net_delta == 0.0
        assert result.net_gamma == 0.0


class TestDerivativeMarginCheck:
    """Derivatives use segment-specific rates with Greek simulation."""

    @pytest.mark.asyncio
    async def test_options_nrml_margin(self) -> None:
        sim = MarginSimulator()
        result = await sim.simulate_trade(
            _make_request(
                symbol="NSE:NIFTY25MAR25000CE",
                price=Decimal("200"),
                quantity=50,
                product_type=ProductType.NRML,
            ),
        )
        # OPT+NRML = 15% -> 200 * 50 * 0.15 = 1500
        assert result.margin_span == Decimal("1500.00")

    @pytest.mark.asyncio
    async def test_futures_nrml_margin(self) -> None:
        sim = MarginSimulator()
        result = await sim.simulate_trade(
            _make_request(
                symbol="NSE:NIFTY25MARFUT",
                price=Decimal("25000"),
                quantity=1,
                product_type=ProductType.NRML,
            ),
        )
        # FO+NRML = 15% -> 25000 * 1 * 0.15 = 3750
        assert result.margin_span == Decimal("3750.00")

    @pytest.mark.asyncio
    async def test_derivatives_have_greeks(self) -> None:
        sim = MarginSimulator()
        result = await sim.simulate_trade(
            _make_request(
                symbol="NSE:NIFTY25MAR25000CE",
                price=Decimal("200"),
                quantity=50,
            ),
        )
        assert result.net_delta != 0.0


class TestDefenseBehavior:
    """Fail-closed behavior and edge cases."""

    @pytest.mark.asyncio
    async def test_hedged_position_reduces_margin(self) -> None:
        sim = MarginSimulator()
        # Long 50 calls at this strike
        sim.update_position("NSE:NIFTY25MAR25000CE", 50, 200.0)
        # Sell 50 puts at SAME underlying prefix -> spread detected
        result = await sim.simulate_trade(
            _make_request(
                symbol="NSE:NIFTY25MAR25000PE",
                side=OrderSide.SELL,
                price=Decimal("100"),
                quantity=50,
            ),
        )
        # Naked OPT+MIS = 100*50*0.15 = 750; hedged -> *0.10 = 75
        assert result.margin_span == Decimal("75.00")

    @pytest.mark.asyncio
    async def test_zero_price_zero_margin(self) -> None:
        sim = MarginSimulator()
        result = await sim.simulate_trade(
            _make_request(price=Decimal("0"), quantity=10),
        )
        assert result.margin_span == Decimal("0")

    def test_max_portfolio_delta_configurable(self) -> None:
        sim = MarginSimulator(max_portfolio_delta=5000.0)
        assert sim.max_portfolio_delta == 5000.0
