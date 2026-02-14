# Documentation Download Automation

This directory contains automated scripts to download and track broker API documentation.

## Quick Start

### Python Script (Recommended)

```bash
cd docs/broker-documentation
python download_docs.py
```

This will:
- Clone/update all SDK repositories
- Download API documentation pages
- Track all downloads in `download_tracking.json`

### Bash Script (SDK Repos Only)

```bash
cd docs/broker-documentation
chmod +x download_docs.sh
./download_docs.sh
```

## Scripts

### `download_docs.py`
Main Python script that downloads:
- SDK repositories (via git clone/pull)
- API documentation HTML pages
- Tracks everything in JSON format

**Usage:**
```bash
python download_docs.py
```

### `download_docs.sh`
Bash script for quick SDK repository cloning/updating.

**Usage:**
```bash
./download_docs.sh
```

### `check_updates.py`
Check if downloaded documentation has updates available.

**Usage:**
```bash
python check_updates.py
```

## Tracking

All downloads are tracked in `download_tracking.json`:

```json
{
  "last_updated": "2024-12-19T10:30:00",
  "brokers": {
    "zerodha": {
      "sdk": {
        "repo_url": "https://github.com/zerodha/kiteconnect.git",
        "directory": "zerodha/kiteconnect-sdk",
        "version": "5.0.1",
        "status": "updated",
        "commit": "abc123...",
        "last_check": "2024-12-19T10:30:00"
      },
      "api_docs": {
        "url": "https://kite.trade/docs/connect/v4/",
        "directory": "zerodha/api-docs",
        "api_version": "v4",
        "status": "partial",
        "pages_downloaded": 1
      }
    }
  }
}
```

## Directory Structure After Download

```
broker-documentation/
├── download_docs.py          # Main download script
├── download_docs.sh          # Bash download script
├── check_updates.py          # Update checker
├── download_tracking.json    # Tracking file (git tracked)
├── README_DOWNLOAD.md        # This file
├── zerodha/
│   ├── kiteconnect-sdk/     # Cloned SDK repo
│   └── api-docs/            # Downloaded HTML docs
├── fyers/
│   ├── fyers-api-py/        # Cloned SDK repo
│   └── api-docs/           # Downloaded HTML docs
├── shoonya/
│   ├── ShonnyAIO/          # Cloned SDK repo
│   └── api-docs/           # Downloaded HTML docs
└── upstox/
    ├── upstox-python-sdk/  # Cloned SDK repo
    └── api-docs/           # Downloaded HTML docs
```

## Automated Updates

### Schedule Regular Updates

**Linux/Mac (cron):**
```bash
# Add to crontab (runs weekly)
0 0 * * 0 cd /path/to/docs/broker-documentation && python download_docs.py
```

**Windows (Task Scheduler):**
1. Open Task Scheduler
2. Create Basic Task
3. Set trigger (e.g., Weekly)
4. Action: Start a program
5. Program: `python`
6. Arguments: `download_docs.py`
7. Start in: `docs\broker-documentation`

### Check for Updates

```bash
python check_updates.py
```

## Requirements

### Python Script
- Python 3.6+
- `requests` library: `pip install requests`
- `git` command-line tool

### Bash Script
- `git` command-line tool
- Bash shell

## Manual Download

If automated scripts don't work, see `DOCUMENTATION_DOWNLOAD_GUIDE.md` for manual methods.

## Troubleshooting

### Git Not Found
Install git: https://git-scm.com/downloads

### Python Requests Error
```bash
pip install requests
```

### Permission Denied
```bash
chmod +x download_docs.sh
```

### Network Issues
- Check internet connection
- Some repositories may require authentication
- Some documentation sites may have rate limits

## Notes

- SDK repositories are large (100+ MB each)
- HTML documentation downloads are basic (main pages only)
- For complete documentation, use browser extensions or wget/httrack
- Tracking file is git-tracked, but downloaded content is ignored (see `.gitignore`)

## Integration with CI/CD

Add to your CI/CD pipeline:

```yaml
# Example GitHub Actions
- name: Update Broker Documentation
  run: |
    cd docs/broker-documentation
    python download_docs.py
  schedule:
    - cron: '0 0 * * 0'  # Weekly
```
