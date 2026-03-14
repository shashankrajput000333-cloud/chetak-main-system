import { useQuery } from "@tanstack/react-query";
import { Dice1 as Dice, MessageSquare } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatINR } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import { monteCarloApi, type MonteCarloResponse } from "@/api/endpoints/monteCarlo";

function KpiCards({ result }: { result: MonteCarloResponse }) {
  const cards = [
    {
      label: "Probability of Ruin",
      value: `${(result.probability_of_ruin * 100).toFixed(1)}%`,
      color:
        result.probability_of_ruin <= 0.05
          ? "text-profit"
          : result.probability_of_ruin <= 0.2
            ? "text-warn"
            : "text-loss",
    },
    {
      label: "Median Terminal Equity",
      value: formatINR(result.median_final_capital),
      color: result.median_final_capital > 0 ? "text-profit" : "text-loss",
    },
    {
      label: "Worst Case (5th pctl)",
      value: formatINR(result.percentile_5),
      color: result.percentile_5 > 0 ? "text-warn" : "text-loss",
    },
    {
      label: "Best Case (95th pctl)",
      value: formatINR(result.percentile_95),
      color: "text-profit",
    },
  ];

  return (
    <div className="grid gap-4 md:grid-cols-4">
      {cards.map((c) => (
        <Card key={c.label}>
          <CardContent className="pt-4 pb-3">
            <p className="text-xs text-muted-foreground">{c.label}</p>
            <p className={cn("mt-1 text-2xl font-bold font-mono-price tabular-nums", c.color)}>
              {c.value}
            </p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function PercentileTable({ result }: { result: MonteCarloResponse }) {
  const rows = [
    { pctl: "5th", value: result.percentile_5 },
    { pctl: "25th", value: result.percentile_25 },
    { pctl: "50th (Median)", value: result.median_final_capital },
    { pctl: "75th", value: result.percentile_75 },
    { pctl: "95th", value: result.percentile_95 },
  ];

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Terminal Equity Percentiles</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Percentile</TableHead>
              <TableHead className="text-right">Terminal Equity</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.pctl}>
                <TableCell className="font-mono text-xs">{r.pctl}</TableCell>
                <TableCell
                  className={cn(
                    "text-right font-mono-price text-sm tabular-nums",
                    r.value > 0 ? "text-profit" : "text-loss",
                  )}
                >
                  {formatINR(r.value)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function DrawdownCard({ result }: { result: MonteCarloResponse }) {
  if (!result.median_max_dd && !result.p95_max_dd) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Max Drawdown Distribution</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <p className="text-xs text-muted-foreground">Median Max DD</p>
            <p className="mt-1 text-lg font-bold font-mono-price tabular-nums text-warn">
              {(result.median_max_dd * 100).toFixed(1)}%
            </p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">95th Pctl Max DD</p>
            <p className="mt-1 text-lg font-bold font-mono-price tabular-nums text-loss">
              {(result.p95_max_dd * 100).toFixed(1)}%
            </p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function EmptyState() {
  return (
    <Card>
      <CardContent className="flex flex-col items-center justify-center py-12 text-muted-foreground">
        <MessageSquare className="mb-2 h-8 w-8 opacity-40" />
        <span className="text-sm">Use AI Chat to run Monte Carlo simulations</span>
        <span className="mt-1 text-xs">
          Specify trade P&Ls, number of simulations, initial capital, and ruin threshold via the chat assistant.
        </span>
      </CardContent>
    </Card>
  );
}

export default function MonteCarloPage() {
  const { data: result, isLoading } = useQuery({
    queryKey: ["monte-carlo-results"],
    queryFn: () => monteCarloApi.getLatestResult(),
    retry: 1,
  });

  const hasResult = !!result;

  return (
    <div className="space-y-6" data-testid="montecarlo-page">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <Dice className="h-6 w-6" /> Monte Carlo Simulation
        </h1>
        {result && (
          <Badge variant="outline" className="font-mono text-xs">
            {result.status}
          </Badge>
        )}
      </div>

      {isLoading ? (
        <div className="grid gap-4 md:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      ) : hasResult ? (
        <>
          <KpiCards result={result} />
          <div className="grid gap-6 lg:grid-cols-2">
            <PercentileTable result={result} />
            <DrawdownCard result={result} />
          </div>
          {result.mean_final_capital > 0 && (
            <Card>
              <CardContent className="flex items-center justify-between pt-4 pb-3">
                <span className="text-sm text-muted-foreground">
                  Mean Terminal Equity
                </span>
                <span className="text-lg font-bold font-mono-price tabular-nums text-profit">
                  {formatINR(result.mean_final_capital)}
                </span>
              </CardContent>
            </Card>
          )}
        </>
      ) : (
        <EmptyState />
      )}
    </div>
  );
}
