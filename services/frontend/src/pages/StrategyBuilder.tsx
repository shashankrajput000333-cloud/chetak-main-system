/**
 * Strategy Builder — WP-9
 *
 * Two-mode strategy creation tool:
 * 1. Natural Language — describe strategy in plain English, parsed by AI
 * 2. Visual Builder — drag-drop React Flow canvas with condition/action/exit blocks
 *
 * Both modes produce a parsed strategy that feeds the shared Strategy Preview Card
 * and Backtest Progress panel on the right side.
 */
import { Suspense, lazy } from "react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { PageHeader } from "@/components/feedback/PageHeader";
import { NLStrategyInput } from "@/components/widgets/builder/NLStrategyInput";
import { StrategyPreview } from "@/components/widgets/builder/StrategyPreview";
import { BacktestProgress } from "@/components/widgets/builder/BacktestProgress";
import { useBuilderStore } from "@/components/widgets/builder/useBuilderStore";
import { Wrench } from "lucide-react";

// Lazy load VisualBuilder since it pulls in @xyflow/react
const VisualBuilder = lazy(
  () => import("@/components/widgets/builder/VisualBuilder").then((m) => ({ default: m.VisualBuilder })),
);

function BuilderSkeleton() {
  return (
    <div className="space-y-3 p-4" data-testid="builder-skeleton">
      <Skeleton className="h-8 w-48 bg-[var(--color-surface-2)]" />
      <Skeleton className="h-64 w-full bg-[var(--color-surface-2)]" />
    </div>
  );
}

export default function StrategyBuilder() {
  const mode = useBuilderStore((s) => s.mode);
  const setMode = useBuilderStore((s) => s.setMode);

  return (
    <div className="p-4 space-y-4" data-testid="page-builder">
      <PageHeader
        icon={<Wrench className="w-4.5 h-4.5 text-[var(--color-primary)]" />}
        title="Strategy Builder"
        subtitle="Natural language strategy design · Visual pipeline editor"
        rightLabel="Experimental"
      />

      {/* Main layout: Builder + Preview sidebar */}
      <div className="flex gap-4">
        {/* Left: Builder (NL or Visual) */}
        <div className="flex-1 min-w-0">
          <Tabs
            value={mode}
            onValueChange={(v) => setMode(v as "nl" | "visual")}
          >
            <TabsList
              className={cn(
                "bg-[var(--color-surface-1)] border border-[var(--color-surface-3)]",
              )}
            >
              <TabsTrigger value="nl" data-testid="tab-nl">
                Natural Language
              </TabsTrigger>
              <TabsTrigger value="visual" data-testid="tab-visual">
                Visual Builder
              </TabsTrigger>
            </TabsList>

            <TabsContent value="nl" className="mt-4">
              <NLStrategyInput />
            </TabsContent>

            <TabsContent value="visual" className="mt-4">
              <Suspense fallback={<BuilderSkeleton />}>
                <VisualBuilder />
              </Suspense>
            </TabsContent>
          </Tabs>
        </div>

        {/* Right: Preview + Backtest */}
        <div className="w-80 flex-shrink-0 space-y-4" data-testid="preview-panel">
          <StrategyPreview />
          <BacktestProgress />
        </div>
      </div>
    </div>
  );
}
