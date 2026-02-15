# ADR-001: CLAW Layering Architecture

## Status

Accepted

## Date

2026-02-14

## Context

The Chetak Trading Platform is a complex system with multiple services (Backend, Strategy Engine, Feed Processor, Worker, Simulation). Each service needs to:

- Handle external requests (APIs, gRPC, WebSocket)
- Implement business logic (trading rules, risk checks, strategy evaluation)
- Integrate with external systems (databases, Redis, Kafka, broker APIs)
- Run background tasks (Celery, event loops)

Without a clear separation, code becomes tangled with infrastructure concerns bleeding into business logic, making testing difficult and changes risky.

## Decision

Adopt the **CLAW (Command-Logic-Adapter-Worker)** layering pattern across all services:

### Command Layer
- Entry points: API endpoints, gRPC handlers, WebSocket handlers, CLI
- Responsibility: Parse input, validate schema, delegate to Logic, format response
- Rule: Maximum 15 lines of business logic per handler

### Logic Layer
- Pure business rules: Strategy evaluation, risk checking, order state machines
- Responsibility: All business decisions and domain logic
- **Critical Rule**: Zero imports from infrastructure (asyncpg, redis, aiokafka, grpc, httpx, broker SDKs)
- Testable with plain pytest assertions (no mocks for infrastructure)

### Adapter Layer
- External integrations: Database repositories, Redis clients, Kafka producers, broker SDK wrappers
- Responsibility: Translate between Logic layer types and external systems
- Implements interfaces defined by Logic layer (dependency inversion)

### Worker Layer
- Async processing: Celery tasks, background loops, event handlers
- Responsibility: Orchestrate long-running or scheduled operations
- Must delegate heavy logic to Logic layer

## Consequences

### Positive

- **Testability**: Logic layer can be tested without mocking infrastructure
- **Maintainability**: Clear boundaries make changes predictable
- **Flexibility**: Adapters can be swapped without changing business logic
- **Onboarding**: New developers understand where code belongs
- **AI-Friendly**: Agents can follow clear rules without ambiguity

### Negative

- **Initial overhead**: More files and indirection than monolithic approach
- **Learning curve**: Team must understand and follow layering rules
- **Boilerplate**: Some patterns require explicit interface definitions

### Neutral

- Import order becomes important
- File organization follows a standard pattern

## Alternatives Considered

### Alternative 1: Traditional MVC

**Why rejected**: MVC doesn't clearly separate infrastructure from business logic. Controllers often mix request handling with database access.

### Alternative 2: Hexagonal/Ports-and-Adapters

**Why rejected**: Similar principles but more abstract terminology. CLAW is more prescriptive and easier to communicate.

### Alternative 3: No formal layering

**Why rejected**: Past experience showed infrastructure bleeding into business logic, making testing difficult and changes risky.

## Implementation Notes

- Cursor rules enforce CLAW via `.cursor/rules/claw-architecture.mdc`
- Code review skill checks for layer violations
- Import rules documented in CONTRIBUTING.md

## Related

- `.cursor/rules/claw-architecture.mdc`: Enforcement rules
- `CONTRIBUTING.md`: Extension patterns following CLAW
- ADR-002: Registry pattern for extensions
