import { HeatmapChart } from "@/components/charts/HeatmapChart";
import { useSimulationStore } from "./useSimulationStore";
import type { TFMatrixRow } from "./types";

const METRICS = ["Sharpe", "Win%", "MaxDD", "PF"];
const TIMEFRAMES = ["1m", "5m", "15m", "1h", "1d"];

/**
 * MultiTFMatrix -- Heatmap of strategy performance across timeframes and metrics.
 * Rows = timeframes, Columns = metrics (Sharpe, Win%, MaxDD, PF).
 * Color mapped by performance quality.
 */
export function MultiTFMatrix() {
  const result = useSimulationStore((s) => s.backtestResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const rows: TFMatrixRow[] = result?.tf_matrix ?? [];

  // Build 2D data array for HeatmapChart
  const yLabels = rows.length > 0 ? rows.map((r) => r.timeframe) : TIMEFRAMES;
  const data: number[][] = rows.length > 0
    ? rows.map((r) => [r.sharpe, r.win_pct, r.max_dd, r.profit_factor])
    : [];

  return (
    <div className="p-3 h-full" data-testid="multi-tf-matrix-widget">
      <HeatmapChart
        data={data}
        xLabels={METRICS}
        yLabels={yLabels}
        colorScale={["#ff1744", "#1a1a24", "#00c853"]}
        format={(v) => v.toFixed(2)}
        isLoading={isRunning}
        heightClass="h-full"
      />
    </div>
  );
}
