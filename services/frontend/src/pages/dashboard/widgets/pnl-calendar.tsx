/**
 * P&L Calendar Widget — 3-month heatmap of daily P&L.
 */
import { useQuery } from "@tanstack/react-query";
import { analyticsApi } from "@/api/endpoints/analytics";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { CalendarHeatmap, type WeightedDate } from "@/components/ui/calendar-heatmap";
import { Skeleton } from "@/components/ui/skeleton";
import { CalendarDays } from "lucide-react";
import { useMemo } from "react";

export function PnlCalendar() {
  const { data: monthlyRes, isLoading } = useQuery({
    queryKey: ["analytics-monthly"],
    queryFn: () => analyticsApi.getMonthly(),
    staleTime: 60_000,
  });

  const weightedDates: WeightedDate[] = useMemo(() => {
    const entries = monthlyRes?.entries ?? [];
    // Map monthly entries to per-day weights (approximate daily from monthly P&L)
    const dates: WeightedDate[] = [];
    for (const entry of entries) {
      const dailyPnl = entry.pnl / 22; // ~22 trading days per month
      const daysInMonth = new Date(entry.year, entry.month, 0).getDate();
      for (let d = 1; d <= daysInMonth; d++) {
        const date = new Date(entry.year, entry.month - 1, d);
        const dow = date.getDay();
        if (dow === 0 || dow === 6) continue; // Skip weekends
        dates.push({ date, weight: dailyPnl });
      }
    }
    return dates;
  }, [monthlyRes]);

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex flex-row items-center gap-2 pb-2">
        <CalendarDays className="h-3.5 w-3.5 text-muted-foreground" />
        <CardTitle className="text-sm font-medium text-muted-foreground">
          P&L Calendar
        </CardTitle>
      </CardHeader>
      <CardContent className="flex-1 overflow-auto pt-0">
        {isLoading ? (
          <Skeleton className="h-32 w-full" />
        ) : (
          <CalendarHeatmap
            weightedDates={weightedDates}
            numberOfMonths={3}
          />
        )}
      </CardContent>
    </Card>
  );
}
