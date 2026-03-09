import { useQueryClient, useMutation } from "@tanstack/react-query";
import { cn } from "@/lib/utils";
import { formatPnL } from "@/lib/formatters";
import { strategiesApi } from "@/api/endpoints/strategies";
import { useTab } from "@/hooks/use-tab";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import type { Strategy, StrategyStatus } from "@/types/strategy";

const STATUS_COLORS: Record<string, string> = {
  running: "bg-[#00c853]",
  paused: "bg-[#f59e0b]",
  error: "bg-[#ff1744]",
  stopped: "bg-[#4a4f6a]",
};

interface StrategyCardProps {
  strategy: Strategy;
  status?: StrategyStatus;
}

export function StrategyCard({ strategy, status }: StrategyCardProps) {
  const queryClient = useQueryClient();
  const { openStrategy } = useTab();

  const toggleMutation = useMutation({
    mutationFn: () =>
      (strategy.enabled ?? strategy.is_active)
        ? strategiesApi.disable(strategy.id)
        : strategiesApi.enable(strategy.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
    },
  });

  const displaySymbols = strategy.symbols.length > 3
    ? `${strategy.symbols.slice(0, 3).join(", ")} +${strategy.symbols.length - 3}`
    : strategy.symbols.join(", ");

  const isActive = strategy.enabled ?? strategy.is_active;
  const statusKey = status?.status ?? (isActive ? "running" : "stopped");

  return (
    <Card
      className="cursor-pointer hover:bg-[var(--color-surface-2)] transition-colors border-[var(--color-border)] bg-[var(--color-surface-1)] py-0"
      onClick={() => openStrategy(strategy.id, strategy.name)}
    >
      <CardContent className="p-4">
        {/* Header: status dot + name + type badge */}
        <div className="flex items-center gap-2 mb-2">
          <span
            className={cn("w-2 h-2 rounded-full shrink-0", STATUS_COLORS[statusKey] ?? STATUS_COLORS.stopped)}
          />
          <span className="text-sm font-semibold text-[var(--color-text-primary)] truncate flex-1">
            {strategy.name}
          </span>
          <Badge variant="secondary" className="text-[10px] px-1.5 py-0 shrink-0">
            {strategy.strategy_type || strategy.type}
          </Badge>
        </div>

        {/* Symbols */}
        <p className="text-xs text-[var(--color-text-muted)] font-mono mb-3 truncate">
          {displaySymbols || "No symbols"}
        </p>

        {/* Metrics row */}
        <div className="flex items-center justify-between text-xs mb-3">
          <div>
            <span className="text-[var(--color-text-muted)]">P&L: </span>
            {status?.today_pnl != null ? (
              <span
                className={cn(
                  "font-mono font-medium",
                  status.today_pnl > 0
                    ? "text-[var(--color-profit)]"
                    : status.today_pnl < 0
                      ? "text-[var(--color-loss)]"
                      : "text-[var(--color-text-secondary)]",
                )}
              >
                {formatPnL(status.today_pnl)}
              </span>
            ) : (
              <span className="text-[var(--color-text-muted)]">&mdash;</span>
            )}
          </div>
          <div>
            <span className="text-[var(--color-text-muted)]">Trades: </span>
            <span className="text-[var(--color-text-secondary)] font-mono">
              {status?.today_trades ?? 0}
            </span>
          </div>
        </div>

        {/* Enable/disable switch */}
        <div
          className="flex items-center justify-between pt-2 border-t border-[var(--color-border)]"
          onClick={(e) => e.stopPropagation()}
        >
          <span className="text-xs text-[var(--color-text-secondary)]">
            {isActive ? "Active" : "Inactive"}
          </span>
          <Switch
            size="sm"
            checked={isActive}
            disabled={toggleMutation.isPending}
            onCheckedChange={() => toggleMutation.mutate()}
          />
        </div>
      </CardContent>
    </Card>
  );
}
