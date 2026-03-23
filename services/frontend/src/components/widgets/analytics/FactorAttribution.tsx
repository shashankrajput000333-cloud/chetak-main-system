import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { formatISTDate, formatPercent } from "@/lib/formatters";
import type { AttributionPoint } from "./types";

interface FactorAttributionProps {
  data: AttributionPoint[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * FactorAttribution -- Stacked area chart showing Brinson-Fachler decomposition:
 * allocation effect (blue), selection effect (green), interaction effect (amber).
 */
export function FactorAttribution({
  data,
  isLoading,
  error,
  onRetry,
}: FactorAttributionProps) {
  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass="h-full"
      testId="factor-attribution"
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={data}
          stackOffset="sign"
          margin={{ top: 8, right: 16, bottom: 0, left: 0 }}
        >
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
            width={48}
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
              formatPercent(value),
              name,
            ]}
          />
          <Legend
            verticalAlign="top"
            height={24}
            iconSize={10}
            wrapperStyle={{ fontSize: "10px", color: "var(--color-text-secondary)" }}
          />
          <Area
            type="monotone"
            dataKey="allocation"
            name="Allocation"
            stackId="1"
            stroke="var(--color-primary)"
            fill="var(--color-primary)"
            fillOpacity={0.3}
            strokeWidth={1.5}
            animationDuration={300}
          />
          <Area
            type="monotone"
            dataKey="selection"
            name="Selection"
            stackId="1"
            stroke="var(--color-profit)"
            fill="var(--color-profit)"
            fillOpacity={0.3}
            strokeWidth={1.5}
            animationDuration={300}
          />
          <Area
            type="monotone"
            dataKey="interaction"
            name="Interaction"
            stackId="1"
            stroke="var(--color-warn)"
            fill="var(--color-warn)"
            fillOpacity={0.3}
            strokeWidth={1.5}
            animationDuration={300}
          />
        </AreaChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
