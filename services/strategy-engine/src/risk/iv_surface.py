"""Implied-Volatility Surface builder for options pricing.

Ready for activation when options strategies go live (account >= Rs 15K).
Registered in DI registry as 'iv_surface'. Request via required_deps in
options strategies.
"""
import logging
import time
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import interp1d

from chetak_analytics_common import VectorizedGreeksCalculator

logger = logging.getLogger(__name__)

@dataclass
class OptionStrikePoint:
    strike: float
    call_iv: float = 0.0
    put_iv: float = 0.0
    call_price: float = 0.0
    put_price: float = 0.0
    updated_at: float = 0.0

class VolatilitySurface:
    """Maintains real-time Implied Volatility skew per underlying asset.
    
    Accepts full Option Chain snapshots and builds high-speed interpolation 
    splines to query IV at any arbitrary strike instantly without recomputing.
    """

    def __init__(self, underlying_symbol: str, expiry_date: str, risk_free_rate: float = 0.05):
        self.underlying_symbol = underlying_symbol
        self.expiry_date = expiry_date
        self.risk_free_rate = risk_free_rate

        self._strikes: dict[float, OptionStrikePoint] = {}
        self._underlying_price: float = 0.0

        self._call_iv_spline: interp1d | None = None
        self._put_iv_spline: interp1d | None = None

    def update_underlying_price(self, price: float) -> None:
        """Update the underlying Index/Stock price for BS calculations."""
        self._underlying_price = price

    def update_option_chain(
        self,
        strikes: list[float],
        call_prices: list[float],
        put_prices: list[float],
        time_to_expiry_years: float
    ) -> None:
        """Process a vectorized Option Chain snapshot and rebuild the IV Spline.
        
        Utilizes SIMD vectorization to compute Implied Volatility for hundreds of 
        strikes in <1 millisecond.
        """
        if self._underlying_price <= 0:
            logger.debug("Cannot calculate IV surface without underlying price")
            return

        n = len(strikes)
        if n == 0:
            return

        S_array = np.full(n, self._underlying_price)
        K_array = np.array(strikes)
        T_array = np.full(n, time_to_expiry_years)
        R_array = np.full(n, self.risk_free_rate)

        # Compute IV for all Calls simultaneously
        call_ivs = VectorizedGreeksCalculator.calculate_implied_volatility(
            price=np.array(call_prices),
            flag=np.full(n, 'c'),
            S=S_array,
            K=K_array,
            t=T_array,
            r=R_array
        )

        # Compute IV for all Puts simultaneously
        put_ivs = VectorizedGreeksCalculator.calculate_implied_volatility(
            price=np.array(put_prices),
            flag=np.full(n, 'p'),
            S=S_array,
            K=K_array,
            t=T_array,
            r=R_array
        )

        now = time.time()
        for i, k in enumerate(strikes):
            p = self._strikes.get(k)
            if not p:
                p = OptionStrikePoint(strike=k)
                self._strikes[k] = p

            c_iv = float(call_ivs[i])
            p_iv = float(put_ivs[i])

            p.call_iv = c_iv if not np.isnan(c_iv) else 0.0
            p.put_iv = p_iv if not np.isnan(p_iv) else 0.0
            p.call_price = call_prices[i]
            p.put_price = put_prices[i]
            p.updated_at = now

        self._rebuild_splines()

    def _rebuild_splines(self) -> None:
        """Rebuild interpolation splines for fast O(1) IV queries."""
        sorted_strikes = sorted(self._strikes.keys())
        if len(sorted_strikes) < 3:
            return

        x = np.array(sorted_strikes)
        y_call = np.array([self._strikes[k].call_iv for k in sorted_strikes])
        y_put = np.array([self._strikes[k].put_iv for k in sorted_strikes])

        # Use linear interpolation to prevent over-fitting oscillations
        # (Runge's phenomenon) that occur with cubic splines on sparse financial data.
        self._call_iv_spline = interp1d(x, y_call, kind='linear', fill_value="extrapolate")
        self._put_iv_spline = interp1d(x, y_put, kind='linear', fill_value="extrapolate")

    def get_iv(self, strike: float, flag: str) -> float:
        """Query the IV curve for a specific strike. Interpolates missing strikes."""
        if flag.lower() == 'c':
            if self._call_iv_spline is None:
                return 0.0
            return float(self._call_iv_spline(strike))
        else:
            if self._put_iv_spline is None:
                return 0.0
            return float(self._put_iv_spline(strike))
