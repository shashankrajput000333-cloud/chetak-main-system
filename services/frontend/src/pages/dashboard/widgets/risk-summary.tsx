import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { ShieldAlert, TrendingDown, Zap } from "lucide-react";
import { cn } from "@/lib/utils";

interface RiskSummaryProps {
  killSwitchActive: boolean;
  maxDrawdownPct: number;
  dailyOrderCount: number;
  orderLimit?: number;
}

export function RiskSummary({
  killSwitchActive,
  maxDrawdownPct,
  dailyOrderCount,
  orderLimit = 1000,
}: RiskSummaryProps) {
  const otrPct = Math.min((dailyOrderCount / orderLimit) * 100, 100);

  return (
    <Card className="h-full">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Risk Summary
        </CardTitle>
        <ShieldAlert className="h-4 w-4 text-muted-foreground" />
      </CardHeader>
      <CardContent className="space-y-3">
        {/* Kill Switch Status */}
        <div className={cn(
          "flex items-center gap-2 rounded-md p-2.5",
          killSwitchActive ? "bg-loss/15" : "bg-profit/10",
        )}>
          <div className={cn(
            "h-2.5 w-2.5 rounded-full",
            killSwitchActive ? "bg-loss animate-pulse" : "bg-profit",
          )} />
          <span className={cn(
            "text-sm font-semibold",
            killSwitchActive ? "text-loss" : "text-profit",
          )}>
            Kill Switch: {killSwitchActive ? "ACTIVE" : "Normal"}
          </span>
        </div>

        {/* Max Drawdown */}
        <div className="space-y-1">
          <div className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-1 text-muted-foreground">
              <TrendingDown className="h-3 w-3" />
              Max Drawdown
            </span>
            <span className="font-mono font-medium">{maxDrawdownPct.toFixed(2)}%</span>
          </div>
          <Progress
            value={Math.min(maxDrawdownPct, 100)}
            className="h-1.5"
          />
        </div>

        {/* OTR */}
        <div className="space-y-1">
          <div className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-1 text-muted-foreground">
              <Zap className="h-3 w-3" />
              Daily Orders (OTR)
            </span>
            <span className="font-mono font-medium">
              {dailyOrderCount}/{orderLimit}
            </span>
          </div>
          <Progress
            value={otrPct}
            className="h-1.5"
          />
        </div>
      </CardContent>
    </Card>
  );
}
