import { useState, useCallback } from "react";
import type { ResponsiveLayouts } from "react-grid-layout";

const STORAGE_KEY = "chetak-dashboard-layout";

const DEFAULT_LAYOUTS: ResponsiveLayouts = {
  lg: [
    { i: "pnl", x: 0, y: 0, w: 4, h: 3, minW: 3, minH: 2 },
    { i: "strategies", x: 4, y: 0, w: 5, h: 3, minW: 3, minH: 2 },
    { i: "risk", x: 9, y: 0, w: 3, h: 3, minW: 2, minH: 2 },
    { i: "chart", x: 0, y: 3, w: 8, h: 5, minW: 4, minH: 3 },
    { i: "watchlist", x: 8, y: 3, w: 4, h: 5, minW: 3, minH: 3 },
    { i: "positions", x: 0, y: 8, w: 6, h: 4, minW: 4, minH: 3 },
    { i: "orders", x: 6, y: 8, w: 6, h: 4, minW: 4, minH: 3 },
  ],
  md: [
    { i: "pnl", x: 0, y: 0, w: 5, h: 3 },
    { i: "strategies", x: 5, y: 0, w: 5, h: 3 },
    { i: "risk", x: 0, y: 3, w: 10, h: 2 },
    { i: "chart", x: 0, y: 5, w: 10, h: 5 },
    { i: "watchlist", x: 0, y: 10, w: 10, h: 4 },
    { i: "positions", x: 0, y: 14, w: 10, h: 4 },
    { i: "orders", x: 0, y: 18, w: 10, h: 4 },
  ],
  sm: [
    { i: "pnl", x: 0, y: 0, w: 6, h: 3 },
    { i: "risk", x: 0, y: 3, w: 6, h: 2 },
    { i: "strategies", x: 0, y: 5, w: 6, h: 3 },
    { i: "chart", x: 0, y: 8, w: 6, h: 5 },
    { i: "watchlist", x: 0, y: 13, w: 6, h: 4 },
    { i: "positions", x: 0, y: 17, w: 6, h: 4 },
    { i: "orders", x: 0, y: 21, w: 6, h: 4 },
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
