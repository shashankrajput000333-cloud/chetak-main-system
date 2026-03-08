> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Fyers Automated Login Implementation

## Overview

The Fyers broker now supports **automated login** that automatically generates access tokens from credentials, eliminating the need for manual token entry.

## Authentication Flow

Based on `default-basic-app/Fyers/auto_login_totp.py`, the automated login follows these steps:

### Step 1: Send Login OTP
- Endpoint: `POST https://api-t2.fyers.in/vagator/v2/send_login_otp`
- Requires: `fy_id`, `app_id`
- Returns: `request_key`

### Step 2: Generate TOTP
- Uses `pyotp` library to generate TOTP from secret key
- Handles TOTP expiration automatically

### Step 3: Verify TOTP
- Endpoint: `POST https://api-t2.fyers.in/vagator/v2/verify_otp`
- Requires: `request_key`, `otp`
- Returns: `request_key` (for next step)

### Step 4: Verify PIN
- Endpoint: `POST https://api-t2.fyers.in/vagator/v2/verify_pin`
- Requires: `request_key`, `pin`
- Returns: Temporary `access_token`

### Step 5: Get Auth Code
- Endpoint: `POST https://api-t1.fyers.in/api/v3/token`
- Requires: `fy_id`, `app_id`, `redirect_uri`, `app_type`, temporary `access_token`
- Returns: `auth_code` (from redirect URL)

### Step 6: Validate Auth Code
- Endpoint: `POST https://api-t1.fyers.in/api/v3/validate-authcode`
- Requires: `appIdHash` (SHA-256 of `appId-appType:appSecret`), `auth_code`
- Returns: Final `access_token`

### Final Format
- Access token format: `APP_ID-APP_TYPE:access_token`
- Example: `J57JLX0MJZ-100:eyJ0eXAiOiJKV1QiLCJhbGc...`

## Configuration

### Option 1: Automated Login (Recommended)

```yaml
brokers:
  fyers:
    enabled: true
    client_id: "J57JLX0MJZ-100"  # App ID
    secret_key: "K2WJ0DJ5WB"      # App Secret
    redirect_uri: "https://www.google.com"
    app_type: "100"
    # Automated login credentials:
    fy_id: "XS74676"              # Your Fyers ID
    totp_key: "WACRJFQ6PTPINRIUXIWYAPKNXXMEGQED"  # TOTP secret
    pin: "0777"                   # Your PIN
    access_token: ""               # Leave empty for auto-generation
```

### Option 2: Manual Token (Legacy)

```yaml
brokers:
  fyers:
    enabled: true
    client_id: "J57JLX0MJZ-100"
    access_token: "J57JLX0MJZ-100:eyJ0eXAiOiJKV1QiLCJhbGc..."  # Pre-generated token
```

## Implementation Details

### Files Created/Modified

1. **`backend/app/brokers/fyers_auth.py`** (NEW)
   - `FyersAuth` class implementing the complete login flow
   - All 6 steps of authentication
   - Error handling and logging

2. **`backend/app/brokers/fyers.py`** (MODIFIED)
   - Added `_automated_login()` method
   - Updated `connect()` to try automated login if token is missing
   - Fixed WebSocket token format handling

3. **`backend/requirements.txt`** (MODIFIED)
   - Added `pyotp==2.9.0` for TOTP generation

4. **`backend/config/config.yaml.example`** (MODIFIED)
   - Added automated login fields documentation

5. **`backend/config/config.json.example`** (MODIFIED)
   - Added automated login fields documentation

## Usage

### Testing Automated Login

```bash
# Test with automated login credentials
docker-compose exec backend python scripts/test_broker_connection_generic.py fyers
```

The broker will automatically:
1. Detect missing `access_token`
2. Use `fy_id`, `totp_key`, and `pin` to generate token
3. Connect using the generated token

### Programmatic Usage

```python
from app.brokers.factory import broker_factory

# Config with automated login credentials
config = {
    "client_id": "J57JLX0MJZ-100",
    "secret_key": "K2WJ0DJ5WB",
    "fy_id": "XS74676",
    "totp_key": "WACRJFQ6PTPINRIUXIWYAPKNXXMEGQED",
    "pin": "0777",
    "redirect_uri": "https://www.google.com",
    "app_type": "100"
}

broker = broker_factory.create_broker("fyers", config)
await broker.connect()  # Will automatically generate token if needed
```

## Security Notes

1. **TOTP Key**: Store securely, never commit to git
2. **PIN**: Store securely, never commit to git
3. **Secret Key**: Store securely, never commit to git
4. **Access Token**: Auto-generated tokens are valid for the session
5. **Token Refresh**: Implement token refresh mechanism (future enhancement)

## Error Handling

The automated login flow includes comprehensive error handling:
- Network errors
- Invalid credentials
- TOTP expiration
- API rate limiting
- Token validation failures

All errors are logged with detailed information for debugging.

## Benefits

1. **No Manual Token Entry**: Fully automated login
2. **Always Fresh Tokens**: Generates tokens on-demand
3. **Secure**: Uses TOTP and PIN authentication
4. **Backward Compatible**: Still works with pre-generated tokens
5. **Generic**: Test script works for all brokers

## Future Enhancements

1. Token caching and refresh mechanism
2. Token expiration detection and auto-refresh
3. Support for other authentication methods
4. Multi-factor authentication options
