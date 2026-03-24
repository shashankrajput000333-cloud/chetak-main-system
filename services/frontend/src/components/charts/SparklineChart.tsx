import { AreaChart, Area, ResponsiveContainer } from "recharts";
import { cn } from "@/lib/utils";

interface SparklineChartProps {
  /** Array of numeric values to plot */
  data: number[];
  /** Line color (default: auto by trend) */
  color?: string;
  /** Width in pixels or CSS string */
  width?: number | string;
  /** Height in pixels */
  height?: number;
  /** Additional CSS class */
  className?: string;
}

/**
 * SparklineChart — Tiny inline Recharts AreaChart with gradient fill.
 * Designed for use in table cells, KPI cards, and compact spaces.
 * Auto-colors green/red based on value trend (last vs first).
 */
export function SparklineChart({
  data,
  color,
  width = 80,
  height = 24,
  className,
}: SparklineChartProps) {
  if (data.length === 0) return null;

  // Auto-detect trend color if no explicit color provided
  const trendColor =
    color ??
    (data[data.length - 1] >= data[0]
      ? "var(--color-profit)"
      : "var(--color-loss)");

  const chartData = data.map((value, idx) => ({ idx, value }));
  const gradientId = `spark-${Math.random().toString(36).slice(2, 8)}`;

  return (
    <div
      className={cn("inline-block", className)}
      style={{ width, height }}
      data-testid="sparkline-chart"
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData}>
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={trendColor} stopOpacity={0.3} />
              <stop offset="100%" stopColor={trendColor} stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <Area
            type="monotone"
            dataKey="value"
            stroke={trendColor}
            strokeWidth={1.5}
            fill={`url(#${gradientId})`}
            dot={false}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
