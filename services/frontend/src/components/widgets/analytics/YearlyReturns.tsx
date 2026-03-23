import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Cell,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { formatPercent } from "@/lib/formatters";
import type { YearlyReturnEntry } from "./types";

interface YearlyReturnsProps {
  data: YearlyReturnEntry[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * YearlyReturns -- Horizontal bar chart showing annual return percentages.
 * Green bars for positive, red for negative years.
 */
export function YearlyReturns({
  data,
  isLoading,
  error,
  onRetry,
}: YearlyReturnsProps) {
  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass="h-full"
      testId="yearly-returns"
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 8, right: 40, bottom: 8, left: 8 }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="var(--color-surface-3)"
            horizontal={false}
          />
          <XAxis
            type="number"
            tickFormatter={(v: number) => `${v.toFixed(0)}%`}
            stroke="var(--color-text-muted)"
            fontSize={10}
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            type="category"
            dataKey="year"
            stroke="var(--color-text-muted)"
            fontSize={10}
            tickLine={false}
            axisLine={false}
            width={44}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-2)",
              border: "1px solid var(--color-surface-3)",
              borderRadius: "6px",
              fontSize: "11px",
            }}
            formatter={(value: number) => [formatPercent(value), "Return"]}
          />
          <Bar
            dataKey="return_pct"
            radius={[0, 4, 4, 0]}
            animationDuration={300}
            label={{
              position: "right",
              fontSize: 10,
              fill: "var(--color-text-secondary)",
              formatter: (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`,
            }}
          >
            {data.map((entry, index) => (
              <Cell
                key={`yearly-${index}`}
                fill={
                  entry.return_pct >= 0
                    ? "var(--color-profit)"
                    : "var(--color-loss)"
                }
                fillOpacity={0.8}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
