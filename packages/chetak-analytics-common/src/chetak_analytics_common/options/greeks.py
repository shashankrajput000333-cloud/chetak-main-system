from __future__ import annotations

import numpy as np
import pandas as pd
from typing import TypedDict, Union, Literal

# py_vollib_vectorized is imported lazily inside methods — it monkey-patches
# py_vollib's BSM functions to use SIMD vectorization.  Importing at module
# level crashes any test suite where the optional dep is not installed.

# Type aliases for vectorized inputs
Vector = Union[np.ndarray, pd.Series, list[float], float]

class GreeksResult(TypedDict):
    delta: np.ndarray
    gamma: np.ndarray
    theta: np.ndarray
    vega: np.ndarray
    rho: np.ndarray
    price: np.ndarray
    iv: np.ndarray

class VectorizedGreeksCalculator:
    """Computes Option Greeks and Implied Volatility using SIMD Vectorization.
    
    This class leverages `py_vollib_vectorized` to perform Black-Scholes 
    calculations across an entire Option Chain simultaneously, avoiding 
    costly Python `for` loops.
    """

    @staticmethod
    def calculate_greeks(
        flag: Vector,  # 'c' for Call, 'p' for Put. Can be an array of strings.
        S: Vector,     # Underlying price
        K: Vector,     # Strike price
        t: Vector,     # Time to expiration (years)
        r: Vector,     # Risk-free interest rate
        sigma: Vector, # Implied volatility
        q: Vector = 0.0 # Dividend yield
    ) -> GreeksResult:
        """Calculate the theoretical price and all Greeks for a vector of options.
        
        Using py_vollib_vectorized natively overrides py_vollib's black_scholes 
        to execute in C via NumPy.
        """
        import py_vollib_vectorized  # noqa: F401 — monkey-patches py_vollib for SIMD
        import py_vollib.black_scholes_merton.implied_volatility as iv_lib
        import py_vollib.black_scholes_merton.greeks.analytical as greeks_lib
        from py_vollib.black_scholes_merton import black_scholes_merton
        
        # Calculate theoretical options price
        prices = black_scholes_merton(flag, S, K, t, r, sigma, q, return_as='numpy')
        
        # Calculate Greeks natively using the vectorized monkeys patched functions
        delta = greeks_lib.delta(flag, S, K, t, r, sigma, q, return_as='numpy')
        gamma = greeks_lib.gamma(flag, S, K, t, r, sigma, q, return_as='numpy')
        theta = greeks_lib.theta(flag, S, K, t, r, sigma, q, return_as='numpy')
        vega = greeks_lib.vega(flag, S, K, t, r, sigma, q, return_as='numpy')
        rho = greeks_lib.rho(flag, S, K, t, r, sigma, q, return_as='numpy')

        return {
            "delta": delta,
            "gamma": gamma,
            "theta": theta,
            "vega": vega,
            "rho": rho,
            "price": prices,
            "iv": np.asarray(sigma)
        }

    @staticmethod
    def calculate_implied_volatility(
        price: Vector, 
        flag: Vector, 
        S: Vector, 
        K: Vector, 
        t: Vector, 
        r: Vector, 
        q: Vector = 0.0
    ) -> np.ndarray:
        """Calculate Implied Volatility for a vector of options using market price."""
        import py_vollib_vectorized  # noqa: F401 — monkey-patches py_vollib for SIMD
        from py_vollib.black_scholes_merton.implied_volatility import implied_volatility
        
        return implied_volatility(price, flag, S, K, t, r, q, return_as='numpy')
