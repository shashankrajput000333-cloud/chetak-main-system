# Documentation Download Guide

This guide helps you download and organize the complete API documentation for each broker.

## Quick Download Links

### Zerodha KiteConnect
- **API Docs**: https://kite.trade/docs/connect/v4/
- **SDK GitHub**: https://github.com/zerodha/kiteconnect
- **Download Method**: 
  1. Clone repo: `git clone https://github.com/zerodha/kiteconnect.git`
  2. Or download ZIP from GitHub releases
  3. Documentation is in the repo/docs folder

### Fyers API v3
- **API Docs**: https://myapi.fyers.in/docsv3/
- **SDK GitHub**: https://github.com/FyersDev/fyers-api-py
- **Download Method**:
  1. Clone repo: `git clone https://github.com/FyersDev/fyers-api-py.git`
  2. Check for Postman collection in repo
  3. Documentation available online (may need to save pages)

### Shoonya/Finvasia
- **API Docs**: https://api.shoonya.com/
- **SDK GitHub**: https://github.com/ShonnyAIO/ShonnyAIO
- **Download Method**:
  1. Clone repo: `git clone https://github.com/ShonnyAIO/ShonnyAIO.git`
  2. Python PDF guide available (check FAQ section)
  3. Documentation pages can be saved

### Upstox
- **API Docs**: https://upstox.com/developer/api-documentation
- **SDK GitHub**: https://github.com/upstox/upstox-python-sdk
- **Download Method**:
  1. Clone repo: `git clone https://github.com/upstox/upstox-python-sdk.git`
  2. Documentation available online
  3. Postman collections may be available

## Recommended Tools for Downloading

### Browser Extensions
- **SingleFile** - Save complete web pages as single HTML files
- **Save Page WE** - Save web pages with all resources
- **Web Scraper** - Extract structured data from websites

### Command Line Tools
- **wget** - Download entire websites: `wget --mirror --convert-links https://kite.trade/docs/connect/v4/`
- **httrack** - Website copier: `httrack https://kite.trade/docs/connect/v4/`
- **curl** - Download specific pages: `curl -o page.html https://url.com`

### Python Scripts
```python
# Example: Download documentation pages
import requests
from bs4 import BeautifulSoup
import os

def download_docs(base_url, output_dir):
    # Implementation for downloading docs
    pass
```

## Directory Structure After Download

```
broker-documentation/
├── zerodha/
│   ├── SUMMARY.md (already created)
│   ├── kiteconnect-sdk/ (from GitHub)
│   ├── api-docs/ (downloaded HTML/PDF)
│   └── examples/ (code examples)
├── fyers/
│   ├── SUMMARY.md (already created)
│   ├── fyers-api-py/ (from GitHub)
│   ├── api-docs/ (downloaded HTML)
│   └── postman-collection/ (if available)
├── shoonya/
│   ├── SUMMARY.md (already created)
│   ├── ShonnyAIO/ (from GitHub)
│   ├── api-docs/ (downloaded HTML/PDF)
│   └── python-guide.pdf (if available)
└── upstox/
    ├── SUMMARY.md (already created)
    ├── upstox-python-sdk/ (from GitHub)
    ├── api-docs/ (downloaded HTML)
    └── postman-collection/ (if available)
```

## Automated Download Script

Create a script to automate downloads:

```bash
#!/bin/bash
# download-broker-docs.sh

BASE_DIR="advance-trading-app-cursor/docs/broker-documentation"

# Zerodha
cd "$BASE_DIR/zerodha"
git clone https://github.com/zerodha/kiteconnect.git kiteconnect-sdk || echo "Already cloned"

# Fyers
cd "$BASE_DIR/fyers"
git clone https://github.com/FyersDev/fyers-api-py.git fyers-api-py || echo "Already cloned"

# Shoonya
cd "$BASE_DIR/shoonya"
git clone https://github.com/ShonnyAIO/ShonnyAIO.git ShonnyAIO || echo "Already cloned"

# Upstox
cd "$BASE_DIR/upstox"
git clone https://github.com/upstox/upstox-python-sdk.git upstox-python-sdk || echo "Already cloned"

echo "SDK repositories cloned. Now download HTML documentation manually or use wget/httrack."
```

## Manual Download Steps

### For Each Broker:

1. **Clone SDK Repository**
   ```bash
   cd broker-documentation/[broker-name]
   git clone [repository-url]
   ```

2. **Download HTML Documentation**
   - Use browser extension to save pages
   - Or use wget/httrack for bulk download
   - Save to `api-docs/` folder

3. **Download PDF Guides** (if available)
   - Save to respective broker folder
   - Name appropriately (e.g., `python-guide.pdf`)

4. **Download Postman Collections** (if available)
   - Export from Postman or download JSON
   - Save to `postman-collection/` folder

5. **Extract Code Examples**
   - Copy examples from SDK repos
   - Save to `examples/` folder
   - Organize by language/topic

## Documentation Format Preferences

- **HTML**: Best for online reference, can be opened in browser
- **PDF**: Good for offline reading, printing
- **Markdown**: Easy to edit and version control
- **JSON**: For API schemas, Postman collections

## Keeping Documentation Updated

1. **Set up Git Submodules** (for SDK repos):
   ```bash
   git submodule add https://github.com/zerodha/kiteconnect.git docs/broker-documentation/zerodha/kiteconnect-sdk
   ```

2. **Regular Updates**:
   - Check for SDK updates monthly
   - Update documentation summaries when APIs change
   - Track version changes in CHANGELOG.md

3. **Version Control**:
   - Commit documentation updates
   - Tag documentation versions
   - Link to specific API versions

## Notes

- Some documentation may require authentication
- Some brokers may have rate limits on documentation access
- Always respect robots.txt and terms of service
- Keep documentation organized and searchable
- Update SUMMARY.md files when adding new documentation
