> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.

# 🧪 Testing Workflow - SDLC Integration

**Date**: 2024-12-19  
**Status**: ✅ **Active**

---

## 🔄 SDLC Workflow: Agile + TDD

We follow **Agile methodology** with **Test-Driven Development (TDD)** principles:

```
Planning → Design → Test (Red) → Code (Green) → Refactor → Integration → Deploy
```

---

## 🧪 Testing Strategy

### Test Pyramid

```
        ┌─────────────┐
        │   E2E Tests │  (5% - Critical paths)
        └─────────────┘
       ┌───────────────┐
       │ Integration   │  (20% - Component interactions)
       │    Tests      │
       └───────────────┘
      ┌─────────────────┐
      │   Unit Tests    │  (70% - Individual components)
      └─────────────────┘
     ┌───────────────────┐
     │ Component Tests   │  (5% - Business flows)
     └───────────────────┘
```

---

## 📋 Test Categories

### 1. Unit Tests (`tests/unit/`)
- **Purpose**: Test individual functions/classes
- **Speed**: Fast (< 1s each)
- **Isolation**: No external dependencies
- **Coverage**: Target >85%

**Run**: `pytest backend/tests/unit/ -v`

### 2. Integration Tests (`tests/integration/`)
- **Purpose**: Test component interactions
- **Includes**:
  - API endpoint tests
  - Database operations
  - Broker integrations
  - Business flow tests
  - UI-backend integration

**Run**: `pytest backend/tests/integration/ -v`

### 3. Component Tests (`tests/component/`)
- **Purpose**: Test complete business flows
- **Includes**:
  - Trading flows
  - Authentication flows
  - Strategy execution flows

**Run**: `pytest backend/tests/component/ -v`

---

## 🚀 Test Execution Workflow

### Pre-Development (TDD)
```bash
# 1. Write failing test (Red)
pytest backend/tests/unit/test_new_feature.py -v
# Expected: Test fails

# 2. Write minimal code (Green)
# Implement feature
pytest backend/tests/unit/test_new_feature.py -v
# Expected: Test passes

# 3. Refactor
# Improve code quality
pytest backend/tests/unit/test_new_feature.py -v
# Expected: Test still passes
```

### Pre-Commit
```bash
# Fast feedback
pytest backend/tests/unit/ -v --tb=short
```

### Pre-Push
```bash
# Comprehensive
pytest backend/tests/ -v --cov=app --cov-report=term
```

### CI/CD
```bash
# Full suite with coverage
pytest backend/tests/ -v --cov=app --cov-report=html
```

---

## 📊 Test Coverage

### Current Coverage
- ✅ Unit tests: ~60% (Target: >85%)
- ✅ Integration tests: Comprehensive
- ✅ Business flow tests: Complete
- ✅ UI-backend tests: Complete
- ⚠️ E2E tests: To be enhanced

### Coverage Goals
- **Unit Tests**: >85%
- **Integration Tests**: >80%
- **Overall**: >80%

---

## 🧪 Test Files Structure

```
backend/tests/
├── __init__.py
├── conftest.py              # Shared fixtures
├── unit/                    # Unit tests
│   ├── test_brokers.py
│   ├── test_order_manager.py
│   └── ...
├── integration/             # Integration tests
│   ├── test_business_flows.py
│   ├── test_ui_backend_integration.py
│   ├── test_comprehensive_flows.py
│   └── test_api_endpoints_comprehensive.py
└── component/               # Component tests
    ├── test_auth_flow.py
    └── test_trading_flow.py
```

---

## 🔧 Running Tests

### All Tests
```bash
pytest backend/tests/ -v
```

### Specific Category
```bash
# Unit tests
pytest backend/tests/unit/ -v

# Integration tests
pytest backend/tests/integration/ -v

# Component tests
pytest backend/tests/component/ -v
```

### With Coverage
```bash
pytest backend/tests/ -v --cov=app --cov-report=term --cov-report=html
```

### Specific Test File
```bash
pytest backend/tests/integration/test_business_flows.py -v
```

### Specific Test Function
```bash
pytest backend/tests/integration/test_business_flows.py::test_complete_trading_flow -v
```

### Using Test Runner Script
```bash
python backend/tests/run_all_tests.py --type integration --coverage
```

---

## 📝 Test Writing Guidelines

### TDD Cycle

1. **Red** - Write failing test
   ```python
   def test_new_feature():
       result = new_feature()
       assert result == expected
   ```

2. **Green** - Write minimal code
   ```python
   def new_feature():
       return expected  # Minimal implementation
   ```

3. **Refactor** - Improve code
   ```python
   def new_feature():
       # Improved implementation
       return expected
   ```

### Test Structure (AAA Pattern)

```python
def test_feature():
    # Arrange - Set up test data
    data = create_test_data()
    
    # Act - Execute code under test
    result = function_under_test(data)
    
    # Assert - Verify results
    assert result == expected
```

---

## ✅ Quality Gates

### Before PR
- ✅ All unit tests passing
- ✅ Integration tests passing
- ✅ Code coverage > 80%
- ✅ No linting errors
- ✅ Documentation updated

### Before Merge
- ✅ All tests passing
- ✅ Code review approved
- ✅ No breaking changes
- ✅ Migration scripts tested

---

## 🎯 Current Test Status

### ✅ Implemented
- ✅ Business flow tests
- ✅ UI-backend integration tests
- ✅ Historical data tests
- ✅ Order management tests
- ✅ Backtesting tests
- ✅ Comprehensive flow tests
- ✅ API endpoint tests

### 🚧 In Progress
- 🚧 E2E tests enhancement
- 🚧 Performance tests
- 🚧 Load tests

---

## 📚 Test Documentation

- `docs/SDLC_WORKFLOW.md` - SDLC methodology
- `docs/TESTING_WORKFLOW.md` - This file
- `docs/TESTING_AND_DATA_MANAGEMENT.md` - Testing & data management
- `docs/TESTING_COMPLETE.md` - Testing completion summary

---

**Status**: ✅ **Testing Workflow Active - Comprehensive Tests Running**
