# ADR-001: CLAW Layering Architecture

## Status

Accepted

## Date

2026-02-14

## Context

We need a consistent architectural pattern across all microservices that:
- Enforces separation of concerns
- Supports quantitative trading requirements (low latency, event sourcing)
- Enables independent testing of business logic
- Facilitates SEBI compliance and regulatory reporting
- Supports event sourcing and CQRS patterns

## Decision

Adopt **QCLAW** (Quantitative Command-Logic-Adapter-Worker) as the standard layering pattern for all services.:

### QCLAW Layers

1. **Q-Command Layer** (Market Interface)
   - API endpoints, gRPC handlers, FIX gateway
   - Pre-trade compliance checks
   - Input validation, output formatting
   - Algo ID tagging (SEBI requirement)

2. **Q-Logic Layer** (Alpha Generation & Risk)
   - Pure business logic (strategy signals, risk calculations)
   - NO infrastructure imports
   - Testable without I/O
   - Event sourcing state management

3. **Q-Adapter Layer** (Market Connectivity)
   - Database repositories (PostgreSQL, TimescaleDB)
   - Broker execution adapters
   - Event store (Kafka)
   - Market data feeds

4. **Q-Worker Layer** (Analytics & Compliance)
   - Background tasks (Celery)
   - Regulatory reporting (SEBI, OTR)
   - ML model training
   - Post-trade analytics

## Consequences

### Positive
- Clear separation of concerns for quant trading
- Testable business logic (strategies, risk models)
- Event sourcing enables complete audit trail (SEBI compliance)
- CQRS optimizes read/write performance
- Low-latency critical path (< 2ms tick-to-trade)
- Easy to mock dependencies for backtesting
- Consistent structure across services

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
