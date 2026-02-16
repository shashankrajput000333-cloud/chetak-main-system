"""Fyers automated authentication -- 6-step TOTP-based auto-login.

Generates a fresh ``access_token`` without manual browser interaction
using the Fyers v3 API login endpoints.

Flow::

    1. send_login_otp(fy_id)       → request_key
    2. generate_totp(secret)       → TOTP code
    3. verify_totp(request_key)    → request_key_2
    4. verify_pin(request_key_2)   → temp_access_token
    5. get_auth_code(temp_token)   → auth_code
    6. validate_auth_code(hash)    → final_access_token

Requires: ``fy_id``, ``totp_key``, ``pin``, ``client_id``, ``secret_key``.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from urllib import parse

import pyotp
import requests

logger = logging.getLogger(__name__)

# ── Fyers API endpoints ──────────────────────────────────────────────────
_BASE_V2 = "https://api-t2.fyers.in/vagator/v2"
_BASE_V3 = "https://api-t1.fyers.in/api/v3"

_URL_SEND_LOGIN_OTP = f"{_BASE_V2}/send_login_otp"
_URL_VERIFY_TOTP = f"{_BASE_V2}/verify_otp"
_URL_VERIFY_PIN = f"{_BASE_V2}/verify_pin"
_URL_TOKEN = f"{_BASE_V3}/token"
_URL_VALIDATE_AUTH_CODE = f"{_BASE_V3}/validate-authcode"

_TIMEOUT = 15  # seconds


def generate_fyers_token(
    *,
    client_id: str,
    secret_key: str,
    fy_id: str,
    totp_key: str,
    pin: str,
    redirect_uri: str = "https://www.google.com",
    app_type: str = "100",
) -> str:
    """Run the full 6-step auto-login and return ``client_id:access_token``.

    Raises:
        RuntimeError: If any step fails.
    """
    # Extract bare app ID (without -100 suffix)
    bare_app_id = client_id.split("-")[0] if "-" in client_id else client_id

    # Pre-compute app ID hash
    app_id_hash = hashlib.sha256(
        f"{bare_app_id}-{app_type}:{secret_key}".encode()
    ).hexdigest()

    # Step 1: Send login OTP
    logger.info("[fyers-auth] Step 1/6: Sending login OTP...")
    resp = requests.post(
        _URL_SEND_LOGIN_OTP,
        json={"fy_id": fy_id, "app_id": "2"},
        timeout=_TIMEOUT,
    )
    _check(resp, "send_login_otp")
    request_key = resp.json()["request_key"]
    logger.info("[fyers-auth] Step 1/6: OTP sent")

    # Step 2: Generate TOTP
    logger.info("[fyers-auth] Step 2/6: Generating TOTP...")
    totp = pyotp.TOTP(totp_key)
    code = totp.now()
    # If TOTP expires in <3s, wait for fresh one
    remaining = totp.interval - time.time() % totp.interval
    if remaining <= 3:
        logger.info("[fyers-auth] TOTP expiring in %.1fs -- waiting...", remaining)
        time.sleep(remaining + 0.5)
        code = totp.now()
    logger.info("[fyers-auth] Step 2/6: TOTP generated")

    # Step 3: Verify TOTP
    logger.info("[fyers-auth] Step 3/6: Verifying TOTP...")
    resp = requests.post(
        _URL_VERIFY_TOTP,
        json={"request_key": request_key, "otp": code},
        timeout=_TIMEOUT,
    )
    _check(resp, "verify_totp")
    request_key_2 = resp.json()["request_key"]
    logger.info("[fyers-auth] Step 3/6: TOTP verified")

    # Step 4: Verify PIN
    logger.info("[fyers-auth] Step 4/6: Verifying PIN...")
    resp = requests.post(
        _URL_VERIFY_PIN,
        json={
            "request_key": request_key_2,
            "identity_type": "pin",
            "identifier": pin,
        },
        timeout=_TIMEOUT,
    )
    _check(resp, "verify_pin")
    temp_token = resp.json().get("data", {}).get("access_token", "")
    if not temp_token:
        raise RuntimeError("verify_pin: no access_token in response")
    logger.info("[fyers-auth] Step 4/6: PIN verified")

    # Step 5: Get auth code
    logger.info("[fyers-auth] Step 5/6: Getting auth code...")
    resp = requests.post(
        _URL_TOKEN,
        json={
            "fyers_id": fy_id,
            "app_id": bare_app_id,
            "redirect_uri": redirect_uri,
            "appType": app_type,
            "code_challenge": "",
            "state": "chetak",
            "scope": "",
            "nonce": "",
            "response_type": "code",
            "create_cookie": True,
        },
        headers={"Authorization": f"Bearer {temp_token}"},
        timeout=_TIMEOUT,
        allow_redirects=False,
    )
    body = resp.json()
    url = body.get("Url", "")
    if not url:
        raise RuntimeError(f"get_auth_code: no Url in response -- {body}")
    auth_code = parse.parse_qs(parse.urlparse(url).query).get("auth_code", [None])[0]
    if not auth_code:
        raise RuntimeError(f"get_auth_code: no auth_code in Url -- {url}")
    logger.info("[fyers-auth] Step 5/6: Auth code obtained")

    # Step 6: Validate auth code → final access token
    logger.info("[fyers-auth] Step 6/6: Validating auth code...")
    resp = requests.post(
        _URL_VALIDATE_AUTH_CODE,
        json={
            "grant_type": "authorization_code",
            "appIdHash": app_id_hash,
            "code": auth_code,
        },
        timeout=_TIMEOUT,
    )
    _check(resp, "validate_auth_code")
    final_token = resp.json().get("access_token", "")
    if not final_token:
        raise RuntimeError("validate_auth_code: no access_token in response")

    # Format: CLIENT_ID:access_token (as Fyers SDK expects)
    formatted = f"{client_id}:{final_token}"
    logger.info("[fyers-auth] Access token generated successfully")
    return formatted


def _check(resp: requests.Response, step: str) -> None:
    """Raise RuntimeError if HTTP response indicates failure."""
    if resp.status_code not in (200, 308):
        raise RuntimeError(
            f"{step}: HTTP {resp.status_code} -- {resp.text[:500]}"
        )
