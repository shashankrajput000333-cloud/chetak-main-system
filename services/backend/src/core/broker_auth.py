"""Broker OAuth/token management -- obtain, store, and refresh access tokens.

Each Indian broker has a slightly different auth flow:
- Fyers: OAuth2 Authorization Code + optional TOTP
- Zerodha: Request token -> API session (access_token)
- Upstox: OAuth2 Authorization Code
- Shoonya: Username + password + TOTP -> session token

This module:
1. Generates the authorization URL for the user to visit
2. Exchanges the auth code/request token for an access token
3. Stores encrypted tokens in the broker_credentials table
4. Refreshes tokens before expiry (where the broker supports it)
"""
from __future__ import annotations

import hashlib
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import httpx

logger = logging.getLogger(__name__)

__all__ = [
    "BrokerAuthFlow",
    "BrokerTokenSet",
    "FyersAuthFlow",
    "ZerodhaAuthFlow",
    "UpstoxAuthFlow",
    "ShoonyaAuthFlow",
    "BROKER_AUTH_REGISTRY",
    "get_auth_flow",
]


class TokenStatus(str, Enum):
    VALID = "valid"
    EXPIRED = "expired"
    NEEDS_REFRESH = "needs_refresh"
    NOT_OBTAINED = "not_obtained"


@dataclass
class BrokerTokenSet:
    """Broker access token with metadata."""
    broker: str
    access_token: str
    token_type: str = "Bearer"
    refresh_token: str = ""
    expires_at_ms: int = 0  # 0 = unknown/session-based
    obtained_at_ms: int = field(default_factory=lambda: int(time.time() * 1000))
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def status(self) -> TokenStatus:
        if not self.access_token:
            return TokenStatus.NOT_OBTAINED
        if self.expires_at_ms == 0:
            return TokenStatus.VALID
        now_ms = int(time.time() * 1000)
        if now_ms >= self.expires_at_ms:
            return TokenStatus.EXPIRED
        # Refresh 5 minutes before expiry
        if now_ms >= self.expires_at_ms - 300_000:
            return TokenStatus.NEEDS_REFRESH
        return TokenStatus.VALID

    @property
    def is_valid(self) -> bool:
        return self.status == TokenStatus.VALID

    def to_credentials(self) -> dict[str, str]:
        """Convert to the credentials dict expected by broker execution adapters."""
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
        }

    @classmethod
    def from_broker_session(cls, session) -> BrokerTokenSet:
        """Create from IdentityService BrokerSession (written by scout)."""
        return cls(
            broker=session.broker,
            access_token=session.access_token,
            obtained_at_ms=int(session.lease_until * 1000) if session.lease_until else 0,
            raw=session.metadata,
        )


class BrokerAuthFlow(ABC):
    """Abstract base for broker-specific OAuth/auth flows."""

    name: str = "base"

    @abstractmethod
    def get_auth_url(self, credentials: dict[str, str], redirect_uri: str) -> str:
        """Generate the authorization URL for the user to visit."""

    @abstractmethod
    async def exchange_code(
        self, code: str, credentials: dict[str, str], redirect_uri: str,
    ) -> BrokerTokenSet:
        """Exchange authorization code for access token."""

    async def refresh_token(
        self, token_set: BrokerTokenSet, credentials: dict[str, str],
    ) -> BrokerTokenSet:
        """Refresh an expired access token. Not all brokers support this."""
        raise NotImplementedError(f"{self.name} does not support token refresh")

    async def validate_token(
        self, token_set: BrokerTokenSet, credentials: dict[str, str],
    ) -> bool:
        """Check if a token is still valid by making a lightweight API call."""
        return token_set.is_valid


# ---------------------------------------------------------------------------
# Fyers OAuth2
# ---------------------------------------------------------------------------

_FYERS_AUTH_BASE = "https://api-t1.fyers.in/api/v3"
_FYERS_TOKEN_URL = "https://api-t1.fyers.in/api/v3/validate-authcode"


class FyersAuthFlow(BrokerAuthFlow):
    """Fyers API v3 OAuth2 flow."""

    name = "fyers"

    def get_auth_url(self, credentials: dict[str, str], redirect_uri: str) -> str:
        app_id = credentials.get("app_id", "")
        return (
            f"https://api-t1.fyers.in/api/v3/generate-authcode"
            f"?client_id={app_id}"
            f"&redirect_uri={redirect_uri}"
            f"&response_type=code"
            f"&state=chetak"
        )

    async def exchange_code(
        self, code: str, credentials: dict[str, str], redirect_uri: str,
    ) -> BrokerTokenSet:
        app_id = credentials.get("app_id", "")
        secret_key = credentials.get("secret_key", "")
        app_id_hash = hashlib.sha256(
            f"{app_id}:{secret_key}".encode()
        ).hexdigest()

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                _FYERS_TOKEN_URL,
                json={
                    "grant_type": "authorization_code",
                    "appIdHash": app_id_hash,
                    "code": code,
                },
            )
            data = resp.json()

        if data.get("s") != "ok":
            raise ValueError(f"Fyers token exchange failed: {data.get('message', data)}")

        access_token = data.get("access_token", "")
        return BrokerTokenSet(
            broker="fyers",
            access_token=access_token,
            raw=data,
        )

    async def validate_token(
        self, token_set: BrokerTokenSet, credentials: dict[str, str],
    ) -> bool:
        app_id = credentials.get("app_id", "")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{_FYERS_AUTH_BASE}/profile",
                    headers={"Authorization": f"{app_id}:{token_set.access_token}"},
                )
                return resp.json().get("s") == "ok"
        except httpx.HTTPError:
            return False


# ---------------------------------------------------------------------------
# Zerodha (Kite Connect)
# ---------------------------------------------------------------------------

_KITE_TOKEN_URL = "https://api.kite.trade/session/token"
_KITE_PROFILE_URL = "https://api.kite.trade/user/profile"


class ZerodhaAuthFlow(BrokerAuthFlow):
    """Kite Connect request token -> access token flow."""

    name = "zerodha"

    def get_auth_url(self, credentials: dict[str, str], redirect_uri: str) -> str:
        api_key = credentials.get("api_key", "")
        return f"https://kite.zerodha.com/connect/login?v=3&api_key={api_key}"

    async def exchange_code(
        self, code: str, credentials: dict[str, str], redirect_uri: str,
    ) -> BrokerTokenSet:
        api_key = credentials.get("api_key", "")
        api_secret = credentials.get("api_secret", "")
        checksum = hashlib.sha256(
            f"{api_key}{code}{api_secret}".encode()
        ).hexdigest()

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                _KITE_TOKEN_URL,
                data={
                    "api_key": api_key,
                    "request_token": code,
                    "checksum": checksum,
                },
            )
            data = resp.json()

        if data.get("status") != "success":
            raise ValueError(f"Zerodha token exchange failed: {data.get('message', data)}")

        session_data = data.get("data", {})
        access_token = session_data.get("access_token", "")
        refresh_token = session_data.get("refresh_token", "")
        return BrokerTokenSet(
            broker="zerodha",
            access_token=access_token,
            refresh_token=refresh_token,
            raw=data,
        )

    async def validate_token(
        self, token_set: BrokerTokenSet, credentials: dict[str, str],
    ) -> bool:
        api_key = credentials.get("api_key", "")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    _KITE_PROFILE_URL,
                    headers={
                        "X-Kite-Version": "3",
                        "Authorization": f"token {api_key}:{token_set.access_token}",
                    },
                )
                return resp.json().get("status") == "success"
        except httpx.HTTPError:
            return False


# ---------------------------------------------------------------------------
# Upstox OAuth2
# ---------------------------------------------------------------------------

_UPSTOX_AUTH_URL = "https://api.upstox.com/v2/login/authorization/dialog"
_UPSTOX_TOKEN_URL = "https://api.upstox.com/v2/login/authorization/token"
_UPSTOX_PROFILE_URL = "https://api.upstox.com/v2/user/profile"


class UpstoxAuthFlow(BrokerAuthFlow):
    """Upstox API v2 OAuth2 flow."""

    name = "upstox"

    def get_auth_url(self, credentials: dict[str, str], redirect_uri: str) -> str:
        api_key = credentials.get("api_key", "")
        return (
            f"{_UPSTOX_AUTH_URL}"
            f"?client_id={api_key}"
            f"&redirect_uri={redirect_uri}"
            f"&response_type=code"
        )

    async def exchange_code(
        self, code: str, credentials: dict[str, str], redirect_uri: str,
    ) -> BrokerTokenSet:
        api_key = credentials.get("api_key", "")
        api_secret = credentials.get("api_secret", "")

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                _UPSTOX_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": api_key,
                    "client_secret": api_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            data = resp.json()

        if data.get("status") == "error" or "access_token" not in data:
            raise ValueError(f"Upstox token exchange failed: {data}")

        access_token = data.get("access_token", "")
        expires_in = data.get("expires_in", 0)
        expires_at = int(time.time() * 1000) + (expires_in * 1000) if expires_in else 0
        return BrokerTokenSet(
            broker="upstox",
            access_token=access_token,
            expires_at_ms=expires_at,
            raw=data,
        )

    async def validate_token(
        self, token_set: BrokerTokenSet, credentials: dict[str, str],
    ) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    _UPSTOX_PROFILE_URL,
                    headers={"Authorization": f"Bearer {token_set.access_token}"},
                )
                return resp.json().get("status") == "success"
        except httpx.HTTPError:
            return False


# ---------------------------------------------------------------------------
# Shoonya (session-based login)
# ---------------------------------------------------------------------------

_SHOONYA_LOGIN_URL = "https://api.shoonya.com/NorenWClientTP/QuickAuth"


class ShoonyaAuthFlow(BrokerAuthFlow):
    """Shoonya session-based auth (no OAuth, uses credentials + TOTP)."""

    name = "shoonya"

    def get_auth_url(self, credentials: dict[str, str], redirect_uri: str) -> str:
        return ""  # Shoonya doesn't use browser-based OAuth

    async def exchange_code(
        self, code: str, credentials: dict[str, str], redirect_uri: str,
    ) -> BrokerTokenSet:
        """For Shoonya, 'code' is treated as the TOTP value."""
        user_id = credentials.get("user_id", "")
        password = credentials.get("password", "")
        vendor_code = credentials.get("vendor_code", "")
        api_key = credentials.get("api_key", "")
        imei = credentials.get("imei", "chetak_platform")

        pwd_hash = hashlib.sha256(password.encode()).hexdigest()

        payload: dict[str, Any] = {
            "source": "API",
            "apkversion": "1.0.0",
            "uid": user_id,
            "pwd": pwd_hash,
            "factor2": code,  # TOTP
            "vc": vendor_code,
            "appkey": hashlib.sha256(f"{user_id}|{api_key}".encode()).hexdigest(),
            "imei": imei,
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                _SHOONYA_LOGIN_URL,
                json=payload,
            )
            data = resp.json()

        if data.get("stat") != "Ok":
            raise ValueError(f"Shoonya login failed: {data.get('emsg', data)}")

        return BrokerTokenSet(
            broker="shoonya",
            access_token=data.get("susertoken", ""),
            raw=data,
        )


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

BROKER_AUTH_REGISTRY: dict[str, BrokerAuthFlow] = {
    "fyers": FyersAuthFlow(),
    "zerodha": ZerodhaAuthFlow(),
    "upstox": UpstoxAuthFlow(),
    "shoonya": ShoonyaAuthFlow(),
}


def get_auth_flow(broker: str) -> BrokerAuthFlow:
    """Get the auth flow for a broker. Raises KeyError if not found."""
    if broker not in BROKER_AUTH_REGISTRY:
        available = ", ".join(sorted(BROKER_AUTH_REGISTRY.keys()))
        raise KeyError(f"No auth flow for '{broker}'. Available: {available}")
    return BROKER_AUTH_REGISTRY[broker]
