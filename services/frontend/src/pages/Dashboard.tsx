import { WidgetGrid } from "@/widgets/WidgetGrid";
import { WORKSPACE_PRESETS } from "@/widgets/presets";
import { Badge } from "@/components/ui/badge";
import { LayoutDashboard, Radio } from "lucide-react";

const TRADING_WIDGETS = WORKSPACE_PRESETS.trading.widgets;

/**
 * Dashboard — Primary trading overview page.
 *
 * Renders the "Trading" workspace preset via WidgetGrid:
 *   - KPI Cards (P&L, equity, win rate, Sharpe)
 *   - Equity Curve (30-day)
 *   - Open Positions table
 *   - Recent Orders table
 *   - Strategy Health sparklines
 *   - Regime + Hurst panel
 *   - Decision Feed (real-time)
 *   - System Status strip
 *
 * All widgets are read-only. Dragging/resizing is disabled (Glass Cockpit).
 */
export default function Dashboard() {
  return (
    <div className="p-2" data-testid="page-dashboard">
      {/* Institutional header strip */}
      <div className="flex items-center justify-between px-3 py-2 mb-2">
        <div className="flex items-center gap-2.5">
          <LayoutDashboard className="w-4 h-4 text-[var(--color-primary)]" />
          <span className="text-sm font-semibold text-[var(--color-text-primary)]">
            Trading Dashboard
          </span>
          <Badge variant="outline" className="text-[9px] font-mono gap-1">
            <Radio className="w-2.5 h-2.5 text-[var(--color-profit)]" />
            LIVE
          </Badge>
        </div>
        <span className="text-[10px] text-[var(--color-text-muted)] font-mono">
          Glass Cockpit · Read-Only
        </span>
      </div>
      <WidgetGrid
        widgetIds={TRADING_WIDGETS}
        workspaceId="trading"
        isDraggable={false}
        isResizable={false}
        rowHeight={80}
      />
    </div>
  );
}
