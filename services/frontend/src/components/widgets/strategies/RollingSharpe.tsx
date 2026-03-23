import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useRollingMetrics } from "@/hooks/queries/useAnalytics";

interface RollingSharpeProps {
  /** Optional strategy ID to filter rolling metrics */
  strategyId?: string;
}

interface RollingDataPoint {
  date: string;
  sharpe: number;
  benchmark_sharpe?: number;
}

/**
 * RollingSharpe -- Recharts LineChart showing rolling 20-day Sharpe.
 *
 * Strategy Sharpe in primary color (solid), Nifty 50 benchmark in gray (dashed).
 * Reference line at 0 for quick visual.
 */
export function RollingSharpe({ strategyId: _strategyId }: RollingSharpeProps) {
  const { data, isLoading, error, refetch } = useRollingMetrics();

  // Transform API response
  const chartData: RollingDataPoint[] = Array.isArray(data?.rolling_sharpe)
    ? data.rolling_sharpe
    : Array.isArray(data)
      ? data.map((d: { date: string; sharpe?: number; value?: number; benchmark_sharpe?: number }) => ({
          date: d.date,
          sharpe: d.sharpe ?? d.value ?? 0,
          benchmark_sharpe: d.benchmark_sharpe,
        }))
      : [];

  return (
    <div data-testid="rolling-sharpe-widget">
      <ChartWrapper
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        isEmpty={chartData.length === 0}
        onRetry={() => refetch()}
        heightClass="h-64"
        testId="rolling-sharpe"
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={chartData}
            margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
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
              stroke="var(--color-text-muted)"
              fontSize={11}
              tickLine={false}
              axisLine={false}
              width={40}
              tickFormatter={(v: number) => v.toFixed(1)}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "12px",
              }}
              formatter={(value: number, name: string) => [
                value.toFixed(2),
                name === "sharpe" ? "Strategy Sharpe" : "Benchmark Sharpe",
              ]}
            />
            <ReferenceLine
              y={0}
              stroke="var(--color-text-muted)"
              strokeDasharray="4 4"
              strokeOpacity={0.5}
            />
            <Line
              type="monotone"
              dataKey="sharpe"
              stroke="var(--color-primary)"
              strokeWidth={2}
              dot={false}
              name="sharpe"
              animationDuration={300}
            />
            <Line
              type="monotone"
              dataKey="benchmark_sharpe"
              stroke="var(--color-text-muted)"
              strokeWidth={1}
              strokeDasharray="4 4"
              dot={false}
              name="benchmark_sharpe"
              animationDuration={300}
            />
            <Legend
              wrapperStyle={{
                fontSize: "11px",
                color: "var(--color-text-secondary)",
              }}
              formatter={(value: string) =>
                value === "sharpe" ? "Strategy (20d)" : "Nifty 50"
              }
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
