---
name: checklist
description: Comprehensive pre-commit, pre-deploy, and quality checklists combining all design patterns, workflow, security, and observability guidelines. Use before committing code, creating PRs, or deploying to ensure all standards are met.
---

# Comprehensive Checklist Skill

Run through complete quality checklists before committing, reviewing, or deploying.

## When to Use

- Before committing code
- Before creating a PR
- Before deploying
- During code review
- For periodic quality audits

---

## Pre-Commit Checklist

### Code Quality

```
[ ] Code compiles/runs without errors
[ ] All tests pass locally
[ ] No linter warnings (ruff, eslint)
[ ] Type checking passes (mypy, tsc)
[ ] No TODO/FIXME without ticket reference
```

### Architecture Compliance

```
[ ] Code is in correct layer (Presentation/Application/Domain/Infrastructure)
[ ] Domain layer has NO infrastructure imports
[ ] Dependencies point inward (toward domain)
[ ] Interfaces in domain, implementations in infrastructure
[ ] Max 15-20 lines of logic per handler
[ ] Max 300 lines per file
[ ] Max 50 lines per function
```

### Design Patterns

```
[ ] Repository pattern for data access
[ ] Factory/Registry for extensible creation
[ ] Strategy pattern for interchangeable algorithms
[ ] No god objects or classes doing too much
[ ] No circular dependencies
[ ] Single responsibility per class/function
```

### Error Handling

```
[ ] Specific exception types (not bare Exception)
[ ] Guard clauses / early returns used
[ ] Error responses have consistent structure
[ ] Failures logged with context
[ ] No swallowed exceptions
```

### Documentation

```
[ ] Public APIs have docstrings
[ ] Complex logic has comments explaining "why"
[ ] README updated if setup changed
[ ] CHANGELOG entry added
[ ] ADR created if architectural decision made
```

---

## Pre-PR Checklist

### All Pre-Commit Checks PLUS:

### Testing

```
[ ] New code has tests
[ ] Tests are meaningful (not just for coverage)
[ ] Edge cases covered
[ ] Error paths tested
[ ] Tests follow Arrange-Act-Assert
[ ] No flaky tests introduced
[ ] Coverage target met (90% domain, 80% services, 60% infrastructure)
```

### Security

```
[ ] No hardcoded secrets
[ ] Input validation on all user inputs
[ ] SQL queries are parameterized
[ ] No command injection vulnerabilities
[ ] Authentication required on protected endpoints
[ ] Authorization checked for resources
[ ] Sensitive data not logged
[ ] Rate limiting in place (if applicable)
```

### Performance

```
[ ] No N+1 queries
[ ] Proper pagination on list endpoints
[ ] Indexes exist for query patterns
[ ] Connection pooling configured
[ ] Timeouts set on external calls
[ ] Caching considered where appropriate
```

### Observability

```
[ ] Structured logging with context
[ ] Key operations have metrics
[ ] Trace IDs propagated
[ ] Errors have stack traces
[ ] Health endpoints working
```

### PR Quality

```
[ ] PR description explains what and why
[ ] Changes are atomic (one logical change)
[ ] No unrelated changes mixed in
[ ] Screenshots for UI changes
[ ] Breaking changes documented
```

---

## Pre-Deploy Checklist

### All Pre-PR Checks PLUS:

### Database

```
[ ] Migrations tested on staging
[ ] Migrations are reversible
[ ] No destructive migrations without backup plan
[ ] Indexes added for new queries
[ ] Large table changes planned for low-traffic periods
```

### Configuration

```
[ ] Environment variables documented
[ ] Feature flags configured
[ ] Secrets rotated if needed
[ ] Resource limits set appropriately
```

### Reliability

```
[ ] Circuit breakers in place for dependencies
[ ] Retry logic with backoff for transient failures
[ ] Graceful degradation paths tested
[ ] Health checks passing
[ ] Rollback procedure documented and tested
```

### Monitoring

```
[ ] Dashboards updated
[ ] Alerts configured for new functionality
[ ] SLO impact assessed
[ ] On-call aware of changes
```

### Deployment

```
[ ] Staging tested successfully
[ ] Smoke tests ready
[ ] Canary deployment configured
[ ] Rollback trigger conditions defined
[ ] Team notified of deployment
```

---

## Code Review Checklist

For reviewers:

### Correctness

```
[ ] Code does what the ticket requires
[ ] Edge cases handled
[ ] Error scenarios handled
[ ] No obvious bugs
[ ] Business logic is correct
```

### Architecture

```
[ ] Follows project patterns
[ ] In correct layer
[ ] Dependencies are appropriate
[ ] No unnecessary coupling
[ ] Extensible without modification
```

### Maintainability

```
[ ] Code is readable
[ ] Naming is clear and consistent
[ ] No magic numbers (use constants)
[ ] DRY - no unnecessary duplication
[ ] YAGNI - no over-engineering
```

### Security

```
[ ] No security vulnerabilities introduced
[ ] Input validation present
[ ] Auth/authz correct
[ ] No sensitive data exposure
```

### Testing

```
[ ] Tests cover the changes
[ ] Tests are maintainable
[ ] Tests don't duplicate other tests
[ ] Mocks are appropriate
```

---

## Quick Checklists by Type

### New API Endpoint

```
[ ] Input validation (Pydantic model)
[ ] Authentication required
[ ] Authorization checked
[ ] Rate limiting considered
[ ] Response model defined
[ ] Error responses consistent
[ ] Endpoint documented
[ ] Tests written
[ ] CHANGELOG updated
```

### New Database Table

```
[ ] Primary key defined
[ ] Indexes for query patterns
[ ] Foreign keys with ON DELETE behavior
[ ] NOT NULL constraints where appropriate
[ ] Default values set
[ ] Migration reversible
[ ] Repository methods added
[ ] Tests written
```

### New External Integration

```
[ ] Circuit breaker in place
[ ] Timeout configured
[ ] Retry with backoff
[ ] Fallback behavior defined
[ ] Credentials in env vars
[ ] Error handling comprehensive
[ ] Metrics for call rate/latency
[ ] Tests with mocks
```

### New Background Job

```
[ ] Idempotent (safe to retry)
[ ] Timeout set
[ ] Error handling with dead letter
[ ] Metrics for execution
[ ] Logging with job ID
[ ] Graceful shutdown handled
[ ] Tests written
```

### New Feature Flag

```
[ ] Default value is safe (off)
[ ] Cleanup plan documented
[ ] A/B testing metrics if applicable
[ ] Gradual rollout configured
[ ] Kill switch behavior tested
```

---

## Output Format

When running checklist, output:

```markdown
# Checklist Results: {type}

## Summary
- Total checks: {N}
- Passed: {N} ({%})
- Failed: {N} ({%})
- Skipped: {N}

## Failed Checks

### {Category}
- [ ] {Check}: {Reason for failure}
- [ ] {Check}: {Reason for failure}

## Recommendations

1. {Priority fix}
2. {Priority fix}

## Verdict
{READY | NEEDS FIXES | BLOCKED}
```

---

## Severity Levels

| Level | Meaning | Action |
|-------|---------|--------|
| **Blocking** | Security/correctness issue | Must fix before proceed |
| **High** | Violates core guidelines | Should fix before merge |
| **Medium** | Code quality issue | Fix in this PR or next |
| **Low** | Style/minor improvement | Nice to have |

---

## Integration with Workflow

### Before Commit
```
/checklist pre-commit
```

### Before PR
```
/checklist pre-pr
```

### Before Deploy
```
/checklist pre-deploy
```

### During Review
```
/checklist review
```
