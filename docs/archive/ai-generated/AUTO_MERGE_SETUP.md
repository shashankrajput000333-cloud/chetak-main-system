> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔄 Auto-Approve and Merge Setup Guide

## Overview

This guide explains the auto-approve and merge setup for Pull Requests in the multi-agent development workflow.

---

## 🎯 Features

### Auto-Approve
- ✅ Automatically approves PRs that meet requirements
- ✅ Only for feature branches (`feature/*`)
- ✅ Validates PR title format
- ✅ Checks PR description

### Auto-Merge
- ✅ Automatically merges approved PRs
- ✅ Waits for all status checks to pass
- ✅ Uses squash merge for clean history
- ✅ Deletes feature branch after merge

---

## 📋 Workflow Files

### 1. `pr-auto-merge.yml` (Primary)
**Location**: `.github/workflows/pr-auto-merge.yml`

**Triggers:**
- PR opened
- PR synchronized (new commits)
- PR reopened
- PR ready for review
- PR labeled with `auto-merge`

**Conditions:**
- PR is not a draft
- PR is from `feature/*` branch OR has `auto-merge` label
- PR title follows convention: `feat(TASK-ID): Description`

**Actions:**
1. Validates PR title format
2. Auto-approves if valid
3. Waits for status checks
4. Merges with squash
5. Deletes feature branch

---

## 🚀 Usage

### Automatic (Default)

**For feature branches:**
```bash
# Create PR from feature branch
git checkout feature/A1.2-shoonya-broker-implementation
git push origin feature/A1.2-shoonya-broker-implementation

# Create PR with proper title
gh pr create --title "feat(A1.2): Complete Shoonya broker implementation" --body "..."

# Auto-approve and merge will trigger automatically!
```

### Manual Trigger (with label)

**Add `auto-merge` label:**
```bash
gh pr edit <PR_NUMBER> --add-label "auto-merge"
```

---

## ✅ PR Requirements

### Title Format
Must follow convention:
```
feat(TASK-ID): Description
fix(TASK-ID): Description
docs(TASK-ID): Description
refactor(TASK-ID): Description
test(TASK-ID): Description
chore(TASK-ID): Description
```

**Examples:**
- ✅ `feat(A1.2): Complete Shoonya broker implementation`
- ✅ `fix(B2.2): Fix chart rendering issue`
- ✅ `docs(A1.1): Add Zerodha broker documentation`
- ❌ `Update shoonya.py` (missing prefix)
- ❌ `feat: Add feature` (missing task ID)

### Description
- Should not be empty
- Should describe changes made
- Can include task reference

---

## 🔧 Configuration

### Merge Method
Currently set to **squash merge** for clean history.

To change, edit `.github/workflows/pr-auto-merge.yml`:
```yaml
merge_method: 'squash'  # or 'merge' or 'rebase'
```

### Branch Protection
If you have branch protection rules, ensure:
- ✅ "Require pull request reviews" is enabled
- ✅ Auto-approve bot has write permissions
- ✅ Status checks are configured

---

## 🛡️ Safety Features

### Validation Checks
1. **Title Format**: Must follow convention
2. **Description**: Must not be empty
3. **Status Checks**: All must pass
4. **Mergeability**: No conflicts

### Failure Handling
- If validation fails → PR not approved/merged
- If checks fail → PR not merged
- If conflicts → PR not merged
- Error messages posted as PR comments

---

## 📊 Workflow Status

### Check Workflow Runs
```bash
gh workflow view pr-auto-merge.yml
gh run list --workflow=pr-auto-merge.yml
```

### View PR Status
```bash
gh pr view <PR_NUMBER>
gh pr checks <PR_NUMBER>
```

---

## 🎯 Multi-Agent Workflow Integration

### Complete Flow

1. **Assign Task**
   ```bash
   python scripts/task_manager.py assign --task-id A1.2 --assignee agent1
   ```

2. **Start Task** (creates branch)
   ```bash
   python scripts/task_manager.py start --task-id A1.2
   ```

3. **Work on Task**
   ```bash
   git checkout feature/A1.2-shoonya-broker-implementation
   # Make changes
   git commit -m "feat(A1.2): Implement Shoonya broker"
   git push
   ```

4. **Create PR** (auto-merge triggers)
   ```bash
   gh pr create --title "feat(A1.2): Complete Shoonya broker" --body "..."
   ```

5. **Auto-approve & Merge**
   - Workflow validates PR
   - Auto-approves if valid
   - Waits for checks
   - Merges automatically
   - Deletes branch

6. **Mark Complete**
   ```bash
   python scripts/task_manager.py complete --task-id A1.2 --pr-url <PR_URL>
   ```

---

## 🔍 Troubleshooting

### PR Not Auto-Approved

**Check:**
1. Is PR from `feature/*` branch?
2. Does title follow convention?
3. Is PR description provided?
4. Check workflow logs: `gh run view <RUN_ID>`

### PR Not Merged

**Check:**
1. Are all status checks passing?
2. Are there merge conflicts?
3. Is PR already merged?
4. Check workflow logs for errors

### Workflow Not Triggering

**Check:**
1. Is workflow file in `.github/workflows/`?
2. Is workflow enabled in repository settings?
3. Are GitHub Actions enabled?
4. Check Actions tab in GitHub

---

## 📝 Example PR

### Good PR (Auto-merged)
```markdown
Title: feat(A1.2): Complete Shoonya broker implementation

Description:
## Summary
Completed Shoonya broker implementation with production-ready features.

## Changes
- Implemented Shoonya broker class
- Added order management
- Added market data fetching
- Created unit tests

## Testing
- All tests passing
- Manual testing completed

## Related
- Task: A1.2
- Category: Backend
```

### Bad PR (Not Auto-merged)
```markdown
Title: Update shoonya.py

Description: (empty)
```

---

## 🎓 Best Practices

1. **Always use proper PR titles** following convention
2. **Provide detailed descriptions** for context
3. **Ensure tests pass** before creating PR
4. **Check workflow status** if auto-merge doesn't work
5. **Use labels** for manual trigger if needed

---

## 🔐 Permissions

The workflow requires:
- `contents: write` - To merge PRs
- `pull-requests: write` - To approve and comment
- `checks: read` - To check status

These are automatically granted via `GITHUB_TOKEN`.

---

## ✅ Verification

### Test Auto-Merge

1. Create a test PR:
   ```bash
   git checkout -b feature/test-auto-merge
   git commit --allow-empty -m "test: Auto-merge test"
   git push origin feature/test-auto-merge
   gh pr create --title "feat(TEST): Test auto-merge" --body "Testing auto-merge"
   ```

2. Watch workflow:
   ```bash
   gh run watch
   ```

3. Verify merge:
   ```bash
   gh pr list
   ```

---

**Auto-merge is now configured! 🚀**

All feature branch PRs with proper titles will be automatically approved and merged.
