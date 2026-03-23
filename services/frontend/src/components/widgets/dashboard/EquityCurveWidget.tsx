import { EquityCurve } from "@/components/charts/EquityCurve";
import { useDashboardSummary } from "@/hooks/queries/useDashboard";

/**
 * EquityCurveWidget — 30-day equity curve with gradient fill.
 * Wraps the existing EquityCurve chart component with data from useDashboardSummary.
 *
 * TODO: wire to GET /analytics/regime-equity-curve when BE-1 is done,
 * then switch to RegimeShadedChart for regime-colored background bands.
 */
export function EquityCurveWidget() {
  const { data, isLoading, error, refetch } = useDashboardSummary();

  const summary = data as
    | {
        equity_curve?: Array<{ date: string | number; value: number; benchmark?: number }>;
      }
    | undefined;

  const curveData = summary?.equity_curve ?? [];

  return (
    <div className="p-3 h-full" data-testid="equity-curve-widget">
      <EquityCurve
        data={curveData}
        isLoading={isLoading}
        error={error instanceof Error ? error : error ? new Error("Failed to load") : null}
        onRetry={() => refetch()}
        showBenchmark={curveData.some((d) => d.benchmark !== undefined)}
        heightClass="h-full"
      />
    </div>
  );
}
