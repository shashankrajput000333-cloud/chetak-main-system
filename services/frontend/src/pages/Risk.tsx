import { WidgetGrid } from "@/widgets/WidgetGrid";
import { WORKSPACE_PRESETS } from "@/widgets/presets";
import { PageHeader } from "@/components/feedback/PageHeader";
import { Shield, AlertTriangle } from "lucide-react";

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
      <PageHeader
        icon={<Shield className="w-4.5 h-4.5 text-[var(--color-warn)]" />}
        title="Risk Management"
        subtitle="10-Guard pipeline · SEBI compliant · Real-time monitoring"
        badge={{
          label: "10-Guard Pipeline",
          icon: <AlertTriangle className="w-2.5 h-2.5 text-[var(--color-warn)]" />,
          variant: "outline",
        }}
        rightLabel="OTR ≤ 50 · SEBI Compliant"
      />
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
