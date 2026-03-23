import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import type { ToolCallPart, ToolResultPart, ToolTier } from "@/stores/chat.store";
import {
  Search,
  BarChart3,
  Shield,
  ShieldAlert,
  Brain,
  Settings,
  Power,
  AlertTriangle,
  CheckCircle,
  XCircle,
  Loader2,
  Package,
} from "lucide-react";

// ── Tier configuration ─────────────────────────────────

const TIER_CONFIG: Record<
  ToolTier,
  { label: string; color: string; bg: string; borderColor: string }
> = {
  T0: {
    label: "Read",
    color: "var(--color-info)",
    bg: "var(--color-info-bg)",
    borderColor: "var(--color-info)",
  },
  T1: {
    label: "Config",
    color: "var(--color-warn)",
    bg: "var(--color-warn-bg)",
    borderColor: "var(--color-warn)",
  },
  T2: {
    label: "Financial",
    color: "var(--color-loss)",
    bg: "var(--color-loss-bg)",
    borderColor: "var(--color-loss)",
  },
  T3: {
    label: "Emergency",
    color: "var(--color-loss)",
    bg: "var(--color-loss-bg)",
    borderColor: "var(--color-loss)",
  },
};

// ── Tool icon mapping ──────────────────────────────────

const TOOL_ICONS: Record<string, React.ReactNode> = {
  get_dashboard_summary: <BarChart3 className="w-3.5 h-3.5" />,
  get_positions: <Package className="w-3.5 h-3.5" />,
  get_orders: <Package className="w-3.5 h-3.5" />,
  get_strategies: <Settings className="w-3.5 h-3.5" />,
  get_ml_status: <Brain className="w-3.5 h-3.5" />,
  get_kill_switch_status: <Shield className="w-3.5 h-3.5" />,
  search_instruments: <Search className="w-3.5 h-3.5" />,
  enable_strategy: <Power className="w-3.5 h-3.5" />,
  disable_strategy: <Power className="w-3.5 h-3.5" />,
  close_position: <AlertTriangle className="w-3.5 h-3.5" />,
  place_order: <ShieldAlert className="w-3.5 h-3.5" />,
  activate_kill_switch: <ShieldAlert className="w-3.5 h-3.5" />,
  deactivate_kill_switch: <Shield className="w-3.5 h-3.5" />,
};

// ── Tool display names ─────────────────────────────────

const TOOL_NAMES: Record<string, string> = {
  get_dashboard_summary: "Dashboard Summary",
  get_positions: "Open Positions",
  get_orders: "Recent Orders",
  get_strategies: "Strategy List",
  get_ml_status: "ML Pipeline Status",
  get_kill_switch_status: "Kill Switch Status",
  search_instruments: "Instrument Search",
  enable_strategy: "Enable Strategy",
  disable_strategy: "Disable Strategy",
  close_position: "Close Position",
  place_order: "Place Order",
  activate_kill_switch: "Activate Kill Switch",
  deactivate_kill_switch: "Deactivate Kill Switch",
};

// ── T0 Result Summary ──────────────────────────────────

function T0ResultSummary({ toolName, result }: { toolName: string; result: Record<string, unknown> }) {
  if (toolName === "get_dashboard_summary") {
    const net = result.net_pnl as number ?? 0;
    const active = result.active_strategies as number ?? 0;
    const total = result.total_strategies as number ?? 0;
    return (
      <span className="text-xs text-[var(--color-text-secondary)]">
        P&L {formatINR(net)}, {active}/{total} strategies active
      </span>
    );
  }

  if (toolName === "get_positions") {
    const positions = (result.positions as unknown[]) ?? [];
    return (
      <span className="text-xs text-[var(--color-text-secondary)]">
        {positions.length} open position{positions.length !== 1 ? "s" : ""}
      </span>
    );
  }

  if (toolName === "get_orders") {
    const orders = (result.orders as unknown[]) ?? [];
    return (
      <span className="text-xs text-[var(--color-text-secondary)]">
        {orders.length} recent order{orders.length !== 1 ? "s" : ""}
      </span>
    );
  }

  if (toolName === "get_strategies") {
    const active = result.active as number ?? 0;
    const total = result.total as number ?? 0;
    return (
      <span className="text-xs text-[var(--color-text-secondary)]">
        {active}/{total} strategies active
      </span>
    );
  }

  if (toolName === "get_kill_switch_status") {
    const isActive = result.is_active as boolean;
    return (
      <span
        className={cn(
          "text-xs",
          isActive ? "text-[var(--color-loss)]" : "text-[var(--color-profit)]",
        )}
      >
        {isActive ? "ACTIVE" : "Inactive (GREEN)"}
      </span>
    );
  }

  return null;
}

// ── ToolCallDisplay Component ──────────────────────────

interface ToolCallDisplayProps {
  part: ToolCallPart | ToolResultPart;
  onConfirm?: () => void;
  onReject?: () => void;
}

export function ToolCallDisplay({ part, onConfirm, onReject }: ToolCallDisplayProps) {
  if (part.type === "tool_call") {
    const tierConfig = TIER_CONFIG[part.tier];
    const icon = TOOL_ICONS[part.tool_name];
    const displayName = TOOL_NAMES[part.tool_name] ?? part.tool_name;
    const needsConfirm = part.tier !== "T0";

    return (
      <div
        data-testid={`tool-call-${part.tool_name}`}
        className={cn(
          "my-1 rounded-md border p-2",
          needsConfirm ? "border-[var(--color-warn)]" : "border-[var(--color-border)]",
        )}
        style={{
          backgroundColor: "var(--color-surface-3)",
          borderColor: tierConfig.borderColor,
        }}
      >
        <div className="flex items-center gap-2 mb-1">
          <span style={{ color: tierConfig.color }}>{icon}</span>
          <span className="text-xs font-medium text-[var(--color-text-primary)]">
            {displayName}
          </span>
          <Badge
            data-testid={`tier-badge-${part.tier}`}
            className="text-[10px] px-1.5 py-0 h-4"
            style={{
              color: tierConfig.color,
              backgroundColor: tierConfig.bg,
              borderColor: tierConfig.borderColor,
            }}
          >
            {part.tier} {tierConfig.label}
          </Badge>
        </div>

        {/* T0 shows a loading indicator (result comes as next part) */}
        {!needsConfirm && (
          <div className="flex items-center gap-1 text-xs text-[var(--color-text-muted)]">
            <Loader2 className="w-3 h-3 animate-spin" />
            Executing...
          </div>
        )}

        {/* T1-T3 show confirm/cancel buttons */}
        {needsConfirm && (
          <div className="flex items-center gap-2 mt-2">
            <Button
              size="xs"
              variant="default"
              onClick={onConfirm}
              data-testid="tool-confirm-btn"
              className="text-xs"
            >
              {part.tier === "T1" ? "Confirm" : "Confirm with PIN"}
            </Button>
            <Button
              size="xs"
              variant="ghost"
              onClick={onReject}
              data-testid="tool-reject-btn"
              className="text-xs text-[var(--color-text-muted)]"
            >
              Cancel
            </Button>
          </div>
        )}
      </div>
    );
  }

  if (part.type === "tool_result") {
    const isError = part.status === "error";
    const isCancelled = part.status === "cancelled";

    return (
      <div
        data-testid={`tool-result-${part.status}`}
        className={cn(
          "my-1 flex items-start gap-2 rounded-md p-2",
          isError && "bg-[var(--color-loss-bg)]",
          isCancelled && "bg-[var(--color-surface-3)]",
          !isError && !isCancelled && "bg-[var(--color-surface-3)]",
        )}
      >
        {isError && <XCircle className="w-3.5 h-3.5 text-[var(--color-loss)] shrink-0 mt-0.5" />}
        {isCancelled && <XCircle className="w-3.5 h-3.5 text-[var(--color-text-muted)] shrink-0 mt-0.5" />}
        {!isError && !isCancelled && (
          <CheckCircle className="w-3.5 h-3.5 text-[var(--color-profit)] shrink-0 mt-0.5" />
        )}
        <div className="flex-1 min-w-0">
          {part.result.error ? (
            <span className="text-xs text-[var(--color-loss)]">
              {String(part.result.error)}
            </span>
          ) : part.result.message ? (
            <span className="text-xs text-[var(--color-text-secondary)]">
              {String(part.result.message)}
            </span>
          ) : (
            <T0ResultSummary
              toolName={part.tool_id.replace(/^tc_/, "")}
              result={part.result}
            />
          )}
        </div>
      </div>
    );
  }

  return null;
}
