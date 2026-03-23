import { useMemo } from "react";
import {
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  ZAxis,
  Legend,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { formatINR } from "@/lib/formatters";
import { REGIME_CONFIG } from "@/lib/constants";
import { useSimulationStore } from "./useSimulationStore";
import type { TradeScatterPoint } from "./types";

const REGIME_COLORS: Record<string, string> = {
  TRENDING_UP: "#00c853",
  TRENDING_DOWN: "#ff1744",
  LOW_VOL: "#0ea5e9",
  HIGH_VOL: "#f59e0b",
  CRISIS: "#ff1744",
  NORMAL: "#8888a0",
};

/**
 * TradeScatterSim -- Scatter chart of backtest trades.
 * x = holding time (minutes), y = P&L, color = regime, size = qty.
 */
export function TradeScatterSim() {
  const result = useSimulationStore((s) => s.backtestResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const trades: TradeScatterPoint[] = result?.trades ?? [];

  // Group trades by regime for colored scatter series
  const regimeGroups = useMemo(() => {
    const groups: Record<string, TradeScatterPoint[]> = {};
    for (const t of trades) {
      const key = t.regime ?? "NORMAL";
      if (!groups[key]) groups[key] = [];
      groups[key].push(t);
    }
    return groups;
  }, [trades]);

  return (
    <div className="p-3 h-full" data-testid="trade-scatter-widget">
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={trades.length === 0}
        heightClass="h-full"
        testId="trade-scatter-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--color-surface-3)"
            />
            <XAxis
              type="number"
              dataKey="holding_minutes"
              name="Holding (min)"
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              label={{
                value: "Holding Time (min)",
                position: "insideBottom",
                offset: -2,
                style: { fontSize: 9, fill: "var(--color-text-muted)" },
              }}
            />
            <YAxis
              type="number"
              dataKey="pnl"
              name="P&L"
              tickFormatter={(v: number) => formatINR(v)}
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              width={60}
            />
            <ZAxis type="number" dataKey="qty" range={[20, 200]} name="Qty" />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              formatter={(value: number, name: string) => {
                if (name === "P&L") return [formatINR(value), name];
                return [value, name];
              }}
            />
            <Legend wrapperStyle={{ fontSize: "10px" }} />
            {Object.entries(regimeGroups).map(([regime, points]) => (
              <Scatter
                key={regime}
                name={REGIME_CONFIG[regime]?.label ?? regime}
                data={points}
                fill={REGIME_COLORS[regime] ?? "#8888a0"}
                fillOpacity={0.7}
                animationDuration={300}
              />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
