import { WidgetGrid } from "@/widgets/WidgetGrid";
import { WORKSPACE_PRESETS } from "@/widgets/presets";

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
