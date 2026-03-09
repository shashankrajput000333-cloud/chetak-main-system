import { useQuery } from "@tanstack/react-query";
import { BarChart3, Calendar, TrendingUp } from "lucide-react";
import { analyticsApi } from "@/api/endpoints/analytics";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { AttributionChart } from "./components/attribution-chart";
import { MonthlyHeatmap } from "./components/monthly-heatmap";
import { StrategyPerformanceTable } from "./components/strategy-performance-table";

export default function AnalyticsPage() {
  const { data: attribution, isLoading: attrLoading } = useQuery({
    queryKey: ["attribution"],
    queryFn: () => analyticsApi.getAttribution().then((r) => r.data),
  });

  const { data: monthly, isLoading: monthlyLoading } = useQuery({
    queryKey: ["monthly-pnl"],
    queryFn: () => analyticsApi.getMonthlyPnL().then((r) => r.data),
  });

  const { data: byStrategy, isLoading: stratLoading } = useQuery({
    queryKey: ["by-strategy"],
    queryFn: () => analyticsApi.getByStrategy().then((r) => r.data),
  });

  const allEmpty =
    !attrLoading &&
    !monthlyLoading &&
    !stratLoading &&
    !attribution &&
    !monthly &&
    !byStrategy;

  if (allEmpty) {
    return (
      <div className="p-4">
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)] mb-4">Analytics</h1>
        <EmptyState
          icon={<BarChart3 className="h-10 w-10" />}
          title="No analytics data"
          description="Analytics will appear after strategies generate trades"
        />
      </div>
    );
  }

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">Analytics</h1>

      {/* Section 1: Attribution (full width) */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-[var(--color-primary)]" />
            P&L Attribution
          </CardTitle>
        </CardHeader>
        <CardContent>
          {attrLoading ? (
            <LoadingSkeleton rows={4} />
          ) : attribution ? (
            <AttributionChart data={attribution} />
          ) : (
            <EmptyState title="No attribution data" />
          )}
        </CardContent>
      </Card>

      {/* Section 2: Monthly Heatmap + Strategy Performance Table */}
      <div className="grid lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <Calendar className="h-4 w-4 text-[var(--color-primary)]" />
              Monthly P&L
            </CardTitle>
          </CardHeader>
          <CardContent>
            {monthlyLoading ? (
              <LoadingSkeleton rows={4} />
            ) : monthly ? (
              <MonthlyHeatmap data={monthly} />
            ) : (
              <EmptyState title="No monthly data" />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-[var(--color-primary)]" />
              Strategy Performance
            </CardTitle>
          </CardHeader>
          <CardContent>
            {stratLoading ? (
              <LoadingSkeleton rows={4} />
            ) : byStrategy ? (
              <StrategyPerformanceTable data={byStrategy} />
            ) : (
              <EmptyState title="No strategy data" />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
