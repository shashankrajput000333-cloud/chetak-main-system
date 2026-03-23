import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useMLStatus } from "@/hooks/queries/useMLPipeline";
import { useAutonomousModels } from "@/hooks/queries/useSystem";
import { cn } from "@/lib/utils";
import { formatPercent, formatTimeAgo } from "@/lib/formatters";

type LifecycleRole = "champion" | "challenger" | "archived" | "training";

interface ModelCard {
  name: string;
  role: LifecycleRole;
  accuracy: number;
  predictions: number;
  last_promoted?: string | number;
  version?: string;
}

const ROLE_STYLES: Record<
  LifecycleRole,
  { color: string; bg: string; icon: string; label: string }
> = {
  champion: {
    color: "#00c853",
    bg: "rgba(0, 200, 83, 0.12)",
    icon: "\u2655", // crown/queen chess
    label: "Champion",
  },
  challenger: {
    color: "#f59e0b",
    bg: "rgba(245, 158, 11, 0.12)",
    icon: "\u2694", // crossed swords
    label: "Challenger",
  },
  archived: {
    color: "#6b7280",
    bg: "rgba(107, 114, 128, 0.12)",
    icon: "\u2610", // ballot box
    label: "Archived",
  },
  training: {
    color: "#3b82f6",
    bg: "rgba(59, 130, 246, 0.12)",
    icon: "\u21BB", // clockwise arrow
    label: "Training",
  },
};

/**
 * ModelLifecycle — Card grid showing each model's lifecycle state.
 *
 * Shows: model name, role badge (champion/challenger/archived/training),
 * accuracy %, predictions count, last promoted date.
 * Data from useMLStatus() + useAutonomousModels().
 */
export function ModelLifecycle() {
  const { data: statusData, isLoading: statusLoading } = useMLStatus();
  const { data: modelsData, isLoading: modelsLoading } = useAutonomousModels();

  const isLoading = statusLoading || modelsLoading;

  if (isLoading) {
    return (
      <div
        className="p-4 grid grid-cols-2 gap-3"
        data-testid="model-lifecycle-loading"
      >
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton
            key={i}
            className="h-24 bg-[var(--color-surface-2)] rounded-lg"
          />
        ))}
      </div>
    );
  }

  // Build model cards from combined data sources
  const models: ModelCard[] = [];

  // From ML status — champion and challenger
  const champion = statusData?.model_server?.champion;
  if (champion) {
    models.push({
      name: champion.name || "Champion Model",
      role: "champion",
      accuracy: champion.accuracy ?? 0,
      predictions: champion.predictions ?? 0,
      version: champion.version,
    });
  }
  const challenger = statusData?.model_server?.challenger;
  if (challenger) {
    models.push({
      name: challenger.name || "Challenger Model",
      role: "challenger",
      accuracy: challenger.accuracy ?? 0,
      predictions: challenger.predictions ?? 0,
      version: challenger.version,
    });
  }

  // From autonomous models — additional models
  if (Array.isArray(modelsData?.models)) {
    for (const m of modelsData.models) {
      const existing = models.find(
        (e) => e.name.toLowerCase() === (m.name ?? "").toLowerCase(),
      );
      if (!existing) {
        models.push({
          name: m.name ?? "Unknown",
          role: m.role ?? m.status ?? "archived",
          accuracy: m.accuracy ?? 0,
          predictions: m.predictions ?? m.prediction_count ?? 0,
          last_promoted: m.last_promoted ?? m.promoted_at,
          version: m.version,
        });
      }
    }
  } else if (Array.isArray(modelsData)) {
    for (const m of modelsData) {
      const existing = models.find(
        (e) => e.name.toLowerCase() === (m.name ?? "").toLowerCase(),
      );
      if (!existing) {
        models.push({
          name: m.name ?? "Unknown",
          role: m.role ?? m.status ?? "archived",
          accuracy: m.accuracy ?? 0,
          predictions: m.predictions ?? m.prediction_count ?? 0,
          last_promoted: m.last_promoted ?? m.promoted_at,
          version: m.version,
        });
      }
    }
  }

  const isEmpty = models.length === 0;

  if (isEmpty) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="model-lifecycle-empty"
      >
        No models registered
      </div>
    );
  }

  return (
    <div
      className="p-4 grid grid-cols-2 gap-3 auto-rows-min"
      data-testid="model-lifecycle"
    >
      {models.map((model) => {
        const style = ROLE_STYLES[model.role] ?? ROLE_STYLES.archived;
        return (
          <div
            key={model.name}
            className={cn(
              "rounded-lg p-3 border border-[var(--color-surface-3)]",
              "bg-[var(--color-surface-1)]",
              "transition-colors duration-150",
            )}
            style={{
              borderLeftColor: style.color,
              borderLeftWidth: "3px",
            }}
            data-testid={`model-card-${model.name.toLowerCase().replace(/\s+/g, "-")}`}
          >
            {/* Header row: icon + name + role badge */}
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-1.5">
                <span className="text-sm" style={{ color: style.color }}>
                  {style.icon}
                </span>
                <span className="text-xs font-medium text-[var(--color-text-primary)] truncate max-w-[100px]">
                  {model.name}
                </span>
              </div>
              <Badge
                className="text-[9px] px-1.5 py-0"
                style={{
                  backgroundColor: style.bg,
                  color: style.color,
                  borderColor: style.color,
                  borderWidth: "1px",
                }}
              >
                {style.label}
              </Badge>
            </div>

            {/* Metrics */}
            <div className="space-y-1">
              <div className="flex justify-between text-[10px]">
                <span className="text-[var(--color-text-muted)]">Accuracy</span>
                <span className="font-mono text-[var(--color-text-primary)]">
                  {formatPercent(model.accuracy * 100)}
                </span>
              </div>
              <div className="flex justify-between text-[10px]">
                <span className="text-[var(--color-text-muted)]">
                  Predictions
                </span>
                <span className="font-mono text-[var(--color-text-primary)]">
                  {model.predictions.toLocaleString("en-IN")}
                </span>
              </div>
              {model.last_promoted && (
                <div className="flex justify-between text-[10px]">
                  <span className="text-[var(--color-text-muted)]">
                    Promoted
                  </span>
                  <span className="font-mono text-[var(--color-text-secondary)]">
                    {formatTimeAgo(model.last_promoted)}
                  </span>
                </div>
              )}
              {model.version && (
                <div className="flex justify-between text-[10px]">
                  <span className="text-[var(--color-text-muted)]">Version</span>
                  <span className="font-mono text-[var(--color-text-secondary)]">
                    {model.version}
                  </span>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
