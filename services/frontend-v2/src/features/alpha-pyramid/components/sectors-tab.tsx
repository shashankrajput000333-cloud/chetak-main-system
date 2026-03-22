import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useSectors } from "../hooks";
import { cn } from "@/lib/utils";

function alphaToColor(alpha: number): string {
  if (alpha >= 0.7) return "bg-[var(--color-profit)]/20 border-[var(--color-profit)]/40";
  if (alpha >= 0.5) return "bg-[var(--color-profit)]/10 border-[var(--color-profit)]/25";
  if (alpha >= 0.3) return "bg-[var(--color-warn)]/15 border-[var(--color-warn)]/30";
  return "bg-[var(--color-loss)]/10 border-[var(--color-loss)]/20";
}

function alphaToTextColor(alpha: number): string {
  if (alpha >= 0.7) return "text-[var(--color-profit)]";
  if (alpha >= 0.5) return "text-[var(--color-profit)]";
  if (alpha >= 0.3) return "text-[var(--color-warn)]";
  return "text-[var(--color-loss)]";
}

/** Map stock_count to CSS grid span for proportional sizing. */
function stockCountToSpan(count: number, maxCount: number): number {
  if (maxCount <= 0) return 1;
  const ratio = count / maxCount;
  if (ratio > 0.6) return 2;
  return 1;
}

export function SectorsTab() {
  const { data, isLoading, isError } = useSectors();

  if (isLoading) return <LoadingSkeleton rows={4} />;
  if (isError || !data) return <EmptyState title="Sector data unavailable" description="Could not load sector heatmap" />;

  const maxStockCount = Math.max(...data.sectors.map((s) => s.stock_count), 1);

  return (
    <div className="space-y-4 pt-4 animate-fade-in">
      <p className="text-sm text-[var(--color-text-secondary)]">
        Sector Alpha Heatmap — {data.date}
      </p>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
        {data.sectors.map((sector, idx) => {
          const span = stockCountToSpan(sector.stock_count, maxStockCount);
          return (
            <Card
              key={sector.sector}
              className={cn(
                "border transition-all duration-200 hover:shadow-lg hover:-translate-y-0.5 animate-fade-in",
                alphaToColor(sector.avg_alpha),
                span === 2 && "md:col-span-2 lg:col-span-2",
              )}
              style={{ animationDelay: `${idx * 40}ms` }}
            >
              <CardContent className="p-4 space-y-2">
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                  {sector.sector}
                </h3>
                <p className={cn("text-2xl font-semibold font-mono tabular-nums", alphaToTextColor(sector.avg_alpha))}>
                  {sector.avg_alpha.toFixed(2)}
                </p>
                <div className="flex items-center justify-between text-xs text-[var(--color-text-secondary)]">
                  <span>{sector.stock_count} stocks</span>
                  <Badge variant="outline" className="text-[10px] bg-[var(--color-surface-2)] border-[var(--color-border)]">
                    {sector.top_stock}
                  </Badge>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
