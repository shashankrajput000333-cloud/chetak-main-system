import { useQuery } from "@tanstack/react-query";
import { BarChart3 } from "lucide-react";
import { riskApi } from "@/api/endpoints/risk";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { formatINR } from "@/lib/formatters";

interface VaRTileProps {
  label: string;
  value: number;
}

function VaRTile({ label, value }: VaRTileProps) {
  return (
    <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-background)] p-3">
      <p className="text-xs text-[var(--color-text-muted)] mb-1">{label}</p>
      <p className="text-base font-semibold text-[var(--color-loss)]">
        {formatINR(Math.abs(value))}
      </p>
    </div>
  );
}

export function VaRDisplay() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["var"],
    queryFn: () => riskApi.getVaR().then((r) => r.data),
  });

  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <BarChart3 className="size-4" />
          Value at Risk
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {isLoading && <LoadingSkeleton rows={3} />}

        {isError && (
          <p className="text-sm text-[var(--color-text-muted)] text-center py-4">
            Failed to load VaR data
          </p>
        )}

        {data && (
          <>
            {/* 4-tile grid */}
            <div className="grid grid-cols-2 gap-2">
              <VaRTile label="VaR 95%" value={data.var_95} />
              <VaRTile label="VaR 99%" value={data.var_99} />
              <VaRTile label="CVaR 95%" value={data.cvar_95} />
              <VaRTile label="CVaR 99%" value={data.cvar_99} />
            </div>

            {/* Portfolio value and method */}
            <div className="flex items-center justify-between pt-1">
              <span className="text-xs text-[var(--color-text-secondary)]">
                Portfolio: {formatINR(data.portfolio_value)}
              </span>
              <Badge variant="secondary" className="text-[10px]">
                {data.method}
              </Badge>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
