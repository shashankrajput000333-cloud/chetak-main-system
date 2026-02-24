"""Broker management endpoints -- status, scoring, OAuth auth flow."""
from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from ....core.auth import require_roles
from ....core.broker_auth import BROKER_AUTH_REGISTRY, get_auth_flow
from ....core.rate_limit import rate_limiter
from ....orchestrator.broker_selector import BrokerSelector, BrokerScore

logger = logging.getLogger(__name__)

router = APIRouter()
broker_list_limiter = rate_limiter.dependency("brokers_list", max_requests=120, window_seconds=60)
broker_get_limiter = rate_limiter.dependency("brokers_get", max_requests=120, window_seconds=60)

# Singleton selector -- will be populated by lifespan or orchestrator init
_broker_selector: BrokerSelector | None = None


def get_broker_selector() -> BrokerSelector:
    """Return the global broker selector, creating one if needed."""
    global _broker_selector  # noqa: PLW0603
    if _broker_selector is None:
        _broker_selector = BrokerSelector()
        # Register all supported brokers
        for b in ("fyers", "zerodha", "upstox", "shoonya"):
            _broker_selector.register(b)
    return _broker_selector


class BrokerStatusResponse(BaseModel):
    broker: str
    connected: bool
    composite_score: float = 0.0
    latency_p50: float = 0.0
    fill_rate: float = 0.0
    error_rate: float = 0.0
    is_available: bool = True


class BrokerDetailResponse(BaseModel):
    broker: str
    connected: bool
    composite_score: float = 0.0
    latency_score: float = 0.0
    fill_rate_score: float = 0.0
    slippage_score: float = 0.0
    error_rate_score: float = 0.0
    cost_score: float = 0.0
    margin_score: float = 0.0
    is_available: bool = True
    reason: str = ""


@router.get("/", response_model=list[BrokerStatusResponse])
async def list_brokers(
    request: Request,
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(broker_list_limiter),
):
    """List all registered brokers with their current scoring metrics."""
    selector = get_broker_selector()
    scores = selector.get_scores()
    token_store: dict = getattr(request.app.state, "broker_tokens", {})
    return [
        BrokerStatusResponse(
            broker=s.broker,
            connected=s.is_available and s.broker in token_store,
            composite_score=round(s.score, 2),
            latency_p50=s.latency_score,
            fill_rate=s.fill_rate_score,
            error_rate=s.error_rate_score,
            is_available=s.is_available,
        )
        for s in scores
    ]


@router.get("/{broker_name}", response_model=BrokerDetailResponse)
async def get_broker(
    request: Request,
    broker_name: str,
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(broker_get_limiter),
):
    """Get detailed score breakdown for a specific broker."""
    selector = get_broker_selector()
    scores = selector.get_scores()
    token_store: dict = getattr(request.app.state, "broker_tokens", {})
    for s in scores:
        if s.broker == broker_name:
            return BrokerDetailResponse(
                broker=s.broker,
                connected=s.is_available and broker_name in token_store,
                composite_score=round(s.score, 2),
                latency_score=s.latency_score,
                fill_rate_score=s.fill_rate_score,
                slippage_score=s.slippage_score,
                error_rate_score=s.error_rate_score,
                cost_score=s.cost_score,
                margin_score=s.margin_score,
                is_available=s.is_available,
                reason=s.reason,
            )
    raise HTTPException(status_code=404, detail=f"Broker '{broker_name}' not registered")


# ---------------------------------------------------------------------------
# OAuth / Token Management
# ---------------------------------------------------------------------------

auth_limiter = rate_limiter.dependency("broker_auth", max_requests=10, window_seconds=60)


class AuthUrlResponse(BaseModel):
    broker: str
    auth_url: str


class TokenExchangeRequest(BaseModel):
    broker: str
    code: str
    redirect_uri: str = "http://localhost:3000/broker/callback"


class TokenExchangeResponse(BaseModel):
    broker: str
    status: str  # "success" or "error"
    message: str = ""
    token_status: str = ""  # valid/expired/needs_refresh


class TokenStatusResponse(BaseModel):
    broker: str
    has_token: bool
    token_status: str = "not_obtained"
    obtained_at_ms: int = 0
    expires_at_ms: int = 0


@router.get("/{broker_name}/auth-url", response_model=AuthUrlResponse)
async def get_broker_auth_url(
    broker_name: str,
    redirect_uri: str = "http://localhost:3000/broker/callback",
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(auth_limiter),
):
    """Get the OAuth authorization URL for a broker.

    The user should be redirected to this URL to authorize the application.
    After authorization, the broker redirects back with a code.
    """
    try:
        flow = get_auth_flow(broker_name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"No auth flow for '{broker_name}'")

    # Credentials would come from broker_credentials table in production.
    # For now, read from app state where they'd be loaded at startup.
    credentials = _get_broker_credentials(broker_name)
    auth_url = flow.get_auth_url(credentials, redirect_uri)
    if not auth_url:
        raise HTTPException(
            status_code=400,
            detail=f"Broker '{broker_name}' uses direct login, not OAuth",
        )
    return AuthUrlResponse(broker=broker_name, auth_url=auth_url)


@router.post("/{broker_name}/exchange-token", response_model=TokenExchangeResponse)
async def exchange_broker_token(
    request: Request,
    broker_name: str,
    req: TokenExchangeRequest,
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(auth_limiter),
):
    """Exchange an authorization code for an access token.

    Called after the user completes the OAuth flow and returns with a code.
    Stores the token for use by the broker execution adapter.
    """
    try:
        flow = get_auth_flow(broker_name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"No auth flow for '{broker_name}'")

    credentials = _get_broker_credentials(broker_name)
    try:
        token_set = await flow.exchange_code(req.code, credentials, req.redirect_uri)
    except (ValueError, httpx.HTTPError) as exc:
        logger.exception("Token exchange failed for %s", broker_name)
        return TokenExchangeResponse(
            broker=broker_name, status="error", message=str(exc),
        )

    # Store token in app state for the OMS gateway to use
    token_store = getattr(request.app.state, "broker_tokens", {})
    token_store[broker_name] = token_set
    request.app.state.broker_tokens = token_store

    logger.info("Token obtained for broker=%s status=%s", broker_name, token_set.status.value)
    return TokenExchangeResponse(
        broker=broker_name,
        status="success",
        message="Token obtained successfully",
        token_status=token_set.status.value,
    )


@router.get("/{broker_name}/token-status", response_model=TokenStatusResponse)
async def get_broker_token_status(
    request: Request,
    broker_name: str,
    _: dict = Depends(require_roles("admin")),
):
    """Check the current token status for a broker."""
    token_store: dict = getattr(request.app.state, "broker_tokens", {})
    token_set = token_store.get(broker_name)
    if not token_set:
        return TokenStatusResponse(broker=broker_name, has_token=False)

    return TokenStatusResponse(
        broker=broker_name,
        has_token=True,
        token_status=token_set.status.value,
        obtained_at_ms=token_set.obtained_at_ms,
        expires_at_ms=token_set.expires_at_ms,
    )


# In-memory credential store (populated via PUT /brokers/{name}/credentials)
_runtime_broker_credentials: dict[str, dict[str, str]] = {}


def _get_broker_credentials(broker_name: str) -> dict[str, str]:
    """Load broker API credentials.

    Checks runtime credential store first (from PUT endpoint),
    then falls back to environment variables for development.
    """
    if broker_name in _runtime_broker_credentials:
        return _runtime_broker_credentials[broker_name]

    import os
    prefix = broker_name.upper()
    return {
        "app_id": os.environ.get(f"{prefix}_APP_ID", ""),
        "api_key": os.environ.get(f"{prefix}_API_KEY", ""),
        "api_secret": os.environ.get(f"{prefix}_API_SECRET", ""),
        "secret_key": os.environ.get(f"{prefix}_SECRET_KEY", ""),
        "user_id": os.environ.get(f"{prefix}_USER_ID", ""),
        "password": os.environ.get(f"{prefix}_PASSWORD", ""),
        "vendor_code": os.environ.get(f"{prefix}_VENDOR_CODE", ""),
        "imei": os.environ.get(f"{prefix}_IMEI", "chetak_platform"),
    }


# ---------------------------------------------------------------------------
# Credential Management
# ---------------------------------------------------------------------------


class BrokerCredentialUpdate(BaseModel):
    api_key: str = ""
    api_secret: str = ""
    totp_secret: str = ""
    app_id: str = ""
    user_id: str = ""
    password: str = ""


class BrokerCredentialResponse(BaseModel):
    broker: str
    status: str
    message: str = ""


@router.put("/{broker_name}/credentials", response_model=BrokerCredentialResponse)
async def update_broker_credentials(
    broker_name: str,
    req: BrokerCredentialUpdate,
    _: dict = Depends(require_roles("admin")),
):
    """Store broker API credentials in runtime memory.

    These credentials are used by the broker auth flow and execution adapters.
    Note: credentials are not persisted across restarts (use env vars for that).
    """
    creds = {k: v for k, v in req.model_dump().items() if v}
    if not creds:
        raise HTTPException(status_code=400, detail="No credentials provided")

    # Merge with existing env-based credentials
    existing = _get_broker_credentials(broker_name)
    existing.update(creds)
    _runtime_broker_credentials[broker_name] = existing

    return BrokerCredentialResponse(
        broker=broker_name,
        status="updated",
        message=f"Credentials stored for {broker_name} ({len(creds)} fields)",
    )


# ---------------------------------------------------------------------------
# Connection Test
# ---------------------------------------------------------------------------


class BrokerTestResponse(BaseModel):
    broker: str
    connected: bool
    message: str = ""


@router.post("/{broker_name}/test", response_model=BrokerTestResponse)
async def test_broker_connection(
    request: Request,
    broker_name: str,
    _: dict = Depends(require_roles("admin")),
    __: None = Depends(auth_limiter),
):
    """Test broker connection by attempting adapter initialization or fund check."""
    token_store: dict = getattr(request.app.state, "broker_tokens", {})
    token_set = token_store.get(broker_name)

    if not token_set:
        return BrokerTestResponse(
            broker=broker_name, connected=False,
            message="No active token. Complete auth flow first.",
        )

    # Try to validate the token via the order router's broker
    order_router = getattr(request.app.state, "order_router", None)
    if order_router is None:
        return BrokerTestResponse(
            broker=broker_name, connected=False,
            message="OMS not initialized",
        )

    if broker_name not in (order_router.connected_brokers or []):
        return BrokerTestResponse(
            broker=broker_name, connected=False,
            message=f"Broker '{broker_name}' not connected. Re-authenticate.",
        )

    return BrokerTestResponse(
        broker=broker_name, connected=True,
        message=f"Broker '{broker_name}' is connected and available.",
    )
