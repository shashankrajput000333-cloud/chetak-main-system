> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔧 UI Troubleshooting Guide

**Date**: 2026-01-25  
**Issue**: Frontend UI not working in Docker

---

## 🔍 Problem Analysis

### Current Setup
- ✅ Frontend container: Running (healthy)
- ✅ Backend container: Running (healthy)
- ✅ Nginx: Serving static files correctly
- ✅ HTML: Loading (HTTP 200)
- ⚠️ **Issue**: UI functionality not working

### Possible Causes

1. **API Connection Issue**
   - Frontend trying to connect to wrong API URL
   - CORS issues
   - Nginx proxy not working

2. **Build Configuration Issue**
   - Frontend built with wrong environment variables
   - Production build using development settings

3. **JavaScript Runtime Error**
   - Component loading errors
   - Import errors
   - API client initialization errors

---

## 🔧 Solutions

### Solution 1: Check API Proxy

Test if nginx is proxying API calls correctly:

```powershell
# Test API proxy through frontend
Invoke-WebRequest -Uri "http://localhost:3000/api/v1/system/health" -UseBasicParsing
```

**Expected**: Should return backend health status

### Solution 2: Rebuild Frontend with Production Settings

The frontend might need to be rebuilt with proper environment variables:

```powershell
# Rebuild frontend
.\build-docker.ps1 -Frontend -Dev

# Or rebuild all
.\build-docker.ps1 -Dev -All
```

### Solution 3: Check Browser Console

Open browser developer tools (F12) and check:
1. **Console tab**: Look for JavaScript errors
2. **Network tab**: Check API calls and their status
3. **Application tab**: Check if tokens are stored

### Solution 4: Verify API Client Configuration

The API client should use relative URLs in production:

```typescript
// frontend/src/api/client.ts
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 
  (import.meta.env.MODE === 'development' ? 'http://localhost:8000' : '')
```

In production build, `MODE` is `'production'`, so `API_BASE_URL` should be empty string, making `baseURL` = `/api/v1` which works with nginx proxy.

### Solution 5: Check Nginx Configuration

Verify nginx is proxying correctly:

```nginx
location /api {
    resolver 127.0.0.11 valid=30s;
    set $backend_url http://backend:8000;
    proxy_pass $backend_url;
    ...
}
```

---

## 🧪 Diagnostic Steps

### Step 1: Test Backend Directly
```powershell
Invoke-WebRequest -Uri "http://localhost:8000/health" -UseBasicParsing
```

### Step 2: Test API Proxy
```powershell
Invoke-WebRequest -Uri "http://localhost:3000/api/v1/system/health" -UseBasicParsing
```

### Step 3: Check Frontend Logs
```powershell
docker logs chetak-web-frontend --tail 50
```

### Step 4: Check Backend Logs
```powershell
docker logs chetak-api-backend --tail 50
```

### Step 5: Check Browser Console
1. Open http://localhost:3000
2. Press F12 to open developer tools
3. Check Console for errors
4. Check Network tab for failed requests

---

## 🎯 Quick Fixes

### Fix 1: Rebuild Frontend
```powershell
.\build-docker.ps1 -Frontend -Dev
.\start-docker.ps1 -Restart
```

### Fix 2: Clear Browser Cache
- Press Ctrl+Shift+Delete
- Clear cached images and files
- Reload page (Ctrl+F5)

### Fix 3: Check Service Names
Ensure docker-compose.yml uses correct service names:
- Backend service: `backend` (not `chetak-api-backend`)
- Frontend service: `frontend` (not `chetak-web-frontend`)

---

## 📊 Common Issues

### Issue 1: CORS Errors
**Symptom**: Browser console shows CORS errors  
**Solution**: Backend should allow frontend origin, or use nginx proxy

### Issue 2: 404 on API Calls
**Symptom**: API calls return 404  
**Solution**: Check nginx proxy configuration and backend service name

### Issue 3: 401 Unauthorized
**Symptom**: API calls return 401  
**Solution**: Login first, check token storage

### Issue 4: Network Errors
**Symptom**: "Network error" in console  
**Solution**: Check if backend is accessible, check nginx proxy

---

## ✅ Verification Checklist

- [ ] Backend health endpoint works: `http://localhost:8000/health`
- [ ] Frontend serves HTML: `http://localhost:3000`
- [ ] API proxy works: `http://localhost:3000/api/v1/system/health`
- [ ] No JavaScript errors in browser console
- [ ] API calls show in Network tab
- [ ] Login page loads correctly
- [ ] Can login with PIN: 1234

---

## 🚀 Next Steps

1. **Test API proxy** - Verify nginx is proxying correctly
2. **Check browser console** - Look for JavaScript errors
3. **Rebuild frontend** - If needed, rebuild with correct settings
4. **Test login flow** - Verify authentication works

---

**Status**: 🔧 **Troubleshooting in progress**
