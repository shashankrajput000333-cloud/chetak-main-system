import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTradingStore } from "@/stores/trading.store";
import { dashboardApi } from "@/api/endpoints/dashboard";
import { tradingApi } from "@/api/endpoints/trading";
import { KPIStrip } from "@/components/monitoring/kpi-strip";
import { MarketStatus } from "@/components/monitoring/market-status";
import { EquityCurve } from "@/components/charts/equity-curve";
import { OrdersGrid } from "@/components/data-grid/orders-grid";
import { PositionsGrid } from "@/components/data-grid/positions-grid";
import { SignalsGrid } from "@/components/data-grid/signals-grid";
import { KPISkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// Mock equity curve data for initial render
const MOCK_EQUITY = Array.from({ length: 30 }, (_, i) => ({
  date: `Day ${i + 1}`,
  equity: 1000 + Math.random() * 200 - 50 + i * 5,
}));

export default function DashboardPage() {
  const orders = useTradingStore((s) => s.orders);
  const positions = useTradingStore((s) => s.positions);
  const signals = useTradingStore((s) => s.signals);
  const setOrders = useTradingStore((s) => s.setOrders);
  const setPositions = useTradingStore((s) => s.setPositions);

  const { data: summary, isLoading: summaryLoading } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => dashboardApi.getSummary().then((r) => r.data),
    refetchInterval: 5000,
  });

  // Fetch initial orders and positions
  const { data: fetchedOrders } = useQuery({
    queryKey: ["orders"],
    queryFn: () => tradingApi.getOrders().then((r) => r.data),
  });

  const { data: fetchedPositions } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.getPositions().then((r) => r.data),
  });

  useEffect(() => {
    if (fetchedOrders) setOrders(fetchedOrders);
  }, [fetchedOrders, setOrders]);

  useEffect(() => {
    if (fetchedPositions) setPositions(fetchedPositions);
  }, [fetchedPositions, setPositions]);

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">System Dashboard</h1>
        <MarketStatus />
      </div>

      {/* KPIs */}
      {summaryLoading ? (
        <KPISkeleton />
      ) : (
        <KPIStrip
          totalPnl={summary?.total_pnl ?? summary?.total_realized_pnl ?? 0}
          equity={summary?.equity ?? 0}
          marginUsed={summary?.margin_used ?? 0}
          activeStrategies={summary?.active_strategies ?? 0}
          positionsCount={summary?.total_positions ?? positions.length}
        />
      )}

      {/* Equity Curve */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium">Equity Curve</CardTitle>
        </CardHeader>
        <CardContent className="h-48">
          <EquityCurve data={MOCK_EQUITY} />
        </CardContent>
      </Card>

      {/* Two columns: Positions + Recent Signals */}
      <div className="grid grid-cols-2 gap-4">
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium">
              Open Positions ({positions.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            {positions.length === 0 ? (
              <EmptyState title="No open positions" description="Positions will appear when strategies generate trades" />
            ) : (
              <PositionsGrid positions={positions} />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium">
              Recent Signals ({signals.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            {signals.length === 0 ? (
              <EmptyState title="No signals yet" description="Signals appear when strategies evaluate market data" />
            ) : (
              <SignalsGrid signals={signals.slice(0, 20)} />
            )}
          </CardContent>
        </Card>
      </div>

      {/* Orders */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium">
            Today's Orders ({orders.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {orders.length === 0 ? (
            <EmptyState title="No orders today" description="Orders will appear as strategies execute trades" />
          ) : (
            <OrdersGrid orders={orders} />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
