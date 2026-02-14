"""Pod 8: Simulation & Analysis configuration via ChetakBaseSettings."""

from __future__ import annotations

from chetak_config_common.base import ChetakBaseSettings


class SimulationConfig(ChetakBaseSettings):
    """Backtester + Paper Trading + Scanner configuration."""

    # Database (Pod 1) -- for historical data
    database_url: str = "postgresql+asyncpg://postgres:postgres@timescaledb:5432/trading_db"

    # Redis (Pod 2) -- for live tick streams (paper trading)
    redis_url: str = "redis://redis:6379"
    redis_tick_db: int = 1

    # API server
    api_host: str = "0.0.0.0"
    api_port: int = 8003

    # Backtesting defaults
    default_slippage_pct: float = 0.05
    default_commission_pct: float = 0.03
    max_concurrent_backtests: int = 4

    # Paper trading
    paper_trading_initial_capital: float = 1_000_000.0
    execution_mode: str = "paper"  # "paper" or "live"

    # Scanner
    chartink_api_url: str = "https://chartink.com/screener/process"
    scan_interval_seconds: int = 60

    # Metrics
    metrics_port: int = 8003

    model_config = {"env_prefix": "SIM_", "extra": "ignore"}
