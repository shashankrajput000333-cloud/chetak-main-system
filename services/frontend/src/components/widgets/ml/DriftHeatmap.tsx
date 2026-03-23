import { HeatmapChart } from "@/components/charts/HeatmapChart";
import { useMLDrift } from "@/hooks/queries/useMLPipeline";
import { useStrategies } from "@/hooks/queries/useStrategies";

/**
 * PSI severity color scale:
 * green (PSI < 0.1) -> yellow (0.1-0.2) -> red (> 0.25)
 */
const PSI_COLOR_SCALE: [string, string, string] = [
  "#00c853", // green — no drift
  "#f59e0b", // amber — moderate drift
  "#ff1744", // red — significant drift
];

interface DriftFeature {
  feature: string;
  psi: number;
  severity?: string;
}

/**
 * DriftHeatmap — Feature drift PSI visualization.
 *
 * Rows = features (up to 18), columns = time buckets or single snapshot.
 * Color: green (PSI<0.1) -> yellow (0.1-0.2) -> red (>0.25).
 * Reuses existing HeatmapChart component.
 * Data from useMLDrift() -> /ml/drift/{strategyId}.
 */
export function DriftHeatmap() {
  // Get strategies to pick the first active one for drift data
  const { data: strategies } = useStrategies();
  const activeStrategies: Array<{ id?: string; name?: string; type?: string }> =
    Array.isArray(strategies) ? strategies : [];
  const firstStrategyId = activeStrategies[0]?.id ?? activeStrategies[0]?.type ?? "";

  const { data, isLoading, error, refetch } = useMLDrift(firstStrategyId);

  const features: DriftFeature[] = data?.features ?? [];

  // Transform features into heatmap format
  // Single column (current snapshot) — rows are features
  const yLabels = features.map((f) => truncateLabel(f.feature));
  const xLabels = ["Current PSI"];
  const heatmapData = features.map((f) => [f.psi]);

  return (
    <div className="p-4 h-full flex flex-col" data-testid="drift-heatmap">
      {activeStrategies.length > 0 && firstStrategyId && (
        <div className="text-[10px] text-[var(--color-text-muted)] mb-2 font-mono">
          Strategy: {firstStrategyId}
        </div>
      )}
      <div className="flex-1 min-h-0">
        <HeatmapChart
          data={heatmapData}
          xLabels={xLabels}
          yLabels={yLabels}
          colorScale={PSI_COLOR_SCALE}
          minValue={0}
          maxValue={0.3}
          format={(v) => v.toFixed(3)}
          isLoading={isLoading}
          error={error instanceof Error ? error : null}
          onRetry={() => refetch()}
          heightClass="h-full min-h-[200px]"
        />
      </div>
      {features.length > 0 && (
        <div className="flex gap-3 mt-2 text-[10px] text-[var(--color-text-muted)]">
          <span>
            <span
              className="inline-block w-2 h-2 rounded-sm mr-1"
              style={{ backgroundColor: "#00c853" }}
            />
            OK (&lt;0.1)
          </span>
          <span>
            <span
              className="inline-block w-2 h-2 rounded-sm mr-1"
              style={{ backgroundColor: "#f59e0b" }}
            />
            Warning (0.1-0.2)
          </span>
          <span>
            <span
              className="inline-block w-2 h-2 rounded-sm mr-1"
              style={{ backgroundColor: "#ff1744" }}
            />
            Drift (&gt;0.25)
          </span>
        </div>
      )}
    </div>
  );
}

/** Truncate long feature names for display */
function truncateLabel(label: string, maxLen = 16): string {
  if (label.length <= maxLen) return label;
  return label.slice(0, maxLen - 1) + "\u2026";
}
