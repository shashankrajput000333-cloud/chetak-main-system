"""Simulation Prometheus metrics."""
from prometheus_client import Counter, Gauge, Histogram

BACKTESTS_RUN = Counter("sim_backtests_run_total", "Total backtests executed")
BACKTEST_DURATION = Histogram("sim_backtest_duration_seconds", "Backtest execution time")
PAPER_SESSIONS = Gauge("sim_paper_sessions_active", "Active paper trading sessions")
SCANS_RUN = Counter("sim_scans_run_total", "Stock scans executed")
