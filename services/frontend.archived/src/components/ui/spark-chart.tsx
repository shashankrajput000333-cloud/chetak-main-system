/**
 * SparkChart — lightweight inline sparkline.
 * Adapted from Tremor SparkAreaChart pattern (copy-paste, no dep).
 * Uses recharts (already installed).
 */
import { memo } from "react";
import {
  AreaChart,
  Area,
  LineChart,
  Line,
  ResponsiveContainer,
} from "recharts";
import { cn } from "@/lib/utils";

interface SparkChartProps {
  data: number[];
  /** Positive = profit color, negative = loss color, "auto" uses last vs first */
  color?: "profit" | "loss" | "auto" | "muted";
  width?: number;
  height?: number;
  type?: "area" | "line";
  className?: string;
}

const COLORS = {
  profit: { stroke: "#10b981", fill: "rgba(16, 185, 129, 0.15)" },
  loss: { stroke: "#ef4444", fill: "rgba(239, 68, 68, 0.15)" },
  muted: { stroke: "#64748b", fill: "rgba(100, 116, 139, 0.1)" },
};

function resolveColor(data: number[], color: SparkChartProps["color"]) {
  if (color === "auto" || color === undefined) {
    if (data.length < 2) return COLORS.muted;
    return data[data.length - 1] >= data[0] ? COLORS.profit : COLORS.loss;
  }
  return COLORS[color];
}

export const SparkChart = memo(function SparkChart({
  data,
  color = "auto",
  width = 80,
  height = 24,
  type = "area",
  className,
}: SparkChartProps) {
  if (data.length === 0) return null;

  const chartData = data.map((v, i) => ({ i, v }));
  const c = resolveColor(data, color);

  if (type === "line") {
    return (
      <div className={cn("inline-block", className)} style={{ width, height }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData}>
            <Line
              type="monotone"
              dataKey="v"
              stroke={c.stroke}
              strokeWidth={1.5}
              dot={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    );
  }

  return (
    <div className={cn("inline-block", className)} style={{ width, height }}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData}>
          <defs>
            <linearGradient id={`spark-${c.stroke}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={c.stroke} stopOpacity={0.3} />
              <stop offset="95%" stopColor={c.stroke} stopOpacity={0} />
            </linearGradient>
          </defs>
          <Area
            type="monotone"
            dataKey="v"
            stroke={c.stroke}
            strokeWidth={1.5}
            fill={`url(#spark-${c.stroke})`}
            dot={false}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
});
