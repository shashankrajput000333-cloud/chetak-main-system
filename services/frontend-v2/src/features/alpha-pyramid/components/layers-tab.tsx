import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useLayers } from "../hooks";

const LAYER_COLORS = [
  "#64748b", // slate
  "#6b7280",
  "#5b8a8f",
  "#3d9199",
  "#1e939e",
  "#20808D", // teal
];

export function LayersTab() {
  const { data, isLoading, isError } = useLayers();

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (isError || !data) return <EmptyState title="Layer data unavailable" description="Could not load alpha layer attribution" />;

  const totalFeatures = data.layers.reduce((sum, l) => sum + l.feature_count, 0);

  return (
    <div className="space-y-4 pt-4">
      {/* KPI Cards */}
      <div className="grid grid-cols-3 gap-4">
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-[var(--color-text-secondary)] mb-1">Total Sharpe</p>
            <p className="text-2xl font-semibold font-mono tabular-nums text-[var(--color-primary)]">
              {data.total_sharpe.toFixed(2)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-[var(--color-text-secondary)] mb-1">Total Features</p>
            <p className="text-2xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {totalFeatures}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-[var(--color-text-secondary)] mb-1">Layer Count</p>
            <p className="text-2xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {data.layers.length}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Stacked Horizontal Bar Chart */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium">Sharpe Contribution by Layer</CardTitle>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart
              data={data.layers}
              layout="vertical"
              margin={{ top: 5, right: 30, left: 120, bottom: 5 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
              <XAxis
                type="number"
                tick={{ fill: "var(--color-text-secondary)", fontSize: 12 }}
                axisLine={{ stroke: "var(--color-border)" }}
              />
              <YAxis
                dataKey="layer"
                type="category"
                tick={{ fill: "var(--color-text-secondary)", fontSize: 12 }}
                axisLine={{ stroke: "var(--color-border)" }}
                width={110}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "var(--color-surface-1)",
                  border: "1px solid var(--color-border)",
                  borderRadius: 8,
                  color: "var(--color-text-primary)",
                }}
                formatter={(value: number) => [value.toFixed(3), "Sharpe"]}
              />
              <Bar dataKey="sharpe_contribution" radius={[0, 4, 4, 0]}>
                {data.layers.map((_, idx) => (
                  <Cell key={idx} fill={LAYER_COLORS[idx % LAYER_COLORS.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </div>
  );
}
