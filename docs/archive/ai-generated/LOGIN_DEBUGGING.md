> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔍 Login Debugging Guide

**Date**: 2026-01-25  
**Status**: Fixed form data sending issue

---

## ✅ Fixes Applied

### 1. Fixed Form Data Sending
**Issue**: URLSearchParams wasn't being sent correctly by axios  
**Fix**: Added explicit `transformRequest` to convert URLSearchParams to string

**File**: `frontend/src/services/UnifiedAPIService.ts`
- Now explicitly converts URLSearchParams to string before sending
- Ensures Content-Type header is set correctly

### 2. Enhanced Error Logging
- Added detailed console logging for debugging
- Logs request details, response, and error information

---

## 🧪 Testing Steps

### Step 1: Check Browser Console
1. Open browser DevTools (F12)
2. Go to Console tab
3. Navigate to `http://localhost:3000/login`
4. Enter PIN and click login
5. Look for these logs:
   - `"Calling /auth/login-pin endpoint..."`
   - `"Login API response:"` (on success)
   - `"Login API error:"` (on failure)

### Step 2: Check Network Tab
1. Open Network tab in DevTools
2. Filter by "login-pin"
3. Click on the request
4. Check:
   - **Request URL**: Should be `/api/v1/auth/login-pin` (or full URL if dev mode)
   - **Request Method**: POST
   - **Request Headers**: 
     - `Content-Type: application/x-www-form-urlencoded`
   - **Request Payload**: `username=admin&pin=XXXX`
   - **Response Status**: Should be 200 OK
   - **Response Body**: Should contain `access_token` and `refresh_token`

### Step 3: Verify Backend is Running
```powershell
docker ps --filter "name=chetak-api-backend"
```
Should show: `Up` and `healthy`

### Step 4: Test Backend Directly
```powershell
$body = @{username='admin';pin='1234'}
Invoke-WebRequest -Uri 'http://localhost:8000/api/v1/auth/login-pin' -Method POST -Body $body -ContentType 'application/x-www-form-urlencoded' -UseBasicParsing
```
Should return 200 OK with tokens.

---

## 🐛 Common Errors & Solutions

### Error: "Network error"
**Symptoms**: Console shows "Network error" or "Failed to fetch"  
**Causes**:
- Backend not running
- Wrong API URL
- CORS issue
- Nginx proxy not working

**Solutions**:
1. Check backend: `docker ps | Select-String "backend"`
2. Check backend logs: `docker logs chetak-api-backend --tail 50`
3. Verify API URL in browser console (check `API_BASE_URL`)
4. Test backend directly: `http://localhost:8000/api/v1/auth/login-pin`

### Error: "404 Not Found"
**Symptoms**: Network tab shows 404  
**Causes**:
- Wrong endpoint path
- Nginx proxy misconfiguration
- Backend route not registered

**Solutions**:
1. Check nginx proxy: `docker logs chetak-web-frontend --tail 20`
2. Verify endpoint exists: Check `backend/app/api/v1/router.py`
3. Test backend directly (bypass nginx)

### Error: "401 Unauthorized"
**Symptoms**: Network tab shows 401, error message "Invalid PIN"  
**Causes**:
- Wrong PIN
- PIN_AUTH_ENABLED not set
- Admin user doesn't exist
- Rate limiting

**Solutions**:
1. Check backend logs for correct PIN
2. Verify `PIN_AUTH_ENABLED=true` in backend config
3. Check admin user exists: `docker exec chetak-api-backend python -c "from app.core.config import settings; print(settings.ADMIN_USERNAME)"`
4. Wait 5 minutes if rate limited

### Error: "CORS error"
**Symptoms**: Console shows CORS policy error  
**Causes**:
- Backend CORS not configured
- Wrong origin

**Solutions**:
1. Check backend CORS config: `backend/app/main.py`
2. Verify frontend URL is allowed
3. Use nginx proxy (should eliminate CORS)

### Error: "Invalid response from server"
**Symptoms**: Login succeeds but response structure is wrong  
**Causes**:
- Response parsing issue
- Backend returns unexpected format

**Solutions**:
1. Check Network tab → Response tab
2. Verify response has `access_token` and `refresh_token`
3. Check console logs for actual response structure

---

## 📋 Debug Checklist

- [ ] Backend is running and healthy
- [ ] Frontend is running and accessible
- [ ] Browser console shows no errors
- [ ] Network tab shows POST to `/api/v1/auth/login-pin`
- [ ] Request has correct Content-Type header
- [ ] Request payload has `username=admin&pin=XXXX`
- [ ] Response status is 200 OK
- [ ] Response contains `access_token` and `refresh_token`
- [ ] Tokens are stored in sessionStorage
- [ ] Redirect to dashboard works

---

## 🔧 Manual Testing

### Test 1: Direct Backend Call
```powershell
$body = @{username='admin';pin='1234'}
$response = Invoke-WebRequest -Uri 'http://localhost:8000/api/v1/auth/login-pin' -Method POST -Body $body -ContentType 'application/x-www-form-urlencoded' -UseBasicParsing
$response.Content | ConvertFrom-Json
```
Should return tokens.

### Test 2: Through Nginx Proxy
```powershell
$body = @{username='admin';pin='1234'}
$response = Invoke-WebRequest -Uri 'http://localhost:3000/api/v1/auth/login-pin' -Method POST -Body $body -ContentType 'application/x-www-form-urlencoded' -UseBasicParsing
$response.Content | ConvertFrom-Json
```
Should return tokens (same as Test 1).

### Test 3: Browser Console
```javascript
// In browser console on http://localhost:3000/login
const formData = new URLSearchParams();
formData.append('username', 'admin');
formData.append('pin', '1234');

fetch('/api/v1/auth/login-pin', {
  method: 'POST',
  headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  body: formData.toString()
})
.then(r => r.json())
.then(console.log)
.catch(console.error);
```
Should return tokens.

---

## 📝 Files Modified

1. ✅ `frontend/src/services/UnifiedAPIService.ts` - Fixed form data sending
2. ✅ `frontend/src/api/client.ts` - Kept default config (no changes needed)

---

## ✅ Next Steps

1. **Restart frontend container** (if needed):
   ```powershell
   docker restart chetak-web-frontend
   ```

2. **Clear browser cache**:
   - Hard refresh: Ctrl+Shift+R (Windows) or Cmd+Shift+R (Mac)
   - Or clear cache in DevTools

3. **Test login**:
   - Open `http://localhost:3000/login`
   - Enter PIN
   - Check browser console for logs
   - Check Network tab for request/response

4. **If still failing**:
   - Share browser console errors
   - Share Network tab request/response details
   - Share backend logs: `docker logs chetak-api-backend --tail 100`

---

**Status**: ✅ **Form data sending fixed - ready for testing**
