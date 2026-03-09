import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import { BarChart3, TrendingUp } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatPnL, formatPercent, formatCompact } from "@/lib/formatters";
import type { AttributionResponse } from "@/types/analytics";

interface AttributionChartProps {
  data: AttributionResponse;
}

const PROFIT_COLOR = "#00c853";
const LOSS_COLOR = "#ff1744";

const tooltipStyle = {
  background: "var(--color-surface-2)",
  border: "1px solid var(--color-border)",
  borderRadius: "6px",
  fontSize: 12,
};

export function AttributionChart({ data }: AttributionChartProps) {
  const statCards = [
    { label: "Total P&L", value: formatPnL(data.total_pnl), color: data.total_pnl >= 0 ? PROFIT_COLOR : LOSS_COLOR },
    { label: "Total Trades", value: data.total_trades.toLocaleString("en-IN"), color: "var(--color-text-primary)" },
    { label: "Win Rate", value: formatPercent(data.win_rate), color: "var(--color-primary)" },
    { label: "Sharpe Ratio", value: data.sharpe_ratio.toFixed(2), color: "var(--color-primary)" },
  ];

  return (
    <div className="space-y-4">
      {/* Summary stat cards */}
      <div className="grid grid-cols-4 gap-4">
        {statCards.map((stat) => (
          <Card key={stat.label}>
            <CardContent className="py-4">
              <p className="text-xs text-[var(--color-text-muted)] mb-1">{stat.label}</p>
              <p className="text-xl font-semibold font-mono" style={{ color: stat.color }}>
                {stat.value}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Bar charts side by side */}
      <div className="grid grid-cols-2 gap-4">
        {/* By Strategy */}
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-[var(--color-primary)]" />
              By Strategy
            </CardTitle>
          </CardHeader>
          <CardContent>
            {data.by_strategy.length === 0 ? (
              <p className="text-sm text-[var(--color-text-muted)] text-center py-8">
                No strategy data
              </p>
            ) : (
              <ResponsiveContainer
                width="100%"
                height={Math.max(200, data.by_strategy.length * 40)}
              >
                <BarChart
                  data={data.by_strategy}
                  layout="vertical"
                  margin={{ top: 5, right: 20, bottom: 5, left: 10 }}
                >
                  <XAxis
                    type="number"
                    tick={{ fontSize: 11, fill: "var(--color-text-muted)" }}
                    tickFormatter={(v: number) => formatCompact(v)}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="strategy_id"
                    tick={{ fontSize: 11, fill: "var(--color-text-secondary)" }}
                    axisLine={false}
                    tickLine={false}
                    width={120}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(value: number) => [formatPnL(value), "P&L"]}
                    labelStyle={{ color: "var(--color-text-secondary)" }}
                  />
                  <Bar dataKey="pnl" radius={[0, 4, 4, 0]}>
                    {data.by_strategy.map((entry) => (
                      <Cell
                        key={entry.strategy_id}
                        fill={entry.pnl >= 0 ? PROFIT_COLOR : LOSS_COLOR}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        {/* By Symbol */}
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-[var(--color-primary)]" />
              By Symbol
            </CardTitle>
          </CardHeader>
          <CardContent>
            {data.by_symbol.length === 0 ? (
              <p className="text-sm text-[var(--color-text-muted)] text-center py-8">
                No symbol data
              </p>
            ) : (
              <ResponsiveContainer
                width="100%"
                height={Math.max(200, data.by_symbol.length * 40)}
              >
                <BarChart
                  data={data.by_symbol}
                  layout="vertical"
                  margin={{ top: 5, right: 20, bottom: 5, left: 10 }}
                >
                  <XAxis
                    type="number"
                    tick={{ fontSize: 11, fill: "var(--color-text-muted)" }}
                    tickFormatter={(v: number) => formatCompact(v)}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="symbol"
                    tick={{ fontSize: 11, fill: "var(--color-text-secondary)" }}
                    axisLine={false}
                    tickLine={false}
                    width={120}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(value: number) => [formatPnL(value), "P&L"]}
                    labelStyle={{ color: "var(--color-text-secondary)" }}
                  />
                  <Bar dataKey="pnl" radius={[0, 4, 4, 0]}>
                    {data.by_symbol.map((entry) => (
                      <Cell
                        key={entry.symbol}
                        fill={entry.pnl >= 0 ? PROFIT_COLOR : LOSS_COLOR}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
