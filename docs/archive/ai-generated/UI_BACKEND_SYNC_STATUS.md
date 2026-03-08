> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔄 UI-Backend Sync Status

**Date**: 2024-12-19  
**Status**: ⚠️ **Mostly Synced - Some Issues Found**

---

## ✅ Synced Endpoints

### 1. Orders ✅
- **Frontend**: `POST /orders/orders` (JSON body)
- **Backend**: `POST /orders/orders` (Query params) ⚠️ **MISMATCH**
- **Status**: ⚠️ **Needs Fix** - Backend expects query params, frontend sends JSON

### 2. Strategies ✅
- **Frontend**: `/strategies` (GET, POST, PUT, DELETE, start, stop)
- **Backend**: `/strategies` (GET, POST, PUT, DELETE, start, stop)
- **Status**: ✅ **Synced**

### 3. Positions ✅
- **Frontend**: `GET /orders/positions`
- **Backend**: `GET /orders/positions`
- **Status**: ✅ **Synced**

### 4. Paper Trading ✅
- **Frontend**: `/paper-trading/status`, `/paper-trading/portfolio`, `/paper-trading/orders`, `/paper-trading/reset`
- **Backend**: `/paper-trading/status`, `/paper-trading/portfolio`, `/paper-trading/orders`, `/paper-trading/reset`
- **Status**: ✅ **Synced**

### 5. Order Book ✅
- **Frontend**: `/orderbook/{instrument}`
- **Backend**: `/orderbook/{instrument}`
- **Status**: ✅ **Synced**

### 6. Monitoring ✅
- **Frontend**: `/monitoring/metrics/system`, `/monitoring/metrics/orders`, `/monitoring/metrics/brokers`
- **Backend**: `/monitoring/metrics/system`, `/monitoring/metrics/orders`, `/monitoring/metrics/brokers`
- **Status**: ✅ **Synced**

### 7. Brokers ✅
- **Frontend**: `/brokers`, `/brokers/{broker_name}/status`
- **Backend**: `/brokers`, `/brokers/{broker_name}/status`
- **Status**: ✅ **Synced**

---

## ⚠️ Issues Found

### 1. Order Creation Endpoint Mismatch

**Problem**: Backend expects query parameters, frontend sends JSON body.

**Frontend** (`frontend/src/api/endpoints.ts`):
```typescript
ordersApi.create: (data: any) => apiClient.post('/orders/orders', data)
```

**Backend** (`backend/app/api/v1/endpoints/order_management.py`):
```python
@router.post("/orders")
async def create_order(
    instrument: str,        # Query param
    side: str,              # Query param
    quantity: int,          # Query param
    order_type: str = "MARKET",  # Query param
    ...
)
```

**Fix Needed**: Update backend to accept JSON body instead of query params.

### 2. Mock Data Enabled by Default

**Status**: Mock data is enabled by default, so real API calls may not be tested.

**Location**: `frontend/src/config/mockConfig.ts`

**Current Behavior**:
- Mock data enabled if `?mock=true` in URL
- Mock data enabled if `USE_MOCK_DATA` env var is set
- Mock data enabled if localStorage has `USE_MOCK_DATA=true`

**Recommendation**: Disable mock data by default when backend is running.

### 3. Placeholder Endpoints

Some backend endpoints return "Coming soon":
- `/trading/positions` - Returns placeholder
- `/trading/orders` - Returns placeholder
- `/market-data/historical` - Returns placeholder

**Note**: These are in `/trading` router, not `/orders` router. Frontend uses `/orders/positions` which is implemented.

---

## 🔧 Required Fixes

### Fix 1: Update Order Creation Endpoint

**Backend** (`backend/app/api/v1/endpoints/order_management.py`):

Change from query parameters to JSON body:

```python
from pydantic import BaseModel

class OrderCreate(BaseModel):
    instrument: str
    side: str
    quantity: int
    order_type: str = "MARKET"
    product_type: str = "MIS"
    price: Optional[float] = None
    trigger_price: Optional[float] = None
    stop_loss: Optional[float] = None
    target: Optional[float] = None
    strategy_id: Optional[int] = None

@router.post("/orders")
async def create_order(
    order_data: OrderCreate,  # JSON body instead of query params
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create new order (async execution via Celery)"""
    manager = OrderManager(db)
    
    order_data_dict = {
        "instrument": order_data.instrument,
        "side": OrderSide(order_data.side),
        "quantity": order_data.quantity,
        "order_type": OrderType(order_data.order_type),
        "product_type": ProductType(order_data.product_type),
        "price": order_data.price,
        "trigger_price": order_data.trigger_price,
        "broker": "zerodha"  # Would get from user config
    }
    # ... rest of the code
```

### Fix 2: Disable Mock Data by Default

**Frontend** (`frontend/src/config/mockConfig.ts`):

Change default to `false`:

```typescript
export const USE_MOCK_DATA = 
  getUrlParam('mock') === 'true' ||
  import.meta.env.VITE_USE_MOCK_DATA === 'true' ||
  localStorage.getItem('USE_MOCK_DATA') === 'true'
```

---

## 📊 Sync Status Summary

| Endpoint Category | Frontend | Backend | Status |
|------------------|----------|---------|--------|
| Orders (Create) | JSON Body | Query Params | ⚠️ **Mismatch** |
| Orders (List) | GET | GET | ✅ **Synced** |
| Orders (Get) | GET | GET | ✅ **Synced** |
| Orders (Cancel) | POST | POST | ✅ **Synced** |
| Strategies | All CRUD | All CRUD | ✅ **Synced** |
| Positions | GET | GET | ✅ **Synced** |
| Paper Trading | All endpoints | All endpoints | ✅ **Synced** |
| Order Book | All endpoints | All endpoints | ✅ **Synced** |
| Monitoring | All endpoints | All endpoints | ✅ **Synced** |
| Brokers | All endpoints | All endpoints | ✅ **Synced** |
| Market Data | GET | Placeholder | ⚠️ **Placeholder** |

---

## 🧪 Testing Sync

### Test Order Creation

1. **With Mock Data** (Current):
   - Navigate to http://localhost:3000/trading
   - Place an order
   - Should work with mock data

2. **With Real Backend**:
   - Disable mock data: Remove `?mock=true` from URL
   - Place an order
   - Should fail until backend is fixed

### Test Other Endpoints

All other endpoints should work with real backend:
- ✅ Strategies: Create, list, start, stop
- ✅ Positions: List positions
- ✅ Paper Trading: Status, portfolio, orders, reset
- ✅ Order Book: Get snapshot
- ✅ Monitoring: System metrics, order metrics, broker metrics

---

## 🚀 Next Steps

1. **Fix Order Creation Endpoint** (Priority: High)
   - Update backend to accept JSON body
   - Test with real backend

2. **Disable Mock Data by Default** (Priority: Medium)
   - Change default to `false`
   - Allow enabling via URL param for development

3. **Complete Placeholder Endpoints** (Priority: Low)
   - Implement `/market-data/historical`
   - Implement `/trading/positions` and `/trading/orders` if needed

---

**Status**: ⚠️ **Mostly Synced - Order Creation Needs Fix**

Most endpoints are synced, but order creation has a parameter format mismatch that needs to be fixed.
