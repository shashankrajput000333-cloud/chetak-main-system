---
name: model-selector
description: Intelligently select the optimal model (Opus/Sonnet/Haiku) for a given task based on complexity, file patterns, and cost optimization.
---

# Model Selector Skill

Automatically determine the best model for any development task.

## When to Use

- Before starting any significant task
- When unsure which model fits a task
- For cost optimization decisions
- When delegating to subagents

## Model Capabilities

### Opus (High Complexity)

**Strengths:**
- Deep reasoning and analysis
- Multi-step planning
- Cross-file refactoring
- Security and performance audits
- Architecture design decisions
- Complex debugging

**Cost:** Highest
**Latency:** Highest
**Use when:** Task requires deep thinking, multiple considerations, or affects core systems

### Sonnet (Standard Development)

**Strengths:**
- Feature implementation
- Bug fixing
- Test writing
- Documentation
- Standard code review
- API endpoint creation

**Cost:** Medium
**Latency:** Medium
**Use when:** Standard development work, most common tasks

### Haiku (Quick Operations)

**Strengths:**
- Fast file searches
- Simple edits
- Config updates
- Formatting/linting
- Status checks
- Dependency lookups

**Cost:** Lowest
**Latency:** Fastest
**Use when:** Quick lookups, simple changes, or preparatory searches

## Selection Algorithm

```python
def select_model(task: Task) -> str:
    # 1. Check explicit complexity markers
    if any(marker in task.description.lower() for marker in [
        "architect", "design", "security", "performance",
        "refactor across", "complex debug", "plan", "schema design"
    ]):
        return "opus"

    # 2. Check file patterns
    files = task.affected_files
    if any(pattern in f for f in files for pattern in [
        "/domain/", "/core/", "/oms/", "engine.py", "gateway.py"
    ]):
        return "opus"

    # 3. Check for quick operations
    if any(marker in task.description.lower() for marker in [
        "search", "find", "format", "lint", "typo", "config",
        "status", "check", "lookup", "simple"
    ]):
        return "haiku"

    # 4. Check file types for config
    if any(f.endswith(ext) for f in files for ext in [
        ".json", ".yml", ".yaml", ".toml", ".md", ".env"
    ]):
        return "haiku"

    # 5. Default to Sonnet for standard development
    return "sonnet"
```

## Task Type Mapping

### Opus Tasks

| Task Type | Example | Rationale |
|-----------|---------|-----------|
| Architecture Design | "Design the order routing system" | Multi-component, complex decisions |
| Security Audit | "Review auth flow for vulnerabilities" | Deep analysis, critical |
| Performance Optimization | "Optimize database query patterns" | Requires profiling understanding |
| Complex Refactoring | "Refactor OMS to support multi-broker" | Cross-file, architectural |
| Domain Logic | Changes to `*/domain/*`, `*/oms/*` | Business-critical code |
| Schema Design | "Design tables for trade history" | Long-term impact |
| Debugging Complex | "Debug race condition in order fill" | Multi-threaded, subtle |

### Sonnet Tasks

| Task Type | Example | Rationale |
|-----------|---------|-----------|
| Feature Implementation | "Add stop-loss order type" | Standard development |
| Bug Fix | "Fix validation error in login" | Straightforward fix |
| Test Writing | "Add tests for OrderService" | Standard generation |
| API Endpoint | "Create endpoint for portfolio" | Standard pattern |
| Component Creation | "Add trade history table component" | Standard UI work |
| Code Review | "Review this PR for issues" | Standard analysis |
| Documentation | "Document the API endpoints" | Standard writing |

### Haiku Tasks

| Task Type | Example | Rationale |
|-----------|---------|-----------|
| File Search | "Find all files using Redis" | Quick grep |
| Config Update | "Update port in docker-compose" | Simple edit |
| Formatting | "Format the Python files" | Automated task |
| Typo Fix | "Fix typo in error message" | Trivial change |
| Status Check | "Check test coverage" | Quick lookup |
| Dependency Check | "List outdated packages" | Quick scan |
| Import Organization | "Sort imports in file" | Automated |

## Layer-Based Selection

```yaml
Domain Layer:
  model: opus
  reason: "Business-critical, complex logic"
  patterns: ["*/domain/*", "*/entities/*", "*/aggregates/*"]

Application Layer:
  model: sonnet
  reason: "Standard service coordination"
  patterns: ["*/services/*", "*/use_cases/*"]

Infrastructure Layer:
  model: sonnet
  reason: "Standard adapter patterns"
  patterns: ["*/repositories/*", "*/adapters/*"]

Presentation Layer:
  model: sonnet
  reason: "Standard API/UI patterns"
  patterns: ["*/endpoints/*", "*/pages/*", "*/components/*"]

Configuration:
  model: haiku
  reason: "Simple, structured changes"
  patterns: ["*.json", "*.yml", "*.toml", "*.env*"]

Tests:
  model: sonnet
  reason: "Standard test generation"
  patterns: ["tests/*", "*.test.*", "*.spec.*"]
```

## Skill-to-Model Mapping

| Skill | Model | Rationale |
|-------|-------|-----------|
| `/phase-implement` | opus | Multi-file architectural work |
| `/strategy-scaffold` | opus | Domain logic, trading patterns |
| `/parallel-work` | opus | Coordination complexity |
| `/code-review` | sonnet | Standard analysis |
| `/test-generate` | sonnet | Standard generation |
| `/gap-audit` | sonnet | Analysis and reporting |
| `/context-optimizer` | haiku | Quick file scanning |
| `/change-tracker` | haiku | Simple documentation |
| `/auto-configure` | haiku | File detection only |
| `/checklist` | haiku | Lookup and validation |

## Cost Optimization Strategy

### Escalation Chain

```
1. Start with lowest viable model
2. If task fails or is incomplete, escalate
3. Chain: haiku → sonnet → opus
```

### Decision Matrix

```
                    Simple Task    Standard Task    Complex Task
Quick response      haiku          sonnet           sonnet
Standard quality    haiku          sonnet           opus
High quality        sonnet         sonnet           opus
Critical/Security   sonnet         opus             opus
```

### Batching Strategy

```yaml
Parallel searches:
  model: haiku
  reason: "Fast, parallelizable"

Sequential analysis:
  model: sonnet
  reason: "Context-dependent"

Planning phase:
  model: opus
  reason: "Needs full reasoning"

Implementation:
  model: sonnet
  reason: "Standard work"

Verification:
  model: haiku
  reason: "Quick checks"
```

## Usage Examples

### Example 1: Feature Request

```
User: "Add a new order type for bracket orders"

Analysis:
- Affects domain layer (OMS)
- Requires understanding of existing order types
- Multi-file changes needed
- Business logic complexity

Selection: opus (domain complexity)
```

### Example 2: Bug Fix

```
User: "Fix the date formatting in trade history"

Analysis:
- Single file change
- Standard bug fix
- UI/presentation layer

Selection: sonnet (standard fix)
```

### Example 3: Config Update

```
User: "Update Redis port to 6380"

Analysis:
- Config file change
- Simple value update
- No logic involved

Selection: haiku (simple edit)
```

### Example 4: Multi-Step Task

```
User: "Implement user notifications feature"

Breakdown:
1. Search existing notification code → haiku
2. Design notification system → opus
3. Implement notification service → sonnet
4. Add API endpoints → sonnet
5. Write tests → sonnet
6. Update config → haiku
7. Document changes → haiku
```

## Integration

When spawning subagents with Task tool:

```json
{
  "subagent_type": "general-purpose",
  "model": "sonnet",  // Selected based on task
  "prompt": "Implement the order validation endpoint"
}
```

For exploration:

```json
{
  "subagent_type": "Explore",
  "model": "haiku",  // Quick searches
  "prompt": "Find all files handling order types"
}
```

For planning:

```json
{
  "subagent_type": "Plan",
  "model": "opus",  // Complex planning
  "prompt": "Plan the multi-broker integration"
}
```
