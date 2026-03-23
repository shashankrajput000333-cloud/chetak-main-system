import { useQuery } from "@tanstack/react-query";
import { Folder, MessageSquare } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { formatINR, formatPercent } from "@/lib/formatters";
import api from "@/api/client";

interface StrategyContribution {
  strategy_id: string;
  weight_pct: number;
  return_pct: number;
  pnl: number;
}

interface PortfolioBacktestResult {
  combined_return: number;
  combined_sharpe: number;
  combined_max_drawdown: number;
  strategies: StrategyContribution[];
  correlation_matrix?: Record<string, Record<string, number>>;
}

export default function PortfolioBacktestPage() {
  const { data, isLoading } = useQuery<PortfolioBacktestResult>({
    queryKey: ["backtest", "portfolio", "results"],
    queryFn: async () => {
      const res = await api.get("/backtest/portfolio/results");
      return res.data;
    },
    retry: false,
  });

  return (
    <div className="space-y-6" data-testid="portfolio-backtest-page">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <Folder className="h-6 w-6" /> Portfolio Backtest
      </h1>
      <p className="text-muted-foreground">
        Multi-strategy portfolio simulation
      </p>

      {isLoading && (
        <div className="grid gap-4 md:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
      )}

      {!isLoading && !data && (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 text-muted-foreground">
            <MessageSquare className="mb-3 h-10 w-10 opacity-40" />
            <p className="text-sm font-medium">
              Use AI Chat to run portfolio backtest
            </p>
            <p className="mt-1 text-xs">
              No portfolio backtest results available yet.
            </p>
          </CardContent>
        </Card>
      )}

      {data && (
        <>
          {/* Summary KPIs */}
          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardContent className="py-4">
                <div className="text-sm text-muted-foreground">
                  Combined Return
                </div>
                <p
                  className={cn(
                    "mt-1 text-2xl font-semibold font-mono-price",
                    data.combined_return >= 0 ? "text-profit" : "text-loss",
                  )}
                >
                  {formatPercent(data.combined_return)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-4">
                <div className="text-sm text-muted-foreground">
                  Combined Sharpe
                </div>
                <p className="mt-1 text-2xl font-semibold font-mono-price">
                  {data.combined_sharpe.toFixed(2)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-4">
                <div className="text-sm text-muted-foreground">
                  Max Drawdown
                </div>
                <p className="mt-1 text-2xl font-semibold font-mono-price text-loss">
                  {formatPercent(data.combined_max_drawdown)}
                </p>
              </CardContent>
            </Card>
          </div>

          {/* Combined equity placeholder */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-medium">
                Combined Equity Curve
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="flex h-48 items-center justify-center rounded-lg bg-muted/50 text-sm text-muted-foreground">
                Combined equity visualization
              </div>
            </CardContent>
          </Card>

          {/* Per-strategy contribution table */}
          {data.strategies.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-medium">
                  Per-Strategy Contribution
                </CardTitle>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Strategy</TableHead>
                      <TableHead className="text-right">Weight</TableHead>
                      <TableHead className="text-right">Return</TableHead>
                      <TableHead className="text-right">P&L</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.strategies.map((s) => (
                      <TableRow key={s.strategy_id}>
                        <TableCell className="font-medium">
                          {s.strategy_id}
                        </TableCell>
                        <TableCell className="text-right font-mono-price">
                          {s.weight_pct.toFixed(1)}%
                        </TableCell>
                        <TableCell
                          className={cn(
                            "text-right font-mono-price",
                            s.return_pct >= 0 ? "text-profit" : "text-loss",
                          )}
                        >
                          {s.return_pct >= 0 ? "+" : ""}
                          {s.return_pct.toFixed(2)}%
                        </TableCell>
                        <TableCell
                          className={cn(
                            "text-right font-mono-price",
                            s.pnl >= 0 ? "text-profit" : "text-loss",
                          )}
                        >
                          {formatINR(s.pnl)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          )}

          {/* Correlation matrix placeholder */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-medium">
                Correlation Matrix
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="flex h-48 items-center justify-center rounded-lg bg-muted/50 text-sm text-muted-foreground">
                Strategy correlation matrix visualization
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
