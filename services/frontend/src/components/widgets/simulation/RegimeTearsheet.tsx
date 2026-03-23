import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { formatPercent } from "@/lib/formatters";
import { REGIME_CONFIG } from "@/lib/constants";
import { useSimulationStore } from "./useSimulationStore";
import type { RegimePerformanceRow } from "./types";

/**
 * RegimeTearsheet -- Regime-conditional strategy performance.
 * Table: rows = regimes (5), columns = Sharpe, Win%, Trades, MaxDD, Time%.
 * Plus a stacked bar chart of P&L contribution by regime.
 */
export function RegimeTearsheet() {
  const result = useSimulationStore((s) => s.backtestResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const rows: RegimePerformanceRow[] = result?.regime_performance ?? [];

  return (
    <div className="p-3 h-full flex flex-col gap-3" data-testid="regime-tearsheet-widget">
      {/* Table */}
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={rows.length === 0}
        heightClass="h-auto"
        testId="regime-tearsheet-table"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-xs" data-testid="regime-table">
            <thead>
              <tr className="border-b border-[var(--color-surface-3)]">
                <th className="text-left py-1.5 px-2 text-[var(--color-text-muted)] font-medium">
                  Regime
                </th>
                <th className="text-right py-1.5 px-2 text-[var(--color-text-muted)] font-medium font-mono">
                  Sharpe
                </th>
                <th className="text-right py-1.5 px-2 text-[var(--color-text-muted)] font-medium font-mono">
                  Win%
                </th>
                <th className="text-right py-1.5 px-2 text-[var(--color-text-muted)] font-medium font-mono">
                  Trades
                </th>
                <th className="text-right py-1.5 px-2 text-[var(--color-text-muted)] font-medium font-mono">
                  MaxDD
                </th>
                <th className="text-right py-1.5 px-2 text-[var(--color-text-muted)] font-medium font-mono">
                  Time%
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const cfg =
                  REGIME_CONFIG[row.regime] ??
                  REGIME_CONFIG.NORMAL;
                return (
                  <tr
                    key={row.regime}
                    className="border-b border-[var(--color-surface-3)] hover:bg-white/[0.03] transition-colors"
                  >
                    <td className="py-1.5 px-2">
                      <Badge
                        variant="outline"
                        className="text-[10px] font-mono"
                        style={{
                          color: cfg.color,
                          borderColor: cfg.color,
                          backgroundColor: cfg.bg,
                        }}
                      >
                        {cfg.label}
                      </Badge>
                    </td>
                    <td
                      className={cn(
                        "text-right py-1.5 px-2 font-mono",
                        row.sharpe >= 0
                          ? "text-[var(--color-profit)]"
                          : "text-[var(--color-loss)]",
                      )}
                    >
                      {row.sharpe.toFixed(2)}
                    </td>
                    <td className="text-right py-1.5 px-2 font-mono text-[var(--color-text-primary)]">
                      {formatPercent(row.win_pct)}
                    </td>
                    <td className="text-right py-1.5 px-2 font-mono text-[var(--color-text-primary)]">
                      {row.trades}
                    </td>
                    <td className="text-right py-1.5 px-2 font-mono text-[var(--color-loss)]">
                      {formatPercent(row.max_dd)}
                    </td>
                    <td className="text-right py-1.5 px-2 font-mono text-[var(--color-text-secondary)]">
                      {formatPercent(row.time_pct)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </ChartWrapper>

      {/* P&L contribution stacked bar */}
      {rows.length > 0 && (
        <div className="flex-1 min-h-[120px]" data-testid="regime-pnl-bar">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={rows}
              margin={{ top: 4, right: 8, bottom: 0, left: 0 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke="var(--color-surface-3)"
                vertical={false}
              />
              <XAxis
                dataKey="regime"
                tickFormatter={(v: string) =>
                  REGIME_CONFIG[v]?.label ?? v
                }
                stroke="var(--color-text-muted)"
                fontSize={10}
                tickLine={false}
                axisLine={false}
              />
              <YAxis
                stroke="var(--color-text-muted)"
                fontSize={10}
                tickLine={false}
                axisLine={false}
                width={45}
                tickFormatter={(v: number) => `${v.toFixed(0)}%`}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "var(--color-surface-2)",
                  border: "1px solid var(--color-surface-3)",
                  borderRadius: "6px",
                  fontSize: "11px",
                }}
                formatter={(value: number) => [`${value.toFixed(1)}%`, "P&L Contribution"]}
              />
              <Legend wrapperStyle={{ fontSize: "10px" }} />
              <Bar
                dataKey="pnl_contribution"
                name="P&L %"
                fill="var(--color-primary)"
                radius={[3, 3, 0, 0]}
                animationDuration={300}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
