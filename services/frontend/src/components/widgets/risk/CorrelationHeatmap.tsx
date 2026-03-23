import { HeatmapChart } from "@/components/charts/HeatmapChart";
import { useCorrelations } from "@/hooks/queries/useRisk";

interface CorrelationData {
  symbols?: string[];
  matrix?: number[][];
}

/**
 * CorrelationHeatmap -- Symbol x symbol correlation matrix.
 *
 * Color scale: blue (negative correlation) to neutral to red (positive correlation).
 * Data from useCorrelations() (refreshed every 60s).
 */
export function CorrelationHeatmap() {
  const { data, isLoading, error, refetch } = useCorrelations();

  const corrData = data as CorrelationData | undefined;
  const symbols = corrData?.symbols ?? [];
  const matrix = corrData?.matrix ?? [];

  // Correlation-appropriate color scale: blue (-1) -> dark neutral (0) -> red (+1)
  const colorScale: [string, string, string] = [
    "#2563eb", // blue for negative correlation
    "#1a1a24", // neutral (surface-2)
    "#dc2626", // red for positive correlation
  ];

  return (
    <div className="p-3 h-full" data-testid="correlation-heatmap">
      <HeatmapChart
        data={matrix}
        xLabels={symbols}
        yLabels={symbols}
        colorScale={colorScale}
        minValue={-1}
        maxValue={1}
        format={(v) => v.toFixed(2)}
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        onRetry={() => refetch()}
        heightClass="h-full"
      />
    </div>
  );
}
