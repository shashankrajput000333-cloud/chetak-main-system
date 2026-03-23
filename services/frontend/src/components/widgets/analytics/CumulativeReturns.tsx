import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { formatISTDate } from "@/lib/formatters";
import type { CumulativeReturnPoint } from "./types";

interface CumulativeReturnsProps {
  data: CumulativeReturnPoint[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * CumulativeReturns -- Strategy (solid blue) vs Nifty 50 benchmark (dashed gray),
 * both rebased to 100.
 */
export function CumulativeReturns({
  data,
  isLoading,
  error,
  onRetry,
}: CumulativeReturnsProps) {
  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass="h-full"
      testId="cumulative-returns"
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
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
            stroke="var(--color-text-muted)"
            fontSize={10}
            tickLine={false}
            axisLine={false}
            width={48}
            domain={["auto", "auto"]}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-2)",
              border: "1px solid var(--color-surface-3)",
              borderRadius: "6px",
              fontSize: "11px",
            }}
            labelFormatter={(v: string) => formatISTDate(v)}
            formatter={(value: number, name: string) => [
              value.toFixed(2),
              name === "strategy" ? "Strategy" : "Nifty 50",
            ]}
          />
          <Legend
            verticalAlign="top"
            height={24}
            iconSize={10}
            wrapperStyle={{ fontSize: "10px", color: "var(--color-text-secondary)" }}
          />
          <Line
            type="monotone"
            dataKey="strategy"
            name="Strategy"
            stroke="var(--color-primary)"
            strokeWidth={2}
            dot={false}
            animationDuration={300}
          />
          <Line
            type="monotone"
            dataKey="benchmark"
            name="Nifty 50"
            stroke="var(--color-text-muted)"
            strokeWidth={1.5}
            strokeDasharray="6 3"
            dot={false}
            animationDuration={300}
          />
        </LineChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
