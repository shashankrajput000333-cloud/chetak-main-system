import { DrawdownChart } from "./DrawdownChart";
import { useTearsheet } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { TearsheetData } from "./types";

/**
 * DrawdownWidget -- Wires useTearsheet() drawdown_series to DrawdownChart.
 */
export function DrawdownWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useTearsheet(strategyId);

  const tearsheet = data as TearsheetData | undefined;
  const chartData = tearsheet?.drawdown_series ?? [];

  return (
    <div className="p-3 h-full" data-testid="drawdown-widget">
      <DrawdownChart
        data={chartData}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
