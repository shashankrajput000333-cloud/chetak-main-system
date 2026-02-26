/**
 * Strategy Cards Widget — compact strategy rows with sparklines.
 * Pattern: Hummingbot Instances page — each row shows key metrics.
 */
import { useNavigate } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { SparkChart } from "@/components/ui/spark-chart";
import { Activity } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import type { Strategy } from "@/lib/types";

interface StrategyCardsProps {
  strategies: Strategy[];
  onToggle?: (id: string, enabled: boolean) => void;
}

/** Generate synthetic 7-day P&L trend for demo */
function syntheticPnlTrend(pnl: number): number[] {
  const points: number[] = [];
  let v = 0;
  for (let i = 0; i < 7; i++) {
    v += (pnl / 7) + (Math.random() - 0.5) * Math.abs(pnl) * 0.3;
    points.push(v);
  }
  return points;
}

export function StrategyCards({ strategies, onToggle }: StrategyCardsProps) {
  const navigate = useNavigate();
  const display = strategies.slice(0, 8);

  return (
    <Card className="h-full overflow-auto">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Strategies
        </CardTitle>
        <div className="flex items-center gap-1.5">
          <span className="text-[10px] text-muted-foreground">
            {strategies.length} total
          </span>
          <Activity className="h-4 w-4 text-muted-foreground" />
        </div>
      </CardHeader>
      <CardContent className="space-y-1 px-3">
        {display.length === 0 ? (
          <p className="py-4 text-center text-sm text-muted-foreground">
            No strategies configured
          </p>
        ) : (
          display.map((s) => {
            const pnl =
              (s.parameters as Record<string, unknown>)?.["pnl"] as
                | number
                | undefined;
            const winRate =
              ((s.parameters as Record<string, unknown>)?.["win_rate"] as number) ?? 0;
            const sparkData = syntheticPnlTrend(pnl ?? 0);

            return (
              <div
                key={s.id}
                className="flex items-center gap-2 rounded-md border border-border/40 px-2.5 py-1.5 hover:bg-muted/20 cursor-pointer transition-colors"
                onClick={() => navigate(`/strategies/${s.id}`)}
              >
                {/* Switch */}
                <Switch
                  checked={s.enabled}
                  onCheckedChange={(checked) => onToggle?.(s.id, checked)}
                  onClick={(e) => e.stopPropagation()}
                  className="scale-[0.65]"
                />

                {/* Status dot */}
                <div
                  className={cn(
                    "h-1.5 w-1.5 rounded-full shrink-0",
                    s.enabled ? "bg-profit" : "bg-surface-600",
                  )}
                />

                {/* Name & type */}
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs font-medium leading-tight">
                    {s.name}
                  </p>
                  <p className="truncate text-[10px] text-muted-foreground leading-tight">
                    {s.type ?? s.strategy_type ?? "—"}
                  </p>
                </div>

                {/* Sparkline */}
                <SparkChart
                  data={sparkData}
                  color={pnl != null && pnl >= 0 ? "profit" : "loss"}
                  width={48}
                  height={18}
                  type="line"
                />

                {/* P&L */}
                <div className="text-right min-w-[60px]">
                  {pnl != null ? (
                    <span
                      className={cn(
                        "font-mono text-xs tabular-nums font-medium",
                        pnl >= 0 ? "text-profit" : "text-loss",
                      )}
                    >
                      {pnl >= 0 ? "+" : ""}
                      {formatINR(pnl)}
                    </span>
                  ) : (
                    <span className="text-[10px] text-muted-foreground">—</span>
                  )}
                </div>

                {/* Win rate mini-bar */}
                {winRate > 0 && (
                  <div className="hidden xl:flex items-center gap-1 min-w-[45px]">
                    <div className="h-1 w-full rounded-full bg-surface-700 overflow-hidden">
                      <div
                        className={cn(
                          "h-full rounded-full",
                          winRate >= 50 ? "bg-profit" : "bg-loss",
                        )}
                        style={{ width: `${Math.min(winRate, 100)}%` }}
                      />
                    </div>
                    <span className="font-mono text-[9px] text-muted-foreground">
                      {winRate.toFixed(0)}%
                    </span>
                  </div>
                )}

                {/* Status badge */}
                <Badge
                  variant={s.enabled ? "default" : "secondary"}
                  className="text-[9px] h-4 px-1"
                >
                  {s.enabled ? "ON" : "OFF"}
                </Badge>
              </div>
            );
          })
        )}
      </CardContent>
    </Card>
  );
}
