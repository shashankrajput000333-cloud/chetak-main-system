import { CapitalSankey } from "./CapitalSankey";
import { useTearsheet } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { TearsheetData } from "./types";

/**
 * CapitalSankeyWidget -- Wires useTearsheet() capital_flow to CapitalSankey chart.
 */
export function CapitalSankeyWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useTearsheet(strategyId);

  const tearsheet = data as TearsheetData | undefined;
  const capitalFlow = tearsheet?.capital_flow ?? null;

  return (
    <div className="p-3 h-full" data-testid="capital-sankey-widget">
      <CapitalSankey
        data={capitalFlow}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
