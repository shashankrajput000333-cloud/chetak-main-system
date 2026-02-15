# 🚀 Quick Start Guide - Chetak HFT Algo

**Get started with Chetak HFT Algo in 5 minutes!**

---

## ⚡ Quick Start (5 Minutes)

### Step 1: Start Services (2 minutes)
```bash
# Start backend
docker-compose up -d postgres redis backend celery-worker

# Start frontend (new terminal)
cd frontend
npm install  # First time only
npm run dev
```

### Step 2: Access App (30 seconds)
1. Open: http://localhost:3000
2. Login with PIN: **1234**

### Step 3: Create Your First Bot (2 minutes)
1. Click **"📚 Marketplace"** in sidebar
2. Find **"Supertrend"** strategy (⭐4.7 - highest rated!)
3. Click **"Deploy"** button
4. Fill in bot details:
   - Bot name: "My First Bot"
   - Capital: ₹100,000 (or your amount)
   - Broker: Fyers (or your broker)
   - Symbols: NSE:SBIN-EQ (or your symbols)
5. Click **"Deploy Bot"**

### Step 4: Start Trading (30 seconds)
1. Go to **"🤖 My Bots"**
2. Find your bot
3. Click **▶ (Start)** button
4. Watch real-time P&L!

**Total Time**: < 5 minutes from zero to trading! ⚡

---

## 🎯 What You Can Do

### Multi-Bot Management
- Run 5-10 bots simultaneously
- Each with different strategies
- Monitor all bots in one place
- Control each bot individually

### Strategy Marketplace
- Browse 19 pre-built strategies
- Filter by category, risk, time horizon
- Search strategies
- Deploy in one click

### Real-Time Monitoring
- Live P&L updates
- Trade count and win rate
- Performance metrics
- Status indicators

---

## Developer Quick Start: Running Tests

### Backend Unit Tests (61 tests, no Docker required)
```bash
cd services/backend
python -m pytest tests/ -v
```

### Integration Tests (50 tests, requires Docker)
```powershell
# Windows:
.\scripts\run-integration-tests.ps1

# Linux/macOS:
./scripts/run-integration-tests.sh
```

### Core Service Tests (126 tests)
```bash
make test           # All core services
make test-backend   # Backend only
```

### System Health Check
```bash
# Quick health probe
curl http://localhost:8000/healthz

# Pool stats (authenticated)
curl http://localhost:8000/api/v1/debug/pool-stats -H "Authorization: Bearer $TOKEN"
```

---

## Next Steps

### Learn More
- [Creating Bots](CREATING_BOTS.md) - Detailed bot creation guide
- [Deploying Strategies](DEPLOYING_STRATEGIES.md) - Strategy deployment
- [Monitoring Performance](MONITORING_PERFORMANCE.md) - Performance tracking

### Explore Features
- [Bot Management](../features/BOT_MANAGEMENT.md) - All bot features
- [Strategy Marketplace](../features/STRATEGY_MARKETPLACE.md) - All marketplace features

### Advanced
- [API Documentation](../api/API_OVERVIEW.md) - Use the API
- [Development Guide](../development/SETUP_GUIDE.md) - Develop features
- [Testing Guide](../TESTING_GUIDE.md) - Full testing infrastructure
- [Implementation Status](../design/IMPLEMENTATION_STATUS.md) - Build progress

---

**Last Updated**: 2026-02-14
