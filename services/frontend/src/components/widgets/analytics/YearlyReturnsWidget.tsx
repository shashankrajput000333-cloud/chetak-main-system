import { YearlyReturns } from "./YearlyReturns";
import { useYearlyReturns } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { YearlyReturnEntry } from "./types";

/**
 * YearlyReturnsWidget -- Wires useYearlyReturns() to YearlyReturns chart.
 */
export function YearlyReturnsWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useYearlyReturns(strategyId);

  const yearlyData = (data as YearlyReturnEntry[] | undefined) ?? [];

  return (
    <div className="p-3 h-full" data-testid="yearly-returns-widget">
      <YearlyReturns
        data={yearlyData}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
