"""Pod 8: Simulation & Analysis entry point.

Starts FastAPI server on :8003 for backtesting, paper trading, and scanner.
Proxied through Pod 5 (Backend API) for the frontend.
"""

from __future__ import annotations

import logging

import uvicorn

from chetak_config_common.tracing import configure_tracing, instrument_fastapi, instrument_redis

from . import metrics as _metrics  # noqa: F401 - register Prometheus collectors
from .api.backtest_routes import router as backtest_router
from .api.monte_carlo_routes import router as mc_router
from .api.paper_trading_routes import router as paper_router
from .api.scanner_routes import router as scanner_router
from .config import SimulationConfig
from .health import app as health_app

logger = logging.getLogger(__name__)


def create_app():
    """Create FastAPI application for simulation service."""
    config = SimulationConfig()

    # OpenTelemetry distributed tracing (empty endpoint = disabled)
    otlp_endpoint = getattr(config, "otlp_endpoint", "")
    if otlp_endpoint:
        configure_tracing(service_name="chetak-simulation", otlp_endpoint=otlp_endpoint)
    instrument_redis()

    # Use health app as base (provides /health, /ready, /metrics)
    app = health_app
    app.title = "Chetak Simulation Service"
    app.version = "1.0.0"
    app.description = "Backtesting, Paper Trading, and Scanner (Pod 8)"

    app.include_router(backtest_router)
    app.include_router(mc_router)
    app.include_router(paper_router)
    app.include_router(scanner_router)

    # Auto-instrument FastAPI with OTel
    instrument_fastapi(app)

    return app


if __name__ == "__main__":
    config = SimulationConfig()
    app = create_app()
    uvicorn.run(app, host=config.api_host, port=config.api_port)
