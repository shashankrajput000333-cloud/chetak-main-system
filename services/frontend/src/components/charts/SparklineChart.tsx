import { LineChart, Line, ResponsiveContainer } from "recharts";
import { cn } from "@/lib/utils";

interface SparklineChartProps {
  /** Array of numeric values to plot */
  data: number[];
  /** Line color (default: primary) */
  color?: string;
  /** Width in pixels or CSS string */
  width?: number | string;
  /** Height in pixels */
  height?: number;
  /** Additional CSS class */
  className?: string;
}

/**
 * SparklineChart — Tiny inline Recharts LineChart with no axes, labels, or tooltips.
 * Designed for use in table cells, KPI cards, and compact spaces.
 */
export function SparklineChart({
  data,
  color = "var(--color-primary)",
  width = 80,
  height = 24,
  className,
}: SparklineChartProps) {
  if (data.length === 0) return null;

  // Convert to recharts data format
  const chartData = data.map((value, idx) => ({ idx, value }));

  return (
    <div
      className={cn("inline-block", className)}
      style={{ width, height }}
      data-testid="sparkline-chart"
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartData}>
          <Line
            type="monotone"
            dataKey="value"
            stroke={color}
            strokeWidth={1.5}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
