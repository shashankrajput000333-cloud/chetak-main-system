"""Tests for StressTestEngine -- TDD: historical replay, synthetic shocks, batch, empty data."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from src.backtesting.engine import BacktestConfig, BacktestResult, Trade

# ---------------------------------------------------------------------------
# Helper: build a mock BacktestResult for engine.run() return values
# ---------------------------------------------------------------------------

def _make_backtest_result(
    total_pnl: float = -50_000.0,
    max_drawdown: float = 12.5,
    total_trades: int = 10,
    equity_curve: list[float] | None = None,
    trades: list[Trade] | None = None,
) -> BacktestResult:
    if equity_curve is None:
        equity_curve = [1_000_000.0, 980_000.0, 960_000.0, 950_000.0, 970_000.0]
    if trades is None:
        trades = [
            Trade(
                entry_time=1000, exit_time=2000, symbol="NSE:RELIANCE-EQ",
                side="BUY", quantity=10, entry_price=2000.0, exit_price=1900.0,
                pnl=-1100.0, gross_pnl=-1000.0, commission=100.0, slippage=0.05,
                hold_bars=5,
            ),
            Trade(
                entry_time=3000, exit_time=4000, symbol="NSE:RELIANCE-EQ",
                side="BUY", quantity=10, entry_price=1900.0, exit_price=2050.0,
                pnl=1400.0, gross_pnl=1500.0, commission=100.0, slippage=0.05,
                hold_bars=8,
            ),
        ]
    return BacktestResult(
        config=BacktestConfig(
            strategy_name="ema_crossover",
            strategy_params={"fast_period": 9},
            symbols=["NSE:RELIANCE-EQ"],
            start_date="2020-03-01",
            end_date="2020-03-31",
        ),
        total_pnl=total_pnl,
        max_drawdown=max_drawdown,
        total_trades=total_trades,
        equity_curve=equity_curve,
        trades=trades,
    )


# ===========================================================================
# Test 1: Historical replay -- runs BacktestEngine over COVID crash dates
# ===========================================================================

@pytest.mark.asyncio
async def test_historical_replay_covid_crash():
    """StressTestEngine replays COVID crash scenario via BacktestEngine."""
    from src.backtesting.stress_test import (
        CRISIS_SCENARIOS,
        StressTestConfig,
        StressTestEngine,
    )

    mock_result = _make_backtest_result(total_pnl=-80_000.0, max_drawdown=18.5)

    engine = StressTestEngine(dsn="")
    config = StressTestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9},
        symbols=["NSE:RELIANCE-EQ"],
        scenarios=["covid_crash"],
    )

    with patch.object(engine, "_run_backtest", new_callable=AsyncMock, return_value=mock_result):
        result = await engine.run(config)

    assert len(result.scenarios) == 1
    sc = result.scenarios[0]
    assert sc.scenario_name == "covid_crash"
    assert sc.scenario_type == "historical"
    assert sc.max_drawdown == 18.5
    assert sc.total_pnl == -80_000.0
    assert "covid" in sc.description.lower() or "COVID" in sc.description

    # Verify crisis dates are in the known dict
    assert "covid_crash" in CRISIS_SCENARIOS
    assert CRISIS_SCENARIOS["covid_crash"]["start"] == "2020-03-01"


# ===========================================================================
# Test 2: Synthetic price drop shock
# ===========================================================================

@pytest.mark.asyncio
async def test_synthetic_price_drop_shock():
    """Synthetic scenario: apply a 30% price drop then run backtest."""
    from src.backtesting.stress_test import (
        StressTestConfig,
        StressTestEngine,
        SyntheticShock,
    )

    mock_result = _make_backtest_result(total_pnl=-150_000.0, max_drawdown=30.0)

    engine = StressTestEngine(dsn="")
    shock = SyntheticShock(
        name="30pct_crash",
        shock_type="price_drop",
        description="Synthetic 30% price drop",
        params={"drop_pct": 0.30},
    )
    config = StressTestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9},
        symbols=["NSE:RELIANCE-EQ"],
        synthetic_shocks=[shock],
        base_start_date="2025-01-01",
        base_end_date="2025-01-31",
    )

    with patch.object(engine, "_run_backtest", new_callable=AsyncMock, return_value=mock_result):
        result = await engine.run(config)

    assert len(result.scenarios) == 1
    sc = result.scenarios[0]
    assert sc.scenario_name == "30pct_crash"
    assert sc.scenario_type == "synthetic"
    assert sc.max_drawdown == 30.0
    assert sc.total_pnl == -150_000.0


# ===========================================================================
# Test 3: Volatility spike synthetic shock
# ===========================================================================

@pytest.mark.asyncio
async def test_synthetic_volatility_spike():
    """Synthetic scenario: volatility multiplied by 3x."""
    from src.backtesting.stress_test import (
        StressTestConfig,
        StressTestEngine,
        SyntheticShock,
    )

    mock_result = _make_backtest_result(total_pnl=-60_000.0, max_drawdown=15.0)

    engine = StressTestEngine(dsn="")
    shock = SyntheticShock(
        name="vol_spike_3x",
        shock_type="volatility_spike",
        description="3x volatility spike",
        params={"vol_multiplier": 3.0},
    )
    config = StressTestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9},
        symbols=["NSE:RELIANCE-EQ"],
        synthetic_shocks=[shock],
        base_start_date="2025-01-01",
        base_end_date="2025-01-31",
    )

    with patch.object(engine, "_run_backtest", new_callable=AsyncMock, return_value=mock_result):
        result = await engine.run(config)

    assert len(result.scenarios) == 1
    sc = result.scenarios[0]
    assert sc.scenario_name == "vol_spike_3x"
    assert sc.scenario_type == "synthetic"
    assert sc.max_drawdown == 15.0


# ===========================================================================
# Test 4: Multi-scenario batch (historical + synthetic combined)
# ===========================================================================

@pytest.mark.asyncio
async def test_multi_scenario_batch():
    """Run multiple scenarios in a single stress test."""
    from src.backtesting.stress_test import (
        StressTestConfig,
        StressTestEngine,
        SyntheticShock,
    )

    results_map = {
        "covid_crash": _make_backtest_result(total_pnl=-80_000.0, max_drawdown=18.5),
        "demonetization": _make_backtest_result(total_pnl=-40_000.0, max_drawdown=10.0),
        "liquidity_drain": _make_backtest_result(total_pnl=-120_000.0, max_drawdown=25.0),
    }
    call_count = {"n": 0}
    call_order = ["covid_crash", "demonetization", "liquidity_drain"]

    async def _mock_run_backtest(*args, **kwargs):
        name = call_order[call_count["n"]]
        call_count["n"] += 1
        return results_map[name]

    shock = SyntheticShock(
        name="liquidity_drain",
        shock_type="liquidity_drain",
        description="80% volume drain",
        params={"drain_pct": 0.80},
    )
    config = StressTestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9},
        symbols=["NSE:RELIANCE-EQ"],
        scenarios=["covid_crash", "demonetization"],
        synthetic_shocks=[shock],
        base_start_date="2025-01-01",
        base_end_date="2025-01-31",
    )

    engine = StressTestEngine(dsn="")
    with patch.object(engine, "_run_backtest", side_effect=_mock_run_backtest):
        result = await engine.run(config)

    assert len(result.scenarios) == 3
    assert result.strategy_name == "ema_crossover"

    # Worst scenario should be the one with highest drawdown
    assert result.worst_scenario == "liquidity_drain"
    assert result.aggregate_max_drawdown == 25.0
    assert result.elapsed_ms >= 0


# ===========================================================================
# Test 5: Empty data handling -- no scenarios requested
# ===========================================================================

@pytest.mark.asyncio
async def test_empty_scenarios():
    """StressTestEngine returns empty result when no scenarios provided."""
    from src.backtesting.stress_test import StressTestConfig, StressTestEngine

    engine = StressTestEngine(dsn="")
    config = StressTestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9},
        symbols=["NSE:RELIANCE-EQ"],
        scenarios=[],
        synthetic_shocks=[],
    )

    result = await engine.run(config)

    assert result.scenarios == []
    assert result.worst_scenario == ""
    assert result.aggregate_max_drawdown == 0.0
    assert result.strategy_name == "ema_crossover"
    assert result.elapsed_ms >= 0


# ===========================================================================
# Test 6: Worst trade PnL and recovery bars computed correctly
# ===========================================================================

@pytest.mark.asyncio
async def test_scenario_result_worst_trade_and_recovery():
    """ScenarioResult captures worst_trade_pnl and recovery_bars from equity curve."""
    from src.backtesting.stress_test import (
        StressTestConfig,
        StressTestEngine,
    )

    trades = [
        Trade(
            entry_time=1000, exit_time=2000, symbol="NSE:RELIANCE-EQ",
            side="BUY", quantity=10, entry_price=2000.0, exit_price=1800.0,
            pnl=-2100.0, gross_pnl=-2000.0, commission=100.0, slippage=0.05,
            hold_bars=5,
        ),
        Trade(
            entry_time=3000, exit_time=4000, symbol="NSE:RELIANCE-EQ",
            side="BUY", quantity=10, entry_price=1800.0, exit_price=1850.0,
            pnl=400.0, gross_pnl=500.0, commission=100.0, slippage=0.05,
            hold_bars=3,
        ),
    ]
    # Equity: drops then recovers after bar 4
    equity = [1_000_000.0, 990_000.0, 980_000.0, 970_000.0, 985_000.0, 1_000_000.0]
    mock_result = _make_backtest_result(
        total_pnl=-50_000.0,
        max_drawdown=3.0,
        total_trades=2,
        equity_curve=equity,
        trades=trades,
    )

    engine = StressTestEngine(dsn="")
    config = StressTestConfig(
        strategy_name="ema_crossover",
        strategy_params={"fast_period": 9},
        symbols=["NSE:RELIANCE-EQ"],
        scenarios=["covid_crash"],
    )

    with patch.object(engine, "_run_backtest", new_callable=AsyncMock, return_value=mock_result):
        result = await engine.run(config)

    sc = result.scenarios[0]
    assert sc.worst_trade_pnl == -2100.0
    # Recovery bars: peak at index 0 (1M), trough at index 3 (970k), recovery at index 5 (1M) = 5 bars
    assert sc.recovery_bars >= 3  # at minimum, time from trough to recovery


# ===========================================================================
# Test 7: API route POST /backtest/stress
# ===========================================================================

@pytest.mark.asyncio
async def test_stress_test_api_route():
    """POST /backtest/stress returns scenario results."""
    from src.backtesting.stress_test import ScenarioResult, StressTestResult

    mock_stress_result = StressTestResult(
        strategy_name="ema_crossover",
        scenarios=[
            ScenarioResult(
                scenario_name="covid_crash",
                scenario_type="historical",
                description="COVID-19 market crash",
                max_drawdown=18.5,
                max_drawdown_pct=18.5,
                recovery_bars=20,
                total_pnl=-80_000.0,
                total_trades=10,
                worst_trade_pnl=-5000.0,
            ),
        ],
        worst_scenario="covid_crash",
        aggregate_max_drawdown=18.5,
        elapsed_ms=150.0,
    )

    with patch("src.main.SimulationConfig") as mock_cfg:
        mock_cfg.return_value.database_url = "postgresql://u:p@vault:5432/db"
        mock_cfg.return_value.otlp_endpoint = ""
        mock_cfg.return_value.redis_url = "redis://pulse:6379"
        mock_cfg.return_value.api_host = "0.0.0.0"
        mock_cfg.return_value.api_port = 8003

        from src.main import create_app
        app = create_app()

    with patch("src.api.backtest_routes.StressTestEngine") as mock_engine_cls:
        mock_engine_cls.return_value.run = AsyncMock(return_value=mock_stress_result)

        from httpx import ASGITransport, AsyncClient
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post("/backtest/stress", json={
                "strategy_type": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "scenarios": ["covid_crash"],
                "params": {},
            })

    assert resp.status_code == 200
    data = resp.json()
    assert data["strategy_name"] == "ema_crossover"
    assert len(data["scenarios"]) == 1
    assert data["scenarios"][0]["scenario_name"] == "covid_crash"
    assert data["worst_scenario"] == "covid_crash"
    assert data["aggregate_max_drawdown"] == 18.5
