"""Risk management endpoints -- VaR, stress tests, concentration, correlations, kill switch, regime, OTR."""
from __future__ import annotations

from decimal import Decimal

import orjson
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....risk.portfolio_risk import PortfolioPosition, PortfolioRiskEngine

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


def _load_positions_from_oms(request: Request) -> list[PortfolioPosition]:
    """Build PortfolioPosition list from OMS gateway filled orders."""
    gateway = getattr(request.app.state, "oms_gateway", None)
    if gateway is None:
        return []

    positions: dict[str, PortfolioPosition] = {}
    for order in gateway._orders.values():
        if order.filled_qty <= 0:
            continue
        sym = order.request.symbol
        if sym not in positions:
            positions[sym] = PortfolioPosition(symbol=sym, quantity=0)
        p = positions[sym]
        p.quantity += order.filled_qty
        # Weighted average price update
        prev_cost = p.avg_price * Decimal(str(p.quantity - order.filled_qty))
        new_cost = order.avg_fill_price * Decimal(str(order.filled_qty))
        p.avg_price = (prev_cost + new_cost) / Decimal(str(p.quantity))
        p.current_price = order.avg_fill_price  # best available proxy

    return list(positions.values())


@router.get("/var", response_model=VaRResponse)
async def get_var(
    request: Request,
    lookback_days: int = 252,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Compute Value-at-Risk for the current portfolio."""
    engine = PortfolioRiskEngine()
    engine.update_positions(_load_positions_from_oms(request))
    result = engine.compute_var(lookback_days=lookback_days)
    return VaRResponse(
        var_95=result.var_95_1d, var_99=result.var_99_1d,
        cvar_95=result.expected_shortfall_95, cvar_99=result.expected_shortfall_95,
        portfolio_value=engine.portfolio_value, method=result.method,
    )


@router.post("/stress-test", response_model=StressTestResponse)
async def run_stress_test(
    request: Request,
    req: StressTestRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Run stress test scenarios against the portfolio."""
    engine = PortfolioRiskEngine()
    engine.update_positions(_load_positions_from_oms(request))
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
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Check portfolio concentration (HHI index)."""
    engine = PortfolioRiskEngine()
    engine.update_positions(_load_positions_from_oms(request))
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
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Compute pairwise correlations for portfolio symbols."""
    engine = PortfolioRiskEngine()
    engine.update_positions(_load_positions_from_oms(request))
    result = engine.compute_correlations()
    pairs = [
        CorrelationPair(symbol_a=p.symbol_a, symbol_b=p.symbol_b, correlation=p.correlation)
        for p in getattr(result, "pairs", [])
    ]
    return CorrelationResponse(
        pairs=pairs, high_correlation_count=getattr(result, "high_correlation_count", 0),
    )


# ---------------------------------------------------------------------------
# v3.0 Dashboard Endpoints — Regime + OTR
# ---------------------------------------------------------------------------


class RegimeResponse(BaseModel):
    regime: str = "unknown"
    confidence: float = 0.0
    hurst: float = 0.5
    volatility_regime: str = "normal"
    updated_at: str = ""


@router.get("/regime", response_model=RegimeResponse)
async def get_regime(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Get current market regime from brain engine via Redis DB 2."""
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return RegimeResponse()
    try:
        redis = await rm.get(2, decode_responses=False)
        raw = await redis.get("engine:regime")
        if raw:
            data = orjson.loads(raw)
            return RegimeResponse(
                regime=data.get("regime", "unknown"),
                confidence=round(float(data.get("confidence", 0.0)), 3),
                hurst=round(float(data.get("hurst", 0.5)), 3),
                volatility_regime=data.get("volatility_regime", "normal"),
                updated_at=str(data.get("updated_at", "")),
            )
    except Exception:
        pass
    return RegimeResponse()


class OTRResponse(BaseModel):
    current_otr: float = 0.0
    threshold: float = 50.0
    status: str = "ok"
    orders_sent: int = 0
    orders_filled: int = 0


@router.get("/otr", response_model=OTRResponse)
async def get_otr(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
):
    """Get Order-to-Trade Ratio from sentinel worker via Redis."""
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        return OTRResponse()
    try:
        redis = await rm.get(2, decode_responses=False)
        raw = await redis.get("sentinel:otr")
        if raw:
            data = orjson.loads(raw)
            otr = float(data.get("otr", 0.0))
            threshold = float(data.get("threshold", 50.0))
            status = "critical" if otr >= threshold else ("warning" if otr >= threshold * 0.8 else "ok")
            return OTRResponse(
                current_otr=round(otr, 2),
                threshold=threshold,
                status=status,
                orders_sent=int(data.get("orders_sent", 0)),
                orders_filled=int(data.get("orders_filled", 0)),
            )
    except Exception:
        pass
    return OTRResponse()


# ---------------------------------------------------------------------------
# Kill Switch
# ---------------------------------------------------------------------------


class KillSwitchActivateRequest(BaseModel):
    reason: str = "manual activation"


class KillSwitchEventResponse(BaseModel):
    state: str
    triggered_by: str
    reason: str
    timestamp_ms: int
    cancelled_orders: int = 0


class KillSwitchStatusResponse(BaseModel):
    is_active: bool
    state: str
    triggered_by: str = ""
    triggered_at_ms: int = 0
    reason: str = ""
    history: list[KillSwitchEventResponse] = []


def _get_oms_gateway(request: Request):
    """Resolve the OMS gateway from app state."""
    gateway = getattr(request.app.state, "oms_gateway", None)
    if gateway is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="OMS gateway not available")
    return gateway


@router.post("/kill-switch/activate", response_model=KillSwitchStatusResponse)
async def activate_kill_switch(
    request: Request,
    req: KillSwitchActivateRequest,
    user: dict = Depends(require_roles("admin")),
    _: None = Depends(verify_trading_pin),
):
    """Activate the global kill switch. Cancels all open orders and halts trading.

    Requires admin role and trading PIN.
    """
    gateway = _get_oms_gateway(request)
    username = user.get("sub", "unknown")
    await gateway.activate_kill_switch(
        triggered_by=f"api:{username}",
        reason=req.reason,
    )

    ks = gateway.kill_switch
    return KillSwitchStatusResponse(
        is_active=ks.is_active,
        state=ks.state.value,
        triggered_by=ks.triggered_by,
        triggered_at_ms=ks.triggered_at_ms,
        reason=ks.reason,
        history=[
            KillSwitchEventResponse(
                state=e.state.value,
                triggered_by=e.triggered_by,
                reason=e.reason,
                timestamp_ms=e.timestamp_ms,
                cancelled_orders=e.cancelled_orders,
            )
            for e in ks.history[-10:]
        ],
    )


@router.post("/kill-switch/deactivate", response_model=KillSwitchStatusResponse)
async def deactivate_kill_switch(
    request: Request,
    user: dict = Depends(require_roles("admin")),
    _: None = Depends(verify_trading_pin),
):
    """Deactivate the kill switch and resume normal trading.

    Requires admin role and trading PIN.
    """
    gateway = _get_oms_gateway(request)
    username = user.get("sub", "unknown")
    await gateway.deactivate_kill_switch(reset_by=f"api:{username}")

    ks = gateway.kill_switch
    return KillSwitchStatusResponse(
        is_active=ks.is_active,
        state=ks.state.value,
        triggered_by=ks.triggered_by,
        triggered_at_ms=ks.triggered_at_ms,
        reason=ks.reason,
        history=[
            KillSwitchEventResponse(
                state=e.state.value,
                triggered_by=e.triggered_by,
                reason=e.reason,
                timestamp_ms=e.timestamp_ms,
                cancelled_orders=e.cancelled_orders,
            )
            for e in ks.history[-10:]
        ],
    )


@router.get("/kill-switch/status", response_model=KillSwitchStatusResponse)
async def get_kill_switch_status(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
):
    """Get current kill switch status and recent history."""
    gateway = _get_oms_gateway(request)
    ks = gateway.kill_switch
    return KillSwitchStatusResponse(
        is_active=ks.is_active,
        state=ks.state.value,
        triggered_by=ks.triggered_by,
        triggered_at_ms=ks.triggered_at_ms,
        reason=ks.reason,
        history=[
            KillSwitchEventResponse(
                state=e.state.value,
                triggered_by=e.triggered_by,
                reason=e.reason,
                timestamp_ms=e.timestamp_ms,
                cancelled_orders=e.cancelled_orders,
            )
            for e in ks.history[-10:]
        ],
    )


# ---------------------------------------------------------------------------
# Admin convenience alias — frontend + Telegram call GET /admin/kill-switch
# ---------------------------------------------------------------------------

admin_router = APIRouter()


@admin_router.get("/kill-switch", response_model=KillSwitchStatusResponse)
async def admin_kill_switch_status(
    request: Request,
    _: dict = Depends(require_roles("admin", "trader")),
):
    """Alias for GET /risk/kill-switch/status (convenience for frontend/Telegram)."""
    return await get_kill_switch_status(request, _)


# ---------------------------------------------------------------------------
# Per-Strategy Halt/Resume
# ---------------------------------------------------------------------------


def _get_redis_manager(request: Request):
    """Resolve RedisManager from app state."""
    rm = getattr(request.app.state, "redis_manager", None)
    if rm is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="Redis not available")
    return rm


class StrategyHaltRequest(BaseModel):
    reason: str = "operator"


class StrategyHaltResponse(BaseModel):
    status: str
    strategy_id: str


@router.post(
    "/strategies/{strategy_id}/halt",
    response_model=StrategyHaltResponse,
)
async def halt_strategy(
    request: Request,
    strategy_id: str,
    req: StrategyHaltRequest = StrategyHaltRequest(),
    user: dict = Depends(require_roles("admin")),
    _: None = Depends(verify_trading_pin),
):
    """Halt a specific strategy. Publishes to engine via Redis."""
    import json as _json

    rm = _get_redis_manager(request)
    engine_redis = await rm.get(2)
    username = user.get("sub", "unknown")
    await engine_redis.publish(
        "killswitch:strategy",
        _json.dumps({
            "action": "halt",
            "strategy_id": strategy_id,
            "reason": req.reason,
            "triggered_by": f"api:{username}",
        }),
    )
    return StrategyHaltResponse(status="halt_requested", strategy_id=strategy_id)


@router.post(
    "/strategies/{strategy_id}/resume",
    response_model=StrategyHaltResponse,
)
async def resume_strategy(
    request: Request,
    strategy_id: str,
    user: dict = Depends(require_roles("admin")),
    _: None = Depends(verify_trading_pin),
):
    """Resume a halted strategy. Publishes to engine via Redis."""
    import json as _json

    rm = _get_redis_manager(request)
    engine_redis = await rm.get(2)
    username = user.get("sub", "unknown")
    await engine_redis.publish(
        "killswitch:strategy",
        _json.dumps({
            "action": "resume",
            "strategy_id": strategy_id,
            "triggered_by": f"api:{username}",
        }),
    )
    return StrategyHaltResponse(status="resume_requested", strategy_id=strategy_id)
