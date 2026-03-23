import { useMemo } from "react";
import {
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  ZAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { REGIME_CONFIG } from "@/lib/constants";
import { formatINR } from "@/lib/formatters";
import type { TradeEntry } from "./types";

interface TradeScatterProps {
  trades: TradeEntry[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

interface ScatterPoint {
  x: number; // holding time in minutes
  y: number; // P&L in INR
  z: number; // quantity (for size)
  name: string;
  regime: string;
}

/**
 * TradeScatter -- Recharts ScatterChart showing trade distribution.
 *
 * x = holding time (minutes), y = P&L, color = regime at entry, size = quantity.
 * Zero P&L reference line for quick visual separation of winners/losers.
 */
export function TradeScatter({
  trades,
  isLoading,
  error,
  onRetry,
}: TradeScatterProps) {
  // Group by regime for colored scatter layers
  const regimeGroups = useMemo(() => {
    const groups: Record<string, ScatterPoint[]> = {};
    for (const trade of trades) {
      const regime = trade.regime ?? "NORMAL";
      if (!groups[regime]) groups[regime] = [];
      groups[regime].push({
        x: trade.holding_time_minutes ?? 0,
        y: trade.pnl ?? 0,
        z: trade.quantity,
        name: `${trade.symbol} ${trade.side}`,
        regime,
      });
    }
    return groups;
  }, [trades]);

  const regimeKeys = Object.keys(regimeGroups);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={trades.length === 0}
      onRetry={onRetry}
      heightClass="h-72"
      testId="trade-scatter"
    >
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
          <CartesianGrid
            strokeDasharray="3 3"
            stroke="var(--color-surface-3)"
          />
          <XAxis
            type="number"
            dataKey="x"
            name="Holding Time"
            unit="m"
            stroke="var(--color-text-muted)"
            fontSize={11}
            tickLine={false}
            axisLine={false}
            label={{
              value: "Holding Time (min)",
              position: "insideBottom",
              offset: -2,
              fill: "var(--color-text-muted)",
              fontSize: 10,
            }}
          />
          <YAxis
            type="number"
            dataKey="y"
            name="P&L"
            stroke="var(--color-text-muted)"
            fontSize={11}
            tickLine={false}
            axisLine={false}
            tickFormatter={(v: number) => formatINR(v)}
            width={70}
          />
          <ZAxis
            type="number"
            dataKey="z"
            range={[30, 200]}
            name="Quantity"
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-2)",
              border: "1px solid var(--color-surface-3)",
              borderRadius: "6px",
              fontSize: "12px",
            }}
            formatter={(value: number, name: string) => {
              if (name === "P&L") return [formatINR(value), name];
              if (name === "Holding Time") return [`${value}m`, name];
              return [value, name];
            }}
          />
          <ReferenceLine
            y={0}
            stroke="var(--color-text-muted)"
            strokeDasharray="4 4"
            strokeOpacity={0.5}
          />
          {regimeKeys.map((regime) => {
            const config = REGIME_CONFIG[regime];
            return (
              <Scatter
                key={regime}
                name={config?.label ?? regime}
                data={regimeGroups[regime]}
                fill={config?.color ?? "#8888a0"}
                fillOpacity={0.7}
                animationDuration={300}
              />
            );
          })}
        </ScatterChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
