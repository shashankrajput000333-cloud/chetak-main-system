import { WidgetGrid } from "@/widgets/WidgetGrid";
import { WORKSPACE_PRESETS } from "@/widgets/presets";
import { PageHeader } from "@/components/feedback/PageHeader";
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
      <PageHeader
        icon={<LayoutDashboard className="w-4.5 h-4.5 text-[var(--color-primary)]" />}
        title="Trading Dashboard"
        subtitle="Autonomous execution monitoring · Glass Cockpit"
        badge={{
          label: "LIVE",
          icon: <Radio className="w-2.5 h-2.5 text-[var(--color-profit)]" />,
          variant: "outline",
        }}
        rightLabel="Read-Only · NSE/BSE"
      />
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
