> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Multi-Agent Development Workflow

## 🎯 Overview

This project uses a multi-agent development approach where multiple developers can work on different tasks simultaneously. All work is tracked, synchronized via GitHub, and managed through automated task management.

---

## 🚀 Quick Start

### For Individual Developers

1. **Pick a Task**:
   ```bash
   python scripts/task_manager.py list
   python scripts/task_manager.py list --category backend
   ```

2. **Start Working**:
   ```bash
   # Quick start (assigns + creates branch)
   .\scripts\quick_start.ps1 -TaskId A1.1 -Assignee shashank
   
   # Or manually
   python scripts/task_manager.py assign --task-id A1.1 --assignee shashank
   python scripts/task_manager.py start --task-id A1.1
   ```

3. **Work on Task**:
   - Make your changes
   - Write tests
   - Commit frequently

4. **Create PR**:
   ```bash
   # Generate PR template
   python scripts/task_manager.py pr --task-id A1.1 > PR_A1.1.md
   
   # Create PR on GitHub
   gh pr create --title "feat(A1.1): Task Name" --body-file PR_A1.1.md
   ```

5. **Mark Complete**:
   ```bash
   python scripts/task_manager.py complete --task-id A1.1 --pr-url <PR_URL>
   ```

---

## 📋 Task Management Commands

### List Tasks
```bash
# All available tasks
python scripts/task_manager.py list

# By category
python scripts/task_manager.py list --category backend
python scripts/task_manager.py list --category frontend
python scripts/task_manager.py list --category testing
```

### Assign & Start
```bash
# Assign task
python scripts/task_manager.py assign --task-id A1.1 --assignee shashank

# Start task (creates branch)
python scripts/task_manager.py start --task-id A1.1

# Or use quick start
.\scripts\quick_start.ps1 -TaskId A1.1 -Assignee shashank
```

### Track Progress
```bash
# Overall status
python scripts/task_manager.py status

# Detailed progress
python scripts/check_progress.py

# Generate reports
python scripts/generate_task_report.py
```

### Complete Task
```bash
python scripts/task_manager.py complete --task-id A1.1 --pr-url <PR_URL>
```

---

## 🔄 Git Workflow

### Branch Naming
Branches follow the pattern: `feature/TASK-ID-description`

Example: `feature/A1.1-zerodha-broker-implementation`

### Commit Messages
Follow conventional commits:
```
feat(A1.1): Add Zerodha broker implementation
fix(B2.2): Fix chart rendering issue
docs(C1.1): Update API documentation
```

### Pull Request Process

1. **Create Branch** (automated by `start` command)
2. **Make Changes**
3. **Commit Frequently**:
   ```bash
   git add .
   git commit -m "feat(A1.1): Description"
   ```
4. **Push Branch**:
   ```bash
   git push origin feature/A1.1-zerodha-broker-implementation
   ```
5. **Create PR**:
   ```bash
   gh pr create --title "feat(A1.1): Task Name" --body-file PR_A1.1.md
   ```
6. **Mark Complete** after PR merge:
   ```bash
   python scripts/task_manager.py complete --task-id A1.1 --pr-url <PR_URL>
   ```

---

## 👥 Multi-Agent Coordination

### Task Assignment

**Option 1: Auto-Assignment**
```bash
# Edit scripts/auto_assign_tasks.py with developer names
python scripts/auto_assign_tasks.py
```

**Option 2: Manual Assignment**
```bash
python scripts/task_manager.py assign --task-id A1.1 --assignee developer1
python scripts/task_manager.py assign --task-id A1.2 --assignee developer2
```

### Avoiding Conflicts

1. **Check Dependencies**: Tasks with dependencies wait automatically
2. **Independent Tasks**: Each task is self-contained
3. **Clear Ownership**: Each task has one assignee
4. **Regular Sync**: Pull latest changes frequently

### Syncing with Team

```bash
# Pull latest changes
git pull origin main

# Check for conflicts
git status

# Update task status
python scripts/check_progress.py
```

---

## 📊 Progress Tracking

### Daily Standup

```bash
# Check progress
python scripts/check_progress.py

# Generate report
python scripts/generate_task_report.py

# View report
start docs/reports/progress_report.html  # Windows
```

### Weekly Reports

```bash
# Generate comprehensive report
python scripts/generate_task_report.py

# Share with team
# Report available at: docs/reports/progress_report.html
```

---

## 🔧 Cursor Integration

### Using Cursor Composer

1. **Open Task Context**:
   ```
   @docs/AGENT_TASK_ASSIGNMENT.md
   @scripts/task_manager.py
   Show me available backend tasks
   ```

2. **Start Task**:
   ```
   @scripts/quick_start.ps1
   Start task A1.1 for me
   ```

3. **Check Progress**:
   ```
   @scripts/check_progress.py
   Show project progress
   ```

### Using Cursor Chat

Reference task files:
```
@docs/PARALLEL_DEVELOPMENT_PLAN.md
@docs/AGENT_TASK_ASSIGNMENT.md
What tasks can I work on?
```

---

## 🎯 Best Practices

### For Developers

1. **One Task at a Time**: Focus on completing one task fully
2. **Small Commits**: Commit frequently with clear messages
3. **Test First**: Write tests before implementation
4. **Update Docs**: Keep documentation current
5. **Sync Regularly**: Pull latest changes daily

### For Project Managers

1. **Daily Check**: Run `check_progress.py` daily
2. **Weekly Reports**: Generate reports for stakeholders
3. **Task Assignment**: Use auto-assignment for efficiency
4. **Monitor Blocked**: Check for blocked tasks regularly

---

## 📚 Documentation

- **[PARALLEL_DEVELOPMENT_PLAN.md](PARALLEL_DEVELOPMENT_PLAN.md)** - Complete task breakdown
- **[AGENT_TASK_ASSIGNMENT.md](AGENT_TASK_ASSIGNMENT.md)** - Quick task reference
- **[CURSOR_MULTI_AGENT_GUIDE.md](CURSOR_MULTI_AGENT_GUIDE.md)** - Cursor-specific guide
- **[AUTOMATION_GUIDE.md](AUTOMATION_GUIDE.md)** - Automation scripts guide

---

## ✅ Success Metrics

- **Parallel Development**: 8-12 developers working simultaneously
- **Task Completion**: 60+ tasks organized and trackable
- **Time Savings**: 4-6 weeks vs 12+ weeks sequential
- **Visibility**: Real-time progress tracking

---

**Ready to start!** Pick a task and begin development. 🚀
