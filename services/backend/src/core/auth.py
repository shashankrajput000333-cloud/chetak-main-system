"""JWT authentication for Backend API (Pod 5).

Provides:
  - create_access_token(data, expires_delta)
  - verify_token(token) -> payload dict
  - get_current_user dependency for FastAPI
  - Service-to-service API key authentication
  - Token family tracking for refresh tokens
  - IP whitelisting for admin endpoints
"""
from __future__ import annotations
import hashlib
import hmac
import logging
import secrets
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import Any
import jwt
from jwt.exceptions import InvalidTokenError
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

logger = logging.getLogger(__name__)

# Module-level config (set during app startup via configure())
# SAFETY: These defaults are intentionally invalid so the app cannot
# issue valid tokens unless configure() is called with real values.
_jwt_secret: str = ""
_jwt_previous_secret: str = ""  # For rotation: old key still accepted during transition
_jwt_algorithm: str = "HS256"
_jwt_expire_minutes: int = 60
_jwt_refresh_days: int = 7
_trading_pin: str = ""
_configured: bool = False
_revoked_refresh_jti: set[str] = set()
_refresh_is_revoked_cb: Callable[[str], Awaitable[bool]] | None = None
_refresh_revoke_cb: Callable[[str, int], Awaitable[None]] | None = None
_admin_users: set[str] = {"admin"}
_viewer_users: set[str] = {"viewer"}

# Service-to-service API keys: {service_name: key_hash}
_service_api_keys: dict[str, str] = {}

# IP whitelist for admin endpoints (empty = allow all)
_admin_ip_whitelist: set[str] = set()

# Token family tracking: {family_id: set_of_active_jtis}
_token_families: dict[str, set[str]] = defaultdict(set)
# Mapping jti -> family_id
_jti_to_family: dict[str, str] = {}

security_scheme = HTTPBearer(auto_error=False)


def configure(
    secret: str,
    algorithm: str = "HS256",
    expire_minutes: int = 60,
    refresh_days: int = 7,
    trading_pin: str = "",
    admin_users_csv: str = "admin",
    viewer_users_csv: str = "viewer",
    refresh_is_revoked_cb: Callable[[str], Awaitable[bool]] | None = None,
    refresh_revoke_cb: Callable[[str, int], Awaitable[None]] | None = None,
    admin_ip_whitelist_csv: str = "",
    previous_secret: str = "",
) -> None:
    global _jwt_secret, _jwt_previous_secret, _jwt_algorithm, _jwt_expire_minutes, _jwt_refresh_days, _trading_pin
    global _refresh_is_revoked_cb, _refresh_revoke_cb, _admin_users, _viewer_users
    global _admin_ip_whitelist, _configured
    if not secret or secret in {"change-me", "change-me-in-production", "change-me-local-jwt"}:
        raise ValueError("JWT secret must be set to a strong, unique value")
    _jwt_secret = secret
    _jwt_previous_secret = previous_secret
    _configured = True
    _jwt_algorithm = algorithm
    _jwt_expire_minutes = expire_minutes
    _jwt_refresh_days = refresh_days
    _trading_pin = trading_pin
    _admin_users = {u.strip() for u in admin_users_csv.split(",") if u.strip()}
    _viewer_users = {u.strip() for u in viewer_users_csv.split(",") if u.strip()}
    _refresh_is_revoked_cb = refresh_is_revoked_cb
    _refresh_revoke_cb = refresh_revoke_cb
    if admin_ip_whitelist_csv:
        _admin_ip_whitelist = {ip.strip() for ip in admin_ip_whitelist_csv.split(",") if ip.strip()}


# ---------------------------------------------------------------------------
# Service-to-service API keys
# ---------------------------------------------------------------------------

def register_service_api_key(service_name: str, api_key: str) -> None:
    """Register an API key for a service (store hashed)."""
    key_hash = hashlib.sha256(api_key.encode()).hexdigest()
    _service_api_keys[service_name] = key_hash
    logger.info("Registered API key for service: %s", service_name)


def generate_service_api_key(service_name: str) -> str:
    """Generate and register a new API key for a service. Returns the raw key."""
    raw_key = secrets.token_urlsafe(48)
    register_service_api_key(service_name, raw_key)
    return raw_key


def verify_service_api_key(api_key: str) -> str | None:
    """Verify an API key and return the service name, or None if invalid."""
    key_hash = hashlib.sha256(api_key.encode()).hexdigest()
    for svc, stored_hash in _service_api_keys.items():
        if hmac.compare_digest(key_hash, stored_hash):
            return svc
    return None


async def require_service_auth(
    request: Request,
    x_api_key: str = Header(alias="X-API-Key", default=""),
) -> str:
    """Dependency: require valid service-to-service API key."""
    if not x_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key required")
    svc = verify_service_api_key(x_api_key)
    if not svc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
    return svc


# ---------------------------------------------------------------------------
# IP whitelisting for admin endpoints
# ---------------------------------------------------------------------------

async def require_admin_ip(request: Request) -> None:
    """Dependency: enforce IP whitelist for admin endpoints."""
    if not _admin_ip_whitelist:
        return  # No whitelist configured, allow all
    client_ip = request.client.host if request.client else "unknown"
    if client_ip not in _admin_ip_whitelist:
        logger.warning("Admin access denied for IP %s", client_ip)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="IP not whitelisted")


# ---------------------------------------------------------------------------
# Token family tracking (detect refresh token reuse)
# ---------------------------------------------------------------------------

def _create_token_family() -> str:
    """Create a new token family and return the family ID."""
    return str(uuid.uuid4())


def _register_jti_in_family(family_id: str, jti: str) -> None:
    """Register a JTI in a token family."""
    _token_families[family_id].add(jti)
    _jti_to_family[jti] = family_id


def _revoke_entire_family(family_id: str) -> None:
    """Revoke all tokens in a family (token reuse detected)."""
    jtis = _token_families.pop(family_id, set())
    for jti in jtis:
        _revoked_refresh_jti.add(jti)
        _jti_to_family.pop(jti, None)
    logger.warning("Revoked entire token family %s (%d tokens) -- possible reuse attack", family_id, len(jtis))


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=_jwt_expire_minutes))
    to_encode["exp"] = expire
    return jwt.encode(to_encode, _jwt_secret, algorithm=_jwt_algorithm)


def create_refresh_token(
    data: dict[str, Any],
    expires_delta: timedelta | None = None,
    family_id: str | None = None,
) -> str:
    """Create a refresh token with token family tracking."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(days=_jwt_refresh_days))
    to_encode["exp"] = expire
    to_encode["type"] = "refresh"
    jti = str(uuid.uuid4())
    to_encode["jti"] = jti

    # Token family tracking
    fam = family_id or _create_token_family()
    to_encode["fam"] = fam
    _register_jti_in_family(fam, jti)

    return jwt.encode(to_encode, _jwt_secret, algorithm=_jwt_algorithm)


def verify_token(token: str) -> dict[str, Any]:
    """Verify a JWT token. Supports dual-key verification for secret rotation.

    Tries the current secret first. If it fails and a previous secret is
    configured, tries the old key (allows tokens issued before rotation
    to remain valid until they expire naturally).
    """
    try:
        return jwt.decode(token, _jwt_secret, algorithms=[_jwt_algorithm])
    except InvalidTokenError:
        if _jwt_previous_secret:
            try:
                return jwt.decode(token, _jwt_previous_secret, algorithms=[_jwt_algorithm])
            except InvalidTokenError as e:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {e}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


async def verify_refresh_token(token: str) -> dict[str, Any]:
    payload = verify_token(token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token type")
    jti = payload.get("jti")
    if not isinstance(jti, str):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token jti")

    # Token family reuse detection
    family_id = payload.get("fam")
    if isinstance(family_id, str) and jti in _revoked_refresh_jti:
        # Reuse detected -- revoke entire family
        _revoke_entire_family(family_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected -- all sessions revoked",
        )

    if jti in _revoked_refresh_jti:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")
    if _refresh_is_revoked_cb and await _refresh_is_revoked_cb(jti):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")
    return payload


async def revoke_refresh_token(token: str) -> None:
    payload = verify_token(token)
    jti = payload.get("jti")
    if isinstance(jti, str):
        _revoked_refresh_jti.add(jti)
        exp = payload.get("exp")
        ttl_seconds = 7 * 24 * 60 * 60
        if isinstance(exp, (int, float)):
            ttl_seconds = max(60, int(exp - datetime.now(timezone.utc).timestamp()))
        if _refresh_revoke_cb:
            await _refresh_revoke_cb(jti, ttl_seconds)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> dict[str, Any]:
    if credentials is not None:
        return verify_token(credentials.credentials)

    cookie_token = request.cookies.get("access_token")
    if cookie_token:
        return verify_token(cookie_token)

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")


def require_roles(*roles: str) -> Callable[[dict[str, Any]], dict[str, Any]]:
    async def dependency(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        user_role = str(user.get("role", "viewer"))
        if user_role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return user

    return dependency


async def verify_trading_pin(x_trading_pin: str = Header(alias="X-Trading-PIN")) -> None:
    if x_trading_pin != _trading_pin:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid trading PIN")


def resolve_user_role(username: str) -> str:
    if username in _admin_users:
        return "admin"
    if username in _viewer_users:
        return "viewer"
    return "trader"
