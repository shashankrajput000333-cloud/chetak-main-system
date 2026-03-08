> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔍 How Agent Detection Works

## How the System Knows When Agents Are Ready

This document explains the mechanisms that detect when agents complete tasks and become ready.

---

## 🎯 Detection Mechanisms

### 1. **Task Status Tracking** (Primary)

**Location**: `docs/tasks.json`

**How it works:**
- Each task has a `status` field: `pending`, `assigned`, `in_progress`, `completed`
- When agent completes task → status changes to `completed`
- Monitoring script reads `tasks.json` to detect changes

**Detection:**
```python
# monitor_agents.py checks:
for task in tasks:
    if task.get("status") == "completed":
        # Agent is ready!
```

**When updated:**
- Agent runs: `python scripts/task_manager.py complete --task-id A1.2`
- Or manually updated in `tasks.json`
- Or via GitHub Actions workflow

---

### 2. **PR Creation Detection**

**How it works:**
- Uses GitHub CLI: `gh pr list`
- Checks if PR exists for task branch
- Branch name contains task ID (e.g., `feature/A1.2-...`)

**Detection:**
```python
# Checks GitHub for PRs
gh pr list --json number,title,headRefName

# Matches branch to task:
if task_id in pr["headRefName"]:
    # PR found for this task!
```

**When detected:**
- Agent creates PR: `gh pr create --title "feat(A1.2): ..."`
- Monitoring script polls GitHub API
- Updates every time dashboard runs

---

### 3. **PR Merge Detection**

**How it works:**
- Checks PR state: `OPEN`, `MERGED`, `CLOSED`
- When PR state = `MERGED` → task likely complete
- Auto-merge workflow merges PRs automatically

**Detection:**
```python
pr = gh pr view <PR_NUMBER> --json state
if pr["state"] == "MERGED":
    # PR merged, task complete!
```

**When detected:**
- Auto-merge workflow merges PR
- Or manual merge via GitHub UI
- Monitoring script detects state change

---

### 4. **Branch Activity Detection**

**How it works:**
- Checks Git branches: `git branch -r`
- Monitors branch existence and commits
- Detects when branch is deleted (after merge)

**Detection:**
```python
# Check if branch exists
git branch -r | grep "feature/A1.2"

# Check recent commits
git log feature/A1.2-... --oneline -5
```

**When detected:**
- Branch created when task starts
- Commits added as agent works
- Branch deleted after merge

---

### 5. **GitHub Events/Webhooks** (Future)

**How it works:**
- GitHub sends webhook on PR events
- Webhook triggers monitoring script
- Real-time detection (not polling)

**Setup:**
```yaml
# .github/workflows/pr-monitor.yml
on:
  pull_request:
    types: [opened, closed, merged]
  pull_request_target:
    types: [closed]
```

**When detected:**
- PR opened → Event triggered
- PR merged → Event triggered
- Immediate notification (no polling delay)

---

### 6. **File System Monitoring** (Advanced)

**How it works:**
- Watches `tasks.json` for changes
- Detects file modification time
- Re-reads file when changed

**Detection:**
```python
# Check file modification time
tasks_file.stat().st_mtime

# If changed, reload
if mtime > last_check:
    reload_tasks()
```

**When detected:**
- Any script updates `tasks.json`
- File modification triggers reload
- Immediate status update

---

## 🔄 Detection Flow

### Real-Time Detection (Watch Mode)

```
┌─────────────────────────────────────────┐
│  monitor_agents.py watch                │
│  (Runs every 30 seconds)                │
├─────────────────────────────────────────┤
│  1. Load tasks.json                     │
│  2. Check GitHub PRs                    │
│  3. Check Git branches                  │
│  4. Compare with previous state         │
│  5. Detect changes                      │
│  6. Notify if ready                     │
│  7. Update dashboard                    │
│  8. Wait 30 seconds → Repeat            │
└─────────────────────────────────────────┘
```

### On-Demand Detection (Dashboard)

```
┌─────────────────────────────────────────┐
│  monitor_agents.py dashboard             │
│  (Runs once)                            │
├─────────────────────────────────────────┤
│  1. Load current tasks.json             │
│  2. Query GitHub API for PRs           │
│  3. Query Git for branches              │
│  4. Calculate status                    │
│  5. Display dashboard                   │
└─────────────────────────────────────────┘
```

---

## 📊 What Gets Detected

### ✅ Agent Ready (Completed)

**Detected when:**
1. Task status = `completed` in `tasks.json`
2. PR exists and state = `MERGED`
3. Branch deleted (after merge)

**Example:**
```json
{
  "id": "A1.2",
  "status": "completed",
  "assignee": "agent1",
  "completed_at": "2026-01-18T16:20:00",
  "pr_url": "https://github.com/.../pull/2"
}
```

### 🚧 Agent Working

**Detected when:**
1. Task status = `in_progress`
2. Branch exists
3. Recent commits on branch
4. PR may or may not exist

**Example:**
```json
{
  "id": "A1.2",
  "status": "in_progress",
  "assignee": "agent1",
  "started_at": "2026-01-18T16:00:00",
  "branch": "feature/A1.2-..."
}
```

### ⚠️ Agent Blocked

**Detected when:**
1. Task status = `pending`
2. Dependencies not completed
3. No branch created

---

## 🔔 Notification Triggers

### When Agent Becomes Ready

**Triggered by:**
1. Task completion command
2. PR merge event
3. Status change in `tasks.json`

**Notification:**
```bash
python scripts/monitor_agents.py ready
# Output:
# 🚀 1 AGENT(S) READY!
#   ✅ agent1 completed: A1.2 - Shoonya Broker
```

### When PR Created

**Triggered by:**
1. GitHub PR creation
2. Polling detects new PR
3. Webhook event (if configured)

**Notification:**
```bash
# Dashboard shows:
# 🔵 agent1: A1.2 - Shoonya Broker
#   PR #2: OPEN - https://github.com/.../pull/2
```

---

## 🛠️ Implementation Details

### Polling Frequency

**Watch Mode:**
- Default: 30 seconds
- Configurable: `--interval 60`
- Trade-off: More frequent = more accurate, but more API calls

**Dashboard:**
- On-demand (runs when called)
- No polling overhead
- Fresh data each time

### API Rate Limits

**GitHub API:**
- 5,000 requests/hour (authenticated)
- Monitoring uses ~2 requests per check
- Safe for 30s intervals

**Git Commands:**
- No rate limits
- Local operations
- Fast execution

---

## 🔍 Detection Accuracy

### Immediate Detection
- ✅ Task completion command
- ✅ File system changes
- ✅ Webhook events (if configured)

### Near-Real-Time Detection
- ✅ Watch mode (30s polling)
- ✅ PR creation (within 30s)
- ✅ PR merge (within 30s)

### On-Demand Detection
- ✅ Dashboard command
- ✅ Status command
- ✅ Manual checks

---

## 📈 Monitoring Strategy

### Recommended Approach

**For Active Monitoring:**
```bash
# Watch mode - detects changes within 30s
python scripts/monitor_agents.py watch
```

**For Periodic Checks:**
```bash
# Dashboard - check when needed
python scripts/monitor_agents.py dashboard
```

**For Automation:**
```bash
# Cron job - check every 5 minutes
*/5 * * * * python scripts/monitor_agents.py ready
```

---

## 🎯 Summary

**The system knows agents are ready by:**

1. **Reading `tasks.json`** - Task status changes
2. **Querying GitHub API** - PR creation/merge
3. **Checking Git branches** - Branch activity
4. **Polling regularly** - Watch mode updates
5. **Event triggers** - Webhooks (future)

**Detection happens:**
- ✅ Immediately when task marked complete
- ✅ Within 30s in watch mode
- ✅ On-demand with dashboard command

**You'll know when:**
- ✅ Run `monitor_agents.py dashboard`
- ✅ Run `monitor_agents.py watch`
- ✅ Run `monitor_agents.py ready`
- ✅ Check GitHub PRs directly
- ✅ Check `tasks.json` file

---

**The monitoring system continuously tracks all these sources to detect agent readiness!** 🔍📊
