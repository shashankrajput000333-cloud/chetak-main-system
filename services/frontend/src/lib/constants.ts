/** NSE market hours in IST */
export const MARKET_OPEN_HOUR = 9;
export const MARKET_OPEN_MINUTE = 15;
export const MARKET_CLOSE_HOUR = 15;
export const MARKET_CLOSE_MINUTE = 30;

/** IST offset from UTC in milliseconds */
export const IST_OFFSET_MS = 5.5 * 60 * 60 * 1000;

/** SEBI constants */
export const SEBI_OTR_LIMIT = 50;

/** Market session status */
export type MarketSession = "pre-market" | "open" | "post-market" | "closed";

/** Get current market session based on IST time */
export function getMarketSession(now: Date = new Date()): MarketSession {
  const utcMinutes = now.getUTCHours() * 60 + now.getUTCMinutes();
  const istMinutes = utcMinutes + 330; // +5:30

  const open = MARKET_OPEN_HOUR * 60 + MARKET_OPEN_MINUTE;
  const close = MARKET_CLOSE_HOUR * 60 + MARKET_CLOSE_MINUTE;
  const preOpen = open - 15; // 09:00

  if (istMinutes >= preOpen && istMinutes < open) return "pre-market";
  if (istMinutes >= open && istMinutes < close) return "open";
  if (istMinutes >= close && istMinutes < close + 30) return "post-market";
  return "closed";
}

/** Seconds remaining until market close (IST 15:30), returns 0 if closed */
export function secondsToMarketClose(now: Date = new Date()): number {
  const utcMinutes = now.getUTCHours() * 60 + now.getUTCMinutes();
  const istMinutes = utcMinutes + 330;
  const closeMinutes = MARKET_CLOSE_HOUR * 60 + MARKET_CLOSE_MINUTE;

  if (istMinutes >= closeMinutes) return 0;
  const openMinutes = MARKET_OPEN_HOUR * 60 + MARKET_OPEN_MINUTE;
  if (istMinutes < openMinutes) return (closeMinutes - openMinutes) * 60;

  const remaining = (closeMinutes - istMinutes) * 60;
  const utcSeconds = now.getUTCSeconds();
  return Math.max(0, remaining - utcSeconds);
}

/** Navigation page definitions */
export interface NavItem {
  id: string;
  label: string;
  path: string;
  icon: string;
}

/** Sidebar navigation items — 13 screens */
export const NAV_ITEMS: NavItem[] = [
  { id: "dashboard", label: "Dashboard", path: "/", icon: "LayoutDashboard" },
  { id: "strategies", label: "Strategies", path: "/strategies", icon: "Brain" },
  { id: "pipeline", label: "Pipeline", path: "/pipeline", icon: "Workflow" },
  { id: "risk", label: "Risk", path: "/risk", icon: "Shield" },
  { id: "analytics", label: "Analytics", path: "/analytics", icon: "BarChart3" },
  { id: "ml", label: "ML Pipeline", path: "/ml", icon: "Cpu" },
  { id: "simulation", label: "Simulation", path: "/simulation", icon: "FlaskConical" },
  { id: "backoffice", label: "Back Office", path: "/backoffice", icon: "Building2" },
  { id: "brokers", label: "Brokers", path: "/brokers", icon: "Landmark" },
  { id: "builder", label: "Builder", path: "/builder", icon: "Wrench" },
  { id: "chat", label: "AI Chat", path: "/chat", icon: "MessageSquare" },
  { id: "settings", label: "Settings", path: "/settings", icon: "Settings" },
  { id: "activity", label: "Activity", path: "/activity", icon: "Activity" },
];

/** Regime labels and colors */
export const REGIME_CONFIG: Record<string, { label: string; color: string; bg: string }> = {
  TRENDING_UP: { label: "Trending Up", color: "#00c853", bg: "rgba(0, 200, 83, 0.15)" },
  TRENDING_DOWN: { label: "Trending Down", color: "#ff1744", bg: "rgba(255, 23, 68, 0.15)" },
  LOW_VOL: { label: "Low Vol", color: "#0ea5e9", bg: "rgba(14, 165, 233, 0.15)" },
  HIGH_VOL: { label: "High Vol", color: "#f59e0b", bg: "rgba(245, 158, 11, 0.15)" },
  CRISIS: { label: "Crisis", color: "#ff1744", bg: "rgba(255, 23, 68, 0.25)" },
  NORMAL: { label: "Normal", color: "#8888a0", bg: "rgba(136, 136, 160, 0.15)" },
};
