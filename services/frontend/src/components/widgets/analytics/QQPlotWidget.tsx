import { QQPlot } from "./QQPlot";
import { useQQPlot } from "@/hooks/queries/useAnalytics";
import { useAnalyticsStore } from "./useAnalyticsStore";
import type { QQPlotData } from "./types";

/**
 * QQPlotWidget -- Wires useQQPlot() to QQPlot chart component.
 */
export function QQPlotWidget() {
  const strategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const { data, isLoading, error, refetch } = useQQPlot(strategyId);

  const qqData = data as QQPlotData | undefined;

  return (
    <div className="p-3 h-full" data-testid="qq-plot-widget">
      <QQPlot
        data={qqData ?? null}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
      />
    </div>
  );
}
