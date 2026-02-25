import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TrendingUp, TrendingDown, Wallet } from "lucide-react";
import { formatINR } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface PnlSummaryProps {
  totalPnl: number;
  realizedPnl: number;
  unrealizedPnl: number;
  openPositions: number;
}

export function PnlSummary({ totalPnl, realizedPnl, unrealizedPnl, openPositions }: PnlSummaryProps) {
  const isProfit = totalPnl >= 0;

  return (
    <Card className="h-full">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Portfolio P&L
        </CardTitle>
        <Wallet className="h-4 w-4 text-muted-foreground" />
      </CardHeader>
      <CardContent className="space-y-3">
        <div>
          <p className={cn(
            "text-2xl font-bold font-mono tabular-nums",
            isProfit ? "text-profit" : "text-loss",
          )}>
            {isProfit ? "+" : ""}{formatINR(totalPnl)}
          </p>
          <p className="text-xs text-muted-foreground">Net P&L today</p>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-md bg-profit/10 p-2">
            <div className="flex items-center gap-1 text-xs text-muted-foreground">
              <TrendingUp className="h-3 w-3 text-profit" />
              Realized
            </div>
            <p className="font-mono text-sm font-semibold tabular-nums text-profit">
              {formatINR(realizedPnl)}
            </p>
          </div>
          <div className={cn(
            "rounded-md p-2",
            unrealizedPnl >= 0 ? "bg-profit/10" : "bg-loss/10",
          )}>
            <div className="flex items-center gap-1 text-xs text-muted-foreground">
              <TrendingDown className="h-3 w-3" />
              Unrealized
            </div>
            <p className={cn(
              "font-mono text-sm font-semibold tabular-nums",
              unrealizedPnl >= 0 ? "text-profit" : "text-loss",
            )}>
              {formatINR(unrealizedPnl)}
            </p>
          </div>
        </div>

        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>Open positions</span>
          <span className="font-mono font-medium text-foreground">{openPositions}</span>
        </div>
      </CardContent>
    </Card>
  );
}
