/** NSE market hours in IST */
export const MARKET_OPEN_HOUR = 9;
export const MARKET_OPEN_MINUTE = 15;
export const MARKET_CLOSE_HOUR = 15;
export const MARKET_CLOSE_MINUTE = 30;

/** IST offset from UTC in milliseconds */
export const IST_OFFSET_MS = 5.5 * 60 * 60 * 1000;

/** SEBI constants */
export const SEBI_OTR_LIMIT = 50;

/** Tab types — each maps to a lazy-loaded page component */
export enum TabType {
  Dashboard = "dashboard",
  Strategies = "strategies",
  StrategyDetail = "strategy-detail",
  Risk = "risk",
  Activity = "activity",
  Analytics = "analytics",
  Journal = "journal",
  Simulation = "simulation",
  Options = "options",
  MonteCarlo = "monte-carlo",
  WalkForward = "walk-forward",
  ML = "ml",
  Intelligence = "intelligence",
  Chat = "chat",
  Brokers = "brokers",
  Orchestrator = "orchestrator",
  Reports = "reports",
  Audit = "audit",
  AlphaPyramid = "alpha-pyramid",
  Settings = "settings",
}

/** Tab metadata for command palette and tab creation */
export const TAB_REGISTRY: Record<TabType, { label: string; icon: string; closeable: boolean }> = {
  [TabType.Dashboard]: { label: "Dashboard", icon: "LayoutDashboard", closeable: false },
  [TabType.Strategies]: { label: "Strategies", icon: "Brain", closeable: true },
  [TabType.StrategyDetail]: { label: "Strategy", icon: "LineChart", closeable: true },
  [TabType.Risk]: { label: "Risk", icon: "ShieldAlert", closeable: true },
  [TabType.Activity]: { label: "Activity", icon: "Activity", closeable: true },
  [TabType.Analytics]: { label: "Analytics", icon: "BarChart3", closeable: true },
  [TabType.Journal]: { label: "Journal", icon: "BookOpen", closeable: true },
  [TabType.Simulation]: { label: "Simulation", icon: "FlaskConical", closeable: true },
  [TabType.Options]: { label: "Options", icon: "Grid3x3", closeable: true },
  [TabType.MonteCarlo]: { label: "Monte Carlo", icon: "Dice5", closeable: true },
  [TabType.WalkForward]: { label: "Walk Forward", icon: "ArrowRightLeft", closeable: true },
  [TabType.ML]: { label: "ML Pipeline", icon: "Cpu", closeable: true },
  [TabType.Intelligence]: { label: "Intelligence", icon: "Lightbulb", closeable: true },
  [TabType.Chat]: { label: "AI Chat", icon: "MessageSquare", closeable: true },
  [TabType.Brokers]: { label: "Brokers", icon: "Building2", closeable: true },
  [TabType.Orchestrator]: { label: "Orchestrator", icon: "Play", closeable: true },
  [TabType.Reports]: { label: "Reports", icon: "FileText", closeable: true },
  [TabType.Audit]: { label: "Audit Log", icon: "ScrollText", closeable: true },
  [TabType.AlphaPyramid]: { label: "Alpha Pyramid", icon: "Pyramid", closeable: true },
  [TabType.Settings]: { label: "Settings", icon: "Settings", closeable: true },
};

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
