> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Mock Data Quick Start

## 🚀 Instant Setup (30 seconds)

### Step 1: Start Dev Server
```bash
cd frontend
npm run dev
```

### Step 2: Open Dashboard
```
http://localhost:3000
```

**That's it!** Mock data is automatically enabled in development mode! 🎉

---

## 🎛️ Toggle Mock Data

### In Browser
Click the **"MOCK DATA"** chip in the dashboard header to toggle.

### Via URL
```
http://localhost:3000?mock=true   # Enable mock
http://localhost:3000?mock=false  # Disable mock
```

### Via Console
```javascript
// Enable mock data
localStorage.setItem('useMockData', 'true')
location.reload()

// Disable mock data
localStorage.setItem('useMockData', 'false')
location.reload()
```

---

## 📊 What You'll See

With mock data enabled, you'll see:

- ✅ **50+ Orders** - Various statuses and types
- ✅ **8 Positions** - With P&L calculations
- ✅ **6 Strategies** - With performance metrics
- ✅ **Portfolio Data** - Realistic values
- ✅ **Real-time Updates** - WebSocket events every 1-5 seconds
- ✅ **Market Data** - Multiple instruments
- ✅ **Order Book** - Depth visualization
- ✅ **Terminal Logs** - 100+ realistic logs

---

## 🎯 Quick Test

1. Open dashboard: `http://localhost:3000`
2. Check header - Should show "MOCK DATA" chip
3. See data populate in all components
4. Watch real-time updates in terminal logs
5. Toggle mock data on/off to compare

---

## 💡 Tips

- **Mock data auto-updates** every 1-5 seconds
- **All components work** with mock data
- **Toggle anytime** without code changes
- **Perfect for demos** and testing

---

**Ready to develop!** 🚀
