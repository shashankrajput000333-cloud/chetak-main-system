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
      <div className="flex items-center gap-3">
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
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-[var(--color-text-secondary)] mb-1">Decay Half-Life</p>
              <p className="text-2xl font-semibold font-mono tabular-nums text-[var(--color-primary)]">
                {data.decay_half_life_min} min
              </p>
            </CardContent>
          </Card>

          {/* Decay Curve */}
          <Card>
            <CardHeader className="py-3">
              <CardTitle className="text-sm font-medium">Alpha Decay Curve</CardTitle>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={320}>
                <AreaChart
                  data={data.decay_curve}
                  margin={{ top: 10, right: 20, left: 10, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                  <XAxis
                    dataKey="minutes_after_signal"
                    tick={{ fill: "var(--color-text-secondary)", fontSize: 12 }}
                    axisLine={{ stroke: "var(--color-border)" }}
                    label={{
                      value: "Minutes After Signal",
                      position: "insideBottomRight",
                      offset: -5,
                      style: { fill: "var(--color-text-muted)", fontSize: 11 },
                    }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={{ fill: "var(--color-text-secondary)", fontSize: 12 }}
                    axisLine={{ stroke: "var(--color-border)" }}
                    tickFormatter={(v: number) => `${v}%`}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "var(--color-surface-1)",
                      border: "1px solid var(--color-border)",
                      borderRadius: 8,
                      color: "var(--color-text-primary)",
                    }}
                    formatter={(value: number) => [`${value}%`, "Remaining Alpha"]}
                    labelFormatter={(label: number) => `${label} min`}
                  />
                  <ReferenceLine
                    y={50}
                    stroke="#ef4444"
                    strokeDasharray="5 5"
                    label={{
                      value: "50% (Half-Life)",
                      position: "insideTopRight",
                      style: { fill: "#ef4444", fontSize: 11 },
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="remaining_alpha_pct"
                    stroke="#20808D"
                    fill="#20808D"
                    fillOpacity={0.2}
                    strokeWidth={2}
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
