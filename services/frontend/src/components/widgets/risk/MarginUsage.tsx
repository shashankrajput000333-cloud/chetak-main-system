import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  ResponsiveContainer,
  Tooltip,
  CartesianGrid,
  Legend,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useRiskMetrics } from "@/hooks/queries/useRisk";
import { formatINR, formatCompact } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface MarginData {
  margin_used?: number;
  margin_available?: number;
  margin_by_segment?: Array<{
    segment: string;
    product_type: string;
    used: number;
    available: number;
  }>;
}

interface ChartItem {
  name: string;
  used: number;
  available: number;
}

/**
 * Custom tooltip for margin chart.
 */
function MarginTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ dataKey?: string; value?: number; color?: string }>;
  label?: string;
}) {
  if (!active || !payload?.length) return null;

  return (
    <div
      className={cn(
        "bg-[var(--color-surface-2)] border border-[var(--color-surface-3)]",
        "rounded-md px-3 py-2 shadow-lg",
      )}
    >
      <p className="text-xs text-[var(--color-text-secondary)] mb-1">{label}</p>
      {payload.map((p) => (
        <p
          key={p.dataKey}
          className="font-mono text-xs"
          style={{ color: p.color }}
        >
          {p.dataKey === "used" ? "Used" : "Available"}: {formatINR(p.value ?? 0)}
        </p>
      ))}
    </div>
  );
}

/**
 * MarginUsage -- Stacked bar chart showing margin by segment.
 *
 * Shows used vs available margin across equity/F&O segments and MIS/CNC product types.
 * Data from useRiskMetrics() (refreshed every 5s).
 */
export function MarginUsage() {
  const { data, isLoading, error, refetch } = useRiskMetrics();

  const metrics = data as MarginData | undefined;
  const segments = metrics?.margin_by_segment ?? [];

  // Build chart data from segments, or create summary from totals
  let chartData: ChartItem[];
  if (segments.length > 0) {
    chartData = segments.map((s) => ({
      name: `${s.segment} ${s.product_type}`,
      used: s.used,
      available: s.available,
    }));
  } else {
    const used = metrics?.margin_used ?? 0;
    const available = metrics?.margin_available ?? 0;
    chartData = [{ name: "Total", used, available }];
  }

  const totalUsed = chartData.reduce((sum, d) => sum + d.used, 0);
  const totalAvailable = chartData.reduce((sum, d) => sum + d.available, 0);
  const totalCapacity = totalUsed + totalAvailable;
  const usagePct = totalCapacity > 0 ? (totalUsed / totalCapacity) * 100 : 0;

  return (
    <div className="p-3 h-full flex flex-col" data-testid="margin-usage">
      {/* Summary header */}
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs text-[var(--color-text-secondary)]">
          Margin Utilization
        </span>
        <span
          className={cn(
            "font-mono text-sm font-semibold",
            usagePct > 80
              ? "text-[var(--color-loss)]"
              : usagePct > 50
                ? "text-[#f59e0b]"
                : "text-[var(--color-text-primary)]",
          )}
          data-testid="margin-pct"
        >
          {usagePct.toFixed(1)}%
        </span>
      </div>

      <div className="flex items-center justify-between mb-2 text-[10px] text-[var(--color-text-muted)]">
        <span data-testid="margin-used">Used: {formatCompact(totalUsed)}</span>
        <span data-testid="margin-available">
          Available: {formatCompact(totalAvailable)}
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
          testId="margin-chart"
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} layout="vertical">
              <CartesianGrid
                strokeDasharray="3 3"
                stroke="var(--color-surface-3)"
                horizontal={false}
              />
              <XAxis
                type="number"
                tick={{ fontSize: 9, fill: "var(--color-text-muted)" }}
                axisLine={{ stroke: "var(--color-surface-3)" }}
                tickLine={false}
                tickFormatter={(v) => formatCompact(v)}
              />
              <YAxis
                type="category"
                dataKey="name"
                tick={{ fontSize: 9, fill: "var(--color-text-muted)" }}
                axisLine={{ stroke: "var(--color-surface-3)" }}
                tickLine={false}
                width={60}
              />
              <Tooltip content={<MarginTooltip />} />
              <Legend
                wrapperStyle={{ fontSize: 10, color: "var(--color-text-muted)" }}
              />
              <Bar
                dataKey="used"
                stackId="margin"
                fill="var(--color-primary)"
                radius={[0, 0, 0, 0]}
                name="Used"
              />
              <Bar
                dataKey="available"
                stackId="margin"
                fill="var(--color-surface-3)"
                radius={[0, 2, 2, 0]}
                name="Available"
              />
            </BarChart>
          </ResponsiveContainer>
        </ChartWrapper>
      </div>
    </div>
  );
}
