# Documentation Update Guide

This guide explains how to keep broker API documentation up to date.

## Quick Update

Run the automated update script:
```bash
python update_docs.py
```

Or use the main download script:
```bash
python download_docs.py
```

## Update Methods

### 1. Git Repository Updates

All SDK repositories are cloned locally. To update:

```bash
# Individual broker
cd zerodha/kiteconnect-sdk
git pull

# Or use the update script
python update_docs.py
```

### 2. GitHub MCP Downloads

For downloading specific files via GitHub MCP:
- Use `download_via_mcp.py` as reference
- Files are saved to `{broker}/github-repo/` directories

### 3. API Documentation Updates

API documentation pages can be updated by:
- Installing requests: `pip install requests`
- Running: `python download_complete_docs.py`
- Or manually downloading HTML pages

## Automated Updates

### Scheduled Updates (Recommended)

**Windows Task Scheduler:**
1. Create task to run weekly
2. Action: `python update_docs.py`
3. Start in: `docs\broker-documentation`

**Linux/Mac Cron:**
```bash
# Add to crontab (runs weekly on Sunday)
0 0 * * 0 cd /path/to/docs/broker-documentation && python update_docs.py
```

### CI/CD Integration

Add to GitHub Actions:
```yaml
- name: Update Broker Documentation
  run: |
    cd docs/broker-documentation
    python update_docs.py
  schedule:
    - cron: '0 0 * * 0'  # Weekly
```

## Tracking

All updates are tracked in `download_tracking.json`:
- Last update timestamps
- Commit hashes
- Update status
- Error messages

## Verification

Check update status:
```bash
python check_updates.py
```

View tracking file:
```bash
cat download_tracking.json
```

## Manual Updates

If automated updates fail:

1. **Git Repositories:**
   ```bash
   cd {broker}/{sdk-dir}
   git pull origin main
   ```

2. **GitHub Files:**
   - Use GitHub web interface
   - Download files manually
   - Save to `{broker}/github-repo/`

3. **API Documentation:**
   - Visit official documentation sites
   - Use browser extensions (SingleFile, etc.)
   - Save to `{broker}/api-docs/`

## Update Frequency

Recommended update schedule:
- **SDK Repositories**: Weekly (automated)
- **API Documentation**: Monthly or when APIs change
- **GitHub Files**: As needed
- **Endpoint Documentation**: When implementing new features

## Troubleshooting

### Git Pull Fails
- Check internet connection
- Verify repository exists
- Check git credentials if private repo

### GitHub MCP Access Issues
- Verify MCP server is configured
- Check GitHub API rate limits
- Use git clone as fallback

### Documentation Out of Date
- Check `download_tracking.json` for last update
- Manually trigger update: `python update_docs.py`
- Verify repository commits: `git log`

## Best Practices

1. **Regular Updates**: Set up automated weekly updates
2. **Version Tracking**: Keep track of SDK versions in use
3. **Documentation Sync**: Update endpoint docs when APIs change
4. **Backup**: Keep copies of important documentation
5. **Verification**: Test updates don't break existing code

## Related Files

- `download_docs.py` - Main download script
- `update_docs.py` - Update checker and updater
- `check_updates.py` - Update status checker
- `download_tracking.json` - Tracking file
- `COMPLETE_DOCUMENTATION_STATUS.md` - Status document
