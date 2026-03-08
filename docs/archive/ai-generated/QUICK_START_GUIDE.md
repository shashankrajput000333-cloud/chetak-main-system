> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🚀 Quick Start Guide - Unified Dashboard

**Version**: 1.6.0  
**Last Updated**: 2026-01-25

---

## ✅ What's New

### Unified Dashboard
- Single dashboard integrating all features
- Real-time WebSocket updates
- Intelligent caching
- Consistent error handling

### Unified API Service
- All API calls go through UnifiedAPIService
- Automatic caching
- Error handling
- Type safety

---

## 🚀 Quick Start

### 1. Start Backend

```powershell
# Minimal services (recommended for development)
.\start-docker.ps1 -Minimal

# Or full stack
.\start-docker.ps1
```

### 2. Start Frontend

```powershell
cd frontend
npm install
npm run dev
```

### 3. Access Application

- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs

### 4. Login

- **Username**: `admin`
- **PIN**: `1234`

---

## 📊 Default Dashboard

On login, you'll see:

1. **Stats Cards** (Top)
   - Total Bots
   - Running Bots
   - Total P&L
   - Total Trades
   - Win Rate

2. **Active Bots** (Left Column)
   - Grid of bot cards
   - Quick actions (start/stop/pause)
   - Performance indicators

3. **Market Watch** (Left Column)
   - 5 default symbols
   - Live price updates
   - Change indicators

4. **Quick Order Panel** (Right Column)
   - Place orders quickly
   - Symbol autocomplete
   - Quantity presets

5. **Portfolio Summary** (Right Column)
   - Total P&L
   - ROI
   - Realized/Unrealized breakdown
   - Win rate

---

## 🎯 Key Features

### Bot Management
- **Create Bot**: Click "New Bot" → Wizard opens
- **Start/Stop/Pause**: Click buttons on bot card
- **View Details**: Click bot card
- **Delete**: Click delete button (with confirmation)

### Trading
- **Quick Order**: Use Quick Order Panel on dashboard
- **Bracket Order**: Navigate to Trading → Bracket Order
- **Cover Order**: Navigate to Trading → Cover Order
- **View Orders**: Navigate to Orders page
- **View Positions**: Navigate to Positions page

### Analytics
- **Portfolio Analytics**: View on dashboard
- **Backtest**: Navigate to Analytics → Backtest
- **Charts**: Navigate to Charts page

---

## 🔧 Default Behavior

### Auto-Connect
- WebSocket connections auto-connect on dashboard load
- Bot updates stream in real-time
- Market data updates every 2 seconds

### Auto-Refresh
- Market data: 1 second
- Bot status: 5 seconds
- Portfolio: 5 seconds
- Orders: 3 seconds

### Caching
- API responses cached intelligently
- Cache TTL varies by endpoint
- Cache cleared on mutations

---

## 🐛 Troubleshooting

### Dashboard Not Loading
1. Check backend is running: `.\start-docker.ps1 -Status`
2. Check browser console for errors
3. Verify authentication token

### WebSocket Not Connecting
1. Check backend WebSocket endpoint
2. Verify authentication token
3. Check browser console for connection errors

### API Errors
1. Check backend logs
2. Verify API endpoint exists
3. Check authentication token
4. Check network connectivity

---

## 📚 Documentation

- **Refactoring Plan**: `docs/UI_REFACTORING_PLAN.md`
- **System Behavior**: `docs/SYSTEM_DEFAULT_BEHAVIOR.md`
- **Migration Guide**: `docs/REMAINING_MIGRATIONS.md`
- **API Service**: `frontend/src/services/UnifiedAPIService.ts`

---

## 🎉 You're Ready!

The unified dashboard is ready to use. All critical features are integrated and working.

**Happy Trading!** 🏇⚡
