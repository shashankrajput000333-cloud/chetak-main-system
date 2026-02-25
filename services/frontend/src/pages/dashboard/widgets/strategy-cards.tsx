import { useNavigate } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Activity } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Strategy } from "@/lib/types";

interface StrategyCardsProps {
  strategies: Strategy[];
  onToggle?: (id: string, enabled: boolean) => void;
}

export function StrategyCards({ strategies, onToggle }: StrategyCardsProps) {
  const navigate = useNavigate();
  const display = strategies.slice(0, 6);

  return (
    <Card className="h-full overflow-auto">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Strategies
        </CardTitle>
        <Activity className="h-4 w-4 text-muted-foreground" />
      </CardHeader>
      <CardContent className="space-y-2">
        {display.length === 0 ? (
          <p className="py-4 text-center text-sm text-muted-foreground">
            No strategies configured
          </p>
        ) : (
          display.map((s) => {
            const pnl = (s.parameters as Record<string, unknown>)?.["pnl"] as number | undefined;
            return (
              <div
                key={s.id}
                className="flex items-center justify-between rounded-md border border-border/50 p-2.5 hover:bg-muted/30 cursor-pointer transition-colors"
                onClick={() => navigate(`/strategies/${s.id}`)}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <Switch
                    checked={s.enabled}
                    onCheckedChange={(checked) => {
                      onToggle?.(s.id, checked);
                    }}
                    onClick={(e) => e.stopPropagation()}
                    className="scale-75"
                  />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{s.name}</p>
                    <p className="truncate text-xs text-muted-foreground">
                      {s.type ?? s.strategy_type ?? "—"}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {pnl != null && (
                    <span className={cn(
                      "font-mono text-xs tabular-nums",
                      pnl >= 0 ? "text-profit" : "text-loss",
                    )}>
                      {pnl >= 0 ? "+" : ""}{pnl.toFixed(0)}
                    </span>
                  )}
                  <Badge variant={s.enabled ? "default" : "secondary"} className="text-[10px]">
                    {s.enabled ? "ON" : "OFF"}
                  </Badge>
                </div>
              </div>
            );
          })
        )}
      </CardContent>
    </Card>
  );
}
