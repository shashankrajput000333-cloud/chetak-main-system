import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Brain, Crown } from "lucide-react";
import { mlApi } from "@/api/endpoints/ml";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatPercent, formatISTDate } from "@/lib/formatters";
import type { ModelInfo } from "@/types/ml";

function ModelRow({ model }: { model: ModelInfo }) {
  return (
    <tr className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)]">
      <td className="py-2 px-3 text-[var(--color-text-primary)] font-mono text-xs">
        <div className="flex items-center gap-1.5">
          {model.is_champion && (
            <Crown size={14} className="text-[var(--color-warn)]" />
          )}
          {model.strategy_id}
        </div>
      </td>
      <td className="py-2 px-3 text-[var(--color-text-secondary)] text-xs">
        {model.model_type}
      </td>
      <td className="py-2 px-3 text-center text-[var(--color-text-secondary)] font-mono text-xs">
        v{model.version}
      </td>
      <td className="py-2 px-3 text-right font-mono text-xs">
        <span
          style={{
            color:
              model.accuracy >= 0.6
                ? "var(--color-profit)"
                : model.accuracy >= 0.5
                  ? "var(--color-warn)"
                  : "var(--color-loss)",
          }}
        >
          {formatPercent(model.accuracy * 100)}
        </span>
      </td>
      <td className="py-2 px-3 text-right font-mono text-xs">
        <span
          style={{
            color:
              model.sharpe >= 1.5
                ? "var(--color-profit)"
                : model.sharpe >= 0.5
                  ? "var(--color-warn)"
                  : "var(--color-loss)",
          }}
        >
          {model.sharpe.toFixed(2)}
        </span>
      </td>
      <td className="py-2 px-3 text-right text-[var(--color-text-secondary)] text-xs">
        {formatISTDate(model.created_at)}
      </td>
      <td className="py-2 px-3 text-center">
        {model.is_champion && (
          <Badge className="bg-[var(--color-warn)]/15 text-[var(--color-warn)] border-[var(--color-warn)]/30 text-[10px]">
            Champion
          </Badge>
        )}
      </td>
    </tr>
  );
}

export function ModelsTab() {
  const { data: models, isLoading } = useQuery({
    queryKey: ["ml-models"],
    queryFn: () => mlApi.getModels().then((r) => r.data),
    refetchInterval: 30_000,
  });

  const grouped = useMemo(() => {
    if (!models) return new Map<string, ModelInfo[]>();
    const map = new Map<string, ModelInfo[]>();
    for (const m of models) {
      const existing = map.get(m.strategy_id) ?? [];
      existing.push(m);
      map.set(m.strategy_id, existing);
    }
    // Sort: champion first within each group
    for (const [key, arr] of map) {
      arr.sort((a, b) => {
        if (a.is_champion !== b.is_champion) return a.is_champion ? -1 : 1;
        return b.version - a.version;
      });
      map.set(key, arr);
    }
    return map;
  }, [models]);

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (!models || models.length === 0)
    return (
      <EmptyState
        icon={<Brain size={32} />}
        title="No models registered"
        description="Models will appear here after the training pipeline completes"
      />
    );

  const totalModels = models.length;
  const champions = models.filter((m) => m.is_champion).length;

  return (
    <div className="space-y-4 pt-4">
      {/* Summary */}
      <div className="flex items-center gap-4 text-xs text-[var(--color-text-secondary)]">
        <span>
          Total models:{" "}
          <strong className="text-[var(--color-text-primary)]">
            {totalModels}
          </strong>
        </span>
        <span>
          Champions:{" "}
          <strong className="text-[var(--color-warn)]">{champions}</strong>
        </span>
        <span>
          Strategies:{" "}
          <strong className="text-[var(--color-text-primary)]">
            {grouped.size}
          </strong>
        </span>
      </div>

      {/* Table grouped by strategy */}
      {Array.from(grouped.entries()).map(([strategyId, strategyModels]) => (
        <Card key={strategyId}>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <Brain size={16} className="text-[var(--color-primary)]" />
              {strategyId}
              <Badge variant="secondary" className="text-[10px] ml-auto">
                {strategyModels.length} model
                {strategyModels.length !== 1 ? "s" : ""}
              </Badge>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[var(--color-surface-3)]">
                    <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">
                      Strategy
                    </th>
                    <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">
                      Type
                    </th>
                    <th className="text-center py-2 px-3 text-[var(--color-text-muted)] font-medium">
                      Version
                    </th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">
                      Accuracy
                    </th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">
                      Sharpe
                    </th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">
                      Created
                    </th>
                    <th className="text-center py-2 px-3 text-[var(--color-text-muted)] font-medium">
                      Status
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {strategyModels.map((m) => (
                    <ModelRow key={m.model_id} model={m} />
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
