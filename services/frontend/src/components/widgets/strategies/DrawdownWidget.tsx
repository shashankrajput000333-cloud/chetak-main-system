import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useDrawdown } from "@/hooks/queries/useAnalytics";
import { formatPercent } from "@/lib/formatters";

interface DrawdownWidgetProps {
  /** Optional strategy ID filter */
  strategyId?: string;
}

interface DrawdownPoint {
  date: string;
  drawdown: number;
}

/**
 * DrawdownWidget -- Recharts AreaChart with negative red fill
 * showing peak-to-trough drawdown percentage over time.
 */
export function DrawdownWidget({ strategyId: _strategyId }: DrawdownWidgetProps) {
  const { data, isLoading, error, refetch } = useDrawdown();

  // Transform API response
  const chartData: DrawdownPoint[] = Array.isArray(data?.drawdown_curve)
    ? data.drawdown_curve
    : Array.isArray(data)
      ? data.map(
          (d: { date: string; drawdown?: number; value?: number }) => ({
            date: d.date,
            drawdown: d.drawdown ?? d.value ?? 0,
          }),
        )
      : [];

  return (
    <div data-testid="drawdown-widget">
      <ChartWrapper
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        isEmpty={chartData.length === 0}
        onRetry={() => refetch()}
        heightClass="h-56"
        testId="drawdown-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={chartData}
            margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
          >
            <defs>
              <linearGradient id="drawdownGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#ff1744" stopOpacity={0.4} />
                <stop offset="95%" stopColor="#ff1744" stopOpacity={0.05} />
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
              fontSize={11}
              tickLine={false}
              axisLine={false}
            />
            <YAxis
              tickFormatter={(v: number) => formatPercent(v)}
              stroke="var(--color-text-muted)"
              fontSize={11}
              tickLine={false}
              axisLine={false}
              width={55}
              domain={["auto", 0]}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "12px",
              }}
              formatter={(value: number) => [formatPercent(value), "Drawdown"]}
            />
            <Area
              type="monotone"
              dataKey="drawdown"
              stroke="#ff1744"
              strokeWidth={2}
              fill="url(#drawdownGradient)"
              dot={false}
              animationDuration={300}
            />
          </AreaChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
