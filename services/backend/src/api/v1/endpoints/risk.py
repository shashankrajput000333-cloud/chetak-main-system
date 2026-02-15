"""Risk management endpoints -- VaR, stress tests, concentration, correlations."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....risk.portfolio_risk import PortfolioRiskEngine

router = APIRouter()
risk_limiter = rate_limiter.dependency("risk_query", max_requests=20, window_seconds=60)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class VaRResponse(BaseModel):
    var_95: float = 0.0
    var_99: float = 0.0
    cvar_95: float = 0.0
    cvar_99: float = 0.0
    portfolio_value: float = 0.0
    method: str = "historical"


class StressScenario(BaseModel):
    name: str
    description: str = ""
    shocks: dict[str, float] = {}


class StressTestRequest(BaseModel):
    scenarios: list[StressScenario] | None = None


class StressTestResult(BaseModel):
    scenario_name: str
    impact: float = 0.0
    impact_pct: float = 0.0
    stressed_value: float = 0.0


class StressTestResponse(BaseModel):
    results: list[StressTestResult] = []
    portfolio_value: float = 0.0


class ConcentrationEntry(BaseModel):
    symbol: str = ""
    sector: str = ""
    weight_pct: float = 0.0
    value: float = 0.0


class ConcentrationResponse(BaseModel):
    hhi: float = 0.0
    is_concentrated: bool = False
    entries: list[ConcentrationEntry] = []


class CorrelationPair(BaseModel):
    symbol_a: str
    symbol_b: str
    correlation: float = 0.0


class CorrelationResponse(BaseModel):
    pairs: list[CorrelationPair] = []
    high_correlation_count: int = 0


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/var", response_model=VaRResponse)
async def get_var(
    lookback_days: int = 252,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Compute Value-at-Risk for the current portfolio."""
    engine = PortfolioRiskEngine()
    # TODO: load positions from DB/OMS once Stream 2 wires repositories
    result = engine.compute_var(lookback_days=lookback_days)
    return VaRResponse(
        var_95=result.var_95_1d, var_99=result.var_99_1d,
        cvar_95=result.expected_shortfall_95, cvar_99=result.expected_shortfall_95,
        portfolio_value=engine.portfolio_value, method=result.method,
    )


@router.post("/stress-test", response_model=StressTestResponse)
async def run_stress_test(
    req: StressTestRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Run stress test scenarios against the portfolio."""
    engine = PortfolioRiskEngine()
    raw_results = engine.run_stress_tests()
    results = [
        StressTestResult(
            scenario_name=r.scenario_name,
            impact=r.portfolio_pnl, impact_pct=r.portfolio_pnl_pct,
            stressed_value=engine.portfolio_value + r.portfolio_pnl,
        )
        for r in raw_results
    ]
    return StressTestResponse(results=results, portfolio_value=engine.portfolio_value)


@router.get("/concentration", response_model=ConcentrationResponse)
async def get_concentration(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Check portfolio concentration (HHI index)."""
    engine = PortfolioRiskEngine()
    report = engine.check_concentration()
    entries = [
        ConcentrationEntry(symbol=sym, weight_pct=wt)
        for sym, wt in report.top_positions
    ]
    return ConcentrationResponse(
        hhi=report.hhi_index,
        is_concentrated=report.max_single_position_pct > engine._max_single_pct,
        entries=entries,
    )


@router.get("/correlations", response_model=CorrelationResponse)
async def get_correlations(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Compute pairwise correlations for portfolio symbols."""
    engine = PortfolioRiskEngine()
    result = engine.compute_correlations()
    pairs = [
        CorrelationPair(symbol_a=p.symbol_a, symbol_b=p.symbol_b, correlation=p.correlation)
        for p in getattr(result, "pairs", [])
    ]
    return CorrelationResponse(
        pairs=pairs, high_correlation_count=getattr(result, "high_correlation_count", 0),
    )
