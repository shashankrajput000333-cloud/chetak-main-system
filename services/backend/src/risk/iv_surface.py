"""Implied Volatility Surface -- pure math, no infrastructure imports.

Computes IV from option prices using Newton-Raphson on Black-Scholes,
and builds IV grids (strike x expiry) for smile/skew visualization.

Usage::

    iv = implied_volatility(price=15.0, S=100, K=105, T=0.25, r=0.06, option_type="CE")
    surface = build_iv_surface(chain, S=100, r=0.06)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = [
    "implied_volatility",
    "bs_price",
    "bs_greeks",
    "build_iv_surface",
    "IVPoint",
]


def _norm_cdf(x: float) -> float:
    """Standard normal CDF (Abramowitz & Stegun approximation)."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    """Standard normal PDF."""
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def bs_price(
    S: float, K: float, T: float, r: float, sigma: float,
    option_type: str = "CE",
) -> float:
    """Black-Scholes option price.

    Args:
        S: Spot price.
        K: Strike price.
        T: Time to expiry in years.
        r: Risk-free rate (annualized).
        sigma: Volatility (annualized).
        option_type: "CE" for call, "PE" for put.
    """
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        # Intrinsic value at expiry
        if option_type == "CE":
            return max(S - K, 0.0)
        return max(K - S, 0.0)

    d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)

    if option_type == "CE":
        return S * _norm_cdf(d1) - K * math.exp(-r * T) * _norm_cdf(d2)
    else:
        return K * math.exp(-r * T) * _norm_cdf(-d2) - S * _norm_cdf(-d1)


def _bs_vega(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """BS Vega: dPrice/dSigma."""
    if T <= 0 or sigma <= 0:
        return 0.0
    d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
    return S * _norm_pdf(d1) * math.sqrt(T)


def implied_volatility(
    price: float, S: float, K: float, T: float, r: float,
    option_type: str = "CE",
    max_iter: int = 50,
    tol: float = 1e-6,
) -> float:
    """Compute implied volatility via Newton-Raphson.

    Args:
        price: Market option price.
        S: Spot price.
        K: Strike price.
        T: Time to expiry in years.
        r: Risk-free rate.
        option_type: "CE" or "PE".

    Returns:
        Implied volatility (annualized), or 0.0 if convergence fails.
    """
    if price <= 0 or T <= 0 or S <= 0 or K <= 0:
        return 0.0

    # Initial guess using Brenner-Subrahmanyam approximation
    sigma = math.sqrt(2.0 * math.pi / T) * (price / S)
    sigma = max(0.01, min(sigma, 5.0))

    for _ in range(max_iter):
        bs = bs_price(S, K, T, r, sigma, option_type)
        vega = _bs_vega(S, K, T, r, sigma)

        if vega < 1e-12:
            break

        diff = bs - price
        if abs(diff) < tol:
            return sigma

        sigma -= diff / vega
        sigma = max(0.001, min(sigma, 10.0))

    return sigma if abs(bs_price(S, K, T, r, sigma, option_type) - price) < price * 0.05 else 0.0


def bs_greeks(
    S: float, K: float, T: float, r: float, sigma: float,
    option_type: str = "CE",
) -> dict[str, float]:
    """Compute BS Greeks: delta, gamma, theta, vega, rho."""
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return {"delta": 0, "gamma": 0, "theta": 0, "vega": 0, "rho": 0}

    sqrt_T = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * sqrt_T)
    d2 = d1 - sigma * sqrt_T

    pdf_d1 = _norm_pdf(d1)
    exp_rT = math.exp(-r * T)

    if option_type == "CE":
        delta = _norm_cdf(d1)
        theta = (
            -S * pdf_d1 * sigma / (2 * sqrt_T)
            - r * K * exp_rT * _norm_cdf(d2)
        ) / 365.0
        rho = K * T * exp_rT * _norm_cdf(d2) / 100.0
    else:
        delta = _norm_cdf(d1) - 1.0
        theta = (
            -S * pdf_d1 * sigma / (2 * sqrt_T)
            + r * K * exp_rT * _norm_cdf(-d2)
        ) / 365.0
        rho = -K * T * exp_rT * _norm_cdf(-d2) / 100.0

    gamma = pdf_d1 / (S * sigma * sqrt_T)
    vega = S * pdf_d1 * sqrt_T / 100.0

    return {
        "delta": round(delta, 4),
        "gamma": round(gamma, 6),
        "theta": round(theta, 4),
        "vega": round(vega, 4),
        "rho": round(rho, 4),
    }


@dataclass(slots=True)
class IVPoint:
    """Single point on the IV surface."""
    strike: float
    expiry_days: int
    iv: float
    option_type: str  # CE or PE


def build_iv_surface(
    chain: list[dict],
    spot: float,
    risk_free_rate: float = 0.06,
) -> list[IVPoint]:
    """Build IV surface from option chain data.

    Args:
        chain: List of dicts with keys: strike, expiry_days, price, option_type.
        spot: Current underlying spot price.
        risk_free_rate: Annual risk-free rate.

    Returns:
        List of IVPoint with computed implied volatilities.
    """
    surface: list[IVPoint] = []
    for opt in chain:
        strike = float(opt.get("strike", 0))
        expiry_days = int(opt.get("expiry_days", 0))
        price = float(opt.get("price", 0))
        opt_type = str(opt.get("option_type", "CE"))

        if strike <= 0 or expiry_days <= 0 or price <= 0:
            continue

        T = expiry_days / 365.0
        iv = implied_volatility(price, spot, strike, T, risk_free_rate, opt_type)

        if iv > 0:
            surface.append(IVPoint(
                strike=strike,
                expiry_days=expiry_days,
                iv=round(iv, 4),
                option_type=opt_type,
            ))

    return surface
