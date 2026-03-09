import { cn } from "@/lib/utils";
import { formatINR, formatPnL, formatPercent } from "@/lib/formatters";

interface KPICardProps {
  label: string;
  value: string;
  subValue?: string;
  trend?: "up" | "down" | "neutral";
}

function KPICard({ label, value, subValue, trend }: KPICardProps) {
  return (
    <div className="bg-[var(--color-surface-1)] rounded-lg border border-[var(--color-border)] p-4">
      <p className="text-xs text-[var(--color-text-secondary)] mb-1">{label}</p>
      <p className={cn(
        "text-xl font-semibold font-mono",
        trend === "up" && "text-[var(--color-profit)]",
        trend === "down" && "text-[var(--color-loss)]",
        (!trend || trend === "neutral") && "text-[var(--color-text-primary)]",
      )}>
        {value}
      </p>
      {subValue && (
        <p className="text-xs text-[var(--color-text-muted)] mt-0.5">{subValue}</p>
      )}
    </div>
  );
}

interface KPIStripProps {
  totalPnl: number;
  equity: number;
  marginUsed: number;
  activeStrategies: number;
  positionsCount: number;
}

export function KPIStrip({ totalPnl, equity, marginUsed, activeStrategies, positionsCount }: KPIStripProps) {
  const pnlTrend = totalPnl > 0 ? "up" as const : totalPnl < 0 ? "down" as const : "neutral" as const;
  const marginPct = equity > 0 ? (marginUsed / equity) * 100 : 0;

  return (
    <div className="grid grid-cols-5 gap-3">
      <KPICard label="Today's P&L" value={formatPnL(totalPnl)} trend={pnlTrend} />
      <KPICard label="Equity" value={formatINR(equity)} />
      <KPICard label="Margin Used" value={formatINR(marginUsed)} subValue={`${formatPercent(marginPct)} utilized`} />
      <KPICard label="Active Strategies" value={String(activeStrategies)} />
      <KPICard label="Open Positions" value={String(positionsCount)} />
    </div>
  );
}
