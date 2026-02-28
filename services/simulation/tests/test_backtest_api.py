"""Tests for backtest API wiring — DSN, equity curve, response shape."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from src.main import _make_dsn, create_app


class TestMakeDsn:
    def test_strips_asyncpg_dialect(self):
        url = "postgresql+asyncpg://user:pass@vault:5432/trading_db"
        assert _make_dsn(url) == "postgresql://user:pass@vault:5432/trading_db"

    def test_plain_postgresql_unchanged(self):
        url = "postgresql://user:pass@localhost/db"
        assert _make_dsn(url) == url

    def test_empty_string(self):
        assert _make_dsn("") == ""


@pytest.mark.asyncio
async def test_app_state_dsn_is_set():
    """Lifespan sets app.state.dsn from config.database_url."""
    with patch("src.main.SimulationConfig") as mock_cfg:
        mock_cfg.return_value.database_url = "postgresql+asyncpg://u:p@vault:5432/trading_db"
        mock_cfg.return_value.otlp_endpoint = ""
        mock_cfg.return_value.redis_url = "redis://pulse:6379"
        mock_cfg.return_value.api_host = "0.0.0.0"
        mock_cfg.return_value.api_port = 8003
        app = create_app()

    # Manually invoke the lifespan to verify DSN is set.
    # ASGITransport may not reliably trigger lifespan in all httpx versions.
    lifespan_ctx = app.router.lifespan_context
    async with lifespan_ctx(app):
        assert app.state.dsn == "postgresql://u:p@vault:5432/trading_db"


@pytest.mark.asyncio
async def test_backtest_run_returns_equity_curve():
    """POST /backtest/run response includes equity_curve field."""
    from src.backtesting.engine import BacktestConfig, BacktestResult

    mock_result = BacktestResult(
        config=BacktestConfig(
            strategy_name="ema_crossover",
            strategy_params={},
            symbols=["NSE:RELIANCE-EQ"],
            start_date="2025-06-01",
            end_date="2025-06-05",
        ),
        total_pnl=500.0,
        total_trades=3,
        win_rate=66.7,
        sharpe_ratio=1.2,
        sortino_ratio=1.5,
        max_drawdown=2.0,
        profit_factor=2.5,
        equity_curve=[100000.0, 100200.0, 100100.0, 100500.0],
        elapsed_ms=42.0,
    )

    with patch("src.main.SimulationConfig") as mock_cfg:
        mock_cfg.return_value.database_url = "postgresql://u:p@vault:5432/db"
        mock_cfg.return_value.otlp_endpoint = ""
        mock_cfg.return_value.redis_url = "redis://pulse:6379"
        mock_cfg.return_value.api_host = "0.0.0.0"
        mock_cfg.return_value.api_port = 8003
        app = create_app()

    with patch("src.api.backtest_routes.BacktestEngine") as mock_engine_cls, \
         patch("src.api.backtest_routes._store_result", new_callable=AsyncMock) as mock_store:
        # engine.run() is async — must use AsyncMock so it can be awaited
        mock_engine_cls.return_value.run = AsyncMock(return_value=mock_result)
        mock_store.return_value = None

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post("/backtest/run", json={
                "strategy_type": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2025-06-01",
                "end_date": "2025-06-05",
            })

    assert resp.status_code == 200
    data = resp.json()
    assert "equity_curve" in data
    assert len(data["equity_curve"]) == 4
    # Each entry should have timestamp and equity
    entry = data["equity_curve"][0]
    assert "timestamp" in entry
    assert "equity" in entry
    assert entry["equity"] == 100000.0
