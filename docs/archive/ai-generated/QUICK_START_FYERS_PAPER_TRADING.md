> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🚀 Quick Start: Fyers + Paper Trading

**Goal**: Get Paper Trading Working with Fyers in 30 Minutes!

---

## ✅ What's Ready

### Fyers Broker: ✅ **90% Complete**
- ✅ All trading methods implemented
- ✅ Market data working
- ✅ WebSocket ready
- ✅ Authentication working

### Paper Trading: ✅ **85% Complete**
- ✅ Engine implemented
- ✅ Simulator implemented
- ✅ API endpoints working
- ✅ Frontend ready

### Integration: ✅ **Fixed!**
- ✅ Strategy engine wraps broker with simulator
- ✅ Paper trading flag respected

---

## 🎯 Quick Test (30 minutes)

### Step 1: Update Fyers Credentials (5 min)

**File**: `scripts/test_fyers_paper_trading.py`

Update these lines:
```python
config = {
    "client_id": "YOUR_CLIENT_ID",  # Your Fyers client ID
    "access_token": "YOUR_ACCESS_TOKEN",  # Your Fyers access token
}
```

**OR** use automated login:
```python
config = {
    "client_id": "YOUR_CLIENT_ID",
    "secret_key": "YOUR_SECRET_KEY",
    "fy_id": "YOUR_FY_ID",
    "totp_key": "YOUR_TOTP_KEY",
    "pin": "YOUR_PIN",
}
```

### Step 2: Run Test Script (5 min)

```bash
python scripts/test_fyers_paper_trading.py
```

**Expected Output**:
```
🚀 Testing Fyers + Paper Trading Integration
1️⃣  Creating Fyers broker...
   ✅ Broker created
2️⃣  Connecting to Fyers...
   ✅ Connected successfully
3️⃣  Getting market data from Fyers...
   ✅ SBIN Price: ₹500.00
4️⃣  Creating paper trading simulator...
   ✅ Simulator created
5️⃣  Checking initial portfolio...
   ✅ Initial Capital: ₹100000.00
6️⃣  Placing test order in paper trading...
   ✅ Order ID: ORD123456
   ✅ Status: FILLED
7️⃣  Checking positions...
   ✅ Positions: 1
8️⃣  Checking updated portfolio...
   ✅ Portfolio Value: ₹100500.00
✅ Test Complete!
```

### Step 3: Test via API (10 min)

#### Start Backend
```bash
cd backend
uvicorn app.main:app --reload
```

#### Test Paper Trading API
```bash
# Get status
curl http://localhost:8000/api/v1/paper-trading/status

# Get portfolio
curl http://localhost:8000/api/v1/paper-trading/portfolio

# Get orders
curl http://localhost:8000/api/v1/paper-trading/orders
```

### Step 4: Test Frontend (10 min)

#### Start Frontend
```bash
cd frontend
npm run dev
```

#### Access Paper Trading
Open: http://localhost:3000/paper-trading

**Should See**:
- Portfolio value
- Available capital
- Total P&L
- Positions table
- Orders table

---

## 🔧 Troubleshooting

### Issue: Fyers Connection Fails

**Solution**:
1. Check credentials are correct
2. Verify access token is valid
3. Check if token expired (regenerate if needed)
4. Try automated login flow

### Issue: Market Data Not Available

**Solution**:
- Market may be closed
- Check market hours (9:15 AM - 3:30 PM IST)
- Paper trading will use fallback prices

### Issue: Paper Trading Not Working

**Solution**:
1. Check backend is running
2. Check API endpoints respond
3. Verify frontend connects to backend
4. Check browser console for errors

---

## 📋 Next Steps

### After Quick Test Works:
1. ✅ Create test strategy with `is_paper_trading: true`
2. ✅ Activate strategy
3. ✅ Verify orders execute in paper trading
4. ✅ Check portfolio updates

### For Production:
1. ⚠️ Add real-time WebSocket updates
2. ⚠️ Add error handling
3. ⚠️ Add comprehensive testing
4. ⚠️ Add monitoring

---

## 🎉 Success!

**If test script runs successfully, paper trading is working!**

**Next**: Test with real strategies and get ready for production! 🚀
