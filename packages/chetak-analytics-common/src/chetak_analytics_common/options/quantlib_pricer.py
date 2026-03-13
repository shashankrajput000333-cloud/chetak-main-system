"""QuantLib-powered options pricer with pure-Python fallback.

Provides pricing, Greeks, and implied volatility calculation.
Falls back to built-in Black-Scholes when QuantLib is unavailable.

Risk-free rate: 7% (India 10Y G-Sec yield).
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OptionPrice:
    """Result of option pricing."""

    price: float
    delta: float
    gamma: float
    theta: float
    vega: float
    rho: float
    iv: float  # implied volatility if computed


# India 10Y G-Sec yield
RISK_FREE_RATE = 0.07


class QuantLibPricer:
    """Options pricer with QuantLib backend + pure-Python fallback.

    Uses QuantLib's AnalyticEuropeanEngine when available, falls back
    to a pure-Python Black-Scholes model for pricing and Greeks.
    """

    def __init__(self) -> None:
        self._has_quantlib = False
        try:
            import QuantLib  # noqa: F401

            self._has_quantlib = True
            logger.info("QuantLib available — using AnalyticEuropeanEngine")
        except ImportError:
            logger.info(
                "QuantLib not available — using pure-Python Black-Scholes fallback"
            )

    def price(
        self,
        spot: float,
        strike: float,
        expiry_years: float,
        volatility: float,
        is_call: bool = True,
        risk_free_rate: float = RISK_FREE_RATE,
        dividend_yield: float = 0.0,
    ) -> OptionPrice:
        """Price a European option and compute Greeks."""
        if self._has_quantlib:
            return self._price_quantlib(
                spot,
                strike,
                expiry_years,
                volatility,
                is_call,
                risk_free_rate,
                dividend_yield,
            )
        return self._price_bs(
            spot,
            strike,
            expiry_years,
            volatility,
            is_call,
            risk_free_rate,
            dividend_yield,
        )

    def implied_volatility(
        self,
        market_price: float,
        spot: float,
        strike: float,
        expiry_years: float,
        is_call: bool = True,
        risk_free_rate: float = RISK_FREE_RATE,
        dividend_yield: float = 0.0,
    ) -> float:
        """Compute implied volatility from market price."""
        if self._has_quantlib:
            return self._iv_quantlib(
                market_price,
                spot,
                strike,
                expiry_years,
                is_call,
                risk_free_rate,
                dividend_yield,
            )
        return self._iv_bisection(
            market_price,
            spot,
            strike,
            expiry_years,
            is_call,
            risk_free_rate,
            dividend_yield,
        )

    # -- QuantLib backend --

    def _price_quantlib(
        self,
        spot: float,
        strike: float,
        t: float,
        sigma: float,
        is_call: bool,
        r: float,
        q: float,
    ) -> OptionPrice:
        import QuantLib as ql  # noqa: N813

        today = ql.Date.todaysDate()
        ql.Settings.instance().evaluationDate = today
        maturity = today + ql.Period(int(t * 365), ql.Days)

        option_type = ql.Option.Call if is_call else ql.Option.Put
        payoff = ql.PlainVanillaPayoff(option_type, strike)
        exercise = ql.EuropeanExercise(maturity)
        option = ql.VanillaOption(payoff, exercise)

        spot_handle = ql.QuoteHandle(ql.SimpleQuote(spot))
        flat_ts = ql.YieldTermStructureHandle(
            ql.FlatForward(today, r, ql.Actual365Fixed())
        )
        div_ts = ql.YieldTermStructureHandle(
            ql.FlatForward(today, q, ql.Actual365Fixed())
        )
        vol_ts = ql.BlackVolTermStructureHandle(
            ql.BlackConstantVol(today, ql.NullCalendar(), sigma, ql.Actual365Fixed())
        )

        bsm_process = ql.BlackScholesMertonProcess(
            spot_handle, div_ts, flat_ts, vol_ts
        )
        option.setPricingEngine(ql.AnalyticEuropeanEngine(bsm_process))

        return OptionPrice(
            price=option.NPV(),
            delta=option.delta(),
            gamma=option.gamma(),
            theta=option.theta() / 365.0,  # Annualized -> per-day
            vega=option.vega() / 100.0,  # Per 1% vol move
            rho=option.rho() / 100.0,  # Per 1% rate move
            iv=sigma,
        )

    def _iv_quantlib(
        self,
        market_price: float,
        spot: float,
        strike: float,
        t: float,
        is_call: bool,
        r: float,
        q: float,
    ) -> float:
        import QuantLib as ql  # noqa: N813

        today = ql.Date.todaysDate()
        ql.Settings.instance().evaluationDate = today
        maturity = today + ql.Period(int(t * 365), ql.Days)

        option_type = ql.Option.Call if is_call else ql.Option.Put
        payoff = ql.PlainVanillaPayoff(option_type, strike)
        exercise = ql.EuropeanExercise(maturity)
        option = ql.VanillaOption(payoff, exercise)

        spot_handle = ql.QuoteHandle(ql.SimpleQuote(spot))
        flat_ts = ql.YieldTermStructureHandle(
            ql.FlatForward(today, r, ql.Actual365Fixed())
        )
        div_ts = ql.YieldTermStructureHandle(
            ql.FlatForward(today, q, ql.Actual365Fixed())
        )
        vol_ts = ql.BlackVolTermStructureHandle(
            ql.BlackConstantVol(
                today, ql.NullCalendar(), 0.20, ql.Actual365Fixed()
            )
        )

        bsm_process = ql.BlackScholesMertonProcess(
            spot_handle, div_ts, flat_ts, vol_ts
        )
        option.setPricingEngine(ql.AnalyticEuropeanEngine(bsm_process))

        try:
            return option.impliedVolatility(market_price, bsm_process)
        except RuntimeError:
            logger.warning(
                "QuantLib IV solver failed, falling back to bisection"
            )
            return self._iv_bisection(
                market_price, spot, strike, t, is_call, r, q
            )

    # -- Pure Python Black-Scholes fallback --

    @staticmethod
    def _norm_cdf(x: float) -> float:
        """Standard normal CDF using math.erfc."""
        return 0.5 * math.erfc(-x / math.sqrt(2.0))

    @staticmethod
    def _norm_pdf(x: float) -> float:
        """Standard normal PDF."""
        return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)

    def _price_bs(
        self,
        spot: float,
        strike: float,
        t: float,
        sigma: float,
        is_call: bool,
        r: float,
        q: float,
    ) -> OptionPrice:
        """Pure-Python Black-Scholes-Merton pricing + Greeks."""
        if t <= 0 or sigma <= 0:
            intrinsic = (
                max(spot - strike, 0.0) if is_call else max(strike - spot, 0.0)
            )
            delta = 0.0
            if is_call and spot > strike:
                delta = 1.0
            elif not is_call and spot < strike:
                delta = -1.0
            return OptionPrice(
                price=intrinsic,
                delta=delta,
                gamma=0.0,
                theta=0.0,
                vega=0.0,
                rho=0.0,
                iv=sigma,
            )

        sqrt_t = math.sqrt(t)
        d1 = (math.log(spot / strike) + (r - q + 0.5 * sigma**2) * t) / (
            sigma * sqrt_t
        )
        d2 = d1 - sigma * sqrt_t

        exp_qt = math.exp(-q * t)
        exp_rt = math.exp(-r * t)

        if is_call:
            price = spot * exp_qt * self._norm_cdf(d1) - strike * exp_rt * self._norm_cdf(d2)
            delta = exp_qt * self._norm_cdf(d1)
        else:
            price = strike * exp_rt * self._norm_cdf(-d2) - spot * exp_qt * self._norm_cdf(-d1)
            delta = -exp_qt * self._norm_cdf(-d1)

        gamma = exp_qt * self._norm_pdf(d1) / (spot * sigma * sqrt_t)
        vega = spot * exp_qt * self._norm_pdf(d1) * sqrt_t / 100.0  # Per 1% vol
        theta_annual = (
            -spot * exp_qt * self._norm_pdf(d1) * sigma / (2 * sqrt_t)
            - r * strike * exp_rt * (self._norm_cdf(d2) if is_call else self._norm_cdf(-d2))
            + q * spot * exp_qt * (self._norm_cdf(d1) if is_call else self._norm_cdf(-d1))
        )
        theta = theta_annual / 365.0
        rho_val = (
            strike
            * t
            * exp_rt
            * (self._norm_cdf(d2) if is_call else -self._norm_cdf(-d2))
        ) / 100.0

        return OptionPrice(
            price=price,
            delta=delta,
            gamma=gamma,
            theta=theta,
            vega=vega,
            rho=rho_val,
            iv=sigma,
        )

    def _iv_bisection(
        self,
        market_price: float,
        spot: float,
        strike: float,
        t: float,
        is_call: bool,
        r: float,
        q: float,
        tol: float = 1e-6,
        max_iter: int = 100,
    ) -> float:
        """Implied volatility via bisection search."""
        low, high = 0.001, 5.0

        for _ in range(max_iter):
            mid = (low + high) / 2
            result = self._price_bs(spot, strike, t, mid, is_call, r, q)
            if abs(result.price - market_price) < tol:
                return mid
            if result.price < market_price:
                low = mid
            else:
                high = mid

        return (low + high) / 2
