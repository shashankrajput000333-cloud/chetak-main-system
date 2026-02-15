"""Black-Scholes model and Greeks calculation for Indian options.

Computes:
  - Option price (call/put)
  - Delta, Gamma, Theta, Vega, Rho
  - Implied Volatility (Newton-Raphson)

Uses annualized values; risk-free rate defaults to Indian RBI repo rate.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(slots=True)
class OptionGreeks:
    """Complete Greeks for an option."""

    price: float  # theoretical option price
    delta: float  # dPrice/dSpot
    gamma: float  # d²Price/dSpot²
    theta: float  # dPrice/dTime (per day)
    vega: float  # dPrice/dVol (per 1% vol change)
    rho: float  # dPrice/dRate (per 1% rate change)
    iv: float = 0.0  # implied volatility (if computed)


class BlackScholesModel:
    """Black-Scholes option pricing model.

    Args:
        risk_free_rate: Annual risk-free rate (default 6.5% for India).
        dividend_yield: Annual continuous dividend yield.
    """

    def __init__(
        self,
        risk_free_rate: float = 0.065,
        dividend_yield: float = 0.0,
    ) -> None:
        self._r = risk_free_rate
        self._q = dividend_yield

    def price(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        volatility: float,
        option_type: str = "CE",
    ) -> float:
        """Calculate theoretical option price.

        Args:
            spot: Current underlying price.
            strike: Strike price.
            time_to_expiry: Time to expiry in years.
            volatility: Annualized volatility (e.g. 0.25 for 25%).
            option_type: 'CE' (call) or 'PE' (put).

        Returns:
            Theoretical option price.
        """
        return self.greeks(spot, strike, time_to_expiry, volatility, option_type).price

    def greeks(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        volatility: float,
        option_type: str = "CE",
    ) -> OptionGreeks:
        """Calculate all Greeks for an option."""
        if time_to_expiry <= 0 or volatility <= 0 or spot <= 0 or strike <= 0:
            intrinsic = max(0, spot - strike) if option_type.upper() == "CE" else max(0, strike - spot)
            return OptionGreeks(price=intrinsic, delta=0, gamma=0, theta=0, vega=0, rho=0)

        S = spot
        K = strike
        T = time_to_expiry
        r = self._r
        q = self._q
        sigma = volatility
        sqrt_T = math.sqrt(T)

        d1 = (math.log(S / K) + (r - q + 0.5 * sigma ** 2) * T) / (sigma * sqrt_T)
        d2 = d1 - sigma * sqrt_T

        nd1 = _norm_cdf(d1)
        nd2 = _norm_cdf(d2)
        npd1 = _norm_pdf(d1)

        is_call = option_type.upper() in ("CE", "CALL", "C")

        if is_call:
            price = S * math.exp(-q * T) * nd1 - K * math.exp(-r * T) * nd2
            delta = math.exp(-q * T) * nd1
            rho = K * T * math.exp(-r * T) * nd2 / 100
        else:
            price = K * math.exp(-r * T) * _norm_cdf(-d2) - S * math.exp(-q * T) * _norm_cdf(-d1)
            delta = math.exp(-q * T) * (nd1 - 1)
            rho = -K * T * math.exp(-r * T) * _norm_cdf(-d2) / 100

        gamma = math.exp(-q * T) * npd1 / (S * sigma * sqrt_T)
        vega = S * math.exp(-q * T) * npd1 * sqrt_T / 100  # per 1% vol
        theta = (
            -(S * sigma * math.exp(-q * T) * npd1) / (2 * sqrt_T)
            - r * K * math.exp(-r * T) * nd2
            + q * S * math.exp(-q * T) * nd1
        ) / 365 if is_call else (
            -(S * sigma * math.exp(-q * T) * npd1) / (2 * sqrt_T)
            + r * K * math.exp(-r * T) * _norm_cdf(-d2)
            - q * S * math.exp(-q * T) * _norm_cdf(-d1)
        ) / 365

        return OptionGreeks(
            price=round(price, 2),
            delta=round(delta, 4),
            gamma=round(gamma, 6),
            theta=round(theta, 2),
            vega=round(vega, 2),
            rho=round(rho, 4),
        )

    def implied_volatility(
        self,
        spot: float,
        strike: float,
        time_to_expiry: float,
        market_price: float,
        option_type: str = "CE",
        max_iterations: int = 100,
        tolerance: float = 1e-6,
    ) -> float:
        """Compute implied volatility via Newton-Raphson method.

        Args:
            spot: Current underlying price.
            strike: Strike price.
            time_to_expiry: Time to expiry in years.
            market_price: Observed market price of the option.
            option_type: 'CE' or 'PE'.

        Returns:
            Implied volatility (annualized).
        """
        if market_price <= 0 or time_to_expiry <= 0:
            return 0.0

        sigma = 0.25  # initial guess
        for _ in range(max_iterations):
            g = self.greeks(spot, strike, time_to_expiry, sigma, option_type)
            diff = g.price - market_price
            if abs(diff) < tolerance:
                return round(sigma, 6)
            vega_100 = g.vega * 100  # vega per 1.0 vol change
            if abs(vega_100) < 1e-10:
                break
            sigma -= diff / vega_100
            sigma = max(0.01, min(5.0, sigma))

        return round(sigma, 6)


# ---------------------------------------------------------------------------
# Standard normal distribution helpers
# ---------------------------------------------------------------------------

def _norm_cdf(x: float) -> float:
    """Cumulative distribution function for standard normal."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    """Probability density function for standard normal."""
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)
