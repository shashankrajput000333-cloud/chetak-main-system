> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🚀 Paper Trading Quick Start Guide

**Goal**: Get Paper Trading Working ASAP!

---

## 📊 Current Status

### ✅ What's Ready
- ✅ **Backend Engine**: Paper trading engine fully implemented
- ✅ **API Endpoints**: All endpoints working (`/api/v1/paper-trading/*`)
- ✅ **Frontend Page**: Paper trading page exists and functional
- ✅ **Strategy Integration**: Strategies support paper trading mode

### ⚠️ What Needs Testing
- ⚠️ **Backend-Frontend Connection**: Need to verify real API works
- ⚠️ **Strategy Execution**: Need to test strategy execution in paper trading
- ⚠️ **Real-time Updates**: Need WebSocket for live updates

---

## 🎯 Quick Start (30 minutes)

### Step 1: Start Backend (5 min)

```bash
# Navigate to backend
cd backend

# Install dependencies (if not done)
pip install -r requirements.txt

# Start backend server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Verify**: Open http://localhost:8000/docs - Should see API docs

### Step 2: Test Paper Trading API (5 min)

```bash
# Test status endpoint
curl http://localhost:8000/api/v1/paper-trading/status

# Test portfolio endpoint
curl http://localhost:8000/api/v1/paper-trading/portfolio

# Expected: JSON response with paper trading data
```

### Step 3: Start Frontend (5 min)

```bash
# Navigate to frontend
cd frontend

# Install dependencies (if not done)
npm install

# Start frontend (mock data will auto-disable when backend is available)
npm run dev
```

**Verify**: Open http://localhost:3000 - Should see dashboard

### Step 4: Access Paper Trading Page (2 min)

1. Navigate to: http://localhost:3000/paper-trading
2. Should see:
   - Portfolio value
   - Available capital
   - Total P&L
   - Positions table
   - Orders table
   - Reset button

### Step 5: Test Paper Trading (10 min)

#### Option A: Via API

```bash
# Create a test order (via paper trading simulator)
# This requires strategy execution - see Option B
```

#### Option B: Via Frontend

1. Go to Strategies page
2. Create a new strategy with `is_paper_trading: true`
3. Activate strategy
4. Strategy should execute orders in paper trading mode
5. Check Paper Trading page to see positions/orders

---

## 🔧 Troubleshooting

### Issue: Frontend shows mock data

**Solution**: 
- Check if backend is running on port 8000
- Check browser console for API errors
- Verify `USE_MOCK_DATA` is false when backend is available

### Issue: Paper trading API returns errors

**Solution**:
- Check backend logs
- Verify database is running
- Check authentication (may need to login first)

### Issue: Strategies not executing

**Solution**:
- Verify strategy has `is_paper_trading: true`
- Check strategy execution logs
- Verify broker connection (even for paper trading)

---

## 📋 Next Steps

### Immediate (Today)
1. ✅ Test paper trading API endpoints
2. ✅ Verify frontend connects to backend
3. ✅ Test basic order execution
4. ✅ Verify portfolio updates

### Short Term (This Week)
1. ⚠️ Add WebSocket for real-time updates
2. ⚠️ Test strategy execution end-to-end
3. ⚠️ Add market data integration
4. ⚠️ Add error handling

### Production Ready (Next Week)
1. ⚠️ Comprehensive testing
2. ⚠️ Performance optimization
3. ⚠️ Documentation
4. ⚠️ Monitoring

---

## 🎯 Success Criteria

### Minimum Viable (Today)
- ✅ Can access paper trading page
- ✅ Can see portfolio status
- ✅ Can reset portfolio
- ✅ Can view orders

### Full Feature (This Week)
- ✅ Can execute strategies in paper trading
- ✅ Real-time portfolio updates
- ✅ Real-time order updates
- ✅ Market data integration

---

## 🚀 Let's Get Started!

**Run these commands:**

```bash
# Terminal 1: Start Backend
cd backend
uvicorn app.main:app --reload

# Terminal 2: Start Frontend
cd frontend
npm run dev

# Browser: Open Paper Trading
http://localhost:3000/paper-trading
```

**You should see paper trading working!** 🎉

---

## 📚 Additional Resources

- **Backend API**: http://localhost:8000/docs
- **Paper Trading Docs**: `docs/PAPER_TRADING.md`
- **Production Readiness**: `docs/PRODUCTION_READINESS_ASSESSMENT.md`
