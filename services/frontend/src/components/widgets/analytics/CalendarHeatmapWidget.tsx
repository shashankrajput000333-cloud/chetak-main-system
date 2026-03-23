import { CalendarHeatmap } from "./CalendarHeatmap";
import { useTearsheet } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { TearsheetData } from "./types";

/**
 * CalendarHeatmapWidget -- Wires useTearsheet() daily_returns to CalendarHeatmap.
 */
export function CalendarHeatmapWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useTearsheet(strategyId);

  const tearsheet = data as TearsheetData | undefined;
  const dailyReturns = tearsheet?.daily_returns ?? [];

  return (
    <div className="p-3 h-full" data-testid="calendar-heatmap-widget">
      <CalendarHeatmap
        data={dailyReturns}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
