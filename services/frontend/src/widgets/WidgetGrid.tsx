import { Suspense, useMemo } from "react";
import {
  ResponsiveGridLayout,
  useContainerWidth,
  type Layout,
  type LayoutItem,
  type ResponsiveLayouts,
} from "react-grid-layout";
import "react-grid-layout/css/styles.css";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorBoundary } from "@/components/feedback/error-boundary";
import { getWidget } from "./widget-registry";
import { useLayoutPersist } from "./useLayoutPersist";
import { cn } from "@/lib/utils";

interface WidgetGridProps {
  /** Widget IDs to render */
  widgetIds: string[];
  /** Workspace ID for layout persistence */
  workspaceId: string;
  /** Whether widgets are draggable (default: false for read-only dashboard) */
  isDraggable?: boolean;
  /** Whether widgets are resizable (default: false for read-only dashboard) */
  isResizable?: boolean;
  /** Row height in pixels */
  rowHeight?: number;
}

function WidgetSkeleton() {
  return (
    <div className="p-4 space-y-3" data-testid="widget-skeleton">
      <Skeleton className="h-4 w-32 bg-[var(--color-surface-2)]" />
      <Skeleton className="h-24 w-full bg-[var(--color-surface-2)]" />
    </div>
  );
}

/**
 * WidgetGrid — Responsive grid layout for dashboard widgets.
 *
 * Uses react-grid-layout v2 API:
 * - useContainerWidth() for responsive width measurement
 * - ResponsiveGridLayout component with gridConfig/dragConfig/resizeConfig
 *
 * Each widget is wrapped in a Card with title bar, Suspense boundary,
 * and ErrorBoundary for resilience.
 */
export function WidgetGrid({
  widgetIds,
  workspaceId,
  isDraggable = false,
  isResizable = false,
  rowHeight = 80,
}: WidgetGridProps) {
  const { width, containerRef, mounted } = useContainerWidth();
  const { layouts, onLayoutChange } = useLayoutPersist(workspaceId);

  // Build responsive layouts from the base layout
  const responsiveLayouts = useMemo((): ResponsiveLayouts => {
    const base: LayoutItem[] = [...layouts];
    return {
      lg: base,
      md: base.map((l) => ({
        ...l,
        w: Math.min(l.w, 10),
      })),
      sm: base.map((l) => ({
        ...l,
        w: Math.min(l.w, 6),
        x: 0,
      })),
    };
  }, [layouts]);

  return (
    <div ref={containerRef} className="w-full" data-testid="widget-grid">
      {mounted && (
        <ResponsiveGridLayout
          width={width}
          layouts={responsiveLayouts}
          breakpoints={{ lg: 1200, md: 900, sm: 480 }}
          cols={{ lg: 12, md: 10, sm: 6 }}
          rowHeight={rowHeight}
          dragConfig={{ enabled: isDraggable }}
          resizeConfig={{ enabled: isResizable }}
          margin={[12, 12] as const}
          containerPadding={[0, 0] as const}
          onLayoutChange={(layout: Layout) => onLayoutChange(layout)}
        >
          {widgetIds.map((widgetId) => {
            const reg = getWidget(widgetId);
            if (!reg) return null;

            const WidgetComponent = reg.component;

            return (
              <div key={widgetId} data-testid={`widget-${widgetId}`}>
                <Card
                  className={cn(
                    "h-full overflow-hidden",
                    "bg-[var(--color-surface-1)] border-[var(--color-surface-3)]",
                  )}
                >
                  <CardHeader className="py-2 px-4 border-b border-[var(--color-surface-3)]">
                    <CardTitle className="text-xs font-medium text-[var(--color-text-secondary)] uppercase tracking-wider">
                      {reg.title}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="p-0 flex-1 overflow-auto">
                    <ErrorBoundary>
                      <Suspense fallback={<WidgetSkeleton />}>
                        <WidgetComponent />
                      </Suspense>
                    </ErrorBoundary>
                  </CardContent>
                </Card>
              </div>
            );
          })}
        </ResponsiveGridLayout>
      )}
    </div>
  );
}
