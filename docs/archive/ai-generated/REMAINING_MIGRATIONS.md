> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔄 Remaining Component Migrations

**Last Updated**: 2026-01-25  
**Status**: Pages Not Yet Migrated

---

## 📋 Pages Still Using Old API Services

These pages/components still use old API services and should be migrated to UnifiedAPIService:

### High Priority (Pages with Direct API Calls)

1. **BacktestPage.tsx**
   - Uses: `backtestApi`
   - Migrate to: `unifiedAPI.runBacktest()`, `unifiedAPI.getBacktest()`

2. **BotManagementView.tsx**
   - Uses: `botService`
   - Migrate to: `unifiedAPI.listBots()`, `unifiedAPI.startBot()`, etc.

3. **BotDetails.tsx**
   - Uses: `botService`
   - Migrate to: `unifiedAPI.getBot()`, `unifiedAPI.getBotPerformance()`

4. **OrdersPage.tsx**
   - Uses: `ordersApi`
   - Migrate to: `unifiedAPI.listOrders()`, `unifiedAPI.cancelOrder()`

5. **PositionsPage.tsx**
   - Uses: `positionsApi`
   - Migrate to: `unifiedAPI.getPositions()`

6. **ChartsPage.tsx**
   - Uses: `chartsApi`
   - Migrate to: `unifiedAPI.getStrategyChart()`, `unifiedAPI.getBacktestChart()`

7. **ScannerPage.tsx**
   - Uses: `scannerApi`
   - Needs: Scanner methods in UnifiedAPIService

8. **ReportsPage.tsx**
   - Uses: `reportsApi`
   - Needs: Reports methods in UnifiedAPIService

9. **StrategiesPage.tsx**
   - Uses: `strategiesApi`
   - Migrate to: `unifiedAPI.browseStrategies()`

10. **StrategyDetailPage.tsx**
    - Uses: `strategiesApi`
    - Migrate to: `unifiedAPI.getStrategy()`

11. **StrategyPerformance.tsx**
    - Uses: `strategiesApi`
    - Migrate to: `unifiedAPI.getBotPerformance()`

### Medium Priority (Pages with Indirect Usage)

12. **LoginPage.tsx**
    - Uses: `authApi`
    - Migrate to: `unifiedAPI.loginPin()`

13. **RegisterPage.tsx**
    - Uses: `authApi`
    - Migrate to: `unifiedAPI.createUser()` (if applicable)

14. **HybridBotDashboard.tsx** (Legacy)
    - Uses: `botService`, `strategyMarketplaceService`
    - Note: This is the old dashboard, UnifiedDashboard is the new one
    - Can be deprecated or migrated

### Low Priority (Hooks/Utilities)

15. **useBotRealtime.ts**
    - Uses: `botService` types
    - Keep for types, but verify no direct API calls

---

## 🔧 Missing UnifiedAPIService Methods

These methods need to be added to UnifiedAPIService:

### Scanner Methods
```typescript
async getChartinkAlerts(scannerId: string)
async selectStocks(data: any)
async executeOnSelected(data: any)
async getSelectionSummary()
```

### Reports Methods
```typescript
async getDayEndReport(date: string)
async getTradesReport(params?: any)
async getPnLReport(params?: any)
async getPerformanceReport(params?: any)
```

### Logs Methods
```typescript
async listLogs(params?: any)
async getErrorLogs(params?: any)
async exportLogs(params?: any)
```

### Historical Data Methods
```typescript
async downloadHistoricalData(data: any)
async getAvailableHistoricalData()
async getHistoricalData(instrument: string, params: any)
async deleteHistoricalData(instrument: string, interval: string)
```

---

## 📝 Migration Checklist

For each page/component:

- [ ] Replace imports
- [ ] Update API calls
- [ ] Update response handling
- [ ] Add cache clearing (for mutations)
- [ ] Test functionality
- [ ] Remove old imports

---

## 🎯 Recommended Order

1. **Start with high-traffic pages:**
   - BotManagementView.tsx
   - BotDetails.tsx
   - OrdersPage.tsx

2. **Then migrate feature pages:**
   - BacktestPage.tsx
   - ChartsPage.tsx
   - PositionsPage.tsx

3. **Finally migrate utility pages:**
   - ScannerPage.tsx
   - ReportsPage.tsx
   - StrategiesPage.tsx

---

**Note**: Components already migrated (15) are working with UnifiedAPIService. These remaining pages can be migrated incrementally as needed.
