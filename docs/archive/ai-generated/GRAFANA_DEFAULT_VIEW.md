> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Grafana Default View Configuration

**Date**: 2026-01-18  
**Status**: ✅ **CONFIGURED**

## ✅ Configuration Complete

### Default Settings Applied

1. **Theme**: Dark theme (default for all users)
2. **Home Dashboard**: Trading Dashboard (automatically loads on login)
3. **User Preferences**: 
   - Sign up disabled
   - Default organization: Main Org.
   - Default role: Viewer
4. **Dashboard Path**: `/d/trading-dashboard/trading-dashboard`

### Files Configured

1. **`monitoring/grafana/grafana.ini`**
   - Default theme: dark
   - Home page: Trading Dashboard
   - Sign up disabled
   - Default dashboard path configured

2. **`monitoring/grafana/provisioning/dashboards/default.yml`**
   - Dashboard provisioning configuration
   - Auto-updates enabled

3. **`monitoring/grafana/provisioning/users/users.yml`**
   - Default admin user preferences
   - Theme and home dashboard configured

4. **`docker-compose.yml`**
   - Environment variables for default theme
   - Grafana config file mounted
   - Default dashboard path set

### Access Information

- **URL**: http://localhost:3001
- **Username**: admin
- **Password**: admin123
- **Default View**: Trading Dashboard (dark theme)

### Features

- ✅ Dark theme by default
- ✅ Trading Dashboard as home page
- ✅ Auto-provisioned dashboards
- ✅ Data sources pre-configured (Prometheus, Loki)
- ✅ Sign up disabled for security
- ✅ Default user preferences set

### Customization

To change the default dashboard:
1. Update `GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH` in `docker-compose.yml`
2. Update `home_page` in `monitoring/grafana/grafana.ini`
3. Restart Grafana: `docker-compose restart grafana`

To change the default theme:
1. Update `GF_USERS_DEFAULT_THEME` in `docker-compose.yml`
2. Update `default_theme` in `monitoring/grafana/grafana.ini`
3. Restart Grafana: `docker-compose restart grafana`

---

**Configuration Complete**: 2026-01-18  
**Status**: ✅ **READY**
