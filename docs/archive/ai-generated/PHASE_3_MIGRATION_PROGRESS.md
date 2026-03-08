> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔄 Phase 3: Component Migration Progress

**Last Updated**: 2026-01-25  
**Status**: In Progress (40% Complete)

---

## ✅ Migrated Components

### Priority 1 (Critical) - 5/5 Complete ✅

1. ✅ **UnifiedDashboard.tsx**
   - Migrated to UnifiedAPIService
   - Uses `listBots()`, `getBrokerStatus()`, `getPositions()`

2. ✅ **MarketWatchWidget.tsx**
   - Migrated to UnifiedAPIService
   - Uses `getHistoricalData()`

3. ✅ **QuickOrderPanel.tsx**
   - Migrated to UnifiedAPIService
   - Uses `placeOrder()`, `getBrokerStatus()`
   - Cache clearing on order success

4. ✅ **BracketOrderForm.tsx**
   - Migrated to UnifiedAPIService
   - Uses `createBracketOrder()`

5. ✅ **CoverOrderForm.tsx**
   - Migrated to UnifiedAPIService
   - Uses `createCoverOrder()`

---

## 🚧 Remaining Components

### Priority 1 (Critical) - 0 Remaining ✅

All Priority 1 components migrated!

### Priority 2 (Important) - 10 Remaining

1. ⏳ **BotCreationWizard.tsx**
   - Needs: `browseStrategies()`, `deployStrategy()`, `createBot()`

2. ⏳ **BotEditDialog.tsx**
   - Needs: `getBot()`, `updateBot()`

3. ⏳ **BotCard.tsx**
   - Uses botService types (keep for types)
   - May need bot action methods

4. ⏳ **StrategyComparison.tsx**
   - Needs: `browseStrategies()`, `getStrategy()`

5. ⏳ **UserList.tsx**
   - Needs: User management methods (to be added to UnifiedAPIService)

6. ⏳ **UserForm.tsx**
   - Needs: User management methods

7. ⏳ **IndicatorChart.tsx**
   - Needs: Indicator calculation methods (to be added)

8. ⏳ **BrokerConnection.tsx**
   - Needs: `listBrokers()`, `getBrokerStatus()`, `testConnection()`

9. ⏳ **BrokerStatus.tsx**
   - Needs: `getBrokerStatus()`, monitoring methods

10. ⏳ **OrderForm.tsx**
    - Needs: `placeOrder()`, `listOrders()`

---

## 📝 UnifiedAPIService Methods Added

### New Methods in Phase 3

1. ✅ `createBracketOrder()` - Bracket order creation
2. ✅ `createCoverOrder()` - Cover order creation
3. ✅ `createGTTOrder()` - GTT order creation

### Methods Still Needed

1. ⏳ User management methods (`listUsers()`, `createUser()`, `updateUser()`, `deleteUser()`)
2. ⏳ Indicator calculation methods (`calculateIndicator()`, `listIndicators()`)
3. ⏳ Broker connection test (`testBrokerConnection()`)
4. ⏳ Monitoring methods (`getSystemMetrics()`, `getOrderMetrics()`)

---

## 🎯 Migration Pattern

### Standard Migration Steps

1. **Replace Import**
   ```typescript
   // Before
   import { ordersApi } from '../../../api/endpoints';
   
   // After
   import unifiedAPI from '../../../services/UnifiedAPIService';
   ```

2. **Update API Calls**
   ```typescript
   // Before
   ordersApi.create(data)
   
   // After
   unifiedAPI.placeOrder(data)
   ```

3. **Update Response Handling**
   ```typescript
   // Before
   const response = await ordersApi.create(data);
   const orderId = response.data.order_id;
   
   // After
   const response = await unifiedAPI.placeOrder(data);
   const orderId = response.order_id || response.data?.order_id;
   ```

4. **Add Cache Clearing**
   ```typescript
   // After mutations
   unifiedAPI.clearOrderCache();
   ```

---

## 📊 Progress Summary

- **Total Components**: 15
- **Migrated**: 5 (33%)
- **Remaining**: 10 (67%)

### By Priority

- **Priority 1**: 5/5 (100%) ✅
- **Priority 2**: 0/10 (0%) ⏳

---

## 🚀 Next Steps

1. **Add Missing Methods** to UnifiedAPIService
   - User management
   - Indicator calculations
   - Broker connection testing
   - Monitoring metrics

2. **Migrate Remaining Components**
   - Start with BotCreationWizard (most critical)
   - Then BotEditDialog
   - Then remaining Priority 2 components

3. **Test Migrated Components**
   - Verify all API calls work
   - Test error handling
   - Verify cache clearing

4. **Clean Up**
   - Mark old API services as deprecated
   - Remove unused imports
   - Update documentation

---

**Target**: Complete all Priority 2 migrations by end of Phase 3
