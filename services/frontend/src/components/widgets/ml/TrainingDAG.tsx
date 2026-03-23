import { Skeleton } from "@/components/ui/skeleton";
import { useTrainingPipeline } from "@/hooks/queries/useMLPipeline";
import { cn } from "@/lib/utils";
import { formatTimeAgo } from "@/lib/formatters";

type StageStatus = "success" | "failed" | "running" | "pending";

interface PipelineStage {
  id: string;
  label: string;
  status: StageStatus;
  last_run?: string | number;
}

/** Training pipeline stages in execution order */
const STAGE_DEFINITIONS = [
  { id: "data_collection", label: "Data Collection" },
  { id: "feature_engineering", label: "Feature Engineering" },
  { id: "labeling", label: "Labeling" },
  { id: "cross_validation", label: "Cross-Validation" },
  { id: "training", label: "Training" },
  { id: "evaluation", label: "Evaluation" },
  { id: "champion_selection", label: "Champion Selection" },
] as const;

const STATUS_STYLES: Record<
  StageStatus,
  { bg: string; border: string; text: string; dot: string }
> = {
  success: {
    bg: "rgba(0, 200, 83, 0.08)",
    border: "#00c853",
    text: "#00c853",
    dot: "#00c853",
  },
  failed: {
    bg: "rgba(255, 23, 68, 0.08)",
    border: "#ff1744",
    text: "#ff1744",
    dot: "#ff1744",
  },
  running: {
    bg: "rgba(59, 130, 246, 0.08)",
    border: "#3b82f6",
    text: "#3b82f6",
    dot: "#3b82f6",
  },
  pending: {
    bg: "rgba(107, 114, 128, 0.06)",
    border: "#55556a",
    text: "#55556a",
    dot: "#55556a",
  },
};

/**
 * Extract pipeline stage statuses from training status API response.
 * The response shape varies — handle multiple formats gracefully.
 */
function extractStages(
  data: Record<string, unknown> | null | undefined,
): PipelineStage[] {
  if (!data) {
    return STAGE_DEFINITIONS.map((s) => ({
      id: s.id,
      label: s.label,
      status: "pending" as StageStatus,
    }));
  }

  // If the response has a stages array, use it directly
  if (Array.isArray(data.stages)) {
    return STAGE_DEFINITIONS.map((def) => {
      const match = (
        data.stages as Array<Record<string, unknown>>
      ).find(
        (s) =>
          s.id === def.id ||
          s.name === def.id ||
          (s.label as string)?.toLowerCase() === def.label.toLowerCase(),
      );
      return {
        id: def.id,
        label: def.label,
        status: (match?.status as StageStatus) ?? "pending",
        last_run: match?.last_run as string | number | undefined,
      };
    });
  }

  // Infer stage statuses from training status fields
  const isTraining = !!data.is_training || data.status === "training";
  const lastTrained = data.last_trained as string | number | undefined;

  return STAGE_DEFINITIONS.map((def, idx) => {
    let status: StageStatus = "pending";

    if (lastTrained) {
      // If training completed, all stages are success
      status = "success";
    } else if (isTraining) {
      // If currently training, mark progress
      if (idx < 3) status = "success";
      else if (idx === 3) status = "running";
      else status = "pending";
    }

    return {
      id: def.id,
      label: def.label,
      status,
      last_run: status === "success" ? lastTrained : undefined,
    };
  });
}

/**
 * TrainingDAG — Simple flow diagram of ML training pipeline stages.
 *
 * Shows: Data Collection -> Feature Engineering -> Labeling -> Cross-Validation
 *     -> Training -> Evaluation -> Champion Selection.
 * Each node shows last run status (green/red/gray).
 * This is the ML training pipeline, NOT the full Pipeline Observatory (WP-7).
 */
export function TrainingDAG() {
  const { data, isLoading } = useTrainingPipeline();

  if (isLoading) {
    return (
      <div className="p-4 space-y-3" data-testid="training-dag-loading">
        {Array.from({ length: 7 }).map((_, i) => (
          <Skeleton
            key={i}
            className="h-8 w-full bg-[var(--color-surface-2)] rounded"
          />
        ))}
      </div>
    );
  }

  const stages = extractStages(data);

  return (
    <div className="p-4 h-full flex flex-col" data-testid="training-dag">
      <div className="flex-1 flex flex-col justify-center gap-1">
        {stages.map((stage, idx) => {
          const style = STATUS_STYLES[stage.status];
          const isLast = idx === stages.length - 1;

          return (
            <div key={stage.id} className="flex flex-col items-center">
              {/* Stage node */}
              <div
                className={cn(
                  "w-full rounded-md px-3 py-2 flex items-center gap-2",
                  "border transition-colors duration-150",
                )}
                style={{
                  backgroundColor: style.bg,
                  borderColor: style.border,
                }}
                data-testid={`dag-node-${stage.id}`}
              >
                {/* Status dot */}
                <div
                  className={cn(
                    "w-2 h-2 rounded-full shrink-0",
                    stage.status === "running" && "animate-pulse",
                  )}
                  style={{ backgroundColor: style.dot }}
                />

                {/* Label */}
                <span
                  className="text-xs font-medium flex-1"
                  style={{ color: style.text }}
                >
                  {stage.label}
                </span>

                {/* Timestamp */}
                {stage.last_run && (
                  <span className="text-[9px] font-mono text-[var(--color-text-muted)]">
                    {formatTimeAgo(stage.last_run)}
                  </span>
                )}

                {/* Status label */}
                <span
                  className="text-[9px] font-mono uppercase tracking-wider"
                  style={{ color: style.text }}
                >
                  {stage.status}
                </span>
              </div>

              {/* Connector arrow */}
              {!isLast && (
                <div className="flex flex-col items-center py-0.5">
                  <div
                    className="w-px h-2"
                    style={{
                      backgroundColor: "var(--color-surface-3)",
                    }}
                  />
                  <svg
                    width="8"
                    height="5"
                    viewBox="0 0 8 5"
                    fill="none"
                    className="text-[var(--color-surface-3)]"
                  >
                    <path
                      d="M4 5L0 0h8L4 5z"
                      fill="currentColor"
                    />
                  </svg>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
