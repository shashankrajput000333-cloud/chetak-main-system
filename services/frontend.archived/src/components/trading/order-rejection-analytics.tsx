/**
 * E9: Order Rejection Analytics — breakdown of OMS rejections.
 * Glass Cockpit pattern: read-only view of rejection reasons (pie),
 * hourly distribution, and overall rejection rate badge.
 */
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { cn } from "@/lib/utils";

export interface OrderRejectionData {
  reasons: { reason: string; count: number }[];
  hourly: { hour: string; count: number }[];
  rejectionRate: number;
}

interface OrderRejectionAnalyticsProps {
  data: OrderRejectionData;
  className?: string;
}

const PIE_COLORS = [
  "#ef4444", // red
  "#f97316", // orange
  "#eab308", // yellow
  "#6366f1", // indigo
  "#8b5cf6", // violet
  "#ec4899", // pink
  "#14b8a6", // teal
  "#64748b", // slate
];

function rateVariant(rate: number): "default" | "secondary" | "destructive" {
  if (rate > 5) return "destructive";
  if (rate >= 2) return "secondary";
  return "default";
}

function rateLabel(rate: number): string {
  if (rate > 5) return "High";
  if (rate >= 2) return "Moderate";
  return "Normal";
}

function CustomTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { name: string; value: number }[];
}) {
  if (!active || !payload?.[0]) return null;
  return (
    <div className="rounded-md border border-border/50 bg-card/95 px-3 py-1.5 shadow-lg backdrop-blur-sm">
      <p className="text-[11px] text-muted-foreground">{payload[0].name}</p>
      <p className="font-mono text-sm font-semibold tabular-nums text-foreground">
        {payload[0].value} rejection{payload[0].value !== 1 ? "s" : ""}
      </p>
    </div>
  );
}

export function OrderRejectionAnalytics({ data, className }: OrderRejectionAnalyticsProps) {
  const totalRejections = data.reasons.reduce((sum, r) => sum + r.count, 0);
  const variant = rateVariant(data.rejectionRate);

  return (
    <Card className={cn("h-full flex flex-col", className)} data-testid="order-rejection-analytics">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Order Rejections
        </CardTitle>
        <div className="flex items-center gap-2 pt-1">
          <Badge variant={variant} className="text-[10px]">
            {data.rejectionRate.toFixed(1)}% {rateLabel(data.rejectionRate)}
          </Badge>
          <span className="text-[11px] text-muted-foreground">
            {totalRejections} total
          </span>
        </div>
      </CardHeader>

      <CardContent className="flex-1 space-y-4">
        {/* Pie chart */}
        {data.reasons.length > 0 ? (
          <div className="flex items-start gap-4">
            <div className="w-[140px] h-[140px] shrink-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.reasons}
                    dataKey="count"
                    nameKey="reason"
                    cx="50%"
                    cy="50%"
                    outerRadius={60}
                    innerRadius={30}
                    strokeWidth={1}
                    stroke="hsl(var(--border))"
                  >
                    {data.reasons.map((_, i) => (
                      <Cell
                        key={`cell-${i}`}
                        fill={PIE_COLORS[i % PIE_COLORS.length]}
                      />
                    ))}
                  </Pie>
                  <Tooltip content={<CustomTooltip />} />
                </PieChart>
              </ResponsiveContainer>
            </div>

            {/* Legend */}
            <div className="space-y-1.5 flex-1 min-w-0">
              {data.reasons.map((r, i) => (
                <div key={r.reason} className="flex items-center gap-2 text-xs">
                  <div
                    className="h-2.5 w-2.5 rounded-full shrink-0"
                    style={{ backgroundColor: PIE_COLORS[i % PIE_COLORS.length] }}
                  />
                  <span className="text-muted-foreground truncate flex-1">{r.reason}</span>
                  <span className="font-mono tabular-nums shrink-0">{r.count}</span>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground text-center py-6">
            No rejections recorded
          </p>
        )}

        {/* Hourly distribution */}
        {data.hourly.length > 0 && (
          <div className="space-y-1.5">
            <span className="text-[11px] text-muted-foreground font-medium">Hourly</span>
            <div className="flex items-end gap-0.5 h-10">
              {data.hourly.map((h) => {
                const maxCount = Math.max(...data.hourly.map((x) => x.count), 1);
                const heightPct = (h.count / maxCount) * 100;
                return (
                  <div
                    key={h.hour}
                    className="flex-1 flex flex-col items-center gap-0.5"
                    title={`${h.hour}: ${h.count}`}
                  >
                    <div
                      className={cn(
                        "w-full rounded-t-sm min-h-[2px]",
                        h.count > 0 ? "bg-loss/70" : "bg-muted",
                      )}
                      style={{ height: `${Math.max(heightPct, 5)}%` }}
                    />
                    <span className="text-[8px] text-muted-foreground">{h.hour}</span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
