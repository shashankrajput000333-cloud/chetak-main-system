> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🚀 Parallel Execution Guide - Multi-Agent Development

## Overview

This guide explains how to enable **true parallel execution** where multiple agents/developers work on different tasks simultaneously in Cursor.

---

## 🎯 Quick Start - Parallel Assignment

### Step 1: Assign Multiple Tasks Simultaneously

```bash
# Assign 3 tasks to different agents
python scripts/parallel_assign.py assign --assignments '[{"task_id": "A1.2", "assignee": "agent1"}, {"task_id": "A1.4", "assignee": "agent2"}, {"task_id": "B2.2", "assignee": "agent3"}]'
```

### Step 2: Start All Tasks in Parallel

```bash
# Start all assigned tasks simultaneously
python scripts/parallel_assign.py start --task-ids "A1.2,A1.4,B2.2"
```

**Or use PowerShell:**
```powershell
.\scripts\parallel_start.ps1 -TaskIds "A1.2,A1.4,B2.2" -Assignees "agent1,agent2,agent3"
```

---

## 🔄 How Parallel Execution Works

### Architecture

```
┌─────────────────────────────────────────────────────────┐
│              Multi-Agent Development                    │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Agent 1 (Cursor Tab 1)    Agent 2 (Cursor Tab 2)    │
│  ┌──────────────────┐      ┌──────────────────┐      │
│  │ Task A1.2        │      │ Task A1.4        │      │
│  │ Branch: feature/  │      │ Branch: feature/  │      │
│  │   A1.2-...       │      │   A1.4-...       │      │
│  │                  │      │                  │      │
│  │ Working on:      │      │ Working on:      │      │
│  │ - shoonya.py     │      │ - upstox.py      │      │
│  └──────────────────┘      └──────────────────┘      │
│                                                         │
│  Agent 3 (Cursor Tab 3)    Agent 4 (Cursor Tab 4)     │
│  ┌──────────────────┐      ┌──────────────────┐      │
│  │ Task B2.2        │      │ Task B3.2        │      │
│  │ Branch: feature/  │      │ Branch: feature/  │      │
│  │   B2.2-...       │      │   B3.2-...       │      │
│  │                  │      │                  │      │
│  │ Working on:      │      │ Working on:      │      │
│  │ - TradingChart   │      │ - Heatmap        │      │
│  └──────────────────┘      └──────────────────┘      │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

### Key Principles

1. **Task Isolation**: Each task works on a separate Git branch
2. **No Conflicts**: Tasks are designed to be independent
3. **Parallel Commits**: Each agent commits independently
4. **Separate PRs**: Each task gets its own Pull Request

---

## 📋 Step-by-Step Parallel Workflow

### Phase 1: Assign Tasks

```bash
# Check available tasks
python scripts/parallel_assign.py available

# Assign multiple tasks
python scripts/parallel_assign.py assign --assignments '[
  {"task_id": "A1.2", "assignee": "agent1"},
  {"task_id": "A1.4", "assignee": "agent2"},
  {"task_id": "B2.2", "assignee": "agent3"}
]'
```

### Phase 2: Start All Tasks

```bash
# Start all assigned tasks (creates branches)
python scripts/parallel_assign.py start --task-ids "A1.2,A1.4,B2.2"
```

### Phase 3: Work in Parallel

**Agent 1 (Task A1.2):**
```bash
git checkout feature/A1.2-shoonya-broker-implementation
# Work on backend/app/brokers/shoonya.py
git add .
git commit -m "feat(A1.2): Implement Shoonya broker"
git push origin feature/A1.2-shoonya-broker-implementation
```

**Agent 2 (Task A1.4):**
```bash
git checkout feature/A1.4-upstox-broker-implementation
# Work on backend/app/brokers/upstox.py
git add .
git commit -m "feat(A1.4): Implement Upstox broker"
git push origin feature/A1.4-upstox-broker-implementation
```

**Agent 3 (Task B2.2):**
```bash
git checkout feature/B2.2-advanced-charting-features
# Work on frontend/src/components/charts/TradingChart.tsx
git add .
git commit -m "feat(B2.2): Add advanced charting features"
git push origin feature/B2.2-advanced-charting-features
```

### Phase 4: Monitor Progress

```bash
# Check parallel status
python scripts/parallel_assign.py status

# Check overall progress
python scripts/check_progress.py
```

---

## 🎮 Using Cursor for Parallel Development

### Method 1: Multiple Cursor Windows

1. **Open Multiple Cursor Instances:**
   - Window 1: Task A1.2
   - Window 2: Task A1.4
   - Window 3: Task B2.2

2. **Each Window:**
   - Checkout respective branch
   - Work independently
   - Commit and push separately

### Method 2: Cursor Multi-Agent Mode

1. **Enable Multi-Agent:**
   - Use Cursor's multi-agent feature
   - Assign different tasks to different agents
   - Each agent works in parallel

2. **Task Assignment:**
   ```bash
   # Agent 1
   python scripts/task_manager.py assign --task-id A1.2 --assignee agent1
   python scripts/task_manager.py start --task-id A1.2
   
   # Agent 2
   python scripts/task_manager.py assign --task-id A1.4 --assignee agent2
   python scripts/task_manager.py start --task-id A1.4
   ```

### Method 3: Focused Context Windows

1. **Create Focused Contexts:**
   - Each context focuses on one task
   - Use `.cursorrules` for task-specific rules
   - Work independently without interference

---

## 🔧 Parallel Assignment Scripts

### `parallel_assign.py`

**Features:**
- Assign multiple tasks simultaneously
- Start multiple tasks in parallel
- Show parallel development status
- List available tasks

**Usage:**
```bash
# Assign tasks
python scripts/parallel_assign.py assign --assignments '[...]'

# Start tasks
python scripts/parallel_assign.py start --task-ids "A1.2,A1.4"

# Check status
python scripts/parallel_assign.py status

# List available
python scripts/parallel_assign.py available
```

### `parallel_start.ps1`

**Features:**
- PowerShell script for Windows
- Assigns and starts tasks in one command
- Easy to use

**Usage:**
```powershell
.\scripts\parallel_start.ps1 -TaskIds "A1.2,A1.4,B2.2" -Assignees "agent1,agent2,agent3"
```

---

## 📊 Monitoring Parallel Progress

### Real-Time Status

```bash
# Parallel status
python scripts/parallel_assign.py status

# Overall progress
python scripts/check_progress.py

# Task details
python scripts/task_manager.py status
```

### Expected Output

```
======================================================================
PARALLEL DEVELOPMENT STATUS
======================================================================

🚧 IN PROGRESS (3):
  • A1.2: Shoonya Broker Implementation (agent1)
  • A1.4: Upstox Broker Implementation (agent2)
  • B2.2: Advanced Charting Features (agent3)

✅ AVAILABLE FOR PARALLEL ASSIGNMENT (5):
  • B3.2: Market Depth Heatmap
  • B4.2: Order History Table
  • B5.2: Strategy Performance Dashboard
  • A2.2: Sample Strategies Implementation
  • C2.1: Unit Tests for Brokers [depends on: A1.2]

✅ COMPLETED (1):
  • A1.1: Zerodha Broker Implementation
```

---

## 🎯 Best Practices

### 1. Task Independence

- ✅ **Good**: Tasks work on different files
- ✅ **Good**: Tasks in different categories (Backend vs Frontend)
- ❌ **Bad**: Tasks modifying same files simultaneously

### 2. Branch Management

- Each task gets its own branch
- Branch names: `feature/TASK-ID-description`
- No conflicts between branches

### 3. Communication

- Use task status to see what others are working on
- Check dependencies before starting
- Coordinate on shared components

### 4. Testing

- Each agent tests their own changes
- Run tests before pushing
- Create PRs with tests passing

---

## 🚨 Conflict Prevention

### Design Principles

1. **File Separation**: Tasks work on different files
2. **Category Separation**: Backend vs Frontend tasks
3. **Dependency Management**: Dependent tasks wait

### Conflict Resolution

If conflicts occur:

```bash
# Pull latest main
git checkout main
git pull origin main

# Rebase feature branch
git checkout feature/A1.2-shoonya-broker-implementation
git rebase main

# Resolve conflicts
# Continue rebase
git rebase --continue
```

---

## 📈 Example: 4 Tasks in Parallel

### Setup

```bash
# Assign 4 tasks
python scripts/parallel_assign.py assign --assignments '[
  {"task_id": "A1.2", "assignee": "agent1"},
  {"task_id": "A1.4", "assignee": "agent2"},
  {"task_id": "B2.2", "assignee": "agent3"},
  {"task_id": "B3.2", "assignee": "agent4"}
]'

# Start all
python scripts/parallel_assign.py start --task-ids "A1.2,A1.4,B2.2,B3.2"
```

### Workflow

**All agents work simultaneously:**

- **Agent 1**: `backend/app/brokers/shoonya.py`
- **Agent 2**: `backend/app/brokers/upstox.py`
- **Agent 3**: `frontend/src/components/charts/TradingChart.tsx`
- **Agent 4**: `frontend/src/components/market-depth/Heatmap.tsx`

**No conflicts** - different files, different categories!

---

## ✅ Verification

### Check Parallel Execution

```bash
# Status shows multiple in-progress tasks
python scripts/parallel_assign.py status

# Multiple branches exist
git branch | grep feature

# Multiple PRs can be created
gh pr list
```

---

## 🎓 Summary

**Parallel execution enables:**
- ✅ Multiple agents working simultaneously
- ✅ Faster development (4x speedup with 4 agents)
- ✅ Independent work streams
- ✅ No blocking dependencies
- ✅ True multi-agent development

**Use parallel assignment for:**
- Independent backend tasks
- Independent frontend tasks
- Different categories
- No shared file dependencies

**Start parallel development now:**
```bash
python scripts/parallel_assign.py available
python scripts/parallel_assign.py assign --assignments '[...]'
python scripts/parallel_assign.py start --task-ids "..."
```

---

**Happy parallel coding! 🚀**
