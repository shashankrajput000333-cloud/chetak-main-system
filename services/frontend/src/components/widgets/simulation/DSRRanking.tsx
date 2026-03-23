import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
  ReferenceLine,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useSimulationStore } from "./useSimulationStore";
import type { DSREntry } from "./types";

/**
 * DSRRanking -- Deflated Sharpe Ratio comparison.
 * Dual bar chart: raw Sharpe (light) vs deflated Sharpe (dark) side by side.
 * Top 20 strategy x symbol combos. Shows how many "great" results collapse.
 */
export function DSRRanking() {
  const batchResult = useSimulationStore((s) => s.batchResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const entries: DSREntry[] = batchResult?.dsr_ranking ?? [];
  const top20 = entries.slice(0, 20);

  return (
    <div className="p-3 h-full" data-testid="dsr-ranking-widget">
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={top20.length === 0}
        heightClass="h-full"
        testId="dsr-ranking-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={top20}
            margin={{ top: 8, right: 16, bottom: 4, left: 0 }}
            barGap={2}
          >
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--color-surface-3)"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              stroke="var(--color-text-muted)"
              fontSize={8}
              tickLine={false}
              axisLine={false}
              angle={-35}
              textAnchor="end"
              height={60}
              interval={0}
            />
            <YAxis
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              width={40}
              label={{
                value: "Sharpe",
                angle: -90,
                position: "insideLeft",
                style: { fontSize: 9, fill: "var(--color-text-muted)" },
              }}
            />
            <ReferenceLine y={0} stroke="var(--color-text-muted)" strokeWidth={0.5} />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              formatter={(value: number, name: string) => [
                value.toFixed(3),
                name,
              ]}
            />
            <Legend wrapperStyle={{ fontSize: "10px" }} />
            <Bar
              dataKey="raw_sharpe"
              name="Raw Sharpe"
              fill="#6366f1"
              fillOpacity={0.4}
              radius={[2, 2, 0, 0]}
              animationDuration={300}
            />
            <Bar
              dataKey="deflated_sharpe"
              name="Deflated Sharpe"
              fill="#6366f1"
              fillOpacity={0.9}
              radius={[2, 2, 0, 0]}
              animationDuration={300}
            />
          </BarChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
