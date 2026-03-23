import { Suspense } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

import { ModelComparison } from "@/components/widgets/ml/ModelComparison";
import { DriftHeatmap } from "@/components/widgets/ml/DriftHeatmap";
import { AnomalyDistance } from "@/components/widgets/ml/AnomalyDistance";
import { FeatureImportance } from "@/components/widgets/ml/FeatureImportance";
import { ParameterSurface } from "@/components/widgets/ml/ParameterSurface";
import { RegimeHMM } from "@/components/widgets/ml/RegimeHMM";
import { ModelLifecycle } from "@/components/widgets/ml/ModelLifecycle";
import { TrainingDAG } from "@/components/widgets/ml/TrainingDAG";

function WidgetSkeleton() {
  return <Skeleton className="h-full w-full bg-[var(--color-surface-2)]" />;
}

interface WidgetCardProps {
  title: string;
  children: React.ReactNode;
  className?: string;
  testId?: string;
}

function WidgetCard({ title, children, className, testId }: WidgetCardProps) {
  return (
    <Card
      className={cn(
        "bg-[var(--color-surface-1)] border-[var(--color-surface-3)]",
        "overflow-hidden",
        className,
      )}
      data-testid={testId}
    >
      <CardHeader className="py-3 px-4 border-b border-[var(--color-surface-3)]">
        <CardTitle className="text-xs font-medium text-[var(--color-text-secondary)] uppercase tracking-wider">
          {title}
        </CardTitle>
      </CardHeader>
      <CardContent className="p-0 flex-1 min-h-0">
        <Suspense fallback={<WidgetSkeleton />}>{children}</Suspense>
      </CardContent>
    </Card>
  );
}

/**
 * MLPipeline page — ML model monitoring dashboard.
 *
 * Layout: Model lifecycle panel + training DAG at top row,
 * then 2-column grid of charts below.
 *
 * 8 widgets:
 * 1. Model Lifecycle (champion/challenger status grid)
 * 2. Training DAG (pipeline stage flow)
 * 3. Model Comparison (multi-model PnL lines)
 * 4. Drift Heatmap (PSI per feature)
 * 5. Anomaly Distance (Mahalanobis per symbol)
 * 6. Feature Importance (SHAP bar chart)
 * 7. Parameter Surface (3D Plotly)
 * 8. Regime HMM (stacked area of regime probabilities)
 */
export default function MLPipeline() {
  return (
    <div className="p-4 space-y-4 h-full overflow-auto" data-testid="page-ml">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
            ML Pipeline
          </h1>
          <p className="text-xs text-[var(--color-text-secondary)] mt-0.5">
            Model lifecycle, drift detection, anomaly monitoring, hyperparameter
            landscape
          </p>
        </div>
      </div>

      {/* Top row: Lifecycle panel + Training DAG */}
      <div className="grid grid-cols-12 gap-4">
        <WidgetCard
          title="Model Lifecycle"
          className="col-span-8 min-h-[220px]"
          testId="widget-model-lifecycle"
        >
          <ModelLifecycle />
        </WidgetCard>
        <WidgetCard
          title="Training Pipeline"
          className="col-span-4 min-h-[220px]"
          testId="widget-training-dag"
        >
          <TrainingDAG />
        </WidgetCard>
      </div>

      {/* Middle row: Model Comparison full width */}
      <div className="grid grid-cols-12 gap-4">
        <WidgetCard
          title="Multi-Model PnL Comparison"
          className="col-span-12 h-[300px]"
          testId="widget-model-comparison"
        >
          <ModelComparison />
        </WidgetCard>
      </div>

      {/* Chart grid: 2 columns */}
      <div className="grid grid-cols-12 gap-4">
        <WidgetCard
          title="Feature Drift (PSI)"
          className="col-span-6 h-[320px]"
          testId="widget-drift-heatmap"
        >
          <DriftHeatmap />
        </WidgetCard>
        <WidgetCard
          title="Anomaly Distance"
          className="col-span-6 h-[320px]"
          testId="widget-anomaly-distance"
        >
          <AnomalyDistance />
        </WidgetCard>
      </div>

      <div className="grid grid-cols-12 gap-4">
        <WidgetCard
          title="Feature Importance (SHAP)"
          className="col-span-6 h-[350px]"
          testId="widget-feature-importance"
        >
          <FeatureImportance />
        </WidgetCard>
        <WidgetCard
          title="Hyperparameter Surface"
          className="col-span-6 h-[350px]"
          testId="widget-parameter-surface"
        >
          <ParameterSurface />
        </WidgetCard>
      </div>

      <div className="grid grid-cols-12 gap-4">
        <WidgetCard
          title="HMM Regime State Probabilities"
          className="col-span-12 h-[300px]"
          testId="widget-regime-hmm"
        >
          <RegimeHMM />
        </WidgetCard>
      </div>
    </div>
  );
}
