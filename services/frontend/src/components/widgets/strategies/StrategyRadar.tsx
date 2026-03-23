import {
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
  ResponsiveContainer,
  Legend,
  Tooltip,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import type { StrategyData } from "./types";

interface StrategyRadarProps {
  /** Strategies to compare (2-4 recommended) */
  strategies?: StrategyData[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

const RADAR_COLORS = ["#6366f1", "#0ea5e9", "#f59e0b", "#ec4899"];

const METRICS = [
  { key: "sharpe_ratio", label: "Sharpe", max: 3 },
  { key: "sortino_ratio", label: "Sortino", max: 4 },
  { key: "win_rate", label: "Win Rate", max: 100 },
  { key: "profit_factor", label: "Profit Factor", max: 3 },
  { key: "calmar_ratio", label: "Calmar", max: 5 },
  { key: "recovery_factor", label: "Recovery", max: 5 },
] as const;

type MetricKey = (typeof METRICS)[number]["key"];

/**
 * Normalize a metric value to 0-100 scale for radar display.
 */
function normalizeMetric(value: number | undefined, max: number): number {
  if (value == null) return 0;
  return Math.min(100, Math.max(0, (value / max) * 100));
}

/**
 * StrategyRadar -- Recharts RadarChart for multi-metric comparison.
 *
 * Axes: Sharpe, Sortino, Win Rate, Profit Factor, Calmar, Recovery Factor.
 * Each strategy is a colored polygon. Up to 4 strategies overlaid.
 */
export function StrategyRadar({
  strategies = [],
  isLoading,
  error,
  onRetry,
}: StrategyRadarProps) {
  // Build radar data: one entry per metric axis
  const radarData = METRICS.map((metric) => {
    const point: Record<string, string | number> = { metric: metric.label };
    strategies.forEach((s, idx) => {
      const raw = s[metric.key as MetricKey];
      point[`s${idx}`] = normalizeMetric(
        typeof raw === "number" ? raw : undefined,
        metric.max,
      );
    });
    return point;
  });

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={strategies.length === 0}
      onRetry={onRetry}
      heightClass="h-80"
      testId="strategy-radar"
    >
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={radarData} cx="50%" cy="50%" outerRadius="70%">
          <PolarGrid stroke="var(--color-surface-3)" />
          <PolarAngleAxis
            dataKey="metric"
            tick={{ fill: "var(--color-text-secondary)", fontSize: 11 }}
          />
          <PolarRadiusAxis
            angle={90}
            domain={[0, 100]}
            tick={{ fill: "var(--color-text-muted)", fontSize: 9 }}
            axisLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-2)",
              border: "1px solid var(--color-surface-3)",
              borderRadius: "6px",
              fontSize: "12px",
            }}
          />
          {strategies.map((s, idx) => (
            <Radar
              key={s.id}
              name={s.name ?? s.type ?? s.id}
              dataKey={`s${idx}`}
              stroke={RADAR_COLORS[idx % RADAR_COLORS.length]}
              fill={RADAR_COLORS[idx % RADAR_COLORS.length]}
              fillOpacity={0.15}
              strokeWidth={2}
              animationDuration={300}
            />
          ))}
          <Legend
            wrapperStyle={{ fontSize: "11px", color: "var(--color-text-secondary)" }}
          />
        </RadarChart>
      </ResponsiveContainer>
    </ChartWrapper>
  );
}
