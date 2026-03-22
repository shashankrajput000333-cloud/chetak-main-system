import { Layers, Hash, BarChart3 } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  LabelList,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useLayers } from "../hooks";
import {
  CHART_TOOLTIP_STYLE,
  CHART_GRID_STYLE,
  CHART_AXIS_TICK,
  CHART_AXIS_LINE,
  LAYER_GRADIENT,
} from "../chart-theme";

export function LayersTab() {
  const { data, isLoading, isError } = useLayers();

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (isError || !data) return <EmptyState title="Layer data unavailable" description="Could not load alpha layer attribution" />;

  const totalFeatures = data.layers.reduce((sum, l) => sum + l.feature_count, 0);

  // Reverse so widest layer (bottom of pyramid) renders at the bottom of the bar chart
  const pyramidData = [...data.layers].reverse();

  return (
    <div className="space-y-4 pt-4">
      {/* KPI Cards */}
      <div className="grid grid-cols-3 gap-4">
        <Card
          className="border border-[var(--color-border)] hover:border-[var(--color-primary)]/30 transition-colors duration-200 animate-fade-in bg-[var(--color-primary-muted)]"
        >
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <BarChart3 size={14} className="text-[var(--color-primary)]" aria-hidden="true" />
              <p className="text-xs text-[var(--color-text-secondary)]">Total Sharpe</p>
            </div>
            <p className="text-3xl font-semibold font-mono tabular-nums text-[var(--color-primary)]">
              {data.total_sharpe.toFixed(2)}
            </p>
          </CardContent>
        </Card>
        <Card
          className="border border-[var(--color-border)] hover:border-[var(--color-primary)]/30 transition-colors duration-200 animate-fade-in"
          style={{ animationDelay: "50ms" }}
        >
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <Hash size={14} className="text-[var(--color-text-muted)]" aria-hidden="true" />
              <p className="text-xs text-[var(--color-text-secondary)]">Total Features</p>
            </div>
            <p className="text-3xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {totalFeatures}
            </p>
          </CardContent>
        </Card>
        <Card
          className="border border-[var(--color-border)] hover:border-[var(--color-primary)]/30 transition-colors duration-200 animate-fade-in"
          style={{ animationDelay: "100ms" }}
        >
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-1">
              <Layers size={14} className="text-[var(--color-text-muted)]" aria-hidden="true" />
              <p className="text-xs text-[var(--color-text-secondary)]">Layer Count</p>
            </div>
            <p className="text-3xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {data.layers.length}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Pyramid Bar Chart — widest at bottom, narrowest at top */}
      <Card className="border border-[var(--color-border)] animate-fade-in" style={{ animationDelay: "150ms" }}>
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium">Sharpe Contribution by Layer</CardTitle>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart
              data={pyramidData}
              layout="vertical"
              margin={{ top: 5, right: 50, left: 120, bottom: 5 }}
            >
              <CartesianGrid {...CHART_GRID_STYLE} />
              <XAxis
                type="number"
                tick={CHART_AXIS_TICK}
                axisLine={CHART_AXIS_LINE}
              />
              <YAxis
                dataKey="layer"
                type="category"
                tick={CHART_AXIS_TICK}
                axisLine={CHART_AXIS_LINE}
                width={110}
              />
              <Tooltip
                contentStyle={CHART_TOOLTIP_STYLE}
                formatter={(value: number) => [value.toFixed(3), "Sharpe"]}
              />
              <Bar dataKey="sharpe_contribution" radius={[0, 4, 4, 0]}>
                <LabelList
                  dataKey="sharpe_contribution"
                  position="right"
                  formatter={(v: number) => v.toFixed(3)}
                  style={{ fill: "var(--color-text-muted)", fontSize: 10 }}
                />
                {pyramidData.map((_, idx) => (
                  <Cell key={idx} fill={LAYER_GRADIENT[idx % LAYER_GRADIENT.length]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </div>
  );
}
