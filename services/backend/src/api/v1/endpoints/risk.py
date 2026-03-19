"""Risk management endpoints -- VaR, stress tests, concentration, correlations, kill switch, regime, OTR."""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from ....core.auth import require_roles, verify_trading_pin
from ....core.rate_limit import rate_limiter
from ....risk.portfolio_risk import PortfolioPosition
from ....services.base import RiskService
from ...deps import get_risk_service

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
    lookback_days: int = 252,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
    svc: RiskService = Depends(get_risk_service),
):
    """Compute Value-at-Risk for the current portfolio."""
    result = await svc.compute_var(lookback_days=lookback_days)
    return VaRResponse(
        var_95=result.get("var_95", 0.0),
        var_99=result.get("var_99", 0.0),
        portfolio_value=result.get("portfolio_value", 0.0),
        method=result.get("method", "historical"),
    )


@router.post("/stress-test", response_model=StressTestResponse)
async def run_stress_test(
    req: StressTestRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
    svc: RiskService = Depends(get_risk_service),
):
    """Run stress test scenarios against the portfolio."""
    scenarios = [s.model_dump() for s in (req.scenarios or [])]
    result = await svc.run_stress_test(scenarios)
    return StressTestResponse(
        results=[
            StressTestResult(
                scenario_name=s.get("name", ""),
                impact=s.get("pnl_change", 0.0),
                impact_pct=s.get("impact", 0.0),
            )
            for s in result.get("scenarios", [])
        ],
        portfolio_value=0.0,
    )


@router.get("/concentration", response_model=ConcentrationResponse)
async def get_concentration(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
    svc: RiskService = Depends(get_risk_service),
):
    """Check portfolio concentration (HHI index)."""
    result = await svc.get_concentration()
    return ConcentrationResponse(
        hhi=result.get("hhi", 0.0),
        is_concentrated=result.get("hhi", 0.0) > 0.25,
        entries=[
            ConcentrationEntry(symbol=e.get("symbol", ""), weight_pct=e.get("weight", 0.0))
            for e in result.get("top_positions", [])
        ],
    )


@router.get("/correlations", response_model=CorrelationResponse)
async def get_correlations(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
    svc: RiskService = Depends(get_risk_service),
):
    """Compute pairwise correlations for portfolio symbols."""
    result = await svc.get_correlations()
    return CorrelationResponse(
        pairs=[
            CorrelationPair(
                symbol_a=p.get("symbol_a", ""),
                symbol_b=p.get("symbol_b", ""),
                correlation=p.get("correlation", 0.0),
            )
            for p in result.get("pairs", [])
        ],
        high_correlation_count=len([p for p in result.get("pairs", []) if abs(p.get("correlation", 0)) > 0.8]),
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
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
    svc: RiskService = Depends(get_risk_service),
):
    """Get current market regime from brain engine via Redis DB 2."""
    info = await svc.get_regime()
    return RegimeResponse(
        regime=info.regime,
        confidence=info.confidence,
        hurst=info.hurst,
        updated_at=info.updated_at,
    )


class OTRResponse(BaseModel):
    current_otr: float = 0.0
    threshold: float = 50.0
    status: str = "ok"
    orders_sent: int = 0
    orders_filled: int = 0


@router.get("/otr", response_model=OTRResponse)
async def get_otr(
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(risk_limiter),
    svc: RiskService = Depends(get_risk_service),
):
    """Get Order-to-Trade Ratio from sentinel worker via Redis."""
    otr = await svc.get_otr()
    return OTRResponse(
        current_otr=otr.ratio,
        status=otr.status,
        orders_sent=otr.orders,
        orders_filled=otr.trades,
    )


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
