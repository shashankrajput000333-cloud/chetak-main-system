> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔗 Frontend-Backend Integration Guide

**Date**: 2024-12-19  
**Status**: ✅ **Integration Complete**

---

## ✅ Completed Integrations

### 1. Order Placement ✅

**Component**: `AdvancedOrderPanel.tsx`

**Integration**:
- ✅ Uses `ordersApi.create()` from `mockEndpoints` (auto-switches mock/real)
- ✅ Transforms frontend format (`orderType`) to backend format (`order_type`)
- ✅ Proper error handling with toast notifications
- ✅ Query invalidation for real-time updates
- ✅ Form reset after successful order

**API Endpoint**: `POST /api/v1/orders/orders`

**Request Format**:
```typescript
{
  instrument: string,      // "NSE:SBIN-EQ"
  side: "BUY" | "SELL",
  quantity: number,
  order_type: "MARKET" | "LIMIT" | "SL" | "SL-M",
  product_type: "MIS" | "CNC" | "NRML",
  price?: number,          // Required for LIMIT/SL orders
  trigger_price?: number,  // For SL orders
  stop_loss?: number,      // Optional
  target?: number          // Optional
}
```

**Response Format**:
```typescript
{
  order_id: string,
  status: "PENDING",
  instrument: string,
  quantity: number,
  placed_at: string,       // ISO timestamp
  message: "Order queued for execution"
}
```

### 2. Paper Trading ✅

**Components**: `UnifiedDashboard.tsx`, `PNLPanel.tsx`, `PaperTradingPage.tsx`

**Integration**:
- ✅ Uses `paperTradingApi` from `mockEndpoints`
- ✅ Real-time portfolio updates via `useQuery` with `refetchInterval`
- ✅ WebSocket integration for live updates
- ✅ Error handling with fallback values

**API Endpoints**:
- `GET /api/v1/paper-trading/status` - Get paper trading status
- `GET /api/v1/paper-trading/portfolio` - Get portfolio value and positions
- `POST /api/v1/paper-trading/reset` - Reset portfolio
- `GET /api/v1/paper-trading/orders` - Get order history

### 3. Strategy Management ✅

**Components**: `StrategyPerformance.tsx`, `UnifiedDashboard.tsx`

**Integration**:
- ✅ Uses `strategiesApi` from `mockEndpoints`
- ✅ CRUD operations (create, read, update, delete)
- ✅ Start/stop strategy execution
- ✅ Performance metrics

**API Endpoints**:
- `GET /api/v1/strategies` - List strategies
- `POST /api/v1/strategies` - Create strategy
- `GET /api/v1/strategies/{id}` - Get strategy details
- `PUT /api/v1/strategies/{id}` - Update strategy
- `DELETE /api/v1/strategies/{id}` - Delete strategy
- `POST /api/v1/strategies/{id}/start` - Start strategy
- `POST /api/v1/strategies/{id}/stop` - Stop strategy
- `GET /api/v1/strategies/{id}/performance` - Get performance metrics

### 4. Order Management ✅

**Components**: `OrderManagement.tsx`, `OrdersPage.tsx`

**Integration**:
- ✅ Uses `ordersApi` from `mockEndpoints`
- ✅ List orders with filtering
- ✅ Order cancellation
- ✅ Real-time updates via query invalidation

**API Endpoints**:
- `GET /api/v1/orders/orders` - List orders (with filters)
- `GET /api/v1/orders/orders/{order_id}` - Get order details
- `POST /api/v1/orders/orders/{order_id}/cancel` - Cancel order

### 5. Positions ✅

**Components**: `OrderManagement.tsx`, `PNLPanel.tsx`

**Integration**:
- ✅ Uses `positionsApi` from `mockEndpoints`
- ✅ Real-time position updates
- ✅ P&L calculation

**API Endpoints**:
- `GET /api/v1/orders/positions` - List positions

### 6. Market Data ✅

**Components**: `MarketDataPanel.tsx`, `MarketWatch.tsx`, `AdvancedTradingChart.tsx`

**Integration**:
- ✅ Uses `marketDataApi` from `mockEndpoints`
- ✅ WebSocket for real-time updates
- ✅ Historical data fetching

**API Endpoints**:
- `GET /api/v1/market-data/historical` - Get historical data

### 7. Order Book ✅

**Components**: `OrderBookVisualization.tsx`, `MarketDepth.tsx`

**Integration**:
- ✅ Uses `orderbookApi` from `mockEndpoints`
- ✅ WebSocket for real-time updates
- ✅ Snapshot and update endpoints

**API Endpoints**:
- `GET /api/v1/orderbook/{instrument}` - Get order book snapshot
- `POST /api/v1/orderbook/{instrument}/update` - Update order book
- `GET /api/v1/orderbook/{instrument}/stats` - Get order book statistics

---

## 🔄 Mock Data Integration

### How It Works

All API calls go through `mockEndpoints.ts` which:
1. Checks `USE_MOCK_DATA` flag
2. Routes to mock service if enabled
3. Routes to real API if disabled

**Toggle Mock Data**:
- URL parameter: `?mock=true`
- UI toggle: Click "MOCK DATA" chip
- Local storage: `USE_MOCK_DATA` key

### Mock Data Features

- ✅ All endpoints have mock implementations
- ✅ Realistic data generation
- ✅ Simulated delays
- ✅ Error scenarios
- ✅ WebSocket mock support

---

## 🧪 Testing Integration

### Local Testing

1. **Start Backend**:
```bash
cd backend
uvicorn app.main:app --reload
```

2. **Start Frontend**:
```bash
cd frontend
npm run dev
```

3. **Test Order Placement**:
- Navigate to `/trading`
- Fill order form
- Click "Place Order"
- Verify toast notification
- Check order appears in order management

4. **Test Paper Trading**:
- Navigate to dashboard
- Check portfolio value
- Place order
- Verify portfolio updates

5. **Test Strategy Execution**:
- Create strategy with `is_paper_trading=true`
- Start strategy
- Verify orders are created
- Check paper trading portfolio

---

## 📝 Field Name Mapping

### Frontend → Backend

| Frontend (camelCase) | Backend (snake_case) |
|---------------------|---------------------|
| `orderType` | `order_type` |
| `productType` | `product_type` |
| `triggerPrice` | `trigger_price` |
| `stopLoss` | `stop_loss` |

### Backend → Frontend

| Backend (snake_case) | Frontend (camelCase) |
|---------------------|---------------------|
| `order_id` | `orderId` |
| `placed_at` | `placedAt` |
| `filled_at` | `filledAt` |

---

## 🔧 Error Handling

### Standard Error Response

```typescript
{
  detail: string  // Error message
}
```

### Frontend Error Handling

- ✅ Toast notifications for user feedback
- ✅ Error boundaries for component-level errors
- ✅ Fallback values for missing data
- ✅ Retry logic for failed requests
- ✅ Loading states during API calls

---

## 🚀 Real-time Updates

### Query Invalidation

After mutations, queries are invalidated to refresh data:

```typescript
queryClient.invalidateQueries({ queryKey: ['orders'] })
queryClient.invalidateQueries({ queryKey: ['positions'] })
queryClient.invalidateQueries({ queryKey: ['portfolio'] })
```

### WebSocket Integration

- ✅ Terminal logs: `/ws/terminal`
- ✅ Market data: `/ws/market-data`
- ✅ Metrics: `/ws/metrics`
- ✅ Order book: `/ws/orderbook/{instrument}`

---

## 📚 API Client Configuration

**File**: `frontend/src/api/client.ts`

- Base URL: `http://localhost:8000/api/v1`
- Authentication: JWT token in `Authorization` header
- Content-Type: `application/json`
- Error handling: Automatic token refresh

---

## ✅ Integration Checklist

- [x] Order placement
- [x] Order cancellation
- [x] Order listing
- [x] Position management
- [x] Paper trading
- [x] Strategy management
- [x] Market data
- [x] Order book
- [x] WebSocket connections
- [x] Error handling
- [x] Loading states
- [x] Real-time updates

---

**Status**: ✅ **All Core Integrations Complete**

All frontend components are integrated with backend APIs and ready for local testing.
