/**
 * Calendar Heatmap — lightweight P&L calendar with color-coded days.
 * Pure implementation using CSS grid (no external deps).
 */
import { useMemo } from "react";
import { cn } from "@/lib/utils";

export interface WeightedDate {
  date: Date;
  weight: number;
}

interface CalendarHeatmapProps {
  weightedDates: WeightedDate[];
  numberOfMonths?: number;
  className?: string;
}

const WEEKDAYS = ["S", "M", "T", "W", "T", "F", "S"];

function getColorClass(weight: number, maxAbs: number): string {
  if (maxAbs === 0) return "bg-muted";
  const normalized = weight / maxAbs; // -1 to 1
  if (normalized < -0.6) return "bg-loss/60 text-white";
  if (normalized < -0.2) return "bg-loss/30 text-loss";
  if (normalized > 0.6) return "bg-profit/60 text-white";
  if (normalized > 0.2) return "bg-profit/30 text-profit";
  return "bg-muted";
}

function MonthGrid({
  year,
  month,
  dateMap,
  maxAbs,
}: {
  year: number;
  month: number;
  dateMap: Map<string, number>;
  maxAbs: number;
}) {
  const monthName = new Date(year, month).toLocaleString("en-US", { month: "short" });
  const firstDay = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();

  const cells: Array<{ day: number | null; key: string; weight: number }> = [];

  // Empty cells for offset
  for (let i = 0; i < firstDay; i++) {
    cells.push({ day: null, key: `empty-${i}`, weight: 0 });
  }

  for (let d = 1; d <= daysInMonth; d++) {
    const dateStr = `${year}-${String(month + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
    const weight = dateMap.get(dateStr) ?? 0;
    cells.push({ day: d, key: dateStr, weight });
  }

  return (
    <div className="space-y-1">
      <div className="text-xs font-medium text-muted-foreground">
        {monthName} {year}
      </div>
      <div className="grid grid-cols-7 gap-0.5">
        {WEEKDAYS.map((d, i) => (
          <div key={`hdr-${i}`} className="text-center text-[9px] text-muted-foreground/60">
            {d}
          </div>
        ))}
        {cells.map((cell) => (
          <div
            key={cell.key}
            className={cn(
              "aspect-square rounded-sm text-center text-[9px] leading-[1.8] transition-colors",
              cell.day != null ? getColorClass(cell.weight, maxAbs) : "bg-transparent",
              cell.day != null && "hover:ring-1 hover:ring-foreground/30 cursor-default",
            )}
            title={
              cell.day != null
                ? `${cell.key}: ${cell.weight >= 0 ? "+" : ""}${cell.weight.toLocaleString("en-IN")}`
                : undefined
            }
          >
            {cell.day ?? ""}
          </div>
        ))}
      </div>
    </div>
  );
}

export function CalendarHeatmap({ weightedDates, numberOfMonths = 3, className }: CalendarHeatmapProps) {
  const { months, dateMap, maxAbs } = useMemo(() => {
    const now = new Date();
    const ms: Array<{ year: number; month: number }> = [];
    for (let i = numberOfMonths - 1; i >= 0; i--) {
      const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
      ms.push({ year: d.getFullYear(), month: d.getMonth() });
    }

    const dm = new Map<string, number>();
    let ma = 0;
    for (const wd of weightedDates) {
      const key = `${wd.date.getFullYear()}-${String(wd.date.getMonth() + 1).padStart(2, "0")}-${String(wd.date.getDate()).padStart(2, "0")}`;
      dm.set(key, wd.weight);
      ma = Math.max(ma, Math.abs(wd.weight));
    }

    return { months: ms, dateMap: dm, maxAbs: ma };
  }, [weightedDates, numberOfMonths]);

  return (
    <div className={cn("flex gap-4", className)}>
      {months.map((m) => (
        <MonthGrid
          key={`${m.year}-${m.month}`}
          year={m.year}
          month={m.month}
          dateMap={dateMap}
          maxAbs={maxAbs}
        />
      ))}
    </div>
  );
}
