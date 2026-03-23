import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useModelComparison } from "@/hooks/queries/useMLPipeline";
import { formatISTDate } from "@/lib/formatters";

/**
 * Model trainer colors — one per model type.
 * Champion model gets strokeWidth 3, others 1.5.
 */
const MODEL_COLORS: Record<string, string> = {
  xgboost: "#3b82f6",      // blue
  lightgbm: "#22c55e",     // green
  catboost: "#f97316",      // orange
  linear: "#6b7280",        // gray
  transformer: "#a855f7",   // purple
  rl: "#06b6d4",            // cyan
  gp: "#ef4444",            // red
};

interface ModelDataPoint {
  date: string;
  [model: string]: string | number;
}

interface ModelMeta {
  name: string;
  sharpe?: number;
  is_champion?: boolean;
}

/**
 * ModelComparison — Multi-model PnL comparison line chart.
 *
 * One line per model trainer (XGBoost, LightGBM, CatBoost, Linear, etc.).
 * Champion model gets a thicker stroke. Legend includes Sharpe annotation.
 * Data from useModelComparison() -> /intelligence/ml-comparison.
 */
export function ModelComparison() {
  const { data, isLoading, error, refetch } = useModelComparison();

  const models: ModelMeta[] = data?.models ?? [];
  const series: ModelDataPoint[] = data?.series ?? [];
  const championName: string = data?.champion ?? "";

  return (
    <div className="p-4 h-full flex flex-col" data-testid="model-comparison">
      <ChartWrapper
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        isEmpty={series.length === 0}
        onRetry={() => refetch()}
        heightClass="h-full min-h-[200px]"
        testId="model-comparison-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={series}
            margin={{ top: 8, right: 12, bottom: 4, left: 0 }}
          >
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--color-surface-3)"
              vertical={false}
            />
            <XAxis
              dataKey="date"
              tickFormatter={(v: string) => {
                const d = new Date(v);
                return d.toLocaleDateString("en-IN", {
                  month: "short",
                  day: "numeric",
                });
              }}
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
              width={50}
              tickFormatter={(v: number) => `${v.toFixed(1)}%`}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              labelFormatter={(v: string) => formatISTDate(v)}
              formatter={(value: number, name: string) => [
                `${value.toFixed(2)}%`,
                name,
              ]}
            />
            <Legend
              verticalAlign="top"
              height={28}
              iconType="line"
              formatter={(value: string) => {
                const meta = models.find(
                  (m) => m.name.toLowerCase() === value.toLowerCase(),
                );
                const sharpe =
                  meta?.sharpe != null ? ` (SR: ${meta.sharpe.toFixed(2)})` : "";
                return (
                  <span className="text-[11px] text-[var(--color-text-secondary)]">
                    {value}
                    {sharpe}
                  </span>
                );
              }}
            />
            {models.map((model) => {
              const key = model.name.toLowerCase();
              const isChampion =
                model.is_champion ||
                key === championName.toLowerCase();
              return (
                <Line
                  key={key}
                  type="monotone"
                  dataKey={key}
                  name={model.name}
                  stroke={MODEL_COLORS[key] ?? "var(--color-text-muted)"}
                  strokeWidth={isChampion ? 3 : 1.5}
                  dot={false}
                  animationDuration={300}
                />
              );
            })}
          </LineChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
