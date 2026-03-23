/**
 * Time-of-Day P&L Heatmap — reveals strategy time-of-day bias.
 * Uses GET /analytics/time-of-day endpoint.
 */
import { useQuery } from "@tanstack/react-query";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import api from "@/api/client";

interface TodEntry {
  hour: number;
  trade_count: number;
  avg_pnl: number;
  total_pnl: number;
  win_rate: number;
}

const HOUR_LABELS: Record<number, string> = {
  9: "9:15",
  10: "10:00",
  11: "11:00",
  12: "12:00",
  13: "13:00",
  14: "14:00",
  15: "15:00",
};

export function TodHeatmap() {
  const { data } = useQuery({
    queryKey: ["analytics-tod"],
    queryFn: async () => {
      const res = await api.get("/analytics/time-of-day");
      return (res.data?.entries ?? []) as TodEntry[];
    },
    staleTime: 60_000,
    refetchInterval: 120_000,
  });

  const entries = data ?? [];

  if (entries.length === 0) {
    return (
      <div className="flex h-full items-center justify-center">
        <p className="text-sm text-muted-foreground">
          No trade data for time analysis
        </p>
      </div>
    );
  }

  const maxAbsPnl = Math.max(...entries.map((e) => Math.abs(e.total_pnl)), 1);

  return (
    <div className="flex h-full flex-col gap-2">
      <div className="text-[10px] text-muted-foreground uppercase tracking-wider">
        P&amp;L by Hour of Day (IST)
      </div>
      <div className="flex gap-1 flex-1 items-end">
        {entries.map((e) => {
          const intensity = Math.min(Math.abs(e.total_pnl) / maxAbsPnl, 1);
          const isProfit = e.total_pnl >= 0;

          return (
            <div
              key={e.hour}
              className={cn(
                "flex-1 flex flex-col items-center gap-1",
              )}
              title={`${HOUR_LABELS[e.hour] ?? e.hour + ":00"}\nTrades: ${e.trade_count}\nAvg: ${formatINR(e.avg_pnl)}\nTotal: ${formatINR(e.total_pnl)}\nWin: ${e.win_rate}%`}
            >
              {/* Bar */}
              <div
                className="w-full rounded-sm transition-all"
                style={{
                  height: `${Math.max(intensity * 100, 8)}%`,
                  backgroundColor: isProfit
                    ? `rgba(16, 185, 129, ${0.2 + intensity * 0.6})`
                    : `rgba(239, 68, 68, ${0.2 + intensity * 0.6})`,
                }}
              />
              {/* Label */}
              <span className="text-[9px] text-muted-foreground font-mono-price">
                {HOUR_LABELS[e.hour] ?? `${e.hour}:00`}
              </span>
              {/* Trade count */}
              <span className="text-[8px] text-muted-foreground/60">
                {e.trade_count}
              </span>
            </div>
          );
        })}
      </div>
      {/* Legend */}
      <div className="flex justify-between text-[9px] text-muted-foreground px-1">
        <span>Market Open</span>
        <span>Market Close</span>
      </div>
    </div>
  );
}
