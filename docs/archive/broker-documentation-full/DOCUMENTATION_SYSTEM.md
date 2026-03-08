# Broker API Documentation System

## Overview

Complete automated system for downloading, tracking, and updating broker API documentation using:
- **Git Clone**: SDK repositories
- **GitHub MCP**: Direct file access
- **Automated Updates**: Scheduled updates
- **Tracking**: Version and update tracking

## System Components

### 1. Download Scripts

#### `download_docs.py`
- Clones/updates SDK repositories via git
- Downloads API documentation (requires requests)
- Tracks all downloads in JSON
- **Usage**: `python download_docs.py`

#### `update_docs.py`
- Checks for repository updates
- Updates repositories if needed
- Interactive update prompts
- **Usage**: `python update_docs.py`

#### `check_updates.py`
- Checks if repositories have new commits
- Shows update status
- **Usage**: `python check_updates.py`

#### `download_complete_docs.py`
- Downloads complete documentation via GitHub API
- Requires requests module
- Downloads HTML documentation pages
- **Usage**: `python download_complete_docs.py`

### 2. Tracking System

#### `download_tracking.json`
Tracks:
- Last update timestamps
- Repository URLs and commits
- Download status
- API documentation status
- Error messages

### 3. Documentation Structure

```
broker-documentation/
├── download_docs.py              # Main download script
├── update_docs.py                 # Update checker/updater
├── check_updates.py               # Update status checker
├── download_complete_docs.py      # Complete docs downloader
├── download_tracking.json         # Tracking file (git tracked)
├── README.md                      # Main readme
├── README_UPDATES.md             # Update guide
├── DOCUMENTATION_SYSTEM.md        # This file
├── zerodha/
│   ├── SUMMARY.md                 # Broker summary
│   ├── ENDPOINTS.md               # API endpoints (updated)
│   ├── kiteconnect-sdk/          # Git cloned SDK
│   └── github-repo/               # MCP downloaded files
│       ├── README.md
│       ├── setup.py
│       └── kiteconnect__init__.py
├── fyers/
│   ├── SUMMARY.md
│   ├── ENDPOINTS.md               # API endpoints (updated)
│   ├── fyers-api-py/              # Git cloned SDK
│   └── github-repo/               # MCP downloaded files
├── shoonya/
│   ├── SUMMARY.md
│   ├── ENDPOINTS.md
│   ├── ShonnyAIO/                 # Git cloned SDK
│   └── github-repo/               # MCP downloaded files
└── upstox/
    ├── SUMMARY.md
    ├── ENDPOINTS.md
    ├── upstox-python-sdk/         # Git cloned SDK
    └── github-repo/               # MCP downloaded files
        └── README.md
```

## Current Status

### ✅ Completed

1. **SDK Repositories**: All 4 brokers cloned and up to date
2. **GitHub Files**: Key files downloaded via MCP
3. **Endpoint Documentation**: Updated with actual API endpoints
4. **Tracking System**: Fully functional
5. **Update Scripts**: Created and tested

### 📊 Repository Status

| Broker | SDK Status | Latest Commit | Last Updated |
|--------|-----------|---------------|--------------|
| Zerodha | ✅ Updated | `6b7b7621` | 2026-01-18 |
| Fyers | ✅ Updated | `983aa5a0` | 2026-01-18 |
| Shoonya | ✅ Updated | `bde621c3` | 2026-01-18 |
| Upstox | ✅ Updated | `0b6dd12a` | 2026-01-18 |

## Usage

### Daily/Weekly Updates

```bash
# Check for updates
python check_updates.py

# Update if needed
python update_docs.py

# Or force update all
python download_docs.py
```

### Download Complete Documentation

```bash
# Install requests first
pip install requests

# Download complete docs
python download_complete_docs.py
```

### View Documentation

- **Summaries**: `{broker}/SUMMARY.md`
- **Endpoints**: `{broker}/ENDPOINTS.md`
- **SDK Code**: `{broker}/{sdk-dir}/`
- **GitHub Files**: `{broker}/github-repo/`

## Automated Maintenance

### Setup Weekly Updates

**Windows:**
```powershell
# Create scheduled task
schtasks /create /tn "UpdateBrokerDocs" /tr "python update_docs.py" /sc weekly /d SUN /st 00:00
```

**Linux/Mac:**
```bash
# Add to crontab
0 0 * * 0 cd /path/to/docs/broker-documentation && python update_docs.py
```

### CI/CD Integration

```yaml
# .github/workflows/update-docs.yml
name: Update Broker Documentation
on:
  schedule:
    - cron: '0 0 * * 0'  # Weekly on Sunday
  workflow_dispatch:

jobs:
  update:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Update docs
        run: |
          cd docs/broker-documentation
          python update_docs.py
```

## Documentation Sources

### Zerodha
- **SDK**: https://github.com/zerodha/pykiteconnect
- **API Docs**: https://kite.trade/docs/connect/v4/
- **Python Docs**: https://kite.trade/docs/pykiteconnect/v4

### Fyers
- **SDK**: https://github.com/FyersDev/fyers-api-sample-code
- **API Docs**: https://myapi.fyers.in/docsv3/
- **Dashboard**: https://myapi.fyers.in/dashboard/

### Shoonya
- **SDK**: https://github.com/ShonnyAIO/ShonnyAIO
- **API Docs**: https://api.shoonya.com/
- **FAQ**: https://faq.shoonya.com/api/

### Upstox
- **SDK**: https://github.com/upstox/upstox-python
- **API Docs**: https://upstox.com/developer/api-documentation

## Best Practices

1. **Regular Updates**: Run `update_docs.py` weekly
2. **Version Tracking**: Monitor SDK versions in `download_tracking.json`
3. **Documentation Sync**: Update endpoint docs when APIs change
4. **GitHub MCP**: Use for downloading specific files
5. **Git Clone**: Use for complete SDK repositories

## Troubleshooting

### Repositories Not Updating
- Check internet connection
- Verify git is installed
- Check repository permissions

### GitHub MCP Not Working
- Verify MCP server configuration
- Check GitHub API rate limits
- Use git clone as fallback

### Documentation Out of Date
- Check `download_tracking.json`
- Run `check_updates.py`
- Manually update if needed

## Next Steps

1. **Set up automated updates** (weekly recommended)
2. **Download complete API docs** (install requests, run download_complete_docs.py)
3. **Extract code examples** from SDK repositories
4. **Update endpoint docs** as APIs evolve
5. **Monitor for API changes** via GitHub releases

## Maintenance Schedule

- **Daily**: Check for critical updates (optional)
- **Weekly**: Run automated updates (recommended)
- **Monthly**: Review and update endpoint documentation
- **Quarterly**: Full documentation audit

## Support

For issues or questions:
1. Check `download_tracking.json` for status
2. Review error messages in tracking file
3. Run `check_updates.py` for diagnostics
4. Check repository commit history

---

**Last System Update**: 2026-01-18
**System Status**: ✅ Operational
**All Repositories**: ✅ Up to Date
