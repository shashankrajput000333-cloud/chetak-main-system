import { useQuery } from "@tanstack/react-query";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";
import { Target } from "lucide-react";
import { riskApi } from "@/api/endpoints/risk";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatPercent, formatINR } from "@/lib/formatters";

const CHART_COLORS = [
  "#6366f1",
  "#0ea5e9",
  "#00c853",
  "#f59e0b",
  "#ff1744",
  "#8b5cf6",
  "#ec4899",
];

export function ConcentrationChart() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["concentration"],
    queryFn: () => riskApi.getConcentration().then((r) => r.data),
  });

  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <Target className="size-4" />
          Position Concentration
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {isLoading && <LoadingSkeleton rows={4} />}

        {isError && (
          <p className="text-sm text-[var(--color-text-muted)] text-center py-4">
            Failed to load concentration data
          </p>
        )}

        {data && data.entries.length === 0 && (
          <EmptyState
            title="No positions"
            description="Concentration data will appear when positions are open"
          />
        )}

        {data && data.entries.length > 0 && (
          <>
            {/* HHI + badge */}
            <div className="flex items-center gap-2">
              <span className="text-xs text-[var(--color-text-secondary)]">
                HHI: {data.hhi.toFixed(0)}
              </span>
              <Badge
                variant="secondary"
                className={`text-[10px] ${
                  data.is_concentrated
                    ? "bg-[var(--color-loss)]/20 text-[var(--color-loss)]"
                    : "bg-[var(--color-profit)]/20 text-[var(--color-profit)]"
                }`}
              >
                {data.is_concentrated ? "Concentrated" : "Diversified"}
              </Badge>
            </div>

            {/* Donut chart */}
            <div className="h-[180px]">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.entries}
                    dataKey="weight_pct"
                    nameKey="symbol"
                    cx="50%"
                    cy="50%"
                    innerRadius="55%"
                    outerRadius="85%"
                    paddingAngle={2}
                    strokeWidth={0}
                  >
                    {data.entries.map((_entry, index) => (
                      <Cell
                        key={index}
                        fill={CHART_COLORS[index % CHART_COLORS.length]}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      background: "var(--color-surface-2)",
                      border: "1px solid var(--color-border)",
                      borderRadius: "6px",
                      fontSize: 12,
                    }}
                    formatter={(value: number) => [`${value.toFixed(1)}%`, "Weight"]}
                    labelStyle={{ color: "var(--color-text-secondary)" }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>

            {/* Entries table */}
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[var(--color-border)]">
                    <th className="text-left py-1.5 text-[var(--color-text-muted)] font-medium">Symbol</th>
                    <th className="text-left py-1.5 text-[var(--color-text-muted)] font-medium">Sector</th>
                    <th className="text-right py-1.5 text-[var(--color-text-muted)] font-medium">Weight</th>
                    <th className="text-right py-1.5 text-[var(--color-text-muted)] font-medium">Value</th>
                  </tr>
                </thead>
                <tbody>
                  {data.entries.map((entry, i) => (
                    <tr key={i} className="border-b border-[var(--color-border)]/50">
                      <td className="py-1.5 text-[var(--color-text-primary)] flex items-center gap-1.5">
                        <span
                          className="w-2 h-2 rounded-full shrink-0"
                          style={{ backgroundColor: CHART_COLORS[i % CHART_COLORS.length] }}
                        />
                        {entry.symbol}
                      </td>
                      <td className="py-1.5 text-[var(--color-text-secondary)]">
                        {entry.sector}
                      </td>
                      <td className="py-1.5 text-right text-[var(--color-text-secondary)]">
                        {formatPercent(entry.weight_pct)}
                      </td>
                      <td className="py-1.5 text-right text-[var(--color-text-secondary)]">
                        {formatINR(entry.value)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
