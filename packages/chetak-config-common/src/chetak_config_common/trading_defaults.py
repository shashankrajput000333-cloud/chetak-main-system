"""Centralized trading defaults for the Chetak Trading Platform.

All capital, threshold, and symbol defaults are defined here.
Services MUST import ``TRADING_DEFAULTS`` instead of hardcoding values.

Usage::

    from chetak_config_common.trading_defaults import TRADING_DEFAULTS

    capital = TRADING_DEFAULTS.paper_capital       # 20_000.0
    symbols = TRADING_DEFAULTS.default_symbols     # ("NSE:NIFTY50", ...)
    floor   = TRADING_DEFAULTS.ml_penalty_floor    # 0.5
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TradingDefaults:
    """Immutable container for platform-wide trading defaults.

    All values are conservative for a Rs 20K intraday-equity account.
    Override via env-var-backed config (``EngineConfig``, etc.) at runtime.
    """

    # ── Capital ──────────────────────────────────────────────────────
    paper_capital: float = 20_000.0
    backtest_capital: float = 1_000_000.0
    default_risk_budget: float = 5_000.0
    max_stock_price: float = 4_000.0  # MIS with 20% margin on Rs 20K

    # ── ML thresholds ────────────────────────────────────────────────
    ml_penalty_floor: float = 0.5
    l1_alpha_threshold: float = 0.3
    ml_confidence_threshold: float = 0.6

    # ── Symbols ──────────────────────────────────────────────────────
    default_symbols: tuple[str, ...] = (
        "NSE:NIFTY50",
        "NSE:NIFTYBANK",
        "NSE:RELIANCE",
        "NSE:TCS",
        "NSE:INFY",
        "NSE:HDFCBANK",
        "NSE:ICICIBANK",
        "NSE:SBIN",
        "NSE:BHARTIARTL",
        "NSE:ITC",
    )
    benchmark_symbols: tuple[str, ...] = ("NSE:NIFTY50", "NSE:NIFTYBANK")

    # ── Buffers ──────────────────────────────────────────────────────
    warmup_candles: int = 200
    anomaly_warmup_ticks: int = 500


TRADING_DEFAULTS = TradingDefaults()
