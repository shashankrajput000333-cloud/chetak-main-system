import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Cell,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useFeatureImportance } from "@/hooks/queries/useMLPipeline";

interface FeatureEntry {
  feature: string;
  importance: number;
}

/**
 * FeatureImportance — Horizontal bar chart of top 15 features ranked by SHAP / importance.
 *
 * Blue bars with gradient intensity based on importance value.
 * Data from useFeatureImportance() -> /autonomous/models.
 */
export function FeatureImportance() {
  const { data, isLoading, error, refetch } = useFeatureImportance();

  // Extract feature importance from the models response
  // The autonomous/models endpoint returns model metadata including feature importances
  let features: FeatureEntry[] = [];

  if (data) {
    // Handle different response shapes
    if (Array.isArray(data?.feature_importance)) {
      features = data.feature_importance;
    } else if (Array.isArray(data?.models)) {
      // Find champion model and extract its feature importances
      const champion = data.models.find(
        (m: Record<string, unknown>) => m.is_champion || m.role === "champion",
      );
      if (champion?.feature_importance) {
        features = champion.feature_importance;
      } else if (champion?.features) {
        features = Object.entries(
          champion.features as Record<string, number>,
        ).map(([feature, importance]) => ({ feature, importance: importance as number }));
      }
    } else if (typeof data === "object" && data.features) {
      features = Object.entries(data.features as Record<string, number>).map(
        ([feature, importance]) => ({ feature, importance: importance as number }),
      );
    }
  }

  // Sort by importance descending, take top 15
  const sorted = [...features]
    .sort((a, b) => Math.abs(b.importance) - Math.abs(a.importance))
    .slice(0, 15);

  // For horizontal bar chart, we reverse so highest is at top
  const chartData = [...sorted].reverse();

  const maxImportance =
    chartData.length > 0
      ? Math.max(...chartData.map((f) => Math.abs(f.importance)))
      : 1;

  return (
    <div className="p-4 h-full flex flex-col" data-testid="feature-importance">
      <ChartWrapper
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        isEmpty={chartData.length === 0}
        onRetry={() => refetch()}
        heightClass="h-full min-h-[200px]"
        testId="feature-importance-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            layout="vertical"
            margin={{ top: 4, right: 12, bottom: 4, left: 100 }}
          >
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--color-surface-3)"
              horizontal={false}
            />
            <XAxis
              type="number"
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v: number) => v.toFixed(3)}
            />
            <YAxis
              type="category"
              dataKey="feature"
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              width={96}
              tick={{
                fill: "var(--color-text-secondary)",
                fontSize: 10,
              }}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              formatter={(value: number) => [
                value.toFixed(4),
                "Importance",
              ]}
            />
            <Bar
              dataKey="importance"
              radius={[0, 4, 4, 0]}
              animationDuration={300}
            >
              {chartData.map((entry, idx) => {
                const intensity =
                  maxImportance > 0
                    ? Math.abs(entry.importance) / maxImportance
                    : 0;
                const opacity = 0.4 + intensity * 0.6;
                return (
                  <Cell
                    key={`cell-${idx}`}
                    fill={`rgba(99, 102, 241, ${opacity})`}
                  />
                );
              })}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
