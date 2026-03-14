import { useQuery } from "@tanstack/react-query";
import {
  FlaskConical,
  MessageSquare,
  TrendingUp,
  Award,
  Target,
  Activity,
  ArrowDown,
  BarChart3,
} from "lucide-react";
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
import { formatPercent } from "@/lib/formatters";
import api from "@/api/client";

interface BacktestMetrics {
  total_return: number;
  sharpe_ratio: number;
  max_drawdown: number;
  win_rate: number;
  total_trades: number;
  profit_factor: number;
  monthly_returns?: Array<{
    year: number;
    month: number;
    return_pct: number;
  }>;
}

function KpiCard({
  icon: Icon,
  label,
  value,
  colorClass,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  colorClass?: string;
}) {
  return (
    <Card>
      <CardContent className="py-4">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Icon className="h-4 w-4" /> {label}
        </div>
        <p
          className={cn(
            "mt-1 text-2xl font-semibold font-mono-price",
            colorClass,
          )}
        >
          {value}
        </p>
      </CardContent>
    </Card>
  );
}

export default function BacktestResultsPage() {
  const { data, isLoading } = useQuery<BacktestMetrics>({
    queryKey: ["backtest", "results"],
    queryFn: async () => {
      const res = await api.get("/backtest/results");
      return res.data;
    },
    retry: false,
  });

  return (
    <div className="space-y-6" data-testid="backtest-results-page">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <FlaskConical className="h-6 w-6" /> Backtest Results
      </h1>
      <p className="text-muted-foreground">
        Quantitative strategy backtesting tearsheet
      </p>

      {isLoading && (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
      )}

      {!isLoading && !data && (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 text-muted-foreground">
            <MessageSquare className="mb-3 h-10 w-10 opacity-40" />
            <p className="text-sm font-medium">
              Use AI Chat to run backtests
            </p>
            <p className="mt-1 text-xs">
              No backtest results available yet.
            </p>
          </CardContent>
        </Card>
      )}

      {data && (
        <>
          {/* Quant tearsheet KPIs */}
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
            <KpiCard
              icon={TrendingUp}
              label="Total Return"
              value={formatPercent(data.total_return)}
              colorClass={data.total_return >= 0 ? "text-profit" : "text-loss"}
            />
            <KpiCard
              icon={Award}
              label="Sharpe Ratio"
              value={data.sharpe_ratio.toFixed(2)}
            />
            <KpiCard
              icon={ArrowDown}
              label="Max Drawdown"
              value={formatPercent(data.max_drawdown)}
              colorClass="text-loss"
            />
            <KpiCard
              icon={Target}
              label="Win Rate"
              value={formatPercent(data.win_rate * 100)}
              colorClass="text-primary"
            />
            <KpiCard
              icon={Activity}
              label="Total Trades"
              value={String(data.total_trades)}
            />
            <KpiCard
              icon={BarChart3}
              label="Profit Factor"
              value={data.profit_factor.toFixed(2)}
              colorClass={
                data.profit_factor >= 1 ? "text-profit" : "text-loss"
              }
            />
          </div>

          {/* Equity curve placeholder */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-medium">
                Equity Curve
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="flex h-48 items-center justify-center rounded-lg bg-muted/50 text-sm text-muted-foreground">
                Equity curve visualization
              </div>
            </CardContent>
          </Card>

          {/* Monthly returns table */}
          {data.monthly_returns && data.monthly_returns.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-medium">
                  Monthly Returns
                </CardTitle>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Year</TableHead>
                      <TableHead>Month</TableHead>
                      <TableHead className="text-right">Return</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.monthly_returns.map((m) => (
                      <TableRow key={`${m.year}-${m.month}`}>
                        <TableCell>{m.year}</TableCell>
                        <TableCell>
                          {String(m.month).padStart(2, "0")}
                        </TableCell>
                        <TableCell
                          className={cn(
                            "text-right font-mono-price",
                            m.return_pct >= 0 ? "text-profit" : "text-loss",
                          )}
                        >
                          {m.return_pct >= 0 ? "+" : ""}
                          {m.return_pct.toFixed(2)}%
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
