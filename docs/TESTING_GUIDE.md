# 🧪 Testing Guide

**Date**: 2026-01-25  
**Status**: ✅ **Testing Infrastructure Ready**

---

## 📋 Overview

This guide covers the testing infrastructure and how to run tests for the application.

---

## 🎯 Test Types

### 1. Unit Tests (Jest)
- **Location**: `frontend/src/__tests__/`
- **Framework**: Jest + React Testing Library
- **Coverage**: Components, hooks, utilities, services

### 2. E2E Tests (Playwright)
- **Location**: `frontend/e2e/`
- **Framework**: Playwright
- **Coverage**: User flows, navigation, API integration

---

## 🚀 Running Tests

### Unit Tests

```bash
# Run all unit tests
npm test

# Run in watch mode
npm run test:watch

# Run with coverage
npm run test:coverage
```

### E2E Tests

```bash
# Run all E2E tests
npm run test:e2e

# Run with UI mode (interactive)
npm run test:e2e:ui

# Run in headed mode (see browser)
npm run test:e2e:headed

# Run in debug mode
npm run test:e2e:debug
```

---

## 📝 Test Files

### Unit Tests

- ✅ `App.test.tsx` - App component smoke test
- ✅ `ErrorBoundary.test.tsx` - Error boundary tests
- ✅ `LoadingSpinner.test.tsx` - Loading component tests
- ✅ `QuickOrderPanel.test.tsx` - Order panel tests
- ✅ `BracketOrderForm.test.tsx` - Form component tests
- ✅ `PortfolioAnalytics.test.tsx` - Analytics component tests
- ✅ `useBotRealtime.test.ts` - WebSocket hook tests
- ✅ `useDebounce.test.ts` - Debounce hook tests
- ✅ `useThrottle.test.ts` - Throttle hook tests
- ✅ `mockData.test.ts` - Mock data utility tests
- ✅ `UnifiedAPIService.test.ts` - API service tests
- ✅ `errorHandler.test.ts` - Error handler tests

### E2E Tests

- ✅ `login.spec.ts` - Login flow tests
- ✅ `navigation.spec.ts` - Navigation flow tests
- ✅ `api-integration.spec.ts` - API integration tests
- ✅ `dashboard.spec.ts` - Dashboard tests
- ✅ `bot-management.spec.ts` - Bot management tests
- ✅ `ui-smoke-test.spec.ts` - UI smoke tests
- ✅ `api-proxy.spec.ts` - API proxy tests

---

## 🧪 Test Scenarios

### Navigation Tests

1. **Protected Route Access**
   - Redirect to login when not authenticated
   - Preserve redirect parameter
   - Redirect to intended destination after login

2. **Login Flow**
   - Login with valid PIN
   - Handle invalid PIN
   - Redirect after successful login
   - Preserve query parameters

3. **Logout Flow**
   - Logout clears auth state
   - Redirects to login
   - Clears cached data

4. **Token Expiration**
   - Auto-logout on expiration
   - Preserve current route
   - Redirect to login with return path

### API Integration Tests

1. **Successful API Calls**
   - Handle array responses
   - Handle object responses
   - Handle different response formats

2. **Error Handling**
   - Network errors
   - Server errors (5xx)
   - Client errors (4xx)
   - 401 unauthorized handling

3. **Caching**
   - Response caching
   - Cache invalidation
   - Cache clearing

---

## 📋 Test Coverage Goals

- **Statements**: 50%
- **Branches**: 50%
- **Functions**: 50%
- **Lines**: 50%

---

## 🔧 Test Configuration

### Jest Configuration
- **File**: `frontend/jest.config.js`
- **Environment**: jsdom
- **Setup**: `frontend/src/setupTests.ts`

### Playwright Configuration
- **File**: `frontend/playwright.config.ts`
- **Browsers**: Chromium, Firefox, WebKit
- **Base URL**: `http://localhost:5173`

---

## ✅ Test Checklist

### Unit Tests
- [x] UnifiedAPIService methods
- [x] Error handler utility
- [x] Error Boundary component
- [x] Loading components
- [x] Form components
- [x] Custom hooks
- [ ] Auth store actions (TODO)
- [ ] Navigation guards (TODO)

### E2E Tests
- [x] Login flow
- [x] Navigation flows
- [x] API integration
- [x] Dashboard
- [x] Bot management
- [ ] Complete user flows (TODO)
- [ ] Error scenarios (TODO)

---

## 🎯 Running Specific Tests

### Run specific test file
```bash
npm test -- UnifiedAPIService.test.ts
```

### Run tests matching pattern
```bash
npm test -- --testNamePattern="navigation"
```

### Run E2E test file
```bash
npx playwright test navigation.spec.ts
```

---

## 📊 Test Reports

### Coverage Report
```bash
npm run test:coverage
```
Opens coverage report in browser.

### Playwright Report
```bash
npx playwright show-report
```
Shows HTML report after E2E tests.

---

## 🐛 Debugging Tests

### Debug Unit Tests
```bash
npm test -- --inspect-brk
```

### Debug E2E Tests
```bash
npm run test:e2e:debug
```

---

## ✅ Status

- ✅ Unit test infrastructure ready
- ✅ E2E test infrastructure ready
- ✅ Test files created
- ✅ Test scenarios documented
- ⏳ Additional tests can be added as needed

---

**Last Updated**: 2026-01-25
