import { useState, useCallback } from "react";
import type { ResponsiveLayouts } from "react-grid-layout";

const STORAGE_KEY = "chetak-dashboard-layout";

/**
 * 24-column grid layout — professional trading terminal density.
 * Widget keys: pnl, strategies, risk, chart, watchlist, positions, orders, equity, activity
 */
const DEFAULT_LAYOUTS: ResponsiveLayouts = {
  lg: [
    // Row 1: Equity curve hero (left 16 cols) + Strategies (right 8 cols)
    { i: "equity", x: 0, y: 0, w: 16, h: 5, minW: 8, minH: 3 },
    { i: "strategies", x: 16, y: 0, w: 8, h: 5, minW: 6, minH: 3 },
    // Row 2: P&L + Risk + Activity
    { i: "pnl", x: 0, y: 5, w: 6, h: 4, minW: 4, minH: 3 },
    { i: "risk", x: 6, y: 5, w: 6, h: 4, minW: 4, minH: 3 },
    { i: "activity", x: 12, y: 5, w: 12, h: 4, minW: 6, minH: 3 },
    // Row 3: Chart + Watchlist
    { i: "chart", x: 0, y: 9, w: 16, h: 6, minW: 8, minH: 4 },
    { i: "watchlist", x: 16, y: 9, w: 8, h: 6, minW: 5, minH: 4 },
    // Row 4: Positions + Orders
    { i: "positions", x: 0, y: 15, w: 12, h: 5, minW: 6, minH: 3 },
    { i: "orders", x: 12, y: 15, w: 12, h: 5, minW: 6, minH: 3 },
  ],
  md: [
    { i: "equity", x: 0, y: 0, w: 16, h: 5 },
    { i: "strategies", x: 0, y: 5, w: 16, h: 4 },
    { i: "pnl", x: 0, y: 9, w: 8, h: 4 },
    { i: "risk", x: 8, y: 9, w: 8, h: 4 },
    { i: "activity", x: 0, y: 13, w: 16, h: 4 },
    { i: "chart", x: 0, y: 17, w: 16, h: 6 },
    { i: "watchlist", x: 0, y: 23, w: 16, h: 4 },
    { i: "positions", x: 0, y: 27, w: 16, h: 5 },
    { i: "orders", x: 0, y: 32, w: 16, h: 5 },
  ],
  sm: [
    { i: "equity", x: 0, y: 0, w: 8, h: 4 },
    { i: "pnl", x: 0, y: 4, w: 8, h: 3 },
    { i: "risk", x: 0, y: 7, w: 8, h: 3 },
    { i: "strategies", x: 0, y: 10, w: 8, h: 4 },
    { i: "activity", x: 0, y: 14, w: 8, h: 4 },
    { i: "chart", x: 0, y: 18, w: 8, h: 5 },
    { i: "watchlist", x: 0, y: 23, w: 8, h: 4 },
    { i: "positions", x: 0, y: 27, w: 8, h: 5 },
    { i: "orders", x: 0, y: 32, w: 8, h: 5 },
  ],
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

  return { layouts, onLayoutChange, resetLayout };
}
