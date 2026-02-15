"""Options endpoints -- Greeks, payoff, multi-leg strategy builder, IV surface."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ....core.auth import require_roles
from ....core.rate_limit import rate_limiter
from ....options.greeks import BlackScholesModel
from ....options.payoff import PayoffCalculator
from ....options.multi_leg import MultiLegBuilder
from ....risk.iv_surface import build_iv_surface, IVPoint as IVPointData

router = APIRouter()
compute_limiter = rate_limiter.dependency("options_compute", max_requests=30, window_seconds=60)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class GreeksRequest(BaseModel):
    spot: float
    strike: float
    time_to_expiry: float
    volatility: float
    option_type: str = "CE"
    risk_free_rate: float = 0.065
    dividend_yield: float = 0.0


class GreeksResponse(BaseModel):
    delta: float = 0.0
    gamma: float = 0.0
    theta: float = 0.0
    vega: float = 0.0
    rho: float = 0.0
    price: float = 0.0


class PayoffLeg(BaseModel):
    option_type: str
    strike: float
    premium: float
    qty: int = 1
    is_buy: bool = True
    lot_size: int = 1


class PayoffRequest(BaseModel):
    legs: list[PayoffLeg]
    spot: float
    range_pct: float = 15.0
    num_points: int = 200


class PayoffPoint(BaseModel):
    spot: float
    pnl: float


class PayoffResponse(BaseModel):
    points: list[PayoffPoint] = []
    max_profit: float = 0.0
    max_loss: float = 0.0
    breakeven_points: list[float] = []


class StrategyLeg(BaseModel):
    option_type: str
    strike: float
    premium: float = 0.0
    qty: int = 1
    is_buy: bool = True
    expiry: str = ""


class StrategyBuildRequest(BaseModel):
    name: str
    legs: list[StrategyLeg]
    description: str = ""
    lot_size: int = 1


class StrategyBuildResponse(BaseModel):
    name: str
    description: str = ""
    legs: list[dict] = []
    net_premium: float = 0.0


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/greeks", response_model=GreeksResponse)
async def compute_greeks(
    req: GreeksRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(compute_limiter),
):
    """Compute Black-Scholes Greeks for a single option."""
    model = BlackScholesModel(risk_free_rate=req.risk_free_rate, dividend_yield=req.dividend_yield)
    result = model.greeks(
        spot=req.spot,
        strike=req.strike,
        time_to_expiry=req.time_to_expiry,
        volatility=req.volatility,
        option_type=req.option_type,
    )
    price = model.price(
        spot=req.spot,
        strike=req.strike,
        time_to_expiry=req.time_to_expiry,
        volatility=req.volatility,
        option_type=req.option_type,
    )
    return GreeksResponse(
        delta=result.delta, gamma=result.gamma, theta=result.theta,
        vega=result.vega, rho=result.rho, price=price,
    )


@router.post("/payoff", response_model=PayoffResponse)
async def compute_payoff(
    req: PayoffRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(compute_limiter),
):
    """Compute payoff diagram for multi-leg option position."""
    calc = PayoffCalculator()
    for leg in req.legs:
        calc.add_leg(
            option_type=leg.option_type, strike=leg.strike,
            premium=leg.premium, qty=leg.qty, is_buy=leg.is_buy, lot_size=leg.lot_size,
        )
    raw_points = calc.compute(spot=req.spot, range_pct=req.range_pct, num_points=req.num_points)
    points = [PayoffPoint(spot=p.underlying_price, pnl=p.pnl) for p in raw_points]
    return PayoffResponse(
        points=points,
        max_profit=calc.max_profit(req.spot),
        max_loss=calc.max_loss(req.spot),
        breakeven_points=calc.breakeven_points(req.spot),
    )


@router.post("/strategy-builder", response_model=StrategyBuildResponse)
async def build_strategy(
    req: StrategyBuildRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(compute_limiter),
):
    """Build a multi-leg option strategy."""
    builder = MultiLegBuilder(lot_size=req.lot_size)
    for leg in req.legs:
        builder.add_leg(
            option_type=leg.option_type, strike=leg.strike,
            premium=leg.premium, qty=leg.qty, is_buy=leg.is_buy, expiry=leg.expiry,
        )
    strategy = builder.build(name=req.name, description=req.description)
    return StrategyBuildResponse(
        name=strategy.name,
        description=strategy.description,
        legs=[
            {f.name: getattr(leg, f.name) for f in leg.__dataclass_fields__.values()}
            if hasattr(leg, "__dataclass_fields__")
            else (vars(leg) if hasattr(leg, "__dict__") else leg)
            for leg in strategy.legs
        ],
        net_premium=strategy.net_premium,
    )


# ---------------------------------------------------------------------------
# IV Surface
# ---------------------------------------------------------------------------


class IVChainOption(BaseModel):
    strike: float
    expiry_days: int
    price: float
    option_type: str = "CE"


class IVSurfaceRequest(BaseModel):
    chain: list[IVChainOption]
    spot: float
    risk_free_rate: float = 0.06


class IVPoint(BaseModel):
    strike: float
    expiry_days: int
    iv: float
    option_type: str


class IVSurfaceResponse(BaseModel):
    points: list[IVPoint] = []
    spot: float = 0.0


@router.post("/iv-surface", response_model=IVSurfaceResponse)
async def compute_iv_surface(
    req: IVSurfaceRequest,
    _: dict = Depends(require_roles("admin", "trader")),
    __: None = Depends(compute_limiter),
):
    """Compute IV surface from option chain prices using Newton-Raphson on BSM."""
    chain_dicts = [opt.model_dump() for opt in req.chain]
    surface = build_iv_surface(chain_dicts, req.spot, req.risk_free_rate)
    return IVSurfaceResponse(
        points=[
            IVPoint(strike=p.strike, expiry_days=p.expiry_days, iv=p.iv, option_type=p.option_type)
            for p in surface
        ],
        spot=req.spot,
    )
