---
name: parallel-work
description: Coordinates parallel work across multiple agents or sessions. Helps divide work, avoid conflicts, track progress, and merge results. Use when planning multi-agent tasks, coordinating parallel development, or managing concurrent work streams.
---

# Parallel Work Coordination Skill

Enable efficient parallel work across multiple agents or sessions.

## When to Use

- Planning work that can be parallelized
- Coordinating multiple agents on a project
- Avoiding file conflicts during concurrent development
- Merging work from parallel streams

## Work Division Strategy

### Pod-Based Parallelism

Safest approach - each agent owns a pod:

| Agent | Pod | Scope | Key Files |
|-------|-----|-------|-----------|
| Agent A | Backend (5) | OMS, API | `services/backend/` |
| Agent B | Strategy (6) | Strategies, signals | `services/strategy-engine/` |
| Agent C | Frontend (9) | UI components | `services/frontend/` |
| Agent D | Simulation (8) | Backtest, paper | `services/simulation/` |

**Conflict-free zones** - agents can work simultaneously.

### Layer-Based Parallelism

When working on same feature across layers:

```
Feature: Add Bracket Orders

Agent A (Logic):
  - services/backend/src/oms/bracket_order.py
  - packages/chetak-strategies/src/.../bracket_types.py

Agent B (Adapter):
  - services/backend/src/repositories/bracket_repo.py
  - services/backend/src/oms/execution/bracket_executor.py

Agent C (Command):
  - services/backend/src/api/v1/endpoints/bracket_orders.py
  - services/frontend/src/pages/orders/BracketOrderForm.tsx

Agent D (Tests):
  - tests/unit/test_bracket_order.py
  - tests/integration/test_bracket_repo.py
```

### Feature-Based Parallelism

Different features, same codebase:

```
Feature 1: Monte Carlo Simulation (Agent A)
  - services/simulation/src/backtesting/monte_carlo.py
  - services/backend/src/api/v1/endpoints/monte_carlo.py

Feature 2: Options Greeks (Agent B)
  - services/backend/src/options/greeks.py
  - services/frontend/src/pages/options/GreeksPanel.tsx

Feature 3: Risk Dashboard (Agent C)
  - services/backend/src/risk/dashboard_metrics.py
  - services/frontend/src/pages/risk/RiskDashboard.tsx
```

## Conflict Detection

### High-Conflict Files (NEVER parallelize)

```
# Single-owner only
services/backend/src/main.py
services/backend/src/api/v1/router.py
services/frontend/src/App.tsx
services/frontend/src/routes.tsx
packages/chetak-strategies/src/chetak_strategies/__init__.py
infrastructure/docker/docker-compose.yml
```

### Medium-Conflict Files (Coordinate)

```
# Coordinate additions
services/backend/src/core/config.py     # Adding new settings
services/backend/src/models/*.py        # Adding new models
services/frontend/src/stores/*.ts       # Adding new stores
```

### Low-Conflict Files (Safe)

```
# Each agent can add new files
services/backend/src/api/v1/endpoints/{new_endpoint}.py
services/backend/src/repositories/{new_repo}.py
services/frontend/src/pages/{feature}/*.tsx
tests/unit/test_{module}.py
```

## Coordination Protocol

### Before Starting

1. **Claim Files**
   ```markdown
   ## Agent A Claims
   - services/backend/src/oms/bracket_order.py (CREATE)
   - services/backend/src/api/v1/endpoints/advanced_orders.py (MODIFY lines 50-80)
   ```

2. **Check Dependencies**
   - Does my work depend on another agent's output?
   - Will another agent need my types/interfaces?

3. **Define Interface Contract**
   ```python
   # If Agent B needs Agent A's types:
   # Agent A publishes interface FIRST
   class BracketOrder(BaseModel):
       entry_price: Decimal
       stop_loss: Decimal
       target: Decimal
   ```

### During Work

1. **Atomic Commits**
   - Commit working units frequently
   - Push to feature branch before handoff

2. **Signal Completion**
   ```markdown
   ## Agent A Complete
   - [x] BracketOrder model defined
   - [x] bracket_order.py logic implemented
   - [x] Unit tests passing
   - Ready for Agent B (adapter) and Agent C (command)
   ```

3. **Document Blockers**
   ```markdown
   ## Agent B Blocked
   - Waiting for: Agent A to define BracketOrder interface
   - ETA: Need interface by end of session
   - Workaround: Using placeholder type
   ```

### After Work

1. **Merge Strategy**
   ```bash
   # Each agent creates feature branch
   git checkout -b feat/bracket-order-logic      # Agent A
   git checkout -b feat/bracket-order-adapter    # Agent B
   git checkout -b feat/bracket-order-api        # Agent C

   # Merge in order: Logic -> Adapter -> Command
   git checkout main
   git merge feat/bracket-order-logic
   git merge feat/bracket-order-adapter
   git merge feat/bracket-order-api
   ```

2. **Integration Testing**
   - After merge, run full test suite
   - Verify cross-layer integration

## Task Handoff Format

```markdown
## Handoff: {feature_name}

### From: Agent {X}
### To: Agent {Y}

### Completed Work
- {file_path}: {what was done}
- {file_path}: {what was done}

### Interfaces Provided
```python
{code_snippet}
```

### Next Steps for Receiving Agent
1. {step}
2. {step}

### Dependencies
- Requires: {nothing | list of requirements}
- Provides: {list of outputs}

### Tests to Run
```bash
pytest tests/unit/test_{module}.py -v
```

### Known Issues
- {issue_description}
```

## Parallel Work Patterns

### Pipeline Pattern
```
Agent A (Data) -> Agent B (Logic) -> Agent C (API) -> Agent D (UI)

Each agent starts as soon as interfaces are defined:
- A defines data models -> B can start
- B defines service interface -> C can start
- C defines API contract -> D can start
```

### Fan-Out Pattern
```
                 -> Agent B (Feature 1)
Agent A (Setup) -+-> Agent C (Feature 2)
                 -> Agent D (Feature 3)

Agent A: Create shared infrastructure
Agents B,C,D: Work on independent features simultaneously
```

### Fan-In Pattern
```
Agent A (Backend API) -+
Agent B (Frontend UI) -+-> Agent C (Integration)
Agent C (Tests)       -+

Agents A,B,C work in parallel
Agent D integrates and tests combined work
```

## Batching Strategy

For efficient parallel execution:

1. **Group by Pod**: Maximize isolation
2. **Group by Layer**: Minimize interface changes
3. **Sequence Critical Path**:
   - Models first (Logic)
   - Then adapters
   - Then endpoints
   - Then UI

## Output: Work Division Plan

```markdown
# Parallel Work Plan: {feature_name}

## Work Streams

### Stream 1: {name}
- **Owner**: Agent A
- **Scope**: {description}
- **Files**: {file_list}
- **Dependencies**: None
- **Provides**: {interfaces}

### Stream 2: {name}
- **Owner**: Agent B
- **Scope**: {description}
- **Files**: {file_list}
- **Dependencies**: Stream 1 interfaces
- **Provides**: {interfaces}

## Conflict Zones
- {file}: Owner = {agent}, Others must wait

## Merge Order
1. Stream 1 (no deps)
2. Stream 2 (needs Stream 1)
3. Integration tests

## Timeline
- All streams start: {now}
- Stream 1 complete: {checkpoint}
- Stream 2 unblocked: {checkpoint}
- Full integration: {end}
```
