"""Response schemas for auth endpoints."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class RegisterResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    message: str = ""
    username: str = ""


class UserInfoResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    sub: str = ""
    username: str = ""
    role: str = "viewer"


class PinVerifyResponse(BaseModel):
    valid: bool = False
