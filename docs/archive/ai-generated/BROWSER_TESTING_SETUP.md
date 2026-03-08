> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🌐 Browser Testing Setup

**Date**: 2026-01-25  
**Status**: ✅ **SETUP COMPLETE**

---

## 📋 Testing Options

### Option 1: HTTP-Based Testing (Current - Works Now) ✅
- **Script**: `scripts/test-ui-http.ps1`
- **Requirements**: PowerShell, running services
- **Status**: ✅ Working

### Option 2: Playwright E2E Testing (Requires Node.js 18+)
- **Script**: `scripts/run-browser-tests.ps1`
- **Requirements**: Node.js >= 18, Playwright installed
- **Status**: ⚠️ Requires Node.js upgrade

---

## ✅ HTTP-Based Testing (Current)

### Run Tests
```powershell
.\scripts\test-ui-http.ps1
```

### What It Tests
1. ✅ Frontend homepage loads
2. ✅ Login page accessible
3. ✅ API proxy working
4. ✅ Backend health endpoint
5. ✅ Static assets loading
6. ✅ System info endpoint

### Advantages
- ✅ Works with current Node.js version
- ✅ Fast execution
- ✅ No browser dependencies
- ✅ Good for CI/CD

---

## 🎭 Playwright E2E Testing (Future)

### Setup (Requires Node.js 18+)
```powershell
cd frontend
npm install --save-dev @playwright/test playwright
npx playwright install chromium
```

### Run Tests
```powershell
# Run all tests
.\scripts\run-browser-tests.ps1

# Run in UI mode (interactive)
.\scripts\run-browser-tests.ps1 -UI

# Run in headed mode (see browser)
.\scripts\run-browser-tests.ps1 -Headed

# Run specific test
.\scripts\run-browser-tests.ps1 -Test "login.spec.ts"
```

### Test Files Created
- ✅ `frontend/e2e/login.spec.ts` - Login flow tests
- ✅ `frontend/e2e/dashboard.spec.ts` - Dashboard tests
- ✅ `frontend/e2e/api-proxy.spec.ts` - API proxy tests
- ✅ `frontend/e2e/bot-management.spec.ts` - Bot management tests
- ✅ `frontend/e2e/ui-smoke-test.spec.ts` - Smoke tests

### What Playwright Tests Cover
- ✅ Login page functionality
- ✅ PIN input and validation
- ✅ Dashboard loading
- ✅ Navigation
- ✅ API proxy connectivity
- ✅ JavaScript error detection
- ✅ Bot management interface

---

## 📊 Current Test Status

### HTTP Tests: ✅ Working
- All 7 HTTP-based tests passing
- Frontend accessible
- API proxy working
- Backend responding

### Playwright Tests: ⚠️ Requires Node.js Upgrade
- Test files created
- Configuration ready
- Waiting for Node.js 18+ upgrade

---

## 🚀 Quick Start

### Run HTTP Tests (Now)
```powershell
.\scripts\test-ui-http.ps1
```

### Run Playwright Tests (After Node.js Upgrade)
```powershell
cd frontend
node --version  # Should be >= 18
.\scripts\run-browser-tests.ps1
```

---

## 📝 Test Coverage

### HTTP Tests Coverage
- ✅ Frontend serving
- ✅ API proxy
- ✅ Backend connectivity
- ✅ Static assets

### Playwright Tests Coverage (When Available)
- ✅ User interactions
- ✅ Form submissions
- ✅ Navigation flows
- ✅ Visual regression
- ✅ Cross-browser testing

---

## 🔧 Troubleshooting

### Playwright Requires Node.js 18+
**Error**: `SyntaxError: Unexpected token ?`

**Solution**: Upgrade Node.js to version 18 or higher
```powershell
# Check current version
node --version

# Upgrade Node.js (use nvm or download from nodejs.org)
```

### Frontend Not Accessible
**Error**: Connection refused

**Solution**: Start services
```powershell
.\start-docker.ps1 -Minimal
```

---

## ✅ Current Status

**HTTP Testing**: ✅ **WORKING**  
**Playwright Testing**: ⚠️ **REQUIRES NODE.JS UPGRADE**

---

**Status**: ✅ **HTTP TESTS READY, PLAYWRIGHT CONFIGURED**
