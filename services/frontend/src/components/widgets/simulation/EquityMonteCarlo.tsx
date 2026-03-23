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
import { formatINR, formatISTDate } from "@/lib/formatters";
import { useSimulationStore } from "./useSimulationStore";
import type { EquityMCPoint } from "./types";

interface EquityMonteCarloProps {
  data?: EquityMCPoint[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * EquityMonteCarlo -- Equity curve with Monte Carlo confidence bands.
 * Main equity line (solid blue) with gradient fan chart showing uncertainty
 * at 5th/25th/50th/75th/95th percentiles.
 */
export function EquityMonteCarlo({
  data: dataProp,
  isLoading: isLoadingProp,
  error: errorProp,
  onRetry,
}: EquityMonteCarloProps) {
  const result = useSimulationStore((s) => s.backtestResult);
  const storeRunning = useSimulationStore((s) => s.isRunning);

  const data = dataProp ?? result?.equity_curve ?? [];
  const isLoading = isLoadingProp ?? storeRunning;
  const error = errorProp ?? null;

  return (
    <div className="p-3 h-full" data-testid="equity-mc-widget">
      <ChartWrapper
        isLoading={isLoading}
        error={error}
        isEmpty={data.length === 0}
        onRetry={onRetry}
        heightClass="h-full"
        testId="equity-mc-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={data}
            margin={{ top: 8, right: 16, bottom: 0, left: 0 }}
          >
            <defs>
              <linearGradient id="mc-p5-p95" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#6366f1" stopOpacity={0.08} />
                <stop offset="95%" stopColor="#6366f1" stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="mc-p25-p75" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#6366f1" stopOpacity={0.15} />
                <stop offset="95%" stopColor="#6366f1" stopOpacity={0.05} />
              </linearGradient>
              <linearGradient id="mc-equity" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#6366f1" stopOpacity={0.3} />
                <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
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
                return d.toLocaleDateString("en-IN", {
                  month: "short",
                  day: "numeric",
                });
              }}
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
            />
            <YAxis
              tickFormatter={(v: number) => formatINR(v)}
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              width={65}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              labelFormatter={(v: string) => formatISTDate(v)}
              formatter={(value: number, name: string) => {
                const labels: Record<string, string> = {
                  equity: "Equity",
                  p5: "5th %ile",
                  p25: "25th %ile",
                  p50: "Median",
                  p75: "75th %ile",
                  p95: "95th %ile",
                };
                return [formatINR(value), labels[name] ?? name];
              }}
            />
            {/* 5th-95th percentile band */}
            <Area
              type="monotone"
              dataKey="p95"
              stroke="none"
              fill="url(#mc-p5-p95)"
              dot={false}
              animationDuration={300}
            />
            <Area
              type="monotone"
              dataKey="p5"
              stroke="none"
              fill="var(--color-surface-1)"
              dot={false}
              animationDuration={300}
            />
            {/* 25th-75th percentile band */}
            <Area
              type="monotone"
              dataKey="p75"
              stroke="none"
              fill="url(#mc-p25-p75)"
              dot={false}
              animationDuration={300}
            />
            <Area
              type="monotone"
              dataKey="p25"
              stroke="none"
              fill="var(--color-surface-1)"
              dot={false}
              animationDuration={300}
            />
            {/* Median line */}
            <Area
              type="monotone"
              dataKey="p50"
              stroke="#6366f1"
              strokeWidth={1}
              strokeDasharray="4 4"
              fill="none"
              dot={false}
              animationDuration={300}
            />
            {/* Main equity curve */}
            <Area
              type="monotone"
              dataKey="equity"
              stroke="#6366f1"
              strokeWidth={2}
              fill="url(#mc-equity)"
              dot={false}
              animationDuration={300}
            />
          </AreaChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
