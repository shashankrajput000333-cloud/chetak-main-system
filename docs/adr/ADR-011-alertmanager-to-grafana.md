# ADR-011: Migrate AlertManager to Grafana Unified Alerting

## Status

Accepted

## Date

2026-03-10

## Context

The platform originally included an AlertManager (codename "bugle") container for alert routing. Investigation revealed it was 100% non-functional:

- Webhook URL returned 404
- `$VAR` env var expansion didn't work (Grafana YAML provisioning uses `os.ExpandEnv` before YAML parsing — numeric values like chat IDs lose quotes and become YAML integers, causing "cannot unmarshal number" errors)
- Zero downstream consumers depended on it
- Alert rules existed but were never evaluated

Grafana 10.3 introduced unified alerting with built-in rule evaluation, contact points, and notification policies — eliminating the need for a separate AlertManager container.

## Decision

1. Remove AlertManager ("bugle") container from default Docker Compose
2. Archive AlertManager configs to `monitoring/alertmanager.archived/`
3. Migrate all 16 alert rules to Grafana provisioning:
   - `monitoring/grafana/provisioning/alerting/rules.yml` — 16 rules across 4 groups
   - `monitoring/grafana/provisioning/alerting/contactpoints.yml` — Telegram contact point
   - `monitoring/grafana/provisioning/alerting/policies.yml` — Routing policies
4. Default containers reduced from 15 to 14

## Consequences

### Positive

- Eliminates a 100% non-functional container
- Alert rules are now actually evaluated and can fire
- Single alerting system (Grafana) instead of two disconnected ones
- Simpler deployment (one fewer container)

### Negative

- Grafana alerting requires rule group intervals as multiples of 10s (scheduler tick)
- Env var expansion in provisioning YAML requires non-numeric defaults (`${VAR:-not-configured}`)

### Neutral

- Telegram contact point configuration moved from AlertManager to Grafana
- Alert rule definitions changed format (AlertManager YAML → Grafana provisioning YAML)

## Alternatives Considered

### Alternative 1: Fix AlertManager

Debug and fix the webhook + env var expansion issues.

**Why rejected**: AlertManager adds operational complexity with no benefit over Grafana unified alerting. Grafana already has the data sources and dashboards.

### Alternative 2: Remove alerting entirely

Remove all alert rules and rely on manual monitoring.

**Why rejected**: Automated alerting is critical for a trading platform. Tick drops, broker disconnects, and OTR breaches need immediate notification.

## Implementation Notes

- Grafana rule group intervals: must be multiples of 10s
- Env var gotcha: use `${TELEGRAM_CHAT_ID:-not-configured}` (not `${TELEGRAM_CHAT_ID:-0}`)
- Rule YAML uses `os.ExpandEnv` BEFORE YAML parsing — quoted numeric values get unquoted

## Related

- Grafana provisioning docs: `monitoring/grafana/provisioning/alerting/`
- Archived configs: `monitoring/alertmanager.archived/`
- CLAUDE.md gotcha: "Grafana alerting provisioning"
