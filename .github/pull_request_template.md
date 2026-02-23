## Summary

<!-- 1-3 bullet points describing what this PR does -->

## Changes

<!-- Which files/modules were modified and why -->

## Test Plan

- [ ] All relevant test suites pass (`pytest tests/ -v`)
- [ ] Smoke test passes if API changes (`bash scripts/smoke-test-api.sh`)

## Documentation Checklist

- [ ] If Redis/Kafka/gRPC changed: updated `CLAUDE.md` + `docs/DATA_FLOWS.md`
- [ ] If API endpoints changed: updated `docs/TECHNICAL_SPEC.md`
- [ ] If DB schema changed: updated `init.sql` + `docs/DATA_FLOWS.md` Section 6
- [ ] Service names use cavalry codenames (visor, forge, brain, scout, etc.)
- [ ] `docs/design/IMPLEMENTATION_STATUS.md` updated if feature status changed
- [ ] `CHANGELOG.md` updated with entry
