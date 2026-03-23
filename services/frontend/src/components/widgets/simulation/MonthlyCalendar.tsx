import { useMemo } from "react";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { cn } from "@/lib/utils";
import { useSimulationStore } from "./useSimulationStore";
import type { MonthlyReturnCell } from "./types";

const MONTH_LABELS = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

/**
 * Return color for a monthly return percentage.
 * Green for positive, red for negative, scaled by magnitude.
 */
function returnColor(pct: number): string {
  if (pct >= 0) {
    const intensity = Math.min(1, pct / 10); // 10% = full green
    const r = Math.round(26 + (0 - 26) * intensity);
    const g = Math.round(26 + (200 - 26) * intensity);
    const b = Math.round(36 + (83 - 36) * intensity);
    return `rgb(${r}, ${g}, ${b})`;
  } else {
    const intensity = Math.min(1, Math.abs(pct) / 10);
    const r = Math.round(26 + (255 - 26) * intensity);
    const g = Math.round(26 + (23 - 26) * intensity);
    const b = Math.round(36 + (68 - 36) * intensity);
    return `rgb(${r}, ${g}, ${b})`;
  }
}

/**
 * MonthlyCalendar -- Monthly returns heatmap grid.
 * Rows = years, Columns = months (Jan-Dec).
 * Green/red by return percentage.
 */
export function MonthlyCalendar() {
  const result = useSimulationStore((s) => s.backtestResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const cells: MonthlyReturnCell[] = result?.monthly_returns ?? [];

  // Build year-month grid
  const { years, grid } = useMemo(() => {
    if (cells.length === 0) return { years: [] as number[], grid: new Map<string, number>() };

    const yearSet = new Set<number>();
    const map = new Map<string, number>();

    for (const c of cells) {
      yearSet.add(c.year);
      map.set(`${c.year}-${c.month}`, c.return_pct);
    }

    const sortedYears = [...yearSet].sort();
    return { years: sortedYears, grid: map };
  }, [cells]);

  return (
    <div className="p-3 h-full" data-testid="monthly-calendar-widget">
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={cells.length === 0}
        heightClass="h-full"
        testId="monthly-calendar"
      >
        <div className="overflow-auto h-full">
          <div
            className="grid gap-px"
            style={{
              gridTemplateColumns: `60px repeat(12, 1fr)`,
            }}
            role="grid"
            aria-label="Monthly returns calendar"
          >
            {/* Header row */}
            <div />
            {MONTH_LABELS.map((m) => (
              <div
                key={`h-${m}`}
                className="text-[10px] text-center text-[var(--color-text-muted)] font-mono py-1"
              >
                {m}
              </div>
            ))}

            {/* Year rows */}
            {years.map((year) => (
              <>
                <div
                  key={`y-${year}`}
                  className="text-[10px] text-right text-[var(--color-text-muted)] font-mono pr-2 flex items-center justify-end"
                >
                  {year}
                </div>
                {Array.from({ length: 12 }, (_, monthIdx) => {
                  const key = `${year}-${monthIdx + 1}`;
                  const value = grid.get(key);

                  if (value === undefined) {
                    return (
                      <div
                        key={key}
                        className="min-h-7 rounded-sm bg-[var(--color-surface-2)]"
                        role="gridcell"
                      />
                    );
                  }

                  return (
                    <div
                      key={key}
                      className={cn(
                        "flex items-center justify-center rounded-sm",
                        "text-[9px] font-mono min-h-7",
                        Math.abs(value) > 3 ? "text-white" : "text-[var(--color-text-primary)]",
                      )}
                      style={{ backgroundColor: returnColor(value) }}
                      title={`${MONTH_LABELS[monthIdx]} ${year}: ${value >= 0 ? "+" : ""}${value.toFixed(1)}%`}
                      role="gridcell"
                    >
                      {value >= 0 ? "+" : ""}{value.toFixed(1)}
                    </div>
                  );
                })}
              </>
            ))}
          </div>
        </div>
      </ChartWrapper>
    </div>
  );
}
