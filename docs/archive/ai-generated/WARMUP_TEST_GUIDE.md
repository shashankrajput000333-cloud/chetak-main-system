> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🔥 Warm-Up Test Guide - Multi-Agent Development

## 🎯 Purpose

Before delegating tasks to agents, run comprehensive warm-up tests to ensure all systems are working correctly.

---

## 🚀 Quick Test

### Run Full Warm-Up Suite
```bash
python scripts/warmup_test.py
```

This tests:
- ✅ Python environment
- ✅ Git repository and remote
- ✅ GitHub CLI and authentication
- ✅ Task management system
- ✅ Progress tracking
- ✅ Docker configuration
- ✅ Documentation
- ✅ GitHub integration
- ✅ All scripts and commands

### Quick Verification
```bash
python scripts/verify_system.py
```

Quick check of essential components.

---

## 📋 Test Categories

### 1. Environment Tests
- Python version (3.8+)
- Git repository initialized
- Git remote configured (GitHub)
- GitHub CLI installed
- GitHub authenticated

### 2. Task Management Tests
- Task manager script works
- Tasks file exists and valid
- Progress checker works
- Task commands functional

### 3. Infrastructure Tests
- Docker Compose configured
- Scripts directory complete
- Console logger available

### 4. Documentation Tests
- Key docs present
- Cursor rules configured

### 5. GitHub Integration Tests
- GitHub Actions workflow
- PR template

---

## ✅ Expected Results

### All Tests Should Pass

```
======================================================================
WARM-UP TEST SUITE - Multi-Agent Development
======================================================================

[Environment Tests]
✓ Python Environment: PASS
✓ Git Repository: PASS
✓ Git Remote: PASS
✓ GitHub CLI: PASS
✓ GitHub Authentication: PASS

[Task Management Tests]
✓ Task Manager Script: PASS
✓ Tasks File: PASS
✓ Progress Checker: PASS
✓ Task List Command: PASS
✓ Task Status Command: PASS

[Infrastructure Tests]
✓ Docker Compose: PASS
✓ Scripts Directory: PASS
✓ Console Logger: PASS

[Documentation Tests]
✓ Key Documentation: PASS
✓ Cursor Rules: PASS

[GitHub Integration Tests]
✓ GitHub Workflow: PASS
✓ PR Template: PASS

======================================================================
Test Summary
======================================================================
Total Tests: 18
Passed: 18
Failed: 0
Pass Rate: 100.0%

✅ All tests passed! System ready for multi-agent development.
```

---

## 🔧 Fixing Failed Tests

### If GitHub CLI Test Fails
```bash
# Install GitHub CLI
winget install --id GitHub.cli

# Authenticate
gh auth login
```

### If Tasks File Test Fails
```bash
# Initialize tasks
python scripts/task_manager.py init
```

### If Git Remote Test Fails
```bash
# Add remote
git remote add origin https://github.com/shashank-rajput/advance-trading-app-cursor.git
```

### If Script Tests Fail
```bash
# Check script permissions
# Ensure Python is in PATH
python --version
```

---

## 📊 Test Report

After running tests, a report is generated:

**Location**: `docs/warmup_test_report.json`

**Contains**:
- Test results
- Pass/fail status
- Timestamp
- Pass rate

---

## 🎯 Before Delegating Tasks

### Checklist

- [ ] Run warm-up test: `python scripts/warmup_test.py`
- [ ] All tests pass (100% pass rate)
- [ ] Review test report
- [ ] Verify GitHub repository accessible
- [ ] Confirm task manager works
- [ ] Test quick start script

### Then Proceed

```bash
# List available tasks
python scripts/task_manager.py list

# Start first task
.\scripts\quick_start.ps1 -TaskId A1.1 -Assignee shashank
```

---

## 🔄 Continuous Verification

Run warm-up tests:
- **Before delegating tasks** (required)
- **After major changes** (recommended)
- **Weekly** (maintenance)

---

## 📚 Related Documentation

- **[MULTI_AGENT_WORKFLOW.md](MULTI_AGENT_WORKFLOW.md)** - Complete workflow
- **[QUICK_START_MULTI_AGENT.md](../QUICK_START_MULTI_AGENT.md)** - Quick start guide
- **[AUTOMATION_GUIDE.md](AUTOMATION_GUIDE.md)** - Automation scripts

---

**Always run warm-up tests before delegating tasks!** 🔥
