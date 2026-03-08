> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 📊 API Migration Progress

**Date**: 2026-01-25  
**Status**: 🟡 **IN PROGRESS**

---

## ✅ Completed Migrations

### Authentication
- ✅ `LoginPage.tsx` - Migrated to `unifiedAPI.loginPin()`
- ✅ `RegisterPage.tsx` - Removed unused `authApi` import

### Strategies
- ✅ `StrategiesPage.tsx` - Migrated to `unifiedAPI.listUserStrategies()`, `startUserStrategy()`, `stopUserStrategy()`
- ✅ `StrategyDetailPage.tsx` - Migrated to `unifiedAPI.getUserStrategy()`
- ✅ `StrategyPerformance.tsx` - Migrated to `unifiedAPI.browseStrategies()`

### Scanner
- ✅ `ScannerPage.tsx` - Migrated to `unifiedAPI.getChartinkAlerts()`, `selectStocks()`, `executeOnSelected()`

---

## 🔄 In Progress

### Components Still Using Deprecated APIs
- 🟡 `DashboardLayout.tsx` - Uses mock endpoints (needs review)
- 🟡 `AnalyticsDashboard.tsx` - Uses `monitoringApi`, `strategiesApi`, `ordersApi`, `positionsApi`, `brokerApi`
- 🟡 `HFTDashboard.tsx` - Needs audit
- 🟡 `MarketWatch.tsx` - Needs audit
- 🟡 Other bot-related components - Needs audit

---

## 📋 Remaining Files to Migrate

### High Priority
1. `frontend/src/pages/analytics/AnalyticsDashboard.tsx`
2. `frontend/src/components/trading/MarketWatch.tsx`
3. `frontend/src/components/dashboard/HFTDashboard.tsx`

### Medium Priority
4. `frontend/src/pages/hybrid-bot/bots/BotDetails.tsx`
5. `frontend/src/pages/hybrid-bot/bots/BotManagementView.tsx`
6. `frontend/src/components/hybrid-bot/bots/BotCreationWizard.tsx`
7. `frontend/src/components/hybrid-bot/bots/BotCard.tsx`
8. `frontend/src/components/hybrid-bot/bots/BotPerformanceChart.tsx`
9. `frontend/src/components/hybrid-bot/bots/BotEditDialog.tsx`
10. `frontend/src/components/hybrid-bot/marketplace/StrategyComparison.tsx`
11. `frontend/src/pages/reports/ReportsPage.tsx`
12. `frontend/src/pages/data-management/DataManagementPage.tsx`
13. `frontend/src/hooks/useBotRealtime.ts`
14. `frontend/src/pages/hybrid-bot/HybridBotDashboard.tsx`

---

## 🆕 Methods Added to UnifiedAPIService

### User Strategies
- ✅ `listUserStrategies()` - List user's strategies
- ✅ `getUserStrategy()` - Get strategy by ID
- ✅ `createUserStrategy()` - Create new strategy
- ✅ `updateUserStrategy()` - Update strategy
- ✅ `deleteUserStrategy()` - Delete strategy
- ✅ `startUserStrategy()` - Start strategy
- ✅ `stopUserStrategy()` - Stop strategy

### Scanner
- ✅ `getChartinkAlerts()` - Get Chartink scanner alerts
- ✅ `selectStocks()` - Select stocks based on criteria
- ✅ `executeOnSelected()` - Execute strategy on selected stocks

---

## 📝 Migration Pattern

### Before
```typescript
import { strategiesApi } from '../../api/endpoints'

const { data } = useQuery({
  queryKey: ['strategies'],
  queryFn: () => strategiesApi.list().then((res) => res.data),
})
```

### After
```typescript
import unifiedAPI from '../../services/UnifiedAPIService'

const { data } = useQuery({
  queryKey: ['strategies'],
  queryFn: () => unifiedAPI.listUserStrategies(),
})
```

---

## ✅ Next Steps

1. Continue migrating remaining components
2. Remove deprecated API files after migration complete
3. Update all error handling to use unified error handling
4. Test all migrated components
5. Update documentation

---

**Progress**: ~30% Complete (6/19 files migrated)
