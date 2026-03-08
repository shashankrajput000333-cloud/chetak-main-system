> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Cursor Agent Setup Guide

## 🎯 Overview

⚠️ **IMPORTANT**: All agents use this setup **BY DEFAULT**. No additional setup required!

This guide helps agents (AI assistants) work effectively in this Cursor development environment. The setup is automatic - `.cursorrules` is loaded automatically, memory system is ready, and MCP servers are configured. This guide covers how to utilize these resources effectively.

---

## 🧠 Memory & Context System

### Project Memory Files

**All of these are automatically available - no setup needed!**

1. **`.cursorrules`** - Main project rules and context
   - ✅ **AUTO-LOADED** by Cursor (no action needed)
   - Project overview and architecture
   - Development workflow
   - Code style standards
   - Common patterns and practices

2. **`.cursor/agent-memory.json`** - Structured project memory
   - ✅ **Available for reference** (query when needed)
   - Project metadata
   - Architecture details
   - Key files and locations
   - Development workflows
   - Common issues and solutions

3. **`.cursor/mcp-config.json`** - MCP server configuration
   - ✅ **Configured and ready** (use when needed)
   - Available MCP servers
   - Usage guidelines
   - Project-specific settings

### How Agents Should Use Memory

#### On Project Start
1. ✅ Read `.cursorrules` for project context
2. ✅ Load `.cursor/agent-memory.json` for structured data
3. ✅ Check `docs/tasks.json` for current tasks
4. ✅ Review `orchestrator/FINAL_PROGRESS.md` for status
5. ✅ Check `docs/AGENT_WORKFLOWS_SUMMARY.md` for workflows

#### During Development
1. ✅ Reference memory files when unsure
2. ✅ Follow patterns documented in `.cursorrules`
3. ✅ Use mock data for UI development (see `docs/MOCK_DATA_GUIDE.md`)
4. ✅ Check task dependencies before starting

#### Before Completing Work
1. ✅ Update relevant documentation
2. ✅ Follow commit message format
3. ✅ Create PR with task ID
4. ✅ Mark task complete

---

## 🔧 MCP Server Configuration

### Available MCP Servers

#### 1. GitHub MCP Server
**Purpose**: GitHub integration for PRs, issues, and code search

**Usage**:
```typescript
// Search for code
search_code(query: "FastAPI endpoint", language: "python")

// List PRs
list_pull_requests(state: "open")

// Create PR
create_pull_request(title: "feat(TASK-123): Description", ...)
```

**When to Use**:
- Creating PRs for completed tasks
- Searching for similar code patterns
- Reviewing existing PRs
- Managing issues

**Best Practices**:
- Use `search_*` tools for targeted queries
- Use `list_*` tools for broad retrieval
- Always check for existing PRs before creating new ones
- Use PR templates when available

#### 2. Context7 MCP Server
**Purpose**: Documentation and code examples for libraries

**Usage**:
```typescript
// Get library documentation
get_documentation(library: "fastapi")

// Find code examples
get_examples(library: "react", topic: "hooks")
```

**When to Use**:
- Need library documentation
- Looking for code examples
- Understanding API usage
- Learning new libraries

#### 3. Cursor Browser Extension
**Purpose**: Browser automation for frontend testing

**Usage**:
```typescript
// Navigate to page
navigate(url: "http://localhost:3000")

// Interact with elements
click(selector: "#button-id")

// Test functionality
test_component(component: "OrderManagement")
```

**When to Use**:
- Testing UI components
- Verifying frontend functionality
- Debugging UI issues
- Testing mock data integration

#### 4. Cursor IDE Browser
**Purpose**: IDE browser for web development

**Usage**: Similar to browser extension, but integrated in IDE

**When to Use**:
- Frontend development
- Web app testing
- Page interaction

---

## 📋 Agent Workflow

### Initial Setup (First Time)

1. **Load Project Context**
   ```bash
   # Read project rules
   cat .cursorrules
   
   # Load memory
   cat .cursor/agent-memory.json
   
   # Check tasks
   python scripts/task_manager.py list
   ```

2. **Understand Architecture**
   - Review `README.md` for overview
   - Check `docs/AGENT_WORKFLOWS_SUMMARY.md` for workflows
   - Review `orchestrator/FINAL_PROGRESS.md` for status

3. **Set Up Development Environment**
   ```bash
   # Frontend
   cd frontend && npm install
   
   # Backend
   cd backend && pip install -r requirements.txt
   ```

4. **Enable Mock Data** (for UI development)
   - Mock data is auto-enabled in development mode
   - Or add `?mock=true` to URL
   - See `docs/MOCK_DATA_GUIDE.md` for details

### Daily Workflow

#### Morning Routine
1. ✅ Pull latest changes: `git pull origin main`
2. ✅ Check `docs/tasks.json` for new tasks
3. ✅ Review `orchestrator/FINAL_PROGRESS.md` for updates
4. ✅ Check for PRs that need review

#### Starting a Task
1. ✅ Read task details in `docs/tasks.json`
2. ✅ Check task dependencies
3. ✅ Review related code/files
4. ✅ Start task: `.\scripts\quick_start.ps1 -TaskId <ID> -Assignee <name>`
5. ✅ Create feature branch: `feature/TASK-ID-description`

#### During Development
1. ✅ Follow code style from `.cursorrules`
2. ✅ Use mock data for UI development
3. ✅ Write tests as you code
4. ✅ Commit frequently with proper format
5. ✅ Update documentation when needed

#### Completing a Task
1. ✅ Run all tests: `npm test` or `pytest tests/`
2. ✅ Check linting
3. ✅ Update documentation
4. ✅ Create PR with task ID in title
5. ✅ Mark task complete: `python scripts/task_manager.py complete --task-id <ID> --pr-url <URL>`

---

## 🎨 Frontend Development Guide

### Using Mock Data

**Mock data is automatically enabled in development mode!**

**Toggle Mock Data**:
- Click "MOCK DATA" chip in dashboard header
- Or add `?mock=true` to URL
- Or set `VITE_USE_MOCK_DATA=true` in `.env`

**Mock Data Files**:
- `frontend/src/utils/mockData.ts` - Data generators
- `frontend/src/services/mockApiService.ts` - Mock API service
- `frontend/src/utils/mockWebSocket.ts` - Mock WebSocket
- `frontend/src/api/mockEndpoints.ts` - Auto-switching endpoints

**Usage**:
```typescript
// Components automatically use mock data when enabled
import { strategiesApi } from '../api/mockEndpoints'

const { data } = useQuery({
  queryKey: ['strategies'],
  queryFn: () => strategiesApi.list().then(res => res.data),
})
```

### Frontend Patterns

**State Management**:
- Client state: Zustand (`frontend/src/stores/`)
- Server state: React Query (`useQuery`, `useMutation`)

**API Calls**:
- Use `mockEndpoints.ts` (auto-switches mock/real)
- Components don't need to know if mock is enabled

**WebSocket**:
- Use `useWebSocket` hook
- Supports both real and mock WebSocket
- Auto-reconnects with exponential backoff

**Error Handling**:
- Use `ErrorBoundary` component
- Wrap components that might error
- Show user-friendly error messages

**Loading States**:
- Use `LoadingSkeleton` component
- Show skeletons instead of "Loading..." text
- Context-aware loading states

**Performance**:
- Memoize components: `React.memo`
- Use `useMemoizedCallback` for callbacks
- Use `useDebounce` for search inputs
- Use `useThrottle` for scroll/resize handlers

---

## 🔧 Backend Development Guide

### Backend Patterns

**Async/Await**:
```python
# Always use async for I/O operations
async def get_orders():
    async with get_db_session() as session:
        result = await session.execute(select(Order))
        return result.scalars().all()
```

**Error Handling**:
```python
# Use try/except with proper logging
try:
    result = await broker_api.place_order(order)
except BrokerAPIError as e:
    logger.error(f"Order placement failed: {e}")
    raise
```

**Database**:
```python
# Use SQLAlchemy async sessions
async with get_db_session() as session:
    order = Order(...)
    session.add(order)
    await session.commit()
```

**Logging**:
```python
# Use app.core.console_logger
from app.core.console_logger import logger

logger.info("Order placed successfully")
logger.error("Order failed", exc_info=True)
```

---

## 🧪 Testing Guide

### Frontend Testing

**Run Tests**:
```bash
cd frontend
npm test                    # Run tests
npm run test:watch          # Watch mode
npm run test:coverage       # Coverage report
```

**Test with Mock Data**:
```typescript
import { mockData } from '../utils/mockData'

test('displays strategies', () => {
  const strategies = mockData.strategies(3)
  // Test with mock data...
})
```

### Backend Testing

**Run Tests**:
```bash
cd backend
pytest tests/              # Run all tests
pytest tests/test_orders.py  # Run specific file
pytest -v                  # Verbose output
pytest --cov=app           # Coverage report
```

---

## 🔍 Code Search Patterns

### Finding Code

**Backend API Endpoints**:
```bash
grep -r "@router\\.(get|post|put|delete)" backend/app/
```

**Frontend Components**:
```bash
grep -r "export.*function\|export.*const.*=" frontend/src/components/
```

**WebSocket Events**:
```bash
grep -r "ws\\.on\\|ws\\.emit" frontend/src/
```

**Broker Integrations**:
```bash
grep -r "class.*Broker" backend/app/brokers/
```

### Using Codebase Search

**Semantic Search**:
- Use Cursor's codebase search for semantic queries
- Example: "How does order placement work?"
- Example: "Where is WebSocket reconnection handled?"

**File Search**:
- Use glob patterns: `**/*.tsx` for React components
- Use file names: `OrderManagement.tsx`
- Use paths: `frontend/src/components/dashboard/`

---

## 📚 Documentation System

### Key Documentation Files

1. **`README.md`** - Project overview
2. **`docs/AGENT_WORKFLOWS_SUMMARY.md`** - Available workflows
3. **`docs/MOCK_DATA_GUIDE.md`** - Mock data usage
4. **`docs/UI_DEVELOPMENT_SUMMARY.md`** - UI development status
5. **`docs/tasks.json`** - Task management
6. **`orchestrator/FINAL_PROGRESS.md`** - Progress tracking

### When to Update Docs

- ✅ After adding new features
- ✅ After changing architecture
- ✅ After updating workflows
- ✅ When creating new components/modules
- ✅ When fixing important bugs

---

## 🚨 Troubleshooting

### Common Issues

**Frontend Issues**:
- **Missing dependencies**: `cd frontend && npm install`
- **Mock data not working**: Check `USE_MOCK_DATA` in `mockConfig.ts`
- **WebSocket not connecting**: Check token in auth store
- **Type errors**: Run `npm run type-check`

**Backend Issues**:
- **Database connection**: Check PostgreSQL is running
- **Redis connection**: Check Redis is running
- **Broker API errors**: Check credentials and rate limits
- **Import errors**: Check Python path and virtual environment

**Git Issues**:
- **Merge conflicts**: Pull latest, resolve conflicts, commit
- **Branch issues**: Check branch name format
- **PR issues**: Ensure task ID is in PR title

---

## ✅ Success Checklist

### For Each Task
- [ ] Code follows style guidelines
- [ ] Tests pass
- [ ] Documentation updated
- [ ] No linting errors
- [ ] PR created with task ID
- [ ] Task marked complete

### For Project
- [ ] All components work with mock data
- [ ] Error handling is comprehensive
- [ ] Performance is optimized
- [ ] Tests have good coverage
- [ ] Documentation is up-to-date

---

## 🎓 Learning Resources

### Project-Specific
- Review existing broker integrations for patterns
- Check `docs/` for architecture decisions
- Study `orchestrator/` for multi-agent patterns
- Review `frontend/src/utils/mockData.ts` for mock data patterns

### External
- FastAPI: https://fastapi.tiangolo.com/
- React: https://react.dev/
- Material-UI: https://mui.com/
- TradingView Charts: https://tradingview.github.io/lightweight-charts/

---

## 🚀 Quick Start Commands

```bash
# Setup
cd frontend && npm install
cd backend && pip install -r requirements.txt

# Development
cd frontend && npm run dev          # Start frontend (mock data auto-enabled)
cd backend && uvicorn app.main:app --reload  # Start backend

# Testing
cd frontend && npm test
cd backend && pytest tests/

# Task Management
python scripts/task_manager.py list
.\scripts\quick_start.ps1 -TaskId <ID> -Assignee <name>
```

---

## 📝 Memory Persistence

### What to Remember
- Current task being worked on
- Recent changes made
- Known issues or blockers
- Architecture decisions
- Code patterns used

### What to Forget
- Temporary debugging code
- Failed experiments
- Outdated information

---

**Remember**: Always check `docs/tasks.json` first, use mock data for UI development, and follow the established patterns!
