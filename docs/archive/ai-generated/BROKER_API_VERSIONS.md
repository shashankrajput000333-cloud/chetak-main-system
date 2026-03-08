> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Broker API Versions Reference

This document lists all broker API versions currently used in the system. Use this table to download and maintain documentation for each broker API version.

## Broker API Versions Table

| Broker | SDK Package Name | SDK Version (Installed) | API Version (Current) | Available Versions | Documentation URL | Notes |
|--------|-----------------|------------------------|---------------------|-------------------|-------------------|-------|
| **Zerodha** | `kiteconnect` | 5.0.1 | v4 (zerodha_v4) | v3, v4 | https://kite.trade/docs/connect/v4/ | KiteConnect v5.0 SDK, API v4 |
| **Fyers** | `fyers-apiv3` | 3.1.7 | v3 (fyers_v3) | v2, v3 | https://myapi.fyers.in/docsv3/ | Fyers API v3 |
| **Shoonya/Finvasia** | `NorenRestApiPy` | Latest | v1 (shoonya_v1) | v1 | https://api.shoonya.com/ | Noren API |
| **Upstox** | `upstox-python-sdk` | 2.11.0 | v3 (upstox_v3) | v2, v3 | https://upstox.com/developer/api-documentation | API version 2.0 (default), SDK v2.11.0 |

## Detailed Version Information

### Zerodha (KiteConnect)
- **SDK Package**: `kiteconnect==5.0.1`
- **Current API Version**: v4 (zerodha_v4)
- **Available Versions**: v3, v4
- **Default Version**: v4
- **Documentation**: 
  - API v4: https://kite.trade/docs/connect/v4/
  - SDK: https://github.com/zerodha/kiteconnect
- **Changelog (v4)**:
  - Updated to KiteConnect v5.0
  - Improved WebSocket handling
  - Better error handling

### Fyers
- **SDK Package**: `fyers-apiv3==3.1.7`
- **Current API Version**: v3 (fyers_v3)
- **Available Versions**: v2, v3
- **Default Version**: v3
- **Documentation**: 
  - API v3: https://myapi.fyers.in/docsv3/
  - GitHub: https://github.com/FyersDev/fyers-api-py
- **Notes**: Uses fyers-apiv3 SDK

### Shoonya/Finvasia
- **SDK Package**: `NorenRestApiPy` (latest)
- **Current API Version**: v1 (shoonya_v1)
- **Available Versions**: v1
- **Default Version**: v1
- **Documentation**: 
  - API: https://api.shoonya.com/
  - GitHub: https://github.com/ShonnyAIO/ShonnyAIO
- **Notes**: Uses Noren API

### Upstox
- **SDK Package**: `upstox-python-sdk==2.11.0`
- **Current API Version**: v3 (upstox_v3)
- **Available Versions**: v2, v3
- **Default Version**: v3
- **API Version Parameter**: 2.0 (default, configurable)
- **Documentation**: 
  - API: https://upstox.com/developer/api-documentation
  - GitHub: https://github.com/upstox/upstox-python-sdk
- **Notes**: SDK v2.11.0, API version parameter defaults to "2.0"

## Package Installation Versions

From `requirements.txt`:
```txt
kiteconnect==5.0.1
fyers-apiv3==3.1.7
upstox-python-sdk==2.11.0
NorenRestApiPy  # (latest version)
```

## Version Management

The system uses a centralized version manager (`app/brokers/version_manager.py`) to:
- Track current and available versions for each broker
- Support version switching
- Maintain changelog information
- Check installed package versions

## Documentation Download Guide

### Recommended Folder Structure
```
docs/
├── broker-documentation/
│   ├── zerodha/
│   │   ├── kiteconnect-v5.0.1-sdk-docs/
│   │   └── api-v4-docs/
│   ├── fyers/
│   │   ├── fyers-apiv3-v3.1.7-sdk-docs/
│   │   └── api-v3-docs/
│   ├── shoonya/
│   │   └── noren-api-docs/
│   └── upstox/
│       ├── upstox-python-sdk-v2.11.0-docs/
│       └── api-v2.0-docs/
```

### Documentation Sources

1. **Zerodha KiteConnect**
   - API Documentation: https://kite.trade/docs/connect/v4/
   - SDK GitHub: https://github.com/zerodha/kiteconnect
   - Download: Clone repo or download ZIP from GitHub releases

2. **Fyers API**
   - API Documentation: https://myapi.fyers.in/docsv3/
   - SDK GitHub: https://github.com/FyersDev/fyers-api-py
   - Download: Clone repo or download ZIP from GitHub releases

3. **Shoonya/Finvasia**
   - API Documentation: https://api.shoonya.com/
   - SDK GitHub: https://github.com/ShonnyAIO/ShonnyAIO
   - Download: Clone repo or download ZIP from GitHub releases

4. **Upstox**
   - API Documentation: https://upstox.com/developer/api-documentation
   - SDK GitHub: https://github.com/upstox/upstox-python-sdk
   - Download: Clone repo or download ZIP from GitHub releases

## Version Update Process

When updating broker API versions:

1. Download new documentation for the version
2. Update `version_manager.py` with new version info
3. Update `requirements.txt` with new SDK version
4. Test integration thoroughly
5. Update this document

## Last Updated

Generated from codebase analysis on: 2024-12-19
