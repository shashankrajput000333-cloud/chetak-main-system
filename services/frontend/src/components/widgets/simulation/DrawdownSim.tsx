import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { formatISTDate, formatPercent } from "@/lib/formatters";
import { useSimulationStore } from "./useSimulationStore";
import type { SimDrawdownPoint } from "./types";

/**
 * DrawdownSim -- Drawdown analysis chart for backtest results.
 * Negative-fill area chart with recovery duration annotations.
 * Reuses the same visual pattern as the analytics DrawdownChart.
 */
export function DrawdownSim() {
  const result = useSimulationStore((s) => s.backtestResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const data: SimDrawdownPoint[] = result?.drawdown_series ?? [];

  return (
    <div className="p-3 h-full" data-testid="drawdown-sim-widget">
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={data.length === 0}
        heightClass="h-full"
        testId="drawdown-sim-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={data}
            margin={{ top: 8, right: 16, bottom: 0, left: 0 }}
          >
            <defs>
              <linearGradient id="simDrawdownGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="var(--color-loss)" stopOpacity={0.4} />
                <stop offset="95%" stopColor="var(--color-loss)" stopOpacity={0.05} />
              </linearGradient>
            </defs>
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--color-surface-3)"
              vertical={false}
            />
            <XAxis
              dataKey="date"
              tickFormatter={(v: string) => {
                const d = new Date(v);
                return d.toLocaleDateString("en-IN", {
                  month: "short",
                  day: "numeric",
                });
              }}
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
            />
            <YAxis
              tickFormatter={(v: number) => `${v.toFixed(1)}%`}
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              width={52}
              domain={["dataMin", 0]}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              labelFormatter={(v: string) => formatISTDate(v)}
              formatter={(value: number, name: string) => {
                if (name === "drawdown") return [formatPercent(value), "Drawdown"];
                if (name === "duration_days") return [`${value}d`, "Duration"];
                return [value, name];
              }}
            />
            <Area
              type="monotone"
              dataKey="drawdown"
              stroke="var(--color-loss)"
              strokeWidth={1.5}
              fill="url(#simDrawdownGrad)"
              dot={false}
              animationDuration={300}
            />
          </AreaChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
