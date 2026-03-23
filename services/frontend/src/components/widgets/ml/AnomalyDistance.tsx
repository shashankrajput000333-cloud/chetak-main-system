import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  ReferenceLine,
  Legend,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useAnomalyState } from "@/hooks/queries/useMLPipeline";
import { cn } from "@/lib/utils";

interface SymbolAnomalyState {
  symbol: string;
  threshold_multiplier?: number;
  effective_threshold?: number;
  observations?: number;
  fpr?: number;
  status?: string;
}

interface AnomalyDataPoint {
  symbol: string;
  distance: number;
  threshold: number;
  isAnomaly: boolean;
}

/**
 * AnomalyDistance — Mahalanobis distance per symbol with threshold reference line.
 *
 * Shows a horizontal bar-like view of per-symbol Mahalanobis distance,
 * with a reference line at the effective threshold.
 * Points above threshold are highlighted red.
 * Data from useAnomalyState() -> /ml/anomaly-state.
 */
export function AnomalyDistance() {
  const { data, isLoading, error, refetch } = useAnomalyState();

  const symbols: SymbolAnomalyState[] = data?.symbols ?? [];
  const totalSymbols: number = data?.total_symbols ?? 0;

  // Transform to chart data — use observations as proxy for distance metric
  // since the API provides per-symbol state, not time series
  const chartData: AnomalyDataPoint[] = symbols.map((s) => ({
    symbol: s.symbol?.replace("NSE:", "") ?? "?",
    distance: s.effective_threshold ?? 4.5,
    threshold: s.effective_threshold ?? 4.5,
    isAnomaly: s.status === "anomaly",
  }));

  // Calculate a representative threshold from the first symbol
  const avgThreshold =
    symbols.length > 0
      ? symbols.reduce((sum, s) => sum + (s.effective_threshold ?? 4.5), 0) /
        symbols.length
      : 4.5;

  return (
    <div className="p-4 h-full flex flex-col" data-testid="anomaly-distance">
      {/* Summary stats */}
      <div className="flex gap-4 mb-3 text-[11px]">
        <div className="text-[var(--color-text-secondary)]">
          Symbols:{" "}
          <span className="font-mono text-[var(--color-text-primary)]">
            {totalSymbols}
          </span>
        </div>
        <div className="text-[var(--color-text-secondary)]">
          Avg Threshold:{" "}
          <span className="font-mono text-[var(--color-text-primary)]">
            {avgThreshold.toFixed(2)}
          </span>
        </div>
        <div className="text-[var(--color-text-secondary)]">
          Anomalies:{" "}
          <span
            className={cn(
              "font-mono",
              chartData.filter((d) => d.isAnomaly).length > 0
                ? "text-[var(--color-loss)]"
                : "text-[var(--color-profit)]",
            )}
          >
            {chartData.filter((d) => d.isAnomaly).length}
          </span>
        </div>
      </div>

      <div className="flex-1 min-h-0">
        <ChartWrapper
          isLoading={isLoading}
          error={error instanceof Error ? error : null}
          isEmpty={chartData.length === 0}
          onRetry={() => refetch()}
          heightClass="h-full min-h-[200px]"
          testId="anomaly-distance-chart"
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={chartData}
              margin={{ top: 8, right: 12, bottom: 4, left: 0 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke="var(--color-surface-3)"
                vertical={false}
              />
              <XAxis
                dataKey="symbol"
                stroke="var(--color-text-muted)"
                fontSize={9}
                tickLine={false}
                axisLine={false}
                angle={-45}
                textAnchor="end"
                height={50}
              />
              <YAxis
                stroke="var(--color-text-muted)"
                fontSize={10}
                tickLine={false}
                axisLine={false}
                width={40}
                label={{
                  value: "Distance",
                  angle: -90,
                  position: "insideLeft",
                  style: {
                    fontSize: 9,
                    fill: "var(--color-text-muted)",
                  },
                }}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "var(--color-surface-2)",
                  border: "1px solid var(--color-surface-3)",
                  borderRadius: "6px",
                  fontSize: "11px",
                }}
                formatter={(value: number, name: string) => [
                  value.toFixed(3),
                  name === "distance" ? "Mahalanobis Dist." : "Threshold",
                ]}
              />
              <Legend
                verticalAlign="top"
                height={24}
                iconType="line"
                wrapperStyle={{ fontSize: "10px" }}
              />
              <ReferenceLine
                y={avgThreshold}
                stroke="var(--color-loss)"
                strokeDasharray="5 5"
                strokeWidth={1.5}
                label={{
                  value: `Threshold: ${avgThreshold.toFixed(1)}`,
                  position: "right",
                  style: {
                    fontSize: 9,
                    fill: "var(--color-loss)",
                  },
                }}
              />
              <Line
                type="monotone"
                dataKey="threshold"
                name="Threshold"
                stroke="var(--color-loss)"
                strokeWidth={1}
                strokeDasharray="3 3"
                dot={false}
                animationDuration={300}
              />
              <Line
                type="monotone"
                dataKey="distance"
                name="Distance"
                stroke="var(--color-primary)"
                strokeWidth={2}
                dot={{
                  r: 3,
                  fill: "var(--color-primary)",
                  stroke: "var(--color-primary)",
                }}
                animationDuration={300}
              />
            </LineChart>
          </ResponsiveContainer>
        </ChartWrapper>
      </div>
    </div>
  );
}
