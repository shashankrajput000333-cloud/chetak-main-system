"""JWT authentication for Backend API (Pod 5).

Provides:
  - create_access_token(data, expires_delta)
  - verify_token(token) -> payload dict
  - get_current_user dependency for FastAPI
"""
from __future__ import annotations
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import Any
from jose import JWTError, jwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

logger = logging.getLogger(__name__)

# Module-level config (set during app startup)
_jwt_secret: str = "change-me"
_jwt_algorithm: str = "HS256"
_jwt_expire_minutes: int = 60
_jwt_refresh_days: int = 7
_trading_pin: str = "1234"
_revoked_refresh_jti: set[str] = set()
_refresh_is_revoked_cb: Callable[[str], Awaitable[bool]] | None = None
_refresh_revoke_cb: Callable[[str, int], Awaitable[None]] | None = None
_admin_users: set[str] = {"admin"}
_viewer_users: set[str] = {"viewer"}

security_scheme = HTTPBearer(auto_error=False)


def configure(
    secret: str,
    algorithm: str = "HS256",
    expire_minutes: int = 60,
    refresh_days: int = 7,
    trading_pin: str = "1234",
    admin_users_csv: str = "admin",
    viewer_users_csv: str = "viewer",
    refresh_is_revoked_cb: Callable[[str], Awaitable[bool]] | None = None,
    refresh_revoke_cb: Callable[[str, int], Awaitable[None]] | None = None,
) -> None:
    global _jwt_secret, _jwt_algorithm, _jwt_expire_minutes, _jwt_refresh_days, _trading_pin
    global _refresh_is_revoked_cb, _refresh_revoke_cb, _admin_users, _viewer_users
    _jwt_secret = secret
    _jwt_algorithm = algorithm
    _jwt_expire_minutes = expire_minutes
    _jwt_refresh_days = refresh_days
    _trading_pin = trading_pin
    _admin_users = {u.strip() for u in admin_users_csv.split(",") if u.strip()}
    _viewer_users = {u.strip() for u in viewer_users_csv.split(",") if u.strip()}
    _refresh_is_revoked_cb = refresh_is_revoked_cb
    _refresh_revoke_cb = refresh_revoke_cb


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=_jwt_expire_minutes))
    to_encode["exp"] = expire
    return jwt.encode(to_encode, _jwt_secret, algorithm=_jwt_algorithm)


def create_refresh_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(days=_jwt_refresh_days))
    to_encode["exp"] = expire
    to_encode["type"] = "refresh"
    to_encode["jti"] = str(uuid.uuid4())
    return jwt.encode(to_encode, _jwt_secret, algorithm=_jwt_algorithm)


def verify_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, _jwt_secret, algorithms=[_jwt_algorithm])
    except JWTError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {e}")


async def verify_refresh_token(token: str) -> dict[str, Any]:
    payload = verify_token(token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token type")
    jti = payload.get("jti")
    if not isinstance(jti, str):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token jti")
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
