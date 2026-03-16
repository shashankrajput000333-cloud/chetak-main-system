/**
 * Widget Registry — central map of all available dashboard widgets.
 * Each widget has metadata for the library panel + lazy-loaded component.
 */
import { lazy, type ComponentType, type LazyExoticComponent } from "react";
import type { LucideIcon } from "lucide-react";
import {
  TrendingUp,
  Wallet,
  ShieldAlert,
  LineChart,
  List,
  BarChart3,
  BarChart2,
  ClipboardList,
  Activity,
  Zap,
  Clock,
  Timer,
  Gauge,
  CalendarDays,
  Globe,
} from "lucide-react";

export type WidgetCategory = "overview" | "trading" | "analytics" | "risk" | "market";

export interface WidgetDefinition {
  id: string;
  title: string;
  icon: LucideIcon;
  category: WidgetCategory;
  defaultSize: { w: number; h: number };
  minSize: { w: number; h: number };
  supportsLinking: boolean;
  component: LazyExoticComponent<ComponentType>;
}

export const widgetRegistry = new Map<string, WidgetDefinition>([
  [
    "equity",
    {
      id: "equity",
      title: "Equity Curve",
      icon: TrendingUp,
      category: "analytics",
      defaultSize: { w: 16, h: 5 },
      minSize: { w: 8, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/equity-curve-hero").then((m) => ({
          default: m.EquityCurveHero,
        })),
      ),
    },
  ],
  [
    "pnl",
    {
      id: "pnl",
      title: "P&L Summary",
      icon: Wallet,
      category: "overview",
      defaultSize: { w: 6, h: 4 },
      minSize: { w: 4, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/pnl-summary-standalone").then((m) => ({
          default: m.PnlSummaryStandalone,
        })),
      ),
    },
  ],
  [
    "strategies",
    {
      id: "strategies",
      title: "Strategies",
      icon: Activity,
      category: "trading",
      defaultSize: { w: 8, h: 5 },
      minSize: { w: 6, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/strategy-cards-standalone").then((m) => ({
          default: m.StrategyCardsStandalone,
        })),
      ),
    },
  ],
  [
    "risk",
    {
      id: "risk",
      title: "Risk Summary",
      icon: ShieldAlert,
      category: "risk",
      defaultSize: { w: 6, h: 4 },
      minSize: { w: 4, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/risk-summary-standalone").then((m) => ({
          default: m.RiskSummaryStandalone,
        })),
      ),
    },
  ],
  [
    "chart",
    {
      id: "chart",
      title: "Live Chart",
      icon: LineChart,
      category: "market",
      defaultSize: { w: 16, h: 6 },
      minSize: { w: 8, h: 4 },
      supportsLinking: true,
      component: lazy(() =>
        import("./widgets/live-chart").then((m) => ({
          default: m.LiveChart,
        })),
      ),
    },
  ],
  [
    "watchlist",
    {
      id: "watchlist",
      title: "Watchlist",
      icon: BarChart3,
      category: "market",
      defaultSize: { w: 8, h: 6 },
      minSize: { w: 5, h: 4 },
      supportsLinking: true,
      component: lazy(() => import("./components/WatchlistPanel")),
    },
  ],
  [
    "positions",
    {
      id: "positions",
      title: "Positions",
      icon: BarChart3,
      category: "trading",
      defaultSize: { w: 12, h: 5 },
      minSize: { w: 6, h: 3 },
      supportsLinking: true,
      component: lazy(() =>
        import("./widgets/positions-widget-standalone").then((m) => ({
          default: m.PositionsWidgetStandalone,
        })),
      ),
    },
  ],
  [
    "orders",
    {
      id: "orders",
      title: "Orders",
      icon: ClipboardList,
      category: "trading",
      defaultSize: { w: 12, h: 5 },
      minSize: { w: 6, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/orders-widget-standalone").then((m) => ({
          default: m.OrdersWidgetStandalone,
        })),
      ),
    },
  ],
  [
    "activity",
    {
      id: "activity",
      title: "Activity Feed",
      icon: List,
      category: "overview",
      defaultSize: { w: 12, h: 4 },
      minSize: { w: 6, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/activity-feed").then((m) => ({
          default: m.ActivityFeed,
        })),
      ),
    },
  ],
  [
    "signals",
    {
      id: "signals",
      title: "Signal Feed",
      icon: Zap,
      category: "analytics",
      defaultSize: { w: 12, h: 5 },
      minSize: { w: 6, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/signal-feed").then((m) => ({
          default: m.SignalFeed,
        })),
      ),
    },
  ],
  [
    "session-timer",
    {
      id: "session-timer",
      title: "Market Session",
      icon: Clock,
      category: "market",
      defaultSize: { w: 6, h: 2 },
      minSize: { w: 4, h: 2 },
      supportsLinking: false,
      component: lazy(() =>
        import("../../components/trading/market-session-timer").then((m) => ({
          default: m.MarketSessionTimer,
        })),
      ),
    },
  ],
  [
    "margin-gauge",
    {
      id: "margin-gauge",
      title: "Margin Gauge",
      icon: Gauge,
      category: "risk",
      defaultSize: { w: 6, h: 3 },
      minSize: { w: 4, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        Promise.all([
          import("../../components/trading/margin-gauge"),
          import("@tanstack/react-query"),
          import("../../api/endpoints/reporting"),
        ]).then(([m, rq, rep]) => ({
          default: () => {
            const { data } = rq.useQuery({
              queryKey: ["reports-margin"],
              queryFn: () => rep.reportingApi.getMargin(),
              staleTime: 30_000,
            });
            const snapshots = data?.snapshots ?? [];
            const latest = snapshots.length > 0 ? snapshots[snapshots.length - 1] : null;
            return m.MarginGauge({
              used: latest?.used_margin ?? 0,
              total: latest ? latest.used_margin + latest.available_margin : 2_000_000,
            });
          },
        })),
      ),
    },
  ],
  [
    "pnl-calendar",
    {
      id: "pnl-calendar",
      title: "P&L Calendar",
      icon: CalendarDays,
      category: "analytics",
      defaultSize: { w: 12, h: 4 },
      minSize: { w: 8, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/pnl-calendar").then((m) => ({
          default: m.PnlCalendar,
        })),
      ),
    },
  ],
  [
    "market-overview",
    {
      id: "market-overview",
      title: "Market Overview",
      icon: Globe,
      category: "market",
      defaultSize: { w: 24, h: 2 },
      minSize: { w: 12, h: 2 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/market-overview").then((m) => ({
          default: m.MarketOverview,
        })),
      ),
    },
  ],
  [
    "strategy-perf",
    {
      id: "strategy-perf",
      title: "Strategy Performance",
      icon: BarChart2,
      category: "analytics",
      defaultSize: { w: 12, h: 5 },
      minSize: { w: 8, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/strategy-performance").then((m) => ({
          default: m.StrategyPerformance,
        })),
      ),
    },
  ],
  [
    "rolling-sharpe",
    {
      id: "rolling-sharpe",
      title: "Rolling Sharpe",
      icon: TrendingUp,
      category: "analytics",
      defaultSize: { w: 12, h: 5 },
      minSize: { w: 8, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/rolling-sharpe").then((m) => ({
          default: m.RollingSharpe,
        })),
      ),
    },
  ],
  [
    "tod-heatmap",
    {
      id: "tod-heatmap",
      title: "Time-of-Day P&L",
      icon: Timer,
      category: "analytics",
      defaultSize: { w: 8, h: 4 },
      minSize: { w: 6, h: 3 },
      supportsLinking: false,
      component: lazy(() =>
        import("./widgets/tod-heatmap").then((m) => ({
          default: m.TodHeatmap,
        })),
      ),
    },
  ],
]);

export function getWidgetsByCategory(): Map<WidgetCategory, WidgetDefinition[]> {
  const grouped = new Map<WidgetCategory, WidgetDefinition[]>();
  for (const widget of widgetRegistry.values()) {
    const list = grouped.get(widget.category) ?? [];
    list.push(widget);
    grouped.set(widget.category, list);
  }
  return grouped;
}

export const CATEGORY_LABELS: Record<WidgetCategory, string> = {
  overview: "Overview",
  trading: "Trading",
  analytics: "Analytics",
  risk: "Risk",
  market: "Market Data",
};
