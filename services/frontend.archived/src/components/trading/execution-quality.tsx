/**
 * E4: Execution Quality Panel — slippage waterfall + fill quality trend.
 * Glass Cockpit pattern: read-only view decomposing total slippage
 * into market impact, timing cost, and venue cost components.
 */
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  LineChart,
  Line,
} from "recharts";
import { cn } from "@/lib/utils";

export interface ExecutionQualityData {
  marketImpact: number;
  timing: number;
  venue: number;
  total: number;
  fillQualityTrend: { date: string; score: number }[];
}

interface ExecutionQualityProps {
  data: ExecutionQualityData;
  className?: string;
}

function slippageColor(bps: number): string {
  const abs = Math.abs(bps);
  if (abs <= 2) return "text-profit";
  if (abs <= 5) return "text-warn";
  return "text-loss";
}

function WaterfallTooltip({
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
        {payload[0].value.toFixed(2)} bps
      </p>
    </div>
  );
}

function TrendTooltip({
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
        {(payload[0].value * 100).toFixed(0)}%
      </p>
    </div>
  );
}

export function ExecutionQualityPanel({ data, className }: ExecutionQualityProps) {
  const waterfallData = [
    { name: "Market Impact", value: data.marketImpact, fill: "#ef4444" },
    { name: "Timing", value: data.timing, fill: "#f97316" },
    { name: "Venue", value: data.venue, fill: "#6366f1" },
    { name: "Total", value: data.total, fill: Math.abs(data.total) <= 3 ? "#10b981" : "#ef4444" },
  ];

  const avgScore =
    data.fillQualityTrend.length > 0
      ? data.fillQualityTrend.reduce((s, d) => s + d.score, 0) / data.fillQualityTrend.length
      : 0;

  return (
    <Card className={cn("h-full flex flex-col", className)} data-testid="execution-quality-panel">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Execution Quality
        </CardTitle>
        <div className="flex items-center gap-2 pt-1">
          <span className="text-xs text-muted-foreground">Total slippage:</span>
          <span className={cn("font-mono text-sm font-medium tabular-nums", slippageColor(data.total))}>
            {data.total.toFixed(2)} bps
          </span>
          {data.fillQualityTrend.length > 0 && (
            <Badge variant="outline" className="text-[10px] ml-auto">
              Avg fill: {(avgScore * 100).toFixed(0)}%
            </Badge>
          )}
        </div>
      </CardHeader>

      <CardContent className="flex-1 space-y-4">
        {/* Slippage waterfall bar chart */}
        <div className="space-y-1.5">
          <span className="text-[11px] text-muted-foreground font-medium">Slippage Decomposition</span>
          <div className="h-[120px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={waterfallData} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
                <XAxis
                  dataKey="name"
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "#64748b", fontSize: 10 }}
                />
                <YAxis
                  axisLine={false}
                  tickLine={false}
                  tick={{ fill: "#64748b", fontSize: 10 }}
                  tickFormatter={(v: number) => `${v}`}
                  width={30}
                />
                <Tooltip content={<WaterfallTooltip />} />
                <Bar dataKey="value" radius={[2, 2, 0, 0]}>
                  {waterfallData.map((entry) => (
                    <Cell key={entry.name} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Fill quality trend line */}
        {data.fillQualityTrend.length > 0 && (
          <div className="space-y-1.5">
            <span className="text-[11px] text-muted-foreground font-medium">Fill Quality Trend</span>
            <div className="h-[80px]">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.fillQualityTrend} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
                  <XAxis
                    dataKey="date"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fill: "#64748b", fontSize: 9 }}
                  />
                  <YAxis hide domain={[0, 1]} />
                  <Tooltip content={<TrendTooltip />} />
                  <Line
                    type="monotone"
                    dataKey="score"
                    stroke="#10b981"
                    strokeWidth={1.5}
                    dot={false}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
