import { CumulativeReturns } from "./CumulativeReturns";
import { useTearsheet } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { TearsheetData } from "./types";

/**
 * CumulativeReturnsWidget -- Wires useTearsheet() to CumulativeReturns chart.
 * Strategy selector from shared analytics store.
 */
export function CumulativeReturnsWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useTearsheet(strategyId);

  const tearsheet = data as TearsheetData | undefined;
  const chartData = tearsheet?.cumulative_returns ?? [];

  return (
    <div className="p-3 h-full" data-testid="cumulative-returns-widget">
      <CumulativeReturns
        data={chartData}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
