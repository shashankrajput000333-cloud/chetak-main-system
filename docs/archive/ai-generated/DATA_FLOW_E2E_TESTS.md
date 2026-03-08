> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔄 Data Flow E2E Tests - Real-World Simulation

**Date**: 2026-01-25  
**Status**: ✅ **Comprehensive Test Suite Created**

---

## 🎯 Overview

This test suite simulates **real-world data flow** using **actual historical data** from the system. Tests use real API endpoints and actual data to verify complete workflows.

---

## 📋 Test Flows

### Flow 1: Check Existing Data Summary ✅
**Purpose**: Verify current data state  
**Steps**:
1. Navigate to Data Management page
2. Fetch real data summary from API
3. Verify summary cards display actual data
4. Log current data statistics

**Real Data Used**: Actual summary from `/data-management/summary`

---

### Flow 2: Download Historical Data ✅
**Purpose**: Test data download workflow  
**Steps**:
1. Check broker availability
2. Start download for F&O preset (1 month, 5min interval)
3. Monitor download progress in real-time
4. Verify data was successfully downloaded
5. Check updated summary

**Real Data Used**: 
- Actual broker status
- Real download task
- Actual progress updates
- Real downloaded data

**Timeout**: 2 minutes (for download completion)

---

### Flow 3: View Downloaded Data ✅
**Purpose**: Verify data visibility in UI  
**Steps**:
1. Navigate to Overview tab
2. Fetch real data summary
3. Verify instruments are displayed
4. Verify interval breakdown is shown
5. Check date ranges

**Real Data Used**: Actual data from summary endpoint

---

### Flow 4: Validate Data Quality ✅
**Purpose**: Test data quality validation  
**Steps**:
1. Get available instruments from real data
2. Select first available instrument
3. Run quality validation
4. Verify quality report displays
5. Check quality score and issues

**Real Data Used**: 
- Actual instruments from system
- Real validation results
- Actual quality metrics

---

### Flow 5: Use Data in Backtesting ✅
**Purpose**: Verify data can be used for backtesting  
**Steps**:
1. Navigate to Backtest page
2. Get available instruments from data management
3. Select instrument for backtesting
4. Verify historical data is available
5. Check data can be fetched for backtesting

**Real Data Used**:
- Actual available instruments
- Real historical data endpoints
- Actual data records

---

### Flow 6: Export Data ✅
**Purpose**: Test data export functionality  
**Steps**:
1. Navigate to Export tab
2. Select instrument from real data
3. Choose export format (CSV)
4. Export data via API
5. Verify export file format

**Real Data Used**:
- Actual instruments
- Real export endpoint
- Actual CSV data

---

### Flow 7: Complete Workflow ✅
**Purpose**: End-to-end workflow test  
**Steps**:
1. Check initial data state
2. View Overview
3. Validate data quality
4. Export data
5. Verify final state integrity

**Real Data Used**: Complete workflow with actual data

**Timeout**: 3 minutes (for complete workflow)

---

## 🔧 Test Configuration

### Authentication
- Uses real login endpoint (`/auth/login-pin`)
- Falls back to mock token if login fails
- Maintains session throughout tests

### API Endpoints Used
- ✅ `/data-management/summary` - Real data summary
- ✅ `/data-management/broker-status` - Real broker status
- ✅ `/data-management/download-step` - Real download
- ✅ `/data-management/celery-progress/{task_id}` - Real progress
- ✅ `/data-management/available-instruments` - Real instruments
- ✅ `/data-management/validate-and-clean` - Real validation
- ✅ `/data-management/export/{instrument}` - Real export
- ✅ `/historical-data/data` - Real historical data

### Test Data
- Uses actual instruments from system
- Uses real historical data
- Tests with actual data volumes
- Verifies real data quality

---

## 🚀 Running Tests

### Prerequisites
```bash
# Ensure services are running
.\start-docker.ps1

# Ensure frontend is accessible
# http://localhost:3000

# Ensure backend is accessible
# http://localhost:8000
```

### Run All Data Flow Tests
```bash
cd frontend
npx playwright test data-flow.spec.ts
```

### Run Specific Flow
```bash
# Flow 1: Check summary
npx playwright test data-flow.spec.ts -g "Flow 1"

# Flow 2: Download data
npx playwright test data-flow.spec.ts -g "Flow 2"

# Flow 7: Complete workflow
npx playwright test data-flow.spec.ts -g "Flow 7"
```

### Run with UI Mode
```bash
npx playwright test data-flow.spec.ts --ui
```

### Run with Browser Visible
```bash
npx playwright test data-flow.spec.ts --headed
```

---

## 📊 Expected Results

### Flow 1: Summary Check
- ✅ Page loads
- ✅ Summary API returns data
- ✅ Summary cards display values
- ✅ Logs show current data state

### Flow 2: Download
- ✅ Broker status checked
- ✅ Download task created
- ✅ Progress monitored
- ✅ Data downloaded successfully
- ✅ Summary updated

### Flow 3: View Data
- ✅ Overview tab shows data
- ✅ Instruments displayed
- ✅ Intervals shown
- ✅ Date ranges visible

### Flow 4: Validate Quality
- ✅ Instrument selected
- ✅ Validation runs
- ✅ Quality report displays
- ✅ Quality score shown

### Flow 5: Backtesting
- ✅ Instruments available
- ✅ Historical data accessible
- ✅ Data can be fetched
- ✅ Ready for backtesting

### Flow 6: Export
- ✅ Export tab accessible
- ✅ Instrument selected
- ✅ Export successful
- ✅ CSV format correct

### Flow 7: Complete Workflow
- ✅ All steps complete
- ✅ Data integrity maintained
- ✅ No data loss
- ✅ Workflow successful

---

## ⚠️ Notes

### Real Data Usage
- Tests use **actual data** from the system
- Tests may **modify data** (downloads add data)
- Tests verify **real workflows**
- Tests check **actual API responses**

### Skip Conditions
- Tests skip if broker not available
- Tests skip if no data exists
- Tests skip if endpoints unavailable
- Tests gracefully handle errors

### Timeouts
- Flow 2: 2 minutes (download)
- Flow 7: 3 minutes (complete workflow)
- Other flows: Default timeout

### Cleanup
- Tests preserve data by default
- Cleanup commented out
- Can be enabled if needed

---

## ✅ Status

**Test Suite**: ✅ Created  
**Real Data**: ✅ Uses actual historical data  
**Workflows**: ✅ Complete end-to-end flows  
**Ready to Run**: ✅ Yes

---

## 🎯 Test Coverage

- ✅ Data Download Workflow
- ✅ Data Viewing
- ✅ Data Validation
- ✅ Data Usage (Backtesting)
- ✅ Data Export
- ✅ Complete Workflow
- ✅ Data Integrity

---

**Last Updated**: 2026-01-25
