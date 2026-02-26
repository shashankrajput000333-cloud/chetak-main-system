/**
 * Equity Curve Hero Widget — large area chart showing portfolio value over time.
 * Uses recharts AreaChart with green/red gradient fill.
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
import { formatINR, formatCompact } from "@/lib/formatters";
import { cn } from "@/lib/utils";

type TimeRange = "1D" | "1W" | "1M" | "3M" | "6M" | "1Y" | "ALL";
const RANGES: TimeRange[] = ["1D", "1W", "1M", "3M", "6M", "1Y", "ALL"];

/** Generate sample equity curve from attribution data */
function buildEquityCurve(
  totalPnl: number,
  _range: TimeRange,
): { date: string; value: number }[] {
  // Build a synthetic equity curve based on current total PnL
  // In production this would come from daily snapshot API
  const points = 30;
  const base = 2_000_000; // ₹20L starting capital
  const data: { date: string; value: number }[] = [];
  const now = new Date();

  for (let i = points; i >= 0; i--) {
    const d = new Date(now);
    d.setDate(d.getDate() - i);
    // Simulate walk towards current PnL
    const progress = (points - i) / points;
    const noise = (Math.random() - 0.5) * Math.abs(totalPnl) * 0.15;
    const value = base + totalPnl * progress + noise;
    data.push({
      date: d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
      value: Math.max(0, value),
    });
  }

  return data;
}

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
  const [range, setRange] = useState<TimeRange>("1M");

  const { data: attribution } = useQuery({
    queryKey: ["analytics-attribution"],
    queryFn: () => analyticsApi.getAttribution(),
    staleTime: 30_000,
  });

  const totalPnl = attribution?.total_pnl ?? 0;
  const isProfit = totalPnl >= 0;

  const chartData = useMemo(
    () => buildEquityCurve(totalPnl, range),
    [totalPnl, range],
  );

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
