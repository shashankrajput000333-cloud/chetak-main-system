import { useRef, useState, useEffect, useCallback, Suspense } from "react";
import { Responsive } from "react-grid-layout";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  RotateCcw,
  Wallet,
  ShieldAlert,
  LineChart,
  List,
  BarChart3,
  ClipboardList,
  Activity,
  TrendingUp,
  Globe,
  Clock,
} from "lucide-react";
import { tradingApi, strategiesApi, orchestratorApi } from "@/lib/api";
import { dashboardApi, type DashboardSummary } from "@/api/endpoints/dashboard";
import api from "@/api/client";
import type { Order, Position, Strategy } from "@/lib/types";
import { useLayoutPersist } from "@/hooks/useLayoutPersist";
import { useDashboardShortcuts } from "@/hooks/useDashboardShortcuts";
import { KpiStrip } from "@/components/trading/kpi-strip";
import { DensityToggle } from "@/components/layout/density-toggle";
import { AlgoOverview } from "./widgets/algo-overview";
import { WidgetShell } from "@/components/layout/widget-shell";
import { WidgetLibrary } from "./components/widget-library";
import { WorkspaceSelector } from "./components/workspace-selector";
import { widgetRegistry } from "./widget-registry";
import { PnlSummary } from "./widgets/pnl-summary";
import { StrategyCards } from "./widgets/strategy-cards";
import { RiskSummary } from "./widgets/risk-summary";
import { LiveChart } from "./widgets/live-chart";
import { PositionsWidget } from "./widgets/positions-widget";
import { OrdersWidget } from "./widgets/orders-widget";
import { EquityCurveHero } from "./widgets/equity-curve-hero";
import { ActivityFeed } from "./widgets/activity-feed";
import WatchlistPanel from "./components/WatchlistPanel";
import { MarketOverview } from "./widgets/market-overview";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

const DEFAULT_ACTIVE_WIDGETS = [
  "market-overview", "session-timer", "equity", "strategies", "pnl", "risk", "activity",
  "chart", "watchlist", "positions", "orders",
];

const WIDGET_ICONS: Record<string, typeof Wallet> = {
  equity: TrendingUp,
  pnl: Wallet,
  strategies: Activity,
  risk: ShieldAlert,
  chart: LineChart,
  watchlist: BarChart3,
  positions: BarChart3,
  orders: ClipboardList,
  activity: List,
  "market-overview": Globe,
  "session-timer": Clock,
};

export default function DashboardPage() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(1200);
  const { layouts, onLayoutChange, resetLayout, loadWorkspace, saveWorkspace } = useLayoutPersist();
  const [activeWidgets, setActiveWidgets] = useState(DEFAULT_ACTIVE_WIDGETS);

  // Dashboard keyboard shortcuts (Ctrl+1-4 workspaces, Ctrl+Shift+D density, Esc delink)
  useDashboardShortcuts(loadWorkspace);

  // Measure container width
  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new ResizeObserver((entries) => {
      if (entries[0]) setWidth(entries[0].contentRect.width);
    });
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, []);

  // Data queries
  const { data: ordersRes } = useQuery({
    queryKey: ["orders"],
    queryFn: () => tradingApi.listOrders(),
  });
  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });
  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });
  useQuery({
    queryKey: ["orchestrator-status"],
    queryFn: () => orchestratorApi.status(),
    refetchInterval: 5000,
  });
  const { data: killSwitch } = useQuery<{ active: boolean }>({
    queryKey: ["kill-switch"],
    queryFn: async () => (await api.get("/risk/kill-switch")).data,
    refetchInterval: 3000,
    staleTime: 2000,
  });
  // Dashboard summary — single API call for aggregate metrics
  const { data: summary } = useQuery<DashboardSummary>({
    queryKey: ["dashboard-summary"],
    queryFn: () => dashboardApi.getSummary(),
    staleTime: 10_000,
    refetchInterval: 15_000,
  });

  const orders: Order[] = ordersRes?.data ?? [];
  const positions: Position[] = positionsRes?.data ?? [];
  const strategies: Strategy[] = strategiesRes?.data ?? [];
  const killSwitchActive = killSwitch?.active ?? false;

  const totalPnl = summary?.total_pnl ?? positions.reduce((s, p) => s + (p.pnl ?? 0), 0);
  const realizedPnl = summary?.realized_pnl ?? 0;
  const unrealizedPnl = summary?.unrealized_pnl ?? 0;
  const maxDrawdownPct = summary?.max_drawdown_pct ?? 0;

  const handleAddWidget = useCallback((widgetId: string) => {
    setActiveWidgets((prev) =>
      prev.includes(widgetId) ? prev : [...prev, widgetId],
    );
  }, []);

  const handleRemoveWidget = useCallback((widgetId: string) => {
    setActiveWidgets((prev) => prev.filter((id) => id !== widgetId));
  }, []);

  /** Render a widget by key — inline for direct-prop widgets, Suspense for lazy */
  function renderWidget(key: string) {
    const def = widgetRegistry.get(key);
    const Icon = WIDGET_ICONS[key] ?? Activity;
    const title = def?.title ?? key;

    const inner = (() => {
      switch (key) {
        case "equity":
          return <EquityCurveHero />;
        case "pnl":
          return (
            <PnlSummary
              totalPnl={totalPnl}
              realizedPnl={realizedPnl}
              unrealizedPnl={unrealizedPnl}
              openPositions={positions.length}
            />
          );
        case "strategies":
          return <StrategyCards strategies={strategies} />;
        case "risk":
          return (
            <RiskSummary
              killSwitchActive={killSwitchActive}
              maxDrawdownPct={maxDrawdownPct}
              dailyOrderCount={orders.length}
            />
          );
        case "activity":
          return <ActivityFeed />;
        case "market-overview":
          return <MarketOverview />;
        case "chart":
          return <LiveChart />;
        case "watchlist":
          return <WatchlistPanel />;
        case "positions":
          return <PositionsWidget positions={positions} />;
        case "orders":
          return <OrdersWidget orders={orders} />;
        default: {
          // Unknown widget — try lazy from registry
          if (def) {
            const LazyComponent = def.component;
            return (
              <Suspense fallback={<Skeleton className="h-full w-full" />}>
                <LazyComponent />
              </Suspense>
            );
          }
          return <p className="text-sm text-muted-foreground">Unknown widget</p>;
        }
      }
    })();

    return (
      <WidgetShell
        title={title}
        icon={<Icon className="h-3.5 w-3.5" />}
        onRemove={() => handleRemoveWidget(key)}
      >
        {inner}
      </WidgetShell>
    );
  }

  return (
    <div className="space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Command Center</h1>
        <div className="flex items-center gap-2">
          <WorkspaceSelector
            onWorkspaceChange={loadWorkspace}
            onSaveCurrent={saveWorkspace}
          />
          <DensityToggle />
          <WidgetLibrary
            activeWidgets={activeWidgets}
            onAddWidget={handleAddWidget}
          />
          <Button variant="ghost" size="sm" onClick={resetLayout}>
            <RotateCcw className="mr-1 h-3.5 w-3.5" />
            Reset Layout
          </Button>
        </div>
      </div>

      {/* KPI Hero Strip */}
      <KpiStrip />

      {/* Algo Overview — strategy stats, signals, regime, system health */}
      <AlgoOverview />

      {/* Widget Grid — 24-column professional layout */}
      <div ref={containerRef}>
        {width > 0 && (
          <Responsive
            layouts={layouts}
            onLayoutChange={onLayoutChange}
            width={width}
            breakpoints={{ lg: 1200, md: 996, sm: 768 }}
            cols={{ lg: 24, md: 16, sm: 8 }}
            rowHeight={60}
            dragConfig={{ handle: ".drag-handle" }}
            margin={[8, 8]}
          >
            {activeWidgets.map((key) => (
              <div key={key}>{renderWidget(key)}</div>
            ))}
          </Responsive>
        )}
      </div>
    </div>
  );
}
