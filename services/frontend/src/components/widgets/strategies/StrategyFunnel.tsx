import {
  FunnelChart,
  Funnel,
  Cell,
  Tooltip,
  ResponsiveContainer,
  LabelList,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import type { FunnelStage } from "./types";

interface StrategyFunnelProps {
  data?: FunnelStage[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

const DEFAULT_FUNNEL_DATA: FunnelStage[] = [
  { name: "Signals Generated", value: 0, fill: "#6366f1" },
  { name: "ML Filter Passed", value: 0, fill: "#0ea5e9" },
  { name: "Risk Check Passed", value: 0, fill: "#f59e0b" },
  { name: "Executed", value: 0, fill: "#22c55e" },
  { name: "Profitable", value: 0, fill: "#00c853" },
];

/**
 * StrategyFunnel -- Recharts FunnelChart showing signal-to-execution pipeline.
 *
 * Stages: Signals Generated -> ML Filter -> Risk Check -> Executed -> Profitable.
 * Shows conversion rate at each stage.
 */
export function StrategyFunnel({
  data = [],
  isLoading,
  error,
  onRetry,
}: StrategyFunnelProps) {
  const funnelData =
    data.length > 0
      ? data
      : DEFAULT_FUNNEL_DATA;

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0 && !isLoading}
      onRetry={onRetry}
      heightClass="h-72"
      testId="strategy-funnel"
    >
      <ResponsiveContainer width="100%" height="100%">
        <FunnelChart>
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-2)",
              border: "1px solid var(--color-surface-3)",
              borderRadius: "6px",
              fontSize: "12px",
            }}
            formatter={(value: number) => [value.toLocaleString("en-IN"), "Count"]}
          />
          <Funnel
            data={funnelData}
            dataKey="value"
            nameKey="name"
            isAnimationActive
            animationDuration={300}
          >
            {funnelData.map((stage) => (
              <Cell key={stage.name} fill={stage.fill} />
            ))}
            <LabelList
              dataKey="name"
              position="right"
              fill="var(--color-text-secondary)"
              fontSize={11}
            />
            <LabelList
              dataKey="value"
              position="center"
              fill="var(--color-text-primary)"
              fontSize={12}
              className="font-mono"
            />
          </Funnel>
        </FunnelChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
