# ADR-008: Cavalry-Themed Service Naming

## Status

Accepted

## Date

2026-02-17

## Context

The Chetak platform has grown to 19+ Docker Compose services spanning infrastructure, application, and monitoring layers. With generic service names, daily operations became increasingly confusing:

- **Ambiguous references**: "Check the worker logs" -- which worker? There are 4 (rider, guru, scribe, sentinel)
- **Docker output noise**: `docker compose logs worker` shows interleaved output from multiple containers with similar names
- **Monitoring dashboards**: Grafana panels labeled "backend" and "worker" are not immediately identifiable when scanning 15+ panels
- **Developer communication**: "The database is slow" -- PostgreSQL? Redis? TimescaleDB?
- **Incident response**: During production issues, every second spent disambiguating service names is wasted

The platform is named **Chetak** after the legendary Rajput war horse of Maharana Pratap. A cavalry-themed naming convention fits naturally and provides memorable, unique identifiers for every service.

## Decision

Adopt **cavalry-themed codenames** for all Docker Compose services. The Docker Compose project name is `chetak`. Each service receives a unique, evocative codename that hints at its function:

### Service Codename Map

| Pod | Codename | Service | Why This Name |
|-----|----------|---------|---------------|
| 1 | **vault** | TimescaleDB | Stores the treasure (data) |
| 2 | **pulse** | Redis | The heartbeat of real-time state |
| 3 | **herald** | Kafka | Announces events to all listeners |
| 4 | **scout** | Feed Processor | First to see market data |
| 5 | **forge** | Backend/OMS | Where orders are forged |
| 6 | **brain** | Strategy Engine | Intelligence and decision-making |
| 7a | **rider** | Worker (Celery) | Carries out background missions |
| 7b | **guru** | Worker (ML) | Wisdom through machine learning |
| 7c | **scribe** | Worker (Projection) | Records and summarizes events |
| 7d | **sentinel** | Worker (Compliance) | Guards regulatory boundaries |
| 8 | **arena** | Simulation | Where strategies are tested in battle |
| 9 | **visor** | Frontend | The visual interface (helmet visor) |
| 10a | **watchtower** | Prometheus | Observes everything from above |
| 10b | **mirror** | Grafana | Reflects system state visually |
| 10c | **bugle** | AlertManager | Sounds the alarm |
| 10d | **chronicle** | Loki | Keeps the written record (logs) |
| 10e | **tracker** | Promtail | Follows and collects log trails |
| 10f | **tracer** | Tempo | Traces the path of requests |
| 11 | **messenger** | Telegram Bot | Delivers messages to the commander |

### Naming Rules

- Codenames are used in Docker Compose service names, container names, and hostnames
- Image names follow `chetak/{codename}:dev` (e.g., `chetak/forge:dev`)
- Internal DNS uses codenames (e.g., `forge:8000`, `vault:5432`, `pulse:6379`)
- Documentation and developer communication use codenames
- Environment variables reference codenames in URLs (e.g., `DATABASE_URL=postgresql://...@vault:5432/chetak`)

## Consequences

### Positive

- **Unambiguous communication**: "Check scribe logs" is instantly clear; "check worker logs" is not
- **Memorable identifiers**: Cavalry metaphors are vivid and easy to remember after initial learning
- **Docker operations**: `docker compose logs forge` returns exactly one service's output
- **Monitoring clarity**: Grafana dashboards with codenames are scannable at a glance
- **Team culture**: Themed naming creates a sense of identity and makes the platform more engaging to work with
- **Incident response**: "Sentinel is alerting on OTR" immediately communicates which service and what concern

### Negative

- **Onboarding friction**: New developers must learn 19 codenames before being productive with Docker commands and logs
- **Configuration spread**: ~40 files contain hostname references that must be updated in sync when renaming
- **External confusion**: People outside the team may not know that "forge" means "backend" without a lookup table
- **Hostname coupling**: `services/frontend/nginx.conf` has baked-in `proxy_pass` hostnames (e.g., `forge:8000`). Changing a codename requires rebuilding the visor image

### Neutral

- The CLAUDE.md Quick Reference table serves as the canonical codename-to-service mapping
- Historical documentation in `docs/archive/` and `docs/progress/` retains old names and is not updated
- Monitoring configuration files (`monitoring/prometheus/prometheus.yml`, `monitoring/tempo/tempo-config.yml`, etc.) use codenames in scrape targets and remote write URLs

## Alternatives Considered

### Alternative 1: Numbered Pods Only

Use pod numbers as identifiers (Pod 1, Pod 5, Pod 7a, etc.) without human-readable names.

**Why rejected**: Numbers are harder to remember than names. "Pod 7c" does not convey any meaning about what the service does. Developers would still need a lookup table, but numbers are less memorable than themed names.

### Alternative 2: Abbreviations

Use short abbreviations: `fe` (frontend), `be` (backend), `fp` (feed processor), `se` (strategy engine).

**Why rejected**: Abbreviations are ambiguous. `fe` could be "frontend" or "feed". `se` could be "strategy engine" or "simulation engine". Two-letter abbreviations do not scale to 19 services. They also lack the memorability and cultural cohesion of themed names.

### Alternative 3: Keep Generic Names

Retain Docker default names like `backend`, `frontend`, `worker`, `redis`, `kafka`.

**Why rejected**: This was the status quo and it was causing the problems described in the Context section. Multiple workers, multiple databases, and generic names made operations, monitoring, and communication inefficient.

## Implementation Notes

- ~40 files were updated across the codebase to implement the rename:
  - `infrastructure/docker/docker-compose.yml`: All service names, container names, hostnames
  - `infrastructure/docker/docker-compose.test.yml`: Test environment service names
  - `services/frontend/nginx.conf`: Upstream proxy_pass hostnames
  - `monitoring/prometheus/prometheus.yml`: Scrape target hostnames
  - `monitoring/grafana/`: Dashboard JSON references
  - `monitoring/alertmanager/alertmanager.yml`: Receiver configurations
  - `monitoring/tempo/tempo-config.yml`: Remote write URLs
  - `monitoring/promtail/promtail-config.yml`: Container name labels
  - Python service configurations: Redis/Kafka/DB connection URLs
  - `.env` files: Environment variable values
- Docker Compose project name is set to `chetak` (in `docker-compose.yml` or `.env`)
- The Telegram bot (`messenger`) is configured with Docker profile `telegram` so it does not start without a bot token
- All 15 containers verified healthy after the rename (2026-02-17)

## Related

- ADR-001: QCLAW architecture (service structure that codenames map onto)
- ADR-007: Shared deps-base image (image naming convention `chetak/{codename}:dev`)
- `CLAUDE.md`: Quick Reference table (canonical codename-to-service mapping)
- `infrastructure/docker/docker-compose.yml`: Primary hostname definitions
- `services/frontend/nginx.conf`: Baked-in upstream hostnames (rebuild visor after changes)
