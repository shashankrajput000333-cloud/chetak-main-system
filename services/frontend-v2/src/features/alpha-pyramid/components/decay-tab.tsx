import { useState } from "react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useAlphaDecay } from "../hooks";
import {
  CHART_TOOLTIP_STYLE,
  CHART_GRID_STYLE,
  CHART_AXIS_TICK,
  CHART_AXIS_LINE,
} from "../chart-theme";

const STRATEGIES = [
  { id: "ema_crossover", label: "EMA Crossover" },
  { id: "mean_reversion", label: "Mean Reversion" },
  { id: "momentum", label: "Momentum" },
  { id: "breakout", label: "Breakout" },
];

export function DecayTab() {
  const [strategyId, setStrategyId] = useState("ema_crossover");
  const { data, isLoading, isError } = useAlphaDecay(strategyId);

  return (
    <div className="space-y-4 pt-4">
      {/* Strategy Selector */}
      <div className="flex items-center gap-3 animate-fade-in">
        <label htmlFor="decay-strategy-select" className="text-sm text-[var(--color-text-secondary)]">Strategy:</label>
        <select
          id="decay-strategy-select"
          aria-label="Select strategy for alpha decay analysis"
          value={strategyId}
          onChange={(e) => setStrategyId(e.target.value)}
          className="bg-[var(--color-surface-1)] border border-[var(--color-border)] rounded-md px-3 py-1.5 text-sm text-[var(--color-text-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)]"
        >
          {STRATEGIES.map((s) => (
            <option key={s.id} value={s.id}>{s.label}</option>
          ))}
        </select>
      </div>

      {isLoading && <LoadingSkeleton rows={6} />}
      {isError && <EmptyState title="Alpha decay data unavailable" description={`No data for strategy: ${strategyId}`} />}
      {data && (
        <>
          {/* Half-life KPI */}
          <Card className="border border-[var(--color-border)] hover:border-[var(--color-primary)]/30 transition-colors duration-200 animate-fade-in bg-[var(--color-primary-muted)]">
            <CardContent className="p-4">
              <p className="text-xs text-[var(--color-text-secondary)] mb-1">Decay Half-Life</p>
              <p className="text-3xl font-semibold font-mono tabular-nums text-[var(--color-primary)]">
                {data.decay_half_life_min} min
              </p>
            </CardContent>
          </Card>

          {/* Decay Curve */}
          <Card className="border border-[var(--color-border)] animate-fade-in" style={{ animationDelay: "50ms" }}>
            <CardHeader className="py-3">
              <CardTitle className="text-sm font-medium">Alpha Decay Curve</CardTitle>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={320}>
                <AreaChart
                  data={data.decay_curve}
                  margin={{ top: 10, right: 20, left: 10, bottom: 5 }}
                >
                  <CartesianGrid {...CHART_GRID_STYLE} />
                  <XAxis
                    dataKey="minutes_after_signal"
                    tick={CHART_AXIS_TICK}
                    axisLine={CHART_AXIS_LINE}
                    label={{
                      value: "Minutes After Signal",
                      position: "insideBottomRight",
                      offset: -5,
                      style: { fill: "var(--color-text-muted)", fontSize: 11 },
                    }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={CHART_AXIS_TICK}
                    axisLine={CHART_AXIS_LINE}
                    tickFormatter={(v: number) => `${v}%`}
                  />
                  <Tooltip
                    contentStyle={CHART_TOOLTIP_STYLE}
                    formatter={(value: number) => [`${value}%`, "Remaining Alpha"]}
                    labelFormatter={(label: number) => `${label} min`}
                  />
                  <defs>
                    <linearGradient id="decayGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-primary)" stopOpacity={0.4} />
                      <stop offset="100%" stopColor="var(--color-primary)" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <ReferenceLine
                    y={50}
                    stroke="var(--color-loss)"
                    strokeDasharray="5 5"
                    label={{
                      value: "50% (Half-Life)",
                      position: "insideTopRight",
                      style: { fill: "var(--color-loss)", fontSize: 11 },
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="remaining_alpha_pct"
                    stroke="var(--color-primary)"
                    fill="url(#decayGradient)"
                    strokeWidth={2}
                    activeDot={{
                      r: 5,
                      fill: "var(--color-primary)",
                      style: { filter: "drop-shadow(0 0 4px var(--color-primary))" },
                    }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
