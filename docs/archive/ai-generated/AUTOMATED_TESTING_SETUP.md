> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🧪 Automated Testing Setup - Data Management UI

**Date**: 2026-01-25  
**Status**: ✅ **Test Suite Created & Ready**

---

## ✅ Test Suite Created

### File: `frontend/e2e/data-management.spec.ts`

**9 Comprehensive Test Cases**:
1. ✅ `should load data management page` - Verifies page loads with title and description
2. ✅ `should display summary cards` - Verifies 4 summary cards are visible
3. ✅ `should display all tabs` - Verifies all 6 tabs are visible
4. ✅ `should switch between tabs` - Tests tab switching functionality
5. ✅ `should display download form controls` - Verifies form controls visibility
6. ✅ `should handle download form submission` - Tests form submission
7. ✅ `should display refresh button` - Verifies refresh button
8. ✅ `should handle API errors gracefully` - Tests error handling
9. ✅ `should be accessible from navigation menu` - Tests navigation

---

## 🎯 Test Coverage

### UI Visibility ✅
- Page title and description
- Summary cards (4 cards: Records, Instruments, Intervals, Backtesting Status)
- All 6 tabs (Download, Overview, Backup/Restore, Data Quality, Delete Data, Export)
- Form controls (Preset, Period, Interval selectors)
- Buttons (Start Download, Refresh, etc.)

### Functionality ✅
- Tab switching
- Form interactions
- API integration (with mocking)
- Error handling
- Navigation from sidebar

### Integration ✅
- API endpoint mocking
- Authentication handling
- Route navigation
- Network idle state handling

---

## 🚀 Running Tests

### Prerequisites
```bash
# Ensure Playwright is installed
cd frontend
npm install

# Install Playwright browsers (if not already installed)
npx playwright install chromium
```

### Run Tests

#### 1. Run All Data Management Tests
```bash
cd frontend
npx playwright test data-management.spec.ts
```

#### 2. Run with List Reporter (Detailed Output)
```bash
npx playwright test data-management.spec.ts --reporter=list
```

#### 3. Run with UI Mode (Interactive)
```bash
npx playwright test data-management.spec.ts --ui
```

#### 4. Run with Browser Visible (Headed Mode)
```bash
npx playwright test data-management.spec.ts --headed
```

#### 5. Run Specific Test
```bash
npx playwright test data-management.spec.ts -g "should load data management page"
```

#### 6. Run on Specific Browser
```bash
# Chromium (default)
npx playwright test data-management.spec.ts --project=chromium

# Firefox
npx playwright test data-management.spec.ts --project=firefox

# WebKit (Safari)
npx playwright test data-management.spec.ts --project=webkit
```

---

## 📊 Test Configuration

### Using Project Config
- **Config File**: `frontend/playwright.config.ts`
- **Base URL**: `http://localhost:3000`
- **Test Directory**: `frontend/e2e/`
- **Browsers**: Chromium, Firefox, WebKit
- **Screenshots**: On failure
- **Videos**: On failure
- **Traces**: On first retry

### Environment Variables
- `PLAYWRIGHT_BASE_URL`: Frontend URL (default: `http://localhost:3000`)
- `VITE_API_URL`: Backend API URL (default: `http://localhost:8000`)

---

## 🔧 Test Details

### Test 1: Page Load ✅
**What it tests**:
- Page navigation to `/data-management`
- Page title "Data Management" visibility
- Description text visibility
- API mocking for summary, broker status, backup status

**Expected**: Page loads successfully with all elements visible

### Test 2: Summary Cards ✅
**What it tests**:
- 4 summary cards display
- Card labels: "Total Records", "Instruments", "Intervals", "Backtesting Status"

**Expected**: All cards visible with correct labels

### Test 3: Tabs Visibility ✅
**What it tests**:
- All 6 tabs are visible
- Tab labels: Download, Overview, Backup/Restore, Data Quality, Delete Data, Export

**Expected**: All tabs visible

### Test 4: Tab Switching ✅
**What it tests**:
- Clicking each tab switches content
- Tab content is visible after switch
- Content matches tab selection

**Expected**: Tabs switch correctly, content displays

### Test 5: Download Form ✅
**What it tests**:
- Form controls are visible
- Labels: Preset, Period, Interval
- Start Download button visible

**Expected**: All form controls visible

### Test 6: Form Submission ✅
**What it tests**:
- Form interaction (selecting preset)
- Form submission (clicking Start Download)
- API call handling
- Success message/task display

**Expected**: Form submits, API called, success indicator shown

### Test 7: Refresh Button ✅
**What it tests**:
- Refresh button visibility
- Button text "Refresh"

**Expected**: Button visible

### Test 8: Error Handling ✅
**What it tests**:
- API error response (500)
- Error message display
- Error handling UI

**Expected**: Error message displayed

### Test 9: Navigation ✅
**What it tests**:
- Sidebar navigation
- Clicking "💾 Data Mgmt" menu item
- Route change to `/data-management`
- Page loads after navigation

**Expected**: Navigation works, page loads

---

## 📝 Mock API Responses

### Summary Endpoint
```json
{
  "total_instruments": 10,
  "total_records": 50000,
  "by_interval": {...},
  "backtesting_ready": {...},
  "details": [...]
}
```

### Broker Status Endpoint
```json
{
  "brokers": {
    "fyers": {"available": true, "message": "Connected"},
    "zerodha": {"available": false, "message": "Not configured"}
  },
  "recommended": "fyers"
}
```

### Backup Status Endpoint
```json
{
  "status": "available",
  "export_date": "2024-01-15T10:00:00Z",
  "total_records": 50000,
  "instruments_count": 10
}
```

### Download Step Endpoint
```json
{
  "task_id": "test-task-123",
  "status": "queued",
  "total_instruments": 15,
  "period": "3m",
  "interval": "5min"
}
```

---

## ✅ Status

**Test Suite**: ✅ Created  
**Configuration**: ✅ Using project's Playwright config  
**Ready to Run**: ✅ Yes  
**Coverage**: ✅ Comprehensive (9 test cases)

---

## 🎯 Next Steps

1. **Ensure Services Running**:
   ```bash
   .\start-docker.ps1
   ```

2. **Run Tests**:
   ```bash
   cd frontend
   npx playwright test data-management.spec.ts --reporter=list
   ```

3. **View Results**:
   - Console output shows pass/fail
   - HTML report: `playwright-report/index.html`
   - Screenshots on failure: `test-results/`

---

**Last Updated**: 2026-01-25
