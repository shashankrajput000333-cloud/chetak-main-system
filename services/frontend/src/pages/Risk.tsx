import { WidgetGrid } from "@/widgets/WidgetGrid";
import { WORKSPACE_PRESETS } from "@/widgets/presets";
import { Badge } from "@/components/ui/badge";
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
      {/* Institutional header strip */}
      <div className="flex items-center justify-between px-3 py-2 mb-2">
        <div className="flex items-center gap-2.5">
          <Shield className="w-4 h-4 text-[var(--color-warn)]" />
          <span className="text-sm font-semibold text-[var(--color-text-primary)]">
            Risk Management
          </span>
          <Badge variant="outline" className="text-[9px] font-mono gap-1">
            <AlertTriangle className="w-2.5 h-2.5 text-[var(--color-warn)]" />
            10-Guard Pipeline
          </Badge>
        </div>
        <span className="text-[10px] text-[var(--color-text-muted)] font-mono">
          SEBI Compliant · OTR ≤ 50
        </span>
      </div>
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
