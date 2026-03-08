> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🕐 Strategy Scheduler Setup

**Date**: 2024-12-19  
**Status**: ✅ **Implemented**

---

## ✅ What Was Added

### 1. Strategy Scheduler ✅

**File**: `backend/app/tasks/strategy_scheduler.py`

**Features**:
- ✅ Periodically executes all active strategies
- ✅ Checks execution interval (5min, 1day, etc.)
- ✅ Only executes if enough time has passed since last execution
- ✅ Schedules tasks asynchronously via Celery
- ✅ Proper error handling and logging

### 2. Celery Beat Schedule ✅

**File**: `backend/app/core/celery_beat_schedule.py`

**Features**:
- ✅ Configures periodic task execution
- ✅ Strategy execution every minute
- ✅ Health checks every 5 minutes
- ✅ Daily cleanup at midnight

### 3. Updated Celery App ✅

**File**: `backend/app/core/celery_app.py`

**Changes**:
- ✅ Added beat schedule configuration
- ✅ Set timezone to UTC
- ✅ Configured periodic tasks

---

## 🔧 How It Works

### Strategy Execution Flow

```
1. Celery Beat runs every minute
   ↓
2. schedule_strategy_executions task triggered
   ↓
3. Query all active strategies from database
   ↓
4. For each active strategy:
   ├─> Check if should execute (based on interval)
   ├─> If yes, trigger execute_strategy_task
   └─> Log scheduling
   ↓
5. execute_strategy_task runs asynchronously
   ├─> Load strategy
   ├─> Create engine with broker
   ├─> Fetch market data
   ├─> Execute strategy
   ├─> Generate signals
   ├─> Execute signals (place orders)
   └─> Update last_executed_at
```

### Execution Interval Logic

- **5min**: Executes if last execution was ≥ 5 minutes ago
- **1day**: Executes if last execution was ≥ 1 day ago
- **Default**: Executes every minute if never executed

---

## 🚀 Usage

### Start Celery Worker

```bash
# Start Celery worker
celery -A app.core.celery_app worker --loglevel=info

# Start Celery beat (for periodic tasks)
celery -A app.core.celery_app beat --loglevel=info
```

### Or Use Docker Compose

```yaml
celery_worker:
  command: celery -A app.core.celery_app worker --loglevel=info

celery_beat:
  command: celery -A app.core.celery_app beat --loglevel=info
```

---

## 📋 Configuration

### Beat Schedule

**File**: `backend/app/core/celery_beat_schedule.py`

```python
beat_schedule = {
    'execute-active-strategies': {
        'task': 'schedule_strategy_executions',
        'schedule': 60.0,  # Every 60 seconds
    },
    # ... other tasks
}
```

### Strategy Execution Interval

Set when creating strategy:
```python
{
    "interval": "5min",  # Execute every 5 minutes
    # or
    "interval": "1day",  # Execute daily
}
```

---

## 🧪 Testing

### Test Strategy Execution

1. **Create Strategy**:
```bash
POST /api/v1/strategies
{
    "name": "Test Strategy",
    "instrument": "NSE:SBIN-EQ",
    "interval": "5min",
    "is_paper_trading": true,
    "is_active": true
}
```

2. **Start Celery Beat**:
```bash
celery -A app.core.celery_app beat
```

3. **Watch Logs**:
- Should see strategy scheduled every minute
- Should see execution triggered when interval elapsed
- Should see orders placed in paper trading

### Manual Execution

```python
from app.tasks.strategy_scheduler import schedule_strategy_executions
result = schedule_strategy_executions()
print(result)
```

---

## 📊 Monitoring

### Check Active Strategies

```python
from app.core.database import AsyncSessionLocal
from app.models.strategy import Strategy
from sqlalchemy import select

async with AsyncSessionLocal() as db:
    result = await db.execute(
        select(Strategy).where(Strategy.is_active == True)
    )
    active_strategies = result.scalars().all()
    print(f"Active strategies: {len(active_strategies)}")
```

### Check Execution Times

```python
for strategy in active_strategies:
    print(f"{strategy.name}: Last executed at {strategy.last_executed_at}")
```

---

## 🔍 Troubleshooting

### Issue: Strategies Not Executing

**Check**:
1. ✅ Celery beat is running
2. ✅ Celery worker is running
3. ✅ Strategies are marked as `is_active=True`
4. ✅ Database connection works
5. ✅ Broker connection works

### Issue: Too Frequent Execution

**Solution**:
- Check strategy interval setting
- Verify `_should_execute_strategy()` logic
- Check `last_executed_at` is being updated

### Issue: Tasks Not Picked Up

**Solution**:
- Check Celery worker is running
- Check broker URL is correct
- Check task names match

---

## ✅ Summary

**Strategy Scheduler**: ✅ **Complete**
- ✅ Periodic execution configured
- ✅ Interval-based execution
- ✅ Proper scheduling
- ✅ Error handling

**Next Steps**:
1. ⚠️ Test with real strategies
2. ⚠️ Monitor execution
3. ⚠️ Add metrics/alerting
4. ⚠️ Optimize performance

---

## 📚 Files Created/Modified

### Created ✅
1. `backend/app/tasks/strategy_scheduler.py` - Scheduler implementation
2. `backend/app/core/celery_beat_schedule.py` - Beat schedule config
3. `docs/STRATEGY_SCHEDULER_SETUP.md` - This file

### Modified ✅
1. `backend/app/core/celery_app.py` - Added beat schedule
2. `backend/app/tasks/strategy_tasks.py` - Update execution time
3. `backend/app/tasks/__init__.py` - Export scheduler tasks

---

**Strategy scheduling is now automated!** 🚀
