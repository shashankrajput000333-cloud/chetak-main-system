import { BarChart3 } from "lucide-react";
import { useStrategies } from "@/hooks/queries/useStrategies";
import { useAnalyticsStore } from "@/components/widgets/analytics/useAnalyticsStore";
import { PageHeader } from "@/components/feedback/PageHeader";
import { WidgetGrid } from "@/widgets/WidgetGrid";
import { WORKSPACE_PRESETS } from "@/widgets/presets";
import { cn } from "@/lib/utils";

const ANALYTICS_WIDGETS = WORKSPACE_PRESETS.analytics.widgets;

interface StrategyListItem {
  id: string;
  name: string;
}

/**
 * Analytics — Professional tearsheet page with 9 widgets.
 *
 * Layout: 3x3 grid of analytics charts filtered by a shared strategy selector.
 * Top row:    Cumulative Returns | Drawdown | Q-Q Plot
 * Middle row: Return Violin | Yearly Returns | P&L Waterfall
 * Bottom row: Factor Attribution | Capital Sankey | Calendar Heatmap
 *
 * All widgets read selectedStrategyId from the shared useAnalyticsStore.
 * The strategy selector at the top updates the store, re-fetching all widgets.
 */
export default function Analytics() {
  const { data: strategiesData } = useStrategies();
  const selectedStrategyId = useAnalyticsStore((s) => s.selectedStrategyId);
  const setSelectedStrategyId = useAnalyticsStore((s) => s.setSelectedStrategyId);

  const strategies = (strategiesData as StrategyListItem[] | undefined) ?? [];

  return (
    <div className="p-2" data-testid="page-analytics">
      <PageHeader
        icon={<BarChart3 className="w-4.5 h-4.5 text-[var(--color-primary)]" />}
        title="Analytics"
        subtitle="Institutional-grade tearsheet · Performance attribution"
        rightLabel="9 Visualization Panels"
      />
      {/* Strategy selector bar */}
      <div
        className={cn(
          "flex items-center gap-3 mt-3 mb-3 px-2 py-2",
          "bg-[var(--color-surface-1)] rounded-lg border border-[var(--color-surface-3)]",
        )}
      >
        <label
          htmlFor="strategy-select"
          className="text-xs font-medium text-[var(--color-text-secondary)] uppercase tracking-wider whitespace-nowrap"
        >
          Strategy Filter
        </label>
        <select
          id="strategy-select"
          data-testid="strategy-selector"
          value={selectedStrategyId ?? ""}
          onChange={(e) =>
            setSelectedStrategyId(e.target.value || undefined)
          }
          className={cn(
            "text-sm font-mono px-3 py-1.5 rounded-md",
            "bg-[var(--color-surface-2)] text-[var(--color-text-primary)]",
            "border border-[var(--color-surface-3)]",
            "focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)]",
            "cursor-pointer",
          )}
        >
          <option value="">All Strategies</option>
          {strategies.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        {selectedStrategyId && (
          <span className="text-xs text-[var(--color-text-muted)] font-mono">
            Filtering: {strategies.find((s) => s.id === selectedStrategyId)?.name ?? selectedStrategyId}
          </span>
        )}
      </div>

      {/* Widget grid */}
      <WidgetGrid
        widgetIds={ANALYTICS_WIDGETS}
        workspaceId="analytics"
        isDraggable={false}
        isResizable={false}
        rowHeight={80}
      />
    </div>
  );
}
