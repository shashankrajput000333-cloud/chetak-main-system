"""Pod 8: Simulation & Analysis entry point.

Starts FastAPI server on :8003 for backtesting, paper trading, and scanner.
Proxied through Pod 5 (Backend API) for the frontend.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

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


def _make_dsn(database_url: str) -> str:
    """Convert SQLAlchemy-style DSN to asyncpg-compatible DSN.

    asyncpg only accepts ``postgresql://`` scheme, not ``postgresql+asyncpg://``.
    """
    return database_url.replace("postgresql+asyncpg://", "postgresql://")


def create_app():
    """Create FastAPI application for simulation service."""
    config = SimulationConfig()

    # OpenTelemetry distributed tracing (empty endpoint = disabled)
    otlp_endpoint = getattr(config, "otlp_endpoint", "")
    if otlp_endpoint:
        configure_tracing(service_name="chetak-simulation", otlp_endpoint=otlp_endpoint)
    instrument_redis()

    @asynccontextmanager
    async def lifespan(app):
        # Set DSN so backtest_routes can create DB connections
        app.state.dsn = _make_dsn(config.database_url)
        logger.info("Arena DSN configured (host=%s)", config.database_url.split("@")[-1].split("/")[0] if "@" in config.database_url else "local")
        yield

    # Use health app as base (provides /health, /ready, /metrics)
    app = health_app
    app.router.lifespan_context = lifespan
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
