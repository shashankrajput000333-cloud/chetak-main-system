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
import type { DrawdownPoint } from "./types";

interface DrawdownChartProps {
  data: DrawdownPoint[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * DrawdownChart -- Peak-to-trough drawdown as a negative-fill area chart.
 * Red gradient fill emphasizes depth and duration of drawdowns.
 */
export function DrawdownChart({
  data,
  isLoading,
  error,
  onRetry,
}: DrawdownChartProps) {
  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass="h-full"
      testId="drawdown-chart"
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id="drawdownGradient" x1="0" y1="0" x2="0" y2="1">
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
              return d.toLocaleDateString("en-IN", { month: "short", day: "numeric" });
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
            formatter={(value: number) => [formatPercent(value), "Drawdown"]}
          />
          <Area
            type="monotone"
            dataKey="drawdown"
            stroke="var(--color-loss)"
            strokeWidth={1.5}
            fill="url(#drawdownGradient)"
            dot={false}
            animationDuration={300}
          />
        </AreaChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
