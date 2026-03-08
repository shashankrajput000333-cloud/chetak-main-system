> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Single Developer Quick Start

## 🚀 5-Minute Setup

```powershell
# 1. Run setup script
.\scripts\setup_single_dev.ps1

# 2. List available tasks
python scripts/helpers/task_manager.py list

# 3. Start a task
.\scripts\quick_start_single_dev.ps1 -TaskId A1.1

# 4. Get guidance (optional)
python -m orchestrator --cursor-help A1.1

# 5. Start coding!
```

---

## 📋 Essential Commands

### Task Management
```powershell
# List tasks
python scripts/helpers/task_manager.py list

# Start task
.\scripts\quick_start_single_dev.ps1 -TaskId A1.1

# Check status
python scripts/helpers/task_manager.py status

# Complete task
python scripts/helpers/task_manager.py complete --task-id A1.1 --pr-url <URL>
```

### Orchestrator Commands
```powershell
# Get task guidance
python -m orchestrator --cursor-help A1.1

# View patterns
python -m orchestrator --patterns

# Get suggestions
python -m orchestrator --suggestions A1.1

# Check status
python -m orchestrator --once

# Monitor continuously
python -m orchestrator --interval 60
```

### Git Workflow
```powershell
# Checkout task branch
git checkout feature/A1.1-*

# Commit changes
git add .
git commit -m "feat(A1.1): Description"

# Push branch
git push origin feature/A1.1-*
```

---

## 🎯 Workflow Options

### Option 1: Sequential (Recommended)
One task at a time, focused development.

```powershell
# Setup
.\scripts\setup_single_dev.ps1 -WorkflowMode "sequential" -MaxParallelTasks 1

# Use
.\scripts\quick_start_single_dev.ps1 -TaskId A1.1
# Work, commit, push, complete
# Then start next task
```

### Option 2: Parallel
Multiple tasks simultaneously.

```powershell
# Setup
.\scripts\setup_single_dev.ps1 -WorkflowMode "parallel" -MaxParallelTasks 3

# Use
python -m orchestrator --assign dev-1 A1.1
python -m orchestrator --assign dev-2 A1.2
python -m orchestrator --assign dev-3 A1.3

# Switch between branches
git checkout feature/A1.1-*
# Work, commit, push
git checkout feature/A1.2-*
# Work, commit, push
```

### Option 3: Intelligent
AI-powered guidance (requires LangGraph).

```powershell
# Setup
.\scripts\setup_single_dev.ps1 -WorkflowMode "intelligent"

# Use
python -m orchestrator --cursor-help A1.1
python -m orchestrator --intelligent A1.1
```

---

## 📊 Daily Workflow

### Morning
```powershell
# Check available tasks
python scripts/helpers/task_manager.py list

# Check project status
python scripts/helpers/task_manager.py status

# Start a task
.\scripts\quick_start_single_dev.ps1 -TaskId A1.1
```

### During Development
```powershell
# Get guidance
python -m orchestrator --cursor-help A1.1

# View patterns
python -m orchestrator --patterns

# Validate code
python -m orchestrator --validate A1.1 backend/app/file.py

# Commit frequently
git add .
git commit -m "feat(A1.1): Progress"
git push
```

### End of Day
```powershell
# Check progress
python scripts/helpers/check_progress.py

# Generate report
python scripts/helpers/generate_task_report.py

# Check PR status
python -m orchestrator --once
```

---

## 🔧 Configuration

Edit `.orchestrator/single_dev_config.json`:

```json
{
  "developer_name": "shashank",
  "max_parallel_tasks": 3,
  "workflow_mode": "sequential",
  "auto_assign": true,
  "auto_create_pr": true
}
```

---

## ❓ Troubleshooting

### Tasks not found
```powershell
python scripts/helpers/task_manager.py init
```

### Branch not created
```powershell
git checkout main
python scripts/helpers/task_manager.py start --task-id A1.1
```

### Orchestrator not working
```powershell
python --version  # Should be 3.11+
pip install -r requirements.txt
python -m orchestrator --once
```

---

## 📚 Full Documentation

See `docs/SINGLE_DEVELOPER_SETUP.md` for complete guide.

---

**Quick Setup**: `.\scripts\setup_single_dev.ps1`  
**Start Task**: `.\scripts\quick_start_single_dev.ps1 -TaskId A1.1`  
**Get Help**: `python -m orchestrator --cursor-help A1.1`
