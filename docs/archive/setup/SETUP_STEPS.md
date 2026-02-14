# Step-by-Step Setup Guide

## Current Directory Issue

If you see:
```
ERROR: Could not open requirements file: [Errno 2] No such file or directory: 'requirements.txt'
```

**You're in the wrong directory!** The `requirements.txt` file is in the `backend/` folder.

## Correct Steps

### Step 1: Navigate to Backend Directory

```powershell
# You're currently here:
# C:\Users\shash\Documents\Algo\...\advance-trading-app-cursor>

# Navigate to backend:
cd backend

# Now you should be here:
# C:\Users\shash\Documents\Algo\...\advance-trading-app-cursor\backend>
```

### Step 2: Create Virtual Environment

```powershell
python -m venv venv
```

### Step 3: Activate Virtual Environment

**Option A: Command Prompt (Recommended)**
```cmd
venv\Scripts\activate.bat
```

**Option B: PowerShell (if execution policy allows)**
```powershell
venv\Scripts\activate
```

**Option C: Bypass PowerShell Policy**
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
venv\Scripts\activate
```

### Step 4: Install Dependencies

```powershell
# Make sure you're in backend/ directory and venv is activated
# You should see (venv) in your prompt

pip install -r requirements.txt
```

### Step 5: Verify Installation

```powershell
# Check if packages installed
pip list

# Should see packages like: fastapi, uvicorn, sqlalchemy, etc.
```

## Quick Check: Are You in the Right Directory?

Run this to check:
```powershell
# Check current directory
pwd

# Should show: ...\advance-trading-app-cursor\backend

# Check if requirements.txt exists
Test-Path requirements.txt

# Should return: True
```

## Complete Setup Flow

```powershell
# 1. Navigate to backend
cd advance-trading-app-cursor\backend

# 2. Create venv
python -m venv venv

# 3. Activate (Command Prompt recommended)
# Open Command Prompt (cmd.exe) and run:
venv\Scripts\activate.bat

# 4. Install dependencies
pip install -r requirements.txt

# 5. Copy config
copy config\config.yaml.example config\config.yaml

# 6. Edit config (add your broker credentials)
notepad config\config.yaml

# 7. Start services (if using Docker)
cd ..
docker-compose up -d

# 8. Run migrations
cd backend
alembic upgrade head

# 9. Start server
uvicorn app.main:app --reload
```

## Alternative: Use Docker (Easier!)

Skip all the virtual environment setup:

```powershell
# From project root (advance-trading-app-cursor)
docker-compose up -d

# That's it! Everything runs in containers
# API: http://localhost:8000/docs
```

---

**Remember: Always `cd backend` before running `pip install -r requirements.txt`!**
