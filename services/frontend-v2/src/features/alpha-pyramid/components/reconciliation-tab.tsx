import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useReconciliation, useBacktestComparison } from "../hooks";
import { formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";

function AccuracyChart() {
  const { data, isLoading, isError } = useReconciliation();

  if (isLoading) return <LoadingSkeleton rows={5} />;
  if (isError || !data) return <EmptyState title="Reconciliation data unavailable" />;

  return (
    <Card>
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center justify-between">
          <span>Learning Log ({data.period_days}d)</span>
          <span className="text-xs font-mono text-[var(--color-text-muted)]">
            Overall: {formatPercent(data.overall_accuracy * 100)}
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={240}>
          <LineChart data={data.entries} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
            <XAxis
              dataKey="date"
              tick={{ fill: "var(--color-text-secondary)", fontSize: 11 }}
              axisLine={{ stroke: "var(--color-border)" }}
            />
            <YAxis
              domain={[0.3, 0.8]}
              tick={{ fill: "var(--color-text-secondary)", fontSize: 11 }}
              axisLine={{ stroke: "var(--color-border)" }}
              tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-1)",
                border: "1px solid var(--color-border)",
                borderRadius: 8,
                color: "var(--color-text-primary)",
              }}
              formatter={(value: number) => [formatPercent(value * 100), "Accuracy"]}
            />
            <Line
              type="monotone"
              dataKey="accuracy"
              stroke="#20808D"
              strokeWidth={2}
              dot={{ fill: "#20808D", r: 3 }}
              activeDot={{ r: 5 }}
            />
          </LineChart>
        </ResponsiveContainer>

        {/* Entries table */}
        <div className="overflow-auto max-h-48 mt-4">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-[var(--color-surface-1)]">
              <tr className="border-b border-[var(--color-border)]">
                <th scope="col" className="px-2 py-1.5 text-left text-[var(--color-text-secondary)]">Date</th>
                <th scope="col" className="px-2 py-1.5 text-right text-[var(--color-text-secondary)]">Accuracy</th>
                <th scope="col" className="px-2 py-1.5 text-right text-[var(--color-text-secondary)]">Profit Factor</th>
                <th scope="col" className="px-2 py-1.5 text-right text-[var(--color-text-secondary)]">Sharpe Est.</th>
              </tr>
            </thead>
            <tbody>
              {data.entries.map((e) => (
                <tr key={e.date} className="border-b border-[var(--color-border)]/50">
                  <td className="px-2 py-1.5 text-[var(--color-text-primary)]">{e.date}</td>
                  <td className="px-2 py-1.5 text-right font-mono tabular-nums">
                    {formatPercent(e.accuracy * 100)}
                  </td>
                  <td className="px-2 py-1.5 text-right font-mono tabular-nums">
                    {e.profit_factor.toFixed(2)}
                  </td>
                  <td className="px-2 py-1.5 text-right font-mono tabular-nums">
                    {e.sharpe_estimate.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

function BacktestGap() {
  const { data, isLoading, isError } = useBacktestComparison();

  if (isLoading) return <LoadingSkeleton rows={2} />;
  if (isError || !data) return <EmptyState title="Backtest comparison unavailable" />;

  const gapDanger = Math.abs(data.gap) > 0.3;

  return (
    <Card>
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium">Backtest vs Live</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 gap-4">
          <div className="bg-[var(--color-surface-2)] rounded-lg p-4">
            <p className="text-xs text-[var(--color-text-secondary)] mb-1">Backtest Sharpe</p>
            <p className="text-2xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {data.backtest_sharpe.toFixed(2)}
            </p>
          </div>
          <div className="bg-[var(--color-surface-2)] rounded-lg p-4">
            <p className="text-xs text-[var(--color-text-secondary)] mb-1">Live Sharpe</p>
            <p className="text-2xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {data.live_sharpe.toFixed(2)}
            </p>
          </div>
        </div>
        <div
          role="status"
          aria-label={`Backtest gap: ${data.gap > 0 ? "+" : ""}${data.gap.toFixed(2)}${gapDanger ? " — significant divergence" : ""}`}
          className={cn(
          "mt-4 rounded-lg p-3 text-center text-sm font-mono",
          gapDanger
            ? "bg-red-500/15 text-red-400 border border-red-500/30"
            : "bg-[var(--color-profit)]/15 text-[var(--color-profit)] border border-[var(--color-profit)]/30",
        )}>
          Gap: {data.gap > 0 ? "+" : ""}{data.gap.toFixed(2)}
          {gapDanger && " — Significant divergence detected"}
        </div>
      </CardContent>
    </Card>
  );
}

export function ReconciliationTab() {
  return (
    <div className="space-y-4 pt-4">
      <AccuracyChart />
      <BacktestGap />
    </div>
  );
}
