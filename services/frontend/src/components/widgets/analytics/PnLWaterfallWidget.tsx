import { PnLWaterfall } from "./PnLWaterfall";
import { useTearsheet } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { TearsheetData } from "./types";

/**
 * PnLWaterfallWidget -- Wires useTearsheet() summary to PnLWaterfall chart.
 */
export function PnLWaterfallWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useTearsheet(strategyId);

  const tearsheet = data as TearsheetData | undefined;
  const summary = tearsheet?.summary ?? null;

  return (
    <div className="p-3 h-full" data-testid="pnl-waterfall-widget">
      <PnLWaterfall
        data={summary}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
