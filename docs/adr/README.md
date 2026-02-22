# Architecture Decision Records (ADR)

> Documenting architecturally significant decisions for the Chetak Trading Platform.

## What is an ADR?

An Architecture Decision Record captures an important architectural decision along with its context and consequences. ADRs help us:

- **Remember** why we made certain decisions
- **Communicate** decisions to new team members
- **Review** decisions when circumstances change
- **Learn** from past decisions

## ADR Index

| ADR | Title | Status | Date |
|-----|-------|--------|------|
| [ADR-001](ADR-001-claw-architecture.md) | CLAW Layering Architecture | Accepted | 2026-02-14 |
| [ADR-002](ADR-002-registry-pattern.md) | Registry Pattern for Extensions | Accepted | 2026-02-14 |
| [ADR-003](ADR-003-redis-db-allocation.md) | Redis Database Allocation | Accepted | 2026-02-14 |
| [ADR-004](ADR-004-timescaledb-time-series.md) | TimescaleDB for Time-Series Data | Accepted | 2026-02-14 |
| [ADR-005](ADR-005-price-as-bigint.md) | Store Prices as BIGINT (Paisa) | Accepted | 2026-02-14 |
| [ADR-006](ADR-006-event-sourcing-kafka.md) | Event Sourcing with Kafka | Accepted | 2026-02-17 |
| [ADR-007](ADR-007-shared-deps-base-image.md) | Shared deps-base Docker Image | Accepted | 2026-02-17 |
| [ADR-008](ADR-008-cavalry-service-naming.md) | Cavalry-Themed Service Naming | Accepted | 2026-02-17 |

## Creating a New ADR

1. Copy the template: `_TEMPLATE.md`
2. Rename to `ADR-NNN-{kebab-case-title}.md`
3. Fill in all sections
4. Update this index
5. Link from CHANGELOG.md if applicable

## ADR Lifecycle

```
Proposed → Accepted → [Deprecated | Superseded]
```

- **Proposed**: Under discussion
- **Accepted**: Decision made and in effect
- **Deprecated**: No longer applies (explain why)
- **Superseded**: Replaced by another ADR (link to it)

## When to Write an ADR

Write an ADR when:

- Choosing between competing technologies
- Changing architectural patterns (e.g., CLAW adoption)
- Adding new infrastructure dependencies
- Modifying data models significantly
- Changing API contracts
- Adding new security measures
- Making performance/reliability tradeoffs

## Template

See [_TEMPLATE.md](_TEMPLATE.md) for the standard ADR format.
