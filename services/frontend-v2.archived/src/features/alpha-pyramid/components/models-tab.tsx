import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useModels } from "../hooks";
import { formatIST } from "@/lib/formatters";
import { cn } from "@/lib/utils";

const MODEL_TYPE_COLORS: Record<string, string> = {
  lightgbm: "bg-green-500/15 text-green-400 border-green-500/30",
  xgboost: "bg-blue-500/15 text-blue-400 border-blue-500/30",
  catboost: "bg-purple-500/15 text-purple-400 border-purple-500/30",
  linear: "bg-orange-500/15 text-orange-400 border-orange-500/30",
};

function getModelColor(type: string) {
  return MODEL_TYPE_COLORS[type] ?? "bg-[var(--color-primary)]/15 text-[var(--color-primary)] border-[var(--color-primary)]/30";
}

export function ModelsTab() {
  const { data, isLoading, isError } = useModels();

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (isError || !data) return <EmptyState title="Model data unavailable" description="Could not load model comparison data" />;

  return (
    <div className="pt-4 animate-fade-in">
      <Card className="border border-[var(--color-border)]">
        <CardContent className="p-0">
          <div className="overflow-auto max-h-[calc(100vh-280px)]">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-[var(--color-surface-1)] border-b-2 border-[var(--color-border)] shadow-[0_1px_0_var(--color-primary)/10]">
                <tr>
                  <th scope="col" className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-left">Symbol</th>
                  <th scope="col" className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-left">Model</th>
                  <th scope="col" className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-left">Version</th>
                  <th scope="col" className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-left w-48">CV Log Loss</th>
                  <th scope="col" className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-left">Created</th>
                </tr>
              </thead>
              <tbody>
                {data.map((model, idx) => (
                  <tr
                    key={`${model.symbol}-${model.version}`}
                    className={cn(
                      "border-b border-[var(--color-border)]/50 hover:bg-[var(--color-surface-2)] transition-colors duration-150",
                      idx % 2 === 0 && "bg-[var(--color-surface-1)]/50",
                    )}
                  >
                    <td className="px-3 py-2 font-mono text-[var(--color-text-primary)]">
                      {model.symbol}
                    </td>
                    <td className="px-3 py-2">
                      <Badge variant="outline" className={getModelColor(model.model_type)}>
                        {model.model_type}
                      </Badge>
                    </td>
                    <td className="px-3 py-2 font-mono text-xs text-[var(--color-text-secondary)]">
                      {model.version}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-2 rounded-full bg-[var(--color-surface-2)] overflow-hidden">
                          <div
                            className="h-full rounded-full transition-all"
                            style={{
                              width: `${Math.min(100, model.cv_log_loss * 100)}%`,
                              background: "linear-gradient(90deg, var(--color-primary), var(--color-primary-hover))",
                            }}
                          />
                        </div>
                        <span className="text-xs font-mono tabular-nums text-[var(--color-text-secondary)] w-12 text-right">
                          {model.cv_log_loss.toFixed(3)}
                        </span>
                      </div>
                    </td>
                    <td className="px-3 py-2 text-xs text-[var(--color-text-secondary)]">
                      {formatIST(model.created_at, { dateStyle: "medium", timeStyle: "short" })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
