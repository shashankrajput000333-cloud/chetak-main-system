import { FactorAttribution } from "./FactorAttribution";
import { useFactorAttribution } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { AttributionPoint } from "./types";

/**
 * FactorAttributionWidget -- Wires useFactorAttribution() to FactorAttribution chart.
 */
export function FactorAttributionWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useFactorAttribution(strategyId);

  const attributionData = (data as AttributionPoint[] | undefined) ?? [];

  return (
    <div className="p-3 h-full" data-testid="factor-attribution-widget">
      <FactorAttribution
        data={attributionData}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
