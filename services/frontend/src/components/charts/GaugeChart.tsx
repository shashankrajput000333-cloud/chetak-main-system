import { PieChart, Pie, Cell, ResponsiveContainer } from "recharts";
import { ChartWrapper } from "./ChartWrapper";
import { cn } from "@/lib/utils";

export interface GaugeThreshold {
  /** Value at which this color band starts */
  value: number;
  /** Color for this band */
  color: string;
}

interface GaugeChartProps {
  /** Current value */
  value: number;
  /** Minimum scale value */
  min: number;
  /** Maximum scale value */
  max: number;
  /** Threshold color bands (sorted ascending by value) */
  thresholds: GaugeThreshold[];
  /** Label to show below the value */
  label?: string;
  /** Format function for the value display */
  format?: (v: number) => string;
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
  heightClass?: string;
}

/**
 * GaugeChart — Semi-circular gauge built with Recharts PieChart.
 *
 * Uses a 180-degree arc with threshold-based color bands.
 * Suitable for VaR, margin usage, OTR monitoring.
 */
export function GaugeChart({
  value,
  min,
  max,
  thresholds,
  label,
  format = (v) => v.toFixed(1),
  isLoading,
  error,
  onRetry,
  heightClass = "h-48",
}: GaugeChartProps) {
  const range = max - min;
  const clampedValue = Math.max(min, Math.min(max, value));
  const pct = range > 0 ? ((clampedValue - min) / range) * 100 : 0;

  // Determine current color from thresholds
  let currentColor = thresholds[0]?.color ?? "var(--color-primary)";
  for (const t of thresholds) {
    if (value >= t.value) {
      currentColor = t.color;
    }
  }

  // Build pie data: filled portion + empty portion
  const data = [
    { name: "filled", value: pct },
    { name: "empty", value: 100 - pct },
  ];

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={false}
      onRetry={onRetry}
      heightClass={heightClass}
      testId="gauge-chart"
    >
      <div className="relative w-full h-full flex flex-col items-center justify-center">
        <ResponsiveContainer width="100%" height="80%">
          <PieChart>
            <Pie
              data={data}
              cx="50%"
              cy="80%"
              startAngle={180}
              endAngle={0}
              innerRadius="60%"
              outerRadius="90%"
              paddingAngle={0}
              dataKey="value"
              stroke="none"
              animationDuration={300}
            >
              <Cell fill={currentColor} />
              <Cell fill="var(--color-surface-3)" />
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div
          className={cn(
            "absolute bottom-2 text-center",
          )}
        >
          <span
            className="font-mono text-lg font-semibold"
            style={{ color: currentColor }}
            data-testid="gauge-value"
          >
            {format(value)}
          </span>
          {label && (
            <p className="text-xs text-[var(--color-text-muted)] mt-0.5">
              {label}
            </p>
          )}
        </div>
      </div>
    </ChartWrapper>
  );
}
