> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Single Developer Setup Guide

## Overview

This guide shows how to configure and use the agent workflow system as a **single developer**. You can still leverage parallel workflows, task management, and automation even when working alone.

---

## 🚀 Quick Setup (5 Minutes)

### Step 1: Verify Prerequisites

```powershell
# Check Python version (3.11+)
python --version

# Check Git
git --version

# Check if GitHub CLI is installed (optional but recommended)
gh --version
```

### Step 2: Initialize Project

```powershell
# Navigate to project root
cd advance-trading-app-cursor

# Ensure tasks.json exists
if (-not (Test-Path "docs/tasks.json")) {
    python scripts/helpers/task_manager.py init
}
```

### Step 3: Configure Single Developer Mode

Create a configuration file for single developer:

```powershell
# Create single developer config
@"
{
  "developer_name": "your-name",
  "agent_prefix": "dev",
  "max_parallel_tasks": 3,
  "auto_assign": true,
  "auto_create_pr": true,
  "auto_merge": false
}
"@ | Out-File -FilePath ".orchestrator/single_dev_config.json" -Encoding UTF8
```

---

## 📋 Configuration Options

### Basic Configuration

Create `.orchestrator/single_dev_config.json`:

```json
{
  "developer_name": "shashank",
  "agent_prefix": "dev",
  "max_parallel_tasks": 3,
  "workflow_mode": "sequential",
  "auto_assign": true,
  "auto_create_pr": true,
  "auto_merge": false,
  "monitor_interval": 60,
  "enable_intelligent_workflow": true,
  "enable_continuous_monitoring": false
}
```

### Configuration Parameters

| Parameter | Description | Default | Options |
|-----------|-------------|---------|---------|
| `developer_name` | Your name/identifier | `"dev"` | Any string |
| `agent_prefix` | Prefix for agent IDs | `"dev"` | `"dev"`, `"agent"`, etc. |
| `max_parallel_tasks` | Max tasks to work on simultaneously | `3` | `1-9` |
| `workflow_mode` | Workflow type | `"sequential"` | `"sequential"`, `"parallel"`, `"intelligent"` |
| `auto_assign` | Auto-assign tasks to yourself | `true` | `true`, `false` |
| `auto_create_pr` | Auto-create PRs | `true` | `true`, `false` |
| `auto_merge` | Auto-merge PRs | `false` | `true`, `false` |
| `monitor_interval` | Monitoring interval (seconds) | `60` | `30-300` |
| `enable_intelligent_workflow` | Use LangGraph workflows | `true` | `true`, `false` |
| `enable_continuous_monitoring` | Run continuous monitor | `false` | `true`, `false` |

---

## 🎯 Recommended Workflows for Single Developer

### Workflow 1: Sequential Task Management (Recommended)

**Best for**: Focused development, one task at a time

**Setup**:
```powershell
# Configure for sequential mode
$config = @{
    developer_name = "shashank"
    agent_prefix = "dev"
    max_parallel_tasks = 1
    workflow_mode = "sequential"
    auto_assign = true
} | ConvertTo-Json
$config | Out-File -FilePath ".orchestrator/single_dev_config.json" -Encoding UTF8
```

**Usage**:
```powershell
# List available tasks
python scripts/helpers/task_manager.py list

# Start a task
.\scripts\helpers\quick_start.ps1 -TaskId A1.1 -Assignee shashank

# Work on task, commit, push
git add .
git commit -m "feat(A1.1): Implement feature"
git push origin feature/A1.1-*

# Mark complete after PR merge
python scripts/helpers/task_manager.py complete --task-id A1.1 --pr-url <PR_URL>
```

---

### Workflow 2: Parallel Branch Development

**Best for**: Working on multiple independent features simultaneously

**Setup**:
```powershell
# Configure for parallel mode (3 tasks max)
$config = @{
    developer_name = "shashank"
    agent_prefix = "dev"
    max_parallel_tasks = 3
    workflow_mode = "parallel"
    auto_assign = true
} | ConvertTo-Json
$config | Out-File -FilePath ".orchestrator/single_dev_config.json" -Encoding UTF8
```

**Usage**:
```powershell
# Assign 3 tasks to yourself
python -m orchestrator --assign dev-1 A1.1
python -m orchestrator --assign dev-2 A1.2
python -m orchestrator --assign dev-3 A1.3

# Or use auto-assign
python -m orchestrator --auto-assign dev-1 dev-2 dev-3

# Switch between branches as needed
git checkout feature/A1.1-*
# Work on task 1
git commit -m "feat(A1.1): Progress"
git push

git checkout feature/A1.2-*
# Work on task 2
git commit -m "feat(A1.2): Progress"
git push
```

---

### Workflow 3: Intelligent Workflow (LangGraph)

**Best for**: Complex tasks requiring planning and validation

**Setup**:
```powershell
# Install LangGraph (optional)
pip install langgraph langchain langchain-openai

# Configure for intelligent mode
$config = @{
    developer_name = "shashank"
    agent_prefix = "dev"
    max_parallel_tasks = 1
    workflow_mode = "intelligent"
    enable_intelligent_workflow = true
} | ConvertTo-Json
$config | Out-File -FilePath ".orchestrator/single_dev_config.json" -Encoding UTF8
```

**Usage**:
```powershell
# Get intelligent guidance
python -m orchestrator --cursor-help A1.4

# Execute intelligent workflow
python -m orchestrator --intelligent A1.4

# Get implementation plan
python -m orchestrator --task-plan A1.4

# Get suggestions
python -m orchestrator --suggestions A1.4
```

---

### Workflow 4: Continuous Monitoring

**Best for**: Long-running development with auto-PR creation

**Setup**:
```powershell
# Configure for continuous monitoring
$config = @{
    developer_name = "shashank"
    agent_prefix = "dev"
    max_parallel_tasks = 3
    workflow_mode = "sequential"
    enable_continuous_monitoring = true
    monitor_interval = 60
    auto_create_pr = true
} | ConvertTo-Json
$config | Out-File -FilePath ".orchestrator/single_dev_config.json" -Encoding UTF8
```

**Usage**:
```powershell
# Start continuous monitoring (runs in background)
python -m orchestrator --interval 60

# In another terminal, work on tasks
.\scripts\helpers\quick_start.ps1 -TaskId A1.1 -Assignee shashank

# Orchestrator will:
# - Monitor your progress
# - Auto-create PRs when ready
# - Update task status
# - Clean up merged branches
```

---

## 🛠️ Setup Scripts

### Windows PowerShell Setup

Create `scripts/setup_single_dev.ps1`:

```powershell
# Single Developer Setup Script
param(
    [Parameter(Mandatory=$false)]
    [string]$DeveloperName = "shashank",
    
    [Parameter(Mandatory=$false)]
    [int]$MaxParallelTasks = 3,
    
    [Parameter(Mandatory=$false)]
    [ValidateSet("sequential", "parallel", "intelligent")]
    [string]$WorkflowMode = "sequential"
)

Write-Host "🚀 Setting up Single Developer Configuration" -ForegroundColor Green
Write-Host ""

# Create orchestrator directory
if (-not (Test-Path ".orchestrator")) {
    New-Item -ItemType Directory -Path ".orchestrator" | Out-Null
    Write-Host "✅ Created .orchestrator directory" -ForegroundColor Green
}

# Create configuration
$config = @{
    developer_name = $DeveloperName
    agent_prefix = "dev"
    max_parallel_tasks = $MaxParallelTasks
    workflow_mode = $WorkflowMode
    auto_assign = $true
    auto_create_pr = $true
    auto_merge = $false
    monitor_interval = 60
    enable_intelligent_workflow = $true
    enable_continuous_monitoring = $false
} | ConvertTo-Json -Depth 10

$config | Out-File -FilePath ".orchestrator/single_dev_config.json" -Encoding UTF8
Write-Host "✅ Created configuration file" -ForegroundColor Green

# Initialize tasks if needed
if (-not (Test-Path "docs/tasks.json")) {
    Write-Host "📋 Initializing tasks..." -ForegroundColor Yellow
    python scripts/helpers/task_manager.py init
}

Write-Host ""
Write-Host "✅ Setup Complete!" -ForegroundColor Green
Write-Host ""
Write-Host "📋 Configuration:" -ForegroundColor Cyan
Write-Host "  Developer: $DeveloperName"
Write-Host "  Max Parallel Tasks: $MaxParallelTasks"
Write-Host "  Workflow Mode: $WorkflowMode"
Write-Host ""
Write-Host "🎯 Next Steps:" -ForegroundColor Cyan
Write-Host "  1. List tasks: python scripts/helpers/task_manager.py list"
Write-Host "  2. Start task: .\scripts\helpers\quick_start.ps1 -TaskId A1.1 -Assignee $DeveloperName"
Write-Host "  3. Monitor: python -m orchestrator --once"
```

**Usage**:
```powershell
# Default setup
.\scripts\setup_single_dev.ps1

# Custom setup
.\scripts\setup_single_dev.ps1 -DeveloperName "shashank" -MaxParallelTasks 3 -WorkflowMode "sequential"
```

---

## 📝 Daily Workflow Examples

### Example 1: Starting Your Day

```powershell
# 1. Check available tasks
python scripts/helpers/task_manager.py list

# 2. Check project status
python scripts/helpers/task_manager.py status

# 3. Start a task
.\scripts\helpers\quick_start.ps1 -TaskId A1.1 -Assignee shashank

# 4. Get task guidance (if using intelligent workflow)
python -m orchestrator --cursor-help A1.1

# 5. Start working!
```

### Example 2: Working on Multiple Tasks

```powershell
# Assign 3 tasks to yourself
python -m orchestrator --assign dev-1 A1.1
python -m orchestrator --assign dev-2 A1.2
python -m orchestrator --assign dev-3 A1.3

# Work on task 1
git checkout feature/A1.1-*
# ... make changes ...
git commit -m "feat(A1.1): Implement feature X"
git push

# Switch to task 2
git checkout feature/A1.2-*
# ... make changes ...
git commit -m "feat(A1.2): Implement feature Y"
git push

# Continue switching as needed
```

### Example 3: Using Intelligent Workflow

```powershell
# 1. Get comprehensive guidance
python -m orchestrator --cursor-help A1.4

# 2. View patterns
python -m orchestrator --patterns

# 3. Get suggestions
python -m orchestrator --suggestions A1.4

# 4. Start task
.\scripts\helpers\quick_start.ps1 -TaskId A1.4 -Assignee shashank

# 5. Validate code before committing
python -m orchestrator --validate A1.4 backend/app/brokers/upstox.py

# 6. Commit and push
git add .
git commit -m "feat(A1.4): Implement Upstox broker"
git push
```

### Example 4: End of Day

```powershell
# 1. Check progress
python scripts/helpers/check_progress.py

# 2. Generate report
python scripts/helpers/generate_task_report.py

# 3. Check PR status
python -m orchestrator --once

# 4. Mark completed tasks
python scripts/helpers/task_manager.py complete --task-id A1.1 --pr-url <PR_URL>
```

---

## 🔧 Advanced Configuration

### Custom Agent Names

Instead of `dev-1`, `dev-2`, use descriptive names:

```powershell
# Assign with custom names
python -m orchestrator --assign dev-backend A1.1
python -m orchestrator --assign dev-frontend B2.2
python -m orchestrator --assign dev-testing C3.1
```

### Task Categories

Focus on specific categories:

```powershell
# List backend tasks only
python scripts/helpers/task_manager.py list --category backend

# List frontend tasks only
python scripts/helpers/task_manager.py list --category frontend

# Assign backend task
python -m orchestrator --assign dev-backend A1.1
```

### Auto-Execute Pending Tasks

```powershell
# Execute all pending tasks (assigns to yourself automatically)
python orchestrator/execute_pending_tasks.py
```

This will:
1. Find all pending tasks
2. Categorize them (backend/frontend/general)
3. Assign to `dev-backend-1`, `dev-frontend-1`, etc.
4. Create branches
5. Generate prompts

---

## 📊 Monitoring and Progress

### Check Status

```powershell
# Quick status
python scripts/helpers/task_manager.py status

# Detailed progress
python scripts/helpers/check_progress.py

# Agent activity (your activity)
python -m orchestrator --check-agents

# Generate HTML report
python scripts/helpers/generate_task_report.py
# View: docs/reports/progress_report.html
```

### Continuous Monitoring

```powershell
# Run in background (monitors every 60 seconds)
python -m orchestrator --interval 60

# Or run once
python -m orchestrator --once
```

---

## 🎯 Best Practices for Single Developer

### 1. **One Task at a Time** (Recommended)
- Focus on completing one task fully
- Better code quality
- Easier to track progress
- Less context switching

### 2. **Use Task Management**
- Always assign tasks to yourself
- Track progress with commits
- Mark complete after PR merge

### 3. **Leverage Intelligent Workflow**
- Use `--cursor-help` for guidance
- Reference patterns with `--patterns`
- Validate code before committing

### 4. **Regular Commits**
- Commit frequently with clear messages
- Use format: `feat(TASK-ID): Description`
- Push regularly to track progress

### 5. **Monitor Progress**
- Check status daily
- Generate reports weekly
- Clean up merged branches

### 6. **Use Branches Strategically**
- One branch per task
- Keep branches focused
- Merge promptly after completion

---

## 🚨 Troubleshooting

### Issue: Tasks not assigning

```powershell
# Check if tasks.json exists
Test-Path "docs/tasks.json"

# Initialize if missing
python scripts/helpers/task_manager.py init

# Check task status
python scripts/helpers/task_manager.py list
```

### Issue: Branches not creating

```powershell
# Check Git status
git status

# Ensure you're on main/master
git checkout main

# Try creating branch manually
git checkout -b feature/A1.1-test
```

### Issue: Orchestrator not running

```powershell
# Check Python version
python --version  # Should be 3.11+

# Install dependencies
pip install -r requirements.txt

# Test orchestrator
python -m orchestrator --once
```

### Issue: PRs not auto-creating

```powershell
# Check GitHub CLI
gh --version

# Authenticate
gh auth login

# Test PR creation
gh pr create --title "Test" --body "Test PR"
```

---

## 📚 Quick Reference

### Essential Commands

```powershell
# Setup
.\scripts\setup_single_dev.ps1

# List tasks
python scripts/helpers/task_manager.py list

# Start task
.\scripts\helpers\quick_start.ps1 -TaskId A1.1 -Assignee shashank

# Get guidance
python -m orchestrator --cursor-help A1.1

# Check status
python scripts/helpers/task_manager.py status

# Monitor
python -m orchestrator --once

# Complete task
python scripts/helpers/task_manager.py complete --task-id A1.1 --pr-url <URL>
```

### Workflow Selection

| Scenario | Workflow | Command |
|----------|----------|---------|
| Focused development | Sequential | `.\scripts\helpers\quick_start.ps1 -TaskId A1.1 -Assignee shashank` |
| Multiple features | Parallel | `python -m orchestrator --assign dev-1 A1.1; python -m orchestrator --assign dev-2 A1.2` |
| Complex task | Intelligent | `python -m orchestrator --cursor-help A1.4` |
| Long-running | Continuous | `python -m orchestrator --interval 60` |

---

## ✅ Setup Checklist

- [ ] Python 3.11+ installed
- [ ] Git configured
- [ ] GitHub CLI installed (optional)
- [ ] Project cloned
- [ ] Configuration file created (`.orchestrator/single_dev_config.json`)
- [ ] Tasks initialized (`docs/tasks.json` exists)
- [ ] Tested quick start script
- [ ] Tested orchestrator commands
- [ ] Understood workflow options

---

## 🎉 You're Ready!

You now have a fully configured single developer setup. Choose the workflow that fits your style:

1. **Sequential** - One task at a time (recommended for beginners)
2. **Parallel** - Multiple tasks simultaneously (for experienced developers)
3. **Intelligent** - AI-powered guidance (for complex tasks)
4. **Continuous** - Auto-monitoring (for long-running projects)

**Start coding!** 🚀

---

**Last Updated**: 2024-12-19
