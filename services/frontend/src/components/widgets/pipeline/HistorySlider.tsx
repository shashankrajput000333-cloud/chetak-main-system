/**
 * HistorySlider — Date picker for selecting which day's pipeline data to view.
 *
 * Uses a native date input styled to match the dark theme.
 * Navigation buttons for previous/next day. Default: today (IST).
 */
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface HistorySliderProps {
  /** Currently selected date (YYYY-MM-DD) */
  date: string;
  /** Callback when date changes */
  onDateChange: (date: string) => void;
}

/** Get today's date in IST as YYYY-MM-DD */
export function getTodayIST(): string {
  const now = new Date();
  // Format in IST timezone
  const istStr = now.toLocaleDateString("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  return istStr; // en-CA locale gives YYYY-MM-DD format
}

function shiftDate(dateStr: string, days: number): string {
  // Parse YYYY-MM-DD manually to avoid timezone issues
  const [y, m, d] = dateStr.split("-").map(Number);
  const date = new Date(y, m - 1, d + days);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function HistorySlider({ date, onDateChange }: HistorySliderProps) {
  const today = getTodayIST();
  const isToday = date === today;

  return (
    <div className="flex items-center gap-3" data-testid="history-slider">
      <Button
        variant="ghost"
        size="sm"
        onClick={() => onDateChange(shiftDate(date, -1))}
        className="h-7 px-2 text-xs text-[var(--color-text-secondary)]"
        data-testid="history-prev"
      >
        &larr; Prev
      </Button>

      <input
        type="date"
        value={date}
        max={today}
        onChange={(e) => {
          if (e.target.value) onDateChange(e.target.value);
        }}
        className={cn(
          "h-7 px-2 text-xs font-mono rounded-md",
          "bg-[var(--color-surface-2)] border border-[var(--color-surface-3)]",
          "text-[var(--color-text-primary)]",
          "focus:outline-none focus:border-[var(--color-primary)]",
          "[color-scheme:dark]",
        )}
        data-testid="history-date-input"
      />

      <Button
        variant="ghost"
        size="sm"
        onClick={() => onDateChange(shiftDate(date, 1))}
        disabled={isToday}
        className="h-7 px-2 text-xs text-[var(--color-text-secondary)]"
        data-testid="history-next"
      >
        Next &rarr;
      </Button>

      {!isToday && (
        <Button
          variant="outline"
          size="sm"
          onClick={() => onDateChange(today)}
          className="h-7 px-2 text-xs"
          data-testid="history-today"
        >
          Today
        </Button>
      )}
    </div>
  );
}
