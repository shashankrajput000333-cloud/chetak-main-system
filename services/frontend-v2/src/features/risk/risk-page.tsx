import { useQuery } from "@tanstack/react-query";
import { riskApi } from "@/api/endpoints/risk";
import { Skeleton } from "@/components/ui/skeleton";
import { formatISTTime } from "@/lib/formatters";
import { KillSwitchPanel } from "./components/kill-switch-panel";
import { DailyLossPanel } from "./components/daily-loss-panel";
import { OTRGauge } from "./components/otr-gauge";
import { VaRDisplay } from "./components/var-display";
import { ConcentrationChart } from "./components/concentration-chart";
import { CorrelationTable } from "./components/correlation-table";

function PageSkeleton() {
  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center justify-between">
        <Skeleton className="h-7 w-40" />
        <Skeleton className="h-5 w-32" />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
        <Skeleton className="h-64" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Skeleton className="h-72" />
        <Skeleton className="h-72" />
      </div>
      <Skeleton className="h-56" />
    </div>
  );
}

export default function RiskPage() {
  const { data: metrics, isLoading, dataUpdatedAt } = useQuery({
    queryKey: ["risk-metrics"],
    queryFn: () => riskApi.getRiskMetrics().then((r) => r.data),
    refetchInterval: 5000,
  });

  if (isLoading) {
    return <PageSkeleton />;
  }

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          Risk Monitor
        </h1>
        {dataUpdatedAt > 0 && (
          <span className="text-xs text-[var(--color-text-muted)]">
            Last refresh: {formatISTTime(dataUpdatedAt)}
          </span>
        )}
      </div>

      {/* Top row: Kill Switch | Daily Loss | OTR */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <KillSwitchPanel />
        {metrics && <DailyLossPanel metrics={metrics} />}
        {metrics && <OTRGauge metrics={metrics} />}
      </div>

      {/* Middle row: VaR | Concentration */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <VaRDisplay />
        <ConcentrationChart />
      </div>

      {/* Bottom row: Correlations (full width) */}
      <CorrelationTable />
    </div>
  );
}
