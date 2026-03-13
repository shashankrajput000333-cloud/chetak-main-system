"""Tests for QuantLib pricer with Black-Scholes fallback."""
from __future__ import annotations

import math

import pytest

from chetak_analytics_common.options.quantlib_pricer import (
    RISK_FREE_RATE,
    OptionPrice,
    QuantLibPricer,
)


class TestQuantLibPricer:
    """Test BS pricing and Greeks against known analytical values."""

    def test_call_price_atm(self) -> None:
        """ATM call should be roughly spot * sigma * sqrt(t) * 0.4."""
        pricer = QuantLibPricer()
        result = pricer.price(spot=100, strike=100, expiry_years=1.0, volatility=0.20)
        # BS ATM call ~ 10.45 for S=K=100, sigma=0.20, r=0.07, T=1
        assert 8.0 < result.price < 15.0

    def test_put_price_atm(self) -> None:
        pricer = QuantLibPricer()
        result = pricer.price(
            spot=100, strike=100, expiry_years=1.0, volatility=0.20, is_call=False
        )
        assert result.price > 0

    def test_put_call_parity(self) -> None:
        """C - P = S*exp(-qT) - K*exp(-rT) for European options."""
        pricer = QuantLibPricer()
        S, K, T, sigma, r, q = 100, 100, 1.0, 0.20, 0.07, 0.0
        call = pricer.price(
            S, K, T, sigma, is_call=True, risk_free_rate=r, dividend_yield=q
        )
        put = pricer.price(
            S, K, T, sigma, is_call=False, risk_free_rate=r, dividend_yield=q
        )
        parity = S * math.exp(-q * T) - K * math.exp(-r * T)
        assert call.price - put.price == pytest.approx(parity, abs=0.01)

    def test_call_delta_between_0_and_1(self) -> None:
        pricer = QuantLibPricer()
        result = pricer.price(spot=100, strike=100, expiry_years=1.0, volatility=0.20)
        assert 0.0 < result.delta < 1.0

    def test_put_delta_between_neg1_and_0(self) -> None:
        pricer = QuantLibPricer()
        result = pricer.price(
            spot=100, strike=100, expiry_years=1.0, volatility=0.20, is_call=False
        )
        assert -1.0 < result.delta < 0.0

    def test_gamma_positive(self) -> None:
        pricer = QuantLibPricer()
        result = pricer.price(spot=100, strike=100, expiry_years=1.0, volatility=0.20)
        assert result.gamma > 0

    def test_vega_positive(self) -> None:
        pricer = QuantLibPricer()
        result = pricer.price(spot=100, strike=100, expiry_years=1.0, volatility=0.20)
        assert result.vega > 0

    def test_implied_volatility_roundtrip(self) -> None:
        """Price with known vol, then recover it via IV."""
        pricer = QuantLibPricer()
        known_vol = 0.25
        result = pricer.price(
            spot=100, strike=100, expiry_years=1.0, volatility=known_vol
        )
        recovered_iv = pricer.implied_volatility(
            market_price=result.price,
            spot=100,
            strike=100,
            expiry_years=1.0,
        )
        assert recovered_iv == pytest.approx(known_vol, abs=0.001)

    def test_risk_free_rate_india(self) -> None:
        assert RISK_FREE_RATE == 0.07

    def test_deep_itm_call_near_intrinsic(self) -> None:
        """Deep ITM call price should approach intrinsic value."""
        pricer = QuantLibPricer()
        result = pricer.price(
            spot=150, strike=100, expiry_years=0.01, volatility=0.20
        )
        intrinsic = 50.0
        assert result.price == pytest.approx(intrinsic, abs=1.0)

    def test_expired_option(self) -> None:
        """Expired option returns intrinsic."""
        pricer = QuantLibPricer()
        result = pricer.price(
            spot=110, strike=100, expiry_years=0.0, volatility=0.20
        )
        assert result.price == pytest.approx(10.0, abs=0.01)

    def test_option_price_dataclass(self) -> None:
        """OptionPrice is frozen and has all expected fields."""
        op = OptionPrice(
            price=10.0, delta=0.5, gamma=0.02, theta=-0.05,
            vega=0.15, rho=0.03, iv=0.20,
        )
        assert op.price == 10.0
        assert op.iv == 0.20
        with pytest.raises(AttributeError):
            op.price = 99.0  # type: ignore[misc]

    def test_otm_put_price_positive(self) -> None:
        """OTM put still has time value."""
        pricer = QuantLibPricer()
        result = pricer.price(
            spot=120, strike=100, expiry_years=0.5, volatility=0.30, is_call=False
        )
        assert result.price > 0

    def test_higher_vol_higher_price(self) -> None:
        """Higher volatility should produce higher option price (all else equal)."""
        pricer = QuantLibPricer()
        low_vol = pricer.price(spot=100, strike=100, expiry_years=1.0, volatility=0.10)
        high_vol = pricer.price(spot=100, strike=100, expiry_years=1.0, volatility=0.40)
        assert high_vol.price > low_vol.price

    def test_expired_put_itm(self) -> None:
        """Expired ITM put returns intrinsic."""
        pricer = QuantLibPricer()
        result = pricer.price(
            spot=90, strike=100, expiry_years=0.0, volatility=0.20, is_call=False
        )
        assert result.price == pytest.approx(10.0, abs=0.01)
        assert result.delta == pytest.approx(-1.0)

    def test_expired_otm_call_zero(self) -> None:
        """Expired OTM call is worthless."""
        pricer = QuantLibPricer()
        result = pricer.price(
            spot=90, strike=100, expiry_years=0.0, volatility=0.20
        )
        assert result.price == pytest.approx(0.0, abs=0.01)
        assert result.delta == pytest.approx(0.0)
