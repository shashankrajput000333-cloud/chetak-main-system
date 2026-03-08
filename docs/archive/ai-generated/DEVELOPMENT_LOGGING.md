> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# Development Logging Guide

## 🎯 Purpose

Console logging provides visible progress indicators during development, making it easier to track what's happening in real-time.

---

## 📋 Usage

### Import Logging Utilities

```python
from app.core.console_logger import log, progress_bar, section
```

### Basic Logging

```python
# Info message
log("Processing order...", "INFO")

# Success message
log("Order placed successfully!", "SUCCESS")

# Warning message
log("Rate limit approaching", "WARNING")

# Error message
log("Failed to connect to broker", "ERROR")

# Step indicator
log("Starting broker connection", "STEP")

# Debug message
log("WebSocket message received", "DEBUG")
```

### Progress Bars

```python
# Simple progress bar
for i in range(100):
    process_item(i)
    progress_bar(i + 1, 100, prefix="Processing items")

# Custom width
progress_bar(75, 100, width=30, prefix="Loading")
```

### Section Headers

```python
section("Broker Connection")
# Outputs:
# ============================================================
#                    Broker Connection
# ============================================================
```

---

## 🎨 Color Coding

- **SUCCESS** (Green): Successful operations
- **WARNING** (Yellow): Warnings, non-critical issues
- **ERROR** (Red): Errors, failures
- **INFO** (Cyan): General information
- **STEP** (Magenta, Bold): Major steps/actions
- **DEBUG** (Blue): Debug information

---

## 📝 Examples

### Broker Connection

```python
from app.core.console_logger import log, section

section("Connecting to Fyers")

log("Initializing Fyers client", "INFO")
log("Generating TOTP", "STEP")
log("TOTP generated successfully", "SUCCESS")
log("Authenticating with PIN", "STEP")
log("Authentication successful", "SUCCESS")
log("Fetching access token", "INFO")
log("Connection established", "SUCCESS")
```

### Order Processing

```python
from app.core.console_logger import log, progress_bar

log("Processing 100 orders", "INFO")
for i, order in enumerate(orders):
    process_order(order)
    progress_bar(i + 1, len(orders), prefix="Orders")
log("All orders processed", "SUCCESS")
```

### Task Execution

```python
from app.core.console_logger import section, log

section("Task Execution")

tasks = ["Task 1", "Task 2", "Task 3"]
for task in tasks:
    log(f"Starting {task}", "STEP")
    try:
        execute_task(task)
        log(f"{task} completed", "SUCCESS")
    except Exception as e:
        log(f"{task} failed: {e}", "ERROR")
```

---

## 🔧 Integration

### In FastAPI Endpoints

```python
from fastapi import APIRouter
from app.core.console_logger import log

router = APIRouter()

@router.post("/orders")
async def create_order(order: OrderRequest):
    log(f"Received order request: {order.symbol}", "INFO")
    try:
        result = await broker.place_order(order)
        log(f"Order placed: {result.order_id}", "SUCCESS")
        return result
    except Exception as e:
        log(f"Order failed: {e}", "ERROR")
        raise
```

### In Celery Tasks

```python
from celery import Task
from app.core.console_logger import log, progress_bar

@celery_app.task
def process_market_data(data):
    log(f"Processing {len(data)} data points", "INFO")
    for i, item in enumerate(data):
        process_item(item)
        if i % 100 == 0:
            progress_bar(i, len(data), prefix="Market Data")
    log("Market data processing complete", "SUCCESS")
```

---

## ✅ Benefits

1. **Visibility**: See what's happening in real-time
2. **Debugging**: Easier to identify issues
3. **Progress Tracking**: Know how far along processes are
4. **Professional**: Clean, color-coded output
5. **Development**: Better developer experience

---

**Status**: ✅ **Ready to Use**

Import and use throughout the codebase for better development visibility!
