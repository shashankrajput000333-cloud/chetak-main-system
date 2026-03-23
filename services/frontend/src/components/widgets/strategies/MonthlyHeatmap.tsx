import { useMemo } from "react";
import { useMonthlyReturns } from "@/hooks/queries/useAnalytics";
import { HeatmapChart } from "@/components/charts/HeatmapChart";
import { formatPercent } from "@/lib/formatters";

interface MonthlyHeatmapProps {
  /** Optional strategy ID filter. If omitted, shows portfolio-level heatmap. */
  strategyId?: string;
}

const MONTH_LABELS = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

/**
 * MonthlyHeatmap -- Grid heatmap of monthly returns.
 *
 * Rows = months (Jan-Dec), Columns = years.
 * Cell color: green (profit), red (loss), intensity by magnitude.
 * Uses the existing HeatmapChart component.
 */
export function MonthlyHeatmap({ strategyId: _strategyId }: MonthlyHeatmapProps) {
  const { data, isLoading, error, refetch } = useMonthlyReturns();

  const { grid, yearLabels } = useMemo(() => {
    if (!data) return { grid: [], yearLabels: [] };

    // API returns: { monthly_returns: { "2026-01": 2.3, "2026-02": -1.1, ... } }
    // or: [ { year: 2026, month: 1, return_pct: 2.3 }, ... ]
    let entries: Array<{ year: number; month: number; value: number }> = [];

    if (data.monthly_returns && typeof data.monthly_returns === "object") {
      // Dictionary format: "YYYY-MM" -> value
      for (const [key, val] of Object.entries(data.monthly_returns)) {
        const [yearStr, monthStr] = key.split("-");
        entries.push({
          year: parseInt(yearStr, 10),
          month: parseInt(monthStr, 10),
          value: val as number,
        });
      }
    } else if (Array.isArray(data)) {
      entries = data.map((d: { year: number; month: number; return_pct?: number; value?: number }) => ({
        year: d.year,
        month: d.month,
        value: d.return_pct ?? d.value ?? 0,
      }));
    }

    if (entries.length === 0) return { grid: [], yearLabels: [] };

    // Get unique years sorted
    const years = [...new Set(entries.map((e) => e.year))].sort();

    // Build 12 x N grid (rows = months, cols = years)
    const gridData: number[][] = Array.from({ length: 12 }, () =>
      Array(years.length).fill(0),
    );

    for (const entry of entries) {
      const colIdx = years.indexOf(entry.year);
      const rowIdx = entry.month - 1;
      if (colIdx >= 0 && rowIdx >= 0 && rowIdx < 12) {
        gridData[rowIdx][colIdx] = entry.value;
      }
    }

    return {
      grid: gridData,
      yearLabels: years.map(String),
    };
  }, [data]);

  return (
    <div data-testid="monthly-heatmap-widget">
      <HeatmapChart
        data={grid}
        xLabels={yearLabels}
        yLabels={MONTH_LABELS}
        format={(v) => (v === 0 ? "--" : formatPercent(v))}
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        onRetry={() => refetch()}
        heightClass="h-80"
      />
    </div>
  );
}
