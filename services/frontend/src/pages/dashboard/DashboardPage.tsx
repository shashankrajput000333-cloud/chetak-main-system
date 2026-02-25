import { useRef, useState, useEffect } from "react";
import { Responsive } from "react-grid-layout";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { GripVertical, RotateCcw } from "lucide-react";
import { tradingApi, strategiesApi, orchestratorApi } from "@/lib/api";
import api from "@/api/client";
import type { Order, Position, Strategy } from "@/lib/types";
import { useLayoutPersist } from "@/hooks/useLayoutPersist";
import { PnlSummary } from "./widgets/pnl-summary";
import { StrategyCards } from "./widgets/strategy-cards";
import { RiskSummary } from "./widgets/risk-summary";
import { LiveChart } from "./widgets/live-chart";
import { PositionsWidget } from "./widgets/positions-widget";
import { OrdersWidget } from "./widgets/orders-widget";
import WatchlistPanel from "./components/WatchlistPanel";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

export default function DashboardPage() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(1200);
  const { layouts, onLayoutChange, resetLayout } = useLayoutPersist();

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

  const orders: Order[] = ordersRes?.data ?? [];
  const positions: Position[] = positionsRes?.data ?? [];
  const strategies: Strategy[] = strategiesRes?.data ?? [];
  const killSwitchActive = killSwitch?.active ?? false;

  const totalPnl = positions.reduce((s, p) => s + (p.pnl ?? 0), 0);
  const realizedPnl = totalPnl * 0.6; // approximation until API provides
  const unrealizedPnl = totalPnl * 0.4;
  const maxDrawdownPct = positions.length > 0
    ? Math.abs(Math.min(0, ...positions.map((p) => p.pnl ?? 0)) / Math.max(1, totalPnl + 100000)) * 100
    : 0;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <Button variant="ghost" size="sm" onClick={resetLayout}>
          <RotateCcw className="mr-1 h-3.5 w-3.5" />
          Reset Layout
        </Button>
      </div>

      <div ref={containerRef}>
        {width > 0 && (
          <Responsive
            layouts={layouts}
            onLayoutChange={onLayoutChange}
            width={width}
            breakpoints={{ lg: 1200, md: 996, sm: 768 }}
            cols={{ lg: 12, md: 10, sm: 6 }}
            rowHeight={80}
            dragConfig={{ handle: ".drag-handle" }}
            margin={[12, 12]}
          >
            <div key="pnl">
              <WidgetWrapper title="P&L">
                <PnlSummary
                  totalPnl={totalPnl}
                  realizedPnl={realizedPnl}
                  unrealizedPnl={unrealizedPnl}
                  openPositions={positions.length}
                />
              </WidgetWrapper>
            </div>
            <div key="strategies">
              <WidgetWrapper title="Strategies">
                <StrategyCards strategies={strategies} />
              </WidgetWrapper>
            </div>
            <div key="risk">
              <WidgetWrapper title="Risk">
                <RiskSummary
                  killSwitchActive={killSwitchActive}
                  maxDrawdownPct={maxDrawdownPct}
                  dailyOrderCount={orders.length}
                />
              </WidgetWrapper>
            </div>
            <div key="chart">
              <WidgetWrapper title="Chart">
                <LiveChart />
              </WidgetWrapper>
            </div>
            <div key="watchlist">
              <WidgetWrapper title="Watchlist">
                <WatchlistPanel />
              </WidgetWrapper>
            </div>
            <div key="positions">
              <WidgetWrapper title="Positions">
                <PositionsWidget positions={positions} />
              </WidgetWrapper>
            </div>
            <div key="orders">
              <WidgetWrapper title="Orders">
                <OrdersWidget orders={orders} />
              </WidgetWrapper>
            </div>
          </Responsive>
        )}
      </div>
    </div>
  );
}

function WidgetWrapper({ children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="relative h-full group">
      <div className="drag-handle absolute left-1 top-1 z-10 cursor-grab rounded p-0.5 text-muted-foreground opacity-0 transition-opacity hover:bg-muted group-hover:opacity-100">
        <GripVertical className="h-3.5 w-3.5" />
      </div>
      {children}
    </div>
  );
}
