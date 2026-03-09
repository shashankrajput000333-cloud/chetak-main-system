import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { GitCompareArrows } from "lucide-react";
import { riskApi } from "@/api/endpoints/risk";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";

function correlationColor(value: number): string {
  const abs = Math.abs(value);
  if (abs > 0.7) return "var(--color-loss)";
  if (abs > 0.3) return "var(--color-warn)";
  return "var(--color-profit)";
}

export function CorrelationTable() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["correlations"],
    queryFn: () => riskApi.getCorrelations().then((r) => r.data),
  });

  const sortedPairs = useMemo(() => {
    if (!data?.pairs) return [];
    return [...data.pairs].sort(
      (a, b) => Math.abs(b.correlation) - Math.abs(a.correlation),
    );
  }, [data?.pairs]);

  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <GitCompareArrows className="size-4" />
          Correlations
          {data && data.high_correlation_count > 0 && (
            <Badge
              variant="secondary"
              className="text-[10px] bg-[var(--color-loss)]/20 text-[var(--color-loss)]"
            >
              {data.high_correlation_count} high
            </Badge>
          )}
        </CardTitle>
      </CardHeader>
      <CardContent>
        {isLoading && <LoadingSkeleton rows={4} />}

        {isError && (
          <p className="text-sm text-[var(--color-text-muted)] text-center py-4">
            Failed to load correlation data
          </p>
        )}

        {data && sortedPairs.length === 0 && (
          <EmptyState
            title="No correlation data"
            description="Pairs will appear when multiple positions are open"
          />
        )}

        {data && sortedPairs.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--color-border)]">
                  <th className="text-left py-1.5 text-[var(--color-text-muted)] font-medium">Symbol A</th>
                  <th className="text-left py-1.5 text-[var(--color-text-muted)] font-medium">Symbol B</th>
                  <th className="text-right py-1.5 text-[var(--color-text-muted)] font-medium">Correlation</th>
                </tr>
              </thead>
              <tbody>
                {sortedPairs.map((pair, i) => (
                  <tr key={i} className="border-b border-[var(--color-border)]/50">
                    <td className="py-1.5 text-[var(--color-text-primary)]">
                      {pair.symbol_a}
                    </td>
                    <td className="py-1.5 text-[var(--color-text-primary)]">
                      {pair.symbol_b}
                    </td>
                    <td className="py-1.5 text-right font-mono">
                      <span style={{ color: correlationColor(pair.correlation) }}>
                        {pair.correlation.toFixed(3)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
