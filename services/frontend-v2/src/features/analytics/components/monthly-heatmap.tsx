import { useMemo } from "react";
import { formatCompact, formatPnL, formatPercent } from "@/lib/formatters";
import type { MonthlyPnLResponse, MonthlyEntry } from "@/types/analytics";

interface MonthlyHeatmapProps {
  data: MonthlyPnLResponse;
}

const MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function getCellColor(pnl: number, maxAbs: number): string {
  if (pnl === 0 || maxAbs === 0) return "var(--color-surface-2)";

  const magnitude = Math.min(Math.abs(pnl) / maxAbs, 1);
  const lightness = 15 + magnitude * 20; // L varies 15-35

  if (pnl > 0) return `hsl(145, 60%, ${lightness}%)`;
  return `hsl(350, 60%, ${lightness}%)`;
}

export function MonthlyHeatmap({ data }: MonthlyHeatmapProps) {
  const { yearMap, years, maxAbsPnl } = useMemo(() => {
    const map = new Map<number, Map<number, MonthlyEntry>>();
    let maxAbs = 0;

    for (const entry of data.entries) {
      if (!map.has(entry.year)) map.set(entry.year, new Map());
      map.get(entry.year)!.set(entry.month, entry);
      maxAbs = Math.max(maxAbs, Math.abs(entry.pnl));
    }

    const sortedYears = Array.from(map.keys()).sort((a, b) => a - b);
    return { yearMap: map, years: sortedYears, maxAbsPnl: maxAbs };
  }, [data.entries]);

  return (
    <div className="space-y-4">
      {/* Heatmap grid */}
      <div
        className="grid gap-1 font-mono text-xs"
        style={{ gridTemplateColumns: "60px repeat(12, 1fr)" }}
      >
        {/* Header row */}
        <div className="text-[var(--color-text-muted)] font-semibold py-1 text-center">
          Year
        </div>
        {MONTH_LABELS.map((m) => (
          <div key={m} className="text-[var(--color-text-muted)] font-semibold py-1 text-center">
            {m}
          </div>
        ))}

        {/* Data rows */}
        {years.map((year) => {
          const monthMap = yearMap.get(year)!;
          return (
            <div key={year} className="contents">
              <div className="text-[var(--color-text-secondary)] font-semibold py-2 text-center flex items-center justify-center">
                {year}
              </div>
              {Array.from({ length: 12 }, (_, i) => {
                const entry = monthMap.get(i + 1);
                const pnl = entry?.pnl ?? 0;
                const hasPnl = entry != null;
                const bg = hasPnl ? getCellColor(pnl, maxAbsPnl) : "var(--color-surface-2)";
                const textColor = hasPnl
                  ? pnl >= 0
                    ? "var(--color-profit)"
                    : "var(--color-loss)"
                  : "var(--color-text-muted)";

                return (
                  <div
                    key={i}
                    className="rounded py-2 px-1 text-center cursor-default transition-opacity hover:opacity-80"
                    style={{ backgroundColor: bg, color: textColor }}
                    title={
                      hasPnl
                        ? `${formatPercent(entry!.return_pct)}, ${entry!.trade_count} trades`
                        : "No data"
                    }
                  >
                    {hasPnl ? formatCompact(pnl) : "-"}
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>

      {/* Best / Worst month */}
      <div className="flex gap-6 text-sm">
        <span className="text-[var(--color-text-muted)]">
          Best Month:{" "}
          <span className="font-mono text-[var(--color-profit)]">
            {formatPnL(data.best_month_pnl)}
          </span>
        </span>
        <span className="text-[var(--color-text-muted)]">
          Worst Month:{" "}
          <span className="font-mono text-[var(--color-loss)]">
            {formatPnL(data.worst_month_pnl)}
          </span>
        </span>
      </div>
    </div>
  );
}
