/**
 * E11: Win Rate Heatmap — strategy x hour grid showing win rates.
 * Glass Cockpit pattern: read-only color-coded grid where green = profitable
 * hours and red = unprofitable hours for each strategy.
 */
import { Fragment } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export interface WinRateHeatmapRow {
  strategy: string;
  hours: { hour: string; winRate: number }[];
}

interface WinRateHeatmapProps {
  data: WinRateHeatmapRow[];
  className?: string;
}

function cellColor(winRate: number): string {
  // No data
  if (winRate < 0) return "bg-muted";
  // Strong loss
  if (winRate < 30) return "bg-red-600/80";
  // Moderate loss
  if (winRate < 40) return "bg-red-500/50";
  // Break-even zone
  if (winRate < 50) return "bg-red-400/30";
  // Slight profit
  if (winRate < 55) return "bg-emerald-400/20";
  // Moderate profit
  if (winRate < 65) return "bg-emerald-500/40";
  // Strong profit
  if (winRate < 75) return "bg-emerald-500/60";
  // Excellent
  return "bg-emerald-600/80";
}

function cellTextColor(winRate: number): string {
  if (winRate < 0) return "text-muted-foreground";
  if (winRate < 40) return "text-red-200";
  if (winRate < 50) return "text-red-100";
  if (winRate >= 65) return "text-emerald-100";
  return "text-foreground";
}

export function WinRateHeatmap({ data, className }: WinRateHeatmapProps) {
  // Extract all unique hours across all strategies
  const allHours: string[] =
    data.length > 0
      ? data[0].hours.map((h) => h.hour)
      : [];

  return (
    <Card className={cn("h-full flex flex-col", className)} data-testid="win-rate-heatmap">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Win Rate by Strategy &times; Hour
        </CardTitle>
        <div className="flex items-center gap-3 pt-1">
          <div className="flex items-center gap-1">
            <div className="h-2.5 w-2.5 rounded-sm bg-red-500/60" />
            <span className="text-[10px] text-muted-foreground">&lt;50%</span>
          </div>
          <div className="flex items-center gap-1">
            <div className="h-2.5 w-2.5 rounded-sm bg-emerald-500/60" />
            <span className="text-[10px] text-muted-foreground">&ge;50%</span>
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex-1 min-h-0 overflow-auto">
        {data.length === 0 ? (
          <p className="text-xs text-muted-foreground text-center py-6">
            No win rate data available
          </p>
        ) : (
          <div className="overflow-x-auto">
            <div
              className="grid gap-px"
              style={{
                gridTemplateColumns: `minmax(100px, auto) repeat(${allHours.length}, minmax(32px, 1fr))`,
              }}
            >
              {/* Header row */}
              <div className="text-[10px] text-muted-foreground font-medium px-1 py-0.5" />
              {allHours.map((hour) => (
                <div
                  key={`header-${hour}`}
                  className="text-[9px] text-muted-foreground text-center font-mono py-0.5"
                >
                  {hour}
                </div>
              ))}

              {/* Data rows */}
              {data.map((row) => (
                <Fragment key={`row-${row.strategy}`}>
                  <div
                    className="text-[10px] text-foreground font-medium px-1 py-1 truncate"
                    title={row.strategy}
                  >
                    {row.strategy}
                  </div>
                  {row.hours.map((h) => (
                    <div
                      key={`${row.strategy}-${h.hour}`}
                      className={cn(
                        "rounded-sm text-center py-1 font-mono text-[9px] tabular-nums",
                        cellColor(h.winRate),
                        cellTextColor(h.winRate),
                      )}
                      title={`${row.strategy} @ ${h.hour}: ${h.winRate >= 0 ? `${h.winRate.toFixed(0)}%` : "N/A"}`}
                    >
                      {h.winRate >= 0 ? h.winRate.toFixed(0) : "--"}
                    </div>
                  ))}
                </Fragment>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
