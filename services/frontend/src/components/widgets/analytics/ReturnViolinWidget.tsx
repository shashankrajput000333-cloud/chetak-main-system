import { ReturnViolin } from "./ReturnViolin";
import { useTearsheet } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { TearsheetData } from "./types";

/**
 * ReturnViolinWidget -- Wires useTearsheet() daily_returns to ReturnViolin.
 */
export function ReturnViolinWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useTearsheet(strategyId);

  const tearsheet = data as TearsheetData | undefined;
  const dailyReturns = tearsheet?.daily_returns ?? [];

  return (
    <div className="p-3 h-full" data-testid="return-violin-widget">
      <ReturnViolin
        data={dailyReturns}
        strategyName={strategyId ?? "All Strategies"}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
