"""Auth endpoints -- login, register, refresh."""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel

from ....core.auth import (
    create_access_token,
    create_refresh_token,
    get_current_user,
    resolve_user_role,
    revoke_refresh_token,
    verify_refresh_token,
    verify_token,
    verify_trading_pin,
)
from ....core.rate_limit import rate_limiter
from ....core.security import verify_password
from ....core.session_revocation import revoke_session
from ....repositories.base import UserRepository
from ...deps import get_user_repo
from ..schemas.auth import PinVerifyResponse, RegisterResponse, UserInfoResponse

router = APIRouter()

login_limiter = rate_limiter.dependency("auth_login", max_requests=5, window_seconds=60)
refresh_limiter = rate_limiter.dependency("auth_refresh", max_requests=20, window_seconds=60)
pin_limiter = rate_limiter.dependency("auth_pin_verify", max_requests=3, window_seconds=60)
register_limiter = rate_limiter.dependency("auth_register", max_requests=5, window_seconds=60)
logout_limiter = rate_limiter.dependency("auth_logout", max_requests=20, window_seconds=60)
csrf_limiter = rate_limiter.dependency("auth_csrf", max_requests=60, window_seconds=60)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str = "viewer"


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str


class CsrfTokenResponse(BaseModel):
    csrf_token: str


@router.post("/login", response_model=TokenResponse)
async def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    user_repo: UserRepository = Depends(get_user_repo),
    _: None = Depends(login_limiter),
):
    from fastapi import HTTPException

    # Look up user from DB and verify password
    try:
        user_record = await user_repo.get_by_username(req.username)
    except HTTPException:
        # DB unavailable -- fall through to denial
        user_record = None

    if user_record is None or not user_record.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    if not verify_password(req.password, user_record.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    role = user_record.role or resolve_user_role(req.username)
    access_token = create_access_token({"sub": req.username, "role": role})
    refresh_token = create_refresh_token({"sub": req.username, "role": role})
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    return TokenResponse(access_token=access_token, role=role)


@router.post("/refresh", response_model=RefreshResponse)
async def refresh_token(
    request: Request,
    response: Response,
    _: None = Depends(refresh_limiter),
):
    refresh_token_cookie = request.cookies.get("refresh_token")
    if not refresh_token_cookie:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token",
        )
    payload = await verify_refresh_token(refresh_token_cookie)
    await revoke_refresh_token(refresh_token_cookie)
    sub = str(payload.get("sub", ""))
    role = str(payload.get("role", "viewer"))
    access_token = create_access_token({"sub": sub, "role": role})
    rotated_refresh = create_refresh_token({"sub": sub, "role": role})
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        key="refresh_token",
        value=rotated_refresh,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/",
    )
    return RefreshResponse(access_token=access_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    _: None = Depends(logout_limiter),
):
    refresh_token_cookie = request.cookies.get("refresh_token")
    logout_username = ""
    request_id = str(getattr(request.state, "request_id", request.headers.get("X-Request-ID", "")))
    if refresh_token_cookie:
        try:
            payload = verify_token(refresh_token_cookie)
            logout_username = str(payload.get("sub", ""))
        except (ValueError, KeyError, TypeError):
            # Token is malformed or expired -- proceed with cookie cleanup
            logout_username = ""
        await revoke_refresh_token(refresh_token_cookie)
    if logout_username:
        redis_manager = getattr(request.app.state, "redis_manager", None)
        revoke_channel = str(getattr(request.app.state, "session_revoke_channel", "auth:session_revoked"))
        await revoke_session(
            username=logout_username,
            request_id=request_id,
            redis_manager=redis_manager,
            revoke_channel=revoke_channel,
        )
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=RegisterResponse)
async def register(
    req: RegisterRequest,
    request: Request,
    user_repo: UserRepository = Depends(get_user_repo),
    _: None = Depends(register_limiter),
):
    from fastapi import HTTPException

    from ....core.security import hash_password
    from ....repositories.base import UserRecord

    existing = await user_repo.get_by_username(req.username)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already taken",
        )
    hashed = hash_password(req.password)
    import uuid
    user_record = UserRecord(
        user_id=str(uuid.uuid4()),
        username=req.username,
        email=req.email,
        role="trader",
        hashed_password=hashed,
    )
    await user_repo.insert(user_record)
    return {"message": "User registered", "username": req.username}


@router.get("/me", response_model=UserInfoResponse)
async def get_current_user_info(user: dict = Depends(get_current_user)):
    return {"username": user.get("sub"), "role": user.get("role", "viewer")}


@router.post("/pin-verify", response_model=PinVerifyResponse)
async def pin_verify(
    _: None = Depends(pin_limiter),
    __: None = Depends(verify_trading_pin),
):
    return {"ok": True}


@router.get("/csrf", response_model=CsrfTokenResponse)
async def issue_csrf_token(
    request: Request,
    response: Response,
    _: None = Depends(csrf_limiter),
    __: dict = Depends(get_current_user),
):
    csrf_token = secrets.token_urlsafe(32)
    csrf_cookie_name = str(getattr(request.app.state, "csrf_cookie_name", "csrf_token"))
    response.set_cookie(
        key=csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=True,
        samesite="strict",
        path="/",
    )
    return CsrfTokenResponse(csrf_token=csrf_token)
