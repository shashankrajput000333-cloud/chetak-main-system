/**
 * Equity Curve Hero Widget — large area chart showing portfolio value over time.
 * Uses real monthly P&L data from analytics API + attribution for current total.
 */
import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { analyticsApi } from "@/api/endpoints/analytics";
import { dashboardApi } from "@/api/endpoints/dashboard";
import { formatINR, formatCompact } from "@/lib/formatters";
import { cn } from "@/lib/utils";

type TimeRange = "1D" | "1W" | "1M" | "3M" | "6M" | "1Y" | "ALL";
const RANGES: TimeRange[] = ["1D", "1W", "1M", "3M", "6M", "1Y", "ALL"];

const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function CustomTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: { value: number }[];
  label?: string;
}) {
  if (!active || !payload?.[0]) return null;
  return (
    <div className="rounded-md border border-border/50 bg-card/95 px-3 py-1.5 shadow-lg backdrop-blur-sm">
      <p className="text-[11px] text-muted-foreground">{label}</p>
      <p className="font-mono text-sm font-semibold tabular-nums text-foreground">
        {formatINR(payload[0].value)}
      </p>
    </div>
  );
}

export function EquityCurveHero() {
  const [range, setRange] = useState<TimeRange>("ALL");

  const { data: attribution } = useQuery({
    queryKey: ["analytics-attribution"],
    queryFn: () => analyticsApi.getAttribution(),
    staleTime: 30_000,
  });
  // Real monthly P&L data for building equity curve
  const { data: monthly } = useQuery({
    queryKey: ["analytics-monthly"],
    queryFn: () => analyticsApi.getMonthly(),
    staleTime: 60_000,
  });
  // Dashboard summary for portfolio base value
  const { data: summary } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => dashboardApi.getSummary(),
    staleTime: 10_000,
  });

  const totalPnl = attribution?.total_pnl ?? 0;
  const isProfit = totalPnl >= 0;
  const baseCapital = summary?.portfolio_value
    ? summary.portfolio_value - totalPnl
    : 2_000_000; // fallback ₹20L

  // Build equity curve from real monthly entries
  const chartData = useMemo(() => {
    const entries = monthly?.entries ?? [];
    if (entries.length === 0) {
      // Fallback: show current value as single point
      return [{ date: "Now", value: baseCapital + totalPnl }];
    }

    // Sort chronologically
    const sorted = [...entries].sort((a, b) => a.year - b.year || a.month - b.month);

    // Filter by time range
    const now = new Date();
    const cutoff = new Date(now);
    switch (range) {
      case "1D": case "1W": cutoff.setMonth(cutoff.getMonth() - 1); break;
      case "1M": cutoff.setMonth(cutoff.getMonth() - 1); break;
      case "3M": cutoff.setMonth(cutoff.getMonth() - 3); break;
      case "6M": cutoff.setMonth(cutoff.getMonth() - 6); break;
      case "1Y": cutoff.setFullYear(cutoff.getFullYear() - 1); break;
      default: cutoff.setFullYear(2000); break; // ALL
    }

    const filtered = sorted.filter(
      (e) => new Date(e.year, e.month - 1) >= cutoff,
    );
    const data = filtered.length > 0 ? filtered : sorted;

    // Accumulate P&L on top of base capital
    let cumPnl = 0;
    return data.map((e) => {
      cumPnl += e.pnl;
      return {
        date: `${MONTH_NAMES[e.month - 1]} ${e.year % 100}`,
        value: baseCapital + cumPnl,
      };
    });
  }, [monthly?.entries, range, baseCapital, totalPnl]);

  const currentValue = chartData.length > 0 ? chartData[chartData.length - 1].value : 0;
  const startValue = chartData.length > 0 ? chartData[0].value : 0;
  const changePct = startValue > 0 ? ((currentValue - startValue) / startValue) * 100 : 0;
  const gradientId = isProfit ? "equityGradientProfit" : "equityGradientLoss";
  const strokeColor = isProfit ? "#10b981" : "#ef4444";

  return (
    <div className="flex h-full flex-col">
      {/* Header overlay with value + range selector */}
      <div className="flex items-start justify-between px-1 pb-2">
        <div>
          <p className="font-mono text-2xl font-bold tabular-nums text-foreground">
            {formatCompact(currentValue)}
          </p>
          <p
            className={cn(
              "font-mono text-sm tabular-nums",
              isProfit ? "text-profit" : "text-loss",
            )}
          >
            {changePct >= 0 ? "+" : ""}
            {changePct.toFixed(2)}%
          </p>
        </div>
        <ToggleGroup
          type="single"
          value={range}
          onValueChange={(v) => v && setRange(v as TimeRange)}
          className="gap-0"
        >
          {RANGES.map((r) => (
            <ToggleGroupItem
              key={r}
              value={r}
              size="sm"
              className="h-6 px-2 text-[11px]"
            >
              {r}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>

      {/* Chart */}
      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={strokeColor} stopOpacity={0.3} />
                <stop offset="95%" stopColor={strokeColor} stopOpacity={0} />
              </linearGradient>
            </defs>
            <XAxis
              dataKey="date"
              axisLine={false}
              tickLine={false}
              tick={{ fill: "#64748b", fontSize: 10 }}
              interval={Math.max(0, Math.floor(chartData.length / 6))}
              tickMargin={4}
            />
            <YAxis
              hide
              domain={["dataMin - 50000", "dataMax + 50000"]}
            />
            <Tooltip content={<CustomTooltip />} />
            <ReferenceLine
              y={startValue}
              stroke="#475569"
              strokeDasharray="3 3"
              strokeWidth={0.5}
            />
            <Area
              type="monotone"
              dataKey="value"
              stroke={strokeColor}
              strokeWidth={2}
              fillOpacity={1}
              fill={`url(#${gradientId})`}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
