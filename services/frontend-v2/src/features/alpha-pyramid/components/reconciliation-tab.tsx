import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ReferenceArea,
  ResponsiveContainer,
} from "recharts";
import { TrendingUp, TrendingDown } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useReconciliation, useBacktestComparison } from "../hooks";
import { formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import {
  CHART_TOOLTIP_STYLE,
  CHART_GRID_STYLE,
  CHART_AXIS_TICK,
  CHART_AXIS_LINE,
} from "../chart-theme";

function AccuracyChart() {
  const { data, isLoading, isError } = useReconciliation();

  if (isLoading) return <LoadingSkeleton rows={5} />;
  if (isError || !data) return <EmptyState title="Reconciliation data unavailable" />;

  return (
    <Card className="border border-[var(--color-border)] animate-fade-in">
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
            <CartesianGrid {...CHART_GRID_STYLE} />
            <XAxis
              dataKey="date"
              tick={CHART_AXIS_TICK}
              axisLine={CHART_AXIS_LINE}
            />
            <YAxis
              domain={[0.3, 0.8]}
              tick={CHART_AXIS_TICK}
              axisLine={CHART_AXIS_LINE}
              tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
            />
            <Tooltip
              contentStyle={CHART_TOOLTIP_STYLE}
              formatter={(value: number) => [formatPercent(value * 100), "Accuracy"]}
            />
            {/* Acceptable range shaded region */}
            <ReferenceArea
              y1={0.5}
              y2={0.6}
              fill="var(--color-primary)"
              fillOpacity={0.06}
              label={{
                value: "Acceptable",
                position: "insideTopLeft",
                style: { fill: "var(--color-text-muted)", fontSize: 10 },
              }}
            />
            {/* Overall accuracy reference line */}
            <ReferenceLine
              y={data.overall_accuracy}
              stroke="var(--color-warn)"
              strokeDasharray="4 4"
              strokeOpacity={0.7}
              label={{
                value: `Overall ${formatPercent(data.overall_accuracy * 100)}`,
                position: "insideTopRight",
                style: { fill: "var(--color-warn)", fontSize: 10 },
              }}
            />
            <Line
              type="monotone"
              dataKey="accuracy"
              stroke="var(--color-primary)"
              strokeWidth={2}
              dot={{ fill: "var(--color-primary)", r: 3 }}
              activeDot={{
                r: 5,
                fill: "var(--color-primary)",
                style: { filter: "drop-shadow(0 0 4px var(--color-primary))" },
              }}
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
              {data.entries.map((e, idx) => (
                <tr
                  key={e.date}
                  className={cn(
                    "border-b border-[var(--color-border)]/50 hover:bg-[var(--color-surface-2)] transition-colors duration-150",
                    idx % 2 === 0 && "bg-[var(--color-surface-1)]/50",
                  )}
                >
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
  const TrendIcon = data.gap > 0 ? TrendingUp : TrendingDown;

  return (
    <Card className="animate-fade-in" style={{ animationDelay: "50ms" }}>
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
            "mt-4 rounded-lg p-3 text-center text-sm font-mono flex items-center justify-center gap-2",
            gapDanger
              ? "bg-[var(--color-loss)]/15 text-[var(--color-loss)] border border-[var(--color-loss)]/30 animate-pulse-glow"
              : "bg-[var(--color-profit)]/15 text-[var(--color-profit)] border border-[var(--color-profit)]/30",
          )}
        >
          <TrendIcon size={14} aria-hidden="true" />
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
