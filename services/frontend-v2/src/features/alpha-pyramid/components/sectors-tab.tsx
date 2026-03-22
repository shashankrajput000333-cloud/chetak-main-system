import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useSectors } from "../hooks";
import { cn } from "@/lib/utils";

function alphaToColor(alpha: number): string {
  if (alpha >= 0.7) return "bg-green-500/20 border-green-500/40";
  if (alpha >= 0.5) return "bg-emerald-500/15 border-emerald-500/30";
  if (alpha >= 0.3) return "bg-yellow-500/15 border-yellow-500/30";
  return "bg-red-500/10 border-red-500/20";
}

function alphaToTextColor(alpha: number): string {
  if (alpha >= 0.7) return "text-green-400";
  if (alpha >= 0.5) return "text-emerald-400";
  if (alpha >= 0.3) return "text-yellow-400";
  return "text-red-400";
}

export function SectorsTab() {
  const { data, isLoading, isError } = useSectors();

  if (isLoading) return <LoadingSkeleton rows={4} />;
  if (isError || !data) return <EmptyState title="Sector data unavailable" description="Could not load sector heatmap" />;

  return (
    <div className="space-y-4 pt-4">
      <p className="text-sm text-[var(--color-text-secondary)]">
        Sector Alpha Heatmap — {data.date}
      </p>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
        {data.sectors.map((sector) => (
          <Card
            key={sector.sector}
            className={cn(
              "border transition-colors",
              alphaToColor(sector.avg_alpha),
            )}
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
                <Badge variant="outline" className="text-[10px] bg-[var(--color-surface-2)]">
                  {sector.top_stock}
                </Badge>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
