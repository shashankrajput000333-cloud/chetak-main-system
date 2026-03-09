import { TrendingDown } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatPnL, formatINR } from "@/lib/formatters";
import type { RiskMetrics } from "@/types/risk";

interface DailyLossPanelProps {
  metrics: RiskMetrics;
}

export function DailyLossPanel({ metrics }: DailyLossPanelProps) {
  const absLoss = Math.abs(metrics.daily_pnl);
  const progressPct = Math.min((absLoss / metrics.daily_loss_limit) * 100, 100);

  const barColor =
    progressPct > 80
      ? "var(--color-loss)"
      : progressPct > 50
        ? "var(--color-warn)"
        : "var(--color-profit)";

  const remaining = metrics.daily_loss_limit - absLoss;
  const isProfit = metrics.daily_pnl >= 0;

  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <TrendingDown className="size-4" />
          Daily P&L
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* P&L value */}
        <div>
          <span
            className="text-2xl font-bold"
            style={{ color: isProfit ? "var(--color-profit)" : "var(--color-loss)" }}
          >
            {formatPnL(metrics.daily_pnl)}
          </span>
        </div>

        {/* Loss limit info */}
        <div className="space-y-2">
          <div className="flex justify-between text-xs text-[var(--color-text-secondary)]">
            <span>Daily Loss Limit</span>
            <span>{formatINR(metrics.daily_loss_limit)}</span>
          </div>

          {/* Progress bar */}
          <div className="relative h-3 rounded-full bg-[var(--color-surface-1)] border border-[var(--color-border)] overflow-hidden">
            <div
              className="absolute inset-y-0 left-0 rounded-full transition-all duration-500"
              style={{
                width: `${progressPct}%`,
                background: `linear-gradient(90deg, ${barColor}88, ${barColor})`,
              }}
            />
          </div>

          {/* Remaining */}
          <div className="flex justify-between text-xs">
            <span className="text-[var(--color-text-muted)]">
              {progressPct.toFixed(0)}% consumed
            </span>
            <span className="text-[var(--color-text-secondary)]">
              {remaining > 0 ? `${formatINR(remaining)} remaining` : "Limit reached"}
            </span>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
