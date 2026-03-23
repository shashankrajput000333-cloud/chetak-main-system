import { WidgetGrid } from "@/widgets/WidgetGrid";
import { WORKSPACE_PRESETS } from "@/widgets/presets";

const RISK_WIDGETS = WORKSPACE_PRESETS.risk.widgets;

/**
 * Risk Dashboard -- Safety monitoring screen.
 *
 * Renders the "Risk" workspace preset via WidgetGrid:
 *   - VaR Gauge (semi-circular, threshold colored)
 *   - Correlation Heatmap (symbol x symbol)
 *   - Exposure Treemap (strategy -> symbol, P&L colored)
 *   - Daily Loss Progress (progress bar vs limit)
 *   - OTR Monitor (line chart vs SEBI 50 threshold)
 *   - Margin Usage (stacked bar by segment)
 *   - Risk Sunburst (systematic vs unsystematic decomposition)
 *   - Kill Switch Panel (status, history, triggers)
 *   - Adaptive Risk State (4-state machine: RELAXED -> DEFENSIVE)
 *
 * All widgets are read-only. Dragging/resizing is disabled (Glass Cockpit).
 */
export default function Risk() {
  return (
    <div className="p-2" data-testid="page-risk">
      <WidgetGrid
        widgetIds={RISK_WIDGETS}
        workspaceId="risk"
        isDraggable={false}
        isResizable={false}
        rowHeight={80}
      />
    </div>
  );
}
