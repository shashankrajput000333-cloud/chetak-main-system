# UI Polish & Perplexity Research Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement Perplexity research recommendations — color system, price flash, Indian market widgets, algo visualizations, performance optimizations.

**Architecture:** CSS variable changes for color system, new hooks for animations, new widget components registered in widget-registry + wired into layouts.

**Tech Stack:** React 19, Tailwind CSS v4, shadcn/ui, recharts, motion, Zustand 5, react-window.

**Design Reference:** `docs/plans/perplexity-ui-research.md`

---

### Task 1: Color System — Off-black + reduced white + low-alpha states
**Files:** Modify `services/frontend/src/styles/globals.css`

### Task 2: Price Flash Hook + Animation
**Files:** Create `services/frontend/src/hooks/usePriceFlash.ts`

### Task 3: Colorblind Palette Support
**Files:** Modify `services/frontend/src/styles/globals.css`

### Task 4: Price Flash integration into Market Overview
**Files:** Modify `services/frontend/src/pages/dashboard/widgets/market-overview.tsx`

### Task 5: requestAnimationFrame Tick Batching
**Files:** Modify `services/frontend/src/api/websocket.ts`, Modify `services/frontend/src/stores/marketStore.ts`

### Task 6: Run tests + commit
**Files:** None — verification only
