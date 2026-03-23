import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Cell,
  ReferenceLine,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { formatINR } from "@/lib/formatters";
import { useSimulationStore } from "./useSimulationStore";
import type { CostWaterfallStep } from "./types";

interface WaterfallBar {
  name: string;
  base: number;
  value: number;
  displayValue: number;
  isTotal: boolean;
}

function buildWaterfallBars(steps: CostWaterfallStep[]): WaterfallBar[] {
  if (steps.length === 0) return [];

  const bars: WaterfallBar[] = [];
  let running = 0;

  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];
    const isFirst = i === 0;
    const isLast = i === steps.length - 1;

    if (isFirst || isLast) {
      // Total bars start from 0
      bars.push({
        name: step.name,
        base: 0,
        value: step.cumulative,
        displayValue: step.cumulative,
        isTotal: true,
      });
      running = step.cumulative;
    } else {
      // Intermediate bars float from previous cumulative
      const prev = running;
      running = step.cumulative;
      bars.push({
        name: step.name,
        base: Math.min(prev, running),
        value: Math.abs(step.value),
        displayValue: step.value,
        isTotal: false,
      });
    }
  }

  return bars;
}

/**
 * CostWaterfall -- Indian fee decomposition waterfall chart.
 * Gross P&L -> Brokerage -> STT -> Exchange -> GST -> SEBI -> Stamp -> Slippage -> Net.
 * Critical for small accounts (shows 36%+ drag on Rs 10K).
 */
export function CostWaterfall() {
  const result = useSimulationStore((s) => s.backtestResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const steps: CostWaterfallStep[] = result?.cost_breakdown ?? [];
  const bars = buildWaterfallBars(steps);

  return (
    <div className="p-3 h-full" data-testid="cost-waterfall-widget">
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={bars.length === 0}
        heightClass="h-full"
        testId="cost-waterfall-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={bars}
            margin={{ top: 8, right: 16, bottom: 4, left: 0 }}
          >
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--color-surface-3)"
              vertical={false}
            />
            <XAxis
              dataKey="name"
              stroke="var(--color-text-muted)"
              fontSize={9}
              tickLine={false}
              axisLine={false}
              angle={-30}
              textAnchor="end"
              height={50}
            />
            <YAxis
              tickFormatter={(v: number) => formatINR(v)}
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              width={65}
            />
            <ReferenceLine y={0} stroke="var(--color-text-muted)" strokeWidth={0.5} />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              formatter={(_: unknown, __: string, props: { payload?: WaterfallBar }) => {
                const bar = props.payload;
                if (!bar) return ["--", ""];
                return [formatINR(bar.displayValue), bar.name];
              }}
            />
            {/* Invisible base bar */}
            <Bar dataKey="base" stackId="waterfall" fill="transparent" />
            {/* Visible value bar */}
            <Bar
              dataKey="value"
              stackId="waterfall"
              radius={[2, 2, 0, 0]}
              animationDuration={300}
            >
              {bars.map((bar, idx) => (
                <Cell
                  key={`cell-${idx}`}
                  fill={
                    bar.isTotal
                      ? bar.displayValue >= 0
                        ? "var(--color-profit)"
                        : "var(--color-loss)"
                      : bar.displayValue < 0
                        ? "var(--color-loss)"
                        : "var(--color-profit)"
                  }
                  fillOpacity={bar.isTotal ? 0.9 : 0.7}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
