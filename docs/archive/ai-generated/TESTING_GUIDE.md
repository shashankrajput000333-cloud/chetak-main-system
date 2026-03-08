> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Testing Guide

**Date**: 2026-02-14
**Status**: Testing Infrastructure Ready

---

## Overview

This guide covers the full testing infrastructure for both frontend and backend, including unit, integration, and E2E tests.

---

## Test Types

### 1. Frontend Unit Tests (Jest)
- **Location**: `frontend/src/__tests__/`
- **Framework**: Jest + React Testing Library
- **Coverage**: Components, hooks, utilities, services

### 2. Frontend E2E Tests (Playwright)
- **Location**: `frontend/e2e/`
- **Framework**: Playwright
- **Coverage**: User flows, navigation, API integration

### 3. Backend Unit Tests (pytest)
- **Location**: `services/backend/tests/`
- **Framework**: pytest + pytest-asyncio + httpx
- **Coverage**: API endpoints, OMS gateway, broker selector, repository contracts
- **Tests**: 61

### 4. Backend Integration Tests (pytest + Docker)
- **Location**: `tests/integration/`
- **Framework**: pytest + pytest-asyncio + asyncpg + Docker Compose
- **Coverage**: Repository CRUD against real PostgreSQL, schema constraints, triggers, aggregations
- **Tests**: 50

### 5. Core Service Tests (make test)
- **Location**: Each service's `tests/` directory
- **Framework**: pytest
- **Coverage**: Feed Processor, Strategy Engine, Backend OMS, Simulation
- **Tests**: 126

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

---

## Backend Unit Tests (61 Tests)

### Running Backend Unit Tests

```bash
cd services/backend

# Run all backend unit tests
python -m pytest tests/ -v

# Run only unit tests (skip integration)
python -m pytest tests/ -v -m "not integration"

# Run specific test file
python -m pytest tests/test_trading_endpoints.py -v

# Run with coverage
python -m pytest tests/ --cov=src --cov-report=term-missing
```

### Backend Test Files

- `tests/mock_repos.py` -- 12 in-memory repository implementations (OrderRepo, StrategyRepo, FillRepo, TradeLogRepo, etc.)
- `tests/conftest.py` -- Shared fixtures: httpx.AsyncClient, FastAPI dependency overrides, auth/rate-limit stubs
- `tests/test_trading_endpoints.py` -- 15 tests: place order, list orders, get order, cancel order
- `tests/test_strategy_endpoints.py` -- 12 tests: CRUD operations + validation
- `tests/test_oms_gateway.py` -- 9 tests: order submission, cancellation, idempotency deduplication
- `tests/test_broker_selector.py` -- 16 tests: scoring, cooldown, affinity, margin checks, preferences
- `tests/test_mock_repos.py` -- 9 tests: batch fetch, aggregation, repository contract validation

### Test Architecture

The backend unit tests use **dependency injection overrides** to swap real database-backed repositories for in-memory mocks:

```
FastAPI app  -->  Depends(get_order_repo)  -->  InMemoryOrderRepository
                  Depends(get_strategy_repo) -->  InMemoryStrategyRepository
                  require_roles("admin")     -->  _fake_require_roles (stub)
                  verify_trading_pin         -->  _fake_verify_trading_pin (stub)
```

---

## Backend Integration Tests (50 Tests, Docker DB)

### Prerequisites

- Docker Desktop running
- Python 3.10+ with `asyncpg`, `pytest`, `pytest-asyncio`

### Running Integration Tests

```powershell
# Windows (PowerShell) -- automated Docker lifecycle:
.\scripts\run-integration-tests.ps1

# Linux/macOS (Bash):
./scripts/run-integration-tests.sh

# Manual run:
docker compose -f infrastructure/docker/docker-compose.test.yml up -d --wait
$env:TEST_DB_DSN = "postgresql://chetak_test:chetak_test_pw@localhost:15432/chetak_test"
$env:TEST_REDIS_URL = "redis://localhost:16379/0"
python -m pytest tests/integration/ -v -m integration
docker compose -f infrastructure/docker/docker-compose.test.yml down -v
```

### Integration Test Files

- `tests/integration/conftest.py` -- Session-scoped asyncpg pool, auto-applies 9 Alembic migrations, per-test transaction rollback
- `tests/integration/test_order_repo.py` -- 13 tests: insert, get, list with filters, batch fetch, active counts
- `tests/integration/test_strategy_repo.py` -- 10 tests: CRUD, list filters, update
- `tests/integration/test_fill_repo.py` -- 7 tests: insert, single get, batch `get_by_order_ids`
- `tests/integration/test_trade_log_repo.py` -- 8 tests: `aggregate_monthly_pnl`, `aggregate_by_strategy`, list with filters
- `tests/integration/test_schema_constraints.py` -- 12 tests: CHECK constraints, `updated_at` triggers, audit_log immutability

### Test Isolation

Each integration test runs inside a **database transaction that is rolled back** after the test completes. This ensures:
- Complete test isolation (no cross-test contamination)
- Fast execution (no need to rebuild schema per test)
- Schema is applied once per session from all 9 Alembic migration files

---

## Status

- Frontend unit test infrastructure ready
- Frontend E2E test infrastructure ready
- Backend unit tests: 61 tests (all passing)
- Backend integration tests: 50 tests (all passing, Docker DB)
- Core service tests: 126 tests (all passing)
- Shared package tests: 32 tests (all passing)
- **Total: 269 tests across all suites**

---

**Last Updated**: 2026-02-14
