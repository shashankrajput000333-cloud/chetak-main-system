> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Windows Setup Guide

## PowerShell Execution Policy Issue

If you encounter this error:
```
File cannot be loaded because running scripts is disabled on this system
```

## Solutions

### Option 1: Use Command Prompt (Easiest)

1. Open **Command Prompt** (cmd.exe) instead of PowerShell
2. Navigate to project directory
3. Run activation:
```cmd
cd advance-trading-app-cursor\backend
venv\Scripts\activate.bat
```

### Option 2: Bypass Policy for Current Session (PowerShell)

Run this command in PowerShell (no admin needed):
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
```

Then activate:
```powershell
venv\Scripts\activate
```

**Note**: This only affects the current PowerShell session.

### Option 3: Change Execution Policy Permanently (Requires Admin)

1. Open PowerShell as **Administrator**
2. Run:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```
3. Type `Y` to confirm
4. Now you can activate normally:
```powershell
venv\Scripts\activate
```

### Option 4: Use Python Directly (No Activation Needed)

You can run Python directly without activating:
```powershell
# Instead of: python script.py
# Use:
venv\Scripts\python.exe script.py

# Or add to PATH temporarily:
$env:Path = ".\venv\Scripts;$env:Path"
python script.py
```

## Recommended Approach

**For Development**: Use **Command Prompt** (cmd.exe) - it's simpler and doesn't have execution policy restrictions.

**For Production**: Use Option 3 to set execution policy permanently.

## Quick Start (Windows)

```cmd
REM Open Command Prompt (cmd.exe)

REM Navigate to backend
cd advance-trading-app-cursor\backend

REM Create virtual environment
python -m venv venv

REM Activate (works in cmd.exe)
venv\Scripts\activate.bat

REM Install dependencies
pip install -r requirements.txt

REM Run migrations
alembic upgrade head

REM Start server
uvicorn app.main:app --reload
```

## Docker Alternative (No Virtual Environment Needed)

If you prefer to avoid virtual environment issues entirely:

```powershell
# Start all services with Docker
docker-compose up -d

# Access API
# http://localhost:8000/docs
```

This avoids all Python virtual environment activation issues!

---

**Most users find Command Prompt (cmd.exe) easiest for Windows development.**
