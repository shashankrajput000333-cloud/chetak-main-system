import { useMemo } from "react";
import {
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  ZAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useSimulationStore } from "./useSimulationStore";
import type { TopPerformerBubble } from "./types";

const TYPE_COLORS: Record<string, string> = {
  momentum: "#6366f1",
  mean_reversion: "#0ea5e9",
  breakout: "#00c853",
  ml_signal: "#f59e0b",
  options: "#ec4899",
  default: "#8888a0",
};

/**
 * TopPerformers -- Bubble chart of top strategy-symbol combos.
 * x = Sharpe, y = Win Rate, size = trade count, color = strategy type.
 * Top 50 combinations from batch scan.
 */
export function TopPerformers() {
  const batchResult = useSimulationStore((s) => s.batchResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const performers: TopPerformerBubble[] = batchResult?.top_performers ?? [];

  // Group by strategy type for colored series
  const groups = useMemo(() => {
    const map: Record<string, TopPerformerBubble[]> = {};
    for (const p of performers.slice(0, 50)) {
      const key = p.strategy_type || "default";
      if (!map[key]) map[key] = [];
      map[key].push(p);
    }
    return map;
  }, [performers]);

  return (
    <div className="p-3 h-full" data-testid="top-performers-widget">
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={performers.length === 0}
        heightClass="h-full"
        testId="top-performers-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--color-surface-3)"
            />
            <XAxis
              type="number"
              dataKey="sharpe"
              name="Sharpe"
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              label={{
                value: "Sharpe Ratio",
                position: "insideBottom",
                offset: -2,
                style: { fontSize: 9, fill: "var(--color-text-muted)" },
              }}
            />
            <YAxis
              type="number"
              dataKey="win_rate"
              name="Win Rate"
              tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              width={45}
              label={{
                value: "Win Rate",
                angle: -90,
                position: "insideLeft",
                style: { fontSize: 9, fill: "var(--color-text-muted)" },
              }}
            />
            <ZAxis
              type="number"
              dataKey="trade_count"
              range={[30, 300]}
              name="Trades"
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              formatter={(value: number, name: string) => {
                if (name === "Win Rate") return [`${(value * 100).toFixed(1)}%`, name];
                if (name === "Sharpe") return [value.toFixed(3), name];
                return [value, name];
              }}
              labelFormatter={() => ""}
            />
            {Object.entries(groups).map(([type, data]) => (
              <Scatter
                key={type}
                name={type.replace(/_/g, " ")}
                data={data}
                fill={TYPE_COLORS[type] ?? TYPE_COLORS.default}
                fillOpacity={0.7}
                animationDuration={300}
              />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
