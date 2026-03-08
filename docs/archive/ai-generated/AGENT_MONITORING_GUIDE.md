> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 📊 Agent Monitoring Guide

## How to Know When Agents Are Ready

This guide explains how to monitor agent status and know when tasks are completed.

---

## 🎯 Quick Commands

### Check Agent Status
```bash
python scripts/monitor_agents.py dashboard
```

### Watch Mode (Real-Time)
```bash
python scripts/monitor_agents.py watch
```

### Check for Ready Agents
```bash
python scripts/monitor_agents.py ready
```

### Quick Status
```bash
python scripts/monitor_agents.py status
```

---

## 📊 Monitoring Dashboard

### Full Dashboard
```bash
python scripts/monitor_agents.py dashboard
```

**Shows:**
- ✅ Ready agents (completed tasks)
- 🚧 Working agents (in progress)
- PR status for each task
- Branch status
- Time elapsed for each task

**Example Output:**
```
================================================================================
                        AGENT MONITORING DASHBOARD
================================================================================

✅ READY AGENTS (1):
  • shashank: A1.1 - Zerodha Broker Implementation
    PR: https://github.com/.../pull/1

🚧 WORKING AGENTS (7):
  🔵 agent1: A1.2 - Shoonya Broker Implementation
    Branch: feature/A1.2-shoonya-broker-implementation
    PR #2: OPEN - https://github.com/.../pull/2
    Working for: 0:45:23

  ⚪ agent2: A1.4 - Upstox Broker Implementation
    Branch: feature/A1.4-upstox-broker-implementation
    Status: No PR created yet
    Working for: 0:12:15

================================================================================
Summary: 1/9 completed | 7 in progress
================================================================================
```

---

## 🔄 Watch Mode (Continuous Monitoring)

### Start Watch Mode
```bash
python scripts/monitor_agents.py watch
```

**Features:**
- Updates every 30 seconds (configurable)
- Shows real-time status
- Highlights ready agents
- Shows PR status changes

**With Custom Interval:**
```bash
python scripts/monitor_agents.py watch --interval 60  # Check every 60 seconds
```

**Press Ctrl+C to stop**

---

## ✅ Ready Agent Detection

### Check for Ready Agents
```bash
python scripts/monitor_agents.py ready
```

**Shows:**
- Agents who completed tasks
- Task details
- PR links

**Example:**
```
🚀 1 AGENT(S) READY!

  ✅ shashank completed:
     Task: A1.1 - Zerodha Broker Implementation
     PR: https://github.com/.../pull/1
```

---

## 📈 Status Indicators

### Agent Status Icons

- ✅ **Ready** - Task completed, PR merged
- 🔵 **Working (PR Created)** - Task in progress, PR exists
- ⚪ **Working (No PR)** - Task in progress, no PR yet
- ⚠️ **Blocked** - Task waiting for dependencies

### PR Status Colors

- 🟢 **MERGED** - PR successfully merged
- 🔵 **OPEN** - PR open and ready for review
- 🟡 **DRAFT** - PR is draft
- 🔴 **CLOSED** - PR closed

---

## 🔔 Notification Methods

### 1. Dashboard Monitoring
```bash
# Show current status
python scripts/monitor_agents.py dashboard

# Watch continuously
python scripts/monitor_agents.py watch
```

### 2. GitHub Notifications
- Enable GitHub email notifications
- Watch repository for PR events
- Use GitHub Actions notifications

### 3. PR Webhooks
- Set up webhooks for PR events
- Integrate with Slack/Discord
- Email notifications on PR merge

### 4. Script Integration
```bash
# Check in cron job or scheduled task
python scripts/monitor_agents.py ready

# Or integrate into CI/CD
python scripts/monitor_agents.py status
```

---

## 📋 What Makes an Agent "Ready"

An agent is considered **READY** when:

1. ✅ Task status = `completed`
2. ✅ PR created (optional but recommended)
3. ✅ PR merged (if PR was created)
4. ✅ Task marked complete in task manager

---

## 🎯 Monitoring Workflow

### Daily Monitoring

**Morning Check:**
```bash
python scripts/monitor_agents.py dashboard
```

**Continuous Monitoring:**
```bash
python scripts/monitor_agents.py watch --interval 300  # Every 5 minutes
```

**End of Day:**
```bash
python scripts/monitor_agents.py ready
python scripts/check_progress.py
```

---

## 🔍 Detailed Status Checks

### Check Specific Agent
```bash
# View all tasks for an agent
python scripts/task_manager.py status | grep "agent1"
```

### Check PR Status
```bash
# List all PRs
gh pr list

# View specific PR
gh pr view <PR_NUMBER>

# Check PR checks
gh pr checks <PR_NUMBER>
```

### Check Branch Status
```bash
# List all feature branches
git branch | grep feature

# Check branch commits
git log feature/A1.2-shoonya-broker-implementation --oneline
```

---

## 📊 Progress Tracking

### Overall Progress
```bash
python scripts/check_progress.py
```

**Shows:**
- Total progress percentage
- Tasks by status
- Category breakdown
- Recently completed tasks
- Blocked tasks

### Task Details
```bash
python scripts/task_manager.py status
```

---

## 🚨 Alert Conditions

### When to Get Alerted

1. **Task Completed**
   - Agent finishes implementation
   - PR created
   - Ready for review

2. **PR Merged**
   - Auto-merge successful
   - Task automatically marked complete
   - Agent ready for next task

3. **PR Needs Attention**
   - PR has conflicts
   - Checks failing
   - Review requested

4. **Agent Blocked**
   - Waiting for dependencies
   - No work available
   - All tasks assigned

---

## 🔧 Integration Examples

### Cron Job (Linux/Mac)
```bash
# Check every 15 minutes
*/15 * * * * cd /path/to/project && python scripts/monitor_agents.py ready
```

### Scheduled Task (Windows)
```powershell
# PowerShell scheduled task
$action = New-ScheduledTaskAction -Execute "python" -Argument "scripts/monitor_agents.py ready" -WorkingDirectory "C:\path\to\project"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName "AgentMonitor" -Action $action -Trigger $trigger
```

### GitHub Actions
```yaml
# .github/workflows/agent-monitor.yml
name: Agent Monitor
on:
  schedule:
    - cron: '*/15 * * * *'  # Every 15 minutes
jobs:
  monitor:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Check agent status
        run: python scripts/monitor_agents.py ready
```

---

## 📱 Quick Reference

| Command | Purpose |
|---------|---------|
| `monitor_agents.py dashboard` | Full status dashboard |
| `monitor_agents.py watch` | Continuous monitoring |
| `monitor_agents.py ready` | Check for ready agents |
| `monitor_agents.py status` | Quick status summary |
| `check_progress.py` | Overall progress |
| `task_manager.py status` | Task details |
| `gh pr list` | List all PRs |

---

## ✅ Verification Checklist

- [ ] Dashboard shows all agents
- [ ] PR status is accurate
- [ ] Branch status is current
- [ ] Ready agents are highlighted
- [ ] Working agents show progress
- [ ] Notifications working (if configured)

---

**Monitor agents in real-time and know exactly when they're ready!** 📊🚀
