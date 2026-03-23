import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useRiskMetrics } from "@/hooks/queries/useRisk";
import { SEBI_OTR_LIMIT } from "@/lib/constants";
import { formatISTTime } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface OTRData {
  otr_count?: number;
  otr_history?: Array<{ timestamp: number; count: number }>;
}

/**
 * Custom tooltip for OTR chart.
 */
function OTRTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload?: { timestamp: number; count: number } }>;
}) {
  if (!active || !payload?.length) return null;
  const point = payload[0]?.payload;
  if (!point) return null;

  const isAboveLimit = point.count >= SEBI_OTR_LIMIT;

  return (
    <div
      className={cn(
        "bg-[var(--color-surface-2)] border border-[var(--color-surface-3)]",
        "rounded-md px-3 py-2 shadow-lg",
      )}
    >
      <p className="text-xs text-[var(--color-text-secondary)]">
        {formatISTTime(point.timestamp)}
      </p>
      <p
        className={cn(
          "font-mono text-sm font-semibold",
          isAboveLimit ? "text-[var(--color-loss)]" : "text-[var(--color-text-primary)]",
        )}
      >
        {point.count} orders/s
      </p>
    </div>
  );
}

/**
 * OTRMonitor -- Orders per second line chart with SEBI 50 threshold.
 *
 * Recharts LineChart with a red ReferenceLine at SEBI_OTR_LIMIT (50).
 * Polling every 5s via useRiskMetrics().
 */
export function OTRMonitor() {
  const { data, isLoading, error, refetch } = useRiskMetrics();

  const metrics = data as OTRData | undefined;
  const currentOTR = metrics?.otr_count ?? 0;
  const history = metrics?.otr_history ?? [];

  // If no history, create a single-point series from current count
  const chartData =
    history.length > 0
      ? history.map((h) => ({
          time: formatISTTime(h.timestamp),
          count: h.count,
          timestamp: h.timestamp,
        }))
      : [{ time: "now", count: currentOTR, timestamp: Date.now() }];

  const isAboveLimit = currentOTR >= SEBI_OTR_LIMIT;

  return (
    <div className="p-3 h-full flex flex-col" data-testid="otr-monitor">
      {/* Current OTR value */}
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs text-[var(--color-text-secondary)]">
          Current OTR
        </span>
        <span
          className={cn(
            "font-mono text-sm font-semibold",
            isAboveLimit
              ? "text-[var(--color-loss)]"
              : "text-[var(--color-text-primary)]",
          )}
          data-testid="otr-current"
        >
          {currentOTR} / {SEBI_OTR_LIMIT}
        </span>
      </div>

      {/* Chart */}
      <div className="flex-1 min-h-0">
        <ChartWrapper
          isLoading={isLoading}
          error={error instanceof Error ? error : null}
          isEmpty={chartData.length === 0}
          onRetry={() => refetch()}
          heightClass="h-full"
          testId="otr-chart"
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData}>
              <CartesianGrid
                strokeDasharray="3 3"
                stroke="var(--color-surface-3)"
                vertical={false}
              />
              <XAxis
                dataKey="time"
                tick={{ fontSize: 9, fill: "var(--color-text-muted)" }}
                axisLine={{ stroke: "var(--color-surface-3)" }}
                tickLine={false}
              />
              <YAxis
                domain={[0, Math.max(SEBI_OTR_LIMIT + 10, currentOTR + 10)]}
                tick={{ fontSize: 9, fill: "var(--color-text-muted)" }}
                axisLine={{ stroke: "var(--color-surface-3)" }}
                tickLine={false}
                width={30}
              />
              <ReferenceLine
                y={SEBI_OTR_LIMIT}
                stroke="var(--color-loss)"
                strokeDasharray="4 4"
                strokeWidth={1.5}
                label={{
                  value: `SEBI Limit (${SEBI_OTR_LIMIT})`,
                  position: "insideTopRight",
                  fill: "var(--color-loss)",
                  fontSize: 9,
                }}
              />
              <Tooltip content={<OTRTooltip />} />
              <Line
                type="monotone"
                dataKey="count"
                stroke={isAboveLimit ? "var(--color-loss)" : "var(--color-primary)"}
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </ChartWrapper>
      </div>
    </div>
  );
}
