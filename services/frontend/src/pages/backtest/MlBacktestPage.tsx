import { useQuery } from "@tanstack/react-query";
import { Brain, MessageSquare, Target, BarChart3 } from "lucide-react";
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
import { formatPercent } from "@/lib/formatters";
import api from "@/api/client";

interface FeatureImportance {
  feature: string;
  importance: number;
}

interface MlBacktestResult {
  accuracy: number;
  precision: number;
  recall: number;
  f1_score: number;
  prediction_distribution?: {
    buy: number;
    sell: number;
    hold: number;
  };
  feature_importance?: FeatureImportance[];
}

export default function MlBacktestPage() {
  const { data, isLoading } = useQuery<MlBacktestResult>({
    queryKey: ["backtest", "ml", "results"],
    queryFn: async () => {
      const res = await api.get("/backtest/ml/results");
      return res.data;
    },
    retry: false,
  });

  return (
    <div className="space-y-6" data-testid="ml-backtest-page">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <Brain className="h-6 w-6" /> ML Backtest
      </h1>
      <p className="text-muted-foreground">
        Machine learning model backtesting with walk-forward
      </p>

      {isLoading && (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
      )}

      {!isLoading && !data && (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 text-muted-foreground">
            <MessageSquare className="mb-3 h-10 w-10 opacity-40" />
            <p className="text-sm font-medium">
              Use AI Chat to run ML backtest
            </p>
            <p className="mt-1 text-xs">
              No ML backtest results available yet.
            </p>
          </CardContent>
        </Card>
      )}

      {data && (
        <>
          {/* Model accuracy KPIs */}
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Card>
              <CardContent className="py-4">
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Target className="h-4 w-4" /> Accuracy
                </div>
                <p className="mt-1 text-2xl font-semibold font-mono-price text-primary">
                  {formatPercent(data.accuracy * 100)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-4">
                <div className="text-sm text-muted-foreground">Precision</div>
                <p className="mt-1 text-2xl font-semibold font-mono-price">
                  {formatPercent(data.precision * 100)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-4">
                <div className="text-sm text-muted-foreground">Recall</div>
                <p className="mt-1 text-2xl font-semibold font-mono-price">
                  {formatPercent(data.recall * 100)}
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-4">
                <div className="text-sm text-muted-foreground">F1 Score</div>
                <p className="mt-1 text-2xl font-semibold font-mono-price">
                  {data.f1_score.toFixed(3)}
                </p>
              </CardContent>
            </Card>
          </div>

          {/* Prediction distribution */}
          {data.prediction_distribution && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-sm font-medium">
                  <BarChart3 className="h-4 w-4" /> Prediction Distribution
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="flex items-end gap-6">
                  {(
                    [
                      {
                        label: "Buy",
                        value: data.prediction_distribution.buy,
                        color: "bg-profit",
                      },
                      {
                        label: "Sell",
                        value: data.prediction_distribution.sell,
                        color: "bg-loss",
                      },
                      {
                        label: "Hold",
                        value: data.prediction_distribution.hold,
                        color: "bg-muted-foreground",
                      },
                    ] as const
                  ).map((bucket) => {
                    const total =
                      data.prediction_distribution!.buy +
                      data.prediction_distribution!.sell +
                      data.prediction_distribution!.hold;
                    const pct = total > 0 ? (bucket.value / total) * 100 : 0;
                    return (
                      <div
                        key={bucket.label}
                        className="flex flex-col items-center gap-1"
                      >
                        <span className="font-mono-price text-xs">
                          {bucket.value}
                        </span>
                        <div
                          className={cn("w-16 rounded-t", bucket.color)}
                          style={{ height: `${Math.max(pct * 1.5, 4)}px` }}
                        />
                        <Badge variant="outline" className="text-[10px]">
                          {bucket.label}
                        </Badge>
                      </div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Feature importance table */}
          {data.feature_importance && data.feature_importance.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-sm font-medium">
                  Feature Importance
                </CardTitle>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Feature</TableHead>
                      <TableHead className="text-right">
                        Importance
                      </TableHead>
                      <TableHead className="w-40">Bar</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.feature_importance.slice(0, 15).map((f) => {
                      const maxImp = Math.max(
                        ...data.feature_importance!.map((x) => x.importance),
                        0.01,
                      );
                      const barPct = (f.importance / maxImp) * 100;
                      return (
                        <TableRow key={f.feature}>
                          <TableCell className="font-medium">
                            {f.feature}
                          </TableCell>
                          <TableCell className="text-right font-mono-price">
                            {f.importance.toFixed(4)}
                          </TableCell>
                          <TableCell>
                            <div className="h-2.5 w-full rounded-sm bg-muted">
                              <div
                                className="h-2.5 rounded-sm bg-primary/60"
                                style={{
                                  width: `${Math.max(barPct, 2)}%`,
                                }}
                              />
                            </div>
                          </TableCell>
                        </TableRow>
                      );
                    })}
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
