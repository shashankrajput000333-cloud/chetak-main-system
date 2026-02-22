# Phase 1: Indian Markets — Readiness Assessment

> **Audit Date**: 2026-02-22
> **Codebase**: QCLAW v2.2 "Cavalry Edition"
> **Scope**: All 25 Phase 1 documentation types across 7 services + 11 shared packages

---

## Executive Summary

| Category | Types | Avg Coverage | Status |
|----------|-------|-------------|--------|
| **A. Core Software Documentation** | 1–7 | **68%** | Solid foundation, critical gaps in market domain |
| **B. AI/ML-Specific Documentation** | 8–13 | **35%** | Early stage — design docs exist, implementation minimal |
| **C. Indian Market & Regulatory** | 14–25 | **55%** | Strong code, weak documentation & compliance artifacts |
| **Overall Phase 1** | 1–25 | **~55%** | Production-capable core, not audit-ready |

### Bottom Line

Chetak has a **well-architected codebase** with strong QCLAW layering, 1055+ tests, and real implementations of SEBI algo_id validation, OTR monitoring, Indian tax computation, and 4 broker integrations. However, it is **not Phase 1 complete** — critical gaps exist in regulatory documentation, ML maturity, operational runbooks, and data privacy compliance.

---

## Grand Scorecard (All 25 Types)

| # | Documentation Type | Coverage | Grade | Key Strength | Critical Gap |
|---|-------------------|----------|-------|-------------|-------------|
| **A. Core Software (Types 1–7)** |||||
| 1 | Requirements & Strategy Specs | 40% | D | 8 strategies + registry pattern | No F&O/commodity specs, no NSE/BSE rules |
| 2 | System Architecture | 85% | A | TECHNICAL_SPEC + DATA_FLOWS (800+ lines) | No colocation/DMA/FIX design |
| 3 | Code/Technical Documentation | 75% | B | Service READMEs, 16 OMS patterns, 8 ADRs | No OpenAPI spec, 70% functions lack docstrings |
| 4 | Database & Data Documentation | 60% | C | TimescaleDB schema, Redis DB allocation | No data vendor docs, no corp action handling |
| 5 | Testing Documentation | 80% | A- | 1055 tests, CI pipeline, coverage thresholds | No NSE edge cases, no stress scenarios |
| 6 | Deployment & DevOps | 65% | C+ | Docker Compose, build scripts, bootstrap | No production guide, no DR/failover |
| 7 | Developer Onboarding | 70% | B | CONTRIBUTING.md, 6 registries, CLAUDE.md | No Indian market primer, no SEBI checklist |
| **B. AI/ML (Types 8–13)** |||||
| 8 | Model Documentation (Cards) | 50% | C | XGBoost hyperparams documented | No India-specific features, no limitations |
| 9 | Feature Engineering & Pipeline | 40% | D | 18 core features in registry | No FII/DII, PCR, VIX features |
| 10 | Training & Experiments | 25% | F | Basic pipeline in ML_MODULE_ARCHITECTURE.md | No MLflow/W&B, no walk-forward, no reproducibility |
| 11 | Model Validation & Evaluation | 35% | D | PSI drift detection, accuracy gate | No Sharpe/Sortino, no Indian benchmarks |
| 12 | Model Governance & Versioning | 30% | F | Redis model storage with roles | No registry, no approval workflow |
| 13 | Drift Monitoring & Health | 30% | F | Live PSI monitoring in engine | No retrain triggers, no health dashboard |
| **C. Indian Market & Regulatory (Types 14–25)** |||||
| 14 | SEBI Algo Compliance | 70% | B | algo_id validator, OTR calculator, audit log | No SEBI circular refs, no inspection readiness |
| 15 | Exchange-Specific | 50% | C | Market calendar, symbol mapper, segment support | No FIX, no circuit filter logic, no MCX |
| 16 | Indian Broker Integration | 60% | C | 4 brokers (Zerodha/Shoonya/Upstox/Fyers) | 4 brokers missing, no AMO/GTT |
| 17 | Indian Tax & Accounting | 70% | B | STT, GST, STCG/LTCG, stamp duty, F&O income | No ITR export, no FIFO, no loss carryforward |
| 18 | Risk Management | 70% | B | VaR, margin sim, kill switch, daily limits | No ELM, no circuit enforcement |
| 19 | Backtesting (India) | 65% | C+ | Engine, walk-forward, Indian transaction costs | No T+1, no circuit sim, no expiry handling |
| 20 | Execution & Order Mgmt | 70% | B | Order router, TWAP/VWAP, fill quality | No smart routing doc, no GTT/AMO |
| 21 | Strategy Research | 60% | C | 8 strategies, options primitives, regime detector | No Jupyter notebooks, no FII/DII research |
| 22 | Operational Runbook | 50% | C | Daily checklist, kill switch, troubleshooting | No incident response, no weekly/monthly ops |
| 23 | Performance & Reporting | 60% | C | Trade export, PnL, tax report, trade journal | No SEBI reporting format, no investor reports |
| 24 | Data Privacy & Vendor | 40% | D | Broker credential encryption, audit logging | No DPDP Act compliance, no data residency |
| 25 | Change Management & Audit | 50% | C | CHANGELOG, immutable audit, git history | No SEBI export format, no incident log |

---

## Coverage Heatmap

```
Type  1 ██████████░░░░░░░░░░░░░░░  40%  Requirements
Type  2 █████████████████████░░░░  85%  Architecture        ★ STRONGEST
Type  3 ██████████████████░░░░░░░  75%  Code/Technical
Type  4 ███████████████░░░░░░░░░░  60%  Database & Data
Type  5 ████████████████████░░░░░  80%  Testing             ★ STRONG
Type  6 ████████████████░░░░░░░░░  65%  Deployment
Type  7 █████████████████░░░░░░░░  70%  Onboarding
Type  8 ████████████░░░░░░░░░░░░░  50%  Model Cards
Type  9 ██████████░░░░░░░░░░░░░░░  40%  Feature Engineering
Type 10 ██████░░░░░░░░░░░░░░░░░░░  25%  Training            ✗ WEAKEST
Type 11 ████████░░░░░░░░░░░░░░░░░  35%  Validation
Type 12 ███████░░░░░░░░░░░░░░░░░░  30%  Governance          ✗ WEAK
Type 13 ███████░░░░░░░░░░░░░░░░░░  30%  Drift Monitoring    ✗ WEAK
Type 14 █████████████████░░░░░░░░  70%  SEBI Compliance
Type 15 ████████████░░░░░░░░░░░░░  50%  Exchange-Specific
Type 16 ███████████████░░░░░░░░░░  60%  Broker Integration
Type 17 █████████████████░░░░░░░░  70%  Tax & Accounting
Type 18 █████████████████░░░░░░░░  70%  Risk Management
Type 19 ████████████████░░░░░░░░░  65%  Backtesting
Type 20 █████████████████░░░░░░░░  70%  Execution/OMS
Type 21 ███████████████░░░░░░░░░░  60%  Strategy Research
Type 22 ████████████░░░░░░░░░░░░░  50%  Runbook
Type 23 ███████████████░░░░░░░░░░  60%  Reporting
Type 24 ██████████░░░░░░░░░░░░░░░  40%  Data Privacy        ✗ WEAK
Type 25 ████████████░░░░░░░░░░░░░  50%  Change Management
```

---

## What Chetak Does Well (Strengths)

### Architecture & Design (A-tier)
- **QCLAW 4-layer architecture** with enforced import rules and auto-linting hooks
- **8 Architecture Decision Records** (ADRs) documenting key choices
- **TECHNICAL_SPEC.md** (800+ lines) — authoritative module reference for all 7 services + 11 packages
- **DATA_FLOWS.md** — comprehensive Redis keys, Kafka topics, gRPC, DB schema, order/tick flow traces
- **Per-service README.md files** for all 7 services with architecture, config, patterns

### Testing & Quality (A-tier)
- **1055+ tests** across 13 suites with documented baseline counts
- **Coverage thresholds**: 80% strategies, 90% indicators, 95% risk checks
- **CI pipeline**: lint → unit tests → integration tests → Docker build
- **Ruff auto-fix hook** on every file edit

### SEBI Compliance Implementation (B-tier)
- **algo_id validation** on every order (AlgoRegistryValidator)
- **OTR calculator** with violation alerts (threshold: 50)
- **Immutable audit log** with 17 tracked action types
- **Kill switch** with bidirectional Redis sync (OMS ↔ Engine)

### Indian Market Implementation (B-tier)
- **4 broker integrations**: Zerodha, Shoonya, Upstox, Fyers
- **Indian tax computation**: STT, GST, STCG/LTCG, stamp duty, F&O as business income
- **Market calendar**: 98 NSE holidays (2024-2026), pre-market/post-market sessions
- **Transaction cost model**: Full Indian fee structure in backtesting engine
- **MIS/CNC/NRML order types** mapped per broker

### Code Patterns & Developer Experience (B-tier)
- **16 established OMS patterns** documented in CLAUDE.md
- **6 extension registries** (@register_strategy, @register_indicator, etc.)
- **60+ gotchas** documented to prevent common mistakes
- **CONTRIBUTING.md** with step-by-step guides for 6 common tasks

---

## Critical Gaps (Must Fix for Phase 1)

### TIER 1: REGULATORY BLOCKERS (Fix Before Going Live)

| # | Gap | Why Critical | Effort |
|---|-----|-------------|--------|
| 1 | **DPDP Act 2023 Compliance** | India's data protection law — no consent management, data subject rights, or privacy policy | 2-3 weeks |
| 2 | **SEBI Audit Export Format** | Cannot produce audit trail in SEBI-mandated format for inspection | 1 week |
| 3 | **SEBI Algo Registration Process** | No documented flow for registering algos with NSE/BSE before production | 3 days |
| 4 | **ITR Tax Export** | Cannot generate ITR-3/ITR-4 compliant reports for tax filing | 1-2 weeks |
| 5 | **Data Residency Documentation** | Must prove Indian data stays in India (cloud provider choice undocumented) | 1 week |

### TIER 2: OPERATIONAL BLOCKERS (Fix Before Production)

| # | Gap | Why Critical | Effort |
|---|-----|-------------|--------|
| 6 | **Production Deployment Guide** | No cloud provider choice, no K8s/VM decision, no security groups | 2 weeks |
| 7 | **Disaster Recovery Plan** | No RTO/RPO targets, no backup procedures, no position recovery SLAs | 1-2 weeks |
| 8 | **Incident Response Playbooks** | No step-by-step for broker outage, DB crash, kill switch cascade | 1 week |
| 9 | **Circuit Filter Enforcement** | Code references circuit limits but doesn't halt/resume trading | 1 week |
| 10 | **F&O Expiry Handling** | Options contracts auto-expire but system has no roll/close logic | 1-2 weeks |

### TIER 3: MARKET COMPLETENESS (Fix Within 1-2 Months)

| # | Gap | Why Critical | Effort |
|---|-----|-------------|--------|
| 11 | **Missing Brokers** (Angel One, Dhan, IIFL, 5paisa) | Only 4 of 8 planned brokers integrated | 2-3 weeks |
| 12 | **AMO/GTT Order Types** | Indian-specific orders not supported — limits after-hours and long-term strategies | 1 week |
| 13 | **NSE/BSE Best Execution Policy** | No comparison of execution quality across exchanges | 1 week |
| 14 | **Indian Market Primer** | New team members have no onboarding doc for NSE/BSE mechanics | 3 days |
| 15 | **Corporate Action Handling** | Splits, bonuses, dividends break position tracking if unhandled | 2 weeks |

### TIER 4: ML MATURITY (Fix Within 3 Months)

| # | Gap | Why Critical | Effort |
|---|-----|-------------|--------|
| 16 | **Experiment Tracking** (MLflow/W&B) | No reproducibility, no run comparison, metadata lost after 7 days | 2 weeks |
| 17 | **India-Specific ML Features** (FII/DII, PCR, VIX) | ML strategies blind to Indian market signals | 2-3 weeks |
| 18 | **Model Registry & Governance** | No persistent model history, no approval workflow | 2 weeks |
| 19 | **Walk-Forward Validation** | No proper out-of-sample testing for Indian market cycles | 1-2 weeks |
| 20 | **Adaptive Retrain Triggers** | Designed but not implemented; models retrain on fixed daily schedule only | 1 week |

---

## Category Deep Dive

### A. Core Software Documentation (Types 1-7): 68% Average

| Strength | Gap |
|----------|-----|
| System architecture is the best-documented area (85%) | Requirements & strategy specs severely lacking (40%) |
| 1055+ tests with CI pipeline and coverage thresholds | No production deployment or DR documentation |
| 8 ADRs + 16 code patterns + 60+ gotchas | No OpenAPI/Swagger for API endpoints |
| CONTRIBUTING.md covers 6 common workflows | No Indian market primer for new developers |

**Verdict**: Strong engineering foundation, weak in market domain knowledge transfer and production operations.

### B. AI/ML Documentation (Types 8-13): 35% Average

| Strength | Gap |
|----------|-----|
| XGBoost pipeline implemented with training/validation | No experiment tracking (MLflow/W&B) |
| 18-feature registry with bounds and categories | No India-specific features (FII/DII, PCR, VIX) |
| PSI drift detection live in engine | No model registry (7-day TTL deletes history) |
| ML_MODULE_ARCHITECTURE.md design doc exists | Most advanced features marked "DESIGN ONLY" |

**Verdict**: MVP ML pipeline works for basic signal generation. Not production-grade — missing governance, reproducibility, and India-specific alpha features.

### C. Indian Market & Regulatory (Types 14-25): 55% Average

| Strength | Gap |
|----------|-----|
| SEBI algo_id + OTR calculator + immutable audit log | No SEBI export format or inspection readiness |
| Full Indian tax computation (STT, GST, stamp duty) | No ITR export, no FIFO, no loss carryforward |
| 4 broker integrations with order type mapping | 4 brokers missing, no AMO/GTT orders |
| Market calendar with 98 NSE holidays | No circuit filter enforcement, no expiry handling |
| Daily ops checklist in go-live workflow | No incident response playbooks or DR procedures |
| VaR + margin simulator + kill switch | No ELM margin, no segment-specific limits |

**Verdict**: Indian market implementation is real and functional. Documentation and compliance artifacts are the bottleneck — the code does more than the docs say.

---

## Comparison: Expected vs Actual

### Phase 1 requires ~25 documentation types. Current state:

```
Required: 25 types
  Implemented (>70%):  8 types  (32%)   ← Architecture, Testing, SEBI, Tax, Risk, OMS, Code/Tech, Onboarding
  Partial (40-70%):   11 types  (44%)   ← Database, Deploy, Exchange, Broker, Backtest, Research, Runbook, Reporting, Change Mgmt, Model Cards, Features
  Minimal (<40%):      6 types  (24%)   ← Requirements, Training, Validation, Governance, Drift, Privacy
```

### By the numbers:

| Metric | Value |
|--------|-------|
| Total Phase 1 documentation types | 25 |
| Types at production-ready (>70%) | 8 / 25 |
| Types needing significant work (<50%) | 9 / 25 |
| Critical regulatory blockers | 5 |
| Operational blockers | 5 |
| Estimated effort to reach 80% across all types | 12-16 weeks |

---

## Recommended Roadmap

### Sprint 1 (Weeks 1-2): Regulatory Foundation
- [ ] DPDP Act 2023 compliance documentation
- [ ] SEBI audit export module (automated CSV in mandated format)
- [ ] SEBI algo registration process document
- [ ] Data residency documentation

### Sprint 2 (Weeks 3-4): Production Readiness
- [ ] Production deployment guide (cloud, K8s, security)
- [ ] Disaster recovery plan with RTO/RPO targets
- [ ] Incident response playbooks (5 scenarios)
- [ ] Circuit filter enforcement in OMS

### Sprint 3 (Weeks 5-6): Market Completeness
- [ ] Angel One + Dhan broker adapters
- [ ] F&O expiry handling logic
- [ ] AMO/GTT order type support
- [ ] ITR-3/ITR-4 tax export module
- [ ] Corporate action handling

### Sprint 4 (Weeks 7-8): ML & Research
- [ ] MLflow integration for experiment tracking
- [ ] India-specific ML features (FII/DII, PCR, VIX)
- [ ] Model registry in TimescaleDB (schema exists, wire it up)
- [ ] Walk-forward validation with Indian market cycles

### Sprint 5 (Weeks 9-10): Operations & Documentation
- [ ] Indian market primer for onboarding
- [ ] OpenAPI/Swagger spec generation
- [ ] Weekly/monthly operational runbooks
- [ ] NSE/BSE best execution policy document
- [ ] Backtesting with T+1 settlement simulation

### Sprint 6 (Weeks 11-12): Polish & Hardening
- [ ] Adaptive retrain triggers for ML models
- [ ] Strategy research Jupyter notebooks
- [ ] SEBI reporting templates
- [ ] Performance dashboard documentation
- [ ] Security audit and credential rotation docs

---

## Files Referenced

### Key Implementation Files (Indian-Specific)
| File | Purpose |
|------|---------|
| `services/backend/src/oms/guards/algo_registry_validator.py` | SEBI algo_id validation |
| `services/worker/src/compliance/otr_calculator.py` | OTR monitoring |
| `services/backend/src/reporting/tax_computation.py` | Indian tax (STT/GST/STCG/LTCG) |
| `services/simulation/src/backtesting/transaction_costs.py` | Full Indian fee model |
| `packages/chetak-models/src/chetak_models/market_calendar.py` | NSE holidays & sessions |
| `services/backend/src/oms/execution/adapters/*.py` | 4 broker integrations |
| `services/backend/src/core/audit.py` | Immutable audit trail |
| `services/backend/src/oms/risk/margin_simulator.py` | SPAN-style margin |
| `services/backend/src/oms/guards/kill_switch.py` | Kill switch logic |
| `services/worker/src/ml/model_trainer.py` | XGBoost ML pipeline |
| `services/strategy-engine/src/ml/drift_monitor.py` | Live PSI drift detection |

### Key Documentation Files
| File | Purpose |
|------|---------|
| `CLAUDE.md` | Master context (400+ lines, patterns, gotchas) |
| `docs/TECHNICAL_SPEC.md` | Authoritative module reference (~800 lines) |
| `docs/DATA_FLOWS.md` | Inter-service communication reference |
| `docs/design/ML_MODULE_ARCHITECTURE.md` | ML pipeline design |
| `docs/design/SYSTEM_ARCHITECTURE.md` | 10-pod topology |
| `docs/workflows/go-live-checklist.md` | Daily operational procedures |
| `CONTRIBUTING.md` | Developer extension guides |
| `docs/broker-documentation/` | 4 broker endpoint catalogs |

---

*Report generated: 2026-02-22 | Audited by: Claude Code Agent*
*Next review: After Sprint 2 completion*
