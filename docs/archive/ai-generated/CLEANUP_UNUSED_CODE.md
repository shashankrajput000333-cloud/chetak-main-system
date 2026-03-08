> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🧹 Code Cleanup - Unused Code Removal

**Last Updated**: 2026-01-25  
**Status**: In Progress

---

## 📋 Cleanup Strategy

### Phase 1: API Layer Consolidation ✅

**Completed:**
- ✅ Created `UnifiedAPIService.ts` - Single entry point for all API calls
- ✅ Updated `UnifiedDashboard.tsx` to use unified API
- ✅ Updated `MarketWatchWidget.tsx` to use unified API

**Remaining:**
- [ ] Update all components to use UnifiedAPIService
- [ ] Mark old API services as deprecated
- [ ] Remove duplicate API calls

### Phase 2: Component Cleanup

**Files to Review:**
- [ ] `frontend/src/api/endpoints.ts` - May have duplicate methods
- [ ] `frontend/src/api/botService.ts` - Keep for types, mark methods deprecated
- [ ] `frontend/src/api/strategyMarketplaceService.ts` - Migrate to unified API
- [ ] `frontend/src/api/mockEndpoints.ts` - Keep for development, ensure not used in production

**Components to Update:**
- [ ] `QuickOrderPanel.tsx` - Use unified API
- [ ] `BracketOrderForm.tsx` - Use unified API
- [ ] `CoverOrderForm.tsx` - Use unified API
- [ ] `BotCreationWizard.tsx` - Use unified API
- [ ] `BotEditDialog.tsx` - Use unified API
- [ ] `StrategyComparison.tsx` - Use unified API
- [ ] `UserList.tsx` - Use unified API
- [ ] `UserForm.tsx` - Use unified API
- [ ] `IndicatorChart.tsx` - Use unified API
- [ ] `BrokerConnection.tsx` - Use unified API
- [ ] `BrokerStatus.tsx` - Use unified API
- [ ] `OrderForm.tsx` - Use unified API

### Phase 3: Unused Files

**Potential Unused Files:**
- [ ] `scripts/multi_agent_orchestrator.py` - Marked as deprecated wrapper
- [ ] `backend/scripts/test_fyers_connection.py` - Deprecated, use generic version
- [ ] Old dashboard components (if replaced by UnifiedDashboard)
- [ ] Duplicate utility functions

### Phase 4: Import Cleanup

**Actions:**
- [ ] Remove unused imports from all files
- [ ] Consolidate duplicate type definitions
- [ ] Remove unused utility functions
- [ ] Clean up unused constants

---

## ✅ Completed Cleanup

1. ✅ **UnifiedAPIService.ts** - Created unified API layer
2. ✅ **UnifiedDashboard.tsx** - Migrated to unified API
3. ✅ **MarketWatchWidget.tsx** - Migrated to unified API

---

## 📝 Migration Guide

### For Components Using Old API Services

**Before:**
```typescript
import { botService } from '../../api/botService';
import { ordersApi } from '../../api/endpoints';

const bots = await botService.listBots();
const orders = await ordersApi.list();
```

**After:**
```typescript
import unifiedAPI from '../../services/UnifiedAPIService';

const bots = await unifiedAPI.listBots();
const orders = await unifiedAPI.listOrders();
```

### Benefits

1. **Consistent Error Handling** - All errors handled uniformly
2. **Automatic Caching** - Responses cached intelligently
3. **Type Safety** - Better TypeScript support
4. **Single Source of Truth** - One place to update API calls
5. **Better Performance** - Reduced duplicate requests

---

## 🚧 Next Steps

1. **Update Components** - Migrate all components to UnifiedAPIService
2. **Deprecate Old Services** - Mark old API services as deprecated
3. **Remove Unused Code** - Delete deprecated files after migration
4. **Update Tests** - Update tests to use unified API
5. **Documentation** - Update API documentation

---

## 📊 Progress

- **API Layer**: 30% complete (UnifiedAPIService created, components migrating)
- **Component Migration**: 10% complete (2/20 components migrated)
- **Code Cleanup**: 0% complete (pending component migration)

---

**Target**: Complete migration and cleanup by end of Phase 3
