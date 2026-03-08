> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Agent Task Assignment Guide

## Quick Reference for Cursor Multi-Agent Development

### How to Use This Guide

1. **Pick a task** from the categories below
2. **Check dependencies** - ensure prerequisites are done
3. **Create a branch** - `git checkout -b feature/TASK-ID-description`
4. **Work independently** - each task is self-contained
5. **Submit PR** - when complete

---

## 🎯 Ready-to-Start Tasks (No Dependencies)

### Backend Tasks

#### Task A1.1: Zerodha Broker Implementation
```bash
# Files to create/modify:
backend/app/brokers/zerodha.py
backend/tests/unit/test_zerodha.py

# What to implement:
- Order placement (market, limit, SL, SL-M)
- Position management
- Market data fetching
- WebSocket subscription (if available)
- Account balance

# Reference:
- docs/broker-documentation/zerodha/SUMMARY.md
- backend/app/brokers/fyers.py (for structure)
```

#### Task A1.2: Shoonya Broker Implementation
```bash
# Files to create/modify:
backend/app/brokers/shoonya.py
backend/tests/unit/test_shoonya.py

# What to implement:
- SmartAPI integration
- Order management
- Market data
- Position tracking

# Reference:
- docs/broker-documentation/shoonya/SUMMARY.md
```

#### Task A2.2: Sample Strategies Implementation
```bash
# Files to create/modify:
backend/app/strategies/sample_strategies.py

# What to implement:
- Moving Average Crossover strategy
- RSI Divergence strategy
- Bollinger Bands strategy
- Each with signal generation logic

# Reference:
- backend/app/strategies/base.py
- backend/app/indicators/technical_indicators.py
```

#### Task A4.2: Multiple Data Sources
```bash
# Files to modify:
backend/app/core/market_data_feed.py

# What to implement:
- Support for multiple broker feeds
- Data aggregation logic
- Source priority management
```

### Frontend Tasks

#### Task B2.2: Advanced Charting Features
```bash
# Files to modify:
frontend/src/components/charts/TradingChart.tsx

# What to implement:
- Drawing tools (trend lines, support/resistance)
- Chart annotations
- Technical studies overlay
- Chart templates

# Libraries to use:
- TradingView Lightweight Charts (already installed)
```

#### Task B3.2: Market Depth Heatmap
```bash
# Files to create:
frontend/src/components/orderbook/DepthHeatmap.tsx

# What to implement:
- Visual depth representation
- Color-coded volume levels
- Interactive tooltips

# Libraries to use:
- Recharts or D3.js
```

#### Task B4.2: Order History Table
```bash
# Files to modify:
frontend/src/pages/orders/OrdersPage.tsx

# What to implement:
- Sortable table
- Filtering (by status, instrument, date)
- Export functionality (CSV, Excel)
- Pagination

# Libraries to use:
- Material-UI DataGrid or react-table
```

#### Task B5.2: Strategy Performance Dashboard
```bash
# Files to create:
frontend/src/pages/strategies/StrategyPerformance.tsx

# What to implement:
- Live vs backtest comparison charts
- Performance metrics visualization
- Drawdown charts
- Trade analysis

# Libraries to use:
- Recharts, TradingView charts
```

---

## 🔗 Dependent Tasks (Start After Prerequisites)

### Task C1.1: Complete REST API Endpoints
**Dependencies**: A1 (Brokers), A2 (Strategies), A3 (Orders)

```bash
# Files to modify:
backend/app/api/v1/endpoints/*.py

# What to implement:
- Complete CRUD for all resources
- Error handling
- Input validation
- Response formatting
```

### Task C2.1: Unit Tests for Brokers
**Dependencies**: A1 (Brokers)

```bash
# Files to create:
backend/tests/unit/test_zerodha.py
backend/tests/unit/test_shoonya.py
backend/tests/unit/test_upstox.py

# What to implement:
- Mock broker API responses
- Test all broker methods
- Test error handling
- Test edge cases
```

---

## 📋 Task Checklist Template

Copy this for each task:

```markdown
## Task: [TASK-ID] - [Description]

### Status
- [ ] Not Started
- [ ] In Progress
- [ ] Code Complete
- [ ] Tests Written
- [ ] Documentation Updated
- [ ] PR Submitted
- [ ] Reviewed & Merged

### Files Changed
- [ ] File 1
- [ ] File 2
- [ ] Tests

### Dependencies
- [ ] Dependency 1 complete
- [ ] Dependency 2 complete

### Notes
- Add any blockers or questions here
```

---

## 🚀 Quick Commands for Agents

### Setup
```bash
# Clone repo
git clone <repo-url>
cd advance-trading-app-cursor

# Create branch
git checkout -b feature/TASK-ID-description

# Install dependencies
cd backend && pip install -r requirements.txt
cd ../frontend && npm install
```

### Development
```bash
# Backend
cd backend
pytest tests/ -v  # Run tests
uvicorn app.main:app --reload  # Start server

# Frontend
cd frontend
npm test  # Run tests
npm run dev  # Start dev server
```

### Before PR
```bash
# Run all tests
cd backend && pytest tests/ -v
cd ../frontend && npm test

# Check linting
cd backend && flake8 app/
cd ../frontend && npm run lint

# Commit
git add .
git commit -m "feat(TASK-ID): Description"
git push origin feature/TASK-ID-description
```

---

## 📊 Progress Tracking

### Backend Progress
- [ ] A1: Broker Integration (0/5 tasks)
- [ ] A2: Strategy Engine (1/4 tasks)
- [ ] A3: Order Management (2/4 tasks)
- [ ] A4: Market Data (2/4 tasks)
- [ ] A5: Backtesting (1/4 tasks)
- [ ] A6: Risk Management (1/4 tasks)

### Frontend Progress
- [ ] B1: Dashboard (1/4 tasks)
- [ ] B2: Charting (1/4 tasks)
- [ ] B3: Order Book (1/4 tasks)
- [ ] B4: Order Management UI (0/4 tasks)
- [ ] B5: Strategy Management UI (0/4 tasks)
- [ ] B6: Monitoring UI (1/4 tasks)

### Integration Progress
- [ ] C1: API Integration (2/4 tasks)
- [ ] C2: Testing (1/5 tasks)
- [ ] C3: Data Pipeline (0/4 tasks)

---

## 🎯 Priority Tasks (Start Here)

### High Priority (Week 1)
1. **A1.1**: Zerodha Broker ✅ Critical
2. **A1.2**: Shoonya Broker ✅ Critical
3. **B2.2**: Advanced Charting ✅ High Value
4. **B4.2**: Order History Table ✅ High Value
5. **C2.1**: Unit Tests ✅ Quality

### Medium Priority (Week 2)
1. **A2.2**: Sample Strategies
2. **B3.2**: Market Depth Heatmap
3. **B5.2**: Strategy Performance Dashboard
4. **A4.2**: Multiple Data Sources

### Low Priority (Week 3+)
1. **D1.2**: User Guide
2. **D2.2**: CI/CD Pipeline
3. **B1.2**: Dashboard Customization

---

## 💡 Tips for Multi-Agent Development

1. **Communicate Early**: If you're blocked, ask immediately
2. **Small PRs**: Keep changes focused and reviewable
3. **Test First**: Write tests before implementation
4. **Document**: Update docs as you code
5. **Sync Daily**: Pull latest changes daily
6. **Resolve Conflicts**: Handle merge conflicts promptly

---

**Last Updated**: 2024-12-19
