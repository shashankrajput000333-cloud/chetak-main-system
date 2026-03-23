import {
  ComposedChart,
  Line,
  ReferenceArea,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { ChartWrapper } from "./ChartWrapper";
import { REGIME_CONFIG } from "@/lib/constants";
import { formatINR } from "@/lib/formatters";

export interface RegimeShadedDataPoint {
  date: string | number;
  value: number;
  regime: string;
}

interface RegimeShadedChartProps {
  data: RegimeShadedDataPoint[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
  heightClass?: string;
}

/**
 * Compute regime band segments: contiguous runs of the same regime.
 */
function computeRegimeBands(
  data: RegimeShadedDataPoint[],
): Array<{ x1: string | number; x2: string | number; regime: string }> {
  if (data.length === 0) return [];

  const bands: Array<{
    x1: string | number;
    x2: string | number;
    regime: string;
  }> = [];
  let currentRegime = data[0].regime;
  let startDate = data[0].date;

  for (let i = 1; i < data.length; i++) {
    if (data[i].regime !== currentRegime) {
      bands.push({ x1: startDate, x2: data[i - 1].date, regime: currentRegime });
      currentRegime = data[i].regime;
      startDate = data[i].date;
    }
  }
  bands.push({
    x1: startDate,
    x2: data[data.length - 1].date,
    regime: currentRegime,
  });

  return bands;
}

/**
 * RegimeShadedChart — Recharts ComposedChart with colored reference bands
 * for market regime shading (Trending Up, Low Vol, High Vol, Crisis, etc.).
 *
 * Uses REGIME_CONFIG from constants for colors.
 */
export function RegimeShadedChart({
  data,
  isLoading,
  error,
  onRetry,
  heightClass = "h-64",
}: RegimeShadedChartProps) {
  const bands = computeRegimeBands(data);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass={heightClass}
      testId="regime-shaded-chart"
    >
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={data}
          margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
        >
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="var(--color-surface-3)"
            vertical={false}
          />
          {bands.map((band, idx) => {
            const config = REGIME_CONFIG[band.regime];
            return (
              <ReferenceArea
                key={`${band.regime}-${idx}`}
                x1={band.x1}
                x2={band.x2}
                fill={config?.bg ?? "rgba(136,136,160,0.1)"}
                fillOpacity={1}
              />
            );
          })}
          <XAxis
            dataKey="date"
            tickFormatter={(v: string | number) => {
              const d = new Date(v);
              return d.toLocaleDateString("en-IN", {
                month: "short",
                day: "numeric",
              });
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
            formatter={(value: number) => [formatINR(value), "Value"]}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke="var(--color-primary)"
            strokeWidth={2}
            dot={false}
            animationDuration={300}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
