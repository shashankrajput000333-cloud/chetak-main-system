import { useQuery } from "@tanstack/react-query";
import { strategiesApi } from "@/api/endpoints/strategies";
import { useTradingStore } from "@/stores/trading.store";
import { useTab } from "@/hooks/use-tab";
import { TabType } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { OrdersGrid } from "@/components/data-grid/orders-grid";
import { SignalsGrid } from "@/components/data-grid/signals-grid";
import { StrategyTradeChart } from "@/components/charts/strategy-trade-chart";
import { StrategyInfoPanel } from "./components/strategy-info-panel";
import { StrategyMetricsPanel } from "./components/strategy-metrics-panel";
import { ArrowLeft, LineChart } from "lucide-react";

interface StrategyDetailPageProps {
  params?: Record<string, unknown>;
}

export default function StrategyDetailPage({ params }: StrategyDetailPageProps) {
  const strategyId = params?.strategyId as string;
  const { openTab } = useTab();

  const { data: strategy, isLoading } = useQuery({
    queryKey: ["strategy", strategyId],
    queryFn: () => strategiesApi.get(strategyId).then((r) => r.data),
    enabled: !!strategyId,
  });

  const orders = useTradingStore((s) => s.orders).filter((o) => o.strategy_id === strategyId);
  const signals = useTradingStore((s) => s.signals).filter((s) => s.strategy_id === strategyId);

  if (isLoading) {
    return <LoadingSkeleton rows={8} className="p-6" />;
  }

  if (!strategy) {
    return (
      <EmptyState
        icon={<LineChart size={32} />}
        title="Strategy not found"
        description="The strategy may have been deleted or the ID is invalid."
        action={
          <Button variant="outline" size="sm" onClick={() => openTab(TabType.Strategies)}>
            <ArrowLeft className="size-3.5" />
            Back to Strategies
          </Button>
        }
      />
    );
  }

  // Use first symbol for the chart; fall back if no symbols
  const chartSymbol = strategy.symbols[0] ?? "";
  const statusKey = strategy.is_active ? "running" : "stopped";

  return (
    <div className="flex flex-col h-full overflow-auto">
      {/* Header */}
      <div className="flex items-center gap-3 px-6 py-4 border-b border-[var(--color-border)]">
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => openTab(TabType.Strategies)}
          aria-label="Back to strategies"
        >
          <ArrowLeft className="size-4" />
        </Button>
        <span
          className={cn(
            "w-2 h-2 rounded-full shrink-0",
            statusKey === "running" ? "bg-[#00c853]" : "bg-[#4a4f6a]",
          )}
        />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          {strategy.name}
        </h1>
      </div>

      {/* Main content: two-column layout */}
      <div className="flex-1 p-6 space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
          {/* Left: Chart (3 cols) */}
          <div className="lg:col-span-3">
            {chartSymbol ? (
              <StrategyTradeChart symbol={chartSymbol} orders={orders} />
            ) : (
              <div className="flex items-center justify-center h-[400px] rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-1)]">
                <p className="text-sm text-[var(--color-text-muted)]">No symbol configured for chart</p>
              </div>
            )}
          </div>

          {/* Right: Info + Metrics (2 cols) */}
          <div className="lg:col-span-2 space-y-4">
            <StrategyInfoPanel strategy={strategy} />
            <StrategyMetricsPanel strategyId={strategyId} />
          </div>
        </div>

        {/* Bottom: Orders + Signals tabs */}
        <Tabs defaultValue="orders">
          <TabsList>
            <TabsTrigger value="orders">
              Orders ({orders.length})
            </TabsTrigger>
            <TabsTrigger value="signals">
              Signals ({signals.length})
            </TabsTrigger>
          </TabsList>
          <TabsContent value="orders" className="mt-3">
            {orders.length > 0 ? (
              <OrdersGrid orders={orders} />
            ) : (
              <EmptyState title="No orders" description="Orders from this strategy will appear here" />
            )}
          </TabsContent>
          <TabsContent value="signals" className="mt-3">
            {signals.length > 0 ? (
              <SignalsGrid signals={signals} />
            ) : (
              <EmptyState title="No signals" description="Signals from this strategy will appear here" />
            )}
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
