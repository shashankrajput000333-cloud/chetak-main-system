import { useNavigate } from "react-router-dom";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { SparklineChart } from "@/components/charts/SparklineChart";
import { formatPnL, formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import {
  type StrategyData,
  getStrategyCategory,
  CATEGORY_CONFIG,
  STATUS_CONFIG,
} from "./types";

interface StrategyCardProps {
  strategy: StrategyData;
}

/**
 * StrategyCard -- Individual card in the strategies grid.
 *
 * Shows: name, type badge (colored by category), symbol, P&L today,
 * Sharpe ratio, win rate %, status dot, 7-day sparkline.
 * Click navigates to /strategies/{id}.
 */
export function StrategyCard({ strategy }: StrategyCardProps) {
  const navigate = useNavigate();
  const category = getStrategyCategory(strategy.type);
  const catConfig = CATEGORY_CONFIG[category];
  const status = strategy.status ?? (strategy.is_active ? "active" : "disabled");
  const statusConfig = STATUS_CONFIG[status] ?? STATUS_CONFIG.active;
  const pnl = strategy.today_pnl ?? 0;

  return (
    <Card
      className={cn(
        "bg-[var(--color-surface-1)] border-[var(--color-surface-3)]",
        "hover:bg-[rgba(255,255,255,0.03)] transition-colors duration-150",
        "cursor-pointer group",
      )}
      onClick={() => navigate(`/strategies/${strategy.id}`)}
      data-testid={`strategy-card-${strategy.id}`}
    >
      <CardContent className="p-4">
        {/* Header: name + status dot */}
        <div className="flex items-center justify-between mb-2">
          <div className="flex items-center gap-2 min-w-0">
            <div
              className="w-2 h-2 rounded-full shrink-0"
              style={{ backgroundColor: statusConfig.color }}
              title={statusConfig.label}
            />
            <span className="text-sm font-medium text-[var(--color-text-primary)] truncate">
              {strategy.name ?? strategy.type ?? strategy.id}
            </span>
          </div>
          <Badge
            className="shrink-0 text-[10px] px-1.5 py-0"
            style={{
              backgroundColor: catConfig.bg,
              color: catConfig.color,
              borderColor: "transparent",
            }}
          >
            {catConfig.label}
          </Badge>
        </div>

        {/* Symbols */}
        {strategy.symbols && strategy.symbols.length > 0 && (
          <p className="text-[11px] text-[var(--color-text-muted)] mb-2 truncate font-mono">
            {strategy.symbols.slice(0, 3).join(", ")}
            {strategy.symbols.length > 3 && ` +${strategy.symbols.length - 3}`}
          </p>
        )}

        {/* P&L + Sparkline */}
        <div className="flex items-end justify-between gap-2 mb-2">
          <span
            className={cn(
              "font-mono text-sm font-semibold",
              pnl >= 0
                ? "text-[var(--color-profit)]"
                : "text-[var(--color-loss)]",
            )}
          >
            {formatPnL(pnl)}
          </span>
          {(strategy.pnl_history?.length ?? 0) > 1 && (
            <SparklineChart
              data={strategy.pnl_history!}
              color={pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)"}
              width={64}
              height={20}
            />
          )}
        </div>

        {/* Metrics row: Sharpe + Win Rate */}
        <div className="flex items-center gap-3 text-[11px]">
          <div className="flex items-center gap-1">
            <span className="text-[var(--color-text-muted)]">Sharpe</span>
            <span className="font-mono text-[var(--color-text-primary)]">
              {strategy.sharpe_ratio != null
                ? strategy.sharpe_ratio.toFixed(2)
                : "--"}
            </span>
          </div>
          <div className="flex items-center gap-1">
            <span className="text-[var(--color-text-muted)]">Win</span>
            <span className="font-mono text-[var(--color-text-primary)]">
              {strategy.win_rate != null
                ? formatPercent(strategy.win_rate)
                : "--"}
            </span>
          </div>
          {strategy.total_trades != null && (
            <div className="flex items-center gap-1">
              <span className="text-[var(--color-text-muted)]">Trades</span>
              <span className="font-mono text-[var(--color-text-primary)]">
                {strategy.total_trades}
              </span>
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
