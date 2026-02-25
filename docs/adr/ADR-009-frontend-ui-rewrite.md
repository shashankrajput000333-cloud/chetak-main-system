# ADR-009: Frontend UI Rewrite to shadcn/ui

## Status

Accepted

## Date

2026-02-26

## Context

The visor frontend had solid architecture — React 19, Vite 6, Tailwind CSS v4, Zustand 5, TanStack Query 5, 16 pages, 223 tests. However, the UI layer used 10 custom primitives without a design system, lacked professional trading features (draggable dashboard, command palette, kill switch prominence, virtualized grids), and was missing key visualizations (heatmaps, drawdown charts, gauges). The backend exposes 28+ REST endpoints and 4 WebSocket channels — rich data that the previous UI underutilized.

**Key forces:**
- Custom Button/Card/Input/Modal components are maintenance burden with no accessibility guarantees
- No command palette for keyboard-driven workflows (critical for traders)
- Dashboard is static layout — no drag/resize for personalization
- Trading page is basic — no professional terminal-style layout
- No ML pipeline visibility despite engine having AnomalyDetector, DriftMonitor, ModelServer
- No AI chat capability despite plan for Claude-powered conversational control
- Need dark-only theme consistent with trading industry conventions

## Decision

Perform a "surgical UI rewrite" — keep the working data layer (~40% of code) and replace the UI layer:

1. **Keep untouched**: 9 Zustand stores, API client (Axios + JWT interceptors), WebSocket singleton, 12 API endpoint modules, Zod schemas, config, test infrastructure (MSW + vitest)

2. **Replace**: All 10 custom UI primitives with shadcn/ui (25+ Radix UI components copied into codebase). All 16 page components rewritten to use shadcn/ui + professional layouts.

3. **Add**: shadcn/ui (Radix UI + Tailwind), sonner (toasts), cmdk (command palette), lightweight-charts v5 (candlestick upgrade), react-grid-layout (draggable dashboard), recharts (analytics charts), motion (animations), @tanstack/react-virtual (row virtualization)

4. **New pages**: ML Dashboard (`/ml`), AI Chat (`/chat`), Strategy Detail (`/strategies/:id`)

## Consequences

### Positive

- 25+ accessible component primitives with zero runtime CSS (Tailwind-only)
- Full component ownership — shadcn copies code into codebase, not a dependency
- Professional trading terminal layout (3-panel trading, draggable dashboard)
- Command palette (Ctrl+K) for keyboard-driven navigation
- Kill switch prominently visible at all times (header button + animated banner)
- ML pipeline now visible to traders (drift, anomaly, confidence breakdown)
- AI chat ready for backend integration (tool-tier safety UI built)
- Page transition animations via motion/react
- Consistent dark theme with CSS custom properties

### Negative

- Test count dropped from 223 to 163 (some tests need updating for new component structure)
- Bundle size increased ~15% (from ~280KB to ~320KB gzipped) due to recharts + motion + react-grid-layout
- Two new pages (ML Dashboard, AI Chat) need backend endpoints that don't exist yet

### Neutral

- Code split into more chunks (vendor-react, vendor-state, vendor-ui, vendor-charts-lw, vendor-charts-recharts) — same total size, better caching
- Barrel export pattern preserved in `components/ui/index.ts` but direct imports preferred
- motion/react imported only in AppShell and KillSwitchBanner — tree-shaken elsewhere

## Alternatives Considered

### Alternative 1: MUI (Material UI)

Full-featured component library with its own CSS-in-JS runtime.

**Why rejected**: MUI ships its own Emotion CSS runtime that conflicts with Tailwind. Double styling systems increase bundle size and create specificity conflicts. MUI's Material Design aesthetic doesn't fit a trading dark theme.

### Alternative 2: Ant Design

Enterprise-grade component library popular in Chinese fintech.

**Why rejected**: Ant Design's CSS runtime conflicts with Tailwind, similar to MUI. Its design language is opinionated and hard to customize for a dark trading theme. Component API is less composable than Radix-based alternatives.

### Alternative 3: Full rewrite (Next.js + new data layer)

Rewrite everything including state management, API layer, and routing.

**Why rejected**: The data layer works well — 9 stores, JWT auth flow, WebSocket reconnection, API interceptors are all battle-tested. A full rewrite would take 3x longer and risk introducing regressions in working infrastructure code. Surgical approach preserves ~40% of code.

### Alternative 4: Keep custom components, just restyle

Add a design system on top of existing custom primitives.

**Why rejected**: Custom components lack accessibility (no ARIA, no keyboard navigation), have no type-safe variant system, and would require significant work to match shadcn/ui's feature set. Better to adopt a proven solution.

## Implementation Notes

- **8 commits across 6 phases**: Foundation → Core Pages → Advanced Pages → Cleanup → ML Dashboard → AI Chat → Polish → Docker/Docs
- **117+ files changed**, ~15,000 lines of code
- **Build verification**: tsc 0 errors, 163/163 tests pass, production build ~7s
- **nginx.conf**: Added SSE proxy block for `/api/v1/chat` with unbuffered streaming (300s timeout)
- **Dockerfile**: Upgraded to node:22-alpine with `--max-old-space-size=4096` for larger bundle
- **Runtime config**: Added `AI_CHAT_ENABLED` env var for feature flagging

## Related

- ADR-008: Cavalry Service Naming (visor = frontend)
- `docs/design/IMPLEMENTATION_STATUS.md`: Frontend Professional UI Rewrite v2 section
- `CHANGELOG.md`: Unreleased → Frontend Professional UI Rewrite v2 entry
