import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, MessageSquare } from "lucide-react";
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

interface ScenarioResult {
  name: string;
  impact: number;
  impact_pct: number;
  stressed_value: number;
}

interface StressTestResult {
  portfolio_value: number;
  results: ScenarioResult[];
}

export default function StressTestPage() {
  const { data, isLoading } = useQuery<StressTestResult>({
    queryKey: ["risk", "stress-test", "results"],
    queryFn: async () => {
      const res = await api.get("/risk/stress-test");
      return res.data;
    },
    retry: false,
  });

  const results = data?.results ?? [];
  const maxImpact = results.length > 0
    ? Math.max(...results.map((r) => Math.abs(r.impact)), 1)
    : 1;

  return (
    <div className="space-y-6" data-testid="stress-test-page">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <AlertTriangle className="h-6 w-6" /> Stress Test
      </h1>
      <p className="text-muted-foreground">
        Historical scenario stress testing
      </p>

      {isLoading && (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-12 rounded-xl" />
          ))}
        </div>
      )}

      {!isLoading && results.length === 0 && (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 text-muted-foreground">
            <MessageSquare className="mb-3 h-10 w-10 opacity-40" />
            <p className="text-sm font-medium">
              Use AI Chat to run stress tests
            </p>
            <p className="mt-1 text-xs">
              No stress test results available yet.
            </p>
          </CardContent>
        </Card>
      )}

      {results.length > 0 && (
        <>
          {/* Portfolio value */}
          {data?.portfolio_value != null && (
            <Card>
              <CardContent className="py-4">
                <div className="text-sm text-muted-foreground">
                  Portfolio Value
                </div>
                <p className="mt-1 text-2xl font-semibold font-mono-price text-primary">
                  {formatINR(data.portfolio_value)}
                </p>
              </CardContent>
            </Card>
          )}

          {/* Scenario results table */}
          <Card>
            <CardHeader>
              <CardTitle className="text-sm font-medium">
                Scenario Results
              </CardTitle>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Scenario</TableHead>
                    <TableHead className="text-right">Impact</TableHead>
                    <TableHead className="text-right">Impact %</TableHead>
                    <TableHead className="text-right">
                      Stressed Value
                    </TableHead>
                    <TableHead className="w-32">Bar</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {results.map((r) => {
                    const barPct =
                      maxImpact > 0
                        ? (Math.abs(r.impact) / maxImpact) * 100
                        : 0;
                    return (
                      <TableRow key={r.name}>
                        <TableCell className="font-medium">
                          {r.name}
                        </TableCell>
                        <TableCell
                          className={cn(
                            "text-right font-mono-price",
                            r.impact < 0 ? "text-loss" : "text-profit",
                          )}
                        >
                          {formatINR(r.impact)}
                        </TableCell>
                        <TableCell
                          className={cn(
                            "text-right font-mono-price",
                            r.impact_pct < 0 ? "text-loss" : "text-profit",
                          )}
                        >
                          {formatPercent(r.impact_pct)}
                        </TableCell>
                        <TableCell className="text-right font-mono-price">
                          {formatINR(r.stressed_value)}
                        </TableCell>
                        <TableCell>
                          <div className="h-3 w-full rounded-sm bg-muted">
                            <div
                              className={cn(
                                "h-3 rounded-sm",
                                r.impact < 0 ? "bg-loss/60" : "bg-profit/60",
                              )}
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
        </>
      )}
    </div>
  );
}
