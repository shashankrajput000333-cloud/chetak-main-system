> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Cursor Multi-Agent Development Guide

## How to Use Multiple Agents in Cursor for Parallel Development

While Cursor doesn't support true parallel AI agents, you can effectively parallelize development by breaking tasks into independent chunks and using Cursor's features strategically.

---

## 🎯 Strategy: Task-Based Parallel Development

### Method 1: Sequential Multi-Agent Workflow

**How it works:**
1. Break project into independent tasks
2. Work on one task at a time with focused context
3. Complete task → Commit → Move to next task
4. Multiple developers can work on different tasks simultaneously

**Example Workflow:**
```bash
# Agent 1: Working on Zerodha Broker
# Focus: Only backend/app/brokers/zerodha.py
# Context: Only broker-related files

# Agent 2: Working on Chart Components  
# Focus: Only frontend/src/components/charts/*.tsx
# Context: Only frontend chart files

# Agent 3: Working on Tests
# Focus: Only backend/tests/unit/test_zerodha.py
# Context: Only test files
```

---

## 📋 Practical Implementation

### Step 1: Create Task Branches

```bash
# Developer 1 - Backend Broker
git checkout -b feature/A1.1-zerodha-broker
# Work on: backend/app/brokers/zerodha.py

# Developer 2 - Frontend Charts
git checkout -b feature/B2.2-advanced-charting
# Work on: frontend/src/components/charts/*.tsx

# Developer 3 - Testing
git checkout -b feature/C2.1-broker-tests
# Work on: backend/tests/unit/test_zerodha.py
```

### Step 2: Use Cursor's Focused Context

**For Backend Tasks:**
```
@backend/app/brokers/zerodha.py
@backend/app/brokers/base.py
@docs/broker-documentation/zerodha/SUMMARY.md

Implement Zerodha broker with order placement, position management, and market data fetching.
Follow the same pattern as fyers.py but use Zerodha KiteConnect API.
```

**For Frontend Tasks:**
```
@frontend/src/components/charts/TradingChart.tsx
@frontend/src/components/indicators/IndicatorChart.tsx

Add drawing tools (trend lines, support/resistance) to TradingView charts.
Implement chart annotations and technical studies overlay.
```

**For Testing Tasks:**
```
@backend/tests/unit/test_fyers.py
@backend/app/brokers/zerodha.py

Create comprehensive unit tests for Zerodha broker.
Test all methods: place_order, get_positions, get_market_data, etc.
Mock KiteConnect API responses.
```

---

## 🔄 Parallel Development Workflow

### Phase 1: Independent Backend Tasks (Can run in parallel)

#### Task A1.1: Zerodha Broker
**Files**: `backend/app/brokers/zerodha.py`  
**Context**: Only broker files, base broker, Zerodha docs  
**Estimated**: 4-6 hours  
**Dependencies**: None

**Cursor Prompt:**
```
Implement Zerodha broker integration following the BaseBroker interface.
Reference: @backend/app/brokers/fyers.py for structure
Docs: @docs/broker-documentation/zerodha/SUMMARY.md

Features needed:
- Order placement (market, limit, SL, SL-M)
- Position management
- Market data fetching
- Account balance
- WebSocket subscription (if available)

Use KiteConnect library. Handle authentication via KiteConnect login flow.
```

#### Task A1.2: Shoonya Broker
**Files**: `backend/app/brokers/shoonya.py`  
**Context**: Only broker files, base broker, Shoonya docs  
**Estimated**: 4-6 hours  
**Dependencies**: None

**Cursor Prompt:**
```
Implement Shoonya broker integration using SmartAPI.
Reference: @backend/app/brokers/fyers.py for structure
Docs: @docs/broker-documentation/shoonya/SUMMARY.md

Features needed:
- SmartAPI authentication
- Order placement
- Position management
- Market data
```

#### Task A2.2: Sample Strategies
**Files**: `backend/app/strategies/sample_strategies.py`  
**Context**: Strategy files, indicators, base strategy  
**Estimated**: 6-8 hours  
**Dependencies**: None

**Cursor Prompt:**
```
Create sample trading strategies:
1. Moving Average Crossover
2. RSI Divergence
3. Bollinger Bands Mean Reversion

Reference: @backend/app/strategies/base.py
Use: @backend/app/indicators/technical_indicators.py

Each strategy should:
- Generate entry/exit signals
- Calculate position size
- Set stop loss and target
- Follow BaseStrategy interface
```

---

### Phase 2: Independent Frontend Tasks (Can run in parallel)

#### Task B2.2: Advanced Charting
**Files**: `frontend/src/components/charts/TradingChart.tsx`  
**Context**: Chart components, TradingView docs  
**Estimated**: 6-8 hours  
**Dependencies**: None

**Cursor Prompt:**
```
Enhance TradingChart component with:
- Drawing tools (trend lines, horizontal/vertical lines)
- Chart annotations (text, shapes)
- Technical studies overlay
- Chart templates/save layouts

Use TradingView Lightweight Charts API.
Reference: https://tradingview.github.io/lightweight-charts/
```

#### Task B3.2: Market Depth Heatmap
**Files**: `frontend/src/components/orderbook/DepthHeatmap.tsx`  
**Context**: Order book components, Recharts  
**Estimated**: 5-6 hours  
**Dependencies**: None

**Cursor Prompt:**
```
Create a market depth heatmap visualization component.
Show bid/ask depth with color-coded volume levels.
Use Recharts or D3.js for visualization.

Features:
- Visual depth representation
- Color gradient for volume
- Interactive tooltips
- Real-time updates
```

#### Task B4.2: Order History Table
**Files**: `frontend/src/pages/orders/OrdersPage.tsx`  
**Context**: Order pages, Material-UI  
**Estimated**: 3-4 hours  
**Dependencies**: None

**Cursor Prompt:**
```
Enhance OrdersPage with:
- Sortable table (by date, status, instrument, P&L)
- Filtering (status, instrument, date range)
- Export functionality (CSV, Excel)
- Pagination
- Real-time updates

Use Material-UI DataGrid or react-table.
```

---

## 🎯 Cursor-Specific Tips

### 1. Use @ Symbol for Focused Context

**Good (Focused):**
```
@backend/app/brokers/zerodha.py
@backend/app/brokers/base.py
Implement order placement method
```

**Bad (Too Broad):**
```
Implement order placement for all brokers
```

### 2. Create Task-Specific Branches

```bash
# Each developer/agent works on separate branch
git checkout -b feature/TASK-ID-description
# Work on task
git commit -m "feat(TASK-ID): Description"
git push origin feature/TASK-ID-description
# Create PR
```

### 3. Use TODO Comments for Task Tracking

```python
# TODO: A1.1 - Implement Zerodha order placement
# TODO: A1.1 - Add position management
# TODO: A1.1 - Implement market data fetching
```

### 4. Leverage Codebase Search

```
@codebase_search How does Fyers broker implement order placement?
Use this pattern for Zerodha broker implementation.
```

---

## 📊 Task Assignment Matrix

### Week 1: Backend Focus

| Task | Developer | Branch | Files | Status |
|------|-----------|--------|-------|--------|
| A1.1: Zerodha | Dev 1 | `feature/A1.1-zerodha` | `brokers/zerodha.py` | ⚪ |
| A1.2: Shoonya | Dev 2 | `feature/A1.2-shoonya` | `brokers/shoonya.py` | ⚪ |
| A2.2: Strategies | Dev 3 | `feature/A2.2-strategies` | `strategies/sample_strategies.py` | ⚪ |
| A4.2: Data Sources | Dev 4 | `feature/A4.2-data-sources` | `core/market_data_feed.py` | ⚪ |

### Week 2: Frontend Focus

| Task | Developer | Branch | Files | Status |
|------|-----------|--------|-------|--------|
| B2.2: Charting | Dev 1 | `feature/B2.2-charting` | `components/charts/*` | ⚪ |
| B3.2: Heatmap | Dev 2 | `feature/B3.2-heatmap` | `components/orderbook/*` | ⚪ |
| B4.2: Order Table | Dev 3 | `feature/B4.2-orders` | `pages/orders/*` | ⚪ |
| B5.2: Strategy UI | Dev 4 | `feature/B5.2-strategy-ui` | `pages/strategies/*` | ⚪ |

---

## 🔧 Quick Commands for Each Agent

### Backend Agent Setup
```bash
# Clone and setup
git clone <repo>
cd advance-trading-app-cursor
git checkout -b feature/TASK-ID

# Install dependencies
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Run tests
pytest tests/ -v

# Start development
uvicorn app.main:app --reload
```

### Frontend Agent Setup
```bash
# Clone and setup
git clone <repo>
cd advance-trading-app-cursor
git checkout -b feature/TASK-ID

# Install dependencies
cd frontend
npm install

# Run tests
npm test

# Start development
npm run dev
```

---

## 📝 Task Completion Checklist

For each task, ensure:

- [ ] Code implemented
- [ ] Tests written (unit/integration)
- [ ] Documentation updated
- [ ] Linting passed (`flake8`, `npm run lint`)
- [ ] Tests passing (`pytest`, `npm test`)
- [ ] PR created with description
- [ ] Code reviewed
- [ ] Merged to main

---

## 🚀 Example: Parallel Development Session

### Scenario: 3 Developers Working Simultaneously

**Developer 1 - Backend (Zerodha Broker)**
```bash
git checkout -b feature/A1.1-zerodha-broker
# Open: backend/app/brokers/zerodha.py
# Context: @backend/app/brokers/base.py @docs/broker-documentation/zerodha/
# Work on: Order placement, positions, market data
```

**Developer 2 - Frontend (Charting)**
```bash
git checkout -b feature/B2.2-advanced-charting
# Open: frontend/src/components/charts/TradingChart.tsx
# Context: TradingView Lightweight Charts docs
# Work on: Drawing tools, annotations
```

**Developer 3 - Testing (Broker Tests)**
```bash
git checkout -b feature/C2.1-zerodha-tests
# Open: backend/tests/unit/test_zerodha.py
# Context: @backend/app/brokers/zerodha.py @backend/tests/unit/test_fyers.py
# Work on: Unit tests for Zerodha broker
```

**All work independently, submit PRs, merge when ready!**

---

## 💡 Best Practices

1. **Small, Focused PRs**: Keep changes focused on one task
2. **Clear Commit Messages**: `feat(A1.1): Implement Zerodha order placement`
3. **Test Coverage**: Write tests as you code
4. **Documentation**: Update docs with your changes
5. **Daily Sync**: Pull latest changes daily
6. **Communication**: Use PR comments for questions

---

## 📈 Progress Tracking

Track progress in `docs/PARALLEL_DEVELOPMENT_PLAN.md`:

```markdown
## Task A1.1: Zerodha Broker
- Status: 🟡 In Progress
- Assignee: Developer 1
- Branch: feature/A1.1-zerodha-broker
- PR: #123
- Estimated Completion: 2024-12-20
```

---

## 🎯 Next Steps

1. **Assign Tasks**: Distribute tasks from `AGENT_TASK_ASSIGNMENT.md`
2. **Create Branches**: Each developer creates their branch
3. **Work Independently**: Use focused Cursor context
4. **Submit PRs**: When tasks complete
5. **Review & Merge**: Code review, then merge
6. **Track Progress**: Update task status

---

**Remember**: While Cursor doesn't support true parallel AI agents, you can achieve parallel development by:
- Breaking tasks into independent chunks
- Using focused context (@symbols)
- Working on separate branches
- Coordinating through PRs and task tracking

**Last Updated**: 2024-12-19
