> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Automation Guide - Multi-Agent Development

## 🚀 Quick Start

### One-Command Task Setup

**Windows PowerShell:**
```powershell
.\scripts\quick_start.ps1 -TaskId A1.1 -Assignee shashank
```

**Linux/Mac:**
```bash
./scripts/quick_start.sh A1.1 shashank
```

This automatically:
1. ✅ Assigns the task to you
2. ✅ Creates a Git branch
3. ✅ Switches to the branch
4. ✅ Shows task details and next steps

---

## 📋 Available Automation Scripts

### 1. Task Manager (`task_manager.py`)

**Main automation script** for task management.

```bash
# Initialize tasks (first time only)
python scripts/task_manager.py init

# List available tasks
python scripts/task_manager.py list
python scripts/task_manager.py list --category backend

# Assign task
python scripts/task_manager.py assign --task-id A1.1 --assignee shashank

# Start task (creates branch)
python scripts/task_manager.py start --task-id A1.1

# Complete task
python scripts/task_manager.py complete --task-id A1.1 --pr-url https://github.com/.../pull/123

# Show status
python scripts/task_manager.py status

# Generate PR template
python scripts/task_manager.py pr --task-id A1.1
```

---

### 2. Progress Checker (`check_progress.py`)

**Visual progress dashboard** with detailed metrics.

```bash
python scripts/check_progress.py
```

**Output includes:**
- 📊 Overall progress bar
- ✅ Completed tasks count
- 🚧 In-progress tasks
- 📋 Assigned tasks
- ⚪ Pending tasks
- 📈 Category breakdown
- ⚠️ Blocked tasks (dependencies)

---

### 3. Auto Task Assigner (`auto_assign_tasks.py`)

**Automatically distributes tasks** to developers.

```bash
# Edit script to add your developers
# Then run:
python scripts/auto_assign_tasks.py
```

**Edit developers list:**
```python
developers = [
    "developer1",
    "developer2",
    "developer3",
    "developer4"
]
```

---

### 4. Report Generator (`generate_task_report.py`)

**Generates HTML and JSON reports** for stakeholders.

```bash
python scripts/generate_task_report.py
```

**Output:**
- `docs/reports/progress_report.html` - Visual HTML dashboard
- `docs/reports/progress_report.json` - Machine-readable data

---

## 🎯 Common Workflows

### Workflow 1: Start New Task

```bash
# Option 1: Quick start (recommended)
.\scripts\quick_start.ps1 -TaskId A1.1 -Assignee shashank

# Option 2: Manual steps
python scripts/task_manager.py assign --task-id A1.1 --assignee shashank
python scripts/task_manager.py start --task-id A1.1
```

### Workflow 2: Check Progress

```bash
# Quick status
python scripts/task_manager.py status

# Detailed progress
python scripts/check_progress.py
```

### Workflow 3: Complete Task

```bash
# 1. Generate PR template
python scripts/task_manager.py pr --task-id A1.1 > PR_A1.1.md

# 2. Create PR on GitHub

# 3. Mark complete
python scripts/task_manager.py complete --task-id A1.1 --pr-url <PR_URL>
```

### Workflow 4: Daily Standup

```bash
# Check progress
python scripts/check_progress.py

# Generate report
python scripts/generate_task_report.py

# Open report
start docs/reports/progress_report.html  # Windows
open docs/reports/progress_report.html   # Mac
```

---

## 📊 Using Makefile (Linux/Mac)

```bash
# Initialize
make init-tasks

# List tasks
make list-tasks

# Setup task
make setup TASK=A1.1 DEV=shashank

# Check progress
make progress

# Generate reports
make report
```

---

## 🔧 Integration with Cursor

### In Cursor, use these prompts:

**Start a task:**
```
@scripts/task_manager.py
@docs/AGENT_TASK_ASSIGNMENT.md
Assign task A1.1 to me and create branch
```

**Check what to work on:**
```
@scripts/check_progress.py
Show me available tasks I can work on
```

**Generate PR:**
```
@scripts/task_manager.py
Generate PR template for task A1.1
```

---

## 📈 Automated Daily Reports

Create a scheduled task (cron/Windows Task Scheduler):

**Windows Task Scheduler:**
```powershell
# Run daily at 9 AM
python scripts/generate_task_report.py
```

**Linux Cron:**
```bash
# Add to crontab
0 9 * * * cd /path/to/project && python scripts/generate_task_report.py
```

---

## 🎯 Example: Complete Workflow

```bash
# 1. Initialize (first time)
python scripts/task_manager.py init

# 2. Quick start your task
.\scripts\quick_start.ps1 -TaskId A1.1 -Assignee shashank

# 3. Work on task...
# ... make changes ...

# 4. Check progress
python scripts/check_progress.py

# 5. Generate PR template
python scripts/task_manager.py pr --task-id A1.1 > PR_A1.1.md

# 6. Create PR on GitHub

# 7. Mark complete
python scripts/task_manager.py complete --task-id A1.1 --pr-url https://github.com/.../pull/123

# 8. Generate report for stakeholders
python scripts/generate_task_report.py
```

---

## 💡 Tips

1. **Run `check_progress.py` daily** to stay updated
2. **Use quick_start script** for faster task setup
3. **Generate PR templates** before creating PRs
4. **Auto-assign at sprint start** for even distribution
5. **Generate reports** for stakeholder updates

---

## 🔄 Continuous Automation

### GitHub Actions Integration

Create `.github/workflows/progress.yml`:

```yaml
name: Daily Progress Report
on:
  schedule:
    - cron: '0 9 * * *'  # Daily at 9 AM
  workflow_dispatch:

jobs:
  report:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      - run: python scripts/generate_task_report.py
      - uses: actions/upload-artifact@v3
        with:
          name: progress-report
          path: docs/reports/
```

---

**Last Updated**: 2024-12-19
