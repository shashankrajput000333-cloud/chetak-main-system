# Alpha Pyramid v7 — Research Archive

> Raw research outputs from 7 parallel agents used to design the comprehensive Alpha Generation Pyramid.
> These files are INPUT to the v7 plan document, not the plan itself.

## Research Files

| File | Source | Size | Content |
|------|--------|------|---------|
| `opus-institutional-codebase.txt` | Opus Agent (codebase-aware) | 186KB | Institutional quant practices mapped to Chetak codebase. Capital threshold table. What hurts at small scale. |
| `opus-institutional-research.txt` | Opus Agent (research) | 49KB | Alpha combination (IC-weighted, Ridge, BMA), portfolio optimization (BL/HRP), alpha decay formulas, cross-asset signals (GIFT Nifty 0.85+ corr), factor models for India, stress scenarios (COVID/demonetization/IL&FS) |
| `opus-system-integration.txt` | Opus Agent (integration) | 353KB | 10 institutional components mapped to exact file paths in Chetak. Data flows, wiring, synchronization issues, dependency order. |
| `opus-api-redesign.txt` | Opus Agent (API) | 265KB | 16 new endpoints in `/alpha` module. Full Pydantic schemas. 4 WebSocket channels. Redis key allocation. Module boundary analysis. |
| `perplexity-feature-store.txt` | Perplexity Research | 65KB | Multi-TF feature store architecture. Cross-sectional modeling. Order flow reconstruction. Walk-forward retraining. |
| `perplexity-alpha-combination.txt` | Perplexity Research | 76KB | Alpha stacking meta-models. Portfolio construction. Cross-asset features for NSE. Factor risk monitoring. Pipeline synchronization. |
| `perplexity-api-design.txt` | Perplexity Research | 101KB | REST API + WebSocket design for institutional quant dashboards. JSON schemas. UI component specs. |

## Key Findings Across All Sources

### All 7 Sources Agree On:
1. **Alpha Combination > Monolithic** — 6 sub-models + meta-model, not 1 model with 126 features
2. **Capital threshold matters** — Most techniques hurt at ₹10K, become useful at ₹10L+
3. **Portfolio optimization needed** — PyPortfolioOpt (HRP/BL) already installed but orphaned
4. **New `/alpha` API module** — 16 endpoints, don't restructure existing modules
5. **Phase 0 required** — Make system profitable at ₹10K BEFORE adding complexity

### Capital Scaling Roadmap (convergent finding):
- ₹10K-50K: Phase 0 (cost awareness, earnings filter, VIX overlay, 2-3 strategies max)
- ₹50K-2L: Phase 1 (multi-TF features, regularization)
- ₹2L-10L: Phase 2-3 (universe model, alt data, cross-asset, portfolio optimizer)
- ₹10L+: Phase 4-5 (feature store, alpha combination, adaptive execution)
- All: Phase 6 (verification, wiring audit)

## Date: 2026-03-18
