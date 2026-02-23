"""Upstox automated authentication -- 5-step TOTP-based auto-login.

Generates a fresh ``access_token`` without manual browser interaction
by calling the same internal endpoints that the Upstox login web page uses.

Flow::

    0. get_oauth_dialog()          → user_id (from redirect URL)
    1. generate_otp(mobile)        → validateOTPToken
    2. verify_totp(totp_secret)    → user profile
    3. submit_pin(pin)             → redirectUri
    4. oauth_authorize()           → auth_code (from redirect)
    5. exchange_token(auth_code)   → access_token

**IMPORTANT**: Upstox uses Cloudflare protection on their login service.
Standard ``requests`` / ``httpx`` will be blocked with 403.  This module
uses ``curl_cffi`` for TLS fingerprint impersonation (mimics Chrome).

Requires: ``mobile_number``, ``password``, ``pin``, ``totp_secret``,
          ``api_key`` (client_id), ``api_secret`` (client_secret).

Token validity: until 3:30 AM IST next day.  No refresh tokens -- must
re-run auto-login daily.

References:
    - Reverse-engineered from upstox-totp (MIT license)
    - Endpoints: service.upstox.com (internal login APIs)
    - Official API: api.upstox.com/v2 (OAuth token exchange)
"""

from __future__ import annotations

import base64
import logging
import string
import time
from random import choices
from urllib import parse

import pyotp

logger = logging.getLogger(__name__)

# ── Upstox internal API endpoints ─────────────────────────────────────────
_API_BASE = "https://api.upstox.com/v2"
_SERVICE_BASE = "https://service.upstox.com"

_URL_AUTH_DIALOG = f"{_API_BASE}/login/authorization/dialog"
_URL_GENERATE_OTP = f"{_SERVICE_BASE}/login/open/v6/auth/1fa/otp/generate"
_URL_VERIFY_TOTP = f"{_SERVICE_BASE}/login/open/v4/auth/1fa/otp-totp/verify"
_URL_2FA = f"{_SERVICE_BASE}/login/open/v3/auth/2fa"
_URL_OAUTH_AUTHORIZE = f"{_SERVICE_BASE}/login/v2/oauth/authorize"
_URL_TOKEN_EXCHANGE = f"{_API_BASE}/login/authorization/token"

_INTERNAL_REDIRECT = "https://api-v2.upstox.com/login/authorization/redirect"
_TIMEOUT = 15  # seconds


def _generate_request_id() -> str:
    """Generate Upstox-style request ID: ``WPRO-`` + 10 random alphanum."""
    return "WPRO-" + "".join(choices(string.ascii_letters + string.digits, k=10))


def _browser_headers(request_id: str) -> dict[str, str]:
    """Generate browser-impersonation headers required by Cloudflare."""
    return {
        "accept": "*/*",
        "accept-language": "en-US,en;q=0.9",
        "content-type": "application/json",
        "origin": "https://login.upstox.com",
        "referer": "https://login.upstox.com",
        "sec-ch-ua": '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "cross-site",
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/140.0.0.0 Safari/537.36"
        ),
        "x-device-details": (
            "platform=WEB|osName=Windows/10|osVersion=10.0|"
            "appVersion=3.80.0|modelName=Chrome|manufacturer=Google"
        ),
        "x-request-id": request_id,
    }


def generate_upstox_token(
    *,
    api_key: str,
    api_secret: str,
    mobile_number: str,
    password: str,  # noqa: ARG001 -- reserved for future password-based login fallback
    pin: str,
    totp_secret: str,
    redirect_uri: str = "https://www.google.com",
) -> str:
    """Run the full 5-step auto-login and return the access token.

    Raises:
        RuntimeError: If any step fails.
        ImportError: If ``curl_cffi`` is not installed.
    """
    try:
        from curl_cffi import requests as curl_requests
    except ImportError as exc:
        raise ImportError(
            "curl_cffi is required for Upstox auto-login "
            "(Cloudflare TLS fingerprinting). "
            "Install via: pip install curl_cffi"
        ) from exc

    request_id = _generate_request_id()
    headers = _browser_headers(request_id)

    # Create session with Chrome TLS fingerprint impersonation
    session = curl_requests.Session(impersonate="chrome131", headers=headers)

    try:
        # Step 0: Get user_id from OAuth dialog redirect
        logger.info("[upstox-auth] Step 0/5: Getting user_id from OAuth dialog...")
        resp = session.get(
            _URL_AUTH_DIALOG,
            params={
                "response_type": "code",
                "client_id": api_key,
                "redirect_uri": redirect_uri,
            },
            allow_redirects=True,
            timeout=_TIMEOUT,
        )
        # Parse the final URL to extract user_id, client_id, user_type
        final_url = str(resp.url)
        qs = parse.parse_qs(parse.urlparse(final_url).query)
        user_id = qs.get("user_id", [""])[0]
        if not user_id:
            # Some flows may not return user_id in redirect -- use mobile
            user_id = mobile_number
        logger.info("[upstox-auth] Step 0/5: user_id=%s", user_id[:4] + "***")

        # Step 1: Generate OTP
        logger.info("[upstox-auth] Step 1/5: Sending OTP...")
        resp = session.post(
            _URL_GENERATE_OTP,
            json={"data": {"mobileNumber": mobile_number, "userId": user_id}},
            timeout=_TIMEOUT,
        )
        body = resp.json()
        if not body.get("success"):
            raise RuntimeError(f"generate_otp: {body}")
        validate_otp_token = body["data"]["validateOTPToken"]
        is_totp_enabled = body["data"].get("isTotpEnabled", False)
        logger.info("[upstox-auth] Step 1/5: OTP sent (totp_enabled=%s)", is_totp_enabled)

        # Step 2: Verify TOTP
        logger.info("[upstox-auth] Step 2/5: Generating and verifying TOTP...")
        totp = pyotp.TOTP(totp_secret)
        code = totp.now()
        # If TOTP expires in <3s, wait for fresh one
        remaining = totp.interval - time.time() % totp.interval
        if remaining <= 3:
            logger.info("[upstox-auth] TOTP expiring in %.1fs -- waiting...", remaining)
            time.sleep(remaining + 0.5)
            code = totp.now()

        resp = session.post(
            _URL_VERIFY_TOTP,
            json={"data": {"otp": code, "validateOtpToken": validate_otp_token}},
            timeout=_TIMEOUT,
        )
        body = resp.json()
        if not body.get("success"):
            raise RuntimeError(f"verify_totp: {body}")
        logger.info("[upstox-auth] Step 2/5: TOTP verified")

        # Step 3: Submit PIN (2FA)
        logger.info("[upstox-auth] Step 3/5: Submitting PIN...")
        pin_b64 = base64.b64encode(pin.encode()).decode()
        resp = session.post(
            _URL_2FA,
            params={
                "client_id": api_key,
                "redirect_uri": _INTERNAL_REDIRECT,
            },
            json={
                "data": {
                    "twoFAMethod": "SECRET_PIN",
                    "inputText": pin_b64,
                },
            },
            timeout=_TIMEOUT,
        )
        body = resp.json()
        if not body.get("success"):
            raise RuntimeError(f"submit_pin: {body}")
        logger.info("[upstox-auth] Step 3/5: PIN verified")

        # Step 4: OAuth authorization approval
        logger.info("[upstox-auth] Step 4/5: OAuth authorization...")
        resp = session.post(
            _URL_OAUTH_AUTHORIZE,
            params={
                "client_id": api_key,
                "redirect_uri": _INTERNAL_REDIRECT,
                "requestId": request_id,
                "response_type": "code",
            },
            json={"data": {"userOAuthApproval": True}},
            timeout=_TIMEOUT,
        )
        body = resp.json()
        if not body.get("success"):
            raise RuntimeError(f"oauth_authorize: {body}")

        redirect_url = body["data"]["redirectUri"]
        auth_code = parse.parse_qs(parse.urlparse(redirect_url).query).get("code", [None])[0]
        if not auth_code:
            raise RuntimeError(f"oauth_authorize: no code in redirectUri -- {redirect_url}")
        logger.info("[upstox-auth] Step 4/5: Auth code obtained")

        # Step 5: Exchange auth code for access token (standard OAuth)
        logger.info("[upstox-auth] Step 5/5: Exchanging auth code for token...")
        resp = session.post(
            _URL_TOKEN_EXCHANGE,
            data={
                "code": auth_code,
                "client_id": api_key,
                "client_secret": api_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            headers={
                **headers,
                "content-type": "application/x-www-form-urlencoded",
            },
            timeout=_TIMEOUT,
        )
        body = resp.json()
        access_token = body.get("access_token", "")
        if not access_token:
            raise RuntimeError(f"token_exchange: no access_token -- {body}")

        logger.info("[upstox-auth] Access token generated successfully")
        return access_token

    finally:
        session.close()
