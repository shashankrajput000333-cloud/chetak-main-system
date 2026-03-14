import { useQuery } from "@tanstack/react-query";
import { Repeat, MessageSquare } from "lucide-react";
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
import { cn } from "@/lib/utils";
import { walkForwardApi, type WalkForwardResponse } from "@/api/endpoints/walkForward";

function SummaryCards({ result }: { result: WalkForwardResponse }) {
  const windows = result.windows;
  const inSampleSharpes = windows.map((w) => w.train_sharpe);
  const oosSharpes = windows.map((w) => w.test_sharpe);
  const avgInSample =
    inSampleSharpes.length > 0
      ? inSampleSharpes.reduce((a, b) => a + b, 0) / inSampleSharpes.length
      : 0;
  const avgOOS =
    oosSharpes.length > 0
      ? oosSharpes.reduce((a, b) => a + b, 0) / oosSharpes.length
      : 0;
  const overfitRatio = avgInSample > 0 ? avgOOS / avgInSample : 0;

  // Parameter stability: std dev of OOS Sharpe ratios (lower = more stable)
  const oosMean = avgOOS;
  const oosVariance =
    oosSharpes.length > 1
      ? oosSharpes.reduce((sum, s) => sum + (s - oosMean) ** 2, 0) /
        (oosSharpes.length - 1)
      : 0;
  const paramStability = Math.sqrt(oosVariance);

  const cards = [
    {
      label: "In-Sample Sharpe",
      value: avgInSample.toFixed(2),
      color: avgInSample >= 1 ? "text-profit" : avgInSample >= 0 ? "text-warn" : "text-loss",
    },
    {
      label: "Out-of-Sample Sharpe",
      value: avgOOS.toFixed(2),
      color: avgOOS >= 1 ? "text-profit" : avgOOS >= 0 ? "text-warn" : "text-loss",
    },
    {
      label: "Parameter Stability",
      value: paramStability.toFixed(3),
      color: paramStability < 0.3 ? "text-profit" : paramStability < 0.6 ? "text-warn" : "text-loss",
      subtitle: "OOS Sharpe Std Dev",
    },
    {
      label: "Overfitting Ratio",
      value: overfitRatio.toFixed(2),
      color: overfitRatio >= 0.8 ? "text-profit" : overfitRatio >= 0.5 ? "text-warn" : "text-loss",
      subtitle: "OOS / In-Sample",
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
            {c.subtitle && (
              <p className="mt-0.5 text-[10px] text-muted-foreground">{c.subtitle}</p>
            )}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function WindowsTable({ result }: { result: WalkForwardResponse }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Window Results</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Window</TableHead>
              <TableHead className="text-right">IS Sharpe</TableHead>
              <TableHead className="text-right">OOS Sharpe</TableHead>
              <TableHead className="text-right">Ratio</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {result.windows.map((w) => {
              const ratio = w.train_sharpe > 0 ? w.test_sharpe / w.train_sharpe : 0;
              return (
                <TableRow key={w.window_idx}>
                  <TableCell className="font-mono text-xs">{w.window_idx + 1}</TableCell>
                  <TableCell className="text-right font-mono-price text-xs tabular-nums">
                    {w.train_sharpe.toFixed(2)}
                  </TableCell>
                  <TableCell
                    className={cn(
                      "text-right font-mono-price text-xs tabular-nums",
                      w.test_sharpe >= 0 ? "text-profit" : "text-loss",
                    )}
                  >
                    {w.test_sharpe.toFixed(2)}
                  </TableCell>
                  <TableCell
                    className={cn(
                      "text-right font-mono-price text-xs tabular-nums",
                      ratio >= 0.8 ? "text-profit" : ratio >= 0.5 ? "text-warn" : "text-loss",
                    )}
                  >
                    {ratio.toFixed(2)}
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant={ratio >= 0.8 ? "default" : ratio >= 0.5 ? "secondary" : "destructive"}
                      className="text-[10px]"
                    >
                      {ratio >= 0.8 ? "Good" : ratio >= 0.5 ? "Fair" : "Overfit"}
                    </Badge>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function EmptyState() {
  return (
    <Card>
      <CardContent className="flex flex-col items-center justify-center py-12 text-muted-foreground">
        <MessageSquare className="mb-2 h-8 w-8 opacity-40" />
        <span className="text-sm">Use AI Chat to run walk-forward validation</span>
        <span className="mt-1 text-xs">
          Configure strategy, symbols, date range, and window parameters via the chat assistant.
        </span>
      </CardContent>
    </Card>
  );
}

export default function WalkForwardPage() {
  const { data: listData, isLoading: listLoading } = useQuery({
    queryKey: ["walk-forward-list"],
    queryFn: () => walkForwardApi.listResults(1),
    retry: 1,
  });

  const latestUid = listData?.[0]?.result_uid;

  const { data: result, isLoading: resultLoading } = useQuery({
    queryKey: ["walk-forward-result", latestUid],
    queryFn: () => walkForwardApi.getResult(latestUid!),
    enabled: !!latestUid,
    retry: 1,
  });

  const isLoading = listLoading || (!!latestUid && resultLoading);
  const hasResult = !!result && result.windows.length > 0;

  return (
    <div className="space-y-6" data-testid="walkforward-page">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <Repeat className="h-6 w-6" /> Walk-Forward Analysis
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
          <SummaryCards result={result} />
          <WindowsTable result={result} />
          {result.aggregated_sharpe !== undefined && (
            <Card>
              <CardContent className="flex items-center justify-between pt-4 pb-3">
                <span className="text-sm text-muted-foreground">
                  Aggregated OOS Sharpe
                </span>
                <span
                  className={cn(
                    "text-lg font-bold font-mono-price tabular-nums",
                    result.aggregated_sharpe >= 1
                      ? "text-profit"
                      : result.aggregated_sharpe >= 0
                        ? "text-warn"
                        : "text-loss",
                  )}
                >
                  {result.aggregated_sharpe.toFixed(2)}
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
