import { useState, useCallback } from "react";
import type { ResponsiveLayouts } from "react-grid-layout";

const STORAGE_KEY = "chetak-dashboard-layout";
const WORKSPACES_KEY = "chetak-workspace-layouts";

/**
 * 24-column grid layout — professional trading terminal density.
 * Widget keys: pnl, strategies, risk, chart, watchlist, positions, orders, equity, activity
 */
const DEFAULT_LAYOUTS: ResponsiveLayouts = {
  lg: [
    // Row 0: Market Overview (left 18 cols) + Session Timer (right 6 cols)
    { i: "market-overview", x: 0, y: 0, w: 18, h: 2, minW: 12, minH: 2 },
    { i: "session-timer", x: 18, y: 0, w: 6, h: 2, minW: 4, minH: 2 },
    // Row 1: Equity curve hero (left 16 cols) + Strategies (right 8 cols)
    { i: "equity", x: 0, y: 2, w: 16, h: 5, minW: 8, minH: 3 },
    { i: "strategies", x: 16, y: 2, w: 8, h: 5, minW: 6, minH: 3 },
    // Row 2: P&L + Risk + Activity
    { i: "pnl", x: 0, y: 7, w: 6, h: 4, minW: 4, minH: 3 },
    { i: "risk", x: 6, y: 7, w: 6, h: 4, minW: 4, minH: 3 },
    { i: "activity", x: 12, y: 7, w: 12, h: 4, minW: 6, minH: 3 },
    // Row 3: Chart + Watchlist
    { i: "chart", x: 0, y: 11, w: 16, h: 6, minW: 8, minH: 4 },
    { i: "watchlist", x: 16, y: 11, w: 8, h: 6, minW: 5, minH: 4 },
    // Row 4: Positions + Orders
    { i: "positions", x: 0, y: 17, w: 12, h: 5, minW: 6, minH: 3 },
    { i: "orders", x: 12, y: 17, w: 12, h: 5, minW: 6, minH: 3 },
  ],
  md: [
    { i: "market-overview", x: 0, y: 0, w: 12, h: 2 },
    { i: "session-timer", x: 12, y: 0, w: 4, h: 2 },
    { i: "equity", x: 0, y: 2, w: 16, h: 5 },
    { i: "strategies", x: 0, y: 7, w: 16, h: 4 },
    { i: "pnl", x: 0, y: 11, w: 8, h: 4 },
    { i: "risk", x: 8, y: 11, w: 8, h: 4 },
    { i: "activity", x: 0, y: 15, w: 16, h: 4 },
    { i: "chart", x: 0, y: 19, w: 16, h: 6 },
    { i: "watchlist", x: 0, y: 25, w: 16, h: 4 },
    { i: "positions", x: 0, y: 29, w: 16, h: 5 },
    { i: "orders", x: 0, y: 34, w: 16, h: 5 },
  ],
  sm: [
    { i: "market-overview", x: 0, y: 0, w: 8, h: 2 },
    { i: "session-timer", x: 0, y: 2, w: 8, h: 2 },
    { i: "equity", x: 0, y: 4, w: 8, h: 4 },
    { i: "pnl", x: 0, y: 8, w: 8, h: 3 },
    { i: "risk", x: 0, y: 11, w: 8, h: 3 },
    { i: "strategies", x: 0, y: 14, w: 8, h: 4 },
    { i: "activity", x: 0, y: 18, w: 8, h: 4 },
    { i: "chart", x: 0, y: 22, w: 8, h: 5 },
    { i: "watchlist", x: 0, y: 27, w: 8, h: 4 },
    { i: "positions", x: 0, y: 31, w: 8, h: 5 },
    { i: "orders", x: 0, y: 36, w: 8, h: 5 },
  ],
};

/** Trading-focused: large chart + positions + orders, minimal analytics */
const TRADING_LAYOUTS: ResponsiveLayouts = {
  lg: [
    { i: "chart", x: 0, y: 0, w: 16, h: 8, minW: 8, minH: 4 },
    { i: "watchlist", x: 16, y: 0, w: 8, h: 4, minW: 5, minH: 3 },
    { i: "activity", x: 16, y: 4, w: 8, h: 4, minW: 6, minH: 3 },
    { i: "positions", x: 0, y: 8, w: 12, h: 5, minW: 6, minH: 3 },
    { i: "orders", x: 12, y: 8, w: 12, h: 5, minW: 6, minH: 3 },
    { i: "risk", x: 0, y: 13, w: 8, h: 3, minW: 4, minH: 3 },
    { i: "pnl", x: 8, y: 13, w: 8, h: 3, minW: 4, minH: 3 },
    { i: "strategies", x: 16, y: 13, w: 8, h: 3, minW: 6, minH: 3 },
    { i: "equity", x: 0, y: 16, w: 24, h: 4, minW: 8, minH: 3 },
  ],
  md: DEFAULT_LAYOUTS.md,
  sm: DEFAULT_LAYOUTS.sm,
};

/** Analytics-focused: equity curve hero + P&L + strategies, smaller chart */
const ANALYTICS_LAYOUTS: ResponsiveLayouts = {
  lg: [
    { i: "equity", x: 0, y: 0, w: 24, h: 6, minW: 8, minH: 3 },
    { i: "pnl", x: 0, y: 6, w: 8, h: 4, minW: 4, minH: 3 },
    { i: "risk", x: 8, y: 6, w: 8, h: 4, minW: 4, minH: 3 },
    { i: "strategies", x: 16, y: 6, w: 8, h: 4, minW: 6, minH: 3 },
    { i: "positions", x: 0, y: 10, w: 12, h: 5, minW: 6, minH: 3 },
    { i: "orders", x: 12, y: 10, w: 12, h: 5, minW: 6, minH: 3 },
    { i: "chart", x: 0, y: 15, w: 12, h: 5, minW: 8, minH: 4 },
    { i: "watchlist", x: 12, y: 15, w: 6, h: 5, minW: 5, minH: 4 },
    { i: "activity", x: 18, y: 15, w: 6, h: 5, minW: 6, minH: 3 },
    { i: "strategy-perf", x: 0, y: 20, w: 12, h: 5, minW: 8, minH: 3 },
    { i: "rolling-sharpe", x: 12, y: 20, w: 12, h: 5, minW: 8, minH: 3 },
    { i: "tod-heatmap", x: 0, y: 25, w: 8, h: 4, minW: 6, minH: 3 },
  ],
  md: DEFAULT_LAYOUTS.md,
  sm: DEFAULT_LAYOUTS.sm,
};

/** Compact: dense 3-row layout, everything visible at once */
const COMPACT_LAYOUTS: ResponsiveLayouts = {
  lg: [
    { i: "equity", x: 0, y: 0, w: 12, h: 4, minW: 8, minH: 3 },
    { i: "chart", x: 12, y: 0, w: 12, h: 4, minW: 8, minH: 3 },
    { i: "pnl", x: 0, y: 4, w: 6, h: 3, minW: 4, minH: 3 },
    { i: "risk", x: 6, y: 4, w: 6, h: 3, minW: 4, minH: 3 },
    { i: "strategies", x: 12, y: 4, w: 6, h: 3, minW: 6, minH: 3 },
    { i: "watchlist", x: 18, y: 4, w: 6, h: 3, minW: 5, minH: 3 },
    { i: "positions", x: 0, y: 7, w: 8, h: 4, minW: 6, minH: 3 },
    { i: "orders", x: 8, y: 7, w: 8, h: 4, minW: 6, minH: 3 },
    { i: "activity", x: 16, y: 7, w: 8, h: 4, minW: 6, minH: 3 },
  ],
  md: DEFAULT_LAYOUTS.md,
  sm: DEFAULT_LAYOUTS.sm,
};

const BUILTIN_PRESET_MAP: Record<string, ResponsiveLayouts> = {
  default: DEFAULT_LAYOUTS,
  trading: TRADING_LAYOUTS,
  analytics: ANALYTICS_LAYOUTS,
  compact: COMPACT_LAYOUTS,
};

export function useLayoutPersist() {
  const [layouts, setLayouts] = useState<ResponsiveLayouts>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return saved ? (JSON.parse(saved) as ResponsiveLayouts) : DEFAULT_LAYOUTS;
    } catch {
      return DEFAULT_LAYOUTS;
    }
  });

  const onLayoutChange = useCallback((_: unknown, allLayouts: ResponsiveLayouts) => {
    setLayouts(allLayouts);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(allLayouts));
    } catch {
      // storage full — silently ignore
    }
  }, []);

  const resetLayout = useCallback(() => {
    setLayouts(DEFAULT_LAYOUTS);
    localStorage.removeItem(STORAGE_KEY);
  }, []);

  /** Load a workspace layout (builtin preset or custom-saved) */
  const loadWorkspace = useCallback((name: string) => {
    const builtin = BUILTIN_PRESET_MAP[name];
    if (builtin) {
      setLayouts(builtin);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(builtin));
      return;
    }
    try {
      const allSaved = JSON.parse(localStorage.getItem(WORKSPACES_KEY) ?? "{}");
      const saved = allSaved[name];
      if (saved) {
        setLayouts(saved as ResponsiveLayouts);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(saved));
      }
    } catch {
      // corrupted — ignore
    }
  }, []);

  /** Save current layout under a custom workspace name */
  const saveWorkspace = useCallback((name: string) => {
    try {
      const allSaved = JSON.parse(localStorage.getItem(WORKSPACES_KEY) ?? "{}");
      allSaved[name] = layouts;
      localStorage.setItem(WORKSPACES_KEY, JSON.stringify(allSaved));
    } catch {
      // storage full — ignore
    }
  }, [layouts]);

  return { layouts, onLayoutChange, resetLayout, loadWorkspace, saveWorkspace };
}
