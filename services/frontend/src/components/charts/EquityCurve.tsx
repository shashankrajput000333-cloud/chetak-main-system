import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { ChartWrapper } from "./ChartWrapper";
import { formatINR, formatISTDate } from "@/lib/formatters";

export interface EquityCurveDataPoint {
  date: string | number;
  value: number;
  benchmark?: number;
}

interface EquityCurveProps {
  data: EquityCurveDataPoint[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
  /** Show benchmark overlay line */
  showBenchmark?: boolean;
  heightClass?: string;
}

/**
 * EquityCurve — Recharts AreaChart wrapper for equity/portfolio value over time.
 *
 * Features:
 * - Gradient fill under the curve
 * - Optional benchmark overlay
 * - INR-formatted Y axis
 * - Date-formatted X axis
 */
export function EquityCurve({
  data,
  isLoading,
  error,
  onRetry,
  showBenchmark = false,
  heightClass = "h-64",
}: EquityCurveProps) {
  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass={heightClass}
      testId="equity-curve"
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id="equityGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="var(--color-primary)" stopOpacity={0.3} />
              <stop offset="95%" stopColor="var(--color-primary)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="var(--color-surface-3)"
            vertical={false}
          />
          <XAxis
            dataKey="date"
            tickFormatter={(v: string | number) => {
              const d = new Date(v);
              return d.toLocaleDateString("en-IN", { month: "short", day: "numeric" });
            }}
            stroke="var(--color-text-muted)"
            fontSize={11}
            tickLine={false}
            axisLine={false}
          />
          <YAxis
            tickFormatter={(v: number) => formatINR(v)}
            stroke="var(--color-text-muted)"
            fontSize={11}
            tickLine={false}
            axisLine={false}
            width={70}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-2)",
              border: "1px solid var(--color-surface-3)",
              borderRadius: "6px",
              fontSize: "12px",
            }}
            labelFormatter={(v: string | number) => formatISTDate(v)}
            formatter={(value: number) => [formatINR(value), "Value"]}
          />
          <Area
            type="monotone"
            dataKey="value"
            stroke="var(--color-primary)"
            strokeWidth={2}
            fill="url(#equityGradient)"
            dot={false}
            animationDuration={300}
          />
          {showBenchmark && (
            <Area
              type="monotone"
              dataKey="benchmark"
              stroke="var(--color-text-muted)"
              strokeWidth={1}
              strokeDasharray="4 4"
              fill="none"
              dot={false}
              animationDuration={300}
            />
          )}
        </AreaChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
