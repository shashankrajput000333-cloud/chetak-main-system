/** Market hours in IST (UTC+5:30) */
export const MARKET_OPEN_HOUR = 9;
export const MARKET_OPEN_MINUTE = 15;
export const MARKET_CLOSE_HOUR = 15;
export const MARKET_CLOSE_MINUTE = 30;
export const MARKET_PRE_OPEN_HOUR = 9;
export const MARKET_PRE_OPEN_MINUTE = 0;

/** Timeframes for OHLCV chart selectors */
export const TIMEFRAMES = [
  { label: "1m", value: "1m" },
  { label: "5m", value: "5m" },
  { label: "15m", value: "15m" },
  { label: "1h", value: "1h" },
  { label: "1D", value: "daily" },
] as const;

/** Trading color palette */
export const COLORS = {
  profit: "#00c853",
  profitBg: "rgba(0, 200, 83, 0.08)",
  loss: "#ff1744",
  lossBg: "rgba(255, 23, 68, 0.08)",
  accent: "#6366f1",
  accentHover: "#818cf8",
  border: "#2a2a38",
  bgPrimary: "#0a0a0f",
  bgCard: "#111118",
  bgHover: "#1a1a24",
  textPrimary: "#e4e4ec",
  textSecondary: "#a0a0b0",
  textMuted: "#606070",
} as const;

/** Dashboard widget keys */
export const WIDGET_KEYS = {
  PNL: "pnl",
  STRATEGIES: "strategies",
  RISK: "risk",
  CHART: "chart",
  WATCHLIST: "watchlist",
  POSITIONS: "positions",
  ORDERS: "orders",
  MARKET: "market",
} as const;

/** Kill switch polling interval */
export const KILL_SWITCH_POLL_MS = 3000;
